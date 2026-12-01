"""Update pursuit, ranged and melee attacks, and projectile impacts."""

from collections.abc import Iterator
from math import atan2, cos, hypot, inf, radians, sin, sqrt

from raycast import cast_wall
from world import ENEMY_RADIUS, PLAYER_RADIUS, Bullet, Enemy, GuardDog, Player, SoundEffect, VeteranSoldier, World


def _circle_impact(bullet: Bullet, x: float, y: float, radius: float) -> float | None:
    dx, dy = x - bullet.x, y - bullet.y
    radius_squared = radius ** 2
    if dx * dx + dy * dy <= radius_squared:
        return 0.0

    along = dx * bullet.dx + dy * bullet.dy
    across = dx * bullet.dy - dy * bullet.dx
    if along <= 0 or across * across > radius_squared:
        return None
    return along - sqrt(radius_squared - across * across)


def _move_bullet(bullet: Bullet, distance: float) -> None:
    bullet.x += bullet.dx * distance
    bullet.y += bullet.dy * distance
    bullet.range_left -= distance


class Weapon:
    AUTOMATIC = False
    BULLET_SPEED = 16.0
    BULLET_RANGE = 18.0
    FIRE_SOUND: SoundEffect | None = None
    RELOAD_SOUNDS: tuple[tuple[float, SoundEffect], ...] = ()

    def __init__(self) -> None:
        self.rounds = self.MAGAZINE_SIZE
        self.reserve = self.STARTING_RESERVE
        self.cooldown = 0.0
        self._time_since_shot = inf
        self._reload_elapsed: float | None = None

    @property
    def reloading(self) -> bool:
        return self._reload_elapsed is not None

    def add_ammo(self, amount: int) -> None:
        self.reserve += amount

    def stow(self) -> None:
        self._reload_elapsed = None
        self._time_since_shot = inf

    def advance_cooldown(self, dt: float) -> None:
        self.cooldown = max(0.0, self.cooldown - dt)

    @property
    def sprite_frame(self) -> int:
        # Both views use idle 0, fire 1–4, and reload 5–13 for each weapon.
        if self._reload_elapsed is not None:
            for frame, end in enumerate(self.RELOAD_FRAME_ENDS, start=5):
                if self._reload_elapsed < end:
                    return frame
        else:
            for frame, end in enumerate(self.FIRE_FRAME_ENDS, start=1):
                if self._time_since_shot < end:
                    return frame
        return 0

    def update(self, world: World, fire_pressed: bool, dt: float, *, reload_pressed: bool = False) -> None:
        self.advance_cooldown(dt)
        self._time_since_shot += dt
        world.bullets[:] = [
            bullet for bullet in world.bullets if self._advance(world, bullet, dt)
        ]

        if self._update_reload(world, dt, reload_pressed, fire_pressed):
            return

        if fire_pressed and self.cooldown == 0.0 and self.rounds > 0:
            world.bullets.extend(self._shot_projectiles(world.player))
            self.rounds -= 1
            self.cooldown = self.FIRE_INTERVAL
            self._time_since_shot = 0.0
            if self.FIRE_SOUND is not None:
                world.emit_sound(self.FIRE_SOUND)

    def _update_reload(self, world: World, dt: float, reload_pressed: bool, fire_pressed: bool) -> bool:
        if self._reload_elapsed is not None:
            previous = self._reload_elapsed
            self._reload_elapsed += dt
            for cue_time, effect in self.RELOAD_SOUNDS:
                if previous < cue_time <= self._reload_elapsed:
                    world.emit_sound(effect)
            if self._reload_elapsed < self.RELOAD_FRAME_ENDS[-1]:
                return True
            transferred = min(self.MAGAZINE_SIZE - self.rounds, self.reserve)
            self.rounds += transferred
            self.reserve -= transferred
            self._reload_elapsed = None

        if reload_pressed and self.rounds < self.MAGAZINE_SIZE and self.reserve > 0:
            self._reload_elapsed = 0.0
            return True
        return False

    def _shot_projectiles(self, player: Player) -> Iterator[Bullet]:
        yield self._make_bullet(player)

    @classmethod
    def _make_bullet(cls, player: Player, offset: float = 0.0) -> Bullet:
        angle = player.angle + offset
        return Bullet(player.x, player.y, cos(angle), sin(angle), cls.BULLET_RANGE, cls.DAMAGE)

    @classmethod
    def aim_point(cls, world: World, offset: float = 0.0, *, limit: float = inf) -> tuple[float, float]:
        ray = cls._make_bullet(world.player, offset)
        reach = min(ray.range_left, limit)
        impact = cls._first_impact(world, ray, reach)
        distance = impact[0] if impact is not None else reach
        return ray.x + ray.dx * distance, ray.y + ray.dy * distance

    def _advance(self, world: World, bullet: Bullet, dt: float) -> bool:
        distance = min(self.BULLET_SPEED * dt, bullet.range_left)
        impact = self._first_impact(world, bullet, distance)
        if impact is not None:
            _, enemy = impact
            if enemy is not None:
                damage = Pistol.DAMAGE if bullet.damage is None else bullet.damage
                world.damage_enemy(enemy, damage)
            return False

        _move_bullet(bullet, distance)
        return bullet.range_left > 0.0

    @classmethod
    def _first_impact(cls, world: World, bullet: Bullet, distance: float) -> tuple[float, Enemy | None] | None:
        wall = cast_wall(world, bullet.x, bullet.y, bullet.dx, bullet.dy, distance)
        first_distance = wall.distance if wall is not None else inf
        first_enemy = None
        for enemy in world.enemies:
            if not enemy.alive:
                continue
            impact = _circle_impact(bullet, enemy.x, enemy.y, ENEMY_RADIUS)
            if impact is not None and impact <= distance and impact < first_distance:
                first_enemy = enemy
                first_distance = impact

        if first_enemy is None and wall is None:
            return None
        return first_distance, first_enemy


