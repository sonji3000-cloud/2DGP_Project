"""Regression tests for pursuit, attack timing, and enemy bullet collisions."""

import unittest
from itertools import combinations
from math import hypot, pi

from combat import EnemyCombat, Pistol
from world import ENEMY_RADIUS, Bullet, Enemy, Player, World


class EnemyAttackTests(unittest.TestCase):
    def setUp(self):
        self.combat = EnemyCombat()
        self.enemy = Enemy(5.5, 1.5)

    def make_world(self, row="#........#"):
        return World(
            tiles=("##########", row, "#........#", "##########"),
            player=Player(2.5, 1.5),
            enemies=[self.enemy],
        )

    def test_aim_fire_recover_and_wait_before_next_attack(self):
        world = self.make_world()
        self.combat.update(world, 0.05)
        self.assertEqual(self.enemy.sprite_frame, 5)
        self.assertAlmostEqual(self.enemy.angle, pi)
        self.combat.update(world, 0.17)
        self.assertFalse(world.enemy_bullets)

        self.combat.update(world, 0.02)
        self.assertEqual(self.enemy.sprite_frame, 6)
        self.assertEqual(len(world.enemy_bullets), 1)
        self.assertAlmostEqual(world.enemy_bullets[0].x, 5.42)
        self.combat.update(world, 0.06)
        self.assertEqual(self.enemy.sprite_frame, 7)
        self.assertEqual(len(world.enemy_bullets), 1)
        self.assertEqual(self.combat.update(world, 0.49), 1)
        self.assertFalse(world.enemy_bullets)
        self.assertEqual(self.enemy.sprite_frame, 0)
        self.assertEqual(self.combat.update(world, 0.83), 0)
        self.assertEqual(self.enemy.sprite_frame, 0)
        self.combat.update(world, 0.02)
        self.assertEqual(self.enemy.sprite_frame, 5)

    def test_sight_and_range_are_checked_again_while_aiming(self):
        # Behind a wall with an open detour: cannot aim or fire, walks to flank instead.
        walled = self.make_world("#...#....#")
        self.assertEqual(self.combat.update(walled, 0.2), 0)
        self.assertFalse(self.enemy.aiming)
        self.assertFalse(walled.enemy_bullets)

        # Completely separated by a closed door: stays idle and does not aim.
        world = World(
            tiles=("##########", "#...D....#", "#...#....#", "##########"),
            player=Player(2.5, 1.5),
            enemies=[self.enemy],
        )
        self.enemy.x, self.enemy.y = 5.5, 1.5
        self.combat.update(world, 0.2)
        self.assertEqual(self.enemy.sprite_frame, 0)
        world.player.keys.add("brass")
        world.open_door(4, 1)
        self.combat.update(world, 0.01)
        self.assertEqual(self.enemy.sprite_frame, 5)

        world.doors[4, 1].is_open = False
        self.combat.update(world, 0.2)
        self.assertEqual(self.enemy.sprite_frame, 0)
        self.assertFalse(world.enemy_bullets)

        # Open door but beyond ATTACK_RANGE: chases toward player without aiming yet.
        self.enemy.x = 8.75
        world.open_door(4, 1)
        self.combat.update(world, 0.2)
        self.assertFalse(self.enemy.aiming)
        self.assertFalse(world.enemy_bullets)
        self.assertLess(self.enemy.x, 8.75)

    def test_player_bullet_cancels_aim_before_enemy_can_fire(self):
        for health in (100, 20):
            with self.subTest(health=health):
                self.enemy = Enemy(5.5, 1.5, health=health)
                world = self.make_world()
                self.combat.update(world, 0.01)
                self.combat.update(world, 0.17)
                world.bullets.append(Bullet(5.0, 1.5, 1, 0, 10))
                Pistol().update(world, False, 0.05)
                self.combat.update(world, 0.05)
                self.assertFalse(world.enemy_bullets)
                self.assertEqual(self.enemy.sprite_frame, 8 if health == 100 else 9)
                world.update(0.23)
                self.combat.update(world, 0.05)
                self.assertEqual(self.enemy.sprite_frame, 5 if health == 100 else 11)
                self.assertFalse(world.enemy_bullets)

    def test_large_frame_fires_once_and_overlap_hits_immediately(self):
        world = self.make_world()
        world.player.x = self.enemy.x
        self.combat.update(world, 0.01)
        self.assertEqual(self.combat.update(world, 0.5), 1)
        self.assertFalse(world.enemy_bullets)
        self.assertEqual(self.combat.update(world, 0.5), 0)

    def test_in_flight_bullet_keeps_course_after_player_moves_and_enemy_dies(self):
        world = self.make_world()
        self.combat.update(world, 0.01)
        self.combat.update(world, 0.18)
        bullet, = world.enemy_bullets
        world.damage_enemy(self.enemy, 100)
        world.player.y = 2.5
        self.assertEqual(self.combat.update(world, 0.5), 0)
        self.assertEqual(world.enemy_bullets, [bullet])
        self.assertAlmostEqual(bullet.x, 1.5)
        self.assertEqual(bullet.y, 1.5)
        self.assertEqual(self.combat.update(world, 0.5), 0)
        self.assertFalse(world.enemy_bullets)

    def test_in_flight_bullet_cannot_hit_player_through_closed_door(self):
        world = self.make_world("#...D....#")
        self.enemy.health = 0
        world.enemy_bullets.append(Bullet(5.5, 1.5, -1, 0, 6))
        self.assertEqual(self.combat.update(world, 0.7), 0)
        self.assertFalse(world.enemy_bullets)
        self.assertEqual(world.player.health, 100)
        self.assertEqual(world.player.hit_flash, 0)

    def test_enemy_bullet_hits_reduce_health_once_each_and_start_flash(self):
        world = self.make_world()
        world.enemies.clear()
        world.enemy_bullets = [Bullet(3.0, 1.5, -1, 0, 6) for _ in range(2)]
        self.assertEqual(self.combat.update(world, 0.05), 2)
        self.assertEqual(world.player.health, 80)
        self.assertGreater(world.player.hit_flash, 0)
        self.assertFalse(world.enemy_bullets)

        world.update(0.3)
        self.assertEqual(self.combat.update(world, 0.05), 0)
        self.assertEqual(world.player.health, 80)
        self.assertEqual(world.player.hit_flash, 0)

    def test_enemy_bullet_overkill_leaves_health_at_zero(self):
        world = self.make_world()
        world.enemies.clear()
        world.player.health = 5
        world.enemy_bullets.append(Bullet(3.0, 1.5, -1, 0, 6))
        self.assertEqual(self.combat.update(world, 0.05), 1)
        self.assertEqual(world.player.health, 0)
        self.assertGreater(world.player.hit_flash, 0)

    def test_visible_enemy_walks_then_stops_to_aim(self):
        world = self.make_world()
        enemy = self.enemy
        enemy.x = 6.5
        self.combat.update(world, 0.05)
        self.assertAlmostEqual(enemy.x, 6.41)
        self.assertEqual(enemy.sprite_frame, 1)
        self.combat.update(world, 0.10)
        self.assertEqual(enemy.sprite_frame, 2)

        for _ in range(15):
            self.combat.update(world, 0.05)
            if enemy.aiming:
                break
        self.assertEqual(enemy.sprite_frame, 5)
        self.assertAlmostEqual(enemy.x, world.player.x + 3)
        self.combat.update(world, 0.18)
        self.assertEqual(enemy.sprite_frame, 6)
        self.assertAlmostEqual(enemy.x, world.player.x + 3)
        self.assertEqual(len(world.enemy_bullets), 1)

    def test_chase_waits_for_door_then_tracks_player_around_cover(self):
        world = World(
            tiles=("##########", "#...D....#", "#..#.....#", "##########"),
            player=Player(1.5, 1.5), enemies=[self.enemy],
        )
        # Closed door seals off the player's room -> enemy stays idle.
        self.combat.update(world, 0.05)
        self.assertEqual(self.enemy.x, 5.5)
        self.assertEqual(self.enemy.sprite_frame, 0)

        world.player.keys.add("brass")
        world.open_door(4, 1)
        self.combat.update(world, 0.05)
        self.assertLess(self.enemy.x, 5.5)

        # Player steps behind wall at (3, 2); enemy tracks their position around the corner
        # until regaining direct line of sight and engaging.
        world.player.y = 2.5
        for _ in range(80):
            self.combat.update(world, 0.05)
        self.assertLess(self.enemy.x, 4.5)
        self.assertIsNotNone(self.combat._sight_to_player(world, self.enemy))
        self.assertLess(world.player.health, 100)

    def test_all_enemy_types_navigate_around_corridor_corner_to_player(self):
        from world import GuardDog, HitlerBoss, VeteranSoldier

        corridor = tuple(reversed((
            "#########",
            "#.......#",
            "######..#",
            "#.......#",
            "#########",
        )))
        for enemy_cls in (Enemy, GuardDog, VeteranSoldier, HitlerBoss):
            with self.subTest(enemy=enemy_cls.__name__):
                enemy = enemy_cls(1.5, 1.5)
                world = World(tiles=corridor, player=Player(1.5, 3.5), enemies=[enemy])
                combat = EnemyCombat()
                for _ in range(260):
                    world.update(0.05)
                    combat.update(world, 0.05)
                # Enemy rounded the right-side bend at x=6..7 and climbed into the upper corridor (y >= 2.8)
                self.assertGreater(enemy.y, 2.5)

    def test_enemy_motion_respects_door_collision_radius(self):
        world = self.make_world("#...D....#")
        world.move_enemy(self.enemy, -2, 0)
        self.assertAlmostEqual(self.enemy.x, 5.25)
        world.player.keys.add("brass")
        world.open_door(4, 1)
        world.move_enemy(self.enemy, -2, 0)
        self.assertAlmostEqual(self.enemy.x, 3.25)

    def test_damage_interrupts_chase_and_death_ends_it(self):
        world = self.make_world()
        enemy = self.enemy
        enemy.x = 6.5
        self.combat.update(world, 0.05)
        world.damage_enemy(enemy, 20)
        position = enemy.x
        self.combat.update(world, 0.05)
        self.assertEqual(enemy.x, position)
        self.assertEqual(enemy.sprite_frame, 8)

        world.update(0.23)
        self.combat.update(world, 0.05)
        self.assertLess(enemy.x, position)
        world.damage_enemy(enemy, 80)
        position = enemy.x
        self.combat.update(world, 0.05)
        self.assertEqual(enemy.x, position)
        self.assertEqual(enemy.sprite_frame, 9)

    def advance_without_overlap(self, world, frames=100):
        for _ in range(frames):
            world.update(0.05)
            self.combat.update(world, 0.05)
            for a, b in combinations(world.enemies, 2):
                self.assertGreaterEqual(hypot(a.x - b.x, a.y - b.y), 2 * ENEMY_RADIUS)

    def test_group_spreads_sideways_to_reach_aiming_range(self):
        soldiers = [Enemy(x, 3.5) for x in (5.8, 6.35, 6.9, 7.45)]
        world = World(
            tiles=("############",) + ("#..........#",) * 5 + ("############",),
            player=Player(2.0, 3.5), enemies=soldiers,
        )
        self.advance_without_overlap(world)
        self.assertGreater(max(e.y for e in soldiers) - min(e.y for e in soldiers), 1.5)
        for soldier in soldiers:
            self.assertAlmostEqual(hypot(soldier.x - world.player.x, soldier.y - world.player.y), 3)

    def test_soldiers_follow_in_line_through_a_narrow_door(self):
        soldiers = [Enemy(x, 1.5) for x in (6.0, 6.6, 7.2)]
        world = World(
            tiles=("#############", "#....D......#", "#############"),
            player=Player(1.5, 1.5), enemies=soldiers,
        )
        world.player.keys.add("brass")
        world.open_door(5, 1)
        self.advance_without_overlap(world)
        self.assertLess(soldiers[0].x, 5)
        self.assertTrue(all(e.x < 6 and e.y == 1.5 for e in soldiers))

    def test_live_soldiers_block_each_other_but_corpses_do_not(self):
        world = self.make_world()
        blocker = Enemy(4.25, 1.5)
        world.enemies.append(blocker)
        world.move_enemy(self.enemy, -2, 0)
        self.assertAlmostEqual(self.enemy.x, 4.75)
        world.damage_enemy(blocker, 100)
        world.move_enemy(self.enemy, -1, 0)
        self.assertAlmostEqual(self.enemy.x, 3.75)


if __name__ == "__main__":
    unittest.main()
