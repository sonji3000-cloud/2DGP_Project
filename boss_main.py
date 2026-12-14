"""Entry point for the standalone Boss-Only build (PicoStein_Boss.exe)."""

import sys

from main import main


if __name__ == "__main__":
    raise SystemExit(main(["--boss-only", *sys.argv[1:]]))
