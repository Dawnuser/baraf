"""Entry point: `python -m baraf` starts the snow.

What: parses the one optional arg (flake count) and runs the engine.
Why: argparse with a default keeps the beginner path bare (`python -m
baraf`) while still letting curious users crank the storm up or down.
"""

import argparse

from . import config
from .engine import Engine


def parse_args() -> argparse.Namespace:
    """Define and read the command-line arguments.

    What: a single --flakes option defaulting to config.FLAKE_COUNT.
    Why: v1 needs exactly one knob worth exposing — storm density — and
    argparse documents it with --help for free.
    """
    parser = argparse.ArgumentParser(description="baraf — winter overlay")
    parser.add_argument("--flakes", type=int, default=config.FLAKE_COUNT,
                        help="number of falling flakes")
    return parser.parse_args()


def main() -> int:
    """Build the engine and run it until the user quits.

    What: constructs Engine with the requested flake count and enters the
    Qt loop, returning its exit code.
    Why: main stays three lines so the program's shape is unmistakable:
    parse, build, run.
    """
    args = parse_args()
    return Engine(flake_count=args.flakes).run()


if __name__ == "__main__":
    raise SystemExit(main())
