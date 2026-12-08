# baraf — open-source winter overlay

Soft snow falls across your Windows screen, piles on window tops + taskbar +
bottom screen, slides off when a window is dragged, and parts when the cursor
sweeps through it.

Winter only. No Christmas, no trees, no lights, no Santa,
no gifts, no Halloween, no New Year fir. Snow only.

## v1 scope

1. **Fall** — flakes with their own pace + sway
2. **Settle** — pile on window tops (EnumWindows), taskbar, bottom screen
3. **Drag-slide-off** — fast window move shakes snow loose
4. **Cursor sweep** — push through drift parts/sprays it

Out of v1: snowmen, installer, settings UI, other modes (rain/leaves/petals).

## Run

Requires Windows 10/11 64-bit and Python 3.11+.

```powershell
pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m baraf
```

The overlay is click-through: it never steals clicks or focus.

## Layout (one concept per file)

```text
src/baraf/
  __main__.py  — entry: parse args, start engine
  config.py    — every tuning number in one place
  flake.py     — one flake: pace + sway
  overlay.py   — fullscreen transparent click-through window
  desktop.py   — EnumWindows tops + taskbar + bottom rects
  pile.py      — settle: where snow rests, how high
  slide.py     — drag velocity shakes pile loose
  sweep.py     — cursor push on flakes
  engine.py    — 60fps loop, pause on fullscreen/sleep
```

## License

MIT — see [LICENSE](LICENSE).
