"""One snowflake: its own pace plus sideways sway.

What: the Flake dataclass and its two helpers, spawn and step.
Why: fall (v1 scope item 1) is just many of these updated every frame;
pile, slide, and sweep all act on flakes, so the entity lives alone here.
"""

import math
import random
from dataclasses import dataclass

from . import config


@dataclass
class Flake:
    """A single falling flake.

    What: position (x, y), fall speed (pace), sway state (phase,
    amplitude, frequency), draw size, and kind — soft dot or crystal.
    Why: pace + sway per flake is the whole v1 "fall" look — no two
    flakes fall alike, which reads as soft snow instead of a grid;
    the rare six-armed crystal kind is the reference's second flake
    species and keeps a dense storm from reading as a dot field.
    """

    x: float
    y: float
    pace: float
    sway_phase: float
    sway_amplitude: float
    sway_frequency: float
    size: float
    kind: int = 0  # 0 soft dot, 1 six-armed crystal


# Share of flakes that are crystals rather than dots (reference mix).
CRYSTAL_CHANCE = 0.05


def new_flake(left: float, right: float, top: float) -> Flake:
    """Spawn a flake just above `top` at a random x between left and right.

    What: builds a Flake with randomized pace, sway, size, and kind.
    Why: spawning above the edge hides pop-in, and the span args let the
    engine respawn across the whole virtual screen — or along one shelf for
    slide-off spray — with a single function.
    """
    if right <= left:
        right = left + 1.0
    return Flake(
        x=random.uniform(left, right),
        y=random.uniform(top - 40.0, top - 5.0),
        pace=random.uniform(config.FALL_SPEED_MIN, config.FALL_SPEED_MAX),
        sway_phase=random.uniform(0.0, 2.0 * math.pi),
        sway_amplitude=random.uniform(
            config.SWAY_AMPLITUDE_MIN, config.SWAY_AMPLITUDE_MAX
        ),
        sway_frequency=random.uniform(config.SWAY_FREQ_MIN, config.SWAY_FREQ_MAX),
        size=random.uniform(config.FLAKE_SIZE_MIN, config.FLAKE_SIZE_MAX),
        kind=1 if random.random() < CRYSTAL_CHANCE else 0,
    )


def at(x: float, y: float) -> Flake:
    """Make a flake at an exact spot (for slide-off spray and crumble).

    What: randomized pace, sway, and size pinned to the given position.
    Why: spray flakes start where snow broke loose, not scattered above —
    position exact, motion fresh, in one call.
    """
    f = new_flake(x, x + 1.0, y + 40.0)
    f.x, f.y = x, y
    return f


def update(flake: Flake, dt: float, time_s: float) -> None:
    """Step one flake forward by dt seconds.

    What: drops it by pace * dt and wobbles x with a sine of the clock.
    Why: sine sway is cheap (one sin per flake) and gives the drifting look
    without any wind simulation in v1.
    """
    flake.y += flake.pace * dt
    flake.x += (
        math.sin(time_s * flake.sway_frequency + flake.sway_phase)
        * flake.sway_amplitude
        * dt
    )
