"""Pico2d drawing code for the prototype."""

from ctypes import byref, c_int
from math import atan2, ceil, cos, exp, floor, hypot, pi, sin, tan, tau
from pathlib import Path
import sys

import pico2d as pico
import sdl2
from pico2d import pico2d as pico_canvas
from sdl2.sdlttf import TTF_SizeUTF8

from combat import Loadout, Shotgun, StG44, Weapon
from floor_render import FloorRenderer
from survival import WaveDirector, WavePhase
from world import (
    AmmoPickup, BreachFlash, Bullet, DebrisParticle, Enemy, GuardDog, HealthPickup, HitlerBoss,
    Player, RifleAmmoPickup, RiflePickup, ShellPickup, ShotgunPickup, VeteranSoldier, World,
)
from raycast import cast_wall


WIDTH, HEIGHT = 960, 576
BACKGROUND = (23, 25, 26)
SHOT = (255, 217, 127)
ENEMY_SHOT = (110, 218, 255)
BOSS_SHOT = (255, 130, 68)
ENEMY_SHOT_HEIGHT = 0.58  # World height above the floor.
CEILING = (34, 36, 39)
SIGHT = (232, 225, 209)
COLUMN_COUNT = 160
FOV = pi / 3
CAMERA_PLANE = tan(FOV / 2)
NEAR = 0.01
_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSET_DIR = _BASE_DIR / "assets"
FONT_PATH = Path(pico.__file__).resolve().parent / "data" / "ConsolaMalgun.ttf"
TEXTURE_DIR = ASSET_DIR / "textures"
FLOOR_TEXTURE_PATH = TEXTURE_DIR / "floor_stone_flags.png"
ENEMY_SPRITE = "enemy_wehrmacht_infantry_pistol"
GUARD_DOG_SPRITE = "enemy_guard_dog"
VETERAN_SPRITE = "enemy_ss_officer"
BOSS_SPRITE = "enemy_boss_hitler"
BOSS_SCALE = 1.15
BOSS_BAR_COLOR = (214, 58, 48)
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
KEY_ORDER = ("brass", "rifle", "exit")
KEY_COLORS = {"brass": KEY_COLOR, "rifle": (132, 207, 255), "exit": EXIT_COLOR}
DOOR_COLOR = (173, 120, 57)
DOOR_COLORS = {"rifle": (97, 153, 199), "exit": (74, 170, 110)}
HEALTH_COLOR = (148, 182, 118)
HEALTH_DANGER = (255, 100, 91)
HEALTH_TRACK = (40, 36, 34)
HUD_BG = (16, 19, 22)
HUD_BORDER = (74, 67, 58)
HUD_INNER = (36, 40, 44)
HUD_ACCENT = (211, 147, 86)
HUD_MUTED = (150, 145, 136)
HUD_SLOT_BG = (24, 28, 32)
HUD_SLOT_BORDER = (56, 53, 49)
HUD_TAB_ACTIVE_BG = (101, 57, 35)
HUD_TAB_ACTIVE_TEXT = (255, 239, 212)
HIT_BORDER_COLOR = (225, 34, 28)
HIT_BORDER_WIDTH = 24
KEY_SPRITE_GRID = (
    "................",
    "................",
    "................",
    "................",
    "..oooo..........",
    ".oHHBBo.........",
    "oHBooBBo........",
    "oHo..oBoooooooo.",
    "oHo..oBHHHHHHBo.",
    "oHo..oSBBBBBSSo.",
    "oSSooSSoooBooBo.",
    ".oSSSSo..oSooSo.",
    "..oooo....o.oSo.",
    ".............o..",
    "................",
    "................",
)
RIFLE_PICKUP_MARKS = ((3, 13, 6, 5), (9, 12, 13, 4), (22, 13, 7, 2),
                     (12, 16, 3, 3), (17, 16, 4, 4), (18, 20, 4, 2))
SHOTGUN_PICKUP_MARKS = ((3, 15, 7, 5), (9, 13, 13, 4), (22, 13, 7, 2), (14, 17, 3, 3))
SHELL_PICKUP_MARKS = ((6, 11, 4, 10), (14, 11, 4, 10), (22, 11, 4, 10))
SHELL_COLOR = (240, 105, 84)
RIFLE_AMMO_PICKUP_MARKS = ((6, 10, 6, 6), (8, 15, 6, 5), (10, 19, 6, 4),
                           (18, 10, 6, 6), (20, 15, 6, 5), (22, 19, 6, 4))
