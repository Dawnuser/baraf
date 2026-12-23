"""Render snow objects at reference scale for vision review.

What: draws a decorated snowman and a large sparkle-textured ball
through the REAL overlay drawing code into a PNG.
Why: harness-scale figures are 20px tall and hide detail flaws; this
check renders the same code at the size a user actually sees after
rolling along the taskbar cap.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from baraf.ball import Snowman
from baraf.overlay import Overlay

OUT = os.path.join(os.path.dirname(__file__), "_out", "snow_objects.png")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

img = QImage(420, 280, QImage.Format_ARGB32)
img.fill(QColor(24, 26, 32))
painter = QPainter(img)
painter.setRenderHint(QPainter.Antialiasing)

overlay = Overlay.__new__(Overlay)  # no parent, no Win32 setup
man = Snowman(x=120, y=240, tiers=[22.0, 18.7, 15.9])
overlay._draw_snowman(painter, man)
overlay._draw_ball(painter, 300.0, 200.0, 20.0)
painter.end()
img.scaled(img.width() * 2, img.height() * 2).save(OUT)
print("SNOW_OBJECTS", OUT, flush=True)
