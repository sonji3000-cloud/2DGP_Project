"""Local web-based map editor for PicoStein survival maps."""

from __future__ import annotations

import argparse
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from typing import Any
from urllib.parse import parse_qs, urlparse
import webbrowser

from combat import EnemyCombat
from map_data import (
    DEFAULT_MAP_PATH,
    FACING_ANGLES,
    FACING_ORDER,
    FLOOR_TILE,
    MAPS_DIR,
    PROJECT_DIR,
    VALID_TILES,
    WALL_TILE,
    MapData,
    MapFormatError,
    PlayerStart,
    WaveSpec,
    create_blank_map,
    default_survival_map,
    default_waves,
    load_map,
    save_map,
    valid_spawns_for_tile,
    validate_map,
)
from survival import WaveDirector
from world import World


EDITOR_HTML_PATH = PROJECT_DIR / "assets" / "map_editor.html"
MAX_HISTORY = 200


def _resolve_project_map_path(raw_path: str, *, default_dir: Path = MAPS_DIR) -> Path:
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError("파일 이름을 입력해 주세요.")
    candidate = Path(cleaned)
    if not candidate.suffix:
        candidate = candidate.with_suffix(".json")
    if not candidate.is_absolute():
        if len(candidate.parts) == 1:
            candidate = default_dir / candidate
        else:
            candidate = PROJECT_DIR / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(PROJECT_DIR.resolve())
    except ValueError as exc:
        raise ValueError("프로젝트 폴더 안의 파일만 열거나 저장할 수 있습니다.") from exc
    return resolved


def _display_path(path: Path | None) -> str:
    if path is None:
        return "(새 맵 - 저장되지 않음)"
    try:
        return path.resolve().relative_to(PROJECT_DIR.resolve()).as_posix()
    except ValueError:
        return str(path)


def list_map_files() -> list[str]:
    if not MAPS_DIR.exists():
        return []
    return sorted(
        path.resolve().relative_to(PROJECT_DIR.resolve()).as_posix()
        for path in MAPS_DIR.glob("*.json")
        if path.is_file()
    )


