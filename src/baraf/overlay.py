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
from PySide6.QtGui import (QColor, QPainter, QPainterPath, QPolygonF,
                           QRadialGradient)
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
        self._wind = 0.0
        # Display-side smoothed drift heights, per shelf key: painting
        # eases toward the engine's true heights instead of snapping.
        self._disp: dict = {}

    def set_state(self, flakes: list, pile, shelves: list, balls,
                  wind: float = 0.0) -> None:
        """Point the overlay at the engine's live state.

        What: stores references (not copies) to flakes, pile, shelves,
        the balls model, and the current wind strength.
        Why: references mean zero per-frame copying — paintEvent always
        sees this tick's positions for free, balls and wind ride along
        in the same single call so drawing stays in lockstep with
        state.
        """
        self._flakes = flakes
        self._pile = pile
        self._shelves = shelves
        self._balls = balls
        self._wind = wind

    def paintEvent(self, _event) -> None:
        """Draw piles then flakes.

        What: smoothed white drifts with edge overhang, soft dots for
        flakes (or wind-streaks in blizzard), and the snow objects.
        Why: piles first so falling flakes draw over settled snow — depth
        order is what sells the illusion that snow lands *onto* the
        pile. Antialiasing stays on for the big curved shapes (drifts,
        balls, snowmen) and off for 3-pixel flake dots, where it only
        costs time and reads no differently.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._pile is not None:
            snow = QColor(255, 255, 255, 220)
            painter.setBrush(snow)
            painter.setPen(Qt.NoPen)
            for idx, shelf in enumerate(self._shelves):
                # Same key the engine settles under (role, else the
                # stable window handle) — a mismatch here means piles
                # exist but never draw.
                key = shelf.role or shelf.ident or "win:%d" % idx
                heights = self._pile.column_heights(shelf, key)
                # Ease the painted crest toward the true height each
                # frame — growth swells slowly (organic rise, ~2s) while
                # shrinking follows quickly so sheds and clears feel
                # responsive. No landing ever pops.
                disp = self._disp.get(key)
                if disp is None or len(disp) != len(heights):
                    disp = list(heights)
                    self._disp[key] = disp
                else:
                    for i, h in enumerate(heights):
                        gap = h - disp[i]
                        if abs(gap) > 0.02:
                            disp[i] += gap * (0.15 if gap > 0 else 0.35)
                        else:
                            disp[i] = h
                if not disp or max(disp) <= 0.05:
                    continue
                cw = config.PILE_COLUMN_WIDTH
                n = len(disp)
                # Seven-column weighted smoothing, then decimation to a
                # control point every ~32px — a rolling mound silhouette
                # with no column-scale scallops left to draw.
                smooth = []
                weights = [1.0, 2.0, 3.0, 4.0, 3.0, 2.0, 1.0]
                for i in range(n):
                    lo = max(0, i - 3)
                    near = disp[lo:i + 4]
                    off = max(0, 3 - i)
                    w = weights[off:off + len(near)]
                    num = sum(v * k for v, k in zip(near, w))
                    smooth.append(num / max(sum(w), 1.0))
                step = max(1, int(48 // cw))
                crest = smooth[::step]
                if crest and (n - 1) % step:
                    crest.append(smooth[-1])
                over = config.PILE_OVERHANG_PX
                # Spline the crest: straight chords between control
                # points zigzag at small amplitudes and read as
                # scallops; a quadratic curve through the same points
                # reads as one soft rolling drift, KoiArt-style.
                pts = [QPointF(shelf.left - over,
                               shelf.y - smooth[0] * 0.5)]
                for i, h in enumerate(crest):
                    pts.append(QPointF(shelf.left + i * step * cw,
                                       shelf.y - h))
                pts.append(QPointF(shelf.right + over,
                                   shelf.y - smooth[-1] * 0.5))
                path = QPainterPath()
                path.moveTo(pts[0])
                for i in range(1, len(pts) - 1):
                    mid = QPointF((pts[i].x() + pts[i + 1].x()) / 2.0,
                                  (pts[i].y() + pts[i + 1].y()) / 2.0)
                    path.quadTo(pts[i], mid)
                path.quadTo(pts[-1], pts[-1])
                path.lineTo(shelf.right, shelf.y)
                path.lineTo(shelf.left, shelf.y)
                path.closeSubpath()
                # Partially occluded ledge: draw only the spans the eye
                # can actually see, so a drift never floats over the
                # window in front and never vanishes because part of
                # its ledge got covered.
                draw_spans = shelf.spans or [(shelf.left, shelf.right)]
                for (a, b) in draw_spans:
                    painter.save()
                    painter.setClipRect(a, shelf.y - 40.0,
                                        max(b - a, 1), 60.0,
                                        Qt.IntersectClip)
                    painter.drawPath(path)
                    painter.restore()
        dot = QColor(255, 255, 255, 200)
        # All modes render round dots — hero-3.mp4 shows even the
        # heaviest wind as round flakes traveling diagonally; line
        # streaks read as "lines going here and there", not snow.
        painter.setPen(Qt.NoPen)
        dim = QColor(255, 255, 255, 130)
        painter.setBrush(dim)
        for flake in self._flakes:
            if flake.size >= 4.5:
                continue
            r = flake.size / 2.0
            painter.drawEllipse(int(flake.x - r), int(flake.y - r),
                                int(flake.size), int(flake.size))
        painter.setBrush(dot)
        for flake in self._flakes:
            if flake.size < 4.5:
                continue
            r = flake.size / 2.0
            painter.drawEllipse(int(flake.x - r), int(flake.y - r),
                                int(flake.size), int(flake.size))
        # Balls and snowmen sit on top of everything, shaded like the
        # reference — a radial highlight, a cool gray-blue base, and a
        # soft shadow beneath, never flat white stickers.
        if self._balls is not None:
            rolling, resting, snowmen = self._balls.drawables()
            for ball in resting:
                self._draw_ball(painter, ball.x, ball.y, ball.r)
            if rolling is not None:
                self._draw_ball(painter, rolling.x, rolling.y,
                                rolling.r)
            for man in snowmen:
                self._draw_snowman(painter, man)

    def _draw_ball(self, painter, x: float, y: float, r: float) -> None:
        """Paint one snowball the reference way: shaded sphere.

        What: a soft shadow ellipse under the ball, then the body as a
        radial gradient — bright highlight up-left, cool gray-blue at
        the lower rim.
        Why: hero-3's balls read as "rounded with subtle gray-blue
        shading and a faint shadow beneath, not flat" — the gradient
        and shadow are what make a white circle read as a 3D object
        sitting on snow instead of a sticker.
        """
        # Shadow: slightly wider than the ball, sunk below its base.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(60, 70, 90, 60))
        painter.drawEllipse(int(x - r * 1.05), int(y + r * 0.35),
                            int(r * 2.1), int(r * 0.9))
        # Body: radial highlight centered up-left of the sphere.
        grad = QRadialGradient(
            QPointF(x - r * 0.35, y - r * 0.4), r * 1.6)
        grad.setColorAt(0.0, QColor(255, 255, 255, 252))
        grad.setColorAt(0.55, QColor(242, 246, 252, 240))
        grad.setColorAt(1.0, QColor(196, 208, 228, 226))
        painter.setBrush(grad)
        painter.drawEllipse(int(x - r), int(y - r),
                            int(r * 2), int(r * 2))

    def _draw_snowman(self, painter, man) -> None:
        """Paint a finished snowman the reference way.

        What: gradient-shaded tiers bottom-up, then — once all three
        tiers exist — coal eyes, a carrot nose, a red scarf band at
        the neck, and dark buttons down the middle tier.
        Why: hero-3 shows the third ball landing and the figure
        decorating itself with "a face, red scarf, and buttons" — the
        scarf and buttons are what turn three balls into a character,
        and the same sphere shading as the loose balls keeps every
        snow object in one visual language.
        """
        painter.setPen(Qt.NoPen)
        cy = man.y
        centers = []
        prev_r = None
        for r in man.tiers:
            if prev_r is None:
                cy -= r
            else:
                # Rest ON the tier below, dipping in slightly (a quarter
                # of the smaller radius): every sphere stays ~75%
                # exposed at ANY scale. Sinking tiers deep into each
                # other fused small snowmen into blobs.
                cy -= r + prev_r - 0.25 * min(r, prev_r)
            grad = QRadialGradient(
                QPointF(man.x - r * 0.35, cy - r * 0.4), r * 1.6)
            grad.setColorAt(0.0, QColor(255, 255, 255, 252))
            grad.setColorAt(0.55, QColor(242, 246, 252, 240))
            grad.setColorAt(1.0, QColor(196, 208, 228, 226))
            painter.setBrush(grad)
            painter.drawEllipse(int(man.x - r), int(cy - r),
                                int(r * 2), int(r * 2))
            centers.append((man.x, cy, r))
            prev_r = r
        # A faint rim per tier: pure-white-on-white junctions read as
        # one blob; the soft edge is what separates the spheres.
        rim = QColor(190, 205, 225, 90)
        painter.setPen(rim)
        painter.setBrush(Qt.NoBrush)
        for (cx, cyy, r) in centers:
            painter.drawEllipse(int(cx - r), int(cyy - r),
                                int(r * 2), int(r * 2))
        if len(centers) >= config.SNOWMAN_TIERS and centers:
            top_x, top_y, top_r = centers[-1]
            painter.setPen(Qt.NoPen)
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
            # Scarf: a red band wrapped at the neck (the seam between
            # the head and the tier below), with a short hanging tail.
            mid_x, mid_y, mid_r = centers[-2]
            neck_y = top_y + top_r * 0.92
            band = QPolygonF([
                QPointF(mid_x - mid_r * 0.95, neck_y - top_r * 0.16),
                QPointF(mid_x + mid_r * 0.95, neck_y - top_r * 0.16),
                QPointF(mid_x + mid_r * 0.8, neck_y + top_r * 0.34),
                QPointF(mid_x - mid_r * 0.8, neck_y + top_r * 0.34)])
            painter.setBrush(QColor(198, 60, 54, 235))
            painter.drawPolygon(band)
            tail = QPolygonF([
                QPointF(mid_x + mid_r * 0.25, neck_y + top_r * 0.3),
                QPointF(mid_x + mid_r * 0.6, neck_y + top_r * 0.3),
                QPointF(mid_x + mid_r * 0.5, neck_y + top_r * 1.15),
                QPointF(mid_x + mid_r * 0.18, neck_y + top_r * 1.05)])
            painter.drawPolygon(tail)
            # Buttons: three dark dots down the middle tier's front.
            painter.setBrush(QColor(28, 32, 40))
            btn = max(1.6, mid_r * 0.14)
            for k in (-0.28, 0.06, 0.38):
                painter.drawEllipse(
                    int(mid_x - btn / 2),
                    int(mid_y + mid_r * k - btn / 2),
                    int(btn), int(btn))
