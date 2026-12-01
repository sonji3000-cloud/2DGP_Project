"""Shared combat rules must stay the same across both views."""

import unittest
from unittest.mock import patch

from combat import Pistol
from world import AmmoPickup, Bullet, Enemy, GuardDog, HealthPickup, Player, World


class CombatTests(unittest.TestCase):
    def make_world(self, *enemies):
        return World(
            tiles=("##########", "#........#", "##########"),
            player=Player(1.5, 1.5),
            enemies=list(enemies),
        )

    def fire(self, world, pistol):
        pistol.update(world, True, pistol.FIRE_INTERVAL)
        for _ in range(30):
            if not world.bullets:
                return
            world.update(0.05)
            pistol.update(world, False, 0.05)
        self.fail("Shot did not finish its flight")

    def test_five_pistol_hits_kill_and_drop_one_magazine(self):
        enemy = Enemy(3.5, 1.5)
        world = self.make_world(enemy)
        pistol = Pistol()
        for expected_health in (80, 60, 40, 20):
            self.fire(world, pistol)
            self.assertEqual(enemy.health, expected_health)
            self.assertTrue(enemy.alive)
            self.assertGreater(enemy.hit_flash, 0)
            self.assertEqual(enemy.sprite_frame, 8)
            self.assertFalse(world.ammo_pickups)

        self.fire(world, pistol)
        self.assertEqual(enemy.health, 0)
        self.assertFalse(enemy.alive)
        self.assertEqual(enemy.sprite_frame, 9)
        self.assertEqual(world.ammo_pickups, [AmmoPickup(3.5, 1.5, 8)])
        self.assertEqual(pistol.rounds, 3)

    def test_world_updates_hit_flash_and_death_even_without_weapon_updates(self):
        enemy = Enemy(3.5, 1.5)
        world = self.make_world(enemy)
        world.damage_enemy(enemy, 20)
        world.update(0.23)
        self.assertEqual(enemy.hit_flash, 0)
        self.assertEqual(enemy.sprite_frame, 0)
        world.damage_enemy(enemy, 80)
        self.assertEqual(enemy.sprite_frame, 9)
        world.update(0.1)
        self.assertEqual(enemy.sprite_frame, 10)
        world.update(0.1)
        self.assertEqual(enemy.sprite_frame, 11)
        world.update(10)
        self.assertEqual(enemy.sprite_frame, 11)

    def test_overkill_and_later_damage_cannot_duplicate_drop(self):
        enemy = Enemy(3.5, 1.5)
        world = self.make_world(enemy)
        world.damage_enemy(enemy, 200)
        world.damage_enemy(enemy, 20)
        self.assertEqual(enemy.health, 0)
        self.assertEqual(len(world.ammo_pickups), 1)

    def test_health_drop_rolls_once_on_death_alongside_ammo(self):
        enemy = Enemy(3.5, 1.5)
        world = self.make_world(enemy)
        with patch('world.random', return_value=0.24) as roll:
            world.damage_enemy(enemy, 20)
            roll.assert_not_called()
            world.damage_enemy(enemy, 80)
            world.damage_enemy(enemy, 20)
            roll.assert_called_once_with()
        health, = world.health_pickups
        ammo, = world.ammo_pickups
        self.assertEqual(health.amount, 25)
        self.assertNotEqual((health.x, health.y), (ammo.x, ammo.y))

    def test_health_drop_chance_also_applies_to_guard_dogs(self):
        first, second = GuardDog(3.5, 1.5), GuardDog(5.5, 1.5)
        world = self.make_world(first, second)
        with patch('world.random', side_effect=(0.25, 0.0)):
            world.damage_enemy(first, 999)
            self.assertFalse(world.health_pickups)
            world.damage_enemy(second, 999)
        self.assertEqual(world.health_pickups, [HealthPickup(5.5, 1.5)])
        self.assertFalse(world.ammo_pickups)

    def test_pickup_only_consumed_when_it_heals_and_caps_at_max_health(self):
        world = self.make_world()
        pickup = HealthPickup(world.player.x, world.player.y)
        world.health_pickups = [pickup]
        self.assertEqual(world.collect_health(), 0)
        self.assertEqual(world.health_pickups, [pickup])
        world.player.health = 0
        self.assertEqual(world.collect_health(), 0)
        self.assertEqual(world.health_pickups, [pickup])
        world.player.health = 92
        self.assertEqual(world.collect_health(), 8)
        self.assertEqual(world.player.health, 100)
        self.assertFalse(world.health_pickups)
        self.assertEqual(world.message, 'HEALTH +8')

    def test_same_frame_bullets_skip_newly_dead_enemy(self):
        front, back = Enemy(3.5, 1.5, health=20), Enemy(5.5, 1.5)
        world = self.make_world(front, back)
        world.bullets = [Bullet(1.5, 1.5, 1, 0, 18) for _ in range(2)]
        Pistol().update(world, False, 0.5)
        self.assertFalse(front.alive)
        self.assertEqual(back.health, 80)
        self.assertEqual(len(world.ammo_pickups), 1)
        self.assertFalse(world.bullets)
        self.assertAlmostEqual(Pistol.aim_point(world)[0], 5.25)

    def test_closed_door_blocks_damage_and_laser(self):
        enemy = Enemy(5.5, 1.5)
        world = World(
            tiles=("##########", "#...D....#", "##########"),
            player=Player(1.5, 1.5), enemies=[enemy],
        )
        pistol = Pistol()
        self.fire(world, pistol)
        self.assertEqual(enemy.health, 100)
        self.assertAlmostEqual(pistol.aim_point(world)[0], 4)
        world.player.keys.add("brass")
        world.open_door(4, 1)
        self.fire(world, pistol)
        self.assertEqual(enemy.health, 80)
        self.assertAlmostEqual(pistol.aim_point(world)[0], 5.25)

    def test_ammo_pickup_adds_reserve_once_and_can_be_reloaded(self):
        world = self.make_world()
        world.ammo_pickups = [AmmoPickup(3.5, 1.5), AmmoPickup(3.6, 1.5)]
        pistol = Pistol()
        pistol.rounds = 3
        pistol.add_ammo(world.collect_ammo())
        self.assertEqual(pistol.reserve, 24)
        world.player.x = 3.5
        pistol.add_ammo(world.collect_ammo())
        self.assertEqual(pistol.reserve, 40)
        self.assertEqual(pistol.rounds, 3)
        self.assertFalse(world.ammo_pickups)
        pistol.add_ammo(world.collect_ammo())
        self.assertEqual(pistol.reserve, 40)
        pistol.update(world, False, 0, reload_pressed=True)
        pistol.update(world, False, pistol.RELOAD_FRAME_ENDS[-1])
        self.assertEqual((pistol.rounds, pistol.reserve), (8, 35))


if __name__ == "__main__":
    unittest.main()
