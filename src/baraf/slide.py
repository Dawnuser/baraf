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
        # Per-shelf shedding latch (hysteresis state, keyed like prev).
        self.shedding: dict = {}
        # Short position history for windowed velocity: bursty input
        # (integer px jumps on a timer) must average out to the real
        # drag speed, or a slow drag latches the shed path.
        self.history: dict = {}
        self.clock: float = 0.0

    def _velocity(self, ident: str, left: float) -> float:
        """Windowed horizontal speed in px/s over ~100ms.

        What: appends (clock, left) and divides the displacement by
        the elapsed window.
        Why: single-frame jumps of 8-12px at 16ms read as 500-750px/s
        even while the window is being moved slowly; averaging over a
        tenth of a second recovers the true speed a hand produces.
        """
        hist = self.history.setdefault(ident, [])
        hist.append((self.clock, left))
        while len(hist) > 2 and self.clock - hist[0][0] > 0.10:
            hist.pop(0)
        t0, x0 = hist[0]
        window = self.clock - t0
        if window < 0.05:
            return 0.0
        return abs(left - x0) / window

    def update(self, shelves: list, dt: float) -> tuple:
        """Split shelves into fast-sprayed and plainly-moved.

        What: matches each shelf to its own previous position by
        identity and classifies it by windowed velocity with a
        hysteresis latch; slow shelves come back as (index, dx) so the
        drift carries with them, fast ones as indices to shed.
        Why: the reference carries on a slow move and shakes loose on
        a fast one; the latch keeps a drag hovering at the threshold
        from flickering between the two.
        """
        self.clock += max(dt, 0.0)
        fast, moved = [], []
        prev = self.prev
        for idx, shelf in enumerate(shelves):
            ident = _ident(shelf)
            old = prev.get(ident)
            prev[ident] = shelf
            if old is None:
                self.history.pop(ident, None)
                continue
            dx = shelf.left - old.left
            if dx == 0 and shelf.y == old.y:
                # Still feed the history so the window stays fresh.
                self._velocity(ident, float(shelf.left))
                continue
            vel = self._velocity(ident, float(shelf.left))
            shedding = self.shedding.get(ident, False)
            if vel > config.SLIDE_VELOCITY_THRESHOLD:
                shedding = True
            elif vel < config.SLIDE_VELOCITY_THRESHOLD * 0.5:
                shedding = False
            self.shedding[ident] = shedding
            if shedding:
                fast.append(idx)
            else:
                # Slow move: the drift CARRIES with the window, exactly
                # like the reference ("move it slowly and the snow
                # follows").
                moved.append((idx, dx))
        return fast, moved
