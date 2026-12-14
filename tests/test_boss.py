"""Tests for the final boss (HitlerBoss) patterns, super armor, and solo wave spawning."""

from math import atan2, degrees
from pathlib import Path
import unittest

from combat import EnemyCombat
from map_data import WaveSpec, default_survival_map, validate_map
from survival import SURVIVAL_MAP, WaveDirector, WavePhase, build_wave
from world import Enemy, HitlerBoss, Player, SoundEffect, World


OPEN_ARENA = tuple(reversed((
    "###########",
    "#.........#",
    "#.........#",
    "#....#....#",
    "#.........#",
    "#.........#",
    "###########",
)))


class BossCombatTests(unittest.TestCase):
    def setUp(self):
        self.combat = EnemyCombat()

    def test_super_armor_keeps_burst_attack_running_while_taking_hits(self):
        world = World(tiles=OPEN_ARENA, player=Player(x=2.5, y=4.5, angle=0.0))
        boss = HitlerBoss(x=6.5, y=4.5)  # 4.0 tiles away, inside ATTACK_RANGE=4.5
        world.enemies.append(boss)

        # Frame 1 starts windup (attack_elapsed = 0.0)
        self.combat.update(world, 0.02)
        self.assertEqual(boss.attack_elapsed, 0.0)
        self.assertEqual(boss.sprite_frame, boss.ATTACK_FRAME)

        # Hitting boss during windup flashes red, reduces HP, and does NOT cancel windup.
        world.damage_enemy(boss, 25)
        self.assertEqual(boss.health, 475)
        self.assertGreater(boss.hit_flash, 0.0)
        self.assertIsNotNone(boss.attack_elapsed)
        self.assertEqual(boss.sprite_frame, boss.ATTACK_FRAME)

        # Advance through all 5 burst shots + recovery (0.88s) while shooting boss again mid-burst.
        total_bullets = 0
        for step in range(46):
            before = len(world.enemy_bullets)
            self.combat.update(world, 0.02)
            if len(world.enemy_bullets) > before:
                total_bullets += len(world.enemy_bullets) - before
            if step == 18:
                world.damage_enemy(boss, 25)
            # Move player slightly sideways after shot 1 so bullets don't kill player mid-test
            if boss.burst_shots >= 1 and world.player.y == 4.5:
                world.player.y = 5.3

        self.assertEqual(total_bullets, 5)
        self.assertTrue(all(b.is_boss for b in world.enemy_bullets))
        self.assertTrue(all(b.speed == boss.BURST_BULLET_SPEED for b in world.enemy_bullets))
        self.assertEqual(boss.attack_pattern, "spread")
        self.assertEqual(boss.health, 450)

    def test_alternates_five_shot_burst_and_five_way_spread_fan(self):
        world = World(tiles=OPEN_ARENA, player=Player(x=2.5, y=4.5, angle=0.0))
        boss = HitlerBoss(x=6.5, y=4.5)
        boss.attack_pattern = "spread"
        world.enemies.append(boss)

        # Start spread windup
        self.combat.update(world, 0.02)
        self.assertEqual(boss.attack_elapsed, 0.0)

        # Step just past SPREAD_WINDUP_TIME (0.42s)
        self.combat.update(world, 0.43)
        self.assertEqual(len(world.enemy_bullets), 5)
        self.assertTrue(all(b.is_boss for b in world.enemy_bullets))
        self.assertTrue(all(b.damage == boss.SPREAD_BULLET_DAMAGE for b in world.enemy_bullets))
        self.assertTrue(all(b.speed == boss.SPREAD_BULLET_SPEED for b in world.enemy_bullets))

        # Check angular spread covers ~28 degrees (-14 to +14 around pi)
        angles = sorted(degrees(atan2(b.dy, b.dx)) for b in world.enemy_bullets)
        # Normalize angles near +-180 to 0..360
        norm = sorted((a + 360) % 360 for a in angles)
        self.assertAlmostEqual(norm[-1] - norm[0], 28.0, places=2)

        # Finish recovery -> alternates back to "burst"
        self.combat.update(world, 0.30)
        self.assertIsNone(boss.attack_elapsed)
        self.assertEqual(boss.attack_pattern, "burst")

    def test_cover_cancels_remaining_burst_shots_while_keeping_in_flight_bullets(self):
        world = World(tiles=OPEN_ARENA, player=Player(x=2.5, y=3.5, angle=0.0))
        boss = HitlerBoss(x=6.5, y=3.5)  # Wall tile '#' is at (4, 3) ->Wait: check open line first
        # Place player & boss on y=4.5 (open row), then step player behind wall at (4, 3) -> y=3.5, x=2.5
        world.player.y = 4.5
        boss.y = 4.5
        world.enemies.append(boss)

        self.combat.update(world, 0.02)
        self.combat.update(world, 0.31)  # Fires shot 1 at 0.30s
        self.assertEqual(boss.burst_shots, 1)
        self.assertEqual(len(world.enemy_bullets), 1)

        # Hide behind wall at (4, 3) so ray from (6.5, 4.5) to (2.5, 2.5) is blocked by (4, 3)
        world.player.x, world.player.y = 2.5, 2.5
        self.combat.update(world, 0.25)
        # No additional burst shots fired while hidden; attack ended cleanly and shot 1 stays in flight
        self.assertIsNone(boss.attack_elapsed)
        self.assertEqual(len(world.enemy_bullets), 1)

    def test_boss_spawns_alone_only_after_all_escorts_are_defeated(self):
        world = World(tiles=SURVIVAL_MAP)
        custom_wave = build_wave(2, 0, 0, 1.0, 4, reward_key="exit", bosses=1)
        waves = WaveDirector(world, waves=(custom_wave,))

        # Warmup -> first escort spawns
        waves.update(3.0)
        self.assertEqual(waves.alive, 1)
        self.assertEqual(waves.remaining, 3)  # 2 escorts + 1 boss
        self.assertFalse(any(isinstance(e, HitlerBoss) for e in world.enemies))

        # Second escort spawns; keep first alive -> boss must NOT spawn yet
        waves.update(1.0)
        self.assertEqual(waves.alive, 2)
        waves.update(5.0)
        self.assertFalse(any(isinstance(e, HitlerBoss) for e in world.enemies))
        self.assertFalse(waves.boss_incoming)

        # Kill one escort -> still 1 alive, boss still waits
        world.damage_enemy(world.enemies[0], 200)
        waves.update(2.0)
        self.assertFalse(any(isinstance(e, HitlerBoss) for e in world.enemies))

        # Kill final escort -> boss warning starts (2.0s), boss not spawned yet
        world.damage_enemy(world.enemies[1], 200)
        waves.update(0.1)
        self.assertTrue(waves.boss_incoming)
        self.assertIn("Der Führer", world.message)
        self.assertEqual(waves.alive, 0)
        self.assertEqual(waves.remaining, 1)

        # Wait 1.9s -> still warning
        waves.update(1.9)
        self.assertEqual(waves.alive, 0)

        # Wait remaining 0.1s -> boss spawns alone!
        waves.update(0.1)
        self.assertFalse(waves.boss_incoming)
        alive_enemies = [e for e in world.enemies if e.alive]
        self.assertEqual(len(alive_enemies), 1)
        self.assertIsInstance(alive_enemies[0], HitlerBoss)
        self.assertEqual(alive_enemies[0].health, 500)
        self.assertFalse(any(k.key_id == "exit" for k in world.keys))

        # Defeat boss -> wave completes and drops exit key once
        world.damage_enemy(alive_enemies[0], 500)
        self.assertFalse(alive_enemies[0].alive)
        waves.update(0.05)
        self.assertIs(waves.phase, WavePhase.COMPLETE)
        self.assertEqual([k.key_id for k in world.keys], ["exit"])

    def test_wave_spec_bosses_round_trip_and_backwards_compat(self):
        legacy = WaveSpec.from_dict({"soldiers": 3, "dogs": 1, "veterans": 0, "interval": 2.0, "max_alive": 4})
        self.assertEqual(legacy.bosses, 0)
        self.assertEqual(legacy.total_enemies, 4)

        boss_only = WaveSpec.from_dict({
            "soldiers": 0, "dogs": 0, "veterans": 0, "bosses": 1,
            "interval": 2.0, "max_alive": 1, "reward_key": "exit",
        })
        self.assertEqual(boss_only.bosses, 1)
        self.assertEqual(boss_only.total_enemies, 1)
        self.assertEqual(boss_only.to_wave().bosses, (HitlerBoss,))

        base = default_survival_map()
        report = validate_map(base)
        self.assertTrue(report.can_play)
        self.assertEqual(base.waves[-1].bosses, 1)

    def test_boss_voice_line_exists_and_plays_once_on_spawn(self):
        wav_path = Path(__file__).resolve().parent.parent / "assets" / "audio" / SoundEffect.BOSS_SPOTTED.value
        self.assertTrue(wav_path.is_file(), f"Missing {wav_path}")

        world = World(tiles=SURVIVAL_MAP)
        heard: list[SoundEffect] = []
        world.on_sound = heard.append
        boss_wave = build_wave(0, 0, 0, 1.0, 2, reward_key="exit", bosses=1)
        waves = WaveDirector(world, waves=(boss_wave,))
        combat = EnemyCombat()

        waves.update(3.0)  # Announces boss approaching (2.0s warning)
        waves.update(2.0)  # Spawns boss and emits BOSS_SPOTTED once
        combat.update(world, 0.05)  # Combat must not double-play BOSS_SPOTTED
        self.assertEqual(heard.count(SoundEffect.BOSS_SPOTTED), 1)
        self.assertEqual(heard.count(SoundEffect.WALL_BREACH), 1)

    def test_boss_breaches_wall_directly_in_front_of_player_with_debris_and_shake(self):
        wav_path = Path(__file__).resolve().parent.parent / "assets" / "audio" / SoundEffect.WALL_BREACH.value
        self.assertTrue(wav_path.is_file(), f"Missing {wav_path}")

        # Player stands south of interior pillar (7, 8) facing north straight at it.
        world = World(tiles=SURVIVAL_MAP, player=Player(x=7.5, y=5.5, angle=atan2(1.0, 0.0)))
        heard: list[SoundEffect] = []
        world.on_sound = heard.append
        boss_wave = build_wave(0, 0, 0, 1.0, 2, reward_key="exit", bosses=1)
        waves = WaveDirector(world, waves=(boss_wave,))

        self.assertEqual(world.tiles[8][7], "#")
        waves.update(3.0)  # Starts 2.0s boss approach warning targeting wall right ahead
        self.assertEqual(world.breach_warning_tile, (7, 8))

        waves.update(1.0)  # Mid-warning -> progress ramps up, wall still intact
        self.assertEqual(world.tiles[8][7], "#")
        self.assertAlmostEqual(world.breach_warning_progress, 0.5, places=2)

        waves.update(1.0)  # Breach! Wall turns to floor, boss spawns right there
        self.assertEqual(world.tiles[8][7], ".")
        self.assertIn((7, 8), world.breached_tiles)
        self.assertIsNone(world.breach_warning_tile)
        self.assertGreater(world.screen_shake, 0.0)
        self.assertTrue(world.breach_flashes)
        self.assertTrue(world.particles)
        self.assertIn(SoundEffect.WALL_BREACH, heard)
        self.assertIn(SoundEffect.BOSS_SPOTTED, heard)

        bosses = [e for e in world.enemies if isinstance(e, HitlerBoss) and e.alive]
        self.assertEqual(len(bosses), 1)
        self.assertEqual((bosses[0].x, bosses[0].y), (7.5, 8.5))

        # World update advances debris physics and decays camera shake cleanly
        world.update(0.25)
        self.assertLess(world.screen_shake, world.screen_shake_duration)

    def test_boss_can_breach_outer_border_wall_ahead_and_stay_inside_map(self):
        # Player stands facing north at outer perimeter wall (5, 14)
        world = World(tiles=SURVIVAL_MAP, player=Player(x=5.5, y=10.5, angle=atan2(1.0, 0.0)))
        boss_wave = build_wave(0, 0, 0, 1.0, 2, reward_key="exit", bosses=1)
        waves = WaveDirector(world, waves=(boss_wave,))
        combat = EnemyCombat()

        waves.update(3.0)
        self.assertEqual(world.breach_warning_tile, (5, 14))
        waves.update(2.0)

        self.assertEqual(world.tiles[14][5], ".")
        self.assertIn((5, 14), world.breached_tiles)
        boss = next(e for e in world.enemies if isinstance(e, HitlerBoss))
        self.assertEqual((boss.x, boss.y), (5.5, 14.5))

        # Out-of-bounds above y=14 remains solid for both player and boss
        self.assertTrue(world.blocks_tile(5, 15))
        world.move_enemy(boss, 0.0, 2.0)
        self.assertLess(boss.y, 15.0)

        # Back up out of attack range -> boss immediately chases south out of the border alcove
        world.player.y = 6.5
        for _ in range(30):
            combat.update(world, 0.05)
        self.assertLess(boss.y, 14.0)

    def test_boss_skips_closed_door_and_breaches_adjacent_wall_in_front(self):
        # Player faces east straight at closed brass door 'D' at (10, 4)
        world = World(tiles=SURVIVAL_MAP, player=Player(x=8.5, y=4.5, angle=0.0))
        boss_wave = build_wave(0, 0, 0, 1.0, 2, reward_key="exit", bosses=1)
        waves = WaveDirector(world, waves=(boss_wave,))

        waves.update(3.0)
        target = world.breach_warning_tile
        self.assertIsNotNone(target)
        # Must NOT break the closed door at (10, 4); instead picks adjacent wall (10, 5) or (10, 3)
        self.assertNotEqual(target, (10, 4))
        self.assertEqual(world.tiles[target[1]][target[0]], "#")
        self.assertEqual(target[0], 10)

        waves.update(2.0)
        self.assertEqual(world.tiles[4][10], "D")
        self.assertEqual(world.tiles[target[1]][target[0]], ".")


if __name__ == "__main__":
    unittest.main()
