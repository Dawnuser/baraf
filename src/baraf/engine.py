"""The 60fps loop that runs v1: fall, settle, slide-off, sweep.

What: owns every object (flakes, shelves, pile, tracker, cursor, overlay)
and advances them once per frame, pausing on fullscreen or sleep gaps.
Why: one tick function is the whole simulation order in reading order —
poll, slide, fall, sweep, settle, paint — so a beginner sees the game loop
plainly instead of chasing callbacks.
"""

import random
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import config, desktop, flake as flake_mod
from .desktop import Shelf
from .overlay import Overlay
from .pile import Pile
from .slide import SlideTracker
from .sweep import Cursor, push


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
        self._spawn_i = 0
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
        self._last_tick = time.perf_counter()
        self._since_fullscreen_check = 0.0
        self._paused = False
        self.flake_count = flake_count
        self._prev_bottom_surface = None

    def _key(self, idx: int) -> str:
        """Return the pile key for a shelf: its role, or its window index.

        What: stable identity for the pile map.
        Why: the base shelf keeps role 'bottom' through taskbar slides, so
        its snow survives; plain windows fall back to index.
        """
        role = self.shelves[idx].role
        return role if role else f"win:{idx}"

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
        """Recycle one flake above the next monitor, round-robin.

        What: deals the flake to monitors in rotation, giving it that
        monitor's span and fresh pace.
        Why: round-robin guarantees every screen is always fed from the top,
        so no monitor can drain to blank no matter where flakes land.
        """
        m = self.monitors[self._spawn_i % len(self.monitors)]
        self._spawn_i += 1
        fresh = flake_mod.new_flake(m[0], m[2], m[1])
        f.x, f.y, f.pace = fresh.x, fresh.y, fresh.pace

    def _track_bottom(self) -> None:
        """Ride piled snow up with the taskbar; tumble it when support drops.

        What: compares the base shelf's snow-top against last frame — a rise
        rides free (same columns, higher shelf), a drop erodes columns into
        falling spray.
        Why: this is the auto-hide contract — bar-up pushes snow up, bar-down
        crumbles it instead of teleporting the pile down with the bar.
        """
        idx = next((i for i, s in enumerate(self.shelves)
                    if s.role == "bottom"), None)
        if idx is None:
            self._prev_bottom_surface = None
            return
        shelf = self.shelves[idx]
        key = self._key(idx)
        heights = self.pile.column_heights(shelf, key)
        surface = shelf.y - (max(heights) if heights else 0.0)
        prev = self._prev_bottom_surface
        self._prev_bottom_surface = surface
        if prev is None:
            return
        drop = surface - prev
        if drop > 1.5:
            for (px, py) in self.pile.erode(shelf, key, drop + 2.0):
                self.flakes.append(flake_mod.at(px, py))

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
        if self._paused:
            return

        self.shelves = desktop.get_shelves()
        fast, slow = self.tracker.update(self.shelves, dt)
        for idx in fast:
            if idx >= len(self.shelves):
                continue
            if self.shelves[idx].role == "bottom":
                continue
            self.pile.shake(self._key(idx))
            shelf = self.shelves[idx]
            for _ in range(5):
                loose = flake_mod.new_flake(shelf.left, shelf.right, shelf.y)
                loose.y = shelf.y - 2.0
                self.flakes.append(loose)
        for idx, dx in slow.items():
            if idx >= len(self.shelves):
                continue
            if self.shelves[idx].role == "bottom":
                continue
            self.pile.shift(self._key(idx), self.shelves[idx], dx)

        self._track_bottom()
        self.cursor.update(dt)
        for f in self.flakes:
            prev_y = f.y
            flake_mod.update(f, dt, self.time_s)
            push(f, self.cursor, dt)
            if self._outside(f):
                self._respawn(f)
                continue
            landing = self._landing(f, prev_y)
            if landing is not None:
                self.pile.settle(self._key(landing), self.shelves[landing],
                                 f.x)
                self._respawn(f)
        # Cap the list: slide-offs spawn extra loose flakes, so trim back to
        # the base count plus headroom instead of growing forever.
        self.flakes = self.flakes[: self.flake_count + 200]
        self.overlay.set_state(self.flakes, self.pile, self.shelves)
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
