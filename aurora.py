"""ASCII aurora borealis animation for the terminal (Python 3.10+, stdlib only)."""

import argparse
import math
import os
import random
import shutil
import sys
import time

# Characters ordered from faintest (space) to densest (@).
RAMP = " .:-=+*#%@"

# Lower half-block character gives 2x vertical resolution for smooth mountain ridges.
HALF_BLOCK_LOWER = "\u2584"

# Terminal control (ANSI) escape sequences.
RESET = "\033[0m"
DEFAULT_BG = "\033[49m"
CLEAR_SCREEN = "\033[2J"
CURSOR_HOME = "\033[H"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
ENTER_ALT_SCREEN = "\033[?1049h"
EXIT_ALT_SCREEN = "\033[?1049l"

# Rich 5-stop vertical color palettes: (height_fraction, (R, G, B)).
# 0.0 is the sharp bottom edge; 1.0 is the faint upper edge high in the atmosphere.
RGB = tuple[int, int, int]
Palette = tuple[tuple[float, RGB], ...]
PALETTES: dict[str, Palette] = {
    "classic": (
        (0.00, (190, 255, 195)),  # hot luminous mint rim
        (0.14, (28, 250, 115)),   # vivid aurora emerald green
        (0.42, (8, 215, 225)),    # electric cyan-teal
        (0.72, (145, 70, 250)),   # royal violet-purple
        (1.00, (215, 65, 200)),   # faint magenta-purple top veil
    ),
    "solar": (
        (0.00, (255, 252, 185)),  # blazing white-gold rim
        (0.18, (255, 195, 30)),   # rich amber gold
        (0.45, (255, 100, 35)),   # fiery tangerine
        (0.72, (255, 48, 130)),   # vibrant rose
        (1.00, (170, 48, 245)),   # electric violet top
    ),
    "ice": (
        (0.00, (220, 255, 255)),  # frosted white-cyan rim
        (0.18, (45, 250, 240)),   # electric glacial aqua
        (0.46, (45, 165, 255)),   # vivid cobalt sky
        (0.74, (120, 78, 255)),   # glowing indigo
        (1.00, (220, 88, 255)),   # neon orchid top
    ),
}

# Subtle star color tints for a natural night sky.
STAR_TINTS: tuple[RGB, ...] = (
    (255, 255, 255),  # crisp white
    (165, 218, 255),  # icy blue
    (255, 228, 170),  # warm gold
    (255, 195, 228),  # soft rose
)

# Deep arctic night-sky gradient (zenith -> horizon).
SKY_ZENITH_BG: RGB = (2, 4, 14)
SKY_HORIZON_BG: RGB = (9, 19, 36)

# Three atmospheric mountain layers from distant (hazy) to foreground (dark).
MOUNTAIN_LAYERS: tuple[dict[str, RGB | float], ...] = (
    {"base": (18, 30, 54), "shadow": (10, 17, 32), "reflect": 0.34, "snow": 0.28},  # far
    {"base": (11, 18, 34), "shadow": (6, 10, 20), "reflect": 0.24, "snow": 0.16},   # mid
    {"base": (5, 8, 16), "shadow": (2, 4, 9), "reflect": 0.14, "snow": 0.08},       # near
)

Mountains = tuple[list[int], list[int], list[int]]


def enable_ansi() -> None:
    """Enable ANSI escape codes and UTF-8 output (for half-block mountains) on Windows."""
    if os.name == "nt":
        os.system("")
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    """Keep a number inside the [low, high] range."""
    return max(low, min(high, value))


def clamp_int(value: int, low: int, high: int) -> int:
    """Keep an integer inside the [low, high] range."""
    return max(low, min(high, value))


def lerp(a: float, b: float, t: float) -> float:
    """Linearly blend from a to b using t in [0.0, 1.0]."""
    return a + (b - a) * t


def fade(t: float) -> float:
    """Smoothstep curve that eases in and out so noise has no sharp corners."""
    return t * t * (3.0 - 2.0 * t)


