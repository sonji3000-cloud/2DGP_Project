"""Timed enemy spawning and progression for the survival test map."""

from dataclasses import dataclass
from enum import Enum, auto
from math import atan2, cos, hypot, radians, sin

from combat import EnemyCombat
from raycast import cast_wall
from world import Enemy, GuardDog, HitlerBoss, VeteranSoldier, World


# D opens the shotgun area, L opens the rifle room, and X guards the exit tile (>).
SURVIVAL_MAP = tuple(reversed((
    "#####################",
    "#.........#....#....#",
    "#.........#....#....#",
    "#.........#....#.S..#",
    "#.........#....#....#",
    "#...#.....#....#....#",
    "#...#.###.#....L....#",
    "#...#.....#....#....#",
    "#.........####.#....#",
    "#.........#..H.######",
    "#.........D.........#",
    "#.........#.......A.#",
    "##..#.....####......#",
    "#>X.......#.........#",
    "#####################",
)))
SPAWN_TILES = (
    (8, 4), (2, 9), (3, 6), (3, 10), (1, 8), (4, 3), (4, 13), (9, 3),
    (9, 13), (8, 5), (9, 10), (8, 1),
    (14, 4), (14, 7), (14, 11), (19, 1), (16, 2), (11, 13), (13, 9),
    (12, 4), (16, 1), (16, 3), (17, 1),
    (19, 7), (16, 12), (16, 9), (16, 13), (19, 9),
)
# Dedicated interior wall tile that the boss bursts through on entrance.
BOSS_SPAWN_TILE = (7, 8)
_UNSET = object()


class WavePhase(Enum):
    PREPARING = auto()
    ACTIVE = auto()
    COMPLETE = auto()


@dataclass(frozen=True)
class Wave:
    enemies: tuple[type[Enemy], ...]
    interval: float
    max_alive: int
    reward_key: str | None
    bosses: tuple[type[Enemy], ...] = ()


def build_wave(soldiers: int, dogs: int, veterans: int, interval: float, max_alive: int,
               reward_key: str | None = None, bosses: int = 0) -> Wave:
    groups = ((Enemy, soldiers), (GuardDog, dogs), (VeteranSoldier, veterans))
    roster = tuple(kind for i in range(max(soldiers, dogs, veterans))
                   for kind, count in groups if i < count)
    boss_roster = (HitlerBoss,) * bosses
    return Wave(roster, interval, max_alive, reward_key, boss_roster)


_wave = build_wave


WAVES = (
    build_wave(4, 0, 0, 3.0, 4),
    build_wave(5, 1, 0, 2.6, 5, reward_key="brass"),
    build_wave(5, 2, 1, 2.3, 6, reward_key="rifle"),
    build_wave(6, 2, 2, 2.0, 8),
    build_wave(6, 3, 2, 1.9, 8),
    build_wave(7, 2, 3, 1.8, 9),
    build_wave(4, 2, 2, 1.7, 10, reward_key="exit", bosses=1),
)


