"""Where snow can rest: window tops, taskbar, bottom screen.

What: polls Windows for the horizontal surfaces snow lands on.
Why: pile physics needs real geometry — EnumWindows gives window tops the
same way Snowhush's tracker does (behavior only, no code reused), the
taskbar is a special window, and the screen bottom is the final shelf.
"""

from dataclasses import dataclass

import ctypes
import win32api
import win32con
import win32gui
from ctypes import wintypes

from . import config


@dataclass
class Shelf:
    """One horizontal resting surface.

    What: left/right span in pixels, the y of the surface top, a role
    ('bottom:<monitor>' for floors — taskbar or screen base — ''
    otherwise), and ident — the Win32 window handle as a stable string.
    Why: a flat shelf is all pile.py needs to stack snow on — windows,
    taskbar, and screen bottom all reduce to this one shape. The ident
    matters because EnumWindows walks in Z-ORDER: clicking a window
    reorders the list, and any key derived from list POSITION would
    make that window's drift teleport or vanish on a plain click —
    the handle is stable no matter where the window sits in the stack.
    """

    left: int
    right: int
    y: int
    role: str = ""
    ident: str = ""
    # Draw-clip spans (shelf x-ranges actually exposed to the eye) —
    # None means the whole span is visible. Settling ignores them; only
    # rendering clips, so snow behind a covering window survives and
    # reappears when that window moves away.
    spans: "list | None" = None


def system_scale() -> float:
    """Return the system DPI scale (1.0 at 100%, 1.5 at 150%).

    What: reads the system DPI over 96.
    Why: Win32 reports physical pixels while Qt draws in logical pixels —
    every rect crossing that boundary must be divided by this, or shelves
    misalign on scaled displays.
    """
    try:
        return ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0


def _physical_virtual_screen() -> tuple:
    """Return the raw virtual-screen rect in physical pixels.

    What: the union of ALL monitors straight from system metrics.
    Why: visibility math (is the taskbar really showing?) needs physical
    pixels before anything is scaled for drawing.
    """
    return (win32api.GetSystemMetrics(76),
            win32api.GetSystemMetrics(77),
            win32api.GetSystemMetrics(78),
            win32api.GetSystemMetrics(79))


def _to_logical(rect: tuple) -> tuple:
    """Convert a Win32 physical-pixel rect to Qt logical pixels.

    What: divides every edge by the system scale.
    Why: one funnel for the unit conversion keeps paint, shelves, flakes,
    and cursor all speaking Qt's language.
    """
    s = system_scale()
    return tuple(int(round(v / s)) for v in rect)


def virtual_screen() -> tuple:
    """Return (left, top, width, height) of the whole virtual screen.

    What: the union of ALL monitors in Qt logical pixels, which can start
    at negative x when a second monitor sits left of the primary.
    Why: window rects live in virtual coords — shelves and flakes must too,
    or piles misalign the moment a second monitor exists.
    """
    return _to_logical(_physical_virtual_screen())


def _hides_snow(hwnd) -> bool:
    """Report whether this window can visually hide a ledge beneath it.

    What: reads the extended style; click-through (WS_EX_TRANSPARENT)
    and fully transparent layered windows (alpha 0) qualify as
    NOT hiding anything.
    Why: widget/HUD overlays — Rainmeter skins, transparent topmost
    strips — are geometrically present but visually empty. Counting
    them as occluders wiped every window ledge that happened to sit
    under one, which read as "snow never lands on my windows"; the
    same gate also stops snow piling on an invisible window.
    """
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    try:
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    except Exception:
        return True
    if ex & WS_EX_TRANSPARENT:
        return False
    if ex & WS_EX_LAYERED:
        alpha = ctypes.c_ubyte(0)
        ok = ctypes.windll.user32.GetLayeredWindowAttributes(
            hwnd, None, ctypes.byref(alpha), None)
        if ok and alpha.value == 0:
            return False
    return True


