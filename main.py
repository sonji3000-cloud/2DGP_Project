"""Run the PicoStein prototype with Python and Pico2d."""

import argparse
from math import cos, hypot, sin, tau
from pathlib import Path
import sys
from time import perf_counter

import pico2d as pico

from balance import apply_balance
from combat import EnemyCombat, Loadout
from map_data import (
    BOSS_MAP_PATH,
    DEFAULT_MAP_PATH,
    MapData,
    MapFormatError,
    boss_only_map,
    default_survival_map,
    load_map,
    validate_map,
)
from raycast import cast_wall
from render import ASSET_DIR, HEIGHT, WIDTH, AmmoHud, FirstPersonRenderer, MainMenu, TopDownRenderer
from survival import WaveDirector
from world import SoundEffect, World


MOVE_SPEED = 3.5  # Tiles per second.
PLAYER_STEP_DISTANCE = 1.05  # Tiles per footfall.
PLAYER_FOOTSTEPS = (SoundEffect.FOOTSTEP_LEFT, SoundEffect.FOOTSTEP_RIGHT)
TURN_SPEED = 2.8  # Radians per second.
MAX_FRAME_TIME = 0.05
GAMEPLAY_MUSIC_PATH = ASSET_DIR / "audio" / "gameplay_theme.mp3"
GAMEPLAY_MUSIC_VOLUME = 40  # SDL_mixer scale: 0-128.


def read_input(held: set[int], events: list[pico.Event] | None = None) -> tuple[bool, set[int]]:
    pressed = set()
    if events is None:
        events = pico.get_events()
    for event in events:
        if event.type == pico.SDL_QUIT:
            return False, pressed
        if event.type == pico.SDL_KEYDOWN:
            if event.key == pico.SDLK_ESCAPE:
                return False, pressed
            if event.key not in held:
                pressed.add(event.key)
            held.add(event.key)
        elif event.type == pico.SDL_KEYUP:
            held.discard(event.key)
    return True, pressed


def _find_packaged_map(filename: str, fallback_path: Path) -> Path | None:
    if getattr(sys, "frozen", False):
        exe_side = Path(sys.executable).resolve().parent / "maps" / filename
        if exe_side.is_file():
            return exe_side
    return fallback_path if fallback_path.is_file() else None


def resolve_game_map(map_path: str | Path | None = None, *, boss_only: bool = False) -> MapData:
    if map_path is not None:
        map_data = load_map(map_path)
    elif boss_only:
        boss_path = _find_packaged_map("adolf_survival.json", BOSS_MAP_PATH)
        map_data = load_map(boss_path) if boss_path is not None else boss_only_map()
    else:
        survival_path = _find_packaged_map("survival.json", DEFAULT_MAP_PATH)
        map_data = load_map(survival_path) if survival_path is not None else default_survival_map()

    report = validate_map(map_data)
    if not report.can_play:
        problems = "\n".join(f"- [{issue.severity}] {issue.message}"
                             for issue in (*report.format_errors, *report.rule_errors))
        raise MapFormatError(f"맵 검사를 통과하지 못해 게임을 시작할 수 없습니다:\n{problems}")
    return map_data


