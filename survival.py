"""Timed enemy spawning and progression for the survival test map."""

from dataclasses import dataclass
from enum import Enum, auto
from math import atan2, hypot

from combat import EnemyCombat
from raycast import cast_wall
from world import Enemy, GuardDog, VeteranSoldier, World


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


def build_wave(soldiers: int, dogs: int, veterans: int, interval: float, max_alive: int,
               reward_key: str | None = None) -> Wave:
    groups = ((Enemy, soldiers), (GuardDog, dogs), (VeteranSoldier, veterans))
    roster = tuple(kind for i in range(max(soldiers, dogs, veterans))
                   for kind, count in groups if i < count)
    return Wave(roster, interval, max_alive, reward_key)


_wave = build_wave


WAVES = (
    build_wave(4, 0, 0, 3.0, 4),
    build_wave(5, 1, 0, 2.6, 5, reward_key="brass"),
    build_wave(5, 2, 1, 2.3, 6, reward_key="rifle"),
    build_wave(6, 2, 2, 2.0, 8),
    build_wave(6, 3, 2, 1.9, 8),
    build_wave(7, 2, 3, 1.8, 9),
    build_wave(7, 4, 3, 1.7, 10, reward_key="exit"),
)


class WaveDirector:
    START_DELAY = 3.0
    BREAK_TIME = 4.0
    RETRY_DELAY = 0.25
    MIN_SPAWN_DISTANCE = 3.4

    def __init__(
        self,
        world: World,
        spawn_tiles: tuple[tuple[int, int], ...] | None = None,
        waves: tuple[Wave, ...] | None = None,
    ) -> None:
        self.world = world
        self._spawn_tiles = tuple(spawn_tiles) if spawn_tiles is not None else None
        self._waves = tuple(waves) if waves is not None else None
        self.number = 1
        self.phase = WavePhase.PREPARING
        self.wait = self.START_DELAY
        self._spawned = 0
        self._next_spawn = 0

    @property
    def spawn_tiles(self) -> tuple[tuple[int, int], ...]:
        return self._spawn_tiles if self._spawn_tiles is not None else SPAWN_TILES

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
        return len(self._current.enemies) - self._spawned + self.alive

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
                self.wait = self.BREAK_TIME
                self.phase = WavePhase.PREPARING
            return

        self.wait = max(0.0, self.wait - dt)
        if self.wait > 1e-9:
            return
        if self.phase is WavePhase.PREPARING:
            self.world.enemies[:] = [enemy for enemy in self.world.enemies if enemy.alive]
            self.phase = WavePhase.ACTIVE

        wave = self._current
        if self._spawned == len(wave.enemies):
            return
        if self.alive < wave.max_alive and self._spawn(wave.enemies[self._spawned]):
            self._spawned += 1
            self.wait = wave.interval
        else:
            # Try again later without queuing any missed spawns.
            self.wait = self.RETRY_DELAY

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
