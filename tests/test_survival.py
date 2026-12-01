"""Wave timing, safe spawning, and progression through the seven rounds."""

import unittest
from collections import Counter
from math import hypot
from unittest.mock import patch

from raycast import cast_wall
from survival import SURVIVAL_MAP, WaveDirector, WavePhase
from world import Enemy, GuardDog, VeteranSoldier, World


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
            for enemy in self.world.enemies:
                if enemy.alive:
                    seen[self.waves.number][type(enemy)] += 1
                    self.world.damage_enemy(enemy, 200)
        else:
            self.fail('Did not complete all seven waves')

        self.assertEqual(
            [(c[Enemy], c[GuardDog], c[VeteranSoldier]) for c in seen.values()],
            [(4, 0, 0), (5, 1, 0), (5, 2, 1), (6, 2, 2), (6, 3, 2), (7, 2, 3), (7, 4, 3)],
        )
        self.assertEqual((self.waves.number, self.waves.remaining), (7, 0))
        self.waves.update(30.0)
        self.assertIs(self.waves.phase, WavePhase.COMPLETE)
        self.assertEqual(self.waves.alive, 0)


if __name__ == '__main__':
    unittest.main()
