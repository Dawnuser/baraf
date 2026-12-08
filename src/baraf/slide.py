"""Drag-slide-off: fast window moves dump their snow.

What: remembers last frame's shelves and reports which ones moved fast.
Why: a dragged window shakes its load loose in real life — velocity over
SLIDE_VELOCITY_THRESHOLD is the v1 tripwire, matched by shelf index to stay
obvious.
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
        """Split shelves into fast-shaken and slow-followed.

        What: compares each shelf to the same-index previous one; jumps past
        the velocity limit come back as fast indices, slower horizontal moves
        as {index: dx pixels}.
        Why: fast drags shake snow loose while slow drags carry it along
        (both KoiArt and Fulgy behave this way) — one comparison serves both.
        """
        fast, slow = [], {}
        if dt <= 0:
            self.prev = list(shelves)
            return fast, slow
        for idx, shelf in enumerate(shelves):
            if idx >= len(self.prev):
                break
            old = self.prev[idx]
            dx = shelf.left - old.left
            jump = abs(dx) + abs(shelf.y - old.y)
            if jump / dt > config.SLIDE_VELOCITY_THRESHOLD:
                fast.append(idx)
            elif dx != 0:
                slow[idx] = dx
        self.prev = list(shelves)
        return fast, slow
