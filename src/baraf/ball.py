"""Rolling snowballs and the snowmen they stack into.

What: one rolling ball at a time (Alt+drag on snow), resting balls that
stay where they land, and snowmen built by stacking balls.
Why: this is the reference apps' signature interaction — the user drags
through a drift, the ball gathers snow and grows, and three stacked
balls finish as a decorated snowman. Keeping the model here (no
drawing, no input) means the engine moves balls and the overlay just
paints whatever this file holds.
"""

from dataclasses import dataclass, field

from . import config


@dataclass
class Ball:
    """One snowball: where it is, how big, whether it is held.

    What: center position, radius, and a resting flag.
    Why: a ball only has three facts the rest of the app needs — where
    to draw it, how big to draw it, and whether it is still being
    rolled or has been set down.
    """

    x: float
    y: float
    r: float = config.BALL_MIN_R
    resting: bool = False


@dataclass
class Snowman:
    """A finished snowman: stacked ball radii around a base point.

    What: base center (x on the ledge, y at the shelf line) plus the
    radii of each tier, bottom first.
    Why: stacking merges balls instead of juggling three objects —
    radii in a list draws the whole figure in one loop, and the tier
    count decides when the face appears.
    """

    x: float
    y: float
    tiers: list = field(default_factory=list)


def _tier_radius(raw: float, below: float) -> float:
    """Fit an incoming ball's radius into a snowman-proportioned tier.

    What: clamps the raw radius between 55% and 85% of the tier below
    (never under BALL_MIN_R).
    Why: a snowball rolled fat next to a small base would otherwise
    swallow the ball beneath it — concentric tiers with wild size
    ratios render as one blob, not three balls. Reference snowmen
    keep each tier a similar, gently shrinking sphere.
    """
    lo = max(config.BALL_MIN_R, below * 0.55)
    hi = max(lo, below * 0.85)
    return min(max(raw, lo), hi)


class Balls:
    """Everything the engine needs to run the ball interactions.

    What: the currently-rolling ball (or None), the resting balls, and
    the finished snowmen.
    Why: one owner keeps the state machine obvious — Alt goes down, a
    ball starts; the cursor moves, it rolls and gathers; Alt comes up,
    it rests (or stacks); three tiers, a snowman.
    """

    def __init__(self) -> None:
        """Start with no snow objects at all.

        What: empty rolling slot, resting list, and snowman list.
        Why: a fresh run has no snow to roll yet — balls are born from
        the user's first Alt-press on snow, never pre-seeded.
        """
        self.rolling: Ball | None = None
        self.resting: list = []
        self.snowmen: list = []

    def start(self, x: float, y: float) -> Ball:
        """Begin rolling a fresh ball at the cursor.

        What: creates a minimum-radius ball centered on the press.
        Why: every reference ball starts tiny and grows purely from
        the snow it rolls over — growth must come from absorption, not
        from a spawn size, or gathering stops feeling physical.
        """
        self.rolling = Ball(x=x, y=y, r=config.BALL_MIN_R)
        return self.rolling

    def roll_to(self, x: float, y: float, absorbed: float) -> None:
        """Move the rolling ball and grow it by absorbed drift height.

        What: centers the ball on the cursor and adds absorbed pixels
        of radius, capped at BALL_MAX_R.
        Why: the ball follows the hand exactly (drag feel) while its
        size tracks how much drift it has eaten — the cap keeps one
        greedy ball from becoming a boulder.
        """
        if self.rolling is None:
            return
        self.rolling.x = x
        self.rolling.y = y
        # Growth share: thin window ridges carry less snow than the
        # taskbar cap, so a rolled ball converts more of what it eats
        # into radius to stay visibly rewarding on any surface.
        self.rolling.r = min(self.rolling.r + absorbed * 0.22,
                             config.BALL_MAX_R)

    def release(self, x: float, y: float, shelf_y: float | None) -> None:
        """Set the rolling ball down — rest it, or stack it on another.

        What: clears the rolling slot; if the ball overlaps a resting
        ball it merges into that spot's stack (creating or growing a
        Snowman), otherwise it rests anchored to shelf_y. Stack merges
        are generous (a full ball-width of tolerance) and every tier
        keeps at least BALL_MIN_R so no snowman ever grows a crumb
        head.
        Why: dropping a ball onto a ball is how the reference apps
        stack tiers — the user should never have to pixel-aim, and a
        finished snowman must read as three real balls.
        """
        ball = self.rolling
        if ball is None:
            return
        self.rolling = None
        ball.r = max(ball.r, config.BALL_MIN_R)
        anchor = shelf_y if shelf_y is not None else y
        for man in self.snowmen:
            reach = ball.r + max(man.tiers[-1], config.BALL_MIN_R) + 8.0
            if abs(ball.x - man.x) < reach:
                if len(man.tiers) < config.SNOWMAN_TIERS:
                    man.tiers.append(_tier_radius(
                        ball.r, man.tiers[-1]))
                return
        for other in self.resting:
            if abs(ball.x - other.x) < ball.r + other.r + 8.0:
                base = max(other.r, config.BALL_MIN_R)
                self.snowmen.append(Snowman(
                    x=other.x, y=anchor,
                    tiers=[base, _tier_radius(ball.r, base)]))
                self.resting.remove(other)
                return
        ball.resting = True
        ball.x = x
        ball.y = anchor - ball.r
        self.resting.append(ball)

    def drawables(self) -> tuple:
        """Hand the overlay everything paintable, in one call.

        What: (rolling ball or None, resting balls, snowmen).
        Why: the overlay should never dig into three separate slots —
        one call keeps drawing and state in lockstep.
        """
        return self.rolling, self.resting, self.snowmen
