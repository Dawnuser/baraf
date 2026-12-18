# baraf — open-source winter overlay

## What
Soft snow falls across Windows screen, piles on window tops + taskbar + bottom screen, slides off when window dragged, cursor sweeps it aside. Stack 3 snowballs = snowman (v2).

## What it is NOT
No Christmas. No trees, lights, Santa, gifts, countdown, Halloween, New Year fir. Winter only.

## Why
Learning project with opencode. Open-source MIT from day one for GitHub portfolio. User is beginner (no language yet) — goal is overview understanding of how it was done, not line mastery. Skills: rea + teach. Ponytail deferred to v2 as `/ponytail-review` only, after v1 runs.

## Competitors (rea targets, do not copy license text)
- KoiArt (koiart.app) — $9 1-PC / $15 5-PC, closed source. Pile + slide-off + click-through reference.
- Fulgy (fulgy.site) — $6 1-Mac / $10 5-Mac, Christmas-heavy. Reject Christmas parts.
- Snowhush (github.com/mbezruchko/Snowhush) — PolyForm Noncommercial (MIT only ≤0.6.1). 483 stars. Rea `core/`, `windows/`, `Sources/` for pile physics + EnumWindows detection + melt + hide-from-screenshots. Do NOT reuse its license.

## Constraints
- MIT licensed from day one
- Windows 10/11 64-bit
- Python for learning (one concept per file, explain every file)
- Click-through overlay always (WS_EX_TRANSPARENT style approach)
- ~60fps target, pause on fullscreen / sleep, low CPU
- No secrets in repo, UTF-8 without BOM, no Set-Content writes

## v1 scope (only this, nothing more)
1. Fall — flakes with own pace + sway
2. Settle — pile on window tops (EnumWindows), taskbar, bottom screen
3. Drag-slide-off — any window drag slides its pile off; fast drags add spray (no carry)
4. Cursor sweep — fast no-click moves scatter snow; clicks pass through

Out of v1: snowmen, site, installer, settings UI, other modes (rain/leaves/petals), multiplayer.

## Process for opencode
1. Propose file tree first, wait for user approval.
2. Implement file-by-file, explaining overview before writing. Comment every file + every function (what + why), not every variable — no comment rot.
3. No commit until user runs it live on their machine and approves.
4. Leo (orchestrator) reviews diffs + test output only.
