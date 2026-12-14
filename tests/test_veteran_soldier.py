"""Veteran burst timing, interruption, and damage regressions."""

import unittest

from combat import EnemyCombat, Pistol, StG44
from world import Bullet, Enemy, GuardDog, Player, RifleAmmoPickup, VeteranSoldier, World


class VeteranSoldierTests(unittest.TestCase):
    def setUp(self):
        self.combat = EnemyCombat()
        self.veteran = VeteranSoldier(5.0, 1.5)
        self.world = World(
            tiles=("##############", "#............#", "#..#.........#", "##############"),
            player=Player(2.5, 1.5), enemies=[self.veteran],
        )

    def step(self, dt):
        self.world.update(dt)
        return self.combat.update(self.world, dt)

    def test_veteran_spawns_in_back_area_with_existing_enemies(self):
        world = World()
        veteran, = (enemy for enemy in world.enemies if isinstance(enemy, VeteranSoldier))
        self.assertEqual((veteran.x, veteran.y, veteran.health), (17.5, 5.5, 140))
        self.assertEqual(sum(type(enemy) is Enemy for enemy in world.enemies), 10)
        self.assertEqual(sum(isinstance(enemy, GuardDog) for enemy in world.enemies), 1)
        # Behind closed brass door: stays idle
        self.combat.update(world, 0.05)
        self.assertEqual(veteran.sprite_frame, 0)
        self.assertEqual(veteran.x, 17.5)

        # Once brass door opens: tracks player's position and begins moving toward them
        world.player.keys.add("brass")
        world.open_door(10, 4)
        world.player.x = 10.5
        self.combat.update(world, 0.05)
        self.assertFalse(veteran.aiming)
        self.assertLess(veteran.x, 17.5)

    def test_three_timed_shots_then_cooldown_from_last_shot(self):
        self.step(0.05)
        self.assertEqual(self.veteran.sprite_frame, 5)
        for shot in (1, 2, 3):
            self.step(0.06)
            self.assertEqual(self.veteran.burst_shots, shot - 1)
            self.step(0.06)
            self.assertEqual(len(self.world.enemy_bullets), shot)
            self.assertEqual(self.veteran.sprite_frame, 6)

        self.step(0.06)
        self.assertEqual(self.veteran.sprite_frame, 7)
        self.step(0.93)
        self.assertEqual(self.world.player.health, 79)
        self.assertEqual(self.veteran.sprite_frame, 0)
        self.step(0.12)
        self.assertEqual(self.veteran.sprite_frame, 5)
        self.assertFalse(self.world.enemy_bullets)

    def test_long_frame_fires_each_shot_once_at_correct_age(self):
        self.step(0.05)
        self.step(0.37)
        self.assertEqual(len(self.world.enemy_bullets), 3)
        for bullet, age in zip(self.world.enemy_bullets, (0.25, 0.13, 0.01)):
            self.assertAlmostEqual(bullet.x, self.veteran.x - age * 8)
            self.assertEqual(bullet.damage, 7)
        self.assertEqual(self.step(0.30), 3)
        self.assertEqual(self.world.player.health, 79)
        self.assertFalse(self.world.enemy_bullets)

    def test_strafing_after_first_shot_dodges_remaining_shots(self):
        self.step(0.05)
        self.step(0.12)
        first, = self.world.enemy_bullets
        self.world.player.y += 0.4
        self.step(0.24)
        self.assertEqual(len(self.world.enemy_bullets), 3)
        self.assertTrue(all((b.dx, b.dy) == (first.dx, first.dy) for b in self.world.enemy_bullets))
        self.step(0.4)
        self.assertEqual(self.world.player.health, 100)

    def test_cover_and_damage_interrupt_burst_without_erasing_in_flight_shot(self):
        for interruption in ("cover", "hit", "lethal hit", "out of sight range"):
            with self.subTest(interruption=interruption):
                self.setUp()
                self.step(0.05)
                self.step(0.12)
                first, = self.world.enemy_bullets
                if interruption == "cover":
                    self.world.player.y = 2.5
                elif interruption == "out of sight range":
                    self.world.player.x = 12.5
                else:
                    self.world.damage_enemy(self.veteran, 20 if interruption == "hit" else 140)
                self.step(0.14)
                self.assertEqual(self.world.enemy_bullets, [first])
                self.assertGreater(self.veteran.attack_cooldown, 0.9)
                self.world.player.x, self.world.player.y = 2.5, 1.5
                self.step(0.4)
                self.assertEqual(self.world.player.health, 93)
                self.assertFalse(self.world.enemy_bullets)

    def test_seventh_pistol_hit_kills_and_drops_stg44_ammo_once(self):
        pistol = Pistol()
        for hit in range(1, 8):
            self.world.bullets.append(Bullet(4.0, 1.5, 1, 0, 6))
            pistol.update(self.world, False, 0.10)
            self.assertEqual(self.veteran.health, 140 - hit * 20)
            if hit < 7:
                self.assertEqual(self.veteran.sprite_frame, 8)
                self.assertFalse(self.world.rifle_ammo_pickups)
        self.assertEqual(self.veteran.sprite_frame, 9)
        self.world.damage_enemy(self.veteran, 20)
        self.assertFalse(self.world.ammo_pickups)
        self.assertEqual(self.world.rifle_ammo_pickups, [RifleAmmoPickup(5.0, 1.5, 15)])

        # Walking over the dropped StG 44 ammo box refills StG 44 reserve
        rifle = StG44()
        self.world.player.x, self.world.player.y = 5.0, 1.5
        rifle.add_ammo(self.world.collect_rifle_ammo())
        self.assertEqual(rifle.reserve, StG44.STARTING_RESERVE + 15)
        self.assertFalse(self.world.rifle_ammo_pickups)


if __name__ == "__main__":
    unittest.main()
