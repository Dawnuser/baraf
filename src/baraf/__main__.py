"""Entry point: `python -m baraf` starts the snow.

What: parses the one optional arg (flake count) and runs the engine.
Why: argparse with a default keeps the beginner path bare (`python -m
baraf`) while still letting curious users crank the storm up or down.
"""

import argparse

from . import config
from .engine import Engine
from .ui import ControlPanel, Tray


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
    """Build the engine plus its control surface, then run.

    What: constructs Engine with the requested flake count, builds the
    floating ControlPanel and the tray snowflake, shows both, and enters
    the Qt loop.
    Why: the panel and tray must exist before run() hands control to Qt
    — after that, the only way in is input. With them, the storm always
    has a visible off switch, which v1 lacked entirely.
    """
    args = parse_args()
    engine = Engine(flake_count=args.flakes)
    panel = ControlPanel(engine)
    tray = Tray(engine, panel)
    panel.show()
    tray.show()
    return engine.run()


if __name__ == "__main__":
    raise SystemExit(main())
