"""Shared survival map format, loader, and validator for the game and editor."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import json
from math import hypot, isfinite, pi
from pathlib import Path
import sys
from typing import Any, Literal

from combat import EnemyCombat
from raycast import cast_wall
from survival import BOSS_SPAWN_TILE, SPAWN_TILES, SURVIVAL_MAP, Wave, WaveDirector, build_wave
from world import ENEMY_RADIUS, World


PROJECT_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
MAPS_DIR = PROJECT_DIR / "maps"
DEFAULT_MAP_PATH = MAPS_DIR / "survival.json"
BOSS_MAP_PATH = MAPS_DIR / "adolf_survival.json"
MAP_VERSION = 1

WALL_TILE = "#"
FLOOR_TILE = "."
VALID_TILES = frozenset("#.DLX>HSAMP")
FACING_ORDER = ("E", "N", "W", "S")
FACING_ANGLES = {
    "E": 0.0,
    "N": pi / 2,
    "W": pi,
    "S": 3 * pi / 2,
}
DOOR_KEY_BY_TILE = {
    "D": "brass",
    "L": "rifle",
    "X": "exit",
}
VALID_REWARD_KEYS = (None, "brass", "rifle", "exit")

Severity = Literal["format", "rule", "warning"]


class MapFormatError(ValueError):
    """Raised when a map JSON file cannot be parsed into a MapData object."""


@dataclass(frozen=True)
class WaveSpec:
    soldiers: int = 4
    dogs: int = 0
    veterans: int = 0
    interval: float = 3.0
    max_alive: int = 4
    reward_key: str | None = None
    bosses: int = 0

    @property
    def total_enemies(self) -> int:
        return self.soldiers + self.dogs + self.veterans + self.bosses

    def to_wave(self) -> Wave:
        return build_wave(
            self.soldiers,
            self.dogs,
            self.veterans,
            self.interval,
            self.max_alive,
            reward_key=self.reward_key,
            bosses=self.bosses,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "soldiers": self.soldiers,
            "dogs": self.dogs,
            "veterans": self.veterans,
            "bosses": self.bosses,
            "interval": round(self.interval, 3),
            "max_alive": self.max_alive,
            "reward_key": self.reward_key,
        }

    @classmethod
    def from_dict(cls, raw: Any, index: int = 0) -> "WaveSpec":
        if not isinstance(raw, dict):
            raise MapFormatError(f"waves[{index}] 항목은 객체여야 합니다.")

        def _parse_int(key: str, default: int) -> int:
            val = raw.get(key, default)
            if not isinstance(val, int) or isinstance(val, bool):
                raise MapFormatError(f"waves[{index}].{key}은 정수여야 합니다.")
            return val

        soldiers = _parse_int("soldiers", 0)
        dogs = _parse_int("dogs", 0)
        veterans = _parse_int("veterans", 0)
        bosses = _parse_int("bosses", 0)
        max_alive = _parse_int("max_alive", 1)

        raw_interval = raw.get("interval", 2.0)
        if not isinstance(raw_interval, (int, float)) or isinstance(raw_interval, bool):
            raise MapFormatError(f"waves[{index}].interval은 숫자여야 합니다.")
        interval = float(raw_interval)

        reward_key = raw.get("reward_key", None)
        if reward_key == "":
            reward_key = None
        if reward_key is not None and not isinstance(reward_key, str):
            raise MapFormatError(f"waves[{index}].reward_key는 문자열 또는 null이어야 합니다.")

        return cls(
            soldiers=soldiers,
            dogs=dogs,
            veterans=veterans,
            interval=interval,
            max_alive=max_alive,
            reward_key=reward_key,
            bosses=bosses,
        )


def default_waves() -> tuple[WaveSpec, ...]:
    """Return the built-in 7 survival waves."""
    return (
        WaveSpec(4, 0, 0, 3.0, 4, None),
        WaveSpec(5, 1, 0, 2.6, 5, "brass"),
        WaveSpec(5, 2, 1, 2.3, 6, "rifle"),
        WaveSpec(6, 2, 2, 2.0, 8, None),
        WaveSpec(6, 3, 2, 1.9, 8, None),
        WaveSpec(7, 2, 3, 1.8, 9, None),
        WaveSpec(4, 2, 2, 1.7, 10, "exit", bosses=1),
    )


@dataclass(frozen=True)
class PlayerStart:
    tile: tuple[int, int] = (2, 4)
    facing: str = "E"

    @property
    def x(self) -> float:
        return self.tile[0] + 0.5

    @property
    def y(self) -> float:
        return self.tile[1] + 0.5

    @property
    def angle(self) -> float:
        return FACING_ANGLES[self.facing]


@dataclass(frozen=True)
class MapData:
    """Survival map stored in game order (y=0 at bottom, y=height-1 at top)."""

    tiles: tuple[str, ...]
    player_start: PlayerStart
    spawn_tiles: tuple[tuple[int, int], ...]
    version: int = MAP_VERSION
    waves: tuple[WaveSpec, ...] = field(default_factory=default_waves)
    boss_spawn: tuple[int, int] | None = None

    @property
    def width(self) -> int:
        return len(self.tiles[0]) if self.tiles else 0

    @property
    def height(self) -> int:
        return len(self.tiles)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= y < self.height and 0 <= x < len(self.tiles[y])

    def tile_at(self, x: int, y: int) -> str:
        return self.tiles[y][x]

    def top_down_rows(self) -> tuple[str, ...]:
        """Return tile strings ordered from top (y=height-1) to bottom (y=0)."""
        return tuple(reversed(self.tiles))

    def build_waves(self) -> tuple[Wave, ...]:
        return tuple(spec.to_wave() for spec in self.waves)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "tiles": list(self.top_down_rows()),
            "player_start": {
                "tile": [self.player_start.tile[0], self.player_start.tile[1]],
                "facing": self.player_start.facing,
            },
            "spawn_tiles": [[x, y] for x, y in self.spawn_tiles],
            "boss_spawn": [self.boss_spawn[0], self.boss_spawn[1]] if self.boss_spawn is not None else None,
            "waves": [wave.to_dict() for wave in self.waves],
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "MapData":
        if not isinstance(raw, dict):
            raise MapFormatError("맵 JSON 루트는 객체여야 합니다.")

        version = raw.get("version", MAP_VERSION)
        if not isinstance(version, int) or isinstance(version, bool):
            raise MapFormatError("version 필드는 정수여야 합니다.")

        raw_tiles = raw.get("tiles")
        if not isinstance(raw_tiles, list) or not all(isinstance(row, str) for row in raw_tiles):
            raise MapFormatError("tiles 필드는 문자열 목록이어야 합니다.")

        raw_start = raw.get("player_start")
        if not isinstance(raw_start, dict):
            raise MapFormatError("player_start 필드는 객체여야 합니다.")
        start_tile = _parse_coord(raw_start.get("tile"), "player_start.tile")
        facing = raw_start.get("facing", "E")
        if not isinstance(facing, str):
            raise MapFormatError("player_start.facing 필드는 문자열이어야 합니다.")

        raw_spawns = raw.get("spawn_tiles")
        if not isinstance(raw_spawns, list):
            raise MapFormatError("spawn_tiles 필드는 좌표 목록이어야 합니다.")
        spawn_tiles = tuple(
            _parse_coord(coord, f"spawn_tiles[{index}]")
            for index, coord in enumerate(raw_spawns)
        )

        if "waves" in raw and raw["waves"] is not None:
            raw_waves = raw["waves"]
            if not isinstance(raw_waves, list):
                raise MapFormatError("waves 필드는 라운드 목록이어야 합니다.")
            waves = tuple(
                WaveSpec.from_dict(item, index)
                for index, item in enumerate(raw_waves)
            )
        else:
            waves = default_waves()

        raw_boss_spawn = raw.get("boss_spawn", None)
        boss_spawn = (
            _parse_coord(raw_boss_spawn, "boss_spawn")
            if raw_boss_spawn is not None
            else None
        )

        # JSON lists rows top-to-bottom; game tiles store y=0 at the bottom.
        game_tiles = tuple(reversed(raw_tiles))
        return cls(
            tiles=game_tiles,
            player_start=PlayerStart(tile=start_tile, facing=facing),
            spawn_tiles=spawn_tiles,
            version=version,
            waves=waves,
            boss_spawn=boss_spawn,
        )


@dataclass(frozen=True)
class ValidationIssue:
    severity: Severity
    code: str
    message: str
    tiles: tuple[tuple[int, int], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "tiles": [[x, y] for x, y in self.tiles],
        }


@dataclass(frozen=True)
class ValidationReport:
    issues: tuple[ValidationIssue, ...]
    start_region: tuple[tuple[int, int], ...] = ()
    dead_spots: tuple[tuple[int, int], ...] = ()

    @property
    def format_errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "format")

    @property
    def rule_errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "rule")

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")

    @property
    def can_save(self) -> bool:
        return not self.format_errors

    @property
    def can_play(self) -> bool:
        return not self.format_errors and not self.rule_errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "can_save": self.can_save,
            "can_play": self.can_play,
            "format_error_count": len(self.format_errors),
            "rule_error_count": len(self.rule_errors),
            "warning_count": len(self.warnings),
            "issues": [issue.to_dict() for issue in self.issues],
            "start_region": [[x, y] for x, y in self.start_region],
            "dead_spots": [[x, y] for x, y in self.dead_spots],
        }


def _parse_coord(value: Any, label: str) -> tuple[int, int]:
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 2
        or any(not isinstance(part, int) or isinstance(part, bool) for part in value)
    ):
        raise MapFormatError(f"{label}은 정수 2개 [x, y]여야 합니다.")
    return int(value[0]), int(value[1])


def default_survival_map() -> MapData:
    """Build MapData from the built-in survival map constants."""
    return MapData(
        tiles=SURVIVAL_MAP,
        player_start=PlayerStart(tile=(2, 4), facing="E"),
        spawn_tiles=SPAWN_TILES,
        version=MAP_VERSION,
        boss_spawn=BOSS_SPAWN_TILE,
    )


def boss_only_map() -> MapData:
    """Build a dedicated Boss-Only arena map with immediate weapon/supply pickups."""
    rows_top_down = (
        "###############",
        "#.............#",
        "#..#...M...#..#",
        "#..#.......#..#",
        "#.............#",
        "#.....###.....#",
        "#.............#",
        "#..A.......P..#",
        "#..#..H.S..#..#",
        "#..#.......#..#",
        "##....M.......#",
        "#>X...........#",
        "###############",
    )
    return MapData(
        tiles=tuple(reversed(rows_top_down)),
        player_start=PlayerStart(tile=(7, 3), facing="N"),
        spawn_tiles=((4, 6), (10, 6), (7, 9), (2, 8), (12, 8), (2, 10), (12, 10)),
        version=MAP_VERSION,
        waves=(WaveSpec(soldiers=0, dogs=0, veterans=0, interval=1.5, max_alive=2, reward_key="exit", bosses=1),),
        boss_spawn=(7, 7),
    )


def create_blank_map(width: int = 21, height: int = 15) -> MapData:
    """Create a minimal bordered floor template for starting a new map."""
    if width < 3 or height < 3:
        raise ValueError("맵 크기는 최소 3×3 이상이어야 합니다.")
    top_bottom = WALL_TILE * width
    middle = WALL_TILE + FLOOR_TILE * (width - 2) + WALL_TILE
    tiles = (top_bottom,) + (middle,) * (height - 2) + (top_bottom,)
    return MapData(
        tiles=tiles,
        player_start=PlayerStart(tile=(2, 2), facing="E"),
        spawn_tiles=((min(width - 2, 6), 2),),
        version=MAP_VERSION,
    )


def load_map(path: str | Path) -> MapData:
    map_path = Path(path)
    try:
        text = map_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MapFormatError(f"맵 파일을 읽을 수 없습니다: {map_path} ({exc})") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MapFormatError(f"JSON 구문 오류: {exc}") from exc
    return MapData.from_dict(raw)


def save_map(map_data: MapData, path: str | Path) -> Path:
    map_path = Path(path)
    map_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(map_data.to_dict(), indent=2, ensure_ascii=False) + "\n"
    map_path.write_text(payload, encoding="utf-8")
    return map_path


def find_tiles(map_data: MapData, target: str) -> tuple[tuple[int, int], ...]:
    return tuple(
        (x, y)
        for y, row in enumerate(map_data.tiles)
        for x, tile in enumerate(row)
        if tile == target
    )


def reachable_tiles(
    map_data: MapData,
    start: tuple[int, int],
    open_keys: set[str],
) -> set[tuple[int, int]]:
    """Breadth-first search of tiles reachable from start given unlocked keys."""
    if not map_data.in_bounds(*start):
        return set()

    def is_blocked(x: int, y: int) -> bool:
        if not map_data.in_bounds(x, y):
            return True
        tile = map_data.tile_at(x, y)
        if tile == WALL_TILE:
            return True
        door_key = DOOR_KEY_BY_TILE.get(tile)
        if door_key is not None and door_key not in open_keys:
            return True
        return False

    if is_blocked(*start):
        return set()

    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if (nx, ny) not in seen and not is_blocked(nx, ny):
                seen.add((nx, ny))
                queue.append((nx, ny))
    return seen


def valid_spawns_for_tile(
    world: World,
    spawn_tiles: tuple[tuple[int, int], ...],
    tile_x: int,
    tile_y: int,
) -> tuple[tuple[int, int], ...]:
    """Return spawn tiles that satisfy WaveDirector's distance and LOS rules from a tile center."""
    px, py = tile_x + 0.5, tile_y + 0.5
    if world.blocks_tile(tile_x, tile_y):
        return ()

    valid: list[tuple[int, int]] = []
    for sx, sy in spawn_tiles:
        x, y = sx + 0.5, sy + 0.5
        dx, dy = px - x, py - y
        distance = hypot(dx, dy)
        if not (WaveDirector.MIN_SPAWN_DISTANCE <= distance <= EnemyCombat.RANGE):
            continue
        if not world._can_stand(x, y, ENEMY_RADIUS):
            continue
        if cast_wall(world, x, y, dx / distance, dy / distance, distance) is not None:
            continue
        valid.append((sx, sy))
    return tuple(valid)


