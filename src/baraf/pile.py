"""Settled snow: per-column heights on each shelf.

What: the Pile remembers a height per column of every shelf (Snowhush-style
columns, wider here to stay cheap in Python) and answers where a flake at
some x comes to rest.
Why: columns let drifts mound unevenly along a window top instead of rising
as one flat bar — uneven is what reads as snow.
"""

import math

from . import config
from .desktop import Shelf

# Height a settled flake adds, by surface kind (hero-3 proportions):
# window tops hold thin, gently uneven ridges (~10px even late in the
# promo), while the Dock/taskbar grows a much taller, smoother cap
# (~25-35px). The differential frame read measured ~1-3px of growth
# per second on both — gentle, continuous accumulation.
PER_FLAKE_WINDOW = 1.6
PER_FLAKE_FLOOR = 3.2
PILE_CAP_WINDOW = 14.0
PILE_CAP_FLOOR = 30.0


def _growth(shelf: Shelf) -> tuple:
    """Growth rate and cap for one shelf's kind.

    What: windows get the thin-ridge pair, floors the tall-cap pair.
    Why: matching the reference silhouette is a growth-rate problem,
    not just a render problem — a uniform rate cannot produce a
    10px window ridge beside a 30px Dock cap on the same screen.
    """
    if shelf.role:
        return PER_FLAKE_FLOOR, PILE_CAP_FLOOR
    return PER_FLAKE_WINDOW, PILE_CAP_WINDOW