def lerp_color(c1: RGB, c2: RGB, t: float) -> RGB:
    """Linearly blend between two RGB colors using t in [0.0, 1.0]."""
    return (
        int(lerp(c1[0], c2[0], t)),
        int(lerp(c1[1], c2[1], t)),
        int(lerp(c1[2], c2[2], t)),
    )


def add_color(c1: RGB, c2: RGB, weight: float = 1.0) -> RGB:
    """Add a weighted RGB color onto another, clamped to [0, 255]."""
    return (
        int(clamp(c1[0] + c2[0] * weight, 0, 255)),
        int(clamp(c1[1] + c2[1] * weight, 0, 255)),
        int(clamp(c1[2] + c2[2] * weight, 0, 255)),
    )


def sample_palette(palette: Palette, height_t: float) -> RGB:
    """Smoothly interpolate across all stops in a palette."""
    t = clamp(height_t)
    for i in range(len(palette) - 1):
        p0, c0 = palette[i]
        p1, c1 = palette[i + 1]
        if t <= p1:
            local_t = (t - p0) / max(1e-6, p1 - p0)
            return lerp_color(c0, c1, local_t)
    return palette[-1][1]


def fg_code(color: RGB) -> str:
    """Build a 24-bit ANSI foreground color escape sequence."""
    return f"\033[38;2;{color[0]};{color[1]};{color[2]}m"


def bg_code(color: RGB) -> str:
    """Build a 24-bit ANSI background color escape sequence."""
    return f"\033[48;2;{color[0]};{color[1]};{color[2]}m"