def get_window_tops(exclude_title: str = "baraf") -> list:
    """Collect the top edge of every visible, non-minimized window.

    What: EnumWindows filter — visible, not iconic, sane size, not our own
    overlay, not a desktop host, not a maximized screen-edge window —
    returning one Shelf per top edge, shrunk by LEDGE_INSET.
    Why: snow settles on window tops, so each frame needs the live set;
    excluding our overlay stops snow piling on itself, the inset keeps
    drifts off the very edge pixels the way a real ledge sheds them, and
    desktop hosts (Progman/WorkerW) must be skipped or the wallpaper
    itself would register as one giant full-screen shelf.
    """
    # Window classes that ARE the desktop, not windows on it.
    desktop_classes = {"Progman", "WorkerW", "SHELLDLL_DefView"}
    tops = []
    monitors = monitor_rects()
    # Rects of windows already accepted (EnumWindows walks top-down in
    # z-order, so these are the windows ABOVE the one being examined).
    exposed = []

    def callback(hwnd, _extra):
        if not win32gui.IsWindowVisible(hwnd):
            return
        if win32gui.IsIconic(hwnd):
            return
        if win32gui.GetWindowText(hwnd) == exclude_title:
            return
        try:
            if win32gui.GetClassName(hwnd) in desktop_classes:
                return
        except win32gui.error:
            return
        # Invisible/click-through windows neither hold snow nor hide
        # the windows under them — skip them entirely.
        if not _hides_snow(hwnd):
            return
        left, top, right, bottom = _to_logical(
            win32gui.GetWindowRect(hwnd))
        # A maximized window's top edge IS the screen edge — not a ledge.
        # Snow landing there would pile off-screen, invisibly, so such
        # windows are skipped and their snow falls to the next surface
        # below (the taskbar or the screen floor), like the references.
        edge_top = False
        for (_l, mtop, _r, _b) in monitors:
            if abs(top - mtop) <= 10:
                edge_top = True
        if right - left < 50 or bottom - top < 50:
            return
        # Occlusion: a fully hidden top strip is no ledge at all, and a
        # PARTIALLY hidden one still snows on its exposed part — so the
        # shelf survives with draw-clip spans instead of being dropped.
        # Dropping partials made every stacked window lose its drift
        # the frame a front window covered its strip (the snow looked
        # like it vanished on a plain click).
        strip_bot = min(top + 24, bottom)
        strip_area = max(1, (right - left) * (strip_bot - top))
        covered = 0
        cover_spans = []
        for (el, et, er, eb) in exposed:
            ox = max(0, min(right, er) - max(left, el))
            oy = max(0, min(strip_bot, eb) - max(top, et))
            if ox > 0 and oy > 0:
                covered += ox * oy
                cover_spans.append((max(left, el), min(right, er)))
        if covered >= 0.85 * strip_area:
            return
        exposed.append((left, top, right, bottom))
        if edge_top:
            return
        inset = int(config.LEDGE_INSET)
        if right - left < 2 * inset + 8:
            return
        # Exposed sub-spans of the ledge: the shelf span minus every
        # covering window's interval, merged and sorted.
        spans = None
        if cover_spans:
            spans = []
            cur = left
            for (cl, cr) in sorted(cover_spans):
                if cl > cur:
                    spans.append((cur, min(cl, right)))
                cur = max(cur, cr)
            if cur < right:
                spans.append((cur, right))
            spans = [(a, b) for a, b in spans if b - a >= 8]
            if not spans:
                return
        tops.append(Shelf(left=left + inset, right=right - inset,
                          y=top, ident=str(hwnd), spans=spans))

    win32gui.EnumWindows(callback, None)
    return tops


# SHAppBarMessage words for asking Windows about the taskbar itself.
ABM_GETSTATE = 4
ABM_GETTASKBARPOS = 5
ABE_LEFT, ABE_TOP, ABE_RIGHT, ABE_BOTTOM = 0, 1, 2, 3


class _AppBarData(ctypes.Structure):
    """Mirror of the Win32 APPBARDATA struct for the taskbar query.

    What: the struct SHAppBarMessage fills in with edge and rect.
    Why: ctypes needs the exact memory layout to talk to shell32 — this is
    the price of asking Windows directly instead of guessing from pixels.
    """

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uCallbackMessage", wintypes.UINT),
        ("uEdge", wintypes.UINT),
        ("rc", wintypes.RECT),
        ("lParam", wintypes.LPARAM),
    ]


