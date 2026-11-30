"""Guard dog placement, chase, and melee combat regressions."""

import unittest
from math import hypot

from combat import EnemyCombat, Pistol
from world import Bullet, Enemy, GuardDog, Player, World


class GuardDogTests(unittest.TestCase):
    def setUp(self):
        self.combat = EnemyCombat()
        self.dog = GuardDog(3.0, 1.5)
        self.world = World(
            tiles=("#########", "#.......#", "#.......#", "#########"),
            player=Player(2.5, 1.5), enemies=[self.dog],
        )

    def update(self, dt):
        self.world.update(dt)
        return self.combat.update(self.world, dt)

    def test_test_map_dog_begins_pursuit_only_after_door_opens(self):
        world = World()
        dog, = (enemy for enemy in world.enemies if isinstance(enemy, GuardDog))
        self.assertEqual(sum(type(enemy) is Enemy for enemy in world.enemies), 10)
        self.assertEqual(dog.health, 60)
        world.player.x = 9.5
        self.combat.update(world, 0.05)
        self.assertEqual(dog.x, 12.5)
        self.assertEqual(dog.sprite_frame, 0)

        world.player.keys.add("brass")
        world.open_door(10, 4)
        self.combat.update(world, 0.05)
        self.assertAlmostEqual(dog.x, 12.5 - 2.9 * 0.05)
        self.assertIn(dog.sprite_frame, range(1, 7))

    def test_bite_tracks_nearby_player_once_and_combines_with_bullet_damage(self):
        self.update(0.05)
        self.assertEqual(self.dog.sprite_frame, 7)
        self.world.player.x = 2.35  # Beyond the start distance, still within bite reach.
        self.assertEqual(self.update(0.05), 0)
        self.world.enemy_bullets.append(Bullet(2.7, 1.5, -1, 0, 6))
        self.assertEqual(self.update(0.05), 2)
        self.assertEqual(self.world.player.health, 75)
        self.assertGreater(self.world.player.hit_flash, 0)
        self.assertEqual(self.dog.sprite_frame, 8)
        self.assertFalse(self.world.enemy_bullets)
        self.assertEqual(self.update(0.10), 0)
        self.assertEqual(self.dog.sprite_frame, 9)
        self.assertEqual(self.world.player.health, 75)

    def test_player_can_step_out_of_bite_and_dog_recovers_in_place(self):
        self.update(0.05)
        self.world.player.x = 2.2
        self.assertEqual(self.update(0.1), 0)
        self.assertEqual(self.dog.sprite_frame, 8)
        self.assertEqual(self.dog.x, 3)
        self.assertEqual(self.world.player.health, 100)
        self.update(0.23)
        self.update(0.05)
        self.assertLess(self.dog.x, 3)
        self.world.player.x = 2.5
        self.assertEqual(self.update(0.5), 0)
        self.assertEqual(self.dog.sprite_frame, 0)

    def test_door_corner_blocks_bite_at_strike_even_within_reach(self):
        self.dog.x, self.dog.y = 2.75, 2.25
        world = World(
            tiles=("######", "#....#", "#..D.#", "#....#", "######"),
            player=Player(3.13, 1.8), enemies=[self.dog],
        )
        world.player.keys.add("brass")
        world.open_door(3, 2)
        self.combat.update(world, 0.05)
        self.assertEqual(self.dog.sprite_frame, 7)
        world.player.x = 3.24
        world.doors[3, 2].is_open = False
        self.assertLess(hypot(self.dog.x - world.player.x, self.dog.y - world.player.y), 0.70)
        self.assertEqual(self.combat.update(world, 0.1), 0)
        self.assertEqual(self.dog.sprite_frame, 8)
        self.assertEqual(world.player.health, 100)

    def test_three_pistol_hits_interrupt_then_kill_dog_without_ammo_drop(self):
        pistol = Pistol()
        self.update(0.05)
        for remaining in (40, 20, 0):
            self.world.bullets.append(Bullet(2.5, 1.5, 1, 0, 6))
            pistol.update(self.world, False, 0.05)
            self.assertEqual(self.update(0.1), 0)
            self.assertEqual(self.dog.health, remaining)
            self.assertEqual(self.dog.sprite_frame, 10 if remaining else 12)
        self.assertFalse(self.world.ammo_pickups)
        self.assertEqual(self.world.player.health, 100)
        self.update(0.1)
        self.assertEqual(self.dog.sprite_frame, 13)

    def test_dog_shares_collision_with_living_soldier(self):
        soldier = Enemy(3.75, 1.5)
        self.world.enemies.append(soldier)
        self.world.move_enemy(self.dog, 1.0, 0)
        self.assertAlmostEqual(self.dog.x, 3.25)


if __name__ == "__main__":
    unittest.main()
