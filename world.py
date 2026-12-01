"""The map and gameplay state shared by both views."""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from math import ceil, floor, hypot, pi
from random import random


# The map is written from top to bottom. World y increases upwards.
# E/G/V mark enemies, S/H mark weapon pickups, and A marks shotgun shells.
TEST_MAP = tuple(reversed((
    "#####################",
    "#.........#.........#",
    "#.........#......E..#",
    "#.....E...#..E......#",
    "#.........#....#.##.#",
    "#..E#.....#.##.#....#",
    "#...#.###.#....#....#",
    "#...#.....#....#..E.#",
    "#.K....E..#..E.#....#",
    "#.........#..H...VA.#",
    "#.....E...DSG.E.....#",
    "#.........#....#....#",
    "#...#.....#....#.E..#",
    "#.........#.........#",
    "#####################",
)))

PLAYER_RADIUS = 0.2
ENEMY_RADIUS = 0.25
HEALTH_DROP_CHANCE = 0.25
KEY_NAMES = {"brass": "BRASS KEY", "rifle": "RIFLE ROOM KEY", "exit": "EXIT KEY"}


class SoundEffect(Enum):
    LUGER_FIRE = "luger_p08_fire.wav"
    LUGER_MAG_OUT = "luger_p08_mag_out.wav"
    LUGER_MAG_IN = "luger_p08_mag_in.wav"
    LUGER_ACTION = "luger_p08_action.wav"
    STG44_FIRE = "stg44_fire.wav"
    STG44_MAG_OUT = "stg44_mag_out.wav"
    STG44_MAG_IN = "stg44_mag_in.wav"
    STG44_ACTION = "stg44_action.wav"
    SHOTGUN_FIRE = "shotgun_fire.wav"
    SHOTGUN_RELOAD_OPEN = "shotgun_reload_open.wav"
    SHOTGUN_SHELL_IN = "shotgun_shell_in.wav"
    SHOTGUN_RELOAD_CLOSE = "shotgun_reload_close.wav"
    SOLDIER_FIRE = "enemy_soldier_fire.wav"
    VETERAN_FIRE = "enemy_veteran_fire.wav"
    SOLDIER_DEATH = "enemy_soldier_death.wav"
    SOLDIER_SPOTTED = "enemy_soldier_spotted.wav"
    GUARD_DOG_SPOTTED = "guard_dog_spotted.wav"
    GUARD_DOG_BITE = "guard_dog_bite.wav"
    GUARD_DOG_DEATH = "guard_dog_death.wav"
    FOOTSTEP_LEFT = "player_footstep_left.wav"
    FOOTSTEP_RIGHT = "player_footstep_right.wav"
    DOOR_OPEN = "door_open.wav"
    AMMO_PICKUP = "ammo_pickup.wav"
    HEALTH_PICKUP = "health_pickup.wav"
    KEY_PICKUP = "key_pickup.wav"
    WEAPON_PICKUP = "weapon_pickup.wav"


@dataclass
class Player:
    MAX_HEALTH = 100
    HIT_FLASH_TIME = 0.28

    x: float = 2.5
    y: float = 4.5
    angle: float = 0.0
    keys: set[str] = field(default_factory=set)
    health: int = MAX_HEALTH
    hit_flash: float = 0.0

    def take_damage(self, amount: int) -> None:
        if amount <= 0:
            return
        self.health = max(0, self.health - amount)
        self.hit_flash = self.HIT_FLASH_TIME

    def heal(self, amount: int) -> int:
        if self.health <= 0 or self.health >= self.MAX_HEALTH or amount <= 0:
            return 0
        recovered = min(amount, self.MAX_HEALTH - self.health)
        self.health += recovered
        return recovered

    def update(self, dt: float) -> None:
        self.hit_flash = max(0.0, self.hit_flash - dt)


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
class AmmoPickup:
    x: float
    y: float
    amount: int = 8


