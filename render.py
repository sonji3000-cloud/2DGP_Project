"""Pico2d drawing code for the prototype."""

from ctypes import byref, c_int
from math import atan2, ceil, cos, exp, floor, hypot, pi, sin, tan, tau
from pathlib import Path

import pico2d as pico
import sdl2
from pico2d import pico2d as pico_canvas
from sdl2.sdlttf import TTF_SizeUTF8

from combat import Loadout, Shotgun, StG44, Weapon
from floor_render import FloorRenderer
from survival import WaveDirector, WavePhase
from world import (
    AmmoPickup, Bullet, Enemy, GuardDog, HealthPickup, Player, RiflePickup, ShellPickup,
    ShotgunPickup, VeteranSoldier, World,
)
from raycast import cast_wall


WIDTH, HEIGHT = 960, 576
BACKGROUND = (23, 25, 26)
SHOT = (255, 217, 127)
ENEMY_SHOT = (110, 218, 255)
ENEMY_SHOT_HEIGHT = 0.58  # World height above the floor.
CEILING = (34, 36, 39)
SIGHT = (232, 225, 209)
COLUMN_COUNT = 160
FOV = pi / 3
CAMERA_PLANE = tan(FOV / 2)
NEAR = 0.01
ASSET_DIR = Path(__file__).resolve().parent / "assets"
FONT_PATH = Path(pico.__file__).resolve().parent / "data" / "ConsolaMalgun.ttf"
TEXTURE_DIR = ASSET_DIR / "textures"
FLOOR_TEXTURE_PATH = TEXTURE_DIR / "floor_stone_flags.png"
ENEMY_SPRITE = "enemy_wehrmacht_infantry_pistol"
GUARD_DOG_SPRITE = "enemy_guard_dog"
VETERAN_SPRITE = "enemy_ss_officer"
ENEMY_HIT_COLOR = (255, 55, 55)
FIRST_PERSON_ENEMY_CELL = 96
PISTOL_SHEET_PATH = ASSET_DIR / "luger_p08_first_person.png"
WEAPON_CELL_WIDTH = 160
WEAPON_CELL_HEIGHT = 128
PISTOL_SCALE = 2
RIFLE_SCALE = 2.5
SHOTGUN_SCALE = 2.5
# Front and rear sight positions in the idle cell, measured from its top left.
PISTOL_FRONT_SIGHT = (52, 45)
PISTOL_REAR_SIGHT = (68, 64)
RIFLE_FRONT_SIGHT = (38, 38)
RIFLE_REAR_SIGHT = (74, 56)
SHOTGUN_FRONT_SIGHT = (31, 40)
SHOTGUN_REAR_SIGHT = (74, 62)
WEAPON_BOB_CYCLE_DISTANCE = 2.4  # World units per sway cycle.
WEAPON_BOB_HORIZONTAL = 3  # Pixels.
WEAPON_BOB_VERTICAL = 4  # Pixels.
WEAPON_BOB_RESPONSE = 14.0  # Per second.
TOP_DOWN_CELL_SIZE = 64
TOP_DOWN_TILE_SIZE = 55  # Screen pixels per tile, independent of map size.
TOP_DOWN_WALK_FRAMES = 6
TOP_DOWN_WALK_CYCLE_DISTANCE = 2.1  # World units per walk cycle.
TOP_DOWN_LASER = (207, 58, 49)
TOP_DOWN_LASER_DOT = (255, 108, 91)
KEY_COLOR = (235, 188, 71)
EXIT_COLOR = (123, 222, 155)
KEY_COLORS = {"brass": KEY_COLOR, "rifle": (132, 207, 255), "exit": EXIT_COLOR}
DOOR_COLOR = (173, 120, 57)
DOOR_COLORS = {"rifle": (97, 153, 199), "exit": (74, 170, 110)}
HEALTH_COLOR = (148, 182, 118)
HEALTH_DANGER = (255, 100, 91)
HEALTH_TRACK = (63, 51, 47)
HIT_BORDER_COLOR = (225, 34, 28)
HIT_BORDER_WIDTH = 24
RIFLE_PICKUP_MARKS = ((3, 13, 6, 5), (9, 12, 13, 4), (22, 13, 7, 2),
                     (12, 16, 3, 3), (17, 16, 4, 4), (18, 20, 4, 2))
SHOTGUN_PICKUP_MARKS = ((3, 15, 7, 5), (9, 13, 13, 4), (22, 13, 7, 2), (14, 17, 3, 3))
SHELL_PICKUP_MARKS = ((6, 11, 4, 10), (14, 11, 4, 10), (22, 11, 4, 10))
SHELL_COLOR = (240, 105, 84)
HEALTH_PICKUP_MARKS = ((13, 10, 6, 12), (10, 13, 12, 6))
HEALTH_PICKUP_BACKGROUND = (48, 93, 66)


