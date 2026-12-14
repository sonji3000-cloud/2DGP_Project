"""Tests for balance.json loading and applying overrides to players, weapons, and enemies."""

import json
from pathlib import Path
import tempfile
import unittest

import balance
import combat
import world


class BalanceConfigTests(unittest.TestCase):
    def setUp(self):
        self._default_cfg = balance.load_balance(Path(__file__).resolve().parent.parent / "balance.json")
        # Snapshot Python default class attributes so tests never leak balance.json edits into other test modules.
        self._saved = {
            "player_max_hp": world.Player.MAX_HEALTH,
            "health_pickup": world.HealthPickup.DEFAULT_AMOUNT,
            "health_drop": world.HEALTH_DROP_CHANCE,
            "pistol": (combat.Pistol.DAMAGE, combat.Pistol.MAGAZINE_SIZE,
                       combat.Pistol.STARTING_RESERVE, combat.Pistol.FIRE_INTERVAL),
            "stg44": (combat.StG44.DAMAGE, combat.StG44.MAGAZINE_SIZE,
                      combat.StG44.STARTING_RESERVE, combat.StG44.FIRE_INTERVAL),
            "shotgun": (combat.Shotgun.DAMAGE, combat.Shotgun.MAGAZINE_SIZE,
                        combat.Shotgun.STARTING_RESERVE, combat.Shotgun.FIRE_INTERVAL,
                        combat.Shotgun.BULLET_RANGE),
            "soldier": (world.Enemy.MAX_HEALTH, combat.EnemyCombat.BULLET_DAMAGE,
                        world.Enemy.CHASE_SPEED, world.Enemy.WALK_FRAME_DISTANCE,
                        world.Enemy.ATTACK_RANGE, world.Enemy.REATTACK_DELAY,
                        combat.EnemyCombat.BULLET_SPEED, world.Enemy.AMMO_DROP),
            "dog": (world.GuardDog.MAX_HEALTH, world.GuardDog.BITE_DAMAGE,
                    world.GuardDog.CHASE_SPEED, world.GuardDog.WALK_FRAME_DISTANCE,
                    world.GuardDog.ATTACK_RANGE, world.GuardDog.BITE_RANGE,
                    world.GuardDog.REATTACK_DELAY),
            "veteran": (world.VeteranSoldier.MAX_HEALTH, world.VeteranSoldier.BULLET_DAMAGE,
                        world.VeteranSoldier.CHASE_SPEED, world.VeteranSoldier.WALK_FRAME_DISTANCE,
                        world.VeteranSoldier.ATTACK_RANGE, world.VeteranSoldier.REATTACK_DELAY,
                        world.VeteranSoldier.RIFLE_AMMO_DROP),
            "boss": (world.HitlerBoss.NAME, world.HitlerBoss.MAX_HEALTH,
                     world.HitlerBoss.CHASE_SPEED, world.HitlerBoss.WALK_FRAME_DISTANCE,
                     world.HitlerBoss.ATTACK_RANGE, world.HitlerBoss.BURST_BULLET_DAMAGE,
                     world.HitlerBoss.BURST_BULLET_SPEED, world.HitlerBoss.BURST_REATTACK_DELAY,
                     world.HitlerBoss.SPREAD_BULLET_DAMAGE, world.HitlerBoss.SPREAD_BULLET_SPEED,
                     world.HitlerBoss.SPREAD_REATTACK_DELAY, world.HitlerBoss.BULLET_RANGE),
        }

    def tearDown(self):
        s = self._saved
        world.Player.MAX_HEALTH = s["player_max_hp"]
        world.HealthPickup.DEFAULT_AMOUNT = s["health_pickup"]
        world.HEALTH_DROP_CHANCE = s["health_drop"]
        (combat.Pistol.DAMAGE, combat.Pistol.MAGAZINE_SIZE,
         combat.Pistol.STARTING_RESERVE, combat.Pistol.FIRE_INTERVAL) = s["pistol"]
        (combat.StG44.DAMAGE, combat.StG44.MAGAZINE_SIZE,
         combat.StG44.STARTING_RESERVE, combat.StG44.FIRE_INTERVAL) = s["stg44"]
        (combat.Shotgun.DAMAGE, combat.Shotgun.MAGAZINE_SIZE,
         combat.Shotgun.STARTING_RESERVE, combat.Shotgun.FIRE_INTERVAL,
         combat.Shotgun.BULLET_RANGE) = s["shotgun"]
        (world.Enemy.MAX_HEALTH, combat.EnemyCombat.BULLET_DAMAGE,
         world.Enemy.CHASE_SPEED, world.Enemy.WALK_FRAME_DISTANCE,
         world.Enemy.ATTACK_RANGE, world.Enemy.REATTACK_DELAY,
         combat.EnemyCombat.BULLET_SPEED, world.Enemy.AMMO_DROP) = s["soldier"]
        (world.GuardDog.MAX_HEALTH, world.GuardDog.BITE_DAMAGE,
         world.GuardDog.CHASE_SPEED, world.GuardDog.WALK_FRAME_DISTANCE,
         world.GuardDog.ATTACK_RANGE, world.GuardDog.BITE_RANGE,
         world.GuardDog.REATTACK_DELAY) = s["dog"]
        (world.VeteranSoldier.MAX_HEALTH, world.VeteranSoldier.BULLET_DAMAGE,
         world.VeteranSoldier.CHASE_SPEED, world.VeteranSoldier.WALK_FRAME_DISTANCE,
         world.VeteranSoldier.ATTACK_RANGE, world.VeteranSoldier.REATTACK_DELAY,
         world.VeteranSoldier.RIFLE_AMMO_DROP) = s["veteran"]
        (world.HitlerBoss.NAME, world.HitlerBoss.MAX_HEALTH,
         world.HitlerBoss.CHASE_SPEED, world.HitlerBoss.WALK_FRAME_DISTANCE,
         world.HitlerBoss.ATTACK_RANGE, world.HitlerBoss.BURST_BULLET_DAMAGE,
         world.HitlerBoss.BURST_BULLET_SPEED, world.HitlerBoss.BURST_REATTACK_DELAY,
         world.HitlerBoss.SPREAD_BULLET_DAMAGE, world.HitlerBoss.SPREAD_BULLET_SPEED,
         world.HitlerBoss.SPREAD_REATTACK_DELAY, world.HitlerBoss.BULLET_RANGE) = s["boss"]

    def test_project_balance_json_loads_and_applies_cleanly(self):
        runtime = balance.apply_balance(self._default_cfg)
        self.assertGreater(runtime["move_speed"], 0.0)
        self.assertEqual(world.Enemy(1.5, 1.5).health, self._default_cfg["enemies"]["soldier"]["health"])
        self.assertEqual(world.GuardDog(1.5, 1.5).health, self._default_cfg["enemies"]["guard_dog"]["health"])
        self.assertEqual(world.VeteranSoldier(1.5, 1.5).health, self._default_cfg["enemies"]["veteran"]["health"])
        self.assertEqual(world.HitlerBoss(1.5, 1.5).health, self._default_cfg["enemies"]["boss"]["health"])
        self.assertEqual(world.HitlerBoss.BURST_REATTACK_DELAY, 0.0)
        self.assertEqual(world.HitlerBoss.SPREAD_REATTACK_DELAY, 0.0)

    def test_custom_balance_json_overrides_enemy_weapon_and_player_stats(self):
        custom = {
            "player": {"max_health": 150, "move_speed": 4.2, "health_pickup_amount": 40, "health_drop_chance": 0.5},
            "weapons": {
                "pistol": {"damage": 35, "magazine_size": 10, "starting_reserve": 40, "fire_interval": 0.18},
                "stg44": {"damage": 40},
                "shotgun": {"damage": 18, "bullet_range": 9.0},
            },
            "enemies": {
                "soldier": {"health": 80, "damage": 14, "chase_speed": 2.2, "reattack_delay": 1.0},
                "guard_dog": {"health": 45, "damage": 20, "chase_speed": 3.4},
                "veteran": {"health": 180, "damage": 9},
                "boss": {
                    "name": "Der Führer EX",
                    "health": 750,
                    "burst_damage": 12,
                    "spread_damage": 10,
                    "burst_reattack_delay": 0.2,
                },
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "balance.json"
            cfg_path.write_text(json.dumps(custom), encoding="utf-8")
            runtime = balance.apply_balance(path=cfg_path)

        self.assertAlmostEqual(runtime["move_speed"], 4.2)
        self.assertEqual(world.Player().health, 150)
        self.assertEqual(world.HealthPickup(1.5, 1.5).amount, 40)
        self.assertAlmostEqual(world.HEALTH_DROP_CHANCE, 0.5)

        pistol = combat.Pistol()
        self.assertEqual(pistol.DAMAGE, 35)
        self.assertEqual(pistol.rounds, 10)
        self.assertEqual(pistol.reserve, 40)
        self.assertEqual(combat.StG44.DAMAGE, 40)
        self.assertEqual(combat.Shotgun.DAMAGE, 18)
        self.assertEqual(combat.Shotgun.BULLET_RANGE, 9.0)

        self.assertEqual(world.Enemy(1.5, 1.5).health, 80)
        self.assertEqual(combat.EnemyCombat.BULLET_DAMAGE, 14)
        self.assertEqual(world.GuardDog(1.5, 1.5).health, 45)
        self.assertEqual(world.GuardDog.BITE_DAMAGE, 20)
        self.assertEqual(world.VeteranSoldier(1.5, 1.5).health, 180)
        self.assertEqual(world.VeteranSoldier.BULLET_DAMAGE, 9)
        boss = world.HitlerBoss(1.5, 1.5)
        self.assertEqual(boss.NAME, "Der Führer EX")
        self.assertEqual(boss.health, 750)
        self.assertEqual(boss.BURST_BULLET_DAMAGE, 12)
        self.assertEqual(boss.SPREAD_BULLET_DAMAGE, 10)
        self.assertAlmostEqual(boss.BURST_REATTACK_DELAY, 0.2)


if __name__ == "__main__":
    unittest.main()
