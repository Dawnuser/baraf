"""The 60fps loop that runs v1: fall, settle, slide-off, sweep.

What: owns every object (flakes, shelves, pile, tracker, cursor, overlay)
and advances them once per frame, pausing on fullscreen or sleep gaps.
Why: one tick function is the whole simulation order in reading order —
poll, slide, fall, sweep, settle, paint — so a beginner sees the game loop
plainly instead of chasing callbacks.
"""

import math
import random
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import config, desktop, flake as flake_mod, pile as pile_mod
from .ball import Balls
from .desktop import Shelf
from .overlay import Overlay
from .pile import Pile
from .slide import SlideTracker
from .sweep import Cursor, alt_down, lbutton_down, push


class Engine:
    """Simulation owner and frame stepper.

    What: holds flakes, pile, tracker, cursor, overlay, and the clock.
    Why: single ownership means the tick reads top to bottom with no hidden
    state elsewhere — the file you are reading IS the program flow.
    """

    def __init__(self, flake_count: int = config.FLAKE_COUNT) -> None:
        """Create the app, overlay, and first snowfall.

        What: builds QApplication + Overlay, spawns flakes across the screen
        width, and zeroes the clock.
        Why: flakes spawn scattered in y (not all above screen) so the very
        first second already looks like snowfall, not an empty sky filling
        in.
        """
        self.app = QApplication([])
        self.overlay = Overlay()
        self.vx, self.vy, self.vw, self.vh = desktop.virtual_screen()
        self.monitors = desktop.monitor_rects()
        if not self.monitors:
            self.monitors = [(self.vx, self.vy,
                              self.vx + self.vw, self.vy + self.vh)]
        self.flakes = []
        for i in range(flake_count):
            m = self.monitors[i % len(self.monitors)]
            f = flake_mod.new_flake(m[0], m[2], m[1])
            f.y = random.uniform(m[1], m[3])
            self.flakes.append(f)
        self.pile = Pile()
        self.tracker = SlideTracker()
        self.cursor = Cursor()
        self.shelves: list = []
        self.time_s = 0.0
        self.sim_time = 0.0  # Scaled clock driving sway, honors speed_mult.
        self._last_tick = time.perf_counter()
        self._since_fullscreen_check = 0.0
        self._paused = False
        self._manual_pause = False
        self.speed_mult = 1.0
        self.flake_count = flake_count
        # Per-key shed rates (px/second): a drift melting off a dragged
        # window erodes by this much every tick until it is gone.
        self._shedding: dict = {}
        self._prev_bottom_surface = {}
        # The ball interactions: rolling/resting balls and snowmen.
        self.balls = Balls()
        # Weather mode (light/heavy/blizzard) and its sideways wind.
        self.mode = config.DEFAULT_MODE
        self.wind = config.MODES[self.mode]["wind"]
        # Input poller the ball step reads — a plain function so the
        # self-test harness can substitute a scripted one.
        self._roll_held = lambda: alt_down() and lbutton_down()

    def _key(self, idx: int) -> str:
        """Return the stable pile key for a shelf.

        What: the shelf's role for floors, else its window handle,
        else its list index as a last resort.
        Why: the handle survives Z-order changes, monitor moves and
        reflows — a window keeps its drift when clicked, focused, or
        buried, exactly like the reference apps.
        """
        shelf = self.shelves[idx]
        return shelf.role or shelf.ident or f"win:{idx}"

    def _landing(self, f, prev_y: float) -> int | None:
        """Find the highest shelf this flake crossed into this frame, if any.

        What: scans shelves containing the flake's x for a surface crossed
        between last frame's y and this frame's y, returning the highest.
        Why: a crossing test lands flakes exactly on the surface instead of
        tunneling past it at high fall speeds — Snowhush checks the same
        from/to crossing per column.
        """
        best_idx = None
        best_y = None
        for idx, shelf in enumerate(self.shelves):
            if not (shelf.left <= f.x <= shelf.right):
                continue
            surface = self.pile.surface_y(shelf, self._key(idx), f.x)
            if prev_y <= surface <= f.y \
                    and (best_y is None or surface < best_y):
                best_y = surface
                best_idx = idx
        return best_idx

    def _outside(self, f) -> bool:
        """Check whether a flake is lost beyond the virtual screen.

        What: true when the flake is well past any edge (40px below, 200px
        on the sides — sweep pushes can throw flakes sideways).
        Why: lost flakes never land, so without this the storm slowly drains
        away every time the cursor sprays drift off a screen edge.
        """
        return (f.y > self.vy + self.vh + 40.0
                or f.x < self.vx - 200.0
                or f.x > self.vx + self.vw + 200.0)

    def _respawn(self, f) -> None:
        """Recycle one flake above the monitor that needs it most.

        What: counts airborne flakes per monitor, compares against each
        monitor's width share, and deals the flake to the biggest deficit;
        entering above the top edge by SPAWN_ABOVE_TOP.
        Why: fixed rotation ignores air-time — flakes over a cluttered
        primary land in seconds while flakes over a bare secondary fly
        for ages, so rotation drained the primary's falling snow.
        Feeding the deficit keeps falling density even per pixel on
        every screen, and above-screen entry means a flake can never
        start exactly on a shelf line — maximized window tops sit at
        y=0, and a flake born there used to "land" on frame one.
        """
        if len(self.monitors) == 1:
            m = self.monitors[0]
        else:
            counts = [0] * len(self.monitors)
            for fl in self.flakes:
                for i, mon in enumerate(self.monitors):
                    if mon[0] <= fl.x < mon[2]:
                        counts[i] += 1
                        break
            total = len(self.flakes) or 1
            widths = [mon[2] - mon[0] for mon in self.monitors]
            wsum = sum(widths) or 1
            best_i, best_gap = 0, None
            for i in range(len(self.monitors)):
                gap = widths[i] / wsum - counts[i] / total
                if best_gap is None or gap > best_gap:
                    best_i, best_gap = i, gap
            m = self.monitors[best_i]
        fresh = flake_mod.new_flake(m[0], m[2], m[1])
        f.x = fresh.x
        f.y = fresh.y - config.SPAWN_ABOVE_TOP
        f.pace = fresh.pace

    def _track_bottom(self) -> None:
        """Ride every floor's piled snow up; tumble it when support drops.

        What: compares each bottom shelf's snow-top against last frame — a
        rise rides free (same columns, higher shelf), a drop erodes columns
        into falling spray.
        Why: this is the auto-hide contract for EVERY monitor's floor —
        bar-up pushes snow up, bar-down crumbles it instead of
        teleporting the pile down with the bar. Keys are tracked per
        bottom ("bottom:0", "bottom:1", ...) so two monitors' floors
        never confuse each other's history.
        """
        bottoms = [i for i, s in enumerate(self.shelves)
                   if s.role.startswith("bottom")]
        if not bottoms:
            self._prev_bottom_surface = {}
            return
        for idx in bottoms:
            shelf = self.shelves[idx]
            key = self._key(idx)
            heights = self.pile.column_heights(shelf, key)
            surface = shelf.y - (max(heights) if heights else 0.0)
            prev = self._prev_bottom_surface.get(key)
            self._prev_bottom_surface[key] = surface
            if prev is None:
                continue
            drop = surface - prev
            if drop > 1.5:
                for (px, py) in self.pile.erode(shelf, key, drop + 2.0):
                    self.flakes.append(flake_mod.at(px, py))

    def _begin_shed(self, key: str, shelf, shed_time: float) -> None:
        """Start (or accelerate) a drift melting off a moving window.

        What: reads the drift's current peak and stores peak/shed_time
        as its erosion rate; an existing faster rate is never slowed
        down.
        Why: a fixed entry rate sheds the whole drift in exactly
        shed_time — snow streams off a dragged window over a natural
        interval instead of blinking away in a single frame, and a fast
        fling mid-drag only ever speeds the stream up.
        """
        heights = self.pile.column_heights(shelf, key)
        peak = max(heights) if heights else 0.0
        if peak <= 0.0:
            return
        rate = peak / shed_time
        if self._shedding.get(key, 0.0) < rate:
            self._shedding[key] = rate

    def _shed_step(self, dt: float) -> None:
        """Erode every shedding drift into tumbling flakes, one tick.

        What: shaves each shedding shelf's columns by rate*dt and sprays
        a bounded handful of loose flakes from where the snow broke.
        Why: eroding gradually is the whole smooth-slide-off illusion —
        the drift thins over a fraction of a second while a few flakes
        tumble off per tick, exactly like the reference videos; emitting
        one flake per shaved pixel would flood the screen, so emission
        is capped to a visible stream.
        """
        for key in list(self._shedding):
            idx = next((i for i, s in enumerate(self.shelves)
                        if self._key(i) == key), None)
            if idx is None:
                # The window closed or hid mid-shed — drop what is left.
                self.pile.shake(key)
                del self._shedding[key]
                continue
            shelf = self.shelves[idx]
            heights = self.pile.column_heights(shelf, key)
            peak = max(heights) if heights else 0.0
            if peak <= 0.5:
                self.pile.shake(key)
                del self._shedding[key]
                continue
            points = self.pile.shed(shelf, key, self._shedding[key] * dt)
            random.shuffle(points)
            for (px, _py) in points[:6]:
                # Born BELOW the shelf line: loose snow tumbles off the
                # ledge, it must not fall a few pixels and re-settle on
                # the same drift it came from (that loop grows piles).
                self.flakes.append(flake_mod.at(px, shelf.y + 2.0))

    def set_mode(self, name: str) -> None:
        """Switch the storm between the three reference versions.

        What: looks the mode up in config.MODES and applies its flake
        count, pace, and wind to the running engine.
        Why: the reference panel offers fixed weather versions, not a
        raw density dial — Light/Heavy/Blizzard each carry a tuned
        combination, and one click must land all of it at once.
        """
        mode = config.MODES.get(name)
        if mode is None:
            return
        self.mode = name
        self.set_intensity(mode["flakes"])
        self.set_speed(mode["speed"])
        self.wind = mode["wind"]

    def set_intensity(self, count: int) -> None:
        """Live-tune how many flakes make up the storm (control panel).

        What: sets the target flake count and trims any excess at once.
        Why: the deficit respawn fills a raised target within seconds
        and the per-tick cap keeps the list tight, so the slider feels
        instant in both directions.
        """
        self.flake_count = max(20, int(count))
        if len(self.flakes) > self.flake_count:
            self.flakes = self.flakes[: self.flake_count]

    def set_speed(self, mult: float) -> None:
        """Live-tune the storm's pace; 1.0 is the tuned default.

        What: scales the time flakes experience each tick (fall + sway).
        Why: one multiplier moves every flake's world speed without
        re-deriving per-flake paces, and the scaled sim clock keeps the
        sway phase continuous when the slider moves.
        """
        self.speed_mult = max(0.25, min(3.0, float(mult)))

    def set_paused(self, flag: bool) -> None:
        """Manual pause from the tray/panel, on top of fullscreen pause.

        What: flags the tick to freeze the whole storm.
        Why: users expect an off switch that survives the periodic
        fullscreen re-check — the two flags add up, neither overwrites
        the other.
        """
        self._manual_pause = flag

    def clear_snow(self) -> None:
        """Wipe every settled drift (panel/tray 'Clear snow').

        What: forgets all column heights and cancels any shedding.
        Why: one click resets the accumulation without touching the
        falling storm, matching the reference menu's Clear.
        """
        self.pile.shake_all()
        self._shedding.clear()

    def _brush_step(self, dt: float) -> None:
        """Plow fast no-click swipes through settled drifts.

        What: when the cursor moves faster than BRUSH_SPEED_MIN, every
        drift band it crosses loses column height around the cursor at
        BRUSH_RATE scaled by speed — and the eroded snow is PUSHED
        into the columns just ahead of the sweep, spilling over the
        ledge edge as tumbling flakes when it reaches the end.
        Why: the reference demos show brushing as MOVING snow — the
        blade piles it ahead and it pours off the edge. Deleting the
        height in place read as "it just disappears", which the user
        rejected; conserving the mass is what makes it feel like
        snow being pushed by a hand.
        """
        speed = (self.cursor.vx ** 2 + self.cursor.vy ** 2) ** 0.5
        if speed < config.BRUSH_SPEED_MIN:
            return
        factor = min(speed / 1000.0, 2.0)
        # Sweep direction: sign of horizontal travel (default right).
        dirx = 1 if self.cursor.vx >= 0 else -1
        for shelf in self.shelves:
            if abs(self.cursor.y - shelf.y) > 40.0:
                continue
            key = shelf.role or shelf.ident
            if not key:
                continue
            cols = self.pile.heights.get(key)
            if not cols:
                continue
            cw = config.PILE_COLUMN_WIDTH
            i0 = max(0, int((self.cursor.x - config.BRUSH_RADIUS
                             - shelf.left) / cw))
            i1 = min(len(cols) - 1,
                     int((self.cursor.x + config.BRUSH_RADIUS
                          - shelf.left) / cw))
            take = config.BRUSH_RATE * factor * dt
            pushed = 0.0
            for i in range(i0, i1 + 1):
                if cols[i] > 0.0:
                    got = min(cols[i], take)
                    cols[i] = max(0.0, cols[i] - take)
                    pushed += got
            if pushed <= 0.0:
                continue
            # Deposit the pushed snow AHEAD of the sweep — two brush
            # radii out, past the cell being measured/cleaned, so the
            # mound forms visibly in front of the wipe instead of
            # riding inside it. A capped column passes its leftover
            # further out; only when the whole span is full does the
            # remainder pour off the ledge edge as flakes — mass is
            # never silently destroyed.
            head = int((self.cursor.x
                        + dirx * config.BRUSH_RADIUS * 2
                        - shelf.left) / cw)
            cap = (pile_mod.PILE_CAP_FLOOR if shelf.role
                   else pile_mod.PILE_CAP_WINDOW)
            left = pushed
            i = head
            while left > 0.01 and 0 <= i < len(cols):
                room = max(0.0, cap - cols[i])
                give = min(room, left)
                cols[i] += give
                left -= give
                i += dirx
            if left > 0.01:
                edge_x = shelf.right if dirx > 0 else shelf.left
                for _ in range(max(1, int(left / 2.0))):
                    self.flakes.append(
                        flake_mod.at(edge_x, shelf.y + 2.0))

    def _ball_step(self) -> None:
        """Run the Alt+drag snowball gesture for one frame.

        What: while the roll modifier is held, a ball exists and eats
        drift height under its footprint as it travels; on release it
        rests on the nearest ledge, merging into a snowman when dropped
        on another ball.
        Why: this is the reference signature move — drag through a
        drift, the ball grows; three stacked balls finish a snowman.
        Absorbing per distance rolled (not per time) keeps growth tied
        to the path actually taken, exactly like rolling real snow.
        """
        held = self._roll_held()
        if held and self.balls.rolling is None:
            self.balls.start(self.cursor.x, self.cursor.y)
        if not held and self.balls.rolling is not None:
            shelf = self._surface_under(self.balls.rolling)
            shelf_y = shelf.y if shelf is not None else None
            r = self.balls.rolling.r
            drop_x = self.balls.rolling.x
            if shelf is not None:
                # Rest INSIDE the ledge: a ball hanging half off a
                # window edge reads as broken — clamp it into the span.
                drop_x = min(max(drop_x, shelf.left + r * 0.4),
                             shelf.right - r * 0.4)
            self.balls.release(drop_x,
                               self.balls.rolling.y, shelf_y)
        if self.balls.rolling is None:
            return
        ball = self.balls.rolling
        x_from = ball.x
        # Eat the whole swept path this frame, not just the columns
        # under the center — a cursor tick is 10-20px of travel and a
        # teleport-sampled footprint hops straight over thin snow.
        # A ball riding a window ledge stays ON that ledge: clamp the
        # roll to the shelf span so it never wanders past the window's
        # edges into thin air (the reference balls track surfaces).
        ride = self._surface_under(ball)
        roll_x = self.cursor.x
        if ride is not None:
            roll_x = min(max(roll_x, ride.left + ball.r * 0.5),
                        ride.right - ball.r * 0.5)
        # Interpolate along the path instead of teleporting to the
        # cursor once per frame: several small substeps make the roll
        # read as one continuous motion and keep absorption even when
        # the cursor jumps (the reference engine interpolates too).
        dx_total = roll_x - x_from
        dist = abs(dx_total)
        steps = max(1, min(6, int(dist / 6.0) + 1))
        for k in range(1, steps + 1):
            sx = x_from + dx_total * (k / steps)
            absorbed = self._ball_absorb(
                ball, ball.x if k > 1 else x_from, sx)
            self.balls.roll_to(sx, self.cursor.y, absorbed)

    def _surface_under(self, ball):
        """Find the ledge a released or rolling ball belongs to.

        What: prefers the highest shelf whose span contains the ball
        and whose line sits within a touching band of it; if nothing
        is near, the highest surface below becomes the floor. Returns
        the Shelf itself (span included) or None.
        Why: a ball dropped on a window's drift band must rest on
        THAT window's top — requiring the ledge to be strictly below
        the cursor made every title-bar drop fall through to the
        screen floor instead. The full shelf (not just its y) also
        powers the edge clamps that keep balls inside the ledge.
        """
        near = None
        below = None
        for shelf in self.shelves:
            if not (shelf.left <= ball.x <= shelf.right):
                continue
            if abs(shelf.y - ball.y) <= 40.0:
                if near is None or shelf.y < near.y:
                    near = shelf
            elif shelf.y >= ball.y:
                if below is None or shelf.y < below.y:
                    below = shelf
        return near if near is not None else below

    def _ball_absorb(self, ball, x_from: float, x_to: float) -> float:
        """Eat drift height along the ball's swept path, return the meal.

        What: for every shelf band the ball overlaps, subtract height
        from all columns between its previous and current position
        (padded by its radius), proportional to speed, and return the
        total taken.
        Why: rolling gathers — the drift visibly flattens where the
        ball passed and the ball grows by the same measure; sampling
        only the columns under the center would let a fast roll hop
        clean over thin snow without picking anything up.
        """
        total = 0.0
        # Rolling gathers only while MOVING — a held-but-still ball
        # must not keep drinking the drift under it.
        speed = (self.cursor.vx ** 2 + self.cursor.vy ** 2) ** 0.5
        speed_factor = min(1.0, speed / 300.0)
        if speed_factor <= 0.0:
            return 0.0
        lo = min(x_from, x_to) - ball.r
        hi = max(x_from, x_to) + ball.r
        for shelf in self.shelves:
            if abs(ball.y - shelf.y) > ball.r + 10.0:
                continue
            key = shelf.role or shelf.ident
            if not key:
                continue
            cols = self.pile.heights.get(key)
            if not cols:
                continue
            cw = config.PILE_COLUMN_WIDTH
            i0 = max(0, int((lo - shelf.left) / cw))
            i1 = min(len(cols) - 1, int((hi - shelf.left) / cw))
            for i in range(i0, i1 + 1):
                if cols[i] > 0.0:
                    take = min(cols[i],
                                config.BALL_ABSORB * ball.r * speed_factor)
                    cols[i] -= take
                    total += take
        return total

    def _tick(self) -> None:
        """Advance the whole world one frame.

        What: polls shelves, shakes slid ones loose, steps flakes (fall +
        sweep), settles landings, and repaints — or pauses on fullscreen
        and resets on sleep gaps.
        Why: this order matters: slide-off must clear piles BEFORE landing
        checks, or shaken snow would re-settle the same frame it slid.
        """
        now = time.perf_counter()
        dt = min(now - self._last_tick, 0.1)
        self._last_tick = now
        if dt > 1.0:
            self.pile.shake_all()
        self.time_s += dt

        self._since_fullscreen_check += dt
        if self._since_fullscreen_check >= config.FULLSCREEN_CHECK_EVERY_S:
            self._since_fullscreen_check = 0.0
            self._paused = desktop.is_fullscreen()
            monitors = desktop.monitor_rects()
            if monitors:
                self.monitors = monitors
        if self._paused or self._manual_pause:
            return

        self.shelves = desktop.get_shelves()
        fast, moved = self.tracker.update(self.shelves, dt)
        for idx in fast:
            if idx >= len(self.shelves):
                continue
            shelf = self.shelves[idx]
            if shelf.role.startswith("bottom"):
                continue
            self._begin_shed(self._key(idx), shelf, config.SHED_TIME_FAST)
            for _ in range(5):
                loose = flake_mod.new_flake(shelf.left, shelf.right, shelf.y)
                # Born below the shelf line so spray tumbles off instead
                # of re-settling on the drift it just left.
                loose.y = shelf.y + 2.0
                self.flakes.append(loose)
        for idx, dx in moved:
            if idx >= len(self.shelves):
                continue
            shelf = self.shelves[idx]
            if shelf.role.startswith("bottom"):
                continue
            key = self._key(idx)
            # Slow move: the drift simply rides its window. No shed is
            # started here — only a fast fling sheds (and if one is
            # already shedding from a fast segment, it keeps its rate).
            self.pile.shift(key, shelf, dx)
        self._shed_step(dt)

        self._track_bottom()
        self.cursor.update(dt)
        self._brush_step(dt)
        self._ball_step()
        self.sim_time += dt * self.speed_mult
        for f in self.flakes:
            prev_y = f.y
            flake_mod.update(f, dt * self.speed_mult, self.sim_time)
            if self.wind:
                # Gusty sideways push, phased per flake by its height so
                # the storm sheets and ripples instead of moving as one
                # rigid wall — the blizzard look from the references.
                gust = self.wind * (0.55 + 0.45 * math.sin(
                    self.sim_time * 0.9 + f.y * 0.012))
                f.x += gust * dt
            push(f, self.cursor, dt)
            if self._outside(f):
                self._respawn(f)
                continue
            landing = self._landing(f, prev_y)
            if landing is not None:
                self.pile.settle(self._key(landing), self.shelves[landing],
                                 f.x)
                self._respawn(f)
        # Top up toward the target: the intensity slider raises the
        # storm size live, and respawns recycle flakes one-for-one
        # instead of adding, so growth must happen here. A few per tick
        # fills the slider's request in about a second without a burst.
        if len(self.flakes) < self.flake_count:
            need = min(self.flake_count - len(self.flakes), 8)
            for _ in range(need):
                m = self.monitors[
                    random.randrange(len(self.monitors))]
                fresh = flake_mod.new_flake(m[0], m[2], m[1])
                # Enter scattered across the sky, not from the top
                # edge — raising intensity must thicken the whole
                # storm at once, never pour a wave from the border.
                fresh.y = random.uniform(m[1], m[3])
                self.flakes.append(fresh)
        # Cap the list: slide-offs spawn extra loose flakes, so trim back to
        # the base count plus headroom instead of growing forever.
        self.flakes = self.flakes[: self.flake_count + 200]
        self.overlay.set_state(self.flakes, self.pile, self.shelves,
                               self.balls, self.wind)
        self.overlay.update()

    def run(self) -> int:
        """Start the frame timer and enter the Qt event loop.

        What: fires _tick every 1000/FPS ms and hands control to Qt.
        Why: QTimer drives the loop inside the GUI thread — no threads, no
        locks, no race between simulation and painting for v1 to explain.
        """
        timer = QTimer()
        timer.timeout.connect(self._tick)
        timer.start(int(1000 / config.FPS))
        self._tick()
        return self.app.exec()