def taskbar_geometry() -> dict | None:
    """Ask Windows where the taskbar is and whether it is showing.

    What: returns edge, rect, and visible-right-now for the taskbar, or
    None when the query fails.
    Why: auto-hidden taskbars slide in and out — the live rect says where
    it is THIS frame, so piled snow can ride it up and tumble when it
    retracts instead of floating where the bar used to be.
    """
    try:
        shell32 = ctypes.windll.shell32
        abd = _AppBarData()
        abd.cbSize = ctypes.sizeof(_AppBarData)
        shell32.SHAppBarMessageW(ABM_GETTASKBARPOS, ctypes.byref(abd))
        left, top = abd.rc.left, abd.rc.top
        right, bottom = abd.rc.right, abd.rc.bottom
    except Exception:
        return None
    if right <= left or bottom <= top:
        return None
    edges = {ABE_LEFT: "left", ABE_TOP: "top",
             ABE_RIGHT: "right", ABE_BOTTOM: "bottom"}
    vx, vy, vw, vh = _physical_virtual_screen()
    if abd.uEdge == ABE_BOTTOM:
        visible = (vy + vh - top) >= 8
    elif abd.uEdge == ABE_TOP:
        visible = (bottom - vy) >= 8
    elif abd.uEdge == ABE_LEFT:
        visible = (right - vx) >= 8
    elif abd.uEdge == ABE_RIGHT:
        visible = (vx + vw - left) >= 8
    else:
        visible = True
    return {"edge": edges.get(abd.uEdge, "bottom"),
            "rect": _to_logical((left, top, right, bottom)),
            "visible": visible}


def get_taskbar_shelf() -> Shelf | None:
    """Return the taskbar's top edge as a shelf, or None if hidden.

    What: finds the Shell_TrayWnd window and reads its top edge.
    Why: the taskbar is just another window to Windows, but it is always
    there, so it gets its own lookup instead of relying on EnumWindows.
    """
    hwnd = win32gui.FindWindow("Shell_TrayWnd", None)
    if not hwnd:
        return None
    left, top, right, _bottom = _to_logical(win32gui.GetWindowRect(hwnd))
    return Shelf(left=left, right=right, y=top, role="bottom")


def get_shelves(exclude_title: str = "baraf") -> list:
    """Return all v1 shelves: window tops, taskbar, one base per monitor.

    What: merges window tops with a bottom shelf for EVERY monitor — the
    visible taskbar where it covers that monitor, else that monitor's own
    screen bottom — with role "bottom:<monitor index>".
    Why: the engine asks one question per frame — "what can this flake
    land on?" — and a second monitor with no shelf of its own would let
    its snow fall forever without ever landing, so each monitor must own
    a floor; the per-index role keeps every bottom's pile key unique so
    two floors never wipe each other's columns.
    """
    shelves = get_window_tops(exclude_title=exclude_title)
    geo = taskbar_geometry()
    tb = None  # (left, top, right) of the visible taskbar, if any.
    if geo is not None and geo["edge"] == "bottom" and geo["visible"]:
        left, top, right, _bottom = geo["rect"]
        tb = (left, top, right)
    if tb is None:
        # The app-bar query fails on some setups (verified on the user's
        # box) — fall back to the taskbar's own window, which is always
        # measurable, instead of dropping the snow to the screen edge.
        tray = get_taskbar_shelf()
        if tray is not None:
            tb = (tray.left, tray.y, tray.right)
    for i, (l, t, r, b) in enumerate(monitor_rects()):
        # A tray hugging the very bottom edge is auto-hidden — no
        # visible top to snow on, so that monitor keeps the screen floor.
        if (tb is not None and tb[0] <= l and tb[2] >= r
                and (b - tb[1]) >= 12):
            # Taskbar covers this monitor's full width: it is the floor.
            shelves.append(Shelf(left=l, right=r, y=tb[1],
                                 role="bottom:%d" % i))
        else:
            # No taskbar here (or it is hidden): the screen bottom is.
            shelves.append(Shelf(left=l, right=r, y=b,
                                 role="bottom:%d" % i))
    return shelves


def monitor_rects() -> list:
    """Return one (left, top, right, bottom) rect per connected monitor.

    What: enumerates display monitors and takes each one's full rect.
    Why: fullscreen detection must work on ANY monitor — a game on the
    secondary screen should pause the snow just like one on the primary.
    """
    try:
        user32 = ctypes.windll.user32
        rects = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                            ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        def _collect(_hmon, _hdc, rect, _lparam):
            rects.append((rect.contents.left, rect.contents.top,
                          rect.contents.right, rect.contents.bottom))
            return True

        user32.EnumDisplayMonitors(None, None, _collect, 0)
        return [_to_logical(r) for r in rects]
    except Exception:
        return []


def is_fullscreen() -> bool:
    """Check whether the foreground window covers any monitor fully.

    What: compares the foreground window rect against every monitor rect.
    Why: the engine pauses rendering while a game or video owns a screen,
    so baraf never costs frames when it matters — on either monitor.
    """
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return False
    try:
        fl, ft, fr, fb = _to_logical(win32gui.GetWindowRect(hwnd))
    except win32gui.error:
        return False
    for (l, t, r, b) in monitor_rects():
        if fl <= l and ft <= t and fr >= r and fb >= b:
            return True
    return False
