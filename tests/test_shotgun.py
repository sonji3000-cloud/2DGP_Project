"""Regression tests for shotgun spread, pickups, and shell-by-shell reloads."""

import unittest
from math import atan2, pi

from combat import Loadout, Shotgun
from world import Enemy, Player, SoundEffect, World


class ShotgunTests(unittest.TestCase):
    def setUp(self):
        self.shotgun = Shotgun()
        self.world = World(tiles=("##########", "#........#", "#........#", "##########"),
                           player=Player(1.5, 1.5))

    def test_one_shell_creates_seven_pellets_around_player_aim(self):
        self.world.player.angle = pi / 2
        self.shotgun.update(self.world, True, 0)
        self.assertEqual(self.shotgun.rounds, 5)
        self.assertEqual(len(self.world.bullets), 7)
        for pellet, offset in zip(self.world.bullets, Shotgun.SPREAD):
            self.assertAlmostEqual(atan2(pellet.dy, pellet.dx), pi / 2 + offset)
            self.assertEqual((pellet.damage, pellet.range_left), (12, 7))

    def test_near_and_far_hits_apply_different_pellet_counts(self):
        for position, health in ((2.1, 16), (4.5, 88)):
            with self.subTest(position=position):
                enemy = Enemy(position, 1.5)
                self.world.enemies = [enemy]
                self.world.bullets.clear()
                self.shotgun.update(self.world, True, 0.75)
                self.shotgun.update(self.world, False, 0.5)
                self.assertEqual(enemy.health, health)

    def test_spread_can_hit_two_enemies_in_one_shot(self):
        self.world.player.y = 2.0
        self.world.enemies = [Enemy(3.8, 1.65), Enemy(3.8, 2.35)]
        self.shotgun.update(self.world, True, 0)
        self.shotgun.update(self.world, False, 0.3)
        self.assertTrue(all(enemy.health < 100 for enemy in self.world.enemies))

    def test_door_blocks_all_pellets_when_closed_and_spread_edges_when_open(self):
        world = World(tiles=("##########", "#...D....#", "##########"),
                      player=Player(1.5, 1.5))
        self.shotgun.update(world, True, 0)
        self.shotgun.update(world, False, 0.20)
        self.assertFalse(world.bullets)
        world.player.keys.add("brass")
        world.open_door(4, 1)
        self.shotgun.update(world, True, 0.75)
        self.shotgun.update(world, False, 0.20)
        self.assertEqual(len(world.bullets), 3)

    def test_shells_transfer_one_at_a_time_and_fire_interrupts(self):
        self.shotgun.rounds = 0
        self.shotgun.update(self.world, False, 0, reload_pressed=True)
        self.assertEqual(self.shotgun.sprite_frame, 5)
        self.shotgun.update(self.world, True, 0.51)
        self.assertEqual((self.shotgun.rounds, self.shotgun.reserve), (0, 12))
        self.assertFalse(self.world.bullets)
        self.shotgun.update(self.world, False, 0.01)
        self.assertEqual((self.shotgun.rounds, self.shotgun.reserve), (1, 11))
        self.shotgun.update(self.world, True, 0.2)
        self.assertEqual((self.shotgun.rounds, self.shotgun.reserve), (0, 11))
        self.assertEqual(len(self.world.bullets), 7)
        self.assertFalse(self.shotgun.reloading)
        self.shotgun.update(self.world, False, 0.1, reload_pressed=True)
        self.assertFalse(self.shotgun.reloading)

    def test_switching_preserves_inserted_shells_and_reload_can_finish(self):
        loadout = Loadout()
        loadout.pick_up_shotgun()
        loadout.select(3)
        shotgun = loadout.active
        shotgun.rounds = 3
        shotgun.reserve = 2
        shotgun.update(self.world, False, 0, reload_pressed=True)
        shotgun.update(self.world, False, 0.52)
        loadout.select(1)
        loadout.select(3)
        self.assertFalse(shotgun.reloading)
        self.assertEqual((shotgun.rounds, shotgun.reserve), (4, 1))
        shotgun.update(self.world, False, 0, reload_pressed=True)
        shotgun.update(self.world, False, 0.52)
        self.assertEqual(shotgun.sprite_frame, 12)
        shotgun.update(self.world, False, 0.16)
        self.assertEqual((shotgun.rounds, shotgun.reserve), (5, 0))
        self.assertFalse(shotgun.reloading)

    def test_map_loads_distinct_shotgun_and_shell_pickups(self):
        world = World()
        self.assertFalse(world.collect_shotgun())
        world.player.x, world.player.y = 13.5, 5.5
        self.assertTrue(world.collect_shotgun())
        self.assertFalse(world.collect_shotgun())
        world.player.x = 18.5
        self.assertEqual(world.collect_shells(), 6)
        self.assertEqual(world.collect_shells(), 0)

    def test_shotgun_plays_pump_sound_after_firing_and_skips_when_stowed(self):
        heard: list[SoundEffect] = []
        self.world.on_sound = heard.append
        loadout = Loadout()
        loadout.pick_up_shotgun()
        loadout.select(3)

        loadout.update(self.world, 0.01, fire_pressed=True, fire_held=False, reload_pressed=False)
        self.assertEqual(heard, [SoundEffect.SHOTGUN_FIRE])

        loadout.update(self.world, 0.16, fire_pressed=False, fire_held=False, reload_pressed=False)
        self.assertEqual(heard, [SoundEffect.SHOTGUN_FIRE])

        loadout.update(self.world, 0.02, fire_pressed=False, fire_held=False, reload_pressed=False)
        self.assertEqual(heard, [SoundEffect.SHOTGUN_FIRE, SoundEffect.SHOTGUN_PUMP])

        # Stowing immediately after firing cancels the pending pump sound
        heard.clear()
        loadout.update(self.world, 0.60, fire_pressed=False, fire_held=False, reload_pressed=False)
        loadout.update(self.world, 0.01, fire_pressed=True, fire_held=False, reload_pressed=False)
        loadout.select(1)
        loadout.update(self.world, 0.30, fire_pressed=False, fire_held=False, reload_pressed=False)
        self.assertEqual(heard, [SoundEffect.SHOTGUN_FIRE])


if __name__ == "__main__":
    unittest.main()