@dataclass
class HealthPickup:
    x: float
    y: float
    amount: int = 25


@dataclass
class RiflePickup:
    x: float
    y: float


@dataclass
class ShotgunPickup:
    x: float
    y: float


@dataclass
class ShellPickup:
    x: float
    y: float
    amount: int = 6


@dataclass
class Enemy:
    WINDUP_TIME = 0.18
    STRIKE_END = 0.24
    ATTACK_END = 0.40
    ATTACK_RANGE = 3.0
    REATTACK_DELAY = 1.4
    CHASE_SPEED = 1.8
    WALK_FRAMES = 4
    WALK_FRAME_DISTANCE = CHASE_SPEED * 0.12
    ATTACK_FRAME = 5
    HIT_FRAME = 8
    DEATH_FRAME = 9
    AMMO_DROP = 8
    SPOTTED_SOUND = SoundEffect.SOLDIER_SPOTTED
    DEATH_SOUND = SoundEffect.SOLDIER_DEATH

    x: float
    y: float
    health: int = 100
    hit_flash: float = 0.0
    death_elapsed: float = 0.0
    angle: float = pi
    attack_elapsed: float | None = None
    attack_cooldown: float = 0.0
    walk_distance: float | None = None
    pass_side: int = 0
    has_spotted_player: bool = field(default=False, init=False)

    @property
    def alive(self) -> bool:
        return self.health > 0

    @property
    def sprite_frame(self) -> int:
        if not self.alive:
            return self.DEATH_FRAME + min(2, int(self.death_elapsed / 0.1))
        if self.hit_flash > 0:
            return self.HIT_FRAME
        if self.attack_elapsed is None:
            if self.walk_distance is None:
                return 0
            return 1 + int(self.walk_distance / self.WALK_FRAME_DISTANCE) % self.WALK_FRAMES
        return self._attack_frame(self.attack_elapsed)

    def _attack_frame(self, elapsed: float) -> int:
        if elapsed < self.WINDUP_TIME:
            return self.ATTACK_FRAME
        if elapsed < self.STRIKE_END:
            return self.ATTACK_FRAME + 1
        return self.ATTACK_FRAME + 2

    @property
    def aiming(self) -> bool:
        return self.attack_elapsed is not None and self.attack_elapsed < self.WINDUP_TIME

    def take_damage(self, damage: int) -> bool:
        """Return True only when this hit kills the enemy."""
        if not self.alive or damage <= 0:
            return False
        self.health = max(0, self.health - damage)
        self.hit_flash = 0.22
        if self.aiming or not self.alive:
            self.attack_elapsed = None
        if not self.alive:
            self.death_elapsed = 0.0
            return True
        return False

    def update(self, dt: float) -> None:
        self.hit_flash = max(0.0, self.hit_flash - dt)
        if not self.alive:
            self.death_elapsed = min(0.2, self.death_elapsed + dt)


@dataclass
class GuardDog(Enemy):
    WINDUP_TIME = 0.10
    STRIKE_END = 0.19
    ATTACK_END = 0.32
    ATTACK_RANGE = 0.60
    BITE_RANGE = 0.70
    BITE_DAMAGE = 15
    REATTACK_DELAY = 0.9
    CHASE_SPEED = 2.9
    WALK_FRAMES = 6
    WALK_FRAME_DISTANCE = CHASE_SPEED * 0.07
    ATTACK_FRAME = 7
    HIT_FRAME = 10
    DEATH_FRAME = 11
    AMMO_DROP = 0
    SPOTTED_SOUND = SoundEffect.GUARD_DOG_SPOTTED
    DEATH_SOUND = SoundEffect.GUARD_DOG_DEATH

    health: int = 60


