# ASCII Aurora Generator

An animated aurora borealis rendered right in your terminal using **Python 3.10+** and the **standard library only**—no external packages required.

## Features

- **Custom smooth value noise** — Hand-written 1D hashed noise, smoothstep fading, and multi-octave layering for organic drifting waves and vertical rays.
- **3D perspective curtains** — Layered aurora ribbons (default: `3`) using the brightness ramp `" .:-=+*#%@"`, with a sharp lower edge, slow upward fade, traveling flare pulses, and rays converging gently overhead.
- **24-bit true color** — 5-stop ANSI RGB gradients (`classic`, `solar`, and `ice`), horizontal color shimmer, and soft atmospheric halos blended into a deep arctic night-sky gradient.
- **Twinkling stars & alpine mountains** — Tinted stars pulsing behind faint aurora veils, plus 3-layer half-block (`▄`) mountain silhouettes with slope shading, snow-rim highlights, and live aurora reflection along the ridge crests.
- **Smooth & clean terminal UI** — Alternate screen buffer, hidden cursor, single-write flicker-free redraws, live window resize handling, and clean `Ctrl+C` exit that restores colors and cursor visibility.

## Requirements

- Python **3.10 or newer** (standard library only: `argparse`, `math`, `os`, `random`, `shutil`, `sys`, `time`).
- A terminal that supports **24-bit ANSI colors** and **UTF-8** (e.g., Windows Terminal, PowerShell, VS Code terminal, macOS Terminal, iTerm2, or Linux terminals).

## Usage

```bash
python aurora.py
```

Press **`Ctrl+C`** to exit cleanly.

### Windows (Anaconda Python example)

If `python` isn't on your default `PATH`, run it with your Python 3.10+ executable directly (e.g., Anaconda):

```bat
C:\Users\DELL\anaconda3\python.exe aurora.py
```

## Command-Line Options

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `--speed` | `float` | `1.0` | Animation speed multiplier. |
| `--palette` | `classic` \| `solar` \| `ice` | `classic` | 5-stop vertical color gradient preset. |
| `--curtains` | `int` (≥ 1) | `3` | Number of overlapping aurora curtains. |
| `--seed` | `int` | `42` | Random seed for reproducible waves, stars, and mountains. |

### Examples

```bash
# Default classic emerald -> teal -> violet aurora
python aurora.py

# Faster arctic cyan/cobalt display with 4 curtains
python aurora.py --palette ice --speed 1.4 --curtains 4 --seed 99

# Warm gold -> coral -> magenta solar storm
python aurora.py --palette solar --speed 1.2
```

## Color Palettes

- **`classic`**: electric mint → neon emerald green → cyan-teal → royal violet → magenta-purple
- **`solar`**: white-gold → amber gold → fiery tangerine → vibrant rose → electric violet
- **`ice`**: frosted white-cyan → glacial aqua → cobalt blue → indigo → neon orchid