class Game:
    def __init__(
        self,
        map_data: MapData | None = None,
        *,
        menu_subtitle: str = "Survive the waves. Reach the exit.",
    ) -> None:
        self.map_data = map_data if map_data is not None else resolve_game_map()
        self._menu_subtitle = menu_subtitle
        self._move_speed = MOVE_SPEED
        self.held: set[int] = set()
        self._sounds: dict[SoundEffect, pico.Wav] = {}
        self._reset_run()

    def _reset_run(self) -> None:
        runtime_balance = apply_balance()
        self._move_speed = runtime_balance.get("move_speed", MOVE_SPEED)
        self.world = World.from_map(self.map_data)
        self.world.on_sound = self._play_sound
        self.waves = WaveDirector(
            self.world,
            spawn_tiles=self.map_data.spawn_tiles,
            waves=self.map_data.build_waves(),
            boss_spawn=self.map_data.boss_spawn,
        )
        self.loadout = Loadout()
        self.enemy_combat = EnemyCombat()
        self._step_distance = PLAYER_STEP_DISTANCE / 2
        self._footstep_index = 0
        self.held.clear()
        self.first_person = False

    def _play_sound(self, effect: SoundEffect) -> None:
        sound = self._sounds.get(effect)
        if sound is not None:
            sound.play()

    def update_player(self, dt: float) -> None:
        player = self.world.player
        turn_left = pico.SDLK_q in self.held or pico.SDLK_LEFT in self.held
        turn_right = pico.SDLK_e in self.held or pico.SDLK_RIGHT in self.held
        turn = turn_left - turn_right
        player.angle = (player.angle + turn * TURN_SPEED * dt) % tau

        sideways = (pico.SDLK_d in self.held) - (pico.SDLK_a in self.held)
        forward = (pico.SDLK_w in self.held) - (pico.SDLK_s in self.held)
        length = hypot(sideways, forward)
        if not length:
            return

        facing_x, facing_y = cos(player.angle), sin(player.angle)
        dx = facing_x * forward + facing_y * sideways
        dy = facing_y * forward - facing_x * sideways
        distance = self._move_speed * dt / length
        self.world.move_player(dx * distance, dy * distance)

    def _update_play(self, pressed: set[int], dt: float) -> tuple[float, float]:
        if pico.SDLK_TAB in pressed:
            self.first_person = not self.first_person
        player = self.world.player
        previous_x, previous_y = player.x, player.y
        self.update_player(dt)
        dx, dy = player.x - previous_x, player.y - previous_y
        self._step_distance += hypot(dx, dy)
        while self._step_distance >= PLAYER_STEP_DISTANCE:
            self._step_distance -= PLAYER_STEP_DISTANCE
            self.world.emit_sound(PLAYER_FOOTSTEPS[self._footstep_index])
            self._footstep_index = 1 - self._footstep_index
        if self.waves.escaped:
            return dx, dy
        self.world.update(dt)
        self.loadout.pistol.add_ammo(self.world.collect_ammo())
        if self.world.collect_rifle() and self.loadout.rifle is None:
            self.loadout.pick_up_rifle()
            self.world.emit_sound(SoundEffect.WEAPON_PICKUP)
        rifle = self.loadout.rifle
        if rifle is not None:
            rifle.add_ammo(self.world.collect_rifle_ammo())
        if self.world.collect_shotgun() and self.loadout.shotgun is None:
            self.loadout.pick_up_shotgun()
            self.world.emit_sound(SoundEffect.WEAPON_PICKUP)
        shotgun = self.loadout.shotgun
        if shotgun is not None:
            shotgun.add_ammo(self.world.collect_shells())
        self.world.collect_health()
        if pico.SDLK_1 in pressed:
            self.loadout.select(1)
        elif pico.SDLK_2 in pressed:
            self.loadout.select(2)
        elif pico.SDLK_3 in pressed:
            self.loadout.select(3)
        if pico.SDLK_f in pressed:
            hit = cast_wall(self.world, player.x, player.y,
                            cos(player.angle), sin(player.angle), 1.35)
            if hit is not None:
                self.world.open_door(hit.tile_x, hit.tile_y)
        self.loadout.update(self.world, dt, fire_pressed=pico.SDLK_SPACE in pressed,
                            fire_held=pico.SDLK_SPACE in self.held,
                            reload_pressed=pico.SDLK_r in pressed)
        self.enemy_combat.update(self.world, dt)
        self.waves.update(dt)
        return dx, dy

    def _show_main_menu(self) -> bool:
        menu = MainMenu()
        selected = MainMenu.START
        while True:
            events = pico.get_events()
            running, pressed = read_input(self.held, events)
            if not running:
                return False

            move_down = pico.SDLK_DOWN in pressed
            move_up = pico.SDLK_UP in pressed
            selected = (selected + move_down - move_up) % len(menu.LABELS)
            for event in events:
                if event.type not in (pico.SDL_MOUSEMOTION, pico.SDL_MOUSEBUTTONDOWN):
                    continue
                option = menu.option_at(event.x, HEIGHT - 1 - event.y)
                if option is None:
                    continue
                if event.type == pico.SDL_MOUSEMOTION:
                    selected = option
                elif event.button == pico.SDL_BUTTON_LEFT:
                    return option == MainMenu.START

            if pico.SDLK_RETURN in pressed or pico.SDLK_KP_ENTER in pressed:
                return selected == MainMenu.START

            pico.clear_canvas()
            menu.draw(selected, subtitle=self._menu_subtitle)
            pico.update_canvas()

    def run(self, *, show_menu: bool = True) -> None:
        pico.open_canvas(WIDTH, HEIGHT, sync=True)
        top_down_renderer = None
        first_person_renderer = None
        ammo_hud = None
        gameplay_music = None
        try:
            if show_menu and not self._show_main_menu():
                return
            self.held.clear()
            if pico.Mix_QuerySpec(None, None, None):
                # Allow overlapping enemy cues and automatic fire during waves.
                pico.Mix_AllocateChannels(32)
                self._sounds = {
                    effect: pico.load_wav(str(ASSET_DIR / "audio" / effect.value))
                    for effect in SoundEffect
                }
                gameplay_music = pico.load_music(str(GAMEPLAY_MUSIC_PATH))
                gameplay_music.set_volume(GAMEPLAY_MUSIC_VOLUME)
            top_down_renderer = TopDownRenderer()
            first_person_renderer = FirstPersonRenderer()
            ammo_hud = AmmoHud()
            if gameplay_music is not None:
                gameplay_music.repeat_play()
            last_time = perf_counter()
            while True:
                running, pressed = read_input(self.held)
                if not running:
                    break
                now = perf_counter()
                dt = min(now - last_time, MAX_FRAME_TIME)
                last_time = now

                if self.world.player.health > 0 and not self.waves.escaped:
                    dx, dy = self._update_play(pressed, dt)
                    top_down_renderer.update_walk(dx, dy)
                    first_person_renderer.update_walk(hypot(dx, dy) if self.first_person else 0.0, dt)
                elif pico.SDLK_RETURN in pressed or pico.SDLK_KP_ENTER in pressed:
                    self._reset_run()
                    top_down_renderer.reset_walk()
                    first_person_renderer.reset_walk()
                    if gameplay_music is not None:
                        gameplay_music.repeat_play()

                pico.clear_canvas()
                player = self.world.player
                if player.health == 0 or self.waves.escaped:
                    if gameplay_music is not None and pico.Mix_PlayingMusic():
                        gameplay_music.stop()
                    ammo_hud.draw_result_screen(cleared=self.waves.escaped)
                    pico.update_canvas()
                    continue

                weapon = self.loadout.active
                if self.first_person:
                    first_person_renderer.draw(self.world, weapon)
                else:
                    top_down_renderer.draw(self.world, weapon)
                ammo_hud.draw_damage_flash(player)
                ammo_hud.draw_health(player)
                ammo_hud.draw(self.loadout)
                ammo_hud.draw_interactions(self.waves)
                ammo_hud.draw_boss_health(self.world)
                if not self.first_person:
                    ammo_hud.draw_wave_status(self.waves)
                pico.update_canvas()
        finally:
            if gameplay_music is not None:
                gameplay_music.stop()
                gameplay_music = None
            if self._sounds:
                pico.Mix_HaltChannel(-1)
                self._sounds.clear()
            # Release sprite textures before Pico2d destroys its renderer.
            top_down_renderer = None
            first_person_renderer = None
            ammo_hud = None
            pico.close_canvas()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PicoStein 게임 실행")
    parser.add_argument("--map", dest="map_path", default=None,
                        help="불러올 생존 맵 JSON 파일 경로 (기본값: maps/survival.json)")
    parser.add_argument("--boss-only", action="store_true", help="보스전 전용 모드로 실행")
    parser.add_argument("--skip-menu", action="store_true", help="메인 메뉴를 건너뛰고 바로 플레이")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        map_data = resolve_game_map(args.map_path, boss_only=args.boss_only)
    except MapFormatError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    subtitle = "Defeat Der Führer. Reach the exit." if args.boss_only else "Survive the waves. Reach the exit."
    Game(map_data=map_data, menu_subtitle=subtitle).run(show_menu=not args.skip_menu)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
