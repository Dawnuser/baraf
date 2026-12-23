"""Live render self-test: run the overlay 30s and report health.

What: boots the real engine on the real desktop, counts ticks and frame
times, samples per-monitor coverage, and saves one screenshot per
monitor for visual review.
Why: render changes (sprite flakes, crystals, shading) must prove they
still hold 60fps and never blank a monitor before shipping; keeping the
harness in the repo means it survives scratch cleanup.

Run with the PySide6 interpreter:
  PYTHONPATH=src python tests/selftest.py
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication

from baraf import config
from baraf.engine import Engine

OUT_DIR = os.path.join(os.path.dirname(__file__), "_out")
os.makedirs(OUT_DIR, exist_ok=True)

eng = Engine(flake_count=config.FLAKE_COUNT)
app = eng.app
app.setQuitOnLastWindowClosed(False)
eng.set_mode(config.DEFAULT_MODE)

ticks = {"n": 0, "times": [], "last": time.perf_counter()}
real_tick = eng._tick


def counted_tick():
    now = time.perf_counter()
    ticks["times"].append((now - ticks["last"]) * 1000.0)
    ticks["last"] = now
    ticks["n"] += 1
    real_tick()


eng._tick = counted_tick
tick_timer = QTimer()
tick_timer.timeout.connect(eng._tick)
tick_timer.start(int(1000 / config.FPS))


def coverage():
    """Bright-pixel count per screen, as a blank check.

    Grabs EACH screen separately and counts inside its own image:
    mixing logical monitor coords with one screen's physical grab
    measures nothing real.
    """
    counts = []
    for i, screen in enumerate(app.screens()):
        img = screen.grabWindow(0).toImage()
        c = 0
        for yy in range(0, img.height(), 8):
            for xx in range(0, img.width(), 8):
                col = img.pixelColor(xx, yy)
                if col.red() > 200 and col.green() > 200:
                    c += 1
        counts.append(c)
    return counts


def finish():
    ms = sorted(ticks["times"][10:]) or [0.0]
    p50 = ms[len(ms) // 2]
    p95 = ms[int(len(ms) * 0.95)]
    cover = coverage()
    shots = []
    for i in range(len(app.screens())):
        path = os.path.join(OUT_DIR, "mon_%d.png" % i)
        app.screens()[i].grabWindow(0).save(path)
        shots.append(path)
    print("SELFTEST", json.dumps({
        "ticks": ticks["n"],
        "frame_ms": {"p50": round(p50, 1), "p95": round(p95, 1),
                     "max": round(max(ms), 1)},
        "coverage": cover,
        "piles": [{"key": k, "max_h": round(max(v), 1) if v else 0.0}
                  for k, v in eng.pile.heights.items()],
        "shots": shots,
    }), flush=True)
    ok = (ticks["n"] > 1500 and p95 < 20 and all(c > 20 for c in cover))
    print("SELFTEST_VERDICT", "PASS" if ok else "FAIL", flush=True)
    app.quit()


QTimer.singleShot(30000, finish)
app.exec()
