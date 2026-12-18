"""Drag-slide-off: a moved window dumps its snow.

What: remembers last frame's shelves and reports which ones moved, and
which moved fast.
Why: KoiArt's own pitch is "when you drag one, it slides right off" — ANY
window drag sheds the pile, not just fast ones; speed only decides whether
the shed comes with spray.
"""

from . import config
from .desktop import Shelf


class SlideTracker:
    """Shelf motion between frames.

    What: holds the previous shelf list for comparison.
    Why: velocity needs a before and an after — one stored list is the
    cheapest memory that answers "how fast did this shelf move?".
    """

    def __init__(self) -> None:
        """Start with no history.

        What: creates the empty previous-shelf list.
        Why: the first frame has nothing to compare against, so every shelf
        starts calm and no snow falls spuriously.
        """
        self.prev: list = []

    def update(self, shelves: list, dt: float) -> tuple:
        """Split shelves into fast-sprayed and plainly-moved.

        What: compares each shelf to the same-index previous one; jumps
        past the velocity limit come back as fast indices, any other
        position change as (index, dx) pairs.
        Why: any drag slides the pile off the window — the engine rides
        the columns by dx while they shed, and only a fast fling adds the
        spray on top; dx per shelf is the exact distance its drift must
        travel to stay glued to its window.
        """
        fast, moved = [], []
        if dt <= 0:
            self.prev = list(shelves)
            return fast, moved
        for idx, shelf in enumerate(shelves):
            if idx >= len(self.prev):
                break
            old = self.prev[idx]
            dx = shelf.left - old.left
            jump = abs(dx) + abs(shelf.y - old.y)
            if jump == 0:
                continue
            if jump / dt > config.SLIDE_VELOCITY_THRESHOLD:
                fast.append(idx)
            else:
                moved.append((idx, dx))
        self.prev = list(shelves)
        return fast, moved