def validate_map(map_data: MapData) -> ValidationReport:
    """Run format, gameplay-rule, and spawn-coverage checks on a map."""
    issues: list[ValidationIssue] = []

    # 1. Format checks (block saving).
    if map_data.version != MAP_VERSION:
        issues.append(ValidationIssue(
            "format",
            "unsupported_version",
            f"지원하지 않는 맵 버전입니다: {map_data.version} (지원 버전: {MAP_VERSION}).",
        ))

    if map_data.height < 3:
        issues.append(ValidationIssue(
            "format",
            "invalid_height",
            f"맵 높이는 최소 3칸 이상이어야 합니다(현재 {map_data.height}칸).",
        ))
        return ValidationReport(tuple(issues))

    width = len(map_data.tiles[0])
    if width < 3 or any(len(row) != width for row in map_data.tiles):
        issues.append(ValidationIssue(
            "format",
            "non_rectangular",
            "모든 행의 길이가 같고 너비가 3칸 이상인 직사각형 격자여야 합니다.",
        ))
        return ValidationReport(tuple(issues))

    unknown_tiles = tuple(
        (x, y)
        for y, row in enumerate(map_data.tiles)
        for x, tile in enumerate(row)
        if tile not in VALID_TILES
    )
    if unknown_tiles:
        bad_chars = "".join(sorted({map_data.tile_at(x, y) for x, y in unknown_tiles}))
        issues.append(ValidationIssue(
            "format",
            "unknown_tile",
            f"알 수 없는 타일 문자가 있습니다: {bad_chars}",
            unknown_tiles,
        ))

    border_breaks = tuple(
        (x, y)
        for y in range(map_data.height)
        for x in range(width)
        if (x in (0, width - 1) or y in (0, map_data.height - 1))
        and map_data.tile_at(x, y) != WALL_TILE
    )
    if border_breaks:
        issues.append(ValidationIssue(
            "format",
            "open_border",
            f"바깥 테두리는 모두 벽('#')이어야 합니다({len(border_breaks)}칸 누락).",
            border_breaks,
        ))

    if map_data.player_start.facing not in FACING_ANGLES:
        issues.append(ValidationIssue(
            "format",
            "invalid_facing",
            f"시작 방향은 E, N, W, S 중 하나여야 합니다(현재: {map_data.player_start.facing}).",
            (map_data.player_start.tile,) if map_data.in_bounds(*map_data.player_start.tile) else (),
        ))

    sx, sy = map_data.player_start.tile
    if not map_data.in_bounds(sx, sy):
        issues.append(ValidationIssue(
            "format",
            "start_out_of_bounds",
            f"플레이어 시작점 ({sx}, {sy})이 맵 범위를 벗어났습니다.",
        ))
    elif map_data.tile_at(sx, sy) != FLOOR_TILE:
        issues.append(ValidationIssue(
            "format",
            "start_not_floor",
            f"플레이어 시작점 ({sx}, {sy})은 일반 바닥('.') 위에 있어야 합니다.",
            ((sx, sy),),
        ))

    if not map_data.spawn_tiles:
        issues.append(ValidationIssue(
            "format",
            "no_spawns",
            "적 등장 지점이 최소 1곳 이상 필요합니다.",
        ))
    else:
        seen_spawns: set[tuple[int, int]] = set()
        duplicate_spawns: list[tuple[int, int]] = []
        oob_spawns: list[tuple[int, int]] = []
        bad_floor_spawns: list[tuple[int, int]] = []
        overlap_start: list[tuple[int, int]] = []

        for coord in map_data.spawn_tiles:
            if coord in seen_spawns:
                duplicate_spawns.append(coord)
                continue
            seen_spawns.add(coord)
            if not map_data.in_bounds(*coord):
                oob_spawns.append(coord)
                continue
            if coord == map_data.player_start.tile:
                overlap_start.append(coord)
            if map_data.tile_at(*coord) != FLOOR_TILE:
                bad_floor_spawns.append(coord)

        if duplicate_spawns:
            issues.append(ValidationIssue(
                "format",
                "duplicate_spawn",
                f"중복된 적 등장 지점이 {len(duplicate_spawns)}곳 있습니다.",
                tuple(c for c in duplicate_spawns if map_data.in_bounds(*c)),
            ))
        if oob_spawns:
            issues.append(ValidationIssue(
                "format",
                "spawn_out_of_bounds",
                f"맵 범위를 벗어난 적 등장 지점이 {len(oob_spawns)}곳 있습니다.",
            ))
        if overlap_start:
            issues.append(ValidationIssue(
                "format",
                "spawn_on_start",
                "적 등장 지점은 플레이어 시작점과 겹칠 수 없습니다.",
                tuple(overlap_start),
            ))
        if bad_floor_spawns:
            issues.append(ValidationIssue(
                "format",
                "spawn_not_floor",
                f"적 등장 지점은 일반 바닥('.') 위에 있어야 합니다({len(bad_floor_spawns)}곳).",
                tuple(bad_floor_spawns),
            ))

    if map_data.boss_spawn is not None:
        bx, by = map_data.boss_spawn
        if not map_data.in_bounds(bx, by):
            issues.append(ValidationIssue(
                "format",
                "boss_spawn_out_of_bounds",
                f"보스 등장 지점 ({bx}, {by})이 맵 범위를 벗어났습니다.",
            ))
        elif (bx, by) == map_data.player_start.tile:
            issues.append(ValidationIssue(
                "format",
                "boss_spawn_on_start",
                "보스 등장 지점은 플레이어 시작점과 겹칠 수 없습니다.",
                ((bx, by),),
            ))
        elif map_data.tile_at(bx, by) not in (WALL_TILE, FLOOR_TILE):
            issues.append(ValidationIssue(
                "format",
                "boss_spawn_invalid_tile",
                "보스 등장 지점은 벽('#') 또는 일반 바닥('.') 위에 놓아야 합니다.",
                ((bx, by),),
            ))

    if not map_data.waves:
        issues.append(ValidationIssue(
            "format",
            "no_waves",
            "라운드가 최소 1개 이상 필요합니다.",
        ))
    else:
        for index, wave in enumerate(map_data.waves, start=1):
            if wave.soldiers < 0 or wave.dogs < 0 or wave.veterans < 0 or wave.bosses < 0:
                issues.append(ValidationIssue(
                    "format",
                    "negative_enemy_count",
                    f"{index}라운드 적 수는 0 이상이어야 합니다.",
                ))
            elif wave.total_enemies < 1:
                issues.append(ValidationIssue(
                    "format",
                    "empty_wave",
                    f"{index}라운드에 적이 최소 1명 이상 필요합니다.",
                ))
            if not isfinite(wave.interval) or wave.interval <= 0:
                issues.append(ValidationIssue(
                    "format",
                    "invalid_wave_interval",
                    f"{index}라운드 등장 간격은 0보다 커야 합니다.",
                ))
            if wave.max_alive < 1:
                issues.append(ValidationIssue(
                    "format",
                    "invalid_wave_max_alive",
                    f"{index}라운드 동시 생존 상한은 1 이상이어야 합니다.",
                ))
            if wave.reward_key not in VALID_REWARD_KEYS:
                issues.append(ValidationIssue(
                    "format",
                    "invalid_reward_key",
                    f"{index}라운드의 보상 열쇠가 올바르지 않습니다: {wave.reward_key}",
                ))

    if any(issue.severity == "format" for issue in issues):
        return ValidationReport(tuple(issues))

    # 2. Gameplay rule checks (allow draft save, block playtest/game start).
    exits = find_tiles(map_data, ">")
    exit_doors = find_tiles(map_data, "X")

    if len(exits) != 1:
        issues.append(ValidationIssue(
            "rule",
            "exit_count",
            f"탈출 칸('>')은 정확히 1개 배치해야 합니다(현재 {len(exits)}개).",
            exits,
        ))

    if len(exit_doors) < 1:
        issues.append(ValidationIssue(
            "rule",
            "exit_door_count",
            "출구 문('X')은 최소 1개 이상 배치해야 합니다.",
        ))

    if not any(wave.reward_key == "exit" for wave in map_data.waves):
        issues.append(ValidationIssue(
            "rule",
            "missing_exit_key_reward",
            "탈출 열쇠('exit')를 보상으로 주는 라운드가 최소 1개 필요합니다.",
        ))

    start = map_data.player_start.tile
    region_closed = reachable_tiles(map_data, start, set())
    region_before_exit = reachable_tiles(map_data, start, {"brass", "rifle"})
    region_all = reachable_tiles(map_data, start, {"brass", "rifle", "exit"})

    if exits:
        leaked = tuple(t for t in exits if t in region_before_exit)
        if leaked:
            issues.append(ValidationIssue(
                "rule",
                "exit_not_locked",
                "출구 문('X')을 열지 않고도 탈출 칸('>')에 도달할 수 있습니다.",
                leaked,
            ))
        missing = tuple(t for t in exits if t not in region_all)
        if missing:
            issues.append(ValidationIssue(
                "rule",
                "exit_unreachable",
                "출구 문('X')을 열어도 탈출 칸('>')에 도달할 수 없습니다.",
                missing,
            ))

    # Wave 1 spawn availability & dead-spot analysis (all doors closed).
    world = World.from_map(map_data)
    start_region_sorted = tuple(sorted(region_closed))
    start_spawns = tuple(coord for coord in map_data.spawn_tiles if coord in region_closed)
    dead_spots: list[tuple[int, int]] = []
    valid_tile_count = 0
    start_tile_has_spawn = False

    if not start_spawns:
        issues.append(ValidationIssue(
            "rule",
            "no_start_region_spawns",
            "문을 모두 닫은 상태에서 시작 구역에 연결된 적 등장 지점이 없습니다.",
            (start,),
        ))
        dead_spots = list(start_region_sorted)
    else:
        for tx, ty in start_region_sorted:
            if valid_spawns_for_tile(world, start_spawns, tx, ty):
                valid_tile_count += 1
                if (tx, ty) == start:
                    start_tile_has_spawn = True
            else:
                dead_spots.append((tx, ty))

        if valid_tile_count == 0:
            issues.append(ValidationIssue(
                "rule",
                "no_wave1_spawn_sight",
                "시작 구역의 어떤 바닥에서도 첫 웨이브 등장 조건(거리 3.4~6.0칸·시야 확보)을 만족하는 후보가 없습니다.",
                start_spawns,
            ))
        else:
            # 3. Warnings (save & play allowed).
            if not start_tile_has_spawn:
                issues.append(ValidationIssue(
                    "warning",
                    "start_tile_blind",
                    "플레이어 시작 칸에서는 첫 웨이브 등장 조건을 만족하는 후보가 보이지 않습니다.",
                    (start,),
                ))
            if dead_spots:
                issues.append(ValidationIssue(
                    "warning",
                    "spawn_dead_spots",
                    f"시작 구역에 첫 웨이브 적 등장 사각지대가 {len(dead_spots)}칸 있습니다.",
                    tuple(dead_spots),
                ))

    unreachable_spawns = tuple(coord for coord in map_data.spawn_tiles if coord not in region_before_exit)
    if unreachable_spawns:
        issues.append(ValidationIssue(
            "warning",
            "unreachable_spawns",
            f"출구 문('X')을 제외한 문을 모두 열어도 닿지 않는 구역에 등장 후보가 {len(unreachable_spawns)}곳 있습니다.",
            unreachable_spawns,
        ))

    if map_data.boss_spawn is not None:
        bx, by = map_data.boss_spawn
        if map_data.tile_at(bx, by) == WALL_TILE:
            neighbors = ((bx - 1, by), (bx + 1, by), (bx, by - 1), (bx, by + 1))
            if not any(n in region_before_exit for n in neighbors):
                issues.append(ValidationIssue(
                    "warning",
                    "boss_spawn_isolated",
                    "보스 벽 돌파 지점이 플레이어가 도달 가능한 구역과 맞닿아 있지 않습니다.",
                    ((bx, by),),
                ))
            if exits:
                breached_rows = list(map_data.tiles)
                breached_rows[by] = breached_rows[by][:bx] + FLOOR_TILE + breached_rows[by][bx + 1:]
                breached_map = MapData(
                    tiles=tuple(breached_rows),
                    player_start=map_data.player_start,
                    spawn_tiles=map_data.spawn_tiles,
                    version=map_data.version,
                    waves=map_data.waves,
                    boss_spawn=None,
                )
                breached_before_exit = reachable_tiles(breached_map, start, {"brass", "rifle"})
                if any(t in breached_before_exit for t in exits):
                    issues.append(ValidationIssue(
                        "rule",
                        "boss_breach_leaks_exit",
                        "보스가 벽을 뚫고 나올 때 출구 문('X') 없이 탈출 칸('>')이 열립니다.",
                        ((bx, by),),
                    ))
        elif (bx, by) not in region_before_exit:
            issues.append(ValidationIssue(
                "warning",
                "boss_spawn_unreachable",
                "보스 등장 지점이 플레이어가 도달할 수 없는 구역에 있습니다.",
                ((bx, by),),
            ))

    return ValidationReport(
        issues=tuple(issues),
        start_region=start_region_sorted,
        dead_spots=tuple(dead_spots),
    )