def create_key_sprite(color: tuple[int, int, int] = KEY_COLOR) -> pico.Image:
    renderer = pico_canvas.renderer
    texture = sdl2.SDL_CreateTexture(renderer, sdl2.SDL_PIXELFORMAT_RGBA32,
                                     sdl2.SDL_TEXTUREACCESS_TARGET, 32, 32)
    if not texture:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    image = pico.Image(texture)
    previous = sdl2.SDL_GetRenderTarget(renderer)
    if sdl2.SDL_SetRenderTarget(renderer, texture) != 0:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    try:
        sdl2.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        sdl2.SDL_RenderClear(renderer)
        sdl2.SDL_SetRenderDrawColor(renderer, *color, 255)
        for rect in (sdl2.SDL_Rect(3, 9, 12, 12), sdl2.SDL_Rect(4, 10, 10, 10)):
            sdl2.SDL_RenderDrawRect(renderer, rect)
        for rect in (sdl2.SDL_Rect(14, 13, 15, 4), sdl2.SDL_Rect(24, 16, 4, 6)):
            sdl2.SDL_RenderFillRect(renderer, rect)
    finally:
        sdl2.SDL_SetRenderTarget(renderer, previous)
    sdl2.SDL_SetTextureBlendMode(texture, sdl2.SDL_BLENDMODE_BLEND)
    return image


def create_ammo_sprite() -> pico.Image:
    renderer = pico_canvas.renderer
    texture = sdl2.SDL_CreateTexture(renderer, sdl2.SDL_PIXELFORMAT_RGBA32,
                                     sdl2.SDL_TEXTUREACCESS_TARGET, 32, 32)
    if not texture:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    image = pico.Image(texture)
    previous = sdl2.SDL_GetRenderTarget(renderer)
    if sdl2.SDL_SetRenderTarget(renderer, texture) != 0:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    try:
        sdl2.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        sdl2.SDL_RenderClear(renderer)
        sdl2.SDL_SetRenderDrawColor(renderer, 42, 51, 35, 255)
        sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(3, 8, 26, 19))
        sdl2.SDL_SetRenderDrawColor(renderer, 91, 116, 62, 255)
        sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(5, 10, 22, 15))
        for x in (8, 14, 20):
            sdl2.SDL_SetRenderDrawColor(renderer, *KEY_COLOR, 255)
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(x, 13, 4, 9))
            sdl2.SDL_SetRenderDrawColor(renderer, 246, 221, 156, 255)
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(x + 1, 11, 2, 2))
    finally:
        sdl2.SDL_SetRenderTarget(renderer, previous)
    sdl2.SDL_SetTextureBlendMode(texture, sdl2.SDL_BLENDMODE_BLEND)
    return image


def create_pickup_badge(marks: tuple[tuple[int, int, int, int], ...],
                        color: tuple[int, int, int] = KEY_COLOR,
                        *, background: tuple[int, int, int] = (57, 44, 26)) -> pico.Image:
    renderer = pico_canvas.renderer
    texture = sdl2.SDL_CreateTexture(renderer, sdl2.SDL_PIXELFORMAT_RGBA32,
                                     sdl2.SDL_TEXTUREACCESS_TARGET, 32, 32)
    if not texture:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    image = pico.Image(texture)
    previous = sdl2.SDL_GetRenderTarget(renderer)
    if sdl2.SDL_SetRenderTarget(renderer, texture) != 0:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    try:
        sdl2.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        sdl2.SDL_RenderClear(renderer)
        sdl2.SDL_SetRenderDrawColor(renderer, *background, 255)
        sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(1, 8, 30, 16))
        sdl2.SDL_SetRenderDrawColor(renderer, *color, 255)
        for x, y, w, h in marks:
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(x, y, w, h))
    finally:
        sdl2.SDL_SetRenderTarget(renderer, previous)
    sdl2.SDL_SetTextureBlendMode(texture, sdl2.SDL_BLENDMODE_BLEND)
    return image


def fill_rect(x1, y1, x2, y2, color):
    pico.draw_rectangle(x1, y1, x2, y2, *color, filled=True)


