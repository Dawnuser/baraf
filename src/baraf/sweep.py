"""Cursor sweep: the pointer parts the drift.

What: tracks the cursor position and velocity, and pushes nearby flakes.
Why: pushing flakes inside SWEEP_RADIUS aside is what makes snow feel
touchable — the cursor "sprays" drift instead of flakes falling through it.
"""

import win32api
import win32con

from . import config
from .desktop import system_scale
from .flake import Flake


def lbutton_down() -> bool:
    """Report whether the physical left mouse button is held.

    What: polls the global asynchronous key state of VK_LBUTTON.
    Why: the overlay is click-through by design, so the only way to
    learn about clicks is to read them from Windows without receiving
    them — snowball rolling needs to know the button is down.
    """
    return bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000)


def alt_down() -> bool:
    """Report whether Alt is held.

    What: polls the global asynchronous key state of VK_MENU.
    Why: Alt is baraf's roll modifier, matching the reference apps'
    Option-key gesture — plain clicks must stay pass-through, so the
    ball gesture borrows a key that never moves windows.
    """
    return bool(win32api.GetAsyncKeyState(win32con.VK_MENU) & 0x8000)


class Cursor:
    """Live cursor state.

    What: current position, previous position, and velocity in px/second.
    Why: push strength follows cursor speed — a slow hover nudges, a fast
    swipe sprays — so velocity is tracked, not just position.
    """

    def __init__(self) -> None:
        """Start parked off-screen with zero velocity.

        What: zeroes position history.
        Why: avoids a first-frame phantom push from (0, 0) before the real
        cursor is ever polled.
        """
        self.x: float = -1000.0
        self.y: float = -1000.0
        self.vx: float = 0.0
        self.vy: float = 0.0

    def update(self, dt: float) -> None:
        """Poll the cursor and refresh velocity.

        What: reads GetCursorPos and divides the jump by dt.
        Why: polling once per frame in one place keeps every push using the
        same fresh velocity instead of each flake querying Windows itself.
        The first poll snaps without velocity so startup never flings
        nearby flakes from the parked (-1000, -1000) position.
        """
        x, y = win32api.GetCursorPos()
        s = system_scale()
        x, y = x / s, y / s
        if self.x <= -1000.0:
            self.x, self.y = float(x), float(y)
            self.vx = self.vy = 0.0
            return
        if dt > 0:
            self.vx = (x - self.x) / dt
            self.vy = (y - self.y) / dt
        self.x = float(x)
        self.y = float(y)


def push(flake: Flake, cursor: Cursor, dt: float) -> None:
    """Shove one flake away from the cursor when inside the radius.

    What: applies a radial push scaled by closeness, plus a share of cursor
    velocity, both scaled by dt.
    Why: radial push parts the drift around the pointer while velocity
    inheritance throws spray behind a fast swipe — together they feel like
    brushing real snow aside.
    """
    dx = flake.x - cursor.x
    dy = flake.y - cursor.y
    dist_sq = dx * dx + dy * dy
    radius = config.SWEEP_RADIUS
    if dist_sq >= radius * radius or dist_sq == 0:
        return
    dist = dist_sq ** 0.5
    closeness = 1.0 - dist / radius
    flake.x += (dx / dist * config.SWEEP_FORCE * closeness
                + cursor.vx * 0.20 * closeness) * dt
    flake.y += (dy / dist * config.SWEEP_FORCE * closeness
                + cursor.vy * 0.20 * closeness) * dt