class Pistol(Weapon):
    NAME = "LUGER P08"
    FIRE_SOUND = SoundEffect.LUGER_FIRE
    DAMAGE = 20
    MAGAZINE_SIZE = 8
    STARTING_RESERVE = 24
    FIRE_INTERVAL = 0.23
    FIRE_FRAME_ENDS = (0.040, 0.090, 0.135, 0.180)
    RELOAD_FRAME_ENDS = (0.090, 0.190, 0.300, 0.440, 0.570, 0.620, 0.670, 0.760, 0.880)
    RELOAD_SOUNDS = (
        (RELOAD_FRAME_ENDS[1], SoundEffect.LUGER_MAG_OUT),
        (RELOAD_FRAME_ENDS[3], SoundEffect.LUGER_MAG_IN),
        (RELOAD_FRAME_ENDS[6], SoundEffect.LUGER_ACTION),
    )


class StG44(Weapon):
    NAME = "STG 44"
    AUTOMATIC = True
    FIRE_SOUND = SoundEffect.STG44_FIRE
    DAMAGE = 25
    MAGAZINE_SIZE = 30
    STARTING_RESERVE = 60
    FIRE_INTERVAL = 0.14
    FIRE_FRAME_ENDS = (0.030, 0.060, 0.095, 0.130)
    RELOAD_FRAME_ENDS = (0.12, 0.25, 0.39, 0.54, 0.72, 0.89, 1.02, 1.15, 1.28)
    RELOAD_SOUNDS = (
        (RELOAD_FRAME_ENDS[1], SoundEffect.STG44_MAG_OUT),
        (RELOAD_FRAME_ENDS[3], SoundEffect.STG44_MAG_IN),
        (RELOAD_FRAME_ENDS[5], SoundEffect.STG44_ACTION),
    )


