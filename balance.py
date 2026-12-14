"""Load and apply gameplay balance values from balance.json."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import combat
import world


BALANCE_FILENAME = "balance.json"


def resolve_balance_path(explicit_path: str | Path | None = None) -> Path | None:
    """Locate balance.json, preferring an external file next to the EXE when frozen."""
    if explicit_path is not None:
        return Path(explicit_path)
    if getattr(sys, "frozen", False):
        exe_side = Path(sys.executable).resolve().parent / BALANCE_FILENAME
        if exe_side.is_file():
            return exe_side
        bundled = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / BALANCE_FILENAME
        return bundled if bundled.is_file() else None
    local = Path(__file__).resolve().parent / BALANCE_FILENAME
    return local if local.is_file() else None


def load_balance(path: str | Path | None = None) -> dict[str, Any]:
    resolved = resolve_balance_path(path)
    if resolved is None or not resolved.is_file():
        return {}
    raw = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{resolved} 루트는 JSON 객체여야 합니다.")
    return raw


def _as_int(section: dict[str, Any], key: str, minimum: int = 0) -> int | None:
    if key not in section:
        return None
    val = int(section[key])
    if val < minimum:
        raise ValueError(f"balance.json '{key}' 값은 {minimum} 이상이어야 합니다: {val}")
    return val


def _as_float(section: dict[str, Any], key: str, minimum: float = 0.0) -> float | None:
    if key not in section:
        return None
    val = float(section[key])
    if val < minimum:
        raise ValueError(f"balance.json '{key}' 값은 {minimum} 이상이어야 합니다: {val}")
    return val


def apply_balance(data: dict[str, Any] | None = None, *, path: str | Path | None = None) -> dict[str, Any]:
    """Apply balance stats to Player, Weapon, and Enemy classes and return resolved player config."""
    cfg = load_balance(path) if data is None else data
    runtime: dict[str, Any] = {}

    player_cfg = cfg.get("player")
    if isinstance(player_cfg, dict):
        max_hp = _as_int(player_cfg, "max_health", 1)
        if max_hp is not None:
            world.Player.MAX_HEALTH = max_hp
        move_speed = _as_float(player_cfg, "move_speed", 0.1)
        if move_speed is not None:
            runtime["move_speed"] = move_speed
        heal_amt = _as_int(player_cfg, "health_pickup_amount", 1)
        if heal_amt is not None:
            world.HealthPickup.DEFAULT_AMOUNT = heal_amt
        drop_chance = _as_float(player_cfg, "health_drop_chance", 0.0)
        if drop_chance is not None:
            world.HEALTH_DROP_CHANCE = min(1.0, drop_chance)

    weapons_cfg = cfg.get("weapons")
    if isinstance(weapons_cfg, dict):
        for key, weapon_cls in (
            ("pistol", combat.Pistol),
            ("stg44", combat.StG44),
            ("shotgun", combat.Shotgun),
        ):
            w = weapons_cfg.get(key)
            if not isinstance(w, dict):
                continue
            dmg = _as_int(w, "damage", 1)
            if dmg is not None:
                weapon_cls.DAMAGE = dmg
            mag = _as_int(w, "magazine_size", 1)
            if mag is not None:
                weapon_cls.MAGAZINE_SIZE = mag
            res = _as_int(w, "starting_reserve", 0)
            if res is not None:
                weapon_cls.STARTING_RESERVE = res
            interval = _as_float(w, "fire_interval", 0.02)
            if interval is not None:
                weapon_cls.FIRE_INTERVAL = interval
            rng = _as_float(w, "bullet_range", 0.5)
            if rng is not None:
                weapon_cls.BULLET_RANGE = rng

    enemies_cfg = cfg.get("enemies")
    if isinstance(enemies_cfg, dict):
        soldier = enemies_cfg.get("soldier")
        if isinstance(soldier, dict):
            hp = _as_int(soldier, "health", 1)
            if hp is not None:
                world.Enemy.MAX_HEALTH = hp
            dmg = _as_int(soldier, "damage", 0)
            if dmg is not None:
                combat.EnemyCombat.BULLET_DAMAGE = dmg
            spd = _as_float(soldier, "chase_speed", 0.1)
            if spd is not None:
                world.Enemy.CHASE_SPEED = spd
                world.Enemy.WALK_FRAME_DISTANCE = spd * 0.12
            rng = _as_float(soldier, "attack_range", 0.3)
            if rng is not None:
                world.Enemy.ATTACK_RANGE = rng
            delay = _as_float(soldier, "reattack_delay", 0.0)
            if delay is not None:
                world.Enemy.REATTACK_DELAY = delay
            bspd = _as_float(soldier, "bullet_speed", 0.5)
            if bspd is not None:
                combat.EnemyCombat.BULLET_SPEED = bspd
            ammo = _as_int(soldier, "ammo_drop", 0)
            if ammo is not None:
                world.Enemy.AMMO_DROP = ammo

        dog = enemies_cfg.get("guard_dog")
        if isinstance(dog, dict):
            hp = _as_int(dog, "health", 1)
            if hp is not None:
                world.GuardDog.MAX_HEALTH = hp
            dmg = _as_int(dog, "damage", 0)
            if dmg is not None:
                world.GuardDog.BITE_DAMAGE = dmg
            spd = _as_float(dog, "chase_speed", 0.1)
            if spd is not None:
                world.GuardDog.CHASE_SPEED = spd
                world.GuardDog.WALK_FRAME_DISTANCE = spd * 0.07
            rng = _as_float(dog, "attack_range", 0.2)
            if rng is not None:
                world.GuardDog.ATTACK_RANGE = rng
            brng = _as_float(dog, "bite_range", 0.2)
            if brng is not None:
                world.GuardDog.BITE_RANGE = brng
            delay = _as_float(dog, "reattack_delay", 0.0)
            if delay is not None:
                world.GuardDog.REATTACK_DELAY = delay

        vet = enemies_cfg.get("veteran")
        if isinstance(vet, dict):
            hp = _as_int(vet, "health", 1)
            if hp is not None:
                world.VeteranSoldier.MAX_HEALTH = hp
            dmg = _as_int(vet, "damage", 0)
            if dmg is not None:
                world.VeteranSoldier.BULLET_DAMAGE = dmg
            spd = _as_float(vet, "chase_speed", 0.1)
            if spd is not None:
                world.VeteranSoldier.CHASE_SPEED = spd
                world.VeteranSoldier.WALK_FRAME_DISTANCE = spd * 0.12
            rng = _as_float(vet, "attack_range", 0.3)
            if rng is not None:
                world.VeteranSoldier.ATTACK_RANGE = rng
            delay = _as_float(vet, "reattack_delay", 0.0)
            if delay is not None:
                world.VeteranSoldier.REATTACK_DELAY = delay
            ammo = _as_int(vet, "ammo_drop", 0)
            if ammo is not None:
                world.VeteranSoldier.RIFLE_AMMO_DROP = ammo

        boss = enemies_cfg.get("boss")
        if isinstance(boss, dict):
            if isinstance(boss.get("name"), str) and boss["name"].strip():
                world.HitlerBoss.NAME = boss["name"].strip()
            hp = _as_int(boss, "health", 1)
            if hp is not None:
                world.HitlerBoss.MAX_HEALTH = hp
            spd = _as_float(boss, "chase_speed", 0.1)
            if spd is not None:
                world.HitlerBoss.CHASE_SPEED = spd
                world.HitlerBoss.WALK_FRAME_DISTANCE = spd * 0.12
            rng = _as_float(boss, "attack_range", 0.5)
            if rng is not None:
                world.HitlerBoss.ATTACK_RANGE = rng
            bdmg = _as_int(boss, "burst_damage", 0)
            if bdmg is not None:
                world.HitlerBoss.BURST_BULLET_DAMAGE = bdmg
            bspd = _as_float(boss, "burst_bullet_speed", 0.5)
            if bspd is not None:
                world.HitlerBoss.BURST_BULLET_SPEED = bspd
            bdel = _as_float(boss, "burst_reattack_delay", 0.0)
            if bdel is not None:
                world.HitlerBoss.BURST_REATTACK_DELAY = bdel
            sdmg = _as_int(boss, "spread_damage", 0)
            if sdmg is not None:
                world.HitlerBoss.SPREAD_BULLET_DAMAGE = sdmg
            sspd = _as_float(boss, "spread_bullet_speed", 0.5)
            if sspd is not None:
                world.HitlerBoss.SPREAD_BULLET_SPEED = sspd
            sdel = _as_float(boss, "spread_reattack_delay", 0.0)
            if sdel is not None:
                world.HitlerBoss.SPREAD_REATTACK_DELAY = sdel
            brng = _as_float(boss, "bullet_range", 0.5)
            if brng is not None:
                world.HitlerBoss.BULLET_RANGE = brng

    return runtime
