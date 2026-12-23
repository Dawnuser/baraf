"""The user control surface: tray snowflake + floating panel.

What: a snowflake tray icon with a right-click menu, and a small dark
draggable card holding live controls — intensity, speed, pause, clear,
quit.
Why: KoiArt-parity control without breaking the core promise — the snow
overlay is click-through and never interrupts work, so the tray and this
card are the ONLY pieces that take input. Sliders write straight into
the running engine (no restart), matching how the reference panels
behave in their demo videos.
"""

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from . import config

# One palette for the whole card: dark charcoal base, ice-blue accent.
CARD_BG = "rgba(24, 26, 32, 235)"
TEXT_DIM = "color: #9aa3b2;"
TEXT_MAIN = "color: #eef3fa;"
ACCENT = "#8fd3ff"


def snowflake_icon() -> QIcon:
    """Draw the tray snowflake programmatically.

    What: three crossing spokes with a center dot, painted on a
    transparent 64px pixmap.
    Why: the tray needs a recognizable flake with zero asset files in
    the repo — three lines at 60 degrees IS the universal snowflake
    glyph, so baraf ships with no icons to manage.
    """
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(235, 242, 255))
    pen.setWidth(6)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    center = 32
    for spoke in range(3):
        angle = math.radians(spoke * 60)
        dx = math.cos(angle) * 22
        dy = math.sin(angle) * 22
        painter.drawLine(int(center - dx), int(center - dy),
                         int(center + dx), int(center + dy))
    painter.setBrush(QColor(235, 242, 255))
    painter.drawEllipse(center - 4, center - 4, 8, 8)
    painter.end()
    return QIcon(pix)


class ControlPanel(QWidget):
    """The floating settings card.

    What: frameless rounded card with intensity/speed sliders, a mode
    row, and pause/clear/quit buttons; header drag moves it anywhere.
    Why: the reference apps expose their settings as one always-on-top
    card the user can shove aside — a settings WINDOW with a taskbar
    button would feel like an app, this feels like part of the weather.
    """

    def __init__(self, engine) -> None:
        """Build the card and wire every control to the live engine.

        What: creates the widgets and connects sliders/buttons to
        engine.set_intensity / set_speed / set_paused / clear_snow.
        Why: wiring here keeps the engine free of UI knowledge — the
        engine exposes four plain setters, the card owns the look.
        """
        super().__init__()
        self._engine = engine
        self._drag_offset = None
        self.setWindowTitle("baraf")  # also keeps it off its own shelves
        self.setWindowFlags(Qt.FramelessWindowHint
                            | Qt.WindowStaysOnTopHint
                            | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(
            "ControlPanel { background: %s; border-radius: 12px; }"
            "QLabel { font-size: 12px; %s }"
            "QSlider::groove:horizontal { height: 4px;"
            " background: #3a4150; border-radius: 2px; }"
            "QSlider::sub-page:horizontal { background: %s;"
            " border-radius: 2px; }"
            "QSlider::handle:horizontal { width: 14px; height: 14px;"
            " margin: -5px 0; border-radius: 7px; background: %s; }"
            "QPushButton { background: #2c313c; color: #eef3fa;"
            " border: none; border-radius: 8px; padding: 6px 10px;"
            " font-size: 12px; }"
            "QPushButton:hover { background: #3a4150; }"
            % (CARD_BG, TEXT_DIM, ACCENT, ACCENT))

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 20, 14)
        root.setSpacing(10)

        title = QLabel("baraf — winter overlay")
        title.setStyleSheet("font-size: 13px; font-weight: 600; %s"
                            % TEXT_MAIN)
        root.addWidget(title)

        # The three reference versions, named exactly like the
        # reference panel — a fixed weather per click instead of raw
        # density/speed dials.
        mode_row = QHBoxLayout()
        self.mode_buttons = {}
        for name, label in (("gentle", "Gentle"),
                            ("snowfall", "Snowfall"),
                            ("blizzard", "Blizzard")):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.clicked.connect(
                lambda _checked, n=name: self.select_mode(n))
            mode_row.addWidget(btn)
            self.mode_buttons[name] = btn
        root.addLayout(mode_row)
        self.select_mode(self._engine.mode)

        hint = QLabel("Alt+drag on snow to roll a ball — stack 3 for a "
                      "snowman")
        hint.setStyleSheet(TEXT_DIM)
        root.addWidget(hint)

        buttons = QHBoxLayout()
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self.toggle_pause)
        buttons.addWidget(self.pause_btn)
        clear_btn = QPushButton("Clear snow")
        clear_btn.clicked.connect(self._engine.clear_snow)
        buttons.addWidget(clear_btn)
        quit_btn = QPushButton("Quit")
        quit_btn.clicked.connect(QApplication.instance().quit)
        buttons.addWidget(quit_btn)
        root.addLayout(buttons)

        # Park the card near the primary screen's top-right corner.
        screen = QApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        self.move(screen.right() - self.width() - 16, screen.top() + 16)

    def select_mode(self, name: str) -> None:
        """Apply a weather version and refresh the button states.

        What: pushes the mode into the engine and marks exactly one
        button checked.
        Why: presets are one-of-three — the checked state is the only
        visible answer to "which storm am I in", and it must never
        disagree with the engine.
        """
        self._engine.set_mode(name)
        for n, btn in self.mode_buttons.items():
            btn.setChecked(n == name)
            btn.setStyleSheet(
                "QPushButton:checked { background: %s; color: #10141a; }"
                % ACCENT if n == name else "")

    def toggle_pause(self) -> None:
        """Flip the manual pause and relabel the button.

        What: reads the engine's manual flag, inverts it, updates the
        button text.
        Why: one shared toggle keeps the tray item and this button from
        fighting over state — whoever flips it, the label follows here.
        """
        paused = not self._engine._manual_pause
        self._engine.set_paused(paused)
        self.pause_btn.setText("Resume" if paused else "Pause")

    def mousePressEvent(self, event) -> None:
        """Remember where the card was grabbed.

        What: stores the cursor offset inside the window.
        Why: frameless cards have no title bar, so the whole card is the
        drag handle — one stored offset is all a smooth move needs.
        """
        self._drag_offset = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        """Carry the card with the cursor.

        What: repositions the window at cursor-minus-offset while a
        button is held.
        Why: the reference panel is dragged around the desktop the same
        way — settings should follow the user, not the other way round.
        """
        if self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, _event) -> None:
        """End the drag.

        What: clears the stored offset.
        Why: releasing must drop the card where it is — a stale offset
        would make the next click teleport it.
        """
        self._drag_offset = None