class Shotgun(Weapon):
    NAME = "SHOTGUN"
    FIRE_SOUND = SoundEffect.SHOTGUN_FIRE
    DAMAGE = 12
    MAGAZINE_SIZE = 6
    STARTING_RESERVE = 12
    FIRE_INTERVAL = 0.75
    BULLET_RANGE = 7.0
    SPREAD = tuple(map(radians, (-15, -10, -5, 0, 5, 10, 15)))
    FIRE_FRAME_ENDS = (0.05, 0.17, 0.36, 0.55)
    PREPARE_TIME = 0.16
    SHELL_TIME = 0.36
    CLOSE_TIME = 0.16
    RELOAD_FRAME_ENDS = (0.05, 0.105, PREPARE_TIME, 0.25, 0.34, 0.43, PREPARE_TIME + SHELL_TIME)

    def __init__(self) -> None:
        super().__init__()
        self._closing_reload = False

    def stow(self) -> None:
        super().stow()
        self._closing_reload = False

    @property
    def sprite_frame(self) -> int:
        if self._closing_reload and self._reload_elapsed is not None:
            return 12 if self._reload_elapsed < self.CLOSE_TIME / 2 else 13
        return super().sprite_frame

    def _shot_projectiles(self, player: Player) -> Iterator[Bullet]:
        for offset in self.SPREAD:
            yield self._make_bullet(player, offset)

    def _update_reload(self, world: World, dt: float, reload_pressed: bool, fire_pressed: bool) -> bool:
        elapsed = self._reload_elapsed
        if elapsed is None:
            if (reload_pressed and self.rounds < self.MAGAZINE_SIZE and self.reserve > 0
                    and self._time_since_shot >= self.FIRE_FRAME_ENDS[-1]):
                self._reload_elapsed = 0.0
                world.emit_sound(SoundEffect.SHOTGUN_RELOAD_OPEN)
                return True
            return False
        if fire_pressed and self.rounds > 0 and self.cooldown == 0.0:
            self.stow()
            return False

        previous_close_elapsed = elapsed if self._closing_reload else 0.0
        elapsed += dt
        insert_end = self.PREPARE_TIME + self.SHELL_TIME
        while not self._closing_reload and elapsed + 1e-9 >= insert_end:
            self.rounds += 1
            self.reserve -= 1
            world.emit_sound(SoundEffect.SHOTGUN_SHELL_IN)
            if self.rounds == self.MAGAZINE_SIZE or self.reserve == 0:
                self._closing_reload = True
                elapsed -= insert_end
            else:
                elapsed -= self.SHELL_TIME

        if self._closing_reload:
            if previous_close_elapsed < self.CLOSE_TIME / 2 <= elapsed:
                world.emit_sound(SoundEffect.SHOTGUN_RELOAD_CLOSE)
            if elapsed + 1e-9 >= self.CLOSE_TIME:
                self._reload_elapsed = None
                self._closing_reload = False
                return False
        self._reload_elapsed = max(0.0, elapsed)
        return True


class Loadout:
    def __init__(self) -> None:
        self.pistol = Pistol()
        self.rifle: StG44 | None = None
        self.shotgun: Shotgun | None = None
        self.active: Weapon = self.pistol

    def pick_up_rifle(self) -> None:
        if self.rifle is None:
            self.rifle = StG44()

    def pick_up_shotgun(self) -> None:
        if self.shotgun is None:
            self.shotgun = Shotgun()

    def select(self, slot: int) -> None:
        weapon = {1: self.pistol, 2: self.rifle, 3: self.shotgun}.get(slot)
        if weapon is not None and weapon is not self.active:
            self.active.stow()
            self.active = weapon

    def update(self, world: World, dt: float, *, fire_pressed: bool,
               fire_held: bool, reload_pressed: bool) -> None:
        for weapon in (self.pistol, self.rifle, self.shotgun):
            if weapon is not None and weapon is not self.active:
                weapon.advance_cooldown(dt)
        fire = fire_pressed or (self.active.AUTOMATIC and fire_held)
        self.active.update(world, fire, dt, reload_pressed=reload_pressed)