@dataclass
class VeteranSoldier(Enemy):
    BURST_FIRE_TIMES = (0.12, 0.24, 0.36)
    WINDUP_TIME = BURST_FIRE_TIMES[0]
    FLASH_TIME = 0.05
    RECOVERY_TIME = 0.13
    ATTACK_END = BURST_FIRE_TIMES[-1] + FLASH_TIME + RECOVERY_TIME
    REATTACK_DELAY = 1.10
    BULLET_DAMAGE = 7

    health: int = 140
    burst_shots: int = 0
    burst_direction: tuple[float, float] | None = None

    def _attack_frame(self, elapsed: float) -> int:
        if not self.burst_shots:
            return self.ATTACK_FRAME
        last_shot = self.BURST_FIRE_TIMES[self.burst_shots - 1]
        if elapsed < last_shot + self.FLASH_TIME:
            return self.ATTACK_FRAME + 1
        return self.ATTACK_FRAME + 2

    def take_damage(self, damage: int) -> bool:
        killed = super().take_damage(damage)
        if damage > 0:
            self.attack_elapsed = None
            self.burst_shots = 0
            self.burst_direction = None
        return killed


@dataclass
class Bullet:
    x: float
    y: float
    dx: float
    dy: float
    range_left: float
    damage: int | None = None


