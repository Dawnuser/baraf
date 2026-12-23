"""All tuning numbers in one place.

What: every magic number the engine, flakes, pile, slide, and sweep use.
Why: a beginner tweaks the feel here without reading any other file.
"""

# Engine loop.
FPS = 60
FRAME_DT = 1.0 / FPS

# Fall: how many flakes and how fast each one drifts down (pixels/second).
# 40-110 keeps the fall gentle but lands flakes in ~10s so drifts build
# visibly within the first minute (KoiArt parity), not after five.
FLAKE_COUNT = 400
FALL_SPEED_MIN = 40.0
FALL_SPEED_MAX = 110.0

# Modes: the three reference snow versions, named exactly like the
# reference panel. Gentle: sparse and gentle. Snowfall: the default
# steady storm (round dots + crystals). Blizzard: dense PLUS a strong
# gusty sideways wind so the whole storm travels on a clear diagonal
# — still round flakes, matching every reference frame.
MODES = {
    "gentle": {"flakes": 220, "speed": 1.0, "wind": 0.0},
    "snowfall": {"flakes": 520, "speed": 1.1, "wind": 0.0},
    "blizzard": {"flakes": 620, "speed": 1.25, "wind": 240.0},
}
DEFAULT_MODE = "snowfall"

# Sway: sideways sine wobble so fall looks soft, not mechanical.
SWAY_AMPLITUDE_MIN = 10.0
SWAY_AMPLITUDE_MAX = 30.0
SWAY_FREQ_MIN = 0.5
SWAY_FREQ_MAX = 1.5

# Flake look. A wider size range (2.5-6.5) reads natural — a uniform
# field of identical dots reads graphic and cheap.
FLAKE_SIZE_MIN = 2.5
FLAKE_SIZE_MAX = 6.5

# Pile columns: per-column heights instead of one flat bar. 4px (the
# reference runs 2px) keeps crests fine-grained enough that smoothing
# reads as one continuous drift; 8px columns left visible steps.
PILE_COLUMN_WIDTH = 4.0
# Ledge inset: shrink window-top spans so snow stops short of edge pixels.
# (Matches Snowhush, whose LEDGE_INSET is 0.0 — applied but zero.)
LEDGE_INSET = 0.0
# Pile overhang: how far drifts may bulge past the shelf ends. The user
# wants a drift to END exactly at the window's edge — zero, not a droop
# past the end.
PILE_OVERHANG_PX = 0.0

# Slide: window drag speed (pixels/second) above which piled snow shakes loose.
SLIDE_VELOCITY_THRESHOLD = 600.0
# Shed: seconds over which a dragged window's drift melts into tumbling
# flakes. Slow drags shed gently (~1.6s — the drift visibly rides the
# window while it thins), a hard fling sheds fast (~0.35s) — the
# reference apps stream snow off a moving window, never blink it away
# in one frame.
SHED_TIME_SLOW = 1.6
SHED_TIME_FAST = 0.35

# Sweep: cursor push radius (pixels) and strength (pixels/second^2).
SWEEP_RADIUS = 70.0
SWEEP_FORCE = 180.0

# Brush: a fast no-click swipe also plows through SETTLED drifts —
# columns under the cursor erode smoothly and shed tumbling flakes,
# so the swept path goes clean the way the reference videos show.
BRUSH_SPEED_MIN = 350.0   # cursor px/s before a swipe starts plowing
BRUSH_RADIUS = 42.0       # drift band a swipe clears around the cursor
BRUSH_RATE = 120.0        # drift height removed per second at 1x speed

# Snowballs: Alt+drag on snow rolls a ball that gathers as it travels.
# Alt matches the reference apps' modifier (their Option key) so plain
# clicks stay 100% pass-through and never fight window dragging.
BALL_MIN_R = 6.0          # spawn radius — smaller reads as a crumb,
                          # the reference balls start as visible spheres
BALL_MAX_R = 22.0         # growth cap
BALL_ABSORB = 0.30        # drift height absorbed per pixel rolled —
                          # thin window ridges must still grow a ball
                          # visibly, matching the reference roll feel
SNOWMAN_TIERS = 3          # balls stacked to finish a snowman

# Pause: skip rendering while a fullscreen app owns the screen or the
# machine sleeps, so baraf never costs frames in games or video.
FULLSCREEN_CHECK_EVERY_S = 1.0

# Spawn: flakes re-enter this many pixels above a monitor's top edge.
# Above-screen entry means a flake never starts exactly ON a shelf line —
# maximized window tops sit at y=0, and flakes born there used to count
# as an instant landing on frame one.
SPAWN_ABOVE_TOP = 20.0
