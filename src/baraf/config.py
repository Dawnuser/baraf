"""All tuning numbers in one place.

What: every magic number the engine, flakes, pile, slide, and sweep use.
Why: a beginner tweaks the feel here without reading any other file.
"""

# Engine loop.
FPS = 60
FRAME_DT = 1.0 / FPS

# Fall: how many flakes and how fast each one drifts down (pixels/second).
FLAKE_COUNT = 250
FALL_SPEED_MIN = 30.0
FALL_SPEED_MAX = 90.0

# Sway: sideways sine wobble so fall looks soft, not mechanical.
SWAY_AMPLITUDE_MIN = 10.0
SWAY_AMPLITUDE_MAX = 30.0
SWAY_FREQ_MIN = 0.5
SWAY_FREQ_MAX = 1.5

# Flake look.
FLAKE_SIZE_MIN = 2.0
FLAKE_SIZE_MAX = 5.0

# Pile: cap height in pixels so snow never grows into a wall.
# (Matches Snowhush's LEDGE_DEPTH = 14.0 for window ledges.)
PILE_MAX_HEIGHT = 14.0
# Pile columns, Snowhush-style: per-column heights instead of one flat bar
# (theirs are 2px; ours are wider to stay cheap in Python).
PILE_COLUMN_WIDTH = 8.0
# Ledge inset: shrink window-top spans so snow stops short of edge pixels.
# (Matches Snowhush, whose LEDGE_INSET is 0.0 — applied but zero.)
LEDGE_INSET = 0.0
# Pile overhang: how far drifts bulge past the shelf ends before drooping.
PILE_OVERHANG_PX = 6.0

# Slide: window drag speed (pixels/second) above which piled snow shakes loose.
SLIDE_VELOCITY_THRESHOLD = 600.0

# Sweep: cursor push radius (pixels) and strength (pixels/second^2).
SWEEP_RADIUS = 70.0
SWEEP_FORCE = 180.0

# Pause: skip rendering while a fullscreen app owns the screen or the
# machine sleeps, so baraf never costs frames in games or video.
FULLSCREEN_CHECK_EVERY_S = 1.0
