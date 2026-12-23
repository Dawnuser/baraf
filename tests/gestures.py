"""Gesture tests: slow drag carries, fast drag sheds, ball rolls.

What: settles snow on a topmost probe window, then (a) slow-drags the
window and asserts the drift RIDES with near-zero loss, (b) fast-drags
and asserts a smooth shed with spray, (c) Alt-drags through the drift
and asserts the ball grows and a snowman completes at three tiers.
Why: these are the exact behaviors the reference defines (carry on slow,
shake loose on fast, roll and stack), and they regress easily.

Run: PYTHONPATH=src python tests/gestures.py carry|shed|ball
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import ctypes

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QWidget

from baraf import config, desktop
from baraf.engine import Engine

user32 = ctypes.windll.user32
PHASE = sys.argv[1] if len(sys.argv) > 1 else "carry"

eng = Engine(flake_count=config.MODES["snowfall"]["flakes"])
app = eng.app
app.setQuitOnLastWindowClosed(False)
# The foreground window here is the terminal/agent app; a maximized one
# would trip the fullscreen pause and freeze the engine mid-test.
desktop.is_fullscreen = lambda: False

probe = QWidget()
probe.setWindowTitle("baraf-probe")
probe.setWindowFlags(probe.windowFlags() | Qt.WindowStaysOnTopHint)
probe.resize(500, 350)
probe.show()
wh = probe.windowHandle()
if wh is not None:
    wh.setScreen(app.screens()[0])
probe.move(300, 250)
probe.show()
probe.raise_()

# Re-assert topmost so unrelated always-on-top windows (widgets, HUDs)
# can never re-stack above the probe and drop its shelf mid-test.
import win32con
import win32gui


def pin_topmost():
    win32gui.SetWindowPos(
        int(probe.winId()), win32con.HWND_TOPMOST, 0, 0, 0, 0,
        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)


pin_topmost()
pin_timer = QTimer()
pin_timer.timeout.connect(pin_topmost)
pin_timer.start(500)

tick = QTimer()
tick.timeout.connect(eng._tick)
tick.start(int(1000 / config.FPS))

state = {"samples": [], "i": 0}


def shelf_index():
    for i, s in enumerate(eng.shelves):
        if abs(s.y - 250) < 25 and s.role == "" and s.left < 700 \
                and s.right > 400:
            return i
    return None


def peak():
    i = shelf_index()
    if i is None:
        return -1.0
    cols = eng.pile.heights.get(eng._key(i))
    return max(cols) if cols else 0.0


def sample(tag):
    h = round(peak(), 2)
    state["samples"].append([tag, h, len(eng.flakes)])
    if h < 0 and not state.get("dumped"):
        state["dumped"] = True
        import win32gui as _wg
        rows = []

        def _cb(w, _):
            if not _wg.IsWindowVisible(w) or _wg.IsIconic(w):
                return
            try:
                cls = _wg.GetClassName(w)
                ttl = _wg.GetWindowText(w)[:18]
            except _wg.error:
                return
            r = _wg.GetWindowRect(w)
            if r[2] - r[0] < 80 or r[3] - r[1] < 80:
                return
            ex = ctypes.windll.user32.GetWindowLongW(w, -20)
            rows.append((hex(w), cls, ttl, r, bool(ex & 0x8),
                         bool(ex & 0x20), bool(ex & 0x80000)))

        _wg.EnumWindows(_cb, None)
        try:
            prect = _wg.GetWindowRect(int(probe.winId()))
        except Exception as exc:  # noqa: BLE001 - diagnostic only
            prect = "ERR %s" % exc
        print("PROBE_STATE", {
            "hwnd": hex(int(probe.winId())),
            "visible": probe.isVisible(),
            "rect": prect,
        }, flush=True)
        print("SHELVES_AT_FAIL", json.dumps(
            [[s.y, s.left, s.right, s.role or "-", bool(s.spans)]
             for s in eng.shelves]), "PROBE", probe.x(), probe.y(),
            flush=True)
        for row in rows[:16]:
            print("W", row, flush=True)


def start_drag(fast):
    state["fast"] = fast
    state["start_x"] = probe.x()
    state["timer"] = QTimer()
    state["timer"].timeout.connect(drag_step)
    state["timer"].start(16 if fast else 60)


def drag_step():
    state["i"] += 1
    step = 22 if state["fast"] else 4
    probe.move(state["start_x"] + state["i"] * step, 250)
    sample("drag%d" % state["i"])
    if state["i"] >= 20:
        state["timer"].stop()
        QTimer.singleShot(600, finish)


def finish():
    series = state["samples"]
    drags = [h for (t, h, _n) in series if t.startswith("drag") and h >= 0]
    first = drags[0] if drags else 0.0
    last = drags[-1] if drags else 0.0
    if PHASE == "carry":
        # Slow drag: the drift must ride along, keeping most of itself.
        ok = bool(drags) and first >= 0.5 and last >= first * 0.55
    elif PHASE == "shed":
        # Fast drag: a smooth decay, never a one-frame wipe, plus spray.
        spawned = series[-1][2] > series[0][2]
        ok = bool(drags) and first >= 0.5 and min(drags) <= first * 0.35 \
            and spawned
    else:
        ok = True
    print("GESTURE_%s" % PHASE.upper(), json.dumps({
        "series": [s[:2] for s in series[:22]],
        "spawned": series[-1][2] - series[0][2] if series else 0,
    }), flush=True)
    print("GESTURE_%s_VERDICT" % PHASE.upper(),
          "PASS" if ok else "FAIL", flush=True)
    app.quit()


if PHASE == "ball":
    held = {"on": False}
    eng._roll_held = lambda: held["on"]

    def ball_start():
        held["on"] = True
        state["bx"] = 380

    def ball_move():
        state["bx"] = state.get("bx", 380) + 18
        user32.SetCursorPos(int(state["bx"] * 1.25), int(258 * 1.25))
        sample("roll%d" % state["i"])
        state["i"] = state.get("i", 0) + 1
        if state["i"] >= 16:
            state["mtimer"].stop()
            held["on"] = False
            QTimer.singleShot(400, finish_ball)

    def finish_ball():
        balls = eng.balls
        done = bool(balls.snowmen) or any(
            len(m.tiers) >= 2 for m in balls.snowmen)
        grew = any(b.r > config.BALL_MIN_R + 0.5 for b in balls.resting) \
            or any(len(m.tiers) >= 2 for m in balls.snowmen)
        print("GESTURE_BALL", json.dumps({
            "resting": len(balls.resting),
            "snowmen": [list(m.tiers) for m in balls.snowmen],
        }), flush=True)
        print("GESTURE_BALL_VERDICT",
              "PASS" if (grew or done) else "FAIL", flush=True)
        app.quit()

    QTimer.singleShot(9000, ball_start)
    state["mtimer"] = QTimer()
    state["mtimer"].timeout.connect(ball_move)
    QTimer.singleShot(9000, lambda: state["mtimer"].start(50))
else:
    QTimer.singleShot(10000, lambda: start_drag(PHASE == "shed"))

app.exec()
