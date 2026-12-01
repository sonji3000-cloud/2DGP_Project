"""Regression tests for rifle pickup and switching between weapons."""

import unittest

from combat import Loadout
from world import Enemy, Player, World


class LoadoutTests(unittest.TestCase):
    def setUp(self):
        self.loadout = Loadout()
        self.world = World(
            tiles=("#########", "#.......#", "#########"),
            player=Player(1.5, 1.5), enemies=[Enemy(4.5, 1.5)],
        )

    def step(self, dt, *, press=False, hold=False, reload=False):
        self.loadout.update(self.world, dt, fire_pressed=press, fire_held=hold, reload_pressed=reload)

    def test_pickup_unlocks_rifle_after_locked_door_and_only_once(self):
        self.loadout.select(2)
        self.assertIs(self.loadout.active, self.loadout.pistol)
        world = World(player=Player(9.5, 4.5))
        world.move_player(2, 0)
        self.assertFalse(world.collect_rifle())
        world.player.keys.add("brass")
        world.open_door(10, 4)
        world.move_player(11.5 - world.player.x, 0)
        self.assertTrue(world.collect_rifle())
        self.assertFalse(world.collect_rifle())
        self.loadout.pick_up_rifle()
        self.loadout.select(2)
        self.assertEqual((self.loadout.active.rounds, self.loadout.active.reserve), (30, 60))

    def test_rifle_fires_while_held_and_pistol_still_needs_a_new_press(self):
        self.step(0, press=True, hold=True)
        self.step(0.23, hold=True)
        self.assertEqual(self.loadout.pistol.rounds, 7)
        self.loadout.pick_up_rifle()
        self.loadout.select(2)
        self.step(0, hold=True)
        self.step(0.10, hold=True)
        self.assertEqual(self.loadout.active.rounds, 29)
        self.step(0.05, hold=True)
        self.assertEqual(self.loadout.active.rounds, 28)
        self.step(0.15)
        self.assertEqual(self.loadout.active.rounds, 28)

    def test_projectiles_keep_damage_when_switching_in_both_directions(self):
        self.step(0, press=True)
        self.loadout.pick_up_rifle()
        self.loadout.select(2)
        self.step(0.30, hold=True)
        self.assertEqual(self.world.enemies[0].health, 80)
        self.loadout.select(1)
        self.step(0.30)
        self.assertEqual(self.world.enemies[0].health, 55)
        self.assertFalse(self.world.bullets)

    def test_switching_cancels_reload_without_spending_ammo(self):
        self.loadout.pick_up_rifle()
        self.loadout.select(2)
        self.step(0, hold=True)
        self.step(0.05, reload=True)
        self.assertTrue(self.loadout.active.reloading)
        self.loadout.select(1)
        self.step(0.5)
        self.loadout.select(2)
        rifle = self.loadout.active
        self.assertFalse(rifle.reloading)
        self.assertEqual((rifle.rounds, rifle.reserve), (29, 60))
        self.step(0, reload=True)
        self.step(1.28)
        self.assertEqual((rifle.rounds, rifle.reserve), (30, 59))
        self.assertEqual((self.loadout.pistol.rounds, self.loadout.pistol.reserve), (8, 24))


if __name__ == "__main__":
    unittest.main()
