"""Run the PicoStein prototype with Python and Pico2d."""

from math import cos, hypot, sin, tau
from time import perf_counter

import pico2d as pico

from combat import EnemyCombat, Pistol
from raycast import cast_wall
from render import HEIGHT, WIDTH, AmmoHud, FirstPersonRenderer, TopDownRenderer
from world import World


MOVE_SPEED = 3.5  # Tiles per second.
TURN_SPEED = 2.8  # Radians per second.
MAX_FRAME_TIME = 0.05


def read_input(held: set[int]) -> tuple[bool, set[int]]:
    pressed = set()
    for event in pico.get_events():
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


class Game:
    def __init__(self) -> None:
        self.world = World()
        self.pistol = Pistol()
        self.enemy_combat = EnemyCombat()
        self.held: set[int] = set()
        self.first_person = False

    def update_player(self, dt: float) -> None:
        player = self.world.player
        turn = (pico.SDLK_q in self.held) - (pico.SDLK_e in self.held)
        player.angle = (player.angle + turn * TURN_SPEED * dt) % tau

        sideways = (pico.SDLK_d in self.held) - (pico.SDLK_a in self.held)
        forward = (pico.SDLK_w in self.held) - (pico.SDLK_s in self.held)
        length = hypot(sideways, forward)
        if not length:
            return

        facing_x, facing_y = cos(player.angle), sin(player.angle)
        dx = facing_x * forward + facing_y * sideways
        dy = facing_y * forward - facing_x * sideways
        distance = MOVE_SPEED * dt / length
        self.world.move_player(dx * distance, dy * distance)

    def run(self) -> None:
        pico.open_canvas(WIDTH, HEIGHT, sync=True)
        top_down_renderer = None
        first_person_renderer = None
        ammo_hud = None
        try:
            top_down_renderer = TopDownRenderer()
            first_person_renderer = FirstPersonRenderer()
            ammo_hud = AmmoHud()
            last_time = perf_counter()
            while True:
                running, pressed = read_input(self.held)
                if not running:
                    break
                now = perf_counter()
                dt = min(now - last_time, MAX_FRAME_TIME)
                last_time = now

                if pico.SDLK_TAB in pressed:
                    self.first_person = not self.first_person
                player = self.world.player
                previous_x, previous_y = player.x, player.y
                self.update_player(dt)
                self.world.update(dt)
                self.pistol.add_ammo(self.world.collect_ammo())
                if pico.SDLK_f in pressed:
                    hit = cast_wall(self.world, player.x, player.y,
                                    cos(player.angle), sin(player.angle), 1.35)
                    if hit is not None:
                        self.world.open_door(hit.tile_x, hit.tile_y)
                dx, dy = player.x - previous_x, player.y - previous_y
                top_down_renderer.update_walk(dx, dy)
                first_person_renderer.update_walk(hypot(dx, dy) if self.first_person else 0.0, dt)
                self.pistol.update(self.world, pico.SDLK_SPACE in pressed, dt,
                                   reload_pressed=pico.SDLK_r in pressed)
                self.enemy_combat.update(self.world, dt)

                pico.clear_canvas()
                frame = self.pistol.sprite_frame
                if self.first_person:
                    first_person_renderer.draw(self.world, frame)
                else:
                    top_down_renderer.draw(self.world, frame)
                ammo_hud.draw_damage_flash(player)
                ammo_hud.draw_health(player)
                ammo_hud.draw(self.pistol)
                ammo_hud.draw_interactions(self.world)
                pico.update_canvas()
        finally:
            # Release sprite textures before Pico2d destroys its renderer.
            top_down_renderer = None
            first_person_renderer = None
            ammo_hud = None
            pico.close_canvas()


if __name__ == "__main__":
    Game().run()
