"""Drag-slide-off: a moved window dumps its snow.

What: remembers last frame's shelf positions keyed by stable identity
and reports which windows moved, and which moved fast.
Why: KoiArt's own pitch is "when you drag one, it slides right off" —
ANY window drag sheds the pile, not just fast ones; speed only decides
whether the shed comes with spray. Matching by identity (window handle
or floor role) instead of list position matters because EnumWindows
walks in Z-ORDER: a plain click reorders the list, and index matching
would read that reorder as a giant drag and blink every drift away.
"""

from . import config
from .desktop import Shelf


def _ident(shelf: Shelf) -> str:
    """Stable identity for a shelf across frames.

    What: the floor role, else the window handle, else object id.
    Why: both survive Z-order reflows; only a shelf with neither
    (synthetic tests) falls back to identity.
    """
    return shelf.role or shelf.ident or str(id(shelf))


class SlideTracker:
    """Shelf motion between frames, matched by identity.

    What: holds the previous frame's positions in an identity-keyed
    map and compares the current shelves against it.
    Why: velocity needs a before and an after, and the before must be
    THE SAME WINDOW even if Windows re-stacks the list mid-drag.
    """

    def __init__(self) -> None:
        """Start with no history.

        What: creates the empty previous-position map.
        Why: the first frame has nothing to compare against, so every
        shelf starts calm and no snow falls spuriously.
        """
        self.prev: dict = {}

    def update(self, shelves: list, dt: float) -> tuple:
        """Split shelves into fast-sprayed and plainly-moved.

        What: matches each shelf to its own previous position by
        identity; jumps past the velocity limit come back as fast
        indices, any other position change as (index, dx) pairs, and
        windows with no history (newly opened or first frame) are
        ignored entirely.
        Why: any drag slides the pile off the window — the engine
        rides the columns by dx while they shed, and only a fast fling
        adds the spray on top; identity matching keeps a plain click
        (Z-reorder) from faking a drag.
        """
        fast, moved = [], []
        prev = self.prev
        for idx, shelf in enumerate(shelves):
            ident = _ident(shelf)
            old = prev.get(ident)
            prev[ident] = shelf
            if old is None:
                continue
            dx = shelf.left - old.left
            jump = abs(dx) + abs(shelf.y - old.y)
            if jump == 0:
                continue
            if jump / dt > config.SLIDE_VELOCITY_THRESHOLD:
                fast.append(idx)
            else:
                moved.append((idx, dx))
        return fast, moved