def hash_1d(index: int, seed: int) -> float:
    """Turn an integer grid position into a repeatable pseudo-random value in [0.0, 1.0]."""
    n = (index * 374761393 + seed * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n / 0xFFFFFFFF


def value_noise_1d(x: float, seed: int) -> float:
    """Smooth 1D value noise built by blending random values at neighboring integers."""
    x0 = math.floor(x)
    frac = fade(x - x0)
    return lerp(hash_1d(x0, seed), hash_1d(x0 + 1, seed), frac)


def layered_noise_1d(x: float, seed: int, octaves: int = 3) -> float:
    """Combine multiple noise scales (big waves + smaller ripples) into [0.0, 1.0]."""
    total = 0.0
    amplitude = 1.0
    frequency = 1.0
    weight_sum = 0.0

    for i in range(octaves):
        total += value_noise_1d(x * frequency, seed + i * 31) * amplitude
        weight_sum += amplitude
        amplitude *= 0.5
        frequency *= 2.0

    return total / weight_sum


def sample_array(values: list[float], pos: float) -> float:
    """Linearly interpolate a 1D list at floating-point index pos (clamped at ends)."""
    max_i = len(values) - 1
    if max_i <= 0:
        return values[0] if values else 0.0
    clamped = max(0.0, min(float(max_i), pos))
    i0 = int(clamped)
    if i0 >= max_i:
        return values[max_i]
    frac = clamped - i0
    return values[i0] + (values[i0 + 1] - values[i0]) * frac


def brightness_to_char(brightness: float) -> str:
    """Map a brightness from 0.0 (dark) to 1.0 (bright) onto RAMP."""
    if brightness < 0.055:
        return " "
    scaled = (clamp(brightness) - 0.055) / 0.945
    index = 1 + int(scaled * (len(RAMP) - 2))
    return RAMP[index]


def get_terminal_size() -> tuple[int, int]:
    """Return the full terminal (columns, rows) for the alternate screen buffer."""
    size = shutil.get_terminal_size(fallback=(80, 24))
    return max(1, size.columns), max(1, size.lines)


def curtain_falloff(
    y_norm: float,
    base_y: float,
    fade_up: float,
    fade_down: float,
) -> float:
    """Peak sharply right at base_y, fade gracefully upward, and cut off steeply below."""
    distance = base_y - y_norm
    if distance >= 0.0:
        return math.exp(-distance * fade_up)
    return math.exp(distance * fade_down)


def make_curtains(count: int, seed: int) -> list[dict[str, float | int]]:
    """Create distinct, sweeping aurora curtains ordered from distant (high) to near (low)."""
    rng = random.Random(seed)
    curtains: list[dict[str, float | int]] = []

    for i in range(count):
        depth = i / max(1, count - 1) if count > 1 else 0.5
        curtains.append(
            {
                "base_y": lerp(0.39, 0.62, depth),
                "tilt": rng.uniform(-0.15, 0.15),
                "fade_up": rng.uniform(5.2, 7.2),
                "fade_down": rng.uniform(48.0, 66.0),
                "wave_amp": rng.uniform(0.08, 0.15),
                "wave_freq": rng.uniform(1.5, 2.5),
                "ray_freq": rng.uniform(22.0, 36.0),
                "envelope_freq": rng.uniform(1.1, 1.9),
                "drift_speed": rng.uniform(0.11, 0.24) * (1 if i % 2 == 0 else -1),
                "flare_speed": rng.uniform(0.35, 0.65),
                "intensity": lerp(0.62, 1.0, depth),
                "hue_offset": lerp(0.14, 0.0, depth),
                "perspective": lerp(0.30, 0.55, depth),
                "seed": rng.randint(1, 100_000),
            }
        )

    return curtains


def _build_alpine_ridge(
    width: int,
    top_sub_y: int,
    bottom_sub_y: int,
    peaks: list[tuple[float, float, float]],
    seed: int,
    sharpness: float = 1.45,
) -> list[int]:
    """Build one crisp fjord-style ridge in sub-pixel coordinates (2x row resolution)."""
    max_x = max(1, width - 1)
    heights: list[float] = []

    for x in range(width):
        x_norm = x / max_x
        h = 0.0
        for center, spread, amp in peaks:
            # Conical/ridged alpine silhouette instead of round hills.
            d = abs(x_norm - center) / spread
            peak = amp * math.exp(-(d ** sharpness))
            h = max(h, peak)

        # Blend in subtle ridged rock crags along the slopes.
        n1 = 1.0 - abs(layered_noise_1d(x_norm * 5.2, seed, octaves=3) * 2.0 - 1.0)
        n2 = layered_noise_1d(x_norm * 13.0, seed + 47, octaves=2) - 0.5
        heights.append(clamp(h + (n1 - 0.5) * 0.16 + n2 * 0.07))

    # Gentle smoothing keeps silhouettes natural while preserving crisp summits.
    smoothed: list[float] = []
    for x in range(width):
        left = heights[max(0, x - 1)]
        right = heights[min(width - 1, x + 1)]
        smoothed.append(0.20 * left + 0.60 * heights[x] + 0.20 * right)

    return [
        clamp_int(round(lerp(bottom_sub_y, top_sub_y, h)), 0, bottom_sub_y)
        for h in smoothed
    ]


def build_mountains(width: int, height: int, seed: int) -> Mountains:
    """Build 3 layered alpine mountain ridges in sub-pixel rows (height * 2)."""
    rng = random.Random(seed + 500)
    sub_h = max(2, height * 2)
    bottom = sub_h - 1

    far_peaks = [
        (rng.uniform(0.06, 0.18), rng.uniform(0.11, 0.17), rng.uniform(0.75, 0.96)),
        (rng.uniform(0.32, 0.44), rng.uniform(0.10, 0.15), rng.uniform(0.62, 0.85)),
        (rng.uniform(0.56, 0.68), rng.uniform(0.12, 0.17), rng.uniform(0.84, 1.00)),
        (rng.uniform(0.82, 0.94), rng.uniform(0.10, 0.16), rng.uniform(0.70, 0.92)),
    ]
    mid_peaks = [
        (rng.uniform(0.00, 0.10), rng.uniform(0.12, 0.18), rng.uniform(0.68, 0.92)),
        (rng.uniform(0.22, 0.34), rng.uniform(0.11, 0.16), rng.uniform(0.80, 0.98)),
        (rng.uniform(0.48, 0.60), rng.uniform(0.10, 0.15), rng.uniform(0.60, 0.82)),
        (rng.uniform(0.74, 0.88), rng.uniform(0.12, 0.17), rng.uniform(0.78, 0.96)),
        (rng.uniform(0.95, 1.04), rng.uniform(0.10, 0.15), rng.uniform(0.62, 0.85)),
    ]
    near_peaks = [
        (rng.uniform(-0.02, 0.12), rng.uniform(0.14, 0.21), rng.uniform(0.82, 1.00)),
        (rng.uniform(0.38, 0.54), rng.uniform(0.14, 0.22), rng.uniform(0.52, 0.76)),
        (rng.uniform(0.86, 1.02), rng.uniform(0.14, 0.21), rng.uniform(0.80, 0.98)),
    ]

    far = _build_alpine_ridge(width, int(sub_h * 0.69), bottom, far_peaks, seed + 510, 1.35)
    mid = _build_alpine_ridge(width, int(sub_h * 0.77), bottom, mid_peaks, seed + 540, 1.45)
    near = _build_alpine_ridge(width, int(sub_h * 0.86), bottom, near_peaks, seed + 580, 1.65)
    return far, mid, near


def mountain_subpixel_color(
    sub_y: int,
    x: int,
    sub_h: int,
    ridges: Mountains,
    crest_reflect: list[RGB],
) -> RGB | None:
    """Shade one half-pixel belonging to the mountains with depth, snow, and aurora light."""
    # Check nearest layer first so foreground ridges cleanly overlap distant ones.
    for layer_idx in (2, 1, 0):
        ridge = ridges[layer_idx]
        ridge_y = ridge[x]
        if sub_y < ridge_y:
            continue

        cfg = MOUNTAIN_LAYERS[layer_idx]
        base: RGB = cfg["base"]  # type: ignore[assignment]
        shadow: RGB = cfg["shadow"]  # type: ignore[assignment]
        reflect: float = float(cfg["reflect"])
        snow: float = float(cfg["snow"])

        depth_px = sub_y - ridge_y
        span = max(1, (sub_h - 1) - ridge_y)
        color = lerp_color(base, shadow, clamp(depth_px / span) ** 0.85)

        # Subtle slope shading gives peaks crisp 3D ridges (left vs. right faces).
        left_y = ridge[max(0, x - 1)]
        right_y = ridge[min(len(ridge) - 1, x + 1)]
        slope = right_y - left_y  # positive = facing right, negative = facing left
        if depth_px <= 4:
            face_fade = 1.0 - depth_px / 5.0
            light_side = 0.65 if slope > 0 else (0.35 if slope == 0 else 0.12)
            # Blend faint moonlight + aurora reflection along upper slopes and summits.
            glint = crest_reflect[x]
            color = add_color(color, glint, reflect * face_fade * (0.45 + 0.55 * light_side))
            if depth_px == 0:
                # Crisp moonlit snow-rim highlight along the exact ridge crest.
                snow_tint = (155, 185, 220)
                color = lerp_color(color, snow_tint, snow * (0.55 + 0.45 * light_side))
            elif depth_px == 1 and slope > 0:
                color = lerp_color(color, (110, 140, 180), snow * 0.35)

        return color

    return None


def build_stars(
    width: int,
    height: int,
    seed: int,
) -> dict[tuple[int, int], tuple[float, float, RGB]]:
    """Place tinted twinkling stars across the sky as {(x, y): (phase, speed, tint)}."""
    rng = random.Random(seed + 999)
    target_count = max(24, (width * height) // 30)
    stars: dict[tuple[int, int], tuple[float, float, RGB]] = {}

    for _ in range(target_count):
        x = rng.randrange(width)
        y = rng.randrange(max(1, int(height * 0.82)))
        phase = rng.uniform(0.0, math.tau)
        speed = rng.uniform(0.9, 3.4)
        tint = rng.choice(STAR_TINTS)
        stars[(x, y)] = (phase, speed, tint)

    return stars


def sample_star(
    star: tuple[float, float, RGB],
    time_sec: float,
) -> tuple[str, RGB] | None:
    """Return a tinted twinkling star character and RGB color, or None when dim."""
    phase, speed, tint = star
    pulse = 0.5 + 0.5 * math.sin(time_sec * speed + phase)
    if pulse < 0.22:
        return None
    if pulse > 0.87:
        return "*", lerp_color(tint, (255, 255, 255), 0.40)
    if pulse > 0.60:
        return "+", lerp_color(tint, SKY_ZENITH_BG, 0.15)
    return ".", lerp_color(tint, SKY_ZENITH_BG, lerp(0.55, 0.25, pulse))


def precompute_curtain_frame(
    curtain: dict[str, float | int],
    width: int,
    height: int,
    time_sec: float,
) -> tuple[list[float], list[float], list[float], list[float]]:
    """Precompute each curtain's wave edge, rays, horizontal color shift, and shimmer."""
    c_seed = int(curtain["seed"])
    drift = time_sec * float(curtain["drift_speed"])
    flare_t = time_sec * float(curtain["flare_speed"])
    base_y = float(curtain["base_y"])
    tilt = float(curtain["tilt"])
    wave_amp = float(curtain["wave_amp"])
    wave_freq = float(curtain["wave_freq"])
    ray_freq = float(curtain["ray_freq"])
    envelope_freq = float(curtain["envelope_freq"])
    intensity = float(curtain["intensity"])
    hue_offset = float(curtain["hue_offset"])
    max_x = max(1, width - 1)
    max_y = max(1, height - 1)

    edges: list[float] = []
    rays: list[float] = []
    color_shifts: list[float] = []
    for x in range(width):
        x_norm = x / max_x
        arc = math.sin(x_norm * math.pi * 2.0 + drift * 0.85) * 0.05
        wave = layered_noise_1d(x_norm * wave_freq + drift, c_seed)
        edges.append(base_y + (x_norm - 0.5) * tilt + arc + (wave - 0.5) * 2.0 * wave_amp)

        ray_a = value_noise_1d(x_norm * ray_freq + drift * 2.6, c_seed + 101)
        ray_b = value_noise_1d(x_norm * ray_freq * 1.85 - drift * 1.9, c_seed + 163)
        raw_ray = ray_a * 0.62 + ray_b * 0.38
        streak = clamp((raw_ray - 0.24) / 0.54) ** 1.55
        flare = 0.72 + 0.42 * (0.5 + 0.5 * math.sin(x_norm * 7.0 - flare_t * 2.2))

        env = fade(
            clamp(value_noise_1d(x_norm * envelope_freq + drift * 0.5, c_seed + 251) * 1.35 - 0.15)
        )
        rays.append((0.14 + 1.05 * streak * flare) * (0.28 + 0.72 * env) * intensity)

        shift_noise = value_noise_1d(x_norm * 2.6 - drift * 0.7, c_seed + 317)
        color_shifts.append(hue_offset + (shift_noise - 0.5) * 0.20)

    shimmer: list[float] = [
        0.88 + 0.12 * value_noise_1d((y / max_y) * 3.8 - drift * 1.8, c_seed + 211)
        for y in range(height)
    ]
    return edges, rays, color_shifts, shimmer


def render_frame(
    width: int,
    height: int,
    curtains: list[dict[str, float | int]],
    mountains: Mountains,
    stars: dict[tuple[int, int], tuple[float, float, RGB]],
    palette_name: str,
    time_sec: float,
) -> str:
    """Render one frame with sky gradient, 3D rays, stars, and half-block alpine mountains."""
    far_ridge = mountains[0]
    sub_h = height * 2
    rows: list[str] = []
    max_y = max(1, height - 1)
    half_w = (width - 1) * 0.5
    last_fg: RGB | None = None
    last_bg: RGB | None = None

    precomputed = [
        (c, *precompute_curtain_frame(c, width, height, time_sec))
        for c in curtains
    ]
    palette = PALETTES[palette_name]

    col_light: list[list[float]] = [[0.0, 0.0, 0.0, 0.0] for _ in range(width)]
    row_sky: list[RGB] = [
        lerp_color(SKY_ZENITH_BG, SKY_HORIZON_BG, (y / max_y) ** 1.7)
        for y in range(height)
    ]

    # Render sky, aurora curtains, and twinkling stars first.
    grid: list[list[tuple[str, RGB, RGB]]] = []
    for y in range(height):
        y_norm = y / max_y
        sky_bg = row_sky[y]
        row_cells: list[tuple[str, RGB, RGB]] = []
        top_sub = y * 2

        for x in range(width):
            # Skip full aurora math only when the entire cell is covered by mountains.
            if top_sub >= far_ridge[x]:
                row_cells.append((" ", (0, 0, 0), sky_bg))
                continue

            brightness = 0.0
            color_weight = 0.0
            r_sum = 0.0
            g_sum = 0.0
            b_sum = 0.0

            for curtain, edges, rays, color_shifts, shimmer in precomputed:
                edge_y = edges[x]
                height_above = max(0.0, edge_y - y_norm)
                vertical = curtain_falloff(
                    y_norm,
                    base_y=edge_y,
                    fade_up=float(curtain["fade_up"]),
                    fade_down=float(curtain["fade_down"]),
                )
                if vertical <= 0.015:
                    continue

                persp = float(curtain["perspective"])
                src_x = x + (x - half_w) * height_above * persp
                ray_val = sample_array(rays, src_x)

                sample = clamp(vertical * ray_val * shimmer[y])
                if sample <= 0.01:
                    continue

                brightness = 1.0 - (1.0 - brightness) * (1.0 - sample)
                height_t = clamp(height_above / 0.34 + color_shifts[x])
                r, g, b = sample_palette(palette, height_t)
                r_sum += r * sample
                g_sum += g * sample
                b_sum += b * sample
                color_weight += sample

            bg = sky_bg
            fg = (0, 0, 0)
            ch = brightness_to_char(brightness)

            if color_weight > 0.0:
                avg_r = r_sum / color_weight
                avg_g = g_sum / color_weight
                avg_b = b_sum / color_weight
                scale = 0.56 + 0.44 * (brightness ** 0.62)
                fg = (
                    int(clamp(avg_r * scale, 0, 255)),
                    int(clamp(avg_g * scale, 0, 255)),
                    int(clamp(avg_b * scale, 0, 255)),
                )
                halo = (brightness ** 1.3) * 0.28
                bg = add_color(sky_bg, (int(avg_r), int(avg_g), int(avg_b)), halo)

                cl = col_light[x]
                cl[0] += avg_r * brightness
                cl[1] += avg_g * brightness
                cl[2] += avg_b * brightness
                cl[3] += brightness

            if brightness < 0.22 and (x, y) in stars:
                star = sample_star(stars[(x, y)], time_sec)
                if star is not None:
                    ch, fg = star

            row_cells.append((ch, fg, bg))
        grid.append(row_cells)

    # Convert accumulated column light into reflection colors for mountain slopes.
    crest_reflect: list[RGB] = []
    for cl in col_light:
        w = cl[3]
        if w > 0.05:
            strength = clamp(w / 5.5)
            crest_reflect.append(
                (int((cl[0] / w) * strength), int((cl[1] / w) * strength), int((cl[2] / w) * strength))
            )
        else:
            crest_reflect.append((0, 0, 0))

    # Composite sky cells and 2x-resolution half-block mountains.
    min_ridge_sub = min(far_ridge)
    for y in range(height):
        top_sub = y * 2
        bot_sub = top_sub + 1
        parts: list[str] = []
        row_cells = grid[y]

        if bot_sub < min_ridge_sub:
            for ch, fg, bg in row_cells:
                if bg != last_bg:
                    parts.append(bg_code(bg))
                    last_bg = bg
                if ch == " ":
                    parts.append(" ")
                else:
                    if fg != last_fg:
                        parts.append(fg_code(fg))
                        last_fg = fg
                    parts.append(ch)
            rows.append("".join(parts))
            continue

        for x in range(width):
            top_mtn = mountain_subpixel_color(top_sub, x, sub_h, mountains, crest_reflect)
            bot_mtn = mountain_subpixel_color(bot_sub, x, sub_h, mountains, crest_reflect)

            if top_mtn is None and bot_mtn is None:
                ch, fg, bg = row_cells[x]
            elif top_mtn is not None and bot_mtn is not None:
                if top_mtn == bot_mtn:
                    ch, fg, bg = " ", (0, 0, 0), top_mtn
                else:
                    ch, fg, bg = HALF_BLOCK_LOWER, bot_mtn, top_mtn
            else:
                # Ridge crosses right through the middle of this cell:
                # upper half shows the sky/aurora glow, lower half shows the crisp peak!
                _, _, sky_bg = row_cells[x]
                ch, fg, bg = HALF_BLOCK_LOWER, bot_mtn or sky_bg, sky_bg

            if bg != last_bg:
                parts.append(bg_code(bg))
                last_bg = bg

            if ch == " ":
                parts.append(" ")
            else:
                if fg != last_fg:
                    parts.append(fg_code(fg))
                    last_fg = fg
                parts.append(ch)

        rows.append("".join(parts))

    return "\n".join(rows) + DEFAULT_BG + RESET


def parse_args() -> argparse.Namespace:
    """Define and parse command-line options."""
    parser = argparse.ArgumentParser(
        description="Animated ASCII aurora borealis in your terminal."
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Animation speed multiplier (default: 1.0).",
    )
    parser.add_argument(
        "--palette",
        choices=sorted(PALETTES.keys()),
        default="classic",
        help="Color palette for the aurora (default: classic).",
    )
    parser.add_argument(
        "--curtains",
        type=int,
        default=3,
        help="Number of aurora curtains to draw (default: 3).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible waves, stars, and mountains (default: 42).",
    )
    args = parser.parse_args()
    if args.curtains < 1:
        parser.error("--curtains must be at least 1.")
    return args


def run_animation(args: argparse.Namespace) -> None:
    """Run the flicker-free animation loop and clean up on Ctrl+C."""
    curtains = make_curtains(args.curtains, args.seed)
    prev_size = (0, 0)
    mountains: Mountains = ([], [], [])
    stars: dict[tuple[int, int], tuple[float, float, RGB]] = {}

    frame_dt = 1.0 / 20.0
    start_time = time.monotonic()

    sys.stdout.write(ENTER_ALT_SCREEN + HIDE_CURSOR + CLEAR_SCREEN)
    sys.stdout.flush()

    try:
        while True:
            frame_start = time.monotonic()
            size = get_terminal_size()
            width, height = size

            prefix = CURSOR_HOME
            if size != prev_size:
                mountains = build_mountains(width, height, args.seed)
                stars = build_stars(width, height, args.seed)
                prev_size = size
                prefix = CLEAR_SCREEN + CURSOR_HOME

            elapsed = (frame_start - start_time) * args.speed
            frame = render_frame(
                width, height, curtains, mountains, stars, args.palette, elapsed
            )
            sys.stdout.write(prefix + frame)
            sys.stdout.flush()

            render_time = time.monotonic() - frame_start
            sleep_for = max(0.0, frame_dt - render_time)
            if sleep_for > 0.0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write(RESET + SHOW_CURSOR + EXIT_ALT_SCREEN)
        sys.stdout.flush()


def main() -> None:
    enable_ansi()
    args = parse_args()
    run_animation(args)


if __name__ == "__main__":
    main()
