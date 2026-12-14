"""Tests for survival map serialization, validation, editor state, and HTTP API."""

from io import BytesIO
import json
from math import pi
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main
from map_data import (
    DEFAULT_MAP_PATH,
    MapData,
    MapFormatError,
    PlayerStart,
    WaveSpec,
    default_survival_map,
    load_map,
    save_map,
    validate_map,
)
from map_editor import MapEditor, make_handler
from survival import SPAWN_TILES, SURVIVAL_MAP, WaveDirector
from world import World


class MapDataAndValidationTests(unittest.TestCase):
    def test_default_json_matches_builtin_survival_map_and_passes_cleanly(self):
        builtin = default_survival_map()
        with tempfile.TemporaryDirectory() as tmp:
            roundtrip_path = save_map(builtin, Path(tmp) / "builtin.json")
            reloaded = load_map(roundtrip_path)
        self.assertEqual(reloaded, builtin)
        self.assertEqual(reloaded.tiles, SURVIVAL_MAP)
        self.assertEqual(reloaded.spawn_tiles, SPAWN_TILES)
        self.assertEqual(reloaded.player_start, PlayerStart((2, 4), "E"))

        report = validate_map(reloaded)
        self.assertTrue(report.can_save)
        self.assertTrue(report.can_play)
        self.assertEqual(report.issues, ())
        self.assertEqual(report.dead_spots, ())

        # Live maps/survival.json (may be customized in editor) must always parse cleanly.
        live = load_map(DEFAULT_MAP_PATH)
        self.assertTrue(validate_map(live).can_save)

    def test_world_from_map_applies_facing_and_parses_supply_tiles(self):
        rows_top_down = [
            "#######",
            "#M.P..#",
            "#.....#",
            "#######",
        ]
        map_data = MapData.from_dict({
            "version": 1,
            "tiles": rows_top_down,
            "player_start": {"tile": [3, 1], "facing": "N"},
            "spawn_tiles": [[5, 1]],
        })
        world = World.from_map(map_data)
        self.assertEqual((world.player.x, world.player.y), (3.5, 1.5))
        self.assertAlmostEqual(world.player.angle, pi / 2)
        self.assertEqual([(p.x, p.y) for p in world.health_pickups], [(1.5, 2.5)])
        self.assertEqual([(p.x, p.y) for p in world.ammo_pickups], [(3.5, 2.5)])

    def test_wave_director_uses_injected_spawn_tiles_and_custom_waves(self):
        world = World.from_map(default_survival_map())
        custom_spawns = ((8, 4),)
        custom_waves = (
            WaveSpec(soldiers=1, dogs=1, veterans=0, interval=1.0, max_alive=2, reward_key="exit").to_wave(),
        )
        waves = WaveDirector(world, spawn_tiles=custom_spawns, waves=custom_waves)
        self.assertEqual(waves.total, 1)
        waves.update(3.0)
        self.assertEqual(len(world.enemies), 1)
        self.assertEqual((world.enemies[0].x, world.enemies[0].y), (8.5, 4.5))
        world.damage_enemy(world.enemies[0], 200)
        waves.update(1.0)
        self.assertEqual(waves.alive, 1)
        world.damage_enemy(world.enemies[-1], 200)
        waves.update(0.1)
        self.assertEqual(waves.remaining, 0)
        self.assertTrue(any(k.key_id == "exit" for k in world.keys))

    def test_wave_validation_checks_counts_interval_and_exit_key_reward(self):
        base = default_survival_map()

        empty_wave_map = MapData(
            tiles=base.tiles,
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
            waves=(WaveSpec(0, 0, 0, 2.0, 4, "exit"),),
        )
        r_empty = validate_map(empty_wave_map)
        self.assertFalse(r_empty.can_save)
        self.assertIn("empty_wave", {i.code for i in r_empty.format_errors})

        no_exit_key_map = MapData(
            tiles=base.tiles,
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
            waves=(WaveSpec(2, 0, 0, 2.0, 2, None),),
        )
        r_no_key = validate_map(no_exit_key_map)
        self.assertTrue(r_no_key.can_save)
        self.assertFalse(r_no_key.can_play)
        self.assertIn("missing_exit_key_reward", {i.code for i in r_no_key.rule_errors})

    def test_format_errors_block_save(self):
        broken = MapData(
            tiles=(".####", "#...#", "#####"),
            player_start=PlayerStart((0, 0), "E"),
            spawn_tiles=(),
        )
        report = validate_map(broken)
        self.assertFalse(report.can_save)
        self.assertFalse(report.can_play)
        codes = {issue.code for issue in report.format_errors}
        self.assertIn("open_border", codes)
        self.assertIn("no_spawns", codes)

    def test_weapons_and_weapon_doors_can_be_placed_or_omitted_freely(self):
        # No H/S/D/L at all -> still valid as long as exit & Wave 1 spawns work.
        minimal = MapData.from_dict({
            "version": 1,
            "tiles": [
                "#########",
                "#.......#",
                "#.......#",
                "##......#",
                "#>X.....#",
                "#########",
            ],
            "player_start": {"tile": [2, 2], "facing": "E"},
            "spawn_tiles": [[6, 2], [6, 4], [2, 4]],
        })
        report = validate_map(minimal)
        self.assertTrue(report.can_save)
        self.assertTrue(report.can_play, [i.message for i in report.issues])

        # Placing H and S directly in the starting room without D/L doors is also valid.
        open_weapons = MapData.from_dict({
            "version": 1,
            "tiles": [
                "#########",
                "#..H.S..#",
                "#.......#",
                "##......#",
                "#>X.....#",
                "#########",
            ],
            "player_start": {"tile": [2, 2], "facing": "E"},
            "spawn_tiles": [[6, 2], [6, 4], [1, 4]],
        })
        report2 = validate_map(open_weapons)
        self.assertTrue(report2.can_save, [i.message for i in report2.issues])
        self.assertTrue(report2.can_play, [i.message for i in report2.issues])

    def test_exit_bypass_or_unreachable_exit_triggers_rule_errors_only(self):
        base = default_survival_map()
        rows = [list(row) for row in base.tiles]
        # Punch a bypass hole above the exit tile '>' at (1, 2)
        rows[2][1] = "."
        bypassed = MapData(
            tiles=tuple("".join(r) for r in rows),
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
        )
        report = validate_map(bypassed)
        self.assertTrue(report.can_save)
        self.assertFalse(report.can_play)
        self.assertIn("exit_not_locked", {i.code for i in report.rule_errors})

        # Wall off all approaches to exit door X at (2, 1) so opening X still cannot reach '>'
        rows2 = [list(row) for row in base.tiles]
        rows2[1][3] = "#"
        rows2[2][2] = "#"
        trapped = MapData(
            tiles=tuple("".join(r) for r in rows2),
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
        )
        report2 = validate_map(trapped)
        self.assertTrue(report2.can_save)
        self.assertFalse(report2.can_play)
        self.assertIn("exit_unreachable", {i.code for i in report2.rule_errors})

    def test_multiple_doors_per_key_and_variable_map_size_are_supported(self):
        # 11x7 custom size map with two brass doors 'D' leading into shotgun room
        rows_top_down = [
            "###########",
            "#.....#S..#",
            "#.....L...#",
            "#.....#####",
            "##....D.H.#",
            "#>X...D...#",
            "###########",
        ]
        # Start at (2, 2), spawn at (5, 5) -> distance = hypot(3, 3) = 4.24 in [3.4, 6.0]
        custom = MapData.from_dict({
            "version": 1,
            "tiles": rows_top_down,
            "player_start": {"tile": [2, 2], "facing": "E"},
            "spawn_tiles": [[5, 5], [1, 5], [5, 1]],
        })
        report = validate_map(custom)
        self.assertTrue(report.can_save)
        self.assertTrue(report.can_play, [i.message for i in report.issues])

    def test_dead_spot_warning_allows_play_while_flagging_blind_tiles(self):
        base = default_survival_map()
        # Keep only a single spawn tile at (8, 4): visible from (2, 4)? dist=6.0 exact!
        # Tiles far away like (1, 13) will be dead spots.
        sparse = MapData(
            tiles=base.tiles,
            player_start=base.player_start,
            spawn_tiles=((8, 4),),
        )
        report = validate_map(sparse)
        self.assertTrue(report.can_save)
        self.assertTrue(report.can_play)
        self.assertTrue(len(report.dead_spots) > 0)
        self.assertIn("spawn_dead_spots", {w.code for w in report.warnings})

    def test_resolve_game_map_rejects_unplayable_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "bad.json"
            base = default_survival_map()
            rows = [list(row) for row in base.tiles]
            rows[1][1] = "."  # Remove exit tile '>'
            save_map(
                MapData(tuple("".join(r) for r in rows), base.player_start, base.spawn_tiles),
                bad_path,
            )
            with self.assertRaises(MapFormatError):
                main.resolve_game_map(bad_path)