class WaveDirector:
    START_DELAY = 3.0
    BREAK_TIME = 4.0
    BOSS_WARNING_TIME = 2.0
    FRONT_WALL_SCREEN_RANGE = 5.2
    RETRY_DELAY = 0.25
    MIN_SPAWN_DISTANCE = 3.4

    def __init__(
        self,
        world: World,
        spawn_tiles: tuple[tuple[int, int], ...] | None = None,
        waves: tuple[Wave, ...] | None = None,
        boss_spawn: tuple[int, int] | None | object = _UNSET,
    ) -> None:
        self.world = world
        self._spawn_tiles = tuple(spawn_tiles) if spawn_tiles is not None else None
        self._waves = tuple(waves) if waves is not None else None
        if boss_spawn is _UNSET:
            self._boss_spawn: tuple[int, int] | None = BOSS_SPAWN_TILE if spawn_tiles is None else None
        else:
            self._boss_spawn = tuple(boss_spawn) if boss_spawn is not None else None
        self.number = 1
        self.phase = WavePhase.PREPARING
        self.wait = self.START_DELAY
        self._spawned = 0
        self._bosses_spawned = 0
        self._boss_announced = False
        self._pending_boss_tile: tuple[int, int] | None = None
        self._next_spawn = 0

    @property
    def spawn_tiles(self) -> tuple[tuple[int, int], ...]:
        return self._spawn_tiles if self._spawn_tiles is not None else SPAWN_TILES

    @property
    def boss_spawn(self) -> tuple[int, int] | None:
        return self._boss_spawn

    @property
    def waves(self) -> tuple[Wave, ...]:
        return self._waves if self._waves is not None else WAVES

    @property
    def total(self) -> int:
        return len(self.waves)

    @property
    def _current(self) -> Wave:
        return self.waves[self.number - 1]

    @property
    def alive(self) -> int:
        return sum(enemy.alive for enemy in self.world.enemies)

    @property
    def remaining(self) -> int:
        return (len(self._current.enemies) - self._spawned
                + len(self._current.bosses) - self._bosses_spawned
                + self.alive)

    @property
    def boss_incoming(self) -> bool:
        return (self.phase is WavePhase.ACTIVE and self._boss_announced
                and self._bosses_spawned < len(self._current.bosses))

    @property
    def escaped(self) -> bool:
        return (self.phase is WavePhase.COMPLETE and self.world.player.health > 0
                and self.world.player_at_exit)

    def update(self, dt: float) -> None:
        if self.phase is WavePhase.COMPLETE or self.world.player.health == 0:
            return

        if self.phase is WavePhase.ACTIVE and self.remaining == 0:
            if self._current.reward_key is not None:
                self.world.drop_wave_key(self._current.reward_key)
            if self.number == self.total:
                self.phase = WavePhase.COMPLETE
            else:
                self.number += 1
                self._spawned = 0
                self._bosses_spawned = 0
                self._boss_announced = False
                self._pending_boss_tile = None
                self.wait = self.BREAK_TIME
                self.phase = WavePhase.PREPARING
            return

        self.wait = max(0.0, self.wait - dt)
        self._update_breach_warning()
        if self.wait > 1e-9:
            return
        if self.phase is WavePhase.PREPARING:
            self.world.enemies[:] = [enemy for enemy in self.world.enemies if enemy.alive]
            self.phase = WavePhase.ACTIVE

        wave = self._current
        if self._spawned < len(wave.enemies):
            if self.alive < wave.max_alive and self._spawn(wave.enemies[self._spawned]):
                self._spawned += 1
                self.wait = wave.interval
            else:
                # Try again later without queuing any missed spawns.
                self.wait = self.RETRY_DELAY
            return

        if self._bosses_spawned < len(wave.bosses):
            if not self._boss_announced:
                if self.alive > 0:
                    return
                self._boss_announced = True
                self._pending_boss_tile = self._pick_front_wall()
                self.world.enemies[:] = [enemy for enemy in self.world.enemies if enemy.alive]
                self.world.show_message(f"BOSS APPROACHING - {HitlerBoss.NAME}", duration=2.5)
                self.wait = self.BOSS_WARNING_TIME
                self._update_breach_warning()
                return
            if self.alive < wave.max_alive and self._spawn_boss(wave.bosses[self._bosses_spawned]):
                self._bosses_spawned += 1
                self._pending_boss_tile = None
                spawned_boss = self.world.enemies[-1]
                spawned_boss.has_spotted_player = True
                if self._bosses_spawned == 1:
                    self.world.emit_sound(HitlerBoss.SPOTTED_SOUND)
                self.wait = wave.interval
            else:
                self.wait = self.RETRY_DELAY

    def _is_safe_breach_wall(self, tx: int, ty: int) -> bool:
        world = self.world
        if not (0 <= tx < world.width and 0 <= ty < world.height):
            return False
        if world.tiles[ty][tx] != "#":
            return False
        if world.exit_tile is not None:
            ex, ey = world.exit_tile
            if abs(tx - ex) + abs(ty - ey) <= 1:
                return False
        return any(
            not world.blocks_tile(nx, ny)
            for nx, ny in ((tx + 1, ty), (tx - 1, ty), (tx, ty + 1), (tx, ty - 1))
        )

    def _pick_front_wall(self) -> tuple[int, int] | None:
        """Pick the wall tile directly in front of the player's view for the boss to breach."""
        player = self.world.player
        straight = cast_wall(self.world, player.x, player.y, cos(player.angle), sin(player.angle))
        straight_tile: tuple[int, int] | None = None
        if straight is not None and self._is_safe_breach_wall(straight.tile_x, straight.tile_y):
            straight_tile = (straight.tile_x, straight.tile_y)
            if straight.distance <= self.FRONT_WALL_SCREEN_RANGE:
                return straight_tile

        # Check forward cone for an on-screen wall if straight ahead is a door or very far.
        best_near: tuple[float, tuple[int, int]] | None = None
        for deg in (10, -10, 20, -20, 32, -32):
            angle = player.angle + radians(deg)
            hit = cast_wall(self.world, player.x, player.y, cos(angle), sin(angle))
            if hit is None or hit.distance > self.FRONT_WALL_SCREEN_RANGE:
                continue
            if self._is_safe_breach_wall(hit.tile_x, hit.tile_y):
                if best_near is None or hit.distance < best_near[0]:
                    best_near = (hit.distance, (hit.tile_x, hit.tile_y))
        if best_near is not None:
            return best_near[1]

        if straight_tile is not None:
            return straight_tile

        # Wide fallback sweep if the narrow forward cone only saw doors.
        for deg in (10, -10, 20, -20, 35, -35, 50, -50, 70, -70, 90, -90, 120, -120, 150, -150, 180):
            angle = player.angle + radians(deg)
            hit = cast_wall(self.world, player.x, player.y, cos(angle), sin(angle))
            if hit is not None and self._is_safe_breach_wall(hit.tile_x, hit.tile_y):
                return (hit.tile_x, hit.tile_y)

        return self._boss_spawn

    def _update_breach_warning(self) -> None:
        target = self._pending_boss_tile
        if not self.boss_incoming or target is None:
            if self.world.breach_warning_tile is not None:
                self.world.set_breach_warning(None, 0.0)
            return
        tx, ty = target
        if 0 <= tx < self.world.width and 0 <= ty < self.world.height and self.world.tiles[ty][tx] == "#":
            progress = 1.0 - (self.wait / self.BOSS_WARNING_TIME if self.BOSS_WARNING_TIME > 0 else 0.0)
            self.world.set_breach_warning((tx, ty), progress)
        elif self.world.breach_warning_tile is not None:
            self.world.set_breach_warning(None, 0.0)

    def _spawn_boss(self, enemy_type: type[Enemy]) -> bool:
        target = self._pending_boss_tile or self._pick_front_wall() or self._boss_spawn
        if target is None:
            return self._spawn(enemy_type)
        tx, ty = target
        if not (0 <= tx < self.world.width and 0 <= ty < self.world.height):
            return self._spawn(enemy_type)

        breached = False
        if self.world.tiles[ty][tx] == "#":
            breached = self.world.breach_wall(tx, ty)

        player = self.world.player
        x, y = tx + 0.5, ty + 0.5
        enemy = enemy_type(x, y, angle=atan2(player.y - y, player.x - x))
        if not self.world.can_enemy_stand(enemy, x, y):
            # If a previous boss still occupies the breach tile, try an adjacent open tile.
            placed = False
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = tx + ox + 0.5, ty + oy + 0.5
                if self.world.can_enemy_stand(enemy, nx, ny):
                    enemy.x, enemy.y = nx, ny
                    enemy.angle = atan2(player.y - ny, player.x - nx)
                    placed = True
                    break
            if not placed:
                return False

        self.world.set_breach_warning(None, 0.0)
        self.world.enemies.append(enemy)
        if breached:
            self.world.show_message(f"{enemy.NAME} BREACHED THE WALL!", duration=2.8)
        return True

    def _spawn(self, enemy_type: type[Enemy]) -> bool:
        spawns = self.spawn_tiles
        if not spawns:
            return False
        player = self.world.player
        for offset in range(len(spawns)):
            index = (self._next_spawn + offset) % len(spawns)
            tile_x, tile_y = spawns[index]
            x, y = tile_x + 0.5, tile_y + 0.5
            dx, dy = player.x - x, player.y - y
            distance = hypot(dx, dy)
            if not self.MIN_SPAWN_DISTANCE <= distance <= EnemyCombat.RANGE:
                continue
            enemy = enemy_type(x, y, angle=atan2(dy, dx))
            if not self.world.can_enemy_stand(enemy, x, y):
                continue
            # A clear path also lets the current AI notice the player immediately.
            if cast_wall(self.world, x, y, dx / distance, dy / distance, distance) is not None:
                continue
            self.world.enemies.append(enemy)
            self._next_spawn = (index + 1) % len(spawns)
            return True
        return False