class MapEditor:
    """In-memory map editing state with undo/redo, validation, and playtest launch."""

    def __init__(self, initial_path: str | Path | None = None) -> None:
        self._lock = threading.Lock()
        self._undo_stack: list[MapData] = []
        self._redo_stack: list[MapData] = []
        self.current_path: Path | None = None
        self.dirty = False

        if initial_path is not None:
            resolved = _resolve_project_map_path(str(initial_path))
            self.map_data = load_map(resolved)
            self.current_path = resolved
        elif DEFAULT_MAP_PATH.exists():
            self.map_data = load_map(DEFAULT_MAP_PATH)
            self.current_path = DEFAULT_MAP_PATH
        else:
            self.map_data = default_survival_map()
            self.current_path = DEFAULT_MAP_PATH

    def _commit(self, new_map: MapData) -> bool:
        if new_map == self.map_data:
            return False
        self._undo_stack.append(self.map_data)
        if len(self._undo_stack) > MAX_HISTORY:
            del self._undo_stack[0]
        self._redo_stack.clear()
        self.map_data = new_map
        self.dirty = True
        return True

    def state_dict(self) -> dict[str, Any]:
        with self._lock:
            report = validate_map(self.map_data)
            return {
                "map": self.map_data.to_dict(),
                "width": self.map_data.width,
                "height": self.map_data.height,
                "path": _display_path(self.current_path),
                "dirty": self.dirty,
                "can_undo": bool(self._undo_stack),
                "can_redo": bool(self._redo_stack),
                "validation": report.to_dict(),
                "maps": list_map_files(),
                "spawn_rules": {
                    "min_distance": WaveDirector.MIN_SPAWN_DISTANCE,
                    "max_distance": EnemyCombat.RANGE,
                },
                "default_waves": [wave.to_dict() for wave in default_waves()],
            }

    def apply_tile_changes(self, changes: list[tuple[int, int, str]]) -> bool:
        with self._lock:
            rows = [list(row) for row in self.map_data.tiles]
            removed_spawns: set[tuple[int, int]] = set()
            changed = False

            for x, y, tile in changes:
                if tile not in VALID_TILES:
                    raise ValueError(f"지원하지 않는 타일입니다: {tile}")
                if not self.map_data.in_bounds(x, y):
                    continue
                if rows[y][x] != tile:
                    rows[y][x] = tile
                    changed = True
                if tile != FLOOR_TILE:
                    removed_spawns.add((x, y))

            if not changed:
                return False

            spawns = tuple(
                coord for coord in self.map_data.spawn_tiles
                if coord not in removed_spawns
            )
            boss_spawn = self.map_data.boss_spawn
            if boss_spawn is not None:
                bx, by = boss_spawn
                if rows[by][bx] not in (WALL_TILE, FLOOR_TILE):
                    boss_spawn = None
            new_map = replace(
                self.map_data,
                tiles=tuple("".join(row) for row in rows),
                spawn_tiles=spawns,
                boss_spawn=boss_spawn,
            )
            return self._commit(new_map)

    def erase_tiles(self, coords: list[tuple[int, int]]) -> bool:
        """Right-click eraser: reset non-floor tiles to floor, or remove spawn/boss spawn on floor."""
        with self._lock:
            rows = [list(row) for row in self.map_data.tiles]
            spawn_set = set(self.map_data.spawn_tiles)
            removed_spawns: set[tuple[int, int]] = set()
            boss_spawn = self.map_data.boss_spawn
            changed = False

            for x, y in coords:
                if not self.map_data.in_bounds(x, y):
                    continue
                is_border = x in (0, self.map_data.width - 1) or y in (0, self.map_data.height - 1)
                if boss_spawn == (x, y) and is_border:
                    boss_spawn = None
                    changed = True
                elif rows[y][x] != FLOOR_TILE:
                    rows[y][x] = FLOOR_TILE
                    changed = True
                elif (x, y) in spawn_set:
                    removed_spawns.add((x, y))
                    changed = True
                elif boss_spawn == (x, y):
                    boss_spawn = None
                    changed = True

            if not changed:
                return False

            spawns = tuple(c for c in self.map_data.spawn_tiles if c not in removed_spawns)
            new_map = replace(
                self.map_data,
                tiles=tuple("".join(row) for row in rows),
                spawn_tiles=spawns,
                boss_spawn=boss_spawn,
            )
            return self._commit(new_map)

    def set_player_start(self, x: int, y: int) -> bool:
        with self._lock:
            if not self.map_data.in_bounds(x, y):
                raise ValueError("맵 범위 밖 좌표입니다.")
            if (x, y) == self.map_data.player_start.tile:
                current_index = FACING_ORDER.index(self.map_data.player_start.facing)
                next_facing = FACING_ORDER[(current_index + 1) % len(FACING_ORDER)]
                new_map = replace(
                    self.map_data,
                    player_start=PlayerStart(tile=(x, y), facing=next_facing),
                )
                return self._commit(new_map)

            if self.map_data.tile_at(x, y) != FLOOR_TILE:
                raise ValueError("플레이어 시작점은 일반 바닥('.') 위에 놓아야 합니다.")

            spawns = tuple(c for c in self.map_data.spawn_tiles if c != (x, y))
            boss_spawn = None if self.map_data.boss_spawn == (x, y) else self.map_data.boss_spawn
            new_map = replace(
                self.map_data,
                player_start=PlayerStart(tile=(x, y), facing=self.map_data.player_start.facing),
                spawn_tiles=spawns,
                boss_spawn=boss_spawn,
            )
            return self._commit(new_map)

    def set_facing(self, facing: str) -> bool:
        with self._lock:
            if facing not in FACING_ANGLES:
                raise ValueError(f"유효하지 않은 방향입니다: {facing}")
            new_map = replace(
                self.map_data,
                player_start=PlayerStart(tile=self.map_data.player_start.tile, facing=facing),
            )
            return self._commit(new_map)

    def toggle_spawn(self, x: int, y: int) -> bool:
        with self._lock:
            if not self.map_data.in_bounds(x, y):
                raise ValueError("맵 범위 밖 좌표입니다.")
            if (x, y) in self.map_data.spawn_tiles:
                spawns = tuple(c for c in self.map_data.spawn_tiles if c != (x, y))
            else:
                if self.map_data.tile_at(x, y) != FLOOR_TILE:
                    raise ValueError("적 등장 지점은 일반 바닥('.') 위에 놓아야 합니다.")
                if (x, y) == self.map_data.player_start.tile:
                    raise ValueError("적 등장 지점은 플레이어 시작점과 겹칠 수 없습니다.")
                spawns = (*self.map_data.spawn_tiles, (x, y))
            new_map = replace(self.map_data, spawn_tiles=spawns)
            return self._commit(new_map)

    def set_boss_spawn(self, x: int, y: int) -> bool:
        """Place, move, or toggle off the dedicated boss spawn (any wall '#' or floor '.')."""
        with self._lock:
            if not self.map_data.in_bounds(x, y):
                raise ValueError("맵 범위 밖 좌표입니다.")
            if self.map_data.boss_spawn == (x, y):
                new_map = replace(self.map_data, boss_spawn=None)
                return self._commit(new_map)
            if (x, y) == self.map_data.player_start.tile:
                raise ValueError("보스 등장 지점은 플레이어 시작점과 겹칠 수 없습니다.")
            if self.map_data.tile_at(x, y) not in (WALL_TILE, FLOOR_TILE):
                raise ValueError("보스 등장 지점은 벽('#') 또는 일반 바닥('.') 위에 놓아야 합니다.")
            spawns = tuple(c for c in self.map_data.spawn_tiles if c != (x, y))
            new_map = replace(self.map_data, boss_spawn=(x, y), spawn_tiles=spawns)
            return self._commit(new_map)

    def set_waves(self, raw_waves: list[dict[str, Any]]) -> bool:
        if not isinstance(raw_waves, list) or not raw_waves:
            raise ValueError("라운드가 최소 1개 이상 필요합니다.")
        parsed = tuple(WaveSpec.from_dict(item, index) for index, item in enumerate(raw_waves))
        with self._lock:
            new_map = replace(self.map_data, waves=parsed)
            return self._commit(new_map)

    def undo(self) -> bool:
        with self._lock:
            if not self._undo_stack:
                return False
            self._redo_stack.append(self.map_data)
            self.map_data = self._undo_stack.pop()
            self.dirty = True
            return True

    def redo(self) -> bool:
        with self._lock:
            if not self._redo_stack:
                return False
            self._undo_stack.append(self.map_data)
            self.map_data = self._redo_stack.pop()
            self.dirty = True
            return True

    def open_file(self, path_str: str) -> None:
        resolved = _resolve_project_map_path(path_str)
        loaded = load_map(resolved)
        with self._lock:
            self.map_data = loaded
            self.current_path = resolved
            self._undo_stack.clear()
            self._redo_stack.clear()
            self.dirty = False

    def new_map(self, width: int = 21, height: int = 15) -> None:
        blank = create_blank_map(width, height)
        with self._lock:
            self.map_data = blank
            self.current_path = None
            self._undo_stack.clear()
            self._redo_stack.clear()
            self.dirty = True

    def save(self, path_str: str | None = None, *, allow_draft: bool = False) -> dict[str, Any]:
        with self._lock:
            report = validate_map(self.map_data)
            if not report.can_save:
                return {
                    "saved": False,
                    "blocked": "format",
                    "message": "형식 오류가 있어 저장할 수 없습니다. 오류를 먼저 수정해 주세요.",
                    "validation": report.to_dict(),
                }
            if not report.can_play and not allow_draft:
                return {
                    "saved": False,
                    "needs_draft_confirm": True,
                    "message": "플레이 규칙 오류가 있습니다. 초안으로 저장할까요?",
                    "validation": report.to_dict(),
                }

            if path_str is not None:
                target = _resolve_project_map_path(path_str)
            elif self.current_path is not None:
                target = self.current_path
            else:
                target = DEFAULT_MAP_PATH

            save_map(self.map_data, target)
            self.current_path = target
            self.dirty = False
            draft = not report.can_play

        return {
            "saved": True,
            "draft": draft,
            "path": _display_path(target),
            "message": "초안으로 저장했습니다." if draft else "맵을 저장했습니다.",
            "state": self.state_dict(),
        }

    def spawn_preview(self, x: int, y: int) -> dict[str, Any]:
        with self._lock:
            map_data = self.map_data
        if not map_data.in_bounds(x, y):
            return {"tile": [x, y], "valid_spawns": [], "blocked": True}
        report = validate_map(map_data)
        if not report.can_save:
            return {"tile": [x, y], "valid_spawns": [], "blocked": True}
        world = World.from_map(map_data)
        if world.blocks_tile(x, y):
            return {"tile": [x, y], "valid_spawns": [], "blocked": True}
        valid = valid_spawns_for_tile(world, map_data.spawn_tiles, x, y)
        return {
            "tile": [x, y],
            "valid_spawns": [[sx, sy] for sx, sy in valid],
            "blocked": False,
            "min_distance": WaveDirector.MIN_SPAWN_DISTANCE,
            "max_distance": EnemyCombat.RANGE,
        }

    def launch_playtest(self) -> dict[str, Any]:
        with self._lock:
            map_data = self.map_data
            current_path = self.current_path
            dirty = self.dirty

        report = validate_map(map_data)
        if not report.can_play:
            return {
                "launched": False,
                "message": "형식 오류 또는 플레이 규칙 오류가 있어 플레이 테스트를 시작할 수 없습니다.",
                "validation": report.to_dict(),
            }

        if not dirty and current_path is not None and current_path.exists():
            target = current_path
        else:
            target = Path(tempfile.gettempdir()) / "picostein_playtest_map.json"
            save_map(map_data, target)

        proc = subprocess.Popen(
            [sys.executable, str(PROJECT_DIR / "main.py"), "--map", str(target), "--skip-menu"],
            cwd=str(PROJECT_DIR),
        )
        return {
            "launched": True,
            "pid": proc.pid,
            "map_path": str(target),
            "message": "플레이 테스트 창을 실행했습니다.",
        }