class MapEditorSessionTests(unittest.TestCase):
    @staticmethod
    def _make_builtin_editor() -> MapEditor:
        editor = MapEditor(DEFAULT_MAP_PATH)
        editor.map_data = default_survival_map()
        editor.dirty = False
        return editor

    def test_stroke_paint_eraser_undo_redo_and_start_facing_cycle(self):
        editor = self._make_builtin_editor()
        original = editor.map_data

        # Multi-tile stroke commits as one undo step
        self.assertTrue(editor.apply_tile_changes([(3, 3, "#"), (3, 4, "#")]))
        self.assertEqual(editor.map_data.tile_at(3, 3), "#")
        self.assertEqual(editor.map_data.tile_at(3, 4), "#")
        self.assertTrue(editor.dirty)

        # Undo restores both tiles in one step
        self.assertTrue(editor.undo())
        self.assertEqual(editor.map_data, original)
        self.assertTrue(editor.redo())
        self.assertEqual(editor.map_data.tile_at(3, 3), "#")

        # Right-click eraser resets walls to floor
        self.assertTrue(editor.erase_tiles([(3, 3), (3, 4)]))
        self.assertEqual(editor.map_data.tile_at(3, 3), ".")

        # Clicking existing start tile cycles facing E -> N -> W -> S -> E
        sx, sy = editor.map_data.player_start.tile
        for expected in ("N", "W", "S", "E"):
            editor.set_player_start(sx, sy)
            self.assertEqual(editor.map_data.player_start.facing, expected)

        # Toggle spawn removes existing and re-adds at end
        self.assertIn((8, 4), editor.map_data.spawn_tiles)
        editor.toggle_spawn(8, 4)
        self.assertNotIn((8, 4), editor.map_data.spawn_tiles)
        editor.toggle_spawn(8, 4)
        self.assertEqual(editor.map_data.spawn_tiles[-1], (8, 4))

    def test_draft_save_flow_and_playtest_guard(self):
        editor = self._make_builtin_editor()
        # Break exit lock rule by opening bypass hole above exit '>' at (1, 2)
        editor.apply_tile_changes([(1, 2, ".")])

        # Playtest must be blocked while rule error exists
        play_res = editor.launch_playtest()
        self.assertFalse(play_res["launched"])

        # Saving without allow_draft asks for confirmation
        tmp_name = "_test_draft_temp.json"
        tmp_full = DEFAULT_MAP_PATH.parent / tmp_name
        try:
            res = editor.save(tmp_name, allow_draft=False)
            self.assertFalse(res["saved"])
            self.assertTrue(res["needs_draft_confirm"])
            self.assertFalse(tmp_full.exists())

            # Saving with allow_draft=True writes the draft file
            res2 = editor.save(tmp_name, allow_draft=True)
            self.assertTrue(res2["saved"])
            self.assertTrue(res2["draft"])
            self.assertTrue(tmp_full.exists())
        finally:
            if tmp_full.exists():
                tmp_full.unlink()

        # Undo restores valid map and playtest invokes main.py --map ...
        editor.undo()
        with patch("map_editor.subprocess.Popen") as popen:
            popen.return_value.pid = 4321
            ok = editor.launch_playtest()
            self.assertTrue(ok["launched"])
            self.assertEqual(ok["pid"], 4321)
            cmd = popen.call_args[0][0]
            self.assertIn("--map", cmd)

    def test_http_handler_round_trip(self):
        editor = self._make_builtin_editor()
        handler_cls = make_handler(editor)

        class _FakeSocket:
            def __init__(self, raw_request: bytes) -> None:
                self._in = BytesIO(raw_request)
                self._out = BytesIO()

            def makefile(self, mode: str, *_args, **_kwargs):
                return self._in if "r" in mode else self._out

            def sendall(self, data: bytes) -> None:
                self._out.write(data)

            def close(self) -> None:
                pass

        def call(method: str, path: str, payload: dict | None = None) -> tuple[int, bytes]:
            body = json.dumps(payload).encode("utf-8") if payload is not None else b""
            raw = (
                f"{method} {path} HTTP/1.1\r\n"
                f"Host: 127.0.0.1\r\n"
                f"Content-Length: {len(body)}\r\n"
                f"\r\n"
            ).encode("utf-8") + body
            sock = _FakeSocket(raw)
            handler_cls(sock, ("127.0.0.1", 0), None)
            response = sock._out.getvalue()
            header_blob, _, resp_body = response.partition(b"\r\n\r\n")
            status_code = int(header_blob.split(b" ", 2)[1])
            return status_code, resp_body

        status, html_bytes = call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("PICOSTEIN MAP EDITOR", html_bytes.decode("utf-8"))

        status, state_bytes = call("GET", "/api/state")
        self.assertEqual(status, 200)
        state = json.loads(state_bytes.decode("utf-8"))
        self.assertEqual((state["width"], state["height"]), (21, 15))
        self.assertTrue(state["validation"]["can_play"])

        status, preview_bytes = call("GET", "/api/spawn_preview?x=2&y=4")
        self.assertEqual(status, 200)
        preview = json.loads(preview_bytes.decode("utf-8"))
        self.assertFalse(preview["blocked"])
        self.assertGreater(len(preview["valid_spawns"]), 0)

        status, updated_bytes = call("POST", "/api/paint", {"changes": [{"x": 5, "y": 5, "tile": "M"}]})
        self.assertEqual(status, 200)
        updated = json.loads(updated_bytes.decode("utf-8"))
        self.assertTrue(updated["dirty"])
        self.assertTrue(updated["can_undo"])

        status, undone_bytes = call("POST", "/api/undo", {})
        self.assertEqual(status, 200)
        undone = json.loads(undone_bytes.decode("utf-8"))
        self.assertFalse(undone["can_undo"])
        self.assertTrue(undone["can_redo"])

        # Update rounds via /api/waves, verify persistence across tile edit and undo
        new_waves = [
            {"soldiers": 2, "dogs": 1, "veterans": 0, "interval": 1.5, "max_alive": 3, "reward_key": None},
            {"soldiers": 3, "dogs": 1, "veterans": 1, "interval": 1.2, "max_alive": 4, "reward_key": "exit"},
        ]
        status, wave_bytes = call("POST", "/api/waves", {"waves": new_waves})
        self.assertEqual(status, 200)
        wave_state = json.loads(wave_bytes.decode("utf-8"))
        self.assertEqual(len(wave_state["map"]["waves"]), 2)
        self.assertTrue(wave_state["validation"]["can_play"])

        status, after_paint_bytes = call("POST", "/api/paint", {"changes": [{"x": 5, "y": 5, "tile": "M"}]})
        self.assertEqual(status, 200)
        after_paint = json.loads(after_paint_bytes.decode("utf-8"))
        self.assertEqual(len(after_paint["map"]["waves"]), 2)

        # Move boss_spawn to an outer border wall (allowed!), reject door tile, then toggle off
        status, boss_bytes = call("POST", "/api/boss_spawn", {"x": 5, "y": 14})
        self.assertEqual(status, 200)
        boss_state = json.loads(boss_bytes.decode("utf-8"))
        self.assertEqual(boss_state["map"]["boss_spawn"], [5, 14])
        self.assertTrue(boss_state["validation"]["can_play"])

        # Door 'D' is at (10, 4) -> rejected
        status, door_err = call("POST", "/api/boss_spawn", {"x": 10, "y": 4})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(door_err.decode("utf-8")))

        status, cleared_bytes = call("POST", "/api/boss_spawn", {"x": 5, "y": 14})
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(cleared_bytes.decode("utf-8"))["map"]["boss_spawn"])

    def test_boss_spawn_validation_allows_border_wall_and_blocks_door_or_exit_leak(self):
        base = default_survival_map()
        self.assertEqual(base.boss_spawn, (7, 8))

        # Outer border wall adjacent to playable hall is fully valid
        on_border = MapData(
            tiles=base.tiles,
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
            boss_spawn=(5, 14),
        )
        r_border = validate_map(on_border)
        self.assertTrue(r_border.can_save)
        self.assertTrue(r_border.can_play, [i.message for i in r_border.issues])

        # Door tile cannot be boss_spawn
        on_door = MapData(
            tiles=base.tiles,
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
            boss_spawn=(10, 4),
        )
        r_door = validate_map(on_door)
        self.assertFalse(r_door.can_save)
        self.assertIn("boss_spawn_invalid_tile", {i.code for i in r_door.format_errors})

        # Wall directly above exit '>' is at (1, 2); breaching it leaks exit without opening 'X'
        leaks_exit = MapData(
            tiles=base.tiles,
            player_start=base.player_start,
            spawn_tiles=base.spawn_tiles,
            boss_spawn=(1, 2),
        )
        r_leak = validate_map(leaks_exit)
        self.assertTrue(r_leak.can_save)
        self.assertFalse(r_leak.can_play)
        self.assertIn("boss_breach_leaks_exit", {i.code for i in r_leak.rule_errors})


if __name__ == "__main__":
    unittest.main()
