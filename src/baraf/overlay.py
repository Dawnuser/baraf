"""Fullscreen click-through window that paints the snow.

What: a frameless, topmost, translucent Qt window covering every pixel,
with the Win32 WS_EX_TRANSPARENT style so clicks fall through to the apps
below, plus the paint routine for flakes and piles.
Why: the overlay must be visible yet untouchable — Qt makes it borderless
and see-through, Windows makes it click-through, paintEvent draws the snow.
"""

import win32con
import win32gui
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPolygonF
from PySide6.QtWidgets import QWidget

from . import config, desktop

# WS_EX_NOREDIRECTIONBITMAP (0x00200000) skips the redirect surface, cutting
# per-frame lag. Some pywin32 builds lack it in win32con, so resolve it here
# with the SDK value as fallback instead of trusting the binding.
_WS_EX_NOREDIRECTIONBITMAP = getattr(
    win32con, "WS_EX_NOREDIRECTIONBITMAP", 0x00200000)


class Overlay(QWidget):
    """The snow canvas.

    What: holds references to the live flakes, pile, and shelves, and
    repaints them every frame.
    Why: drawing lives here while simulation lives in the engine — the
    overlay never decides where snow goes, it only shows the current state.
    """

    def __init__(self) -> None:
        """Build the borderless, click-through, always-on-top window.

        What: sets Qt flags/attributes, applies the Win32 transparent style,
        and goes fullscreen.
        Why: each flag removes one way the window could annoy — no frame, no
        taskbar button, no focus steal, no click eating — so baraf feels
        like weather, not an app.
        """
        super().__init__()
        self.setWindowTitle("baraf")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        vx, vy, vw, vh = desktop.virtual_screen()
        self.setGeometry(vx, vy, vw, vh)
        self.show()
        hwnd = int(self.winId())
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(
            hwnd,
            win32con.GWL_EXSTYLE,
            style
            | win32con.WS_EX_LAYERED
            | win32con.WS_EX_TRANSPARENT
            | win32con.WS_EX_NOACTIVATE
            | win32con.WS_EX_TOOLWINDOW
            | _WS_EX_NOREDIRECTIONBITMAP,
        )
        self._flakes = []
        self._pile = None
        self._shelves = []

    def set_state(self, flakes: list, pile, shelves: list) -> None:
        """Point the overlay at the engine's live state.

        What: stores references (not copies) to flakes, pile, and shelves.
        Why: references mean zero per-frame copying — paintEvent always sees
        this tick's positions for free.
        """
        self._flakes = flakes
        self._pile = pile
        self._shelves = shelves

    def paintEvent(self, _event) -> None:
        """Draw piles then flakes.

        What: smoothed white drifts with edge overhang, soft dots for flakes.
        Why: piles first so falling flakes draw over settled snow — depth
        order is what sells the illusion that snow lands *onto* the pile.
        Overhang matches the references: real drifts bulge past the ledge
        and droop instead of ending in a vertical cut.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._pile is not None:
            snow = QColor(255, 255, 255, 220)
            painter.setBrush(snow)
            painter.setPen(Qt.NoPen)
            for idx, shelf in enumerate(self._shelves):
                # Same key the engine settles under (role, else win:index)
                # — a mismatch here means piles exist but never draw.
                key = shelf.role if shelf.role else "win:%d" % idx
                heights = self._pile.column_heights(shelf, key)
                if not heights or max(heights) <= 0:
                    continue
                cw = config.PILE_COLUMN_WIDTH
                n = len(heights)
                smooth = [(heights[max(i - 1, 0)] + h
                           + heights[min(i + 1, n - 1)]) / 3.0
                          for i, h in enumerate(heights)]
                poly = QPolygonF()
                over = config.PILE_OVERHANG_PX
                poly.append(QPointF(shelf.left - over,
                                    shelf.y - smooth[0] * 0.5))
                for i, h in enumerate(smooth):
                    poly.append(QPointF(shelf.left + i * cw, shelf.y - h))
                poly.append(QPointF(shelf.right + over,
                                    shelf.y - smooth[-1] * 0.5))
                poly.append(QPointF(shelf.right, shelf.y))
                poly.append(QPointF(shelf.left, shelf.y))
                painter.drawPolygon(poly)
        dot = QColor(255, 255, 255, 200)
        painter.setBrush(dot)
        for flake in self._flakes:
            r = flake.size / 2.0
            painter.drawEllipse(int(flake.x - r), int(flake.y - r),
                                int(flake.size), int(flake.size))