RIFLE_AMMO_COLOR = (132, 207, 255)
RIFLE_AMMO_BACKGROUND = (30, 48, 66)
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
    r, g, b = color
    palette = {
        "o": (max(12, r // 5), max(12, g // 5), max(12, b // 5)),
        "S": (r * 62 // 100, g * 62 // 100, b * 62 // 100),
        "B": color,
        "H": (min(255, r + (255 - r) * 58 // 100),
              min(255, g + (255 - g) * 58 // 100),
              min(255, b + (255 - b) * 58 // 100)),
    }
    try:
        sdl2.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        sdl2.SDL_RenderClear(renderer)
        for row_idx, row in enumerate(KEY_SPRITE_GRID):
            for col_idx, token in enumerate(row):
                pixel = palette.get(token)
                if pixel is None:
                    continue
                sdl2.SDL_SetRenderDrawColor(renderer, *pixel, 255)
                sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(col_idx * 2, row_idx * 2, 2, 2))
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


def create_rubble_sprite() -> pico.Image:
    """Create a scorched blast crater + scattered stone chunks decal for breached wall tiles."""
    renderer = pico_canvas.renderer
    texture = sdl2.SDL_CreateTexture(renderer, sdl2.SDL_PIXELFORMAT_RGBA32,
                                     sdl2.SDL_TEXTUREACCESS_TARGET, 48, 48)
    if not texture:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    image = pico.Image(texture)
    previous = sdl2.SDL_GetRenderTarget(renderer)
    if sdl2.SDL_SetRenderTarget(renderer, texture) != 0:
        raise OSError(sdl2.SDL_GetError().decode("utf-8", errors="replace"))
    try:
        sdl2.SDL_SetRenderDrawBlendMode(renderer, sdl2.SDL_BLENDMODE_BLEND)
        sdl2.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        sdl2.SDL_RenderClear(renderer)
        # Scorched blast mark in center
        for inset, alpha in ((6, 68), (11, 95), (15, 115)):
            sdl2.SDL_SetRenderDrawColor(renderer, 18, 15, 13, alpha)
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(inset, inset, 48 - inset * 2, 48 - inset * 2))
        # Scattered jagged stone chunks & cracks around the broken wall footprint
        chunks = (
            (3, 5, 7, 6, (108, 112, 120)),
            (13, 3, 6, 4, (84, 88, 95)),
            (32, 4, 9, 6, (124, 128, 136)),
            (39, 13, 6, 7, (92, 96, 104)),
            (4, 21, 5, 6, (116, 120, 128)),
            (37, 29, 8, 7, (110, 114, 122)),
            (5, 36, 9, 7, (96, 100, 108)),
            (19, 39, 7, 5, (132, 134, 140)),
            (29, 38, 6, 6, (82, 86, 92)),
            (17, 17, 5, 4, (128, 124, 118)),
            (27, 24, 4, 5, (104, 106, 112)),
        )
        for x, y, w, h, col in chunks:
            sdl2.SDL_SetRenderDrawColor(renderer, 20, 20, 22, 220)
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(x - 1, y - 1, w + 2, h + 2))
            sdl2.SDL_SetRenderDrawColor(renderer, *col, 240)
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(x, y, w, h))
            sdl2.SDL_SetRenderDrawColor(renderer, min(255, col[0] + 28),
                                        min(255, col[1] + 28), min(255, col[2] + 26), 220)
            sdl2.SDL_RenderFillRect(renderer, sdl2.SDL_Rect(x, y, w, max(1, h // 3)))
    finally:
        sdl2.SDL_SetRenderTarget(renderer, previous)
    sdl2.SDL_SetTextureBlendMode(texture, sdl2.SDL_BLENDMODE_BLEND)
    return image


def _camera_shake(world: World) -> tuple[float, float]:
    """Compute decaying screen shake offset in pixels for explosions and pre-breach tremors."""
    if world.screen_shake > 0 and world.screen_shake_duration > 0:
        ratio = world.screen_shake / world.screen_shake_duration
        amp = 13.0 * (ratio ** 1.35)
        phase = (world.screen_shake_duration - world.screen_shake) * 68.0
        return sin(phase) * amp, cos(phase * 1.37) * amp * 0.85
    if world.breach_warning_tile is not None and world.breach_warning_progress > 0.25:
        ratio = (world.breach_warning_progress - 0.25) / 0.75
        amp = 2.6 * (ratio ** 1.5)
        phase = world.breach_warning_progress * 95.0
        return sin(phase) * amp, cos(phase * 1.43) * amp
    return 0.0, 0.0


def fill_rect(x1, y1, x2, y2, color):
    pico.draw_rectangle(x1, y1, x2, y2, *color, filled=True)


def draw_rect_alpha(x1: int, y1: int, x2: int, y2: int,
                    color: tuple[int, int, int], alpha: int, *, filled: bool = True) -> None:
    renderer = pico_canvas.renderer
    previous_blend = sdl2.SDL_BlendMode()
    sdl2.SDL_GetRenderDrawBlendMode(renderer, byref(previous_blend))
    sdl2.SDL_SetRenderDrawBlendMode(renderer, sdl2.SDL_BLENDMODE_BLEND)
    try:
        pico.draw_rectangle(x1, y1, x2, y2, *color, alpha, filled=filled)
    finally:
        sdl2.SDL_SetRenderDrawBlendMode(renderer, previous_blend)


def draw_hud_panel(x1: int, y1: int, x2: int, y2: int, *,
                   accent: tuple[int, int, int] = HUD_ACCENT,
                   border: tuple[int, int, int] = HUD_BORDER,
                   bg: tuple[int, int, int] = HUD_BG,
                   alpha: int = 216) -> None:
    draw_rect_alpha(x1, y1, x2, y2, bg, alpha, filled=True)
    draw_rect_alpha(x1 + 1, y1 + 1, x2 - 1, y2 - 1, HUD_INNER, 130, filled=False)
    draw_rect_alpha(x1, y1, x2, y2, border, 235, filled=False)
    draw_rect_alpha(x1, y2 - 1, x2, y2, accent, 255, filled=True)


def _lighten(color: tuple[int, int, int], amount: float = 0.35) -> tuple[int, int, int]:
    return tuple(min(255, round(channel + (255 - channel) * amount)) for channel in color)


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

    def draw(self, selected: int, *, subtitle: str = "Survive the waves. Reach the exit.") -> None:
        fill_rect(0, 0, WIDTH - 1, HEIGHT - 1, (16, 19, 21))
        self._draw_art()
        fill_rect(self.ART_LEFT - 1, 0, self.ART_LEFT, HEIGHT - 1, (76, 59, 47))
        fill_rect(52, 463, 107, 466, (203, 136, 77))
        self._title.draw(49, 406, "PICOSTEIN", (244, 229, 204))
        self._caption.draw(52, 352, subtitle, (180, 171, 158))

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
        self._font_small = pico.load_font(str(FONT_PATH), 13)
        self._font = pico.load_font(str(FONT_PATH), 17)
        self._font_large = pico.load_font(str(FONT_PATH), 26)
        self._result_font = pico.load_font(str(FONT_PATH), 52)
        self._key_sprites = {key_id: create_key_sprite(color) for key_id, color in KEY_COLORS.items()}

    def draw(self, loadout: Loadout) -> None:
        weapon = loadout.active
        left, bottom, right, top = 14, 14, 272, 78
        if weapon.rounds == 0 and not weapon.reloading:
            accent = HEALTH_DANGER
        elif weapon.reloading:
            accent = SHOT
        else:
            accent = HUD_ACCENT
        draw_hud_panel(left, bottom, right, top, accent=accent)

        # Weapon name + compact status pill on the upper row.
        self._font_small.draw(left + 12, top - 15, weapon.NAME, HUD_MUTED)
        badge_text = ""
        badge_bg = (36, 40, 44)
        badge_border = HUD_SLOT_BORDER
        badge_fg = SIGHT
        if weapon.reloading:
            badge_text = "RELOADING"
            badge_bg = (74, 54, 24)
            badge_border = SHOT
            badge_fg = SHOT
        elif weapon.rounds == 0 and weapon.reserve == 0:
            badge_text = "NO AMMO"
            badge_bg = (78, 28, 28)
            badge_border = HEALTH_DANGER
            badge_fg = HEALTH_DANGER
        elif weapon.reserve and weapon.rounds < weapon.MAGAZINE_SIZE:
            badge_text = "[R] RELOAD"
            badge_bg = (34, 38, 42)
            badge_border = (96, 88, 76)
            badge_fg = (224, 214, 196)
        if badge_text:
            badge_w = self._text_width(self._font_small, badge_text) + 14
            badge_right = right - 10
            badge_left = badge_right - badge_w
            draw_rect_alpha(badge_left, top - 24, badge_right, top - 7, badge_bg, 230, filled=True)
            draw_rect_alpha(badge_left, top - 24, badge_right, top - 7, badge_border, 230, filled=False)
            self._font_small.draw(badge_left + 7, top - 15, badge_text, badge_fg)

        # Large magazine count + reserve count.
        mag_text = f"{weapon.rounds:02d}"
        low_ammo = weapon.rounds <= max(1, weapon.MAGAZINE_SIZE // 4)
        mag_color = HEALTH_DANGER if weapon.rounds == 0 else (SHOT if low_ammo else (248, 240, 224))
        self._font_large.draw(left + 12, bottom + 28, mag_text, mag_color)
        mag_w = self._text_width(self._font_large, mag_text)
        self._font.draw(left + 18 + mag_w, bottom + 24, f"/ {weapon.reserve:02d}", HUD_MUTED)

        # Slim magazine bar along the bottom interior.
        bar_left, bar_right = left + 12, right - 12
        bar_bottom, bar_top = bottom + 8, bottom + 11
        draw_rect_alpha(bar_left, bar_bottom, bar_right, bar_top, HEALTH_TRACK, 230, filled=True)
        if weapon.MAGAZINE_SIZE > 0 and weapon.rounds > 0:
            bar_w = bar_right - bar_left + 1
            filled = max(2, round(bar_w * weapon.rounds / weapon.MAGAZINE_SIZE))
            bar_color = SHOT if low_ammo else HUD_ACCENT
            draw_rect_alpha(bar_left, bar_bottom, bar_left + filled - 1, bar_top, bar_color, 255, filled=True)

        # Weapon selector tabs above the card once additional weapons are unlocked.
        if loadout.rifle is not None or loadout.shotgun is not None:
            slots: list[tuple[str, bool]] = [("[1] P08", weapon is loadout.pistol)]
            if loadout.rifle is not None:
                slots.append(("[2] STG44", weapon is loadout.rifle))
            if loadout.shotgun is not None:
                slots.append(("[3] SHOTGUN", weapon is loadout.shotgun))
            tab_x = left
            tab_bottom, tab_top = top + 5, top + 27
            for label, active in slots:
                tab_w = self._text_width(self._font_small, label) + 16
                tab_bg = HUD_TAB_ACTIVE_BG if active else HUD_BG
                tab_border = HUD_ACCENT if active else HUD_BORDER
                tab_fg = HUD_TAB_ACTIVE_TEXT if active else HUD_MUTED
                draw_rect_alpha(tab_x, tab_bottom, tab_x + tab_w, tab_top, tab_bg, 225, filled=True)
                draw_rect_alpha(tab_x, tab_bottom, tab_x + tab_w, tab_top, tab_border, 240, filled=False)
                if active:
                    draw_rect_alpha(tab_x, tab_top - 1, tab_x + tab_w, tab_top, HUD_ACCENT, 255, filled=True)
                self._font_small.draw(tab_x + 8, (tab_bottom + tab_top) // 2, label, tab_fg)
                tab_x += tab_w + 5

    def draw_health(self, player: Player) -> None:
        left, bottom, right, top = WIDTH - 236, 14, WIDTH - 14, 78
        low_health = player.health <= 25
        danger = player.hit_flash > 0 or low_health
        accent = HEALTH_DANGER if danger else HEALTH_COLOR
        border = HEALTH_DANGER if player.hit_flash > 0 else HUD_BORDER
        draw_hud_panel(left, bottom, right, top, accent=accent, border=border)

        # Crisp medical cross emblem + label on upper-left.
        cross_x, cross_y = left + 18, top - 20
        cross_color = HEALTH_DANGER if danger else HEALTH_COLOR
        draw_rect_alpha(cross_x - 2, cross_y - 6, cross_x + 2, cross_y + 6, cross_color, 255, filled=True)
        draw_rect_alpha(cross_x - 6, cross_y - 2, cross_x + 6, cross_y + 2, cross_color, 255, filled=True)
        self._font_small.draw(left + 32, cross_y, "HEALTH", HUD_MUTED)

        # Right-aligned numeric readout.
        max_text = f"/ {player.MAX_HEALTH}"
        hp_text = f"{player.health}"
        max_w = self._text_width(self._font_small, max_text)
        hp_w = self._text_width(self._font_large, hp_text)
        hp_color = HEALTH_DANGER if danger else (248, 240, 224)
        self._font_small.draw(right - 12 - max_w, top - 23, max_text, HUD_MUTED)
        self._font_large.draw(right - 16 - max_w - hp_w, top - 20, hp_text, hp_color)

        # Segmented health bar with highlight sheen.
        track_left, track_right = left + 12, right - 12
        track_bottom, track_top = bottom + 11, bottom + 23
        draw_rect_alpha(track_left, track_bottom, track_right, track_top, HEALTH_TRACK, 235, filled=True)
        draw_rect_alpha(track_left, track_bottom, track_right, track_top, HUD_SLOT_BORDER, 210, filled=False)
        track_width = track_right - track_left - 1
        filled = round(track_width * player.health / player.MAX_HEALTH)
        if filled > 0:
            bar_color = HEALTH_DANGER if low_health else HEALTH_COLOR
            fill_x2 = track_left + filled
            draw_rect_alpha(track_left + 1, track_bottom + 1, fill_x2, track_top - 1, bar_color, 255, filled=True)
            draw_rect_alpha(track_left + 1, track_top - 3, fill_x2, track_top - 1,
                            _lighten(bar_color, 0.35), 255, filled=True)
        for quarter in (1, 2, 3):
            tick_x = track_left + round((track_right - track_left) * quarter / 4)
            draw_rect_alpha(tick_x, track_bottom + 1, tick_x, track_top - 1, HUD_BG, 165, filled=True)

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
        owned_keys = world.player.keys

        # Determine which key types exist in this map/wave set, in canonical order.
        present_keys = (
            set(owned_keys)
            | {key.key_id for key in world.keys}
            | {door.key_id for door in world.doors.values()}
            | {wave.reward_key for wave in waves.waves if wave.reward_key}
        )
        key_slots = [key_id for key_id in KEY_ORDER if key_id in present_keys]
        if not key_slots:
            key_slots = list(KEY_ORDER)

        # Compact top-left Key Icon Tray (visual key icons instead of text).
        slot_size = 34
        slot_gap = 6
        pad_x = 8
        tray_left = 14
        tray_top = HEIGHT - 14
        tray_bottom = tray_top - 46
        tray_right = tray_left + pad_x * 2 + len(key_slots) * slot_size + (len(key_slots) - 1) * slot_gap
        tray_accent = EXIT_COLOR if "exit" in owned_keys else HUD_ACCENT
        draw_hud_panel(tray_left, tray_bottom, tray_right, tray_top, accent=tray_accent)

        slot_bottom = tray_bottom + 6
        slot_top = slot_bottom + slot_size - 1
        for index, key_id in enumerate(key_slots):
            slot_left = tray_left + pad_x + index * (slot_size + slot_gap)
            slot_right = slot_left + slot_size - 1
            owned = key_id in owned_keys
            key_color = KEY_COLORS.get(key_id, KEY_COLOR)
            if owned:
                slot_bg = tuple(max(18, channel // 5) for channel in key_color)
                draw_rect_alpha(slot_left, slot_bottom, slot_right, slot_top, slot_bg, 225, filled=True)
                draw_rect_alpha(slot_left, slot_bottom, slot_right, slot_top, key_color, 235, filled=False)
            else:
                draw_rect_alpha(slot_left, slot_bottom, slot_right, slot_top, HUD_SLOT_BG, 210, filled=True)
                draw_rect_alpha(slot_left, slot_bottom, slot_right, slot_top, HUD_SLOT_BORDER, 185, filled=False)

            sprite = self._key_sprites.get(key_id, self._key_sprites["brass"])
            center_x = (slot_left + slot_right + 1) / 2
            center_y = (slot_bottom + slot_top + 1) / 2
            if owned:
                sdl2.SDL_SetTextureColorMod(sprite.texture, 255, 255, 255)
                sdl2.SDL_SetTextureAlphaMod(sprite.texture, 255)
            else:
                sdl2.SDL_SetTextureColorMod(sprite.texture, 138, 142, 148)
                sdl2.SDL_SetTextureAlphaMod(sprite.texture, 84)
            try:
                sprite.draw(center_x, center_y, 28, 28)
            finally:
                sdl2.SDL_SetTextureColorMod(sprite.texture, 255, 255, 255)
                sdl2.SDL_SetTextureAlphaMod(sprite.texture, 255)

        # Auto-sized centered toast / objective / contextual door prompt in the top-center lane.
        toast_text = ""
        toast_color = SIGHT
        toast_accent = HUD_ACCENT
        if world.message_time > 0 and world.message:
            toast_text = world.message
            upper = toast_text.upper()
            if "EXIT" in upper or "CLEARED" in upper:
                toast_color = EXIT_COLOR
                toast_accent = EXIT_COLOR
            elif "BOSS" in upper or "LOCKED" in upper or "NEED" in upper:
                toast_color = HEALTH_DANGER if "BOSS" in upper else SHOT
                toast_accent = toast_color
            elif "KEY" in upper:
                toast_color = KEY_COLOR
                toast_accent = KEY_COLOR
        elif waves.phase is WavePhase.COMPLETE:
            if "exit" in owned_keys:
                toast_text = "[F] OPEN EXIT AND ESCAPE"
            else:
                toast_text = f"WAVE {waves.total} CLEARED  -  FIND THE EXIT KEY"
            toast_color = EXIT_COLOR
            toast_accent = EXIT_COLOR
        else:
            player = world.player
            hit = cast_wall(world, player.x, player.y, cos(player.angle), sin(player.angle), 1.45)
            if hit is not None:
                door = world.doors.get((hit.tile_x, hit.tile_y))
                if door is not None and not door.is_open:
                    door_color = KEY_COLORS.get(door.key_id, KEY_COLOR)
                    if door.key_id in owned_keys:
                        toast_text = "[F] OPEN DOOR"
                        toast_color = door_color
                        toast_accent = door_color
                    else:
                        toast_text = f"LOCKED  ({door.key_id.upper()} KEY)"
                        toast_color = HUD_MUTED
                        toast_accent = HUD_BORDER

        if toast_text:
            text_w = self._text_width(self._font, toast_text)
            pill_w = text_w + 30
            pill_left = (WIDTH - pill_w) // 2
            pill_right = pill_left + pill_w
            pill_top = HEIGHT - 16
            pill_bottom = pill_top - 32
            draw_hud_panel(pill_left, pill_bottom, pill_right, pill_top, accent=toast_accent, alpha=214)
            self._font.draw(pill_left + 15, (pill_bottom + pill_top) // 2, toast_text, toast_color)

    def draw_result_screen(self, *, cleared: bool) -> None:
        center_x, center_y = WIDTH // 2, HEIGHT // 2
        label = "ESCAPED" if cleared else "YOU DIED"
        accent = EXIT_COLOR if cleared else HEALTH_DANGER
        background = (14, 24, 19) if cleared else (24, 14, 16)
        button = (35, 72, 49) if cleared else (78, 36, 38)
        fill_rect(0, 0, WIDTH - 1, HEIGHT - 1, background)
        draw_hud_panel(center_x - 218, center_y - 110, center_x + 218, center_y + 110,
                       accent=accent, border=accent, bg=HUD_BG, alpha=240)
        self._draw_centered(self._result_font, center_y + 44, label, accent)
        draw_rect_alpha(center_x - 126, center_y - 36, center_x + 126, center_y + 4, button, 240, filled=True)
        draw_rect_alpha(center_x - 126, center_y - 36, center_x + 126, center_y + 4, accent, 220, filled=False)
        self._draw_centered(self._font, center_y - 16, "[ENTER] RESTART", HUD_TAB_ACTIVE_TEXT)
        self._draw_centered(self._font, center_y - 68, "[ESC] QUIT", HUD_MUTED)

    def draw_wave_status(self, waves: WaveDirector) -> None:
        left, right = WIDTH - 208, WIDTH - 14
        bottom, top = HEIGHT - 66, HEIGHT - 14
        if waves.phase is WavePhase.COMPLETE:
            accent = EXIT_COLOR
        elif waves.boss_incoming:
            accent = HEALTH_DANGER
        else:
            accent = KEY_COLOR
        draw_hud_panel(left, bottom, right, top, accent=accent)

        self._font_small.draw(left + 12, top - 16, "WAVE", HUD_MUTED)
        wave_num = f"{waves.number} / {waves.total}"
        wave_w = self._text_width(self._font, wave_num)
        self._font.draw(right - 12 - wave_w, top - 16, wave_num, accent)

        if waves.phase is WavePhase.PREPARING:
            label = f"START IN {ceil(waves.wait)}s"
            sub_color = SIGHT
        elif waves.phase is WavePhase.COMPLETE:
            label = "ALL CLEARED"
            sub_color = EXIT_COLOR
        elif waves.boss_incoming:
            label = f"BOSS IN {ceil(waves.wait)}s"
            sub_color = HEALTH_DANGER
        else:
            label = f"LEFT {waves.remaining:02d}   ALIVE {waves.alive:02d}"
            sub_color = SIGHT
        self._font_small.draw(left + 12, bottom + 14, label, sub_color)

    def draw_boss_health(self, world: World) -> None:
        boss = next((enemy for enemy in world.enemies
                     if isinstance(enemy, HitlerBoss) and enemy.alive), None)
        if boss is None:
            return
        left, right = 248, 712
        bottom, top = HEIGHT - 106, HEIGHT - 58
        draw_hud_panel(left, bottom, right, top, accent=BOSS_BAR_COLOR, border=(130, 56, 48))
        self._font.draw(left + 14, top - 17, boss.NAME, KEY_COLOR)
        hp_label = f"{boss.health} / {boss.MAX_HEALTH}"
        hp_w = self._text_width(self._font_small, hp_label)
        self._font_small.draw(right - 14 - hp_w, top - 17, hp_label, SIGHT)

        track_left, track_right = left + 14, right - 14
        track_bottom, track_top = bottom + 9, bottom + 20
        draw_rect_alpha(track_left, track_bottom, track_right, track_top, HEALTH_TRACK, 235, filled=True)
        draw_rect_alpha(track_left, track_bottom, track_right, track_top, HUD_SLOT_BORDER, 210, filled=False)
        track_width = track_right - track_left - 1
        filled = round(track_width * boss.health / boss.MAX_HEALTH)
        if filled > 0:
            fill_x2 = track_left + filled
            draw_rect_alpha(track_left + 1, track_bottom + 1, fill_x2, track_top - 1,
                            BOSS_BAR_COLOR, 255, filled=True)
            draw_rect_alpha(track_left + 1, track_top - 3, fill_x2, track_top - 1,
                            _lighten(BOSS_BAR_COLOR, 0.35), 255, filled=True)

    @staticmethod
    def _text_width(font: pico.Font, label: str) -> int:
        width = c_int()
        TTF_SizeUTF8(font.font, label.encode("utf-8"), byref(width), None)
        return width.value

    @classmethod
    def _draw_centered(cls, font: pico.Font, y: int, label: str, color: tuple[int, int, int]) -> None:
        font.draw((WIDTH - cls._text_width(font, label)) // 2, y, label, color)


class TopDownRenderer:
    def __init__(self) -> None:
        self._wall_texture = pico.load_image(str(TEXTURE_DIR / "wall_stone_top_down.png"))
        self._floor_texture = pico.load_image(str(FLOOR_TEXTURE_PATH))
        self._player_sheet = pico.load_image(str(ASSET_DIR / "luger_p08_top_down.png"))
        self._upper_sheet = pico.load_image(str(ASSET_DIR / "luger_p08_top_down_upper.png"))
        self._walk_sheet = pico.load_image(str(ASSET_DIR / "luger_p08_top_down_walk.png"))
        self._rifle_sheet = pico.load_image(str(ASSET_DIR / "stg44_top_down.png"))
        self._rifle_upper_sheet = pico.load_image(str(ASSET_DIR / "stg44_top_down_upper.png"))
        self._shotgun_sheet = pico.load_image(str(ASSET_DIR / "shotgun_top_down.png"))
        self._shotgun_upper_sheet = pico.load_image(str(ASSET_DIR / "shotgun_top_down_upper.png"))
        self._enemy_sheet = pico.load_image(str(ASSET_DIR / f"{ENEMY_SPRITE}_top_down.png"))
        self._dog_sheet = pico.load_image(str(ASSET_DIR / f"{GUARD_DOG_SPRITE}_top_down.png"))
        self._veteran_sheet = pico.load_image(str(ASSET_DIR / f"{VETERAN_SPRITE}_top_down.png"))
        self._boss_sheet = pico.load_image(str(ASSET_DIR / f"{BOSS_SPRITE}_top_down.png"))
        self._key_sprites = {key_id: create_key_sprite(color) for key_id, color in KEY_COLORS.items()}
        self._ammo_sprite = create_ammo_sprite()
        self._rifle_pickup_sprite = create_pickup_badge(RIFLE_PICKUP_MARKS)
        self._shotgun_pickup_sprite = create_pickup_badge(SHOTGUN_PICKUP_MARKS, SHELL_COLOR)
        self._shell_pickup_sprite = create_pickup_badge(SHELL_PICKUP_MARKS, SHELL_COLOR)
        self._rifle_ammo_pickup_sprite = create_pickup_badge(
            RIFLE_AMMO_PICKUP_MARKS, RIFLE_AMMO_COLOR, background=RIFLE_AMMO_BACKGROUND
        )
        self._health_pickup_sprite = create_pickup_badge(HEALTH_PICKUP_MARKS, SIGHT,
                                                        background=HEALTH_PICKUP_BACKGROUND)
        self._rubble_sprite = create_rubble_sprite()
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
        shake_x, shake_y = _camera_shake(world)
        center_x, center_y = WIDTH // 2 + shake_x, HEIGHT // 2 + shake_y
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

        # Permanent scorched stone rubble on tiles where the boss blasted through a wall.
        for bx, by in world.breached_tiles:
            rx, ry = project(bx + 0.5, by + 0.5)
            self._rubble_sprite.rotate_draw(rotation, rx, ry, scale, scale)

        # Pre-breach trembling & glowing cracks on the targeted wall tile.
        if world.breach_warning_tile is not None:
            wx, wy = world.breach_warning_tile
            progress = world.breach_warning_progress
            pulse = 0.5 + 0.5 * sin(progress * 26.0)
            jitter = (1.5 + 2.5 * progress) * sin(progress * 82.0)
            tx, ty = project(wx + 0.5, wy + 0.5)
            tx += jitter
            ty += jitter * 0.65
            glow_r = 255
            glow_g = round(140 - 75 * progress + 45 * pulse)
            glow_b = round(70 - 45 * progress)
            sdl2.SDL_SetTextureColorMod(self._wall_texture.texture, glow_r, max(40, glow_g), max(25, glow_b))
            self._wall_texture.rotate_draw(rotation, tx, ty, scale, scale)
            sdl2.SDL_SetTextureColorMod(self._wall_texture.texture, 255, 255, 255)
            half = scale * 0.42
            crack_col = (255, round(190 + 55 * pulse), 70)
            for (ax, ay, ex, ey) in ((-0.38, -0.32, 0.05, 0.04), (0.05, 0.04, 0.40, 0.30),
                                     (0.05, 0.04, -0.25, 0.36), (-0.08, -0.02, 0.32, -0.34)):
                p1x = tx + (ax * cos_rotation - ay * sin_rotation) * scale
                p1y = ty + (ax * sin_rotation + ay * cos_rotation) * scale
                p2x = tx + (ex * cos_rotation - ey * sin_rotation) * scale
                p2y = ty + (ex * sin_rotation + ey * cos_rotation) * scale
                pico.draw_line(round(p1x), round(p1y), round(p2x), round(p2y), *crack_col)
            draw_rect_alpha(round(tx - half), round(ty - half), round(tx + half), round(ty + half),
                            (255, 110, 42), round(45 + 75 * progress * pulse), filled=True)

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
            draw_size = scale
            if isinstance(enemy, HitlerBoss):
                sheet = self._boss_sheet
                draw_size = round(scale * BOSS_SCALE)
            elif isinstance(enemy, VeteranSoldier):
                sheet = self._veteran_sheet
            elif isinstance(enemy, GuardDog):
                sheet = self._dog_sheet
            else:
                sheet = self._enemy_sheet
            color = ENEMY_HIT_COLOR if enemy.hit_flash > 0 else (255, 255, 255)
            sdl2.SDL_SetTextureColorMod(sheet.texture, *color)
            try:
                self._draw_frame(sheet, enemy.sprite_frame, x, y, enemy.angle + rotation, draw_size)
            finally:
                sdl2.SDL_SetTextureColorMod(sheet.texture, 255, 255, 255)

        for pickup in world.ammo_pickups:
            x, y = project(pickup.x, pickup.y)
            self._ammo_sprite.rotate_draw(rotation, x, y, scale * 0.5, scale * 0.5)

        for pickups, sprite, size in (
            (world.rifle_pickups, self._rifle_pickup_sprite, 0.7),
            (world.shotgun_pickups, self._shotgun_pickup_sprite, 0.7),
            (world.shell_pickups, self._shell_pickup_sprite, 0.5),
            (world.rifle_ammo_pickups, self._rifle_ammo_pickup_sprite, 0.52),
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
            half = 3 if bullet.is_boss else 2
            color = BOSS_SHOT if bullet.is_boss else ENEMY_SHOT
            fill_rect(x - half, y - half, x + half, y + half, color)

        if self._walking:
            walk_frame = int(TOP_DOWN_WALK_FRAMES * self._walk_distance / TOP_DOWN_WALK_CYCLE_DISTANCE)
            self._draw_frame(self._walk_sheet, walk_frame, center_x, center_y,
                             self._walk_angle + rotation, scale)
            if isinstance(weapon, Shotgun):
                player_sheet = self._shotgun_upper_sheet
            elif isinstance(weapon, StG44):
                player_sheet = self._rifle_upper_sheet
            else:
                player_sheet = self._upper_sheet
        elif isinstance(weapon, Shotgun):
            player_sheet = self._shotgun_sheet
        elif isinstance(weapon, StG44):
            player_sheet = self._rifle_sheet
        else:
            player_sheet = self._player_sheet
        self._draw_frame(player_sheet, weapon.sprite_frame, center_x, center_y, pi / 2, scale)

        # Explosion flashes and flying debris/fire/smoke particles rendered over the arena.
        for flash in world.breach_flashes:
            fx, fy = project(flash.x, flash.y)
            t = flash.age / flash.life
            ring_r = round(scale * (0.45 + 1.45 * t))
            ring_alpha = round(220 * (1.0 - t) ** 1.3)
            if ring_alpha > 4:
                draw_rect_alpha(round(fx - ring_r), round(fy - ring_r),
                                round(fx + ring_r), round(fy + ring_r),
                                (255, 152, 54), ring_alpha, filled=False)
            if t < 0.45:
                core_r = round(scale * (0.62 * (1.0 - t / 0.45) + 0.12))
                core_alpha = round(215 * (1.0 - t / 0.45))
                draw_rect_alpha(round(fx - core_r), round(fy - core_r),
                                round(fx + core_r), round(fy + core_r),
                                (255, 224, 128), core_alpha, filled=True)

        for p in world.particles:
            px, py = project(p.x, p.y)
            t = p.age / p.life
            if p.kind == "smoke":
                rad = max(2, round(p.size * scale * (0.7 + 0.9 * t)))
                alpha = round(145 * (1.0 - t) ** 1.2)
                draw_rect_alpha(round(px - rad), round(py - rad),
                                round(px + rad), round(py + rad), p.color, alpha, filled=True)
            elif p.kind == "fire":
                rad = max(2, round(p.size * scale * (1.0 - 0.55 * t)))
                alpha = round(235 * (1.0 - t))
                draw_rect_alpha(round(px - rad), round(py - rad),
                                round(px + rad), round(py + rad), p.color, alpha, filled=True)
            else:
                rad = max(2, round(p.size * scale * (0.85 + 0.45 * p.z)))
                alpha = round(255 * min(1.0, (1.0 - t) * 2.5))
                # Ground shadow + elevated stone block
                draw_rect_alpha(round(px - rad), round(py - rad),
                                round(px + rad), round(py + rad), (15, 15, 16), alpha // 2, filled=True)
                lift = round(p.z * 10.0)
                draw_rect_alpha(round(px - rad), round(py - rad + lift),
                                round(px + rad), round(py + rad + lift), p.color, alpha, filled=True)
                draw_rect_alpha(round(px - rad), round(py - rad + lift),
                                round(px + rad), round(py + rad + lift), (26, 26, 28), alpha, filled=False)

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
        self._boss_sheet = pico.load_image(str(ASSET_DIR / f"{BOSS_SPRITE}_first_person.png"))
        self._key_sprites = {key_id: create_key_sprite(color) for key_id, color in KEY_COLORS.items()}
        self._ammo_sprite = create_ammo_sprite()
        self._rifle_pickup_sprite = create_pickup_badge(RIFLE_PICKUP_MARKS)
        self._shotgun_pickup_sprite = create_pickup_badge(SHOTGUN_PICKUP_MARKS, SHELL_COLOR)
        self._shell_pickup_sprite = create_pickup_badge(SHELL_PICKUP_MARKS, SHELL_COLOR)
        self._rifle_ammo_pickup_sprite = create_pickup_badge(
            RIFLE_AMMO_PICKUP_MARKS, RIFLE_AMMO_COLOR, background=RIFLE_AMMO_BACKGROUND
        )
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
        shake_x, shake_y = _camera_shake(world)
        horizon = HEIGHT // 2 + round(shake_y)
        fill_rect(0, max(0, horizon), WIDTH - 1, HEIGHT - 1, CEILING)

        player = world.player
        facing_x, facing_y = cos(player.angle), sin(player.angle)
        self._floor.draw(player.x, player.y, facing_x, facing_y)
        if horizon > HEIGHT // 2:
            fill_rect(0, HEIGHT // 2, WIDTH - 1, min(HEIGHT - 1, horizon), (46, 44, 42))
        focal_length = WIDTH / (2 * CAMERA_PLANE)
        depths = []
        warning_tile = world.breach_warning_tile
        warning_progress = world.breach_warning_progress
        warning_pulse = 0.5 + 0.5 * sin(warning_progress * 26.0) if warning_tile is not None else 0.0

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
            is_warning = warning_tile == (hit.tile_x, hit.tile_y)
            if door is not None:
                color = DOOR_COLORS.get(door.key_id, DOOR_COLOR)
            elif is_warning:
                ember = 0.35 + 0.65 * warning_progress * (0.6 + 0.4 * warning_pulse)
                color = (255, round(255 - 125 * ember), round(255 - 185 * ember))
            else:
                color = (255, 255, 255)
            shade = tuple(round(channel * brightness) for channel in color)
            along_wall = (player.y + ray_y * hit.distance if hit.vertical
                          else player.x + ray_x * hit.distance)
            wall = self._wall_texture
            tex_u = along_wall - floor(along_wall)
            tex_x = int(tex_u * wall.w)
            if (hit.vertical and ray_x > 0) or (not hit.vertical and ray_y < 0):
                tex_x = wall.w - 1 - tex_x

            left = column * WIDTH // COLUMN_COUNT + round(shake_x)
            right = (column + 1) * WIDTH // COLUMN_COUNT + round(shake_x)
            sdl2.SDL_SetTextureColorMod(wall.texture, *shade)
            wall.clip_draw(tex_x, 0, 1, wall.h, (left + right) / 2,
                           horizon, right - left, wall_height)
            if is_warning:
                # Branching dark masonry fractures with glowing fiery seams inside.
                u = tex_u - 0.5
                branches = (
                    (0.05 + 0.52 * u + 0.04 * (1 if int(tex_u * 12) % 2 else -1), -0.44, 0.44),
                    (-0.02 - 0.46 * u + 0.03 * (1 if int(tex_u * 15) % 2 else -1), -0.36, 0.38),
                    (0.22 - 0.35 * abs(u), -0.32, 0.28),
                )
                crack_h = max(1, round(wall_height * (0.008 + 0.011 * warning_progress)))
                ember_col = (255, round(130 + 95 * warning_pulse), 48)
                ember_a = round(140 + 105 * warning_progress)
                for offset_y, u_min, u_max in branches:
                    if u_min <= u <= u_max:
                        cy = horizon + round(wall_height * offset_y)
                        draw_rect_alpha(left, cy - crack_h - 1, right - 1, cy + crack_h + 1,
                                        (26, 16, 14), 210, filled=True)
                        draw_rect_alpha(left, cy - crack_h, right - 1, cy + crack_h,
                                        ember_col, ember_a, filled=True)

        self._draw_objects(world, facing_x, facing_y, focal_length, depths, horizon, round(shake_x))
        for flash in world.breach_flashes:
            if flash.age < 0.22:
                alpha = round(82 * (1.0 - flash.age / 0.22))
                draw_rect_alpha(0, 0, WIDTH - 1, HEIGHT - 1, (255, 174, 82), alpha, filled=True)
        self._draw_weapon(weapon)

    def _draw_objects(self, world, facing_x, facing_y, focal_length, depths,
                      horizon: int = HEIGHT // 2, shake_x: int = 0):
        player = world.player
        projected = []
        for item in [*world.enemies, *world.keys, *world.ammo_pickups,
                     *world.rifle_pickups, *world.shotgun_pickups, *world.shell_pickups,
                     *world.rifle_ammo_pickups, *world.health_pickups,
                     *world.enemy_bullets, *world.particles]:
            dx, dy = item.x - player.x, item.y - player.y
            depth = dx * facing_x + dy * facing_y
            if depth > NEAR:
                side = dx * facing_y - dy * facing_x
                projected.append((depth, side, item))

        column_width = WIDTH // COLUMN_COUNT
        for depth, side, item in sorted(projected, key=lambda entry: entry[0], reverse=True):
            center = WIDTH / 2 + focal_length * side / depth + shake_x
            if isinstance(item, DebrisParticle):
                self._draw_particle(item, center, depth, focal_length, depths, horizon, shake_x)
                continue
            if isinstance(item, Bullet):
                self._draw_enemy_bullet(center, depth, focal_length, depths, is_boss=item.is_boss, horizon=horizon)
                continue
            if isinstance(item, Enemy):
                world_size = 1.0
                if isinstance(item, HitlerBoss):
                    sheet = self._boss_sheet
                    world_size = BOSS_SCALE
                elif isinstance(item, VeteranSoldier):
                    sheet = self._veteran_sheet
                elif isinstance(item, GuardDog):
                    sheet = self._dog_sheet
                else:
                    sheet = self._enemy_sheet
                cell = FIRST_PERSON_ENEMY_CELL
                # The dog is drawn shorter within the same ground-aligned cell.
                frame = item.sprite_frame
                color = ENEMY_HIT_COLOR if item.hit_flash > 0 else (255, 255, 255)
            else:
                if isinstance(item, RiflePickup):
                    sheet = self._rifle_pickup_sprite
                elif isinstance(item, ShotgunPickup):
                    sheet = self._shotgun_pickup_sprite
                elif isinstance(item, ShellPickup):
                    sheet = self._shell_pickup_sprite
                elif isinstance(item, RifleAmmoPickup):
                    sheet = self._rifle_ammo_pickup_sprite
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
            center_y = horizon + focal_length * (world_size / 2 - 0.5) / depth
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
    def _draw_particle(p: DebrisParticle, center: float, depth: float, focal_length: float,
                       depths: list[float], horizon: int, shake_x: int) -> None:
        t = p.age / p.life
        scale_mul = (0.7 + 0.9 * t) if p.kind == "smoke" else ((1.0 - 0.45 * t) if p.kind == "fire" else 1.0)
        radius = max(2, min(90, round(focal_length * p.size * 0.5 * scale_mul / depth)))
        center_y = round(horizon + focal_length * (p.z - 0.5) / depth)
        x = round(center)
        left, right = max(0, x - radius), min(WIDTH, x + radius + 1)
        bottom, top = max(0, center_y - radius), min(HEIGHT - 1, center_y + radius)
        if left >= right or bottom > top:
            return

        if p.kind == "smoke":
            alpha = round(140 * (1.0 - t) ** 1.2)
        elif p.kind == "fire":
            alpha = round(235 * (1.0 - t))
        else:
            alpha = round(255 * min(1.0, (1.0 - t) * 2.5))
        if alpha <= 4:
            return

        column_width = WIDTH // COLUMN_COUNT
        for column in range(left // column_width, (right - 1) // column_width + 1):
            depth_col = max(0, min(COLUMN_COUNT - 1, (column * column_width - shake_x) // column_width))
            if depth < depths[depth_col]:
                span_left = max(left, column * column_width)
                span_right = min(right, (column + 1) * column_width) - 1
                if p.kind == "stone":
                    draw_rect_alpha(span_left, bottom, span_right, top, (26, 26, 28), alpha, filled=True)
                    if top - bottom >= 3:
                        draw_rect_alpha(span_left, bottom + 1, span_right, top - 1, p.color, alpha, filled=True)
                        draw_rect_alpha(span_left, max(bottom + 1, top - 2), span_right, top - 1,
                                        _lighten(p.color, 0.3), alpha, filled=True)
                elif p.kind == "fire":
                    draw_rect_alpha(span_left, bottom, span_right, top, p.color, alpha * 2 // 3, filled=True)
                    inset = max(1, (top - bottom) // 4)
                    if bottom + inset <= top - inset:
                        draw_rect_alpha(span_left, bottom + inset, span_right, top - inset,
                                        (255, 244, 186), alpha, filled=True)
                else:
                    draw_rect_alpha(span_left, bottom, span_right, top, p.color, alpha, filled=True)

    @staticmethod
    def _draw_enemy_bullet(center, depth, focal_length, depths, *,
                           is_boss: bool = False, horizon: int = HEIGHT // 2) -> None:
        center_y = round(horizon + focal_length * (ENEMY_SHOT_HEIGHT - 0.5) / depth)
        if is_boss:
            radius = max(3, min(10, round(focal_length * 0.022 / depth)))
            color = BOSS_SHOT
        else:
            radius = max(2, min(8, round(focal_length * 0.015 / depth)))
            color = ENEMY_SHOT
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
                fill_rect(span_left, bottom, span_right, top, color)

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
