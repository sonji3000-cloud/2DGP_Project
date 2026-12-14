"""Wave timing, safe spawning, and progression through the seven rounds."""

import unittest
from collections import Counter
from math import hypot
from unittest.mock import patch

from raycast import cast_wall
from survival import SURVIVAL_MAP, WaveDirector, WavePhase
from world import Enemy, GuardDog, HitlerBoss, VeteranSoldier, World


class SurvivalTests(unittest.TestCase):
    def setUp(self):
        self.world = World(tiles=SURVIVAL_MAP)
        self.waves = WaveDirector(self.world)

    def test_first_enemy_appears_after_warmup_at_a_reachable_distance(self):
        self.assertFalse(self.world.keys)
        self.assertEqual(self.waves.remaining, 4)
        self.waves.update(2.95)
        self.assertIs(self.waves.phase, WavePhase.PREPARING)
        self.assertFalse(self.world.enemies)
        self.waves.update(0.05)
        self.assertIs(self.waves.phase, WavePhase.ACTIVE)
        enemy, = self.world.enemies
        dx, dy = self.world.player.x - enemy.x, self.world.player.y - enemy.y
        distance = hypot(dx, dy)
        self.assertGreaterEqual(distance, self.waves.MIN_SPAWN_DISTANCE)
        self.assertIsNone(cast_wall(self.world, enemy.x, enemy.y, dx / distance, dy / distance, distance))
        self.assertLess(enemy.x, 10)
        self.assertEqual(self.waves.remaining, 4)
        self.waves.update(2.95)
        self.assertEqual(self.waves.alive, 1)
        self.waves.update(0.05)
        self.assertEqual(self.waves.alive, 2)

    def test_weapon_rooms_are_gated_by_different_keys_with_no_bypass(self):
        def reachable():
            seen = {(2, 4)}
            pending = list(seen)
            while pending:
                x, y = pending.pop()
                for tile in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if tile not in seen and not self.world.blocks_tile(*tile):
                        seen.add(tile)
                        pending.append(tile)
            return seen

        shotgun, = self.world.shotgun_pickups
        rifle, = self.world.rifle_pickups
        shotgun_tile = int(shotgun.x), int(shotgun.y)
        rifle_tile = int(rifle.x), int(rifle.y)
        self.assertNotIn(shotgun_tile, reachable())
        self.assertNotIn(rifle_tile, reachable())

        self.world.player.keys.add('brass')
        self.world.open_door(10, 4)
        self.world.open_door(15, 8)
        self.assertEqual(self.world.message, 'LOCKED - FIND THE RIFLE ROOM KEY')
        self.assertIn(shotgun_tile, reachable())
        self.assertNotIn(rifle_tile, reachable())
        self.world.player.x, self.world.player.y = shotgun.x, shotgun.y
        self.assertTrue(self.world.collect_shotgun())
        self.world.move_player(1, 0)
        self.world.move_player(0, 3)
        self.world.move_player(3, 0)
        self.assertLess(self.world.player.x, 15)

        self.world.player.keys.add('rifle')
        self.world.open_door(15, 8)
        self.assertIn(rifle_tile, reachable())
        self.world.move_player(rifle.x - self.world.player.x, 0)
        self.world.move_player(0, rifle.y - self.world.player.y)
        self.assertTrue(self.world.collect_rifle())

    def test_no_wave_transition_when_more_enemies_are_still_queued(self):
        self.waves.update(3.0)
        self.world.damage_enemy(self.world.enemies[0], 100)
        self.waves.update(0.05)
        self.assertIs(self.waves.phase, WavePhase.ACTIVE)
        self.assertEqual((self.waves.number, self.waves.alive, self.waves.remaining), (1, 0, 3))

    def test_no_backlog_after_spawn_is_blocked(self):
        with patch('survival.SPAWN_TILES', ((2, 4), (11, 4), (10, 4))):
            self.waves.update(3.0)
            self.waves.update(30.0)
            self.assertFalse(self.world.enemies)
        self.waves.update(self.waves.RETRY_DELAY)
        self.assertEqual(self.waves.alive, 1)
        self.waves.update(0.05)
        self.assertEqual(self.waves.alive, 1)

    def test_wave_two_waits_when_live_cap_is_reached(self):
        self.waves.update(3.0)
        for _ in range(4):
            self.world.damage_enemy(self.world.enemies[-1], 200)
            self.waves.update(3.0)
        self.assertEqual(self.waves.number, 2)
        self.assertEqual(self.waves.wait, 4.0)

        def spawn_at_free_positions(kind):
            self.world.enemies.append(kind(1.5, 1.5))
            return True

        with patch.object(self.waves, '_spawn', side_effect=spawn_at_free_positions) as spawn:
            self.waves.update(4.0)
            for _ in range(5):
                self.waves.update(2.6)
            self.assertEqual(self.waves.alive, 5)
            self.assertEqual(self.waves.remaining, 6)
            self.assertEqual(spawn.call_count, 5)
            self.world.damage_enemy(self.world.enemies[0], 200)
            self.waves.update(self.waves.RETRY_DELAY)
            self.assertEqual(spawn.call_count, 6)
            self.assertEqual(self.waves.alive, 5)

    def test_all_seven_waves_spawn_the_planned_rosters_and_stop(self):
        seen = {number: Counter() for number in range(1, 8)}
        for _ in range(1000):
            self.waves.update(0.25)
            if self.waves.phase is WavePhase.COMPLETE:
                break
            self.assertFalse(any(key.key_id == 'exit' for key in self.world.keys))
            for enemy in self.world.enemies:
                if enemy.alive:
                    seen[self.waves.number][type(enemy)] += 1
                    self.world.damage_enemy(enemy, enemy.health)
        else:
            self.fail('Did not complete all seven waves')

        self.assertEqual(
            [(c[Enemy], c[GuardDog], c[VeteranSoldier], c[HitlerBoss]) for c in seen.values()],
            [(4, 0, 0, 0), (5, 1, 0, 0), (5, 2, 1, 0), (6, 2, 2, 0),
             (6, 3, 2, 0), (7, 2, 3, 0), (4, 2, 2, 1)],
        )
        self.assertEqual((self.waves.number, self.waves.remaining), (7, 0))
        self.waves.update(30.0)
        self.assertIs(self.waves.phase, WavePhase.COMPLETE)
        self.assertEqual(self.waves.alive, 0)
        exit_key, = [key for key in self.world.keys if key.key_id == 'exit']
        x, y = self.world.last_defeat_position
        self.assertLessEqual(hypot(exit_key.x - x, exit_key.y - y), 0.46)
        self.assertFalse(self.waves.escaped)

    def test_escape_requires_crossing_the_unlocked_exit_after_the_final_wave(self):
        player = self.world.player
        exit_door, = [door for door in self.world.doors.values() if door.key_id == 'exit']
        player.keys.update(('brass', 'rifle'))
        self.world.move_player(1, 0)
        self.world.move_player(0, -3)
        self.world.open_door(exit_door.x, exit_door.y)
        self.assertFalse(exit_door.is_open)
        self.assertEqual(self.world.message, 'LOCKED - FIND THE EXIT KEY')
        self.world.move_player(-2, 0)
        self.assertFalse(self.world.player_at_exit)

        self.waves.phase = WavePhase.COMPLETE
        self.world.drop_wave_key('exit')
        self.world.update(0)
        self.assertIn('exit', player.keys)
        self.assertFalse(self.waves.escaped)
        self.world.open_door(exit_door.x, exit_door.y)
        self.assertTrue(exit_door.is_open)
        self.assertFalse(self.waves.escaped)
        self.world.move_player(-0.6, 0)
        self.assertFalse(self.waves.escaped)  # Still in the doorway.
        self.world.move_player(-1, 0)
        self.assertTrue(self.world.player_at_exit)
        self.assertTrue(self.waves.escaped)

    def test_wave_rewards_drop_once_and_unlock_the_corresponding_rooms(self):
        for number, reward, door_tile in ((1, None, None), (2, 'brass', (10, 4)),
                                          (3, 'rifle', (15, 8))):
            self.assertEqual(self.waves.number, number)
            for _ in range(200):
                self.waves.update(0.25)
                if self.waves.number != number:
                    break
                self.assertFalse(self.world.keys)
                for enemy in self.world.enemies:
                    if enemy.alive:
                        self.world.damage_enemy(enemy, 200)
            else:
                self.fail(f'Wave {number} did not finish')

            if reward is None:
                self.assertFalse(self.world.keys)
                continue

            self.waves.update(4.0)  # The next wave may start before the player collects the key.
            key, = self.world.keys
            self.assertEqual(key.key_id, reward)
            x, y = self.world.last_defeat_position
            self.assertLessEqual(hypot(key.x - x, key.y - y), 0.46)
            self.world.open_door(*door_tile)
            self.assertFalse(self.world.doors[door_tile].is_open)
            self.world.player.x, self.world.player.y = key.x, key.y
            self.world.update(0)
            self.assertFalse(self.world.keys)
            self.assertIn(reward, self.world.player.keys)
            self.world.open_door(*door_tile)
            self.assertTrue(self.world.doors[door_tile].is_open)


if __name__ == '__main__':
    unittest.main()
