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
        self._balls = None
        # Display-side smoothed drift heights, per shelf key: painting
        # eases toward the engine's true heights instead of snapping.
        self._disp: dict = {}

    def set_state(self, flakes: list, pile, shelves: list, balls) -> None:
        """Point the overlay at the engine's live state.

        What: stores references (not copies) to flakes, pile, shelves,
        and the balls model.
        Why: references mean zero per-frame copying — paintEvent always
        sees this tick's positions for free, and balls ride along in
        the same single call so drawing stays in lockstep with state.
        """
        self._flakes = flakes
        self._pile = pile
        self._shelves = shelves
        self._balls = balls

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
                # Ease the painted crest toward the true height each
                # frame instead of snapping by a whole flake — growth
                # and clearing both read as smooth snow, never pops.
                disp = self._disp.get(key)
                if disp is None or len(disp) != len(heights):
                    disp = list(heights)
                    self._disp[key] = disp
                else:
                    for i, h in enumerate(heights):
                        gap = h - disp[i]
                        if abs(gap) > 0.02:
                            disp[i] += gap * 0.35
                        else:
                            disp[i] = h
                if not disp or max(disp) <= 0.05:
                    continue
                cw = config.PILE_COLUMN_WIDTH
                n = len(disp)
                smooth = [(disp[max(i - 1, 0)] + h
                           + disp[min(i + 1, n - 1)]) / 3.0
                          for i, h in enumerate(disp)]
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
        # Balls and snowmen sit on top of everything — they are the
        # only snow objects with real edges, so crisp circles read as
        # solid next to the soft dust.
        if self._balls is not None:
            rolling, resting, snowmen = self._balls.drawables()
            body = QColor(255, 255, 255, 240)
            rim = QColor(190, 205, 225, 90)
            for ball in resting:
                self._draw_ball(painter, ball.x, ball.y, ball.r,
                                body, rim)
            if rolling is not None:
                self._draw_ball(painter, rolling.x, rolling.y,
                                rolling.r, body, rim)
            for man in snowmen:
                self._draw_snowman(painter, man, body, rim)

    def _draw_ball(self, painter, x: float, y: float, r: float,
                   body: QColor, rim: QColor) -> None:
        """Paint one snowball: filled circle with a soft lower rim.

        What: a body circle plus a faint arc along the underside.
        Why: the rim shades the ball so it reads as a rounded object
        lying on snow rather than a flat white sticker.
        """
        painter.setBrush(body)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(int(x - r), int(y - r), int(r * 2), int(r * 2))
        painter.setPen(rim)
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(int(x - r * 0.7), int(y + r * 0.1),
                        int(r * 1.4), int(r * 0.9), 20 * 16, 140 * 16)

    def _draw_snowman(self, painter, man, body: QColor,
                      rim: QColor) -> None:
        """Paint a finished snowman: stacked tiers plus a simple face.

        What: circles bottom-up from the base line, eyes and a nose on
        the top tier once all three tiers exist.
        Why: the face marks the finished build exactly like the
        references — the moment the third ball lands, it stops being
        balls and becomes a little character standing on the ledge.
        """
        painter.setBrush(body)
        painter.setPen(Qt.NoPen)
        cy = man.y
        centers = []
        for r in man.tiers:
            cy -= r
            painter.drawEllipse(int(man.x - r), int(cy - r),
                                int(r * 2), int(r * 2))
            centers.append((man.x, cy, r))
            cy -= r * 0.55  # tiers sink into each other, not stacked dry
        if len(centers) >= config.SNOWMAN_TIERS and centers:
            top_x, top_y, top_r = centers[-1]
            painter.setBrush(QColor(28, 32, 40))
            eye = max(2.0, top_r * 0.16)
            for side in (-1, 1):
                painter.drawEllipse(
                    int(top_x + side * top_r * 0.35 - eye / 2),
                    int(top_y - top_r * 0.25 - eye / 2),
                    int(eye), int(eye))
            nose = QPolygonF([
                QPointF(top_x, top_y - top_r * 0.05),
                QPointF(top_x + top_r * 0.55, top_y + top_r * 0.02),
                QPointF(top_x, top_y + top_r * 0.18)])
            painter.setBrush(QColor(235, 140, 60))
            painter.drawPolygon(nose)