class EnemyCombat:
    RANGE = 6.0
    BULLET_SPEED = 8.0
    BULLET_DAMAGE = 10
    PASS_LOOKAHEAD = 1.0
    PASS_CLEARANCE = 2 * ENEMY_RADIUS + 0.05

    def update(self, world: World, dt: float) -> int:
        """Advance pursuit and attacks, returning the number of player hits."""
        hits = 0
        damage = 0
        remaining = []
        for bullet in world.enemy_bullets:
            inflicted = self._advance(world, bullet, dt, remaining)
            hits += bool(inflicted)
            damage += inflicted
        for enemy in world.enemies:
            if isinstance(enemy, VeteranSoldier):
                for bullet, flight_time in self._update_veteran(world, enemy, dt):
                    world.emit_sound(SoundEffect.VETERAN_FIRE)
                    inflicted = self._advance(world, bullet, flight_time, remaining)
                    hits += bool(inflicted)
                    damage += inflicted
                continue
            strike_elapsed = self._update_enemy(world, enemy, dt)
            if strike_elapsed is None:
                continue
            sight = self._sight_to_player(world, enemy)
            if isinstance(enemy, GuardDog):
                world.emit_sound(SoundEffect.GUARD_DOG_BITE)
                if sight is not None and sight[2] <= enemy.BITE_RANGE + 1e-6:
                    hits += 1
                    damage += enemy.BITE_DAMAGE
            elif sight is not None:
                dx, dy, _ = sight
                bullet = Bullet(enemy.x, enemy.y, dx, dy, self.RANGE)
                world.emit_sound(SoundEffect.SOLDIER_FIRE)
                inflicted = self._advance(world, bullet, strike_elapsed, remaining)
                hits += bool(inflicted)
                damage += inflicted
        world.enemy_bullets[:] = remaining
        world.player.take_damage(damage)
        return hits

    def _update_veteran(self, world: World, enemy: VeteranSoldier,
                        dt: float) -> Iterator[tuple[Bullet, float]]:
        elapsed = enemy.attack_elapsed
        if elapsed is None:
            enemy.burst_shots = 0
            enemy.burst_direction = None

        if not enemy.burst_shots:
            first_shot_age = self._update_enemy(world, enemy, dt)
            if first_shot_age is None:
                return
            sight = self._sight_to_player(world, enemy)
            if sight is None:
                return
            dx, dy, _ = sight
            enemy.burst_direction = dx, dy
            elapsed = enemy.WINDUP_TIME + first_shot_age
        else:
            elapsed += dt
            enemy.attack_cooldown = max(0.0, enemy.attack_cooldown - dt)
            if enemy.burst_direction is not None and self._sight_to_player(world, enemy) is None:
                enemy.burst_direction = None

        if enemy.burst_direction is not None:
            dx, dy = enemy.burst_direction
            while enemy.burst_shots < len(enemy.BURST_FIRE_TIMES):
                fire_time = enemy.BURST_FIRE_TIMES[enemy.burst_shots]
                if elapsed < fire_time:
                    break
                enemy.burst_shots += 1
                flight_time = elapsed - fire_time
                enemy.attack_cooldown = max(0.0, enemy.REATTACK_DELAY - flight_time)
                yield Bullet(enemy.x, enemy.y, dx, dy, self.RANGE, enemy.BULLET_DAMAGE), flight_time
            if enemy.burst_shots == len(enemy.BURST_FIRE_TIMES):
                enemy.burst_direction = None

        last_shot = enemy.BURST_FIRE_TIMES[enemy.burst_shots - 1]
        recovery_end = last_shot + enemy.FLASH_TIME + enemy.RECOVERY_TIME
        if enemy.burst_direction is None and elapsed >= recovery_end:
            enemy.attack_elapsed = None
        else:
            enemy.attack_elapsed = elapsed

    def _update_enemy(self, world: World, enemy: Enemy, dt: float) -> float | None:
        previous_walk = enemy.walk_distance
        enemy.walk_distance = None
        if not enemy.alive:
            return None

        enemy.attack_cooldown = max(0.0, enemy.attack_cooldown - dt)
        elapsed = enemy.attack_elapsed
        if elapsed is not None and not enemy.aiming:
            elapsed += dt
            enemy.attack_elapsed = elapsed if elapsed < enemy.ATTACK_END else None
            return None
        if enemy.hit_flash > 0:
            return None
        if elapsed is not None and isinstance(enemy, GuardDog):
            # A committed bite can miss. Keep the dog in place until the animation ends.
            return self._advance_windup(enemy, elapsed, dt)

        sight = self._sight_to_player(world, enemy)
        if sight is None:
            enemy.attack_elapsed = None
            enemy.pass_side = 0
            return None
        if not enemy.has_spotted_player:
            enemy.has_spotted_player = True
            world.emit_sound(enemy.SPOTTED_SOUND)
        dx, dy, distance = sight
        enemy.angle = atan2(dy, dx)
        if distance > enemy.ATTACK_RANGE + 1e-6:
            enemy.attack_elapsed = None
            step = min(distance - enemy.ATTACK_RANGE, enemy.CHASE_SPEED * dt)
            x, y = enemy.x, enemy.y
            move_x, move_y = self._chase_direction(world, enemy, dx, dy, step)
            world.move_enemy(enemy, move_x * step, move_y * step)
            moved_x, moved_y = enemy.x - x, enemy.y - y
            traveled = hypot(moved_x, moved_y)
            if traveled > 1e-6:
                enemy.angle = atan2(moved_y, moved_x)
                cycle = enemy.WALK_FRAMES * enemy.WALK_FRAME_DISTANCE
                enemy.walk_distance = ((previous_walk or 0.0) + traveled) % cycle
            return None
        enemy.pass_side = 0
        if enemy.attack_cooldown > 0:
            return None
        if elapsed is None:
            enemy.attack_elapsed = 0.0
            return None

        return self._advance_windup(enemy, elapsed, dt)

    @staticmethod
    def _advance_windup(enemy: Enemy, elapsed: float, dt: float) -> float | None:
        elapsed += dt
        enemy.attack_elapsed = elapsed if elapsed < enemy.ATTACK_END else None
        if elapsed < enemy.WINDUP_TIME:
            return None

        # Trigger once even if a frame skips the visible strike pose.
        strike_elapsed = elapsed - enemy.WINDUP_TIME
        enemy.attack_cooldown = max(0.0, enemy.REATTACK_DELAY - strike_elapsed)
        return strike_elapsed

    def _chase_direction(self, world: World, enemy: Enemy,
                         dx: float, dy: float, step: float) -> tuple[float, float]:
        side_x, side_y = -dy, dx
        nearest_ahead = self.PASS_LOOKAHEAD
        pass_side = 0
        for other in world.enemies:
            if other is enemy or not other.alive:
                continue
            offset_x, offset_y = other.x - enemy.x, other.y - enemy.y
            ahead = offset_x * dx + offset_y * dy
            sideways = offset_x * side_x + offset_y * side_y
            if 0 <= ahead < nearest_ahead and abs(sideways) < self.PASS_CLEARANCE:
                nearest_ahead = ahead
                pass_side = -1 if sideways > 0 else 1

        if pass_side:
            preferred = enemy.pass_side or pass_side
            for side in (preferred, -preferred):
                sx, sy = side * side_x, side * side_y
                if not world.can_enemy_stand(enemy, enemy.x + sx * self.PASS_CLEARANCE,
                                             enemy.y + sy * self.PASS_CLEARANCE):
                    continue
                # Try wider turns before changing sides in a crowd.
                for forward, strafe in ((0.6, 0.8), (0.0, 1.0), (-0.6, 0.8)):
                    vx, vy = forward * dx + strafe * sx, forward * dy + strafe * sy
                    if world.can_enemy_stand(enemy, enemy.x + vx * step, enemy.y + vy * step):
                        enemy.pass_side = side
                        return vx, vy
        # Keep following in line when there is no room to pass.
        enemy.pass_side = 0
        return dx, dy

    def _sight_to_player(self, world: World, enemy: Enemy) -> tuple[float, float, float] | None:
        dx, dy = world.player.x - enemy.x, world.player.y - enemy.y
        distance = hypot(dx, dy)
        if distance > self.RANGE:
            return None
        if distance:
            dx, dy = dx / distance, dy / distance
        else:
            dx, dy = cos(enemy.angle), sin(enemy.angle)
        if cast_wall(world, enemy.x, enemy.y, dx, dy, distance) is not None:
            return None
        return dx, dy, distance

    def _advance(self, world: World, bullet: Bullet, dt: float, remaining: list[Bullet]) -> int:
        distance = min(self.BULLET_SPEED * dt, bullet.range_left)
        wall = cast_wall(world, bullet.x, bullet.y, bullet.dx, bullet.dy, distance)
        player = world.player
        hit = _circle_impact(bullet, player.x, player.y, PLAYER_RADIUS)
        if hit is not None and hit <= distance and (wall is None or hit < wall.distance):
            return self.BULLET_DAMAGE if bullet.damage is None else bullet.damage
        if wall is None:
            _move_bullet(bullet, distance)
            if bullet.range_left > 0:
                remaining.append(bullet)
        return 0