def sheet_cell(sheet: pico.Image, frame: int, width: int, height: int) -> tuple[int, int]:
    # Sprite sheets start at the top left, while Pico2d clips from the bottom.
    row, column = divmod(frame, sheet.w // width)
    return column * width, sheet.h - (row + 1) * height


class MainMenu:
    START = 0
    LABELS = ("START GAME", "QUIT")
    BUTTON_BOUNDS = ((52, 222, 371, 276), (52, 155, 371, 209))
    ART_LEFT = 429

    def __init__(self) -> None:
        self._wall = pico.load_image(str(TEXTURE_DIR / "wall_stone_blocks.png"))
        self._guard = pico.load_image(str(ASSET_DIR / f"{ENEMY_SPRITE}_first_person.png"))
        self._title = pico.load_font(str(FONT_PATH), 63)
        self._button_font = pico.load_font(str(FONT_PATH), 25)
        self._caption = pico.load_font(str(FONT_PATH), 16)

    @classmethod
    def option_at(cls, x: int, y: int) -> int | None:
        for index, (left, bottom, right, top) in enumerate(cls.BUTTON_BOUNDS):
            if left <= x <= right and bottom <= y <= top:
                return index
        return None

    def draw(self, selected: int) -> None:
        fill_rect(0, 0, WIDTH - 1, HEIGHT - 1, (16, 19, 21))
        self._draw_art()
        fill_rect(self.ART_LEFT - 1, 0, self.ART_LEFT, HEIGHT - 1, (76, 59, 47))
        fill_rect(52, 463, 107, 466, (203, 136, 77))
        self._title.draw(49, 406, "PICOSTEIN", (244, 229, 204))
        self._caption.draw(52, 352, "Survive the waves. Reach the exit.", (180, 171, 158))

        for index, (label, bounds) in enumerate(zip(self.LABELS, self.BUTTON_BOUNDS)):
            left, bottom, right, top = bounds
            active = index == selected
            background = (101, 57, 35) if active else (28, 31, 34)
            border = (211, 147, 86) if active else (68, 65, 61)
            color = (255, 239, 212) if active else (198, 190, 178)
            fill_rect(*bounds, background)
            pico.draw_rectangle(*bounds, *border)
            if active:
                fill_rect(left + 1, bottom + 1, left + 4, top - 1, border)
                self._button_font.draw(right - 35, (bottom + top) // 2, ">", color)
            self._button_font.draw(left + 21, (bottom + top) // 2, label, color)

        fill_rect(52, 111, 371, 111, (63, 55, 48))
        self._caption.draw(52, 88, "UP/DOWN  MOVE   ENTER  SELECT", (170, 162, 151))

    def _draw_art(self) -> None:
        # The same stone and sprite palette as the game, lit as a guard post.
        tile_width = 133
        for row, bottom in enumerate(range(101, HEIGHT, 120)):
            for column, light in enumerate((70, 103, 154, 92)):
                brightness = max(38, light - abs(row - 2) * 16)
                sdl2.SDL_SetTextureColorMod(self._wall.texture, brightness,
                                           brightness * 4 // 5, brightness * 2 // 3)
                self._wall.draw_to_origin(self.ART_LEFT + 1 + column * tile_width,
                                          bottom, tile_width, 120)

        fill_rect(self.ART_LEFT + 1, 0, WIDTH - 1, 101, (24, 23, 22))
        fill_rect(self.ART_LEFT + 1, 101, WIDTH - 1, 103, (53, 44, 39))
        pico.draw_rectangle(481, 46, 913, 529, 106, 75, 57)
        fill_rect(604, 55, 827, 62, (17, 16, 17))
        fill_rect(633, 50, 798, 54, (19, 18, 19))

        cell = FIRST_PERSON_ENEMY_CELL
        left, bottom = sheet_cell(self._guard, 5, cell, cell)
        sdl2.SDL_SetTextureColorMod(self._guard.texture, 235, 219, 198)
        self._guard.clip_draw(left, bottom, cell, cell, 712, 285, 474, 474)


class AmmoHud:
    def __init__(self) -> None:
        self._font = pico.load_font(str(FONT_PATH), 20)
        self._result_font = pico.load_font(str(FONT_PATH), 52)

    def draw(self, loadout: Loadout) -> None:
        weapon = loadout.active
        has_extra_weapon = loadout.rifle is not None or loadout.shotgun is not None
        fill_rect(12, 12, 430, 68 if has_extra_weapon else 46, BACKGROUND)
        label = f"{weapon.NAME}  {weapon.rounds:02d} / {weapon.reserve:02d}"
        color = SIGHT
        if weapon.reloading:
            label += "  RELOADING"
            color = SHOT
        elif weapon.reserve and weapon.rounds < weapon.MAGAZINE_SIZE:
            label += "  [R] RELOAD"
        elif weapon.rounds == 0:
            label += "  NO AMMO"
            color = SHOT
        self._font.draw(24, 29, label, color)
        if has_extra_weapon:
            controls = ["[1] P08"]
            if loadout.rifle:
                controls.append("[2] STG 44")
            if loadout.shotgun:
                controls.append("[3] SHOTGUN")
            self._font.draw(24, 53, "  ".join(controls), SIGHT)

    def draw_health(self, player: Player) -> None:
        left, right = WIDTH - 268, WIDTH - 12
        fill_rect(left, 12, right, 46, BACKGROUND)
        low_health = player.health <= 25
        text_color = HEALTH_DANGER if player.hit_flash > 0 or low_health else SIGHT
        self._font.draw(left + 12, 29, f"HP {player.health}/{player.MAX_HEALTH}", text_color)

        track_left, track_right = left + 140, right - 12
        fill_rect(track_left, 24, track_right, 33, HEALTH_TRACK)
        track_width = track_right - track_left + 1
        filled = round(track_width * player.health / player.MAX_HEALTH)
        if filled > 0:
            bar_color = HEALTH_DANGER if low_health else HEALTH_COLOR
            fill_rect(track_left, 24, track_left + filled - 1, 33, bar_color)

    @staticmethod
    def draw_damage_flash(player: Player) -> None:
        if player.hit_flash <= 0:
            return

        renderer = pico_canvas.renderer
        previous_blend = sdl2.SDL_BlendMode()
        sdl2.SDL_GetRenderDrawBlendMode(renderer, byref(previous_blend))
        sdl2.SDL_SetRenderDrawBlendMode(renderer, sdl2.SDL_BLENDMODE_BLEND)
        strength = player.hit_flash / player.HIT_FLASH_TIME
        try:
            for inset in range(HIT_BORDER_WIDTH):
                opacity = round(204 * strength * (1 - inset / HIT_BORDER_WIDTH))
                sdl2.SDL_SetRenderDrawColor(renderer, *HIT_BORDER_COLOR, opacity)
                rect = sdl2.SDL_Rect(inset, inset, WIDTH - 2 * inset, HEIGHT - 2 * inset)
                sdl2.SDL_RenderDrawRect(renderer, rect)
        finally:
            sdl2.SDL_SetRenderDrawBlendMode(renderer, previous_blend)

    def draw_interactions(self, waves: WaveDirector) -> None:
        world = waves.world
        keys = world.player.keys
        fill_rect(12, HEIGHT - 46, 548, HEIGHT - 12, BACKGROUND)
        if waves.phase is WavePhase.COMPLETE:
            label = ("EXIT KEY READY  [F] OPEN EXIT AND ESCAPE" if "exit" in keys
                     else f"WAVE {waves.total} CLEARED  FIND THE EXIT KEY")
            self._font.draw(24, HEIGHT - 29, label, EXIT_COLOR)
        else:
            brass = "YES" if "brass" in keys else "NO"
            rifle = "YES" if "rifle" in keys else "NO"
            self._font.draw(24, HEIGHT - 29, f"BRASS KEY {brass}  RIFLE KEY {rifle}  [F] OPEN", KEY_COLOR)
        if world.message_time > 0:
            fill_rect(12, HEIGHT - 82, 548, HEIGHT - 48, BACKGROUND)
            self._font.draw(24, HEIGHT - 65, world.message, SIGHT)

    def draw_result_screen(self, *, cleared: bool) -> None:
        center_x, center_y = WIDTH // 2, HEIGHT // 2
        label = "ESCAPED" if cleared else "YOU DIED"
        accent = EXIT_COLOR if cleared else HEALTH_DANGER
        background = (15, 26, 20) if cleared else (24, 15, 17)
        button = (35, 72, 49) if cleared else (72, 38, 39)
        fill_rect(0, 0, WIDTH - 1, HEIGHT - 1, background)
        fill_rect(center_x - 214, center_y - 105, center_x + 214, center_y + 105, BACKGROUND)
        fill_rect(center_x - 214, center_y + 102, center_x + 214, center_y + 105, accent)
        self._draw_centered(self._result_font, center_y + 44, label, accent)
        fill_rect(center_x - 122, center_y - 36, center_x + 122, center_y + 4, button)
        self._draw_centered(self._font, center_y - 16, "[ENTER] RESTART", SIGHT)
        self._draw_centered(self._font, center_y - 68, "[ESC] QUIT", SIGHT)

    def draw_wave_status(self, waves: WaveDirector) -> None:
        left = WIDTH - 268
        fill_rect(left, HEIGHT - 68, WIDTH - 12, HEIGHT - 12, BACKGROUND)
        self._font.draw(left + 12, HEIGHT - 29, f"WAVE {waves.number}/{waves.total}", KEY_COLOR)
        if waves.phase is WavePhase.PREPARING:
            label = f"START IN {ceil(waves.wait)}s"
        elif waves.phase is WavePhase.COMPLETE:
            label = "ALL WAVES CLEARED"
        else:
            label = f"LEFT {waves.remaining:02d}  ALIVE {waves.alive:02d}"
        self._font.draw(left + 12, HEIGHT - 53, label, SIGHT)

    @staticmethod
    def _draw_centered(font: pico.Font, y: int, label: str, color: tuple[int, int, int]) -> None:
        width = c_int()
        TTF_SizeUTF8(font.font, label.encode("utf-8"), byref(width), None)
        font.draw((WIDTH - width.value) // 2, y, label, color)


class TopDownRenderer:
    def __init__(self) -> None:
        self._wall_texture = pico.load_image(str(TEXTURE_DIR / "wall_stone_top_down.png"))
        self._floor_texture = pico.load_image(str(FLOOR_TEXTURE_PATH))
        self._player_sheet = pico.load_image(str(ASSET_DIR / "luger_p08_top_down.png"))
        self._upper_sheet = pico.load_image(str(ASSET_DIR / "luger_p08_top_down_upper.png"))
        self._walk_sheet = pico.load_image(str(ASSET_DIR / "luger_p08_top_down_walk.png"))
        self._rifle_sheet = pico.load_image(str(ASSET_DIR / "stg44_top_down.png"))
        self._shotgun_sheet = pico.load_image(str(ASSET_DIR / "shotgun_top_down.png"))
        self._enemy_sheet = pico.load_image(str(ASSET_DIR / f"{ENEMY_SPRITE}_top_down.png"))
        self._dog_sheet = pico.load_image(str(ASSET_DIR / f"{GUARD_DOG_SPRITE}_top_down.png"))
        self._veteran_sheet = pico.load_image(str(ASSET_DIR / f"{VETERAN_SPRITE}_top_down.png"))
        self._key_sprites = {key_id: create_key_sprite(color) for key_id, color in KEY_COLORS.items()}
        self._ammo_sprite = create_ammo_sprite()
        self._rifle_pickup_sprite = create_pickup_badge(RIFLE_PICKUP_MARKS)
        self._shotgun_pickup_sprite = create_pickup_badge(SHOTGUN_PICKUP_MARKS, SHELL_COLOR)
        self._shell_pickup_sprite = create_pickup_badge(SHELL_PICKUP_MARKS, SHELL_COLOR)
        self._health_pickup_sprite = create_pickup_badge(HEALTH_PICKUP_MARKS, SIGHT,
                                                        background=HEALTH_PICKUP_BACKGROUND)
        self._map_tiles: tuple[str, ...] | None = None
        self._map_texture: pico.Image | None = None
        self.reset_walk()

    def reset_walk(self) -> None:
        self._walk_distance = 0.0
        self._walk_angle = 0.0
        self._walking = False

    def update_walk(self, dx: float, dy: float) -> None:
        distance = hypot(dx, dy)
        self._walking = distance > 1e-6
        if self._walking:
            self._walk_distance = (self._walk_distance + distance) % TOP_DOWN_WALK_CYCLE_DISTANCE
            self._walk_angle = atan2(dy, dx)

    def draw(self, world: World, weapon: Weapon) -> None:
        fill_rect(0, 0, WIDTH - 1, HEIGHT - 1, BACKGROUND)
        scale = TOP_DOWN_TILE_SIZE
        player = world.player
        center_x, center_y = WIDTH // 2, HEIGHT // 2
        rotation = pi / 2 - player.angle
        cos_rotation, sin_rotation = cos(rotation), sin(rotation)

        def project(x: float, y: float) -> tuple[float, float]:
            dx, dy = x - player.x, y - player.y
            return (center_x + (dx * cos_rotation - dy * sin_rotation) * scale,
                    center_y + (dx * sin_rotation + dy * cos_rotation) * scale)

        if self._map_texture is None or self._map_tiles != world.tiles:
            self._cache_map(world, scale)
        map_x, map_y = project(world.width / 2, world.height / 2)
        self._map_texture.rotate_draw(rotation, map_x, map_y)

        for door in world.doors.values():
            if not door.is_open:
                x, y = project(door.x + 0.5, door.y + 0.5)
                color = DOOR_COLORS.get(door.key_id, DOOR_COLOR)
                sdl2.SDL_SetTextureColorMod(self._wall_texture.texture, *color)
                self._wall_texture.rotate_draw(rotation, x, y, scale, scale)
                sdl2.SDL_SetTextureColorMod(self._wall_texture.texture, 255, 255, 255)

        for key in world.keys:
            x, y = project(key.x, key.y)
            sprite = self._key_sprites.get(key.key_id, self._key_sprites["brass"])
            sprite.rotate_draw(rotation, x, y, scale * 0.6, scale * 0.6)

        for enemy in world.enemies:
            x, y = project(enemy.x, enemy.y)
            if isinstance(enemy, VeteranSoldier):
                sheet = self._veteran_sheet
            elif isinstance(enemy, GuardDog):
                sheet = self._dog_sheet
            else:
                sheet = self._enemy_sheet
            color = ENEMY_HIT_COLOR if enemy.hit_flash > 0 else (255, 255, 255)
            sdl2.SDL_SetTextureColorMod(sheet.texture, *color)
            try:
                self._draw_frame(sheet, enemy.sprite_frame, x, y, enemy.angle + rotation, scale)
            finally:
                sdl2.SDL_SetTextureColorMod(sheet.texture, 255, 255, 255)

        for pickup in world.ammo_pickups:
            x, y = project(pickup.x, pickup.y)
            self._ammo_sprite.rotate_draw(rotation, x, y, scale * 0.5, scale * 0.5)

        for pickups, sprite, size in (
            (world.rifle_pickups, self._rifle_pickup_sprite, 0.7),
            (world.shotgun_pickups, self._shotgun_pickup_sprite, 0.7),
            (world.shell_pickups, self._shell_pickup_sprite, 0.5),
            (world.health_pickups, self._health_pickup_sprite, 0.55),
        ):
            for pickup in pickups:
                x, y = project(pickup.x, pickup.y)
                sprite.draw(x, y, scale * size, scale * size)

        laser_x, laser_y = project(*weapon.aim_point(world))
        laser_x, laser_y = round(laser_x), round(laser_y)
        pico.draw_line(center_x, center_y, laser_x, laser_y, *TOP_DOWN_LASER)
        fill_rect(laser_x - 1, laser_y - 1, laser_x + 1, laser_y + 1, TOP_DOWN_LASER_DOT)
        if isinstance(weapon, Shotgun):
            for offset in (weapon.SPREAD[0], weapon.SPREAD[-1]):
                edge_x, edge_y = project(*weapon.aim_point(world, offset, limit=2.0))
                pico.draw_line(center_x, center_y, round(edge_x), round(edge_y), *TOP_DOWN_LASER)

        for bullet in world.bullets:
            x, y = project(bullet.x, bullet.y)
            fill_rect(x - 2, y - 2, x + 2, y + 2, SHOT)

        for bullet in world.enemy_bullets:
            x, y = project(bullet.x, bullet.y)
            fill_rect(x - 2, y - 2, x + 2, y + 2, ENEMY_SHOT)

        if isinstance(weapon, Shotgun):
            player_sheet = self._shotgun_sheet
        elif isinstance(weapon, StG44):
            player_sheet = self._rifle_sheet
        elif self._walking:
            walk_frame = int(TOP_DOWN_WALK_FRAMES * self._walk_distance / TOP_DOWN_WALK_CYCLE_DISTANCE)
            self._draw_frame(self._walk_sheet, walk_frame, center_x, center_y,
                             self._walk_angle + rotation, scale)
            player_sheet = self._upper_sheet
        else:
            player_sheet = self._player_sheet
        self._draw_frame(player_sheet, weapon.sprite_frame, center_x, center_y, pi / 2, scale)

    def _cache_map(self, world: World, scale: int) -> None:
        # Rotate the tiles as one image to avoid gaps along separately rotated edges.
        renderer = pico_canvas.renderer
        texture = sdl2.SDL_CreateTexture(renderer, sdl2.SDL_PIXELFORMAT_RGBA32,
                                         sdl2.SDL_TEXTUREACCESS_TARGET,
                                         world.width * scale, world.height * scale)
        if not texture:
            raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
        image = pico.Image(texture)
        previous = sdl2.SDL_GetRenderTarget(renderer)
        if sdl2.SDL_SetRenderTarget(renderer, texture) != 0:
            raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
        try:
            for y, row in enumerate(reversed(world.tiles)):
                for x, tile in enumerate(row):
                    tile_image = self._wall_texture if tile == "#" else self._floor_texture
                    rect = sdl2.SDL_Rect(x * scale, y * scale, scale, scale)
                    sdl2.SDL_RenderCopy(renderer, tile_image.texture, None, rect)
        finally:
            sdl2.SDL_SetRenderTarget(renderer, previous)
        self._map_texture = image
        self._map_tiles = world.tiles

    @staticmethod
    def _draw_frame(sheet: pico.Image, frame: int, x: float, y: float, angle: float, size: int) -> None:
        cell = TOP_DOWN_CELL_SIZE
        left, bottom = sheet_cell(sheet, frame, cell, cell)
        sheet.clip_composite_draw(left, bottom, cell, cell, angle, '', x, y, size, size)


class FirstPersonRenderer:
    def __init__(self) -> None:
        self._wall_texture = pico.load_image(str(TEXTURE_DIR / "wall_stone_blocks.png"))
        self._floor = FloorRenderer(FLOOR_TEXTURE_PATH, WIDTH, HEIGHT, CAMERA_PLANE)
        self.pistol_sheet = pico.load_image(str(PISTOL_SHEET_PATH))
        self._rifle_sheet = pico.load_image(str(ASSET_DIR / "stg44_first_person.png"))
        self._shotgun_sheet = pico.load_image(str(ASSET_DIR / "shotgun_first_person.png"))
        self._enemy_sheet = pico.load_image(str(ASSET_DIR / f"{ENEMY_SPRITE}_first_person.png"))
        self._dog_sheet = pico.load_image(str(ASSET_DIR / f"{GUARD_DOG_SPRITE}_first_person.png"))
        self._veteran_sheet = pico.load_image(str(ASSET_DIR / f"{VETERAN_SPRITE}_first_person.png"))
        self._key_sprites = {key_id: create_key_sprite(color) for key_id, color in KEY_COLORS.items()}
        self._ammo_sprite = create_ammo_sprite()
        self._rifle_pickup_sprite = create_pickup_badge(RIFLE_PICKUP_MARKS)
        self._shotgun_pickup_sprite = create_pickup_badge(SHOTGUN_PICKUP_MARKS, SHELL_COLOR)
        self._shell_pickup_sprite = create_pickup_badge(SHELL_PICKUP_MARKS, SHELL_COLOR)
        self._health_pickup_sprite = create_pickup_badge(HEALTH_PICKUP_MARKS, SIGHT,
                                                        background=HEALTH_PICKUP_BACKGROUND)
        self.reset_walk()

    def reset_walk(self) -> None:
        self._walk_phase = 0.0
        self._walk_amount = 0.0

    def update_walk(self, distance: float, dt: float) -> None:
        self._walk_phase = (self._walk_phase + tau * distance / WEAPON_BOB_CYCLE_DISTANCE) % tau
        target = 1.0 if distance > 1e-6 else 0.0
        blend = 1 - exp(-WEAPON_BOB_RESPONSE * dt)
        self._walk_amount += (target - self._walk_amount) * blend

    def draw(self, world: World, weapon: Weapon) -> None:
        horizon = HEIGHT // 2
        fill_rect(0, horizon, WIDTH - 1, HEIGHT - 1, CEILING)

        player = world.player
        facing_x, facing_y = cos(player.angle), sin(player.angle)
        self._floor.draw(player.x, player.y, facing_x, facing_y)
        focal_length = WIDTH / (2 * CAMERA_PLANE)
        depths = []
        for column in range(COLUMN_COUNT):
            offset = (2 * (column + 0.5) / COLUMN_COUNT - 1) * CAMERA_PLANE
            ray_x = facing_x + facing_y * offset
            ray_y = facing_y - facing_x * offset
            # The ray is unnormalized, so the hit parameter is forward depth.
            hit = cast_wall(world, player.x, player.y, ray_x, ray_y)
            if hit is None:
                depths.append(float("inf"))
                continue
            depths.append(hit.distance)
            wall_height = max(1, round(focal_length / max(hit.distance, NEAR)))
            brightness = max(0.26, 1.0 / (1 + hit.distance * 0.15))
            if not hit.vertical:
                brightness *= 0.76
            door = world.doors.get((hit.tile_x, hit.tile_y))
            if door is None:
                color = (255, 255, 255)
            else:
                color = DOOR_COLORS.get(door.key_id, DOOR_COLOR)
            shade = tuple(round(channel * brightness) for channel in color)
            along_wall = (player.y + ray_y * hit.distance if hit.vertical
                          else player.x + ray_x * hit.distance)
            wall = self._wall_texture
            tex_x = int((along_wall - floor(along_wall)) * wall.w)
            if (hit.vertical and ray_x > 0) or (not hit.vertical and ray_y < 0):
                tex_x = wall.w - 1 - tex_x

            left = column * WIDTH // COLUMN_COUNT
            right = (column + 1) * WIDTH // COLUMN_COUNT
            sdl2.SDL_SetTextureColorMod(wall.texture, *shade)
            wall.clip_draw(tex_x, 0, 1, wall.h, (left + right) / 2,
                           horizon, right - left, wall_height)

        self._draw_objects(world, facing_x, facing_y, focal_length, depths)
        self._draw_weapon(weapon)

    def _draw_objects(self, world, facing_x, facing_y, focal_length, depths):
        player = world.player
        projected = []
        for item in [*world.enemies, *world.keys, *world.ammo_pickups,
                     *world.rifle_pickups, *world.shotgun_pickups, *world.shell_pickups, *world.health_pickups,
                     *world.enemy_bullets]:
            dx, dy = item.x - player.x, item.y - player.y
            depth = dx * facing_x + dy * facing_y
            if depth > NEAR:
                side = dx * facing_y - dy * facing_x
                projected.append((depth, side, item))

        column_width = WIDTH // COLUMN_COUNT
        for depth, side, item in sorted(projected, key=lambda entry: entry[0], reverse=True):
            center = WIDTH / 2 + focal_length * side / depth
            if isinstance(item, Bullet):
                self._draw_enemy_bullet(center, depth, focal_length, depths)
                continue
            if isinstance(item, Enemy):
                if isinstance(item, VeteranSoldier):
                    sheet = self._veteran_sheet
                elif isinstance(item, GuardDog):
                    sheet = self._dog_sheet
                else:
                    sheet = self._enemy_sheet
                cell = FIRST_PERSON_ENEMY_CELL
                # The dog is drawn shorter within the same ground-aligned cell.
                world_size = 1.0
                frame = item.sprite_frame
                color = ENEMY_HIT_COLOR if item.hit_flash > 0 else (255, 255, 255)
            else:
                if isinstance(item, RiflePickup):
                    sheet = self._rifle_pickup_sprite
                elif isinstance(item, ShotgunPickup):
                    sheet = self._shotgun_pickup_sprite
                elif isinstance(item, ShellPickup):
                    sheet = self._shell_pickup_sprite
                elif isinstance(item, HealthPickup):
                    sheet = self._health_pickup_sprite
                elif isinstance(item, AmmoPickup):
                    sheet = self._ammo_sprite
                else:
                    sheet = self._key_sprites.get(item.key_id, self._key_sprites["brass"])
                cell = sheet.w
                world_size = 0.4 if isinstance(item, (RiflePickup, ShotgunPickup)) else 0.3
                frame = 0
                color = (255, 255, 255)
            center_y = HEIGHT / 2 + focal_length * (world_size / 2 - 0.5) / depth
            size = max(1, round(focal_length * world_size / depth))
            sprite_left = round(center - size / 2)
            left = max(0, sprite_left)
            right = min(WIDTH, sprite_left + size)
            if left >= right:
                continue

            cell_left, cell_bottom = sheet_cell(sheet, frame, cell, cell)
            last_column = (right - 1) // column_width
            span_left = None
            # Draw contiguous visible columns in one clip, leaving wall-covered gaps.
            sdl2.SDL_SetTextureColorMod(sheet.texture, *color)
            try:
                for column in range(left // column_width, last_column + 2):
                    if column <= last_column and depth < depths[column]:
                        if span_left is None:
                            span_left = max(left, column * column_width)
                    elif span_left is not None:
                        span_right = min(right, column * column_width)
                        source_left = (span_left - sprite_left) * cell // size
                        source_right = ceil((span_right - sprite_left) * cell / size)
                        sheet.clip_draw(
                            cell_left + source_left, cell_bottom, source_right - source_left, cell,
                            (span_left + span_right) / 2, center_y, span_right - span_left, size,
                        )
                        span_left = None
            finally:
                sdl2.SDL_SetTextureColorMod(sheet.texture, 255, 255, 255)

    @staticmethod
    def _draw_enemy_bullet(center, depth, focal_length, depths) -> None:
        center_y = round(HEIGHT / 2 + focal_length * (ENEMY_SHOT_HEIGHT - 0.5) / depth)
        radius = max(2, min(8, round(focal_length * 0.015 / depth)))
        x = round(center)
        left, right = max(0, x - radius), min(WIDTH, x + radius + 1)
        bottom, top = max(0, center_y - radius), min(HEIGHT - 1, center_y + radius)
        if left >= right or bottom > top:
            return

        column_width = WIDTH // COLUMN_COUNT
        for column in range(left // column_width, (right - 1) // column_width + 1):
            if depth < depths[column]:
                span_left = max(left, column * column_width)
                span_right = min(right, (column + 1) * column_width) - 1
                fill_rect(span_left, bottom, span_right, top, ENEMY_SHOT)

    def _draw_weapon(self, weapon: Weapon) -> None:
        center_x, center_y = WIDTH // 2, HEIGHT // 2
        frame = weapon.sprite_frame
        if isinstance(weapon, Shotgun):
            sheet = self._shotgun_sheet
            scale = SHOTGUN_SCALE
            front_x, front_y = SHOTGUN_FRONT_SIGHT
            rear_x, rear_y = SHOTGUN_REAR_SIGHT
        elif isinstance(weapon, StG44):
            sheet = self._rifle_sheet
            scale = RIFLE_SCALE
            front_x, front_y = RIFLE_FRONT_SIGHT
            rear_x, rear_y = RIFLE_REAR_SIGHT
        else:
            sheet = self.pistol_sheet
            scale = PISTOL_SCALE
            front_x, front_y = PISTOL_FRONT_SIGHT
            rear_x, rear_y = PISTOL_REAR_SIGHT
        left, bottom = sheet_cell(sheet, frame, WEAPON_CELL_WIDTH, WEAPON_CELL_HEIGHT)
        draw_width = round(WEAPON_CELL_WIDTH * scale)
        draw_height = round(WEAPON_CELL_HEIGHT * scale)
        crosshair_row = WEAPON_CELL_HEIGHT - center_y / scale
        # Extend the sight line to the crosshair height before placing the sprite.
        sight_x = front_x + (crosshair_row - front_y) * (rear_x - front_x) / (rear_y - front_y)
        swing = sin(self._walk_phase)
        bob_x = WEAPON_BOB_HORIZONTAL * self._walk_amount * swing
        bob_y = -WEAPON_BOB_VERTICAL * self._walk_amount * swing ** 2
        draw_x = round(center_x + draw_width / 2 - sight_x * scale + bob_x)
        draw_y = round(draw_height / 2 + bob_y)
        sheet.clip_draw(left, bottom, WEAPON_CELL_WIDTH, WEAPON_CELL_HEIGHT,
                        draw_x, draw_y, draw_width, draw_height)

        sight_color = SHOT if frame == 1 else SIGHT
        pico.draw_line(center_x - 9, center_y, center_x - 3, center_y, *sight_color)
        pico.draw_line(center_x + 3, center_y, center_x + 9, center_y, *sight_color)
        pico.draw_line(center_x, center_y - 9, center_x, center_y - 3, *sight_color)
        pico.draw_line(center_x, center_y + 3, center_x, center_y + 9, *sight_color)
        if isinstance(weapon, Shotgun):
            for offset in (-18, 18):
                x = center_x + offset
                pico.draw_line(x, center_y - 3, x, center_y + 3, *sight_color)
