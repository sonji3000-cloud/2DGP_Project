"""The map and gameplay state shared by both views."""

from dataclasses import dataclass, field
from math import ceil, floor, hypot


# The map is written from top to bottom. World y increases upwards.
TEST_MAP = tuple(reversed((
    "#############",
    "#......#....#",
    "#.K#...#....#",
    "#..#...#....#",
    "#......D....#",
    "#.....##....#",
    "#.....##....#",
    "#......#....#",
    "#############",
)))

PLAYER_RADIUS = 0.2
TARGET_RADIUS = 0.25


@dataclass
class Player:
    x: float = 2.5
    y: float = 4.5
    angle: float = 0.0
    keys: set[str] = field(default_factory=set)


@dataclass
class Door:
    x: int
    y: int
    key_id: str = "brass"
    is_open: bool = False


@dataclass
class KeyPickup:
    x: float
    y: float
    key_id: str = "brass"


@dataclass
class Target:
    x: float
    y: float
    hits: int = 0
    hit_flash: float = 0.0


@dataclass
class Bullet:
    x: float
    y: float
    dx: float
    dy: float
    range_left: float


@dataclass
class World:
    tiles: tuple[str, ...] = TEST_MAP
    player: Player = field(default_factory=Player)
    targets: list[Target] = field(default_factory=lambda: [
        Target(6.5, 4.5),
        Target(8.5, 2.5),
    ])
    bullets: list[Bullet] = field(default_factory=list)
    doors: dict[tuple[int, int], Door] = field(init=False)
    keys: list[KeyPickup] = field(init=False)
    message: str = ""
    message_time: float = 0.0

    def __post_init__(self) -> None:
        self.doors = {}
        self.keys = []
        for y, row in enumerate(self.tiles):
            for x, tile in enumerate(row):
                if tile == "D":
                    self.doors[x, y] = Door(x, y)
                elif tile == "K":
                    self.keys.append(KeyPickup(x + 0.5, y + 0.5))

    @property
    def width(self) -> int:
        return len(self.tiles[0])

    @property
    def height(self) -> int:
        return len(self.tiles)

    def blocks_tile(self, x: int, y: int) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return True
        door = self.doors.get((x, y))
        return self.tiles[y][x] == "#" or (door is not None and not door.is_open)

    def update(self, dt: float) -> None:
        self.message_time = max(0.0, self.message_time - dt)
        remaining = []
        for key in self.keys:
            if hypot(key.x - self.player.x, key.y - self.player.y) <= 0.4:
                self.player.keys.add(key.key_id)
                self._show_message("BRASS KEY PICKED UP")
            else:
                remaining.append(key)
        self.keys[:] = remaining

    def open_door(self, x: int, y: int) -> None:
        door = self.doors.get((x, y))
        if door is None or door.is_open:
            return
        if door.key_id not in self.player.keys:
            self._show_message("LOCKED - FIND THE BRASS KEY")
            return
        door.is_open = True
        self._show_message("DOOR OPENED")

    def _show_message(self, message: str) -> None:
        self.message = message
        self.message_time = 2.0

    def _can_stand(self, x: float, y: float) -> bool:
        for tile_y in range(floor(y - PLAYER_RADIUS), floor(y + PLAYER_RADIUS) + 1):
            for tile_x in range(floor(x - PLAYER_RADIUS), floor(x + PLAYER_RADIUS) + 1):
                if not self.blocks_tile(tile_x, tile_y):
                    continue
                nearest_x = max(tile_x, min(x, tile_x + 1))
                nearest_y = max(tile_y, min(y, tile_y + 1))
                if (x - nearest_x) ** 2 + (y - nearest_y) ** 2 < PLAYER_RADIUS ** 2:
                    return False
        return True

    def move_player(self, dx: float, dy: float) -> None:
        """Move in small steps and let an unblocked axis slide along walls."""
        steps = max(1, ceil(max(abs(dx), abs(dy)) / (PLAYER_RADIUS / 2)))
        step_x, step_y = dx / steps, dy / steps
        for _ in range(steps):
            x, y = self.player.x, self.player.y
            if step_x and self._can_stand(x + step_x, y):
                self.player.x += step_x
            if step_y and self._can_stand(self.player.x, y + step_y):
                self.player.y += step_y