class Pile:
    """Snow depth per column of every shelf, keyed by a stable shelf key.

    What: maps a key (the shelf's role, or its window handle) to a list
    of column heights, each capped at that shelf kind's limit.
    Why: each monitor's floor keeps its own role ('bottom:0',
    'bottom:1', ...) — keying by role lets piled snow ride that
    monitor's taskbar or screen base without two floors wiping each
    other's columns every frame.
    """

    def __init__(self) -> None:
        """Start with no snow anywhere.

        What: creates the empty height map.
        Why: a fresh run begins clean — depth only ever grows from settled
        flakes or shrinks from slide-offs.
        """
        self.heights: dict = {}

    def _columns(self, key: str, shelf: Shelf) -> list:
        """Return the height list for a shelf, sizing it on first touch.

        What: creates zeroed columns sized to the live shelf span on
        demand — and when the shelf's width CHANGES (a window resize),
        rescales the existing heights onto the new column count instead
        of zeroing them.
        Why: hero-3 shows a resized window's ridge riding the resize:
        it "shifts with it and extends across the resized top, with no
        obvious shape/thickness change". Snow conserves its mass and
        re-spreads; wiping it on every resize read as the snow
        blinking out of existence.
        """
        width = max(shelf.right - shelf.left, 1)
        count = max(int(math.ceil(width / config.PILE_COLUMN_WIDTH)), 1)
        cols = self.heights.get(key)
        if cols is None:
            cols = [0.0] * count
            self.heights[key] = cols
        elif len(cols) != count:
            # Linear rescale: sample the old profile at the new
            # columns' relative positions — the same drift, re-spread.
            old_n = len(cols)
            rescaled = []
            for i in range(count):
                pos = (i + 0.5) / count * old_n - 0.5
                lo = max(0, min(old_n - 1, int(math.floor(pos))))
                hi = min(old_n - 1, lo + 1)
                frac = max(0.0, min(1.0, pos - lo))
                rescaled.append(cols[lo] * (1.0 - frac)
                                + cols[hi] * frac)
            cols = rescaled
            self.heights[key] = cols
        return cols

    def _col(self, shelf: Shelf, x: float, count: int) -> int:
        """Return the column index under x, clamped to the shelf.

        What: maps a pixel x to a column, pinning edge overflow inside.
        Why: clamping absorbs float drift at shelf edges so no flake ever
        indexes past the list.
        """
        i = int((x - shelf.left) / config.PILE_COLUMN_WIDTH)
        return min(max(i, 0), count - 1)

    def settle(self, key: str, shelf: Shelf, x: float) -> None:
        """Record one flake landing on a shelf at x.

        What: grows the hit column by half a flake's height and each
        neighbor by a quarter, all capped at this shelf kind's cap.
        Why: real snow spreads when it lands — dumping the whole flake
        into one 8px column builds a spiky histogram that no amount of
        render smoothing fully hides; splitting the landing makes the
        drift crest soft by construction, exactly like the references.
        """
        per, cap = _growth(shelf)
        cols = self._columns(key, shelf)
        i = self._col(shelf, x, len(cols))
        cols[i] = min(cols[i] + per * 0.5, cap)
        for side in (i - 1, i + 1):
            if 0 <= side < len(cols):
                cols[side] = min(cols[side] + per * 0.25, cap)

    def surface_y(self, shelf: Shelf, key: str, x: float) -> float:
        """Return the y where a flake at x rests on this shelf right now.

        What: shelf top minus the piled height of x's column.
        Why: flakes stop at the snow surface, not the bare shelf — that one
        subtraction per column is the whole "piling" illusion.
        """
        cols = self._columns(key, shelf)
        return shelf.y - cols[self._col(shelf, x, len(cols))]

    def column_heights(self, shelf: Shelf, key: str) -> list:
        """Return a copy of the raw column heights for drawing.

        What: hands the overlay the unsmoothed heights.
        Why: a copy keeps painting from mutating simulation state while the
        overlay smooths its own curve for display.
        """
        return list(self._columns(key, shelf))

    def erode(self, shelf: Shelf, key: str, amount: float) -> list:
        """Drop support by amount px: shave columns, report spray points.

        What: lowers every 4th non-empty column and returns where snow broke
        loose as (x, y) points.
        Why: when the taskbar retracts, support falls away — shaving a few
        columns per frame turns the pile into tumbling spray instead of
        teleporting it down with the bar.
        """
        cols = self._columns(key, shelf)
        points = []
        for i in range(0, len(cols), 4):
            if cols[i] > 0:
                x = shelf.left + (i + 0.5) * config.PILE_COLUMN_WIDTH
                points.append((x, shelf.y - cols[i]))
                cols[i] = max(0.0, cols[i] - amount)
        return points

    def shed(self, shelf: Shelf, key: str, amount: float) -> list:
        """Shave every snowed column a bit; report break-loose points.

        What: lowers each non-empty column by amount and returns (x, y)
        points at the column tops that just lost snow.
        Why: a dragged window's drift must thin everywhere at once for
        the slide-off to read as one melting crest; erode() only
        touches every 4th column, which would leave peaks stranded
        forever on a shedding shelf.
        """
        cols = self._columns(key, shelf)
        points = []
        for i, h in enumerate(cols):
            if h > 0:
                x = shelf.left + (i + 0.5) * config.PILE_COLUMN_WIDTH
                points.append((x, shelf.y - h))
                cols[i] = max(0.0, h - amount)
        return points

    def shift(self, key: str, shelf: Shelf, dx_px: float) -> None:
        """Slide a pile horizontally with its dragged window.

        What: rotates columns by the dragged distance, filling the newly
        exposed side with zeros.
        Why: while a drift sheds, it rides the moving window — snow that
        has not left yet should stay on the ledge it landed on, streaming
        off the trailing edge instead of floating where the window used
        to be.
        """
        cols = self._columns(key, shelf)
        n = len(cols)
        k = int(round(dx_px / config.PILE_COLUMN_WIDTH))
        if k == 0:
            return
        if abs(k) >= n:
            cols[:] = [0.0] * n
        elif k > 0:
            cols[:] = [0.0] * k + cols[:n - k]
        else:
            cols[:] = cols[-k:] + [0.0] * (-k)

    def shake(self, key: str) -> None:
        """Drop all snow off one shelf (it slid away).

        What: forgets that shelf's columns entirely.
        Why: a dragged window dumps its load — the flakes become falling
        again in the engine, so the pile just forgets them.
        """
        self.heights.pop(key, None)

    def shake_all(self) -> None:
        """Drop all snow everywhere.

        What: clears every shelf height.
        Why: used when the machine wakes or shelves reset — a clean sweep
        beats tracking which window moved while we slept.
        """
        self.heights.clear()