class Tray(QSystemTrayIcon):
    """The snowflake in the system tray.

    What: an icon whose right-click menu offers panel, pause, clear and
    quit; double-click toggles the panel.
    Why: the tray is the always-there control point once the panel is
    closed — a background weather app with no tray presence is
    unkillable and unfindable (the user literally could not turn v1
    off without hunting a console window).
    """

    def __init__(self, engine, panel: ControlPanel) -> None:
        """Create the icon, menu, and behaviors.

        What: wires a QMenu to the panel and engine actions.
        Why: every tray action delegates to the same methods the panel
        uses, so there is exactly one code path per behavior.
        """
        super().__init__(snowflake_icon())
        self._engine = engine
        self._panel = panel
        menu = QMenu()
        show_act = menu.addAction("Show panel")
        show_act.triggered.connect(self._toggle_panel)
        pause_act = menu.addAction("Pause / resume")
        pause_act.triggered.connect(self._panel.toggle_pause)
        clear_act = menu.addAction("Clear snow")
        clear_act.triggered.connect(self._engine.clear_snow)
        menu.addSeparator()
        quit_act = menu.addAction("Quit baraf")
        quit_act.triggered.connect(QApplication.instance().quit)
        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def _toggle_panel(self) -> None:
        """Show or hide the settings card.

        What: flips the panel's visibility.
        Why: the card is a Tool window — closing it would destroy
        nothing but hide it forever without this toggle path.
        """
        if self._panel.isVisible():
            self._panel.hide()
        else:
            self._panel.show()
            self._panel.raise_()

    def _on_activated(self, reason) -> None:
        """React to tray clicks.

        What: double-click toggles the panel.
        Why: the fastest path from tray to settings is one gesture —
        matches how tray apps the user already knows behave.
        """
        if reason == QSystemTrayIcon.DoubleClick:
            self._toggle_panel()