def make_handler(editor: MapEditor) -> type[BaseHTTPRequestHandler]:
    class EditorRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html_bytes: bytes) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(html_bytes)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("요청 본문은 JSON 객체여야 합니다.")
            return data

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                if not EDITOR_HTML_PATH.exists():
                    self.send_error(HTTPStatus.NOT_FOUND, "map_editor.html not found")
                    return
                self._send_html(EDITOR_HTML_PATH.read_bytes())
                return

            if parsed.path == "/api/state":
                self._send_json(editor.state_dict())
                return

            if parsed.path == "/api/maps":
                self._send_json({"maps": list_map_files()})
                return

            if parsed.path == "/api/spawn_preview":
                params = parse_qs(parsed.query)
                try:
                    x = int(params["x"][0])
                    y = int(params["y"][0])
                except (KeyError, IndexError, ValueError):
                    self._send_json({"error": "정수 x, y 파라미터가 필요합니다."}, HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(editor.spawn_preview(x, y))
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                body = self._read_json()

                if parsed.path == "/api/paint":
                    raw_changes = body.get("changes", [])
                    changes = [(int(c["x"]), int(c["y"]), str(c["tile"])) for c in raw_changes]
                    editor.apply_tile_changes(changes)
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/erase":
                    raw_coords = body.get("coords", [])
                    coords = [(int(c["x"]), int(c["y"])) for c in raw_coords]
                    editor.erase_tiles(coords)
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/player_start":
                    editor.set_player_start(int(body["x"]), int(body["y"]))
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/facing":
                    editor.set_facing(str(body["facing"]))
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/toggle_spawn":
                    editor.toggle_spawn(int(body["x"]), int(body["y"]))
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/boss_spawn":
                    editor.set_boss_spawn(int(body["x"]), int(body["y"]))
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/waves":
                    editor.set_waves(body["waves"])
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/undo":
                    editor.undo()
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/redo":
                    editor.redo()
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/open":
                    editor.open_file(str(body["path"]))
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/new":
                    width = int(body.get("width", 21))
                    height = int(body.get("height", 15))
                    editor.new_map(width, height)
                    self._send_json(editor.state_dict())
                    return

                if parsed.path == "/api/save":
                    path_arg = body.get("path")
                    path_str = None if path_arg is None else str(path_arg)
                    allow_draft = bool(body.get("allow_draft", False))
                    result = editor.save(path_str, allow_draft=allow_draft)
                    self._send_json(result)
                    return

                if parsed.path == "/api/playtest":
                    result = editor.launch_playtest()
                    self._send_json(result)
                    return

                if parsed.path == "/api/shutdown":
                    self._send_json({"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return

                self.send_error(HTTPStatus.NOT_FOUND)
            except (KeyError, TypeError, ValueError, MapFormatError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return EditorRequestHandler


def create_server(editor: MapEditor, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    handler_cls = make_handler(editor)
    try:
        return ThreadingHTTPServer((host, port), handler_cls)
    except OSError:
        if port == 0:
            raise
        return ThreadingHTTPServer((host, 0), handler_cls)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PicoStein 로컬 웹 맵 에디터")
    parser.add_argument("--map", dest="map_path", default=None,
                        help="처음에 열 맵 JSON 경로 (기본값: maps/survival.json)")
    parser.add_argument("--port", type=int, default=8765,
                        help="로컬 웹 서버 포트 (기본값: 8765, 사용 중이면 자동 배정)")
    parser.add_argument("--no-browser", action="store_true",
                        help="브라우저를 자동으로 열지 않고 주소만 출력")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        editor = MapEditor(initial_path=args.map_path)
    except (ValueError, MapFormatError) as exc:
        print(f"맵을 불러올 수 없습니다: {exc}", file=sys.stderr)
        return 1

    server = create_server(editor, port=args.port)
    host, actual_port = server.server_address
    url = f"http://{host}:{actual_port}/"
    print(f"PicoStein 맵 에디터 실행 중: {url}")
    print("종료하려면 Ctrl+C를 누르거나 에디터 상단의 종료 버튼을 사용하세요.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
