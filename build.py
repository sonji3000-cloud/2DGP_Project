"""Build standalone Windows executables for PicoStein (Normal Survival & Boss-Only)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DIST = ROOT / "dist"
BUILD = ROOT / "build"


def collect_runtime_asset_args() -> list[str]:
    """Bundle only runtime sprites, textures, and audio (skip editor HTML & preview GIFs)."""
    args: list[str] = []
    for png in sorted(ASSETS.glob("*.png")):
        args.extend(["--add-data", f"{png};assets"])
    textures_dir = ASSETS / "textures"
    if textures_dir.is_dir():
        args.extend(["--add-data", f"{textures_dir};assets/textures"])
    audio_dir = ASSETS / "audio"
    if audio_dir.is_dir():
        args.extend(["--add-data", f"{audio_dir};assets/audio"])
    balance_file = ROOT / "balance.json"
    if balance_file.is_file():
        args.extend(["--add-data", f"{balance_file};."])
    return args


def build_exe(name: str, entry: Path, map_file: Path) -> Path:
    map_args = ["--add-data", f"{map_file};maps"] if map_file.is_file() else []
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        name,
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD / name),
        "--specpath",
        str(BUILD),
        "--collect-all",
        "pico2d",
        "--collect-all",
        "sdl2dll",
        "--exclude-module",
        "pygame",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
        *collect_runtime_asset_args(),
        *map_args,
        str(entry),
    ]
    print(f"=== Building {name}.exe ===")
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    exe_path = DIST / f"{name}.exe"
    if not exe_path.is_file():
        raise RuntimeError(f"Expected output missing: {exe_path}")
    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"Built {exe_path} ({size_mb:.1f} MB)")
    return exe_path


def main() -> int:
    if BUILD.exists():
        shutil.rmtree(BUILD, ignore_errors=True)
    DIST.mkdir(parents=True, exist_ok=True)
    build_exe("PicoStein", ROOT / "main.py", ROOT / "maps" / "survival.json")
    build_exe("PicoStein_Boss", ROOT / "boss_main.py", ROOT / "maps" / "adolf_survival.json")
    print("\nAll builds completed cleanly!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