@dataclass
class World:
    tiles: tuple[str, ...] = TEST_MAP
    player: Player = field(default_factory=Player)
    enemies: list[Enemy] = field(default_factory=list)
    ammo_pickups: list[AmmoPickup] = field(default_factory=list)
    bullets: list[Bullet] = field(default_factory=list)
    enemy_bullets: list[Bullet] = field(default_factory=list)
    doors: dict[tuple[int, int], Door] = field(init=False)
    keys: list[KeyPickup] = field(init=False)
    rifle_pickups: list[RiflePickup] = field(init=False)
    shotgun_pickups: list[ShotgunPickup] = field(init=False)
    shell_pickups: list[ShellPickup] = field(init=False)
    message: str = ""
    message_time: float = 0.0
    health_pickups: list[HealthPickup] = field(default_factory=list)
    last_defeat_position: tuple[float, float] | None = field(default=None, init=False)
    exit_tile: tuple[int, int] | None = field(default=None, init=False)
    on_sound: Callable[[SoundEffect], None] | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.doors = {}
        self.keys = []
        self.rifle_pickups = []
        self.shotgun_pickups = []
        self.shell_pickups = []
        for y, row in enumerate(self.tiles):
            for x, tile in enumerate(row):
                if tile == "D":
                    self.doors[x, y] = Door(x, y)
                elif tile == "L":
                    self.doors[x, y] = Door(x, y, key_id="rifle")
                elif tile == "X":
                    self.doors[x, y] = Door(x, y, key_id="exit")
                elif tile == ">":
                    self.exit_tile = (x, y)
                elif tile == "K":
                    self.keys.append(KeyPickup(x + 0.5, y + 0.5))
                elif tile == "E":
                    self.enemies.append(Enemy(x + 0.5, y + 0.5))
                elif tile == "G":
                    self.enemies.append(GuardDog(x + 0.5, y + 0.5))
                elif tile == "V":
                    self.enemies.append(VeteranSoldier(x + 0.5, y + 0.5))
                elif tile == "S":
                    self.rifle_pickups.append(RiflePickup(x + 0.5, y + 0.5))
                elif tile == "H":
                    self.shotgun_pickups.append(ShotgunPickup(x + 0.5, y + 0.5))
                elif tile == "A":
                    self.shell_pickups.append(ShellPickup(x + 0.5, y + 0.5))
                elif tile == "M":
                    self.health_pickups.append(HealthPickup(x + 0.5, y + 0.5))
                elif tile == "P":
                    self.ammo_pickups.append(AmmoPickup(x + 0.5, y + 0.5))

    @classmethod
    def from_map(cls, map_data) -> "World":
        start = map_data.player_start
        return cls(
            tiles=map_data.tiles,
            player=Player(x=start.x, y=start.y, angle=start.angle),
        )

    @property
    def width(self) -> int:
        return len(self.tiles[0])

    @property
    def height(self) -> int:
        return len(self.tiles)

    @property
    def player_at_exit(self) -> bool:
        return self.exit_tile == (floor(self.player.x), floor(self.player.y))

    def blocks_tile(self, x: int, y: int) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return True
        door = self.doors.get((x, y))
        return self.tiles[y][x] == "#" or (door is not None and not door.is_open)

    def update(self, dt: float) -> None:
        self.message_time = max(0.0, self.message_time - dt)
        self.player.update(dt)
        for enemy in self.enemies:
            enemy.update(dt)
        remaining = []
        for key in self.keys:
            if hypot(key.x - self.player.x, key.y - self.player.y) <= 0.4:
                self.player.keys.add(key.key_id)
                self._show_message(f"{KEY_NAMES.get(key.key_id, 'KEY')} PICKED UP")
                self.emit_sound(SoundEffect.KEY_PICKUP)
            else:
                remaining.append(key)
        self.keys[:] = remaining

    def emit_sound(self, effect: SoundEffect) -> None:
        if self.on_sound is not None:
            self.on_sound(effect)

    def damage_enemy(self, enemy: Enemy, damage: int) -> None:
        if not enemy.take_damage(damage):
            return
        self.last_defeat_position = enemy.x, enemy.y
        if enemy.AMMO_DROP:
            self.ammo_pickups.append(AmmoPickup(enemy.x, enemy.y, enemy.AMMO_DROP))
        if random() < HEALTH_DROP_CHANCE:
            self._drop_health(enemy)
        self.emit_sound(enemy.DEATH_SOUND)

    def drop_wave_key(self, key_id: str) -> None:
        if key_id in self.player.keys or any(key.key_id == key_id for key in self.keys):
            return

        x, y = self.last_defeat_position or (self.player.x, self.player.y)
        pickups = [*self.ammo_pickups, *self.health_pickups, *self.keys]
        for dx, dy in ((0, 0), (0.45, 0), (0, 0.45), (-0.45, 0), (0, -0.45)):
            nearby_x, nearby_y = x + dx, y + dy
            if not self._can_stand(nearby_x, nearby_y, PLAYER_RADIUS):
                continue
            if all(hypot(item.x - nearby_x, item.y - nearby_y) >= 0.38 for item in pickups):
                x, y = nearby_x, nearby_y
                break

        self.keys.append(KeyPickup(x, y, key_id))
        self._show_message(f"WAVE CLEARED - {KEY_NAMES.get(key_id, 'KEY')} DROPPED")

    def _drop_health(self, enemy: Enemy) -> None:
        x, y = enemy.x, enemy.y
        if enemy.AMMO_DROP:
            # Separate the two icons when there is free floor next to the enemy.
            for dx, dy in ((0.45, 0), (0, 0.45), (-0.45, 0), (0, -0.45)):
                if self._can_stand(x + dx, y + dy, 0.18):
                    x, y = x + dx, y + dy
                    break
        self.health_pickups.append(HealthPickup(x, y))

    def collect_health(self) -> int:
        recovered = 0
        remaining = []
        for pickup in self.health_pickups:
            amount = 0
            if hypot(pickup.x - self.player.x, pickup.y - self.player.y) <= 0.4:
                amount = self.player.heal(pickup.amount)
            if amount:
                recovered += amount
            else:
                remaining.append(pickup)
        self.health_pickups[:] = remaining
        if recovered:
            self._show_message(f"HEALTH +{recovered}")
            self.emit_sound(SoundEffect.HEALTH_PICKUP)
        return recovered

    def collect_ammo(self) -> int:
        amount = 0
        remaining = []
        for pickup in self.ammo_pickups:
            if hypot(pickup.x - self.player.x, pickup.y - self.player.y) <= 0.4:
                amount += pickup.amount
            else:
                remaining.append(pickup)
        self.ammo_pickups[:] = remaining
        if amount:
            self._show_message(f"PISTOL AMMO +{amount}")
            self.emit_sound(SoundEffect.AMMO_PICKUP)
        return amount

    def collect_rifle(self) -> bool:
        for index, pickup in enumerate(self.rifle_pickups):
            if hypot(pickup.x - self.player.x, pickup.y - self.player.y) <= 0.4:
                self.rifle_pickups.pop(index)
                self._show_message("STG 44 PICKED UP    [2] EQUIP")
                return True
        return False

    def collect_shotgun(self) -> bool:
        for index, pickup in enumerate(self.shotgun_pickups):
            if hypot(pickup.x - self.player.x, pickup.y - self.player.y) <= 0.4:
                self.shotgun_pickups.pop(index)
                self._show_message("SHOTGUN PICKED UP    [3] EQUIP")
                return True
        return False

    def collect_shells(self) -> int:
        amount = 0
        remaining = []
        for pickup in self.shell_pickups:
            if hypot(pickup.x - self.player.x, pickup.y - self.player.y) <= 0.4:
                amount += pickup.amount
            else:
                remaining.append(pickup)
        self.shell_pickups[:] = remaining
        if amount:
            self._show_message(f"SHOTGUN SHELLS +{amount}")
            self.emit_sound(SoundEffect.AMMO_PICKUP)
        return amount

    def open_door(self, x: int, y: int) -> None:
        door = self.doors.get((x, y))
        if door is None or door.is_open:
            return
        if door.key_id not in self.player.keys:
            self._show_message(f"LOCKED - FIND THE {KEY_NAMES.get(door.key_id, 'KEY')}")
            return
        door.is_open = True
        self._show_message("EXIT OPEN - GO THROUGH" if door.key_id == "exit" else "DOOR OPENED")
        self.emit_sound(SoundEffect.DOOR_OPEN)

    def _show_message(self, message: str) -> None:
        self.message = message
        self.message_time = 2.0

    def _can_stand(self, x: float, y: float, radius: float) -> bool:
        for tile_y in range(floor(y - radius), floor(y + radius) + 1):
            for tile_x in range(floor(x - radius), floor(x + radius) + 1):
                if not self.blocks_tile(tile_x, tile_y):
                    continue
                nearest_x = max(tile_x, min(x, tile_x + 1))
                nearest_y = max(tile_y, min(y, tile_y + 1))
                if (x - nearest_x) ** 2 + (y - nearest_y) ** 2 < radius ** 2:
                    return False
        return True

    def move_player(self, dx: float, dy: float) -> None:
        self._move_actor(self.player, dx, dy, PLAYER_RADIUS)

    def move_enemy(self, enemy: Enemy, dx: float, dy: float) -> None:
        self._move_actor(enemy, dx, dy, ENEMY_RADIUS)

    def can_enemy_stand(self, enemy: Enemy, x: float, y: float) -> bool:
        if not self._can_stand(x, y, ENEMY_RADIUS):
            return False
        min_gap_squared = (2 * ENEMY_RADIUS) ** 2
        return all(
            (other.x - x) ** 2 + (other.y - y) ** 2 >= min_gap_squared
            for other in self.enemies if other is not enemy and other.alive
        )

    def _can_move_actor(self, actor: Player | Enemy, x: float, y: float, radius: float) -> bool:
        if isinstance(actor, Enemy):
            return self.can_enemy_stand(actor, x, y)
        return self._can_stand(x, y, radius)

    def _move_actor(self, actor: Player | Enemy, dx: float, dy: float, radius: float) -> None:
        """Move in small steps and let an unblocked axis slide along walls."""
        steps = max(1, ceil(max(abs(dx), abs(dy)) / (radius / 2)))
        step_x, step_y = dx / steps, dy / steps
        for _ in range(steps):
            if step_x and self._can_move_actor(actor, actor.x + step_x, actor.y, radius):
                actor.x += step_x
            if step_y and self._can_move_actor(actor, actor.x, actor.y + step_y, radius):
                actor.y += step_y
