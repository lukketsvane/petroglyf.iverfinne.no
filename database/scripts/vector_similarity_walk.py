"""Full-corpus SVG rasterization, morphological embedding, nearest-neighbor search,
cross-corpus discovery, and smooth similarity walk generation (v4).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any

_FONTFORGE_BIN = r"C:\Program Files\FontForgeBuilds\bin"
if os.path.isdir(_FONTFORGE_BIN) and _FONTFORGE_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _FONTFORGE_BIN + os.pathsep + os.environ.get("PATH", "")

try:
    import cairocffi
except (ImportError, OSError):
    cairocffi = None

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.ndimage import distance_transform_edt, gaussian_filter, label as nd_label
from scipy.spatial import ConvexHull
from sklearn.decomposition import PCA


def _require_cairo() -> Any:
    if cairocffi is None:
        raise RuntimeError(
            "cairocffi (libcairo2) is required for SVG rasterization; "
            "on Windows prepend C:\\Program Files\\FontForgeBuilds\\bin to PATH."
        )
    return cairocffi


REPO_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
FIGURES_PARQUET = REPO_ROOT / "database" / "helleristninger" / "dataset" / "figures.parquet"
TRACING_SOURCES_DIR = REPO_ROOT / "database" / "research" / "tracing-sources"
DEFAULT_LOCAL_DIR = REPO_ROOT / "database" / ".local" / "vector-similarity-v4"
DEFAULT_RESULTS_DIR = REPO_ROOT / "database" / "research" / "results" / "vector-similarity-v4"

BASE_GROUPS = {"figures", "outlines", "illustrations"}

# Category inference regexes for supplements and unlabeled records
RE_SHIP = re.compile(
    r"\b(ships?|boats?|vessels?|canoes?|kayaks?|barges?|galleys?|skiffs?|skepp)\b",
    re.I,
)
RE_HUMAN = re.compile(
    r"\b(humans?|anthropomorphs?|anthropomorphic|persons?|people|warriors?|archers?|"
    r"hunters?|dancers?|acrobats?|riders?|lur[ _-]?blowers?|shamans?|orans|"
    r"stick[ _-]?figures?|masks?|man|men|woman|women|standing[ _-]?figure|seated[ _-]?figure)\b",
    re.I,
)
RE_ANIMAL = re.compile(
    r"\b(animals?|quadrupeds?|zoomorphs?|zoomorphic|elks?|moose|deer|stags?|reindeer|caribou|"
    r"horses?|equines?|bovids?|bulls?|oxen|ox|cows?|cattle|ibex|goats?|sheep|rams?|"
    r"antelopes?|elands?|rheboks?|hartebeests?|elephants?|rhinos?|rhinoceros|giraffes?|"
    r"lions?|leopards?|felines?|dogs?|wolves?|bears?|boars?|pigs?|hares?|monkeys?|baboons?|"
    r"birds?|avian|ostrich|eagles?|condors?|owls?|ducks?|swans?|cranes?|snakes?|serpents?|"
    r"lizards?|salamanders?|frogs?|toads?|turtles?|tortoises?|fish|fishes|salmon|whales?|"
    r"cetaceans?|dolphins?|seals?|crocodiles?|caimans?|llamas?|alpacas?|guanacos?|camelids?|"
    r"jaguars?|pumas?|tapirs?|butterflies|spiders?|scorpions?|bucranium|"
    r"horned[ _-]?(?:quadruped|animal|goat|ibex|bull))\b",
    re.I,
)
RE_SYMBOL = re.compile(
    r"\b(symbols?|spirals?|double[ _-]?spiral|triple[ _-]?spiral|cup[ _-]?(?:and|&)?[ _-]?rings?|"
    r"cup[ _-]?marks?|cups?|rings?|concentric|circles?|wheels?|sun[ _-]?wheels?|sunbursts?|"
    r"rayed[ _-]?suns?|stars?|crosses?|cross|swastikas?|footprints?|footmarks?|handprints?|"
    r"incised[ _-]?hand|labyrinths?|mazes?|chevrons?|zigzags?|grids?|lattices?|meanders?|"
    r"rakes?|combs?|barbed[ _-]?staff|axes?|halberds?|spearheads?|daggers?|shields?|"
    r"chariots?|ploughs?|plows?|carts?|wagons?|trees?|branching[ _-]?stems?|geometric|"
    r"rosettes?|crescents?|triskelions?|hourglass|diamonds?|lozenges?|ovals?|rectangles?|"
    r"rectangular|triangles?|arches?|arch|scrolls?|emblems?)\b",
    re.I,
)

FAMILY_TO_CAT = {
    "animal": "animal",
    "vessel": "ship",
    "human": "human",
    "symbol": "symbol",
}

CLASS_TO_CAT = {
    "bronze_age_ship": "ship",
    "stone_age_boat": "ship",
    "anthropomorph": "human",
    "hunter_warrior": "human",
    "acrobat_dancer": "human",
    "lur_blower": "human",
    "rider": "human",
    "quadruped_other": "animal",
    "elk_moose": "animal",
    "horse": "animal",
    "fish": "animal",
    "reindeer": "animal",
    "whale_cetacean": "animal",
    "bird": "animal",
    "footprint": "symbol",
    "geometric_spiral": "symbol",
    "sun_wheel": "symbol",
    "axe_weapon": "symbol",
    "tree": "symbol",
    "chariot_plough": "symbol",
    "handprint": "symbol",
}

# Tokenizer for SVG path data
_CMD_SET = set("MmLlHhVvCcSsQqTtAaZz")
_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def tokenize_svg_path(d: str) -> list[tuple[str, list[float]]]:
    """Parse an SVG path `d` string into `(command, args)` tuples, supporting all
    SVG path commands (M/m/L/l/H/h/V/v/C/c/S/s/Q/q/T/t/A/a/Z/z) including
    concatenated arc flags and implicit repeated commands.
    """
    n = len(d)
    i = 0
    ops: list[tuple[str, list[float]]] = []
    cur_cmd = ""

    def skip_sep(pos: int) -> int:
        while pos < n and d[pos] in " \t\r\n,":
            pos += 1
        return pos

    def read_num(pos: int) -> tuple[float, int]:
        pos = skip_sep(pos)
        m = _NUM_RE.match(d, pos)
        if not m:
            raise ValueError(f"Expected number at pos {pos} in path: {d[max(0, pos-15):pos+25]!r}")
        return float(m.group(0)), m.end()

    def read_flag(pos: int) -> tuple[float, int]:
        pos = skip_sep(pos)
        if pos >= n or d[pos] not in "01":
            raise ValueError(f"Expected arc flag (0/1) at pos {pos} in path: {d[max(0, pos-15):pos+25]!r}")
        return float(int(d[pos])), pos + 1

    arg_counts = {
        "M": 2, "m": 2, "L": 2, "l": 2, "H": 1, "h": 1, "V": 1, "v": 1,
        "C": 6, "c": 6, "S": 4, "s": 4, "Q": 4, "q": 4, "T": 2, "t": 2,
        "A": 7, "a": 7, "Z": 0, "z": 0,
    }

    while i < n:
        i = skip_sep(i)
        if i >= n:
            break
        ch = d[i]
        if ch in _CMD_SET:
            cur_cmd = ch
            i += 1
            if cur_cmd in ("Z", "z"):
                ops.append((cur_cmd, []))
                cur_cmd = ""
                continue
        else:
            if not cur_cmd:
                raise ValueError(f"Unexpected token {ch!r} at pos {i} with no active command")
            if cur_cmd == "M":
                cur_cmd = "L"
            elif cur_cmd == "m":
                cur_cmd = "l"

        argc = arg_counts[cur_cmd]
        if argc == 0:
            ops.append((cur_cmd, []))
            continue

        while True:
            i = skip_sep(i)
            if i >= n or d[i] in _CMD_SET:
                break
            if cur_cmd in ("A", "a"):
                rx, i = read_num(i)
                ry, i = read_num(i)
                rot, i = read_num(i)
                large_arc, i = read_flag(i)
                sweep, i = read_flag(i)
                x, i = read_num(i)
                y, i = read_num(i)
                ops.append((cur_cmd, [rx, ry, rot, large_arc, sweep, x, y]))
            else:
                vals: list[float] = []
                for _ in range(argc):
                    val, i = read_num(i)
                    vals.append(val)
                ops.append((cur_cmd, vals))
                if cur_cmd == "M":
                    cur_cmd = "L"
                elif cur_cmd == "m":
                    cur_cmd = "l"
    return ops


def _svg_arc_to_cubic_beziers(
    x1: float, y1: float, rx: float, ry: float, phi_deg: float,
    large_arc: bool, sweep: bool, x2: float, y2: float,
) -> list[tuple[float, float, float, float, float, float]]:
    """Convert an SVG elliptical arc (W3C F.6.5/F.6.6) to cubic Bezier segments."""
    if x1 == x2 and y1 == y2:
        return []
    rx = abs(rx)
    ry = abs(ry)
    if rx == 0.0 or ry == 0.0:
        return [(x1, y1, x2, y2, x2, y2)]

    phi = math.radians(phi_deg % 360.0)
    cos_phi = math.cos(phi)
    sin_phi = math.sin(phi)

    dx2 = (x1 - x2) * 0.5
    dy2 = (y1 - y2) * 0.5
    x1p = cos_phi * dx2 + sin_phi * dy2
    y1p = -sin_phi * dx2 + cos_phi * dy2

    rx_sq = rx * rx
    ry_sq = ry * ry
    x1p_sq = x1p * x1p
    y1p_sq = y1p * y1p

    lam = x1p_sq / rx_sq + y1p_sq / ry_sq
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
        rx_sq = rx * rx
        ry_sq = ry * ry

    denom = rx_sq * y1p_sq + ry_sq * x1p_sq
    if denom == 0.0:
        return [(x1, y1, x2, y2, x2, y2)]

    num = max(0.0, rx_sq * ry_sq - denom)
    coef = math.sqrt(num / denom)
    if large_arc == sweep:
        coef = -coef

    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)

    cx = cos_phi * cxp - sin_phi * cyp + (x1 + x2) * 0.5
    cy = sin_phi * cxp + cos_phi * cyp + (y1 + y2) * 0.5

    def vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        c = max(-1.0, min(1.0, dot / mag)) if mag > 0.0 else 1.0
        ang = math.acos(c)
        if ux * vy - uy * vx < 0.0:
            ang = -ang
        return ang

    ux = (x1p - cxp) / rx
    uy = (y1p - cyp) / ry
    vx = (-x1p - cxp) / rx
    vy = (-y1p - cyp) / ry

    theta1 = vec_angle(1.0, 0.0, ux, uy)
    dtheta = vec_angle(ux, uy, vx, vy)
    if not sweep and dtheta > 0.0:
        dtheta -= 2.0 * math.pi
    elif sweep and dtheta < 0.0:
        dtheta += 2.0 * math.pi

    n_segs = max(1, int(math.ceil(abs(dtheta) / (math.pi * 0.5))))
    delta = dtheta / n_segs
    alpha = (4.0 / 3.0) * math.tan(delta * 0.25)

    curves: list[tuple[float, float, float, float, float, float]] = []
    for k in range(n_segs):
        t1 = theta1 + k * delta
        t2 = t1 + delta
        cos1, sin1 = math.cos(t1), math.sin(t1)
        cos2, sin2 = math.cos(t2), math.sin(t2)

        p1x = cos1 - alpha * sin1
        p1y = sin1 + alpha * cos1
        p2x = cos2 + alpha * sin2
        p2y = sin2 - alpha * cos2

        def map_pt(px: float, py: float) -> tuple[float, float]:
            ex = rx * px
            ey = ry * py
            return (
                cos_phi * ex - sin_phi * ey + cx,
                sin_phi * ex + cos_phi * ey + cy,
            )

        c1x, c1y = map_pt(p1x, p1y)
        c2x, c2y = map_pt(p2x, p2y)
        ex, ey = map_pt(cos2, sin2)
        curves.append((c1x, c1y, c2x, c2y, ex, ey))
    return curves


def replay_ops_to_cairo(ctx: cairocffi.Context, ops: list[tuple[str, list[float]]]) -> None:
    """Replay parsed SVG path operations onto a Cairo context."""
    cx = 0.0
    cy = 0.0
    sx = 0.0
    sy = 0.0
    prev_cmd = ""
    last_cubic_cp = (0.0, 0.0)
    last_quad_cp = (0.0, 0.0)

    for cmd, args in ops:
        if cmd == "M":
            cx, cy = args[0], args[1]
            sx, sy = cx, cy
            ctx.move_to(cx, cy)
        elif cmd == "m":
            cx += args[0]
            cy += args[1]
            sx, sy = cx, cy
            ctx.move_to(cx, cy)
        elif cmd == "L":
            cx, cy = args[0], args[1]
            ctx.line_to(cx, cy)
        elif cmd == "l":
            cx += args[0]
            cy += args[1]
            ctx.line_to(cx, cy)
        elif cmd == "H":
            cx = args[0]
            ctx.line_to(cx, cy)
        elif cmd == "h":
            cx += args[0]
            ctx.line_to(cx, cy)
        elif cmd == "V":
            cy = args[0]
            ctx.line_to(cx, cy)
        elif cmd == "v":
            cy += args[0]
            ctx.line_to(cx, cy)
        elif cmd == "C":
            x1, y1, x2, y2, x, y = args
            ctx.curve_to(x1, y1, x2, y2, x, y)
            last_cubic_cp = (x2, y2)
            cx, cy = x, y
        elif cmd == "c":
            x1, y1 = cx + args[0], cy + args[1]
            x2, y2 = cx + args[2], cy + args[3]
            x, y = cx + args[4], cy + args[5]
            ctx.curve_to(x1, y1, x2, y2, x, y)
            last_cubic_cp = (x2, y2)
            cx, cy = x, y
        elif cmd == "S":
            if prev_cmd in ("C", "c", "S", "s"):
                x1 = 2.0 * cx - last_cubic_cp[0]
                y1 = 2.0 * cy - last_cubic_cp[1]
            else:
                x1, y1 = cx, cy
            x2, y2, x, y = args
            ctx.curve_to(x1, y1, x2, y2, x, y)
            last_cubic_cp = (x2, y2)
            cx, cy = x, y
        elif cmd == "s":
            if prev_cmd in ("C", "c", "S", "s"):
                x1 = 2.0 * cx - last_cubic_cp[0]
                y1 = 2.0 * cy - last_cubic_cp[1]
            else:
                x1, y1 = cx, cy
            x2, y2 = cx + args[0], cy + args[1]
            x, y = cx + args[2], cy + args[3]
            ctx.curve_to(x1, y1, x2, y2, x, y)
            last_cubic_cp = (x2, y2)
            cx, cy = x, y
        elif cmd == "Q":
            qx, qy, x, y = args
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            ctx.curve_to(c1x, c1y, c2x, c2y, x, y)
            last_quad_cp = (qx, qy)
            cx, cy = x, y
        elif cmd == "q":
            qx, qy = cx + args[0], cy + args[1]
            x, y = cx + args[2], cy + args[3]
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            ctx.curve_to(c1x, c1y, c2x, c2y, x, y)
            last_quad_cp = (qx, qy)
            cx, cy = x, y
        elif cmd == "T":
            if prev_cmd in ("Q", "q", "T", "t"):
                qx = 2.0 * cx - last_quad_cp[0]
                qy = 2.0 * cy - last_quad_cp[1]
            else:
                qx, qy = cx, cy
            x, y = args
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            ctx.curve_to(c1x, c1y, c2x, c2y, x, y)
            last_quad_cp = (qx, qy)
            cx, cy = x, y
        elif cmd == "t":
            if prev_cmd in ("Q", "q", "T", "t"):
                qx = 2.0 * cx - last_quad_cp[0]
                qy = 2.0 * cy - last_quad_cp[1]
            else:
                qx, qy = cx, cy
            x, y = cx + args[0], cy + args[1]
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            ctx.curve_to(c1x, c1y, c2x, c2y, x, y)
            last_quad_cp = (qx, qy)
            cx, cy = x, y
        elif cmd in ("A", "a"):
            rx, ry, rot, large_arc, sweep, x, y = args
            if cmd == "a":
                x += cx
                y += cy
            for c1x, c1y, c2x, c2y, ex, ey in _svg_arc_to_cubic_beziers(
                cx, cy, rx, ry, rot, bool(large_arc), bool(sweep), x, y
            ):
                ctx.curve_to(c1x, c1y, c2x, c2y, ex, ey)
            cx, cy = x, y
        elif cmd in ("Z", "z"):
            ctx.close_path()
            cx, cy = sx, sy
        prev_cmd = cmd


_HU_YS_64, _HU_XS_64 = np.mgrid[0:64, 0:64]


def _hu_log_moments(img: np.ndarray) -> np.ndarray:
    """Compute the 7 Hu log-moments from a 2D foreground array."""
    m = img.astype(np.float64)
    m00 = m.sum()
    if m00 <= 0.0:
        return np.zeros(7, dtype=np.float32)

    h, w = m.shape
    if h == 64 and w == 64:
        ys, xs = _HU_YS_64, _HU_XS_64
    else:
        ys, xs = np.mgrid[0:h, 0:w]
    cx = (xs * m).sum() / m00
    cy = (ys * m).sum() / m00
    dx = xs - cx
    dy = ys - cy
    dx2 = dx * dx
    dy2 = dy * dy
    dx3 = dx2 * dx
    dy3 = dy2 * dy

    inv_m00_2 = 1.0 / (m00 * m00)
    inv_m00_25 = 1.0 / (m00 ** 2.5)
    n20 = float((dx2 * m).sum() * inv_m00_2)
    n02 = float((dy2 * m).sum() * inv_m00_2)
    n11 = float((dx * dy * m).sum() * inv_m00_2)
    n30 = float((dx3 * m).sum() * inv_m00_25)
    n12 = float((dx * dy2 * m).sum() * inv_m00_25)
    n21 = float((dx2 * dy * m).sum() * inv_m00_25)
    n03 = float((dy3 * m).sum() * inv_m00_25)

    h1 = n20 + n02
    h2 = (n20 - n02) ** 2 + 4.0 * n11 ** 2
    h3 = (n30 - 3.0 * n12) ** 2 + (3.0 * n21 - n03) ** 2
    h4 = (n30 + n12) ** 2 + (n21 + n03) ** 2
    h5 = (
        (n30 - 3.0 * n12) * (n30 + n12) * ((n30 + n12) ** 2 - 3.0 * (n21 + n03) ** 2)
        + (3.0 * n21 - n03) * (n21 + n03) * (3.0 * (n30 + n12) ** 2 - (n21 + n03) ** 2)
    )
    h6 = (
        (n20 - n02) * ((n30 + n12) ** 2 - (n21 + n03) ** 2)
        + 4.0 * n11 * (n30 + n12) * (n21 + n03)
    )
    h7 = (
        (3.0 * n21 - n03) * (n30 + n12) * ((n30 + n12) ** 2 - 3.0 * (n21 + n03) ** 2)
        - (n30 - 3.0 * n12) * (n21 + n03) * (3.0 * (n30 + n12) ** 2 - (n21 + n03) ** 2)
    )
    raw = np.array([h1, h2, h3, h4, h5, h6, h7], dtype=np.float64)
    out = np.zeros(7, dtype=np.float32)
    for k, val in enumerate(raw):
        if val != 0.0:
            out[k] = float(-np.sign(val) * np.log10(abs(val) + 1e-12))
    return np.clip(out, -12.0, 12.0)


_FG_STRUCT = np.ones((3, 3), dtype=int)
_BG_STRUCT = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=int)


def _rasterize_to_alpha64(viewbox: str, d: str, fill_rule: str) -> tuple[np.ndarray, float, float]:
    """Rasterize one SVG path normalized by tight ink bbox into a 64x64 uint8 alpha mask."""
    cairo = _require_cairo()
    ops = tokenize_svg_path(d)
    if not ops:
        raise ValueError("Empty or invalid SVG path data")

    # Pass 1: tight ink bounding box in path coordinate space
    probe_surf = cairo.ImageSurface(cairo.FORMAT_A8, 1, 1)
    probe_ctx = cairo.Context(probe_surf)
    probe_ctx.set_fill_rule(
        cairo.FILL_RULE_EVEN_ODD if fill_rule == "evenodd" else cairo.FILL_RULE_WINDING
    )
    replay_ops_to_cairo(probe_ctx, ops)
    x1, y1, x2, y2 = probe_ctx.fill_extents()

    if not (math.isfinite(x1) and math.isfinite(y1) and math.isfinite(x2) and math.isfinite(y2)) or x2 <= x1 or y2 <= y1:
        vb: list[float] | None = None
        try:
            if isinstance(viewbox, (list, tuple)) and len(viewbox) >= 4:
                cand = [float(v) for v in viewbox[:4]]
            elif isinstance(viewbox, str):
                parts = viewbox.replace(",", " ").split()
                cand = [float(v) for v in parts[:4]] if len(parts) >= 4 else []
            else:
                cand = []
            if len(cand) == 4 and all(math.isfinite(v) for v in cand) and cand[2] > 0.0 and cand[3] > 0.0:
                vb = cand
        except (TypeError, ValueError):
            vb = None
        if vb is None:
            vb = [0.0, 0.0, 100.0, 100.0]
        x1, y1, x2, y2 = vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3]

    ink_w = max(x2 - x1, 1e-6)
    ink_h = max(y2 - y1, 1e-6)

    # Pass 2: render normalized to 64x64 with ~10% padding per side (80% span)
    size = 64
    scale = (size * 0.80) / max(ink_w, ink_h)
    tx = size * 0.5 - scale * 0.5 * (x1 + x2)
    ty = size * 0.5 - scale * 0.5 * (y1 + y2)

    surf64 = cairo.ImageSurface(cairo.FORMAT_A8, size, size)
    ctx64 = cairo.Context(surf64)
    ctx64.set_fill_rule(
        cairo.FILL_RULE_EVEN_ODD if fill_rule == "evenodd" else cairo.FILL_RULE_WINDING
    )
    ctx64.translate(tx, ty)
    ctx64.scale(scale, scale)
    replay_ops_to_cairo(ctx64, ops)
    ctx64.set_source_rgba(0.0, 0.0, 0.0, 1.0)
    ctx64.fill()

    stride = surf64.get_stride()
    alpha64 = np.frombuffer(surf64.get_data(), dtype=np.uint8).reshape(size, stride)[:, :size].copy()

    if alpha64.max() == 0:
        # Degenerate ultra-thin stroke fallback
        ctx64.new_path()
        replay_ops_to_cairo(ctx64, ops)
        ctx64.set_line_width(1.5 / max(scale, 1e-9))
        ctx64.stroke_preserve()
        ctx64.fill()
        alpha64 = np.frombuffer(surf64.get_data(), dtype=np.uint8).reshape(size, stride)[:, :size].copy()

    return alpha64, ink_w, ink_h


def _extract_features_from_alpha64(
    alpha64: np.ndarray, ink_w: float, ink_h: float, idx: int = 0
) -> tuple[bytes, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Extract binary mask, soft64, sil32, signed_chamfer32, mask32, and 46-D desc from alpha64."""
    size = 64
    scale = (size * 0.80) / max(ink_w, ink_h)
    mask64 = alpha64 >= 128
    if int(mask64.sum()) == 0:
        thresh = max(1, int(alpha64.max()) // 2)
        mask64 = alpha64 >= thresh

    if int(mask64.sum()) == 0:
        raise ValueError(f"Empty mask produced for index {idx}")

    packed_mask64 = np.packbits(mask64.reshape(-1)).tobytes()

    # Soft 64x64 for soft IoU re-ranking
    soft64_f = gaussian_filter(mask64.astype(np.float32), sigma=0.65, mode="constant", cval=0.0)
    soft64_u8 = np.rint(np.clip(soft64_f, 0.0, 1.0) * 255.0).astype(np.uint8).reshape(-1)

    # 32x32 Gaussian-smoothed silhouette (sigma=1.0)
    down32 = (alpha64.astype(np.float32) / 255.0).reshape(32, 2, 32, 2).mean(axis=(1, 3))
    sil32 = gaussian_filter(down32, sigma=1.0, mode="constant", cval=0.0).astype(np.float32).reshape(-1)

    # 32x32 crisp mask (max-pooled to preserve thin strokes) & clipped Euclidean distance transforms
    mask32 = mask64.reshape(32, 2, 32, 2).max(axis=(1, 3))
    edt_out = np.clip(distance_transform_edt(~mask32), 0.0, 8.0).astype(np.float32)
    edt_in = np.clip(distance_transform_edt(mask32), 0.0, 8.0).astype(np.float32)
    signed_chamfer32 = ((edt_out - edt_in) / 8.0).astype(np.float32).reshape(-1)

    # Shape descriptors (46 dims)
    m_u8 = mask64.astype(np.int16)
    area = float(m_u8.sum())
    pm = np.pad(m_u8, 1, mode="constant", constant_values=0)
    perim = float(np.abs(pm[1:, :] - pm[:-1, :]).sum() + np.abs(pm[:, 1:] - pm[:, :-1]).sum())
    compactness = float(np.clip((4.0 * math.pi * area) / max(perim * perim, 1.0), 0.0, 1.0))

    log_aspect = float(math.log(max(1e-3, min(1e3, ink_w / ink_h))))
    canvas_fill = float(area / (size * size))
    bbox_area_px = max(1.0, (scale * ink_w) * (scale * ink_h))
    bbox_fill = float(min(1.0, area / bbox_area_px))

    hu = _hu_log_moments(mask64)

    _, n_fg = nd_label(mask64, structure=_FG_STRUCT)
    padded_bg = np.pad(~mask64, 1, mode="constant", constant_values=True)
    _, n_bg = nd_label(padded_bg, structure=_BG_STRUCT)
    hole_count = max(0, int(n_bg) - 1)
    euler = int(n_fg) - hole_count

    proj_h = mask64.reshape(64, 16, 4).mean(axis=(0, 2)).astype(np.float32)
    proj_v = mask64.reshape(16, 4, 64).mean(axis=(1, 2)).astype(np.float32)

    desc = np.concatenate(
        [
            np.array(
                [log_aspect, canvas_fill, bbox_fill, compactness, float(n_fg), float(hole_count), float(euler)],
                dtype=np.float32,
            ),
            hu,
            proj_h,
            proj_v,
        ]
    )
    return packed_mask64, soft64_u8, sil32, signed_chamfer32, mask32.reshape(-1).astype(np.uint8), desc


def _extract_single(item: tuple[int, str, str, str]) -> tuple[
    int, bytes, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray
]:
    """Worker: rasterize one SVG path normalized by tight ink bbox and extract all features."""
    idx, viewbox, d, fill_rule = item
    alpha64, ink_w, ink_h = _rasterize_to_alpha64(viewbox, d, fill_rule)
    packed_mask64, soft64_u8, sil32, signed_chamfer32, mask32_flat, desc = _extract_features_from_alpha64(
        alpha64, ink_w, ink_h, idx=idx
    )
    return idx, packed_mask64, soft64_u8, sil32, signed_chamfer32, mask32_flat, desc


def _extract_batch(
    items: list[tuple[int, str, str, str]],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Batched worker to minimize Windows ProcessPoolExecutor IPC overhead."""
    m = len(items)
    idxs = np.empty(m, dtype=np.int32)
    soft64_u8 = np.empty((m, 4096), dtype=np.uint8)
    sil32 = np.empty((m, 1024), dtype=np.float32)
    signed_chamfer32 = np.empty((m, 1024), dtype=np.float32)
    mask32_u8 = np.empty((m, 1024), dtype=np.uint8)
    desc = np.empty((m, 46), dtype=np.float32)
    for k, (idx, vb, d, fr) in enumerate(items):
        alpha64, ink_w, ink_h = _rasterize_to_alpha64(vb, d, fr)
        _, s64, sl32, sc32, m32, dvec = _extract_features_from_alpha64(alpha64, ink_w, ink_h, idx=idx)
        idxs[k] = idx
        soft64_u8[k] = s64
        sil32[k] = sl32
        signed_chamfer32[k] = sc32
        mask32_u8[k] = m32
        desc[k] = dvec
    return idxs, soft64_u8, sil32, signed_chamfer32, mask32_u8, desc


COUNTRY_NAME_TO_ISO: dict[str, str] = {
    "ALGERIA": "DZ", "ARGENTINA": "AR", "ARMENIA": "AM", "AUSTRALIA": "AU",
    "AUSTRIA": "AT", "AZERBAIJAN": "AZ", "BOLIVIA": "BO", "BOTSWANA": "BW",
    "BRAZIL": "BR", "CANADA": "CA", "CHAD": "TD", "CHILE": "CL", "CHINA": "CN",
    "COLOMBIA": "CO", "CUBA": "CU", "DENMARK": "DK", "DOMINICAN REPUBLIC": "DO",
    "ECUADOR": "EC", "EGYPT": "EG", "ETHIOPIA": "ET", "FINLAND": "FI",
    "FRANCE": "FR", "GEORGIA": "GE", "GERMANY": "DE", "GREECE": "GR",
    "GUYANA": "GY", "INDIA": "IN", "INDONESIA": "ID", "IRAN": "IR",
    "IRELAND": "IE", "ISRAEL": "IL", "ITALY": "IT", "JAPAN": "JP",
    "JORDAN": "JO", "KAZAKHSTAN": "KZ", "KENYA": "KE", "KOREA": "KR",
    "SOUTH KOREA": "KR", "KYRGYZSTAN": "KG", "LIBYA": "LY", "MALI": "ML",
    "MAURITANIA": "MR", "MEXICO": "MX", "MONGOLIA": "MN", "MOROCCO": "MA",
    "NAMIBIA": "NA", "NEW CALEDONIA": "NC", "NEW ZEALAND": "NZ", "NIGER": "NE",
    "NORWAY": "NO", "OMAN": "OM", "PAKISTAN": "PK", "PAPUA NEW GUINEA": "PG",
    "PERU": "PE", "POLAND": "PL", "PORTUGAL": "PT", "PUERTO RICO": "PR",
    "RUSSIA": "RU", "RUSSIAN FEDERATION": "RU", "SAUDI ARABIA": "SA",
    "SCOTLAND": "GB", "SOUTH AFRICA": "ZA", "SPAIN": "ES", "SUDAN": "SD",
    "SURINAME": "SR", "SWEDEN": "SE", "SWITZERLAND": "CH", "TAJIKISTAN": "TJ",
    "TANZANIA": "TZ", "TUNISIA": "TN", "TURKEY": "TR", "UK": "GB",
    "UNITED KINGDOM": "GB", "UNITED STATES": "US", "USA": "US", "URUGUAY": "UY",
    "UZBEKISTAN": "UZ", "VANUATU": "VU", "VENEZUELA": "VE", "ZIMBABWE": "ZW",
    "EASTER ISLAND": "CL", "RAPA NUI": "CL", "HAWAII": "US",
}

ISO_TO_CONTINENT: dict[str, str] = {
    # Europe
    "AT": "Europe", "BE": "Europe", "BG": "Europe", "CH": "Europe", "CZ": "Europe",
    "DE": "Europe", "DK": "Europe", "EE": "Europe", "ES": "Europe", "FI": "Europe",
    "FR": "Europe", "GB": "Europe", "GR": "Europe", "HR": "Europe", "HU": "Europe",
    "IE": "Europe", "IS": "Europe", "IT": "Europe", "LT": "Europe", "LV": "Europe",
    "NL": "Europe", "NO": "Europe", "PL": "Europe", "PT": "Europe", "RO": "Europe",
    "RS": "Europe", "SE": "Europe", "SI": "Europe", "SK": "Europe", "UA": "Europe",
    # Africa
    "AO": "Africa", "BF": "Africa", "BW": "Africa", "CD": "Africa", "CM": "Africa",
    "DZ": "Africa", "EG": "Africa", "ER": "Africa", "ET": "Africa", "GA": "Africa",
    "GH": "Africa", "KE": "Africa", "LS": "Africa", "LY": "Africa", "MA": "Africa",
    "ML": "Africa", "MR": "Africa", "MW": "Africa", "MZ": "Africa", "NA": "Africa",
    "NE": "Africa", "NG": "Africa", "SD": "Africa", "SN": "Africa", "SO": "Africa",
    "SZ": "Africa", "TD": "Africa", "TN": "Africa", "TZ": "Africa", "UG": "Africa",
    "ZA": "Africa", "ZM": "Africa", "ZW": "Africa",
    # Asia
    "AF": "Asia", "AM": "Asia", "AZ": "Asia", "CN": "Asia", "GE": "Asia",
    "ID": "Asia", "IL": "Asia", "IN": "Asia", "IQ": "Asia", "IR": "Asia",
    "JO": "Asia", "JP": "Asia", "KG": "Asia", "KH": "Asia", "KP": "Asia",
    "KR": "Asia", "KZ": "Asia", "LA": "Asia", "LB": "Asia", "LK": "Asia",
    "MM": "Asia", "MN": "Asia", "MY": "Asia", "NP": "Asia", "OM": "Asia",
    "PH": "Asia", "PK": "Asia", "SA": "Asia", "SY": "Asia", "TH": "Asia",
    "TJ": "Asia", "TM": "Asia", "TR": "Asia", "TW": "Asia", "UZ": "Asia",
    "VN": "Asia", "YE": "Asia",
    # North America & Caribbean
    "BZ": "North America", "CA": "North America", "CR": "North America",
    "CU": "North America", "DO": "North America", "GT": "North America",
    "HN": "North America", "HT": "North America", "JM": "North America",
    "MX": "North America", "NI": "North America", "PA": "North America",
    "PR": "North America", "SV": "North America", "US": "North America",
    # South America
    "AR": "South America", "BO": "South America", "BR": "South America",
    "CL": "South America", "CO": "South America", "EC": "South America",
    "GF": "South America", "GY": "South America", "PE": "South America",
    "PY": "South America", "SR": "South America", "UY": "South America",
    "VE": "South America",
    # Oceania
    "AU": "Oceania", "FJ": "Oceania", "FM": "Oceania", "NC": "Oceania",
    "NZ": "Oceania", "PF": "Oceania", "PG": "Oceania", "SB": "Oceania",
    "TO": "Oceania", "VU": "Oceania", "WS": "Oceania",
}


def _normalize_country_code(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip()
    if not s or s.upper() == "NON_NORDIC":
        return ""
    up = s.upper()
    if re.fullmatch(r"[A-Z]{2}", up):
        return "GB" if up == "UK" else up
    return COUNTRY_NAME_TO_ISO.get(up, "")


def _infer_continent(country_iso: str, group: str = "", site: str = "") -> str:
    if not country_iso:
        return ""
    if country_iso == "RU":
        txt = f"{group} {site}".lower()
        if any(k in txt for k in ("onega", "whitesea", "white sea", "karelia", "kanozero", "zalavruga", "besov", "dagestan", "caucasus")):
            return "Europe"
        return "Asia"
    if country_iso == "CL":
        txt = f"{group} {site}".lower()
        if any(k in txt for k in ("rapa-nui", "rapa nui", "easter", "orongo", "lavachery")):
            return "Oceania"
        return "South America"
    if country_iso == "US":
        txt = f"{group} {site}".lower()
        if any(k in txt for k in ("hawaii", "puako", "oahu", "maui", "kauai")):
            return "Oceania"
        return "North America"
    return ISO_TO_CONTINENT.get(country_iso, "")


def _compute_solidity_from_mask32(mask32_flat: np.ndarray) -> float:
    """Return 2D convex-hull solidity in (0, 1] for a flattened 32x32 binary mask."""
    pts = np.argwhere(mask32_flat.reshape(32, 32) > 0)
    area = float(len(pts))
    if area < 4.0:
        return 1.0
    try:
        hull = ConvexHull(pts)
        # In 2D scipy.spatial.ConvexHull: volume = area, area = perimeter.
        hull_area = float(hull.volume) + 0.5 * float(hull.area) + 1.0
        return float(min(1.0, area / max(hull_area, 1.0)))
    except Exception:
        return 1.0


def _is_near_convex_blob(mask32_flat: np.ndarray, desc_row: np.ndarray) -> bool:
    """Return True for simple near-convex solid blobs (dots, cupmarks, filled ovals, bars)."""
    canvas_fill = float(desc_row[1])
    bbox_fill = float(desc_row[2])
    compactness = float(desc_row[3])
    n_fg = float(desc_row[4])
    hole_count = float(desc_row[5])
    if canvas_fill < 0.02:
        return True
    if n_fg <= 1.0 and hole_count <= 0.0:
        if compactness >= 0.60 and bbox_fill >= 0.62:
            return True
        if _compute_solidity_from_mask32(mask32_flat) >= 0.84:
            return True
    return False


def _item_content_hash(rec_id: str, vb: str, d: str, fr: str) -> int:
    """Deterministic 64-bit content hash for incremental raster cache reuse."""
    digest = hashlib.blake2b(f"{rec_id}\0{vb}\0{d}\0{fr}".encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "little", signed=False)


def _infer_country_from_id_or_group(rec_id: str, group: str) -> str:
    if group.startswith("eurasia-svg"):
        return "AM"
    if group.startswith(("holmberg-", "brunius-", "shfa-")):
        return "SE"
    if group.startswith("stow-"):
        return "ZA"
    if group.startswith(("mallery-", "arizona-")):
        return "US"
    if group.startswith(("simpson-", "tate-", "calderstones-", "achnabreck-", "roughting-")):
        return "GB"
    if group.startswith("table-des-marchands"):
        return "FR"
    if group.startswith("global-koch-grunberg"):
        return "BR"
    m = re.match(r"^(?:global|americas-svg)-([a-z]{2})-", rec_id)
    if m:
        return m.group(1).upper()
    if rec_id.startswith("unimus-"):
        return "NO"
    if rec_id.startswith("ksamsok-"):
        return "SE"
    return ""


def _infer_site_key(rec_id: str, group: str, pq_row: dict[str, Any] | None, ts_row: dict[str, Any] | None) -> str:
    if pq_row:
        sp = (pq_row.get("site_panel_id") or pq_row.get("site") or pq_row.get("source_id") or "").strip()
        if sp:
            return sp
    if ts_row:
        site = (ts_row.get("site") or ts_row.get("source_id") or ts_row.get("source_locator") or "").strip()
        if site:
            return site
    # Plate/panel level prefix fallback for supplements without explicit site field
    if group.startswith("eurasia-svg"):
        m = re.match(r"^(eurasia-geghama\d+-p\d+)", rec_id)
        if m:
            return m.group(1)
    if group.startswith(("stow-", "holmberg-", "brunius-")):
        m = re.match(r"^([a-z0-9-]+?-(?:p|pl)\d+)", rec_id)
        if m:
            return m.group(1)
    if group.startswith("shfa-"):
        m = re.match(r"^(shfa-\d+)", rec_id)
        if m:
            return m.group(1)
    if group.startswith("mallery-"):
        m = re.match(r"^(mallery-\d+-(?:fig|pl)\d+)", rec_id)
        if m:
            return m.group(1)
    return f"{group}:{rec_id}"


def _infer_category(
    rec_id: str, label: str, group: str,
    pq_row: dict[str, Any] | None, ts_row: dict[str, Any] | None,
) -> str:
    if pq_row:
        fam = pq_row.get("motif_family") or ""
        cls = pq_row.get("motif_class") or ""
        if fam in FAMILY_TO_CAT:
            return FAMILY_TO_CAT[fam]
        if cls in CLASS_TO_CAT:
            return CLASS_TO_CAT[cls]

    parts = [label, rec_id.replace("-", " ").replace("_", " ")]
    if ts_row:
        parts.append(str(ts_row.get("label") or ""))
        parts.append(str(ts_row.get("motif_id") or ""))
    text = " ".join(p for p in parts if p)

    if RE_SHIP.search(text):
        return "ship"
    h_hits = len(RE_HUMAN.findall(text))
    a_hits = len(RE_ANIMAL.findall(text))
    s_hits = len(RE_SYMBOL.findall(text))
    if h_hits > 0 or a_hits > 0:
        return "human" if h_hits >= a_hits else "animal"
    if s_hits > 0:
        return "symbol"
    return "unclassified"


def load_corpus(limit: int = 0, seed: int = 42) -> tuple[list[dict[str, Any]], list[tuple[str, str, str]]]:
    """Load 100% of vectors from index.json + shards and join metadata."""
    idx_data = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
    chunks_meta = idx_data["chunks"]
    records = idx_data["records"]

    # Read figures.parquet when present (absent in lightweight CI checkouts)
    pq_map: dict[str, dict[str, Any]] = {}
    if FIGURES_PARQUET.exists():
        tbl = pq.read_table(
            FIGURES_PARQUET,
            columns=["figure_id", "motif_family", "motif_class", "country", "site_panel_id", "site", "source_id"],
        )
        pq_cols = tbl.to_pydict()
        for i, fid in enumerate(pq_cols["figure_id"]):
            pq_map[fid] = {
                "motif_family": pq_cols["motif_family"][i],
                "motif_class": pq_cols["motif_class"][i],
                "country": pq_cols["country"][i],
                "site_panel_id": pq_cols["site_panel_id"][i],
                "site": pq_cols["site"][i],
                "source_id": pq_cols["source_id"][i],
            }

    # Read tracing-sources/*.json
    ts_map: dict[str, dict[str, Any]] = {}
    if TRACING_SOURCES_DIR.exists():
        for fn in sorted(TRACING_SOURCES_DIR.glob("*.json")):
            data = json.loads(fn.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for entry in data:
                    if isinstance(entry, dict) and "id" in entry:
                        ts_map[entry["id"]] = entry

    # Live web metadata (country/family/class by id) as fallback for non-parquet records
    vmeta_items: dict[str, list[Any]] = {}
    vmeta_lists: dict[str, list[str]] = {}
    vmeta_path = VECTOR_DATA_DIR / "metadata.json.gz"
    if vmeta_path.exists():
        vm = json.loads(gzip.decompress(vmeta_path.read_bytes()).decode("utf-8"))
        vmeta_items = vm.get("items", {})
        vmeta_lists = {k: vm.get(k, []) for k in ("countries", "families", "classes")}

    def _vm(rec_id: str, field: int, lst: str) -> str:
        row = vmeta_items.get(rec_id)
        if not row or not isinstance(row[field], int):
            return ""
        vals = vmeta_lists.get(lst, [])
        return vals[row[field]] if 0 <= row[field] < len(vals) else ""

    # Load all shards
    shard_paths: dict[int, dict[str, list[str]]] = {}
    for ch_idx, ch in enumerate(chunks_meta):
        raw = gzip.decompress((VECTOR_DATA_DIR / ch["file"]).read_bytes()).decode("utf-8")
        shard_paths[ch_idx] = json.loads(raw)

    if limit and limit < len(records):
        # Stratified sample across groups for smoke-testing
        rng = np.random.default_rng(seed)
        by_grp: dict[str, list[int]] = defaultdict(list)
        for i, rec in enumerate(records):
            by_grp[rec[2]].append(i)
        chosen: list[int] = []
        # Guarantee at least 1 per group, remainder proportional
        for g, idxs in sorted(by_grp.items()):
            pick = int(rng.choice(idxs))
            chosen.append(pick)
        chosen_set = set(chosen)
        rem_pool = [i for i in range(len(records)) if i not in chosen_set]
        need = max(0, limit - len(chosen))
        if need > 0 and rem_pool:
            extra = rng.choice(rem_pool, size=min(need, len(rem_pool)), replace=False).tolist()
            chosen.extend(extra)
        chosen.sort()
        selected_indices = chosen[:limit]
    else:
        selected_indices = list(range(len(records)))

    meta_rows: list[dict[str, Any]] = []
    svg_items: list[tuple[str, str, str]] = []

    for pos in selected_indices:
        rec_id, label, group, chunk_idx = records[pos]
        shard = shard_paths[chunk_idx]
        if rec_id not in shard:
            raise KeyError(f"Record {rec_id!r} missing from shard {chunks_meta[chunk_idx]['file']}")
        entry = shard[rec_id]
        vb = entry[0]
        d = entry[1]
        fr = entry[2] if len(entry) > 2 else "nonzero"
        if not d or not d.strip():
            raise ValueError(f"Empty path data for {rec_id!r}")

        pq_row = pq_map.get(rec_id)
        ts_row = ts_map.get(rec_id)
        if pq_row is None and rec_id in vmeta_items:
            fam_v, cls_v = _vm(rec_id, 3, "families"), _vm(rec_id, 4, "classes")
            if fam_v or cls_v:
                pq_row = {"motif_family": fam_v, "motif_class": cls_v, "country": "", "site_panel_id": "", "site": "", "source_id": ""}
        # What the library publishes without a name has no kind here either, whatever word its source had.
        unnamed = _vm(rec_id, 4, "classes") == "unclassified_motif"
        cat = "unclassified" if unnamed else _infer_category(rec_id, label, group, pq_row, ts_row)
        vm_country = _vm(rec_id, 0, "countries")
        country = (
            _normalize_country_code(vm_country)
            or _normalize_country_code(pq_row.get("country") if pq_row else None)
            or _normalize_country_code(ts_row.get("country") if ts_row else None)
            or _normalize_country_code(_infer_country_from_id_or_group(rec_id, group))
        )
        site_key = _infer_site_key(rec_id, group, pq_row, ts_row)
        continent = _infer_continent(country, group, site_key)
        motif_family = (pq_row.get("motif_family") if pq_row else None) or ""
        motif_class = (pq_row.get("motif_class") if pq_row else None) or ""

        meta_rows.append(
            {
                "id": rec_id,
                "label": label,
                "group": group,
                "category": cat,
                "motif_family": motif_family,
                "motif_class": motif_class,
                "country": country,
                "continent": continent,
                "site_panel_id": site_key,
                "is_supplement": group not in BASE_GROUPS,
            }
        )
        svg_items.append((vb, d, fr))

    return meta_rows, svg_items


def _l2_normalize(arr: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-8)
    return (arr / norms).astype(np.float32)


def build_embedding_with_state(
    sil32: np.ndarray, signed_chamfer32: np.ndarray, desc: np.ndarray, n_components: int = 128, seed: int = 42
) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """Build L2-normalized 128-dim PCA composite embedding, 64-dim int8 web embedding, and PCA state."""
    n = sil32.shape[0]
    composite = np.empty((n, 2094), dtype=np.float32)

    norms1 = np.maximum(np.linalg.norm(sil32, axis=1, keepdims=True), 1e-8)
    np.divide(sil32, norms1, out=composite[:, :1024])

    norms2 = np.maximum(np.linalg.norm(signed_chamfer32, axis=1, keepdims=True), 1e-8)
    np.divide(signed_chamfer32, norms2, out=composite[:, 1024:2048])
    composite[:, 1024:2048] *= 0.8

    mean = desc.mean(axis=0, keepdims=True)
    std = np.maximum(desc.std(axis=0, keepdims=True), 1e-6)
    desc_z = np.clip((desc - mean) / std, -5.0, 5.0).astype(np.float32, copy=False)
    norms3 = np.maximum(np.linalg.norm(desc_z, axis=1, keepdims=True), 1e-8)
    np.divide(desc_z, norms3, out=composite[:, 2048:])
    composite[:, 2048:] *= 0.6

    k = min(n_components, composite.shape[0] - 1, composite.shape[1])
    pca = PCA(n_components=k, svd_solver="randomized", random_state=seed)
    proj = pca.fit_transform(composite).astype(np.float32)
    del composite
    emb_128d = _l2_normalize(proj)

    web_dim = min(64, k)
    emb_64d_f32 = _l2_normalize(emb_128d[:, :web_dim])
    emb_64d_int8 = np.rint(np.clip(emb_64d_f32 * 127.0, -127.0, 127.0)).astype(np.int8)
    evr = pca.explained_variance_ratio_.astype(np.float32)
    pca_state: dict[str, np.ndarray] = {
        "desc_mean": mean.reshape(-1).astype(np.float32),
        "desc_std": std.reshape(-1).astype(np.float32),
        "pca_mean": pca.mean_.astype(np.float32),
        "components_64": pca.components_[:web_dim].astype(np.float32),
        "explained_variance_ratio": evr,
        "evr_128": np.float32(evr.sum()),
        "evr_64": np.float32(evr[:web_dim].sum()),
    }
    return emb_128d, emb_64d_int8, pca_state


def build_embedding(
    sil32: np.ndarray, signed_chamfer32: np.ndarray, desc: np.ndarray, n_components: int = 128, seed: int = 42
) -> tuple[np.ndarray, float]:
    """Build L2-normalized 128-dim PCA composite embedding."""
    emb, _, pca_state = build_embedding_with_state(sil32, signed_chamfer32, desc, n_components=n_components, seed=seed)
    return emb, float(pca_state["evr_128"])


def compute_reranked_neighbors(
    emb: np.ndarray,
    soft64_u8: np.ndarray,
    signed_chamfer32: np.ndarray,
    mask32_u8: np.ndarray,
    cand_k: int = 50,
    keep_k: int = 15,
    batch_size: int = 512,
    workers: int = 1,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Exact chunked NxN cosine top-50 search followed by fast uint8/int32 + Chamfer re-ranking."""
    n = emb.shape[0]
    k_cand = min(cand_k, n - 1)
    k_keep = min(keep_k, k_cand)

    # Precompute Chamfer & soft64 sums
    edt_out = np.maximum(signed_chamfer32, 0.0) * 8.0
    edt_in = np.maximum(-signed_chamfer32, 0.0) * 8.0
    m32_f = mask32_u8.astype(np.float32)
    area_fg = np.maximum(m32_f.sum(axis=1), 1.0)
    area_bg = np.maximum(1024.0 - area_fg, 1.0)
    edt_in_sum = edt_in.sum(axis=1)
    soft64_sum = soft64_u8.sum(axis=1, dtype=np.int32)

    top50_idx = np.empty((n, k_cand), dtype=np.int32)
    nn_idx = np.empty((n, k_keep), dtype=np.int32)
    nn_comb = np.empty((n, k_keep), dtype=np.float32)
    nn_cos = np.empty((n, k_keep), dtype=np.float32)
    nn_siou = np.empty((n, k_keep), dtype=np.float32)
    nn_chamf = np.empty((n, k_keep), dtype=np.float32)

    n_threads = max(1, min(workers, 8))
    emb_t = emb.T

    def _argpart_and_rerank_slice(i0: int, r0: int, r1: int, sims_chunk: np.ndarray) -> None:
        # Multithreaded argpartition + BLAS-lock-free Chamfer/soft-IoU rerank
        b_sub = r1 - r0
        part = np.argpartition(sims_chunk, kth=n - k_cand, axis=1)[:, -k_cand:]
        row_idx = np.arange(b_sub)[:, None]
        part_sims = sims_chunk[row_idx, part]
        order = np.argsort(-part_sims, axis=1)
        cands_sub = part[row_idx, order].astype(np.int32, copy=False)
        cos_sub = part_sims[row_idx, order]
        top50_idx[i0 + r0 : i0 + r1] = cands_sub

        for local_r in range(b_sub):
            qi = i0 + r0 + local_r
            cands = cands_sub[local_r]
            cos_v = cos_sub[local_r]

            q64 = soft64_u8[qi]
            c64 = soft64_u8[cands]
            inter = np.minimum(q64, c64).sum(axis=1, dtype=np.int32)
            union = soft64_sum[qi] + soft64_sum[cands] - inter
            siou_v = (inter / np.maximum(union, 1)).astype(np.float32)

            mr = m32_f[qi]
            eo = edt_out[qi]
            ei = edt_in[qi]
            d_fg_q_to_c = (edt_out[cands] * mr).sum(axis=1) / area_fg[qi]
            d_fg_c_to_q = (m32_f[cands] * eo).sum(axis=1) / area_fg[cands]
            d_bg_q_to_c = (edt_in_sum[cands] - (edt_in[cands] * mr).sum(axis=1)) / area_bg[qi]
            d_bg_c_to_q = (edt_in_sum[qi] - (m32_f[cands] * ei).sum(axis=1)) / area_bg[cands]
            d_sym = 0.7 * 0.5 * (d_fg_q_to_c + d_fg_c_to_q) + 0.3 * 0.5 * (d_bg_q_to_c + d_bg_c_to_q)
            chamf_v = np.exp(-d_sym / 1.5).astype(np.float32)

            comb_v = (0.45 * cos_v + 0.35 * siou_v + 0.20 * chamf_v).astype(np.float32)
            rerank = np.argsort(-comb_v)[:k_keep]

            nn_idx[qi] = cands[rerank]
            nn_comb[qi] = comb_v[rerank]
            nn_cos[qi] = cos_v[rerank]
            nn_siou[qi] = siou_v[rerank]
            nn_chamf[qi] = chamf_v[rerank]

    pool = ThreadPoolExecutor(max_workers=n_threads) if (n_threads > 1 and n >= 1000) else None
    t_nn0 = time.perf_counter()
    try:
        for i0 in range(0, n, batch_size):
            i1 = min(n, i0 + batch_size)
            b = i1 - i0
            sims = emb[i0:i1] @ emb_t
            sims[np.arange(b), np.arange(i0, i1)] = -np.inf

            if pool is not None and b >= n_threads * 4:
                step = (b + n_threads - 1) // n_threads
                futs = [
                    pool.submit(_argpart_and_rerank_slice, i0, r0, min(b, r0 + step), sims[r0 : min(b, r0 + step)])
                    for r0 in range(0, b, step)
                ]
                for f in futs:
                    f.result()
            else:
                _argpart_and_rerank_slice(i0, 0, b, sims)
            del sims
            if n >= 10000 and (i1 == n or (i1 % 16384) < batch_size):
                print(f"[nn] {i1}/{n} ({time.perf_counter() - t_nn0:.1f}s)", flush=True)
    finally:
        if pool is not None:
            pool.shutdown(wait=True)

    return top50_idx, nn_idx, nn_comb, nn_cos, nn_siou, nn_chamf


def _mean_closed_sim(emb: np.ndarray, order: np.ndarray) -> float:
    if len(order) < 2:
        return 1.0
    nxt = np.roll(order, -1)
    return float(np.sum(emb[order] * emb[nxt], axis=1).mean())


def build_smooth_walk(
    subset_indices: np.ndarray,
    emb: np.ndarray,
    top50_global: np.ndarray | None = None,
    window: int = 250,
    max_passes: int = 4,
) -> dict[str, Any]:
    """Build smooth closed-loop walk using greedy NN + windowed & candidate 2-opt."""
    m = len(subset_indices)
    if m <= 2:
        return {
            "count": m,
            "is_closed_loop": True,
            "baseline_mean_adj_sim": _mean_closed_sim(emb, subset_indices),
            "greedy_mean_adj_sim": _mean_closed_sim(emb, subset_indices),
            "optimized_mean_adj_sim": _mean_closed_sim(emb, subset_indices),
            "order_indices": subset_indices.tolist(),
        }

    baseline_sim = _mean_closed_sim(emb, subset_indices)
    sub_emb = emb[subset_indices]

    # Map global index -> local subset index if top50_global provided
    local_cands: list[list[int]] | None = None
    if top50_global is not None:
        g2l = {int(g): l for l, g in enumerate(subset_indices)}
        local_cands = []
        for g in subset_indices:
            cands = [g2l[int(nb)] for nb in top50_global[int(g)] if int(nb) in g2l]
            local_cands.append(cands)

    # Pick start node closest to subset centroid
    centroid = sub_emb.mean(axis=0)
    c_norm = np.linalg.norm(centroid)
    if c_norm > 1e-8:
        centroid /= c_norm
    start_local = int(np.argmax(sub_emb @ centroid))

    # Greedy nearest-neighbor tour with shrinking active-unvisited pool for fast 100k+ fallbacks
    visited = np.zeros(m, dtype=bool)
    tour = np.empty(m, dtype=np.int32)
    cur = start_local
    tour[0] = cur
    visited[cur] = True

    active_idx = np.arange(m, dtype=np.int32)
    active_emb = sub_emb
    next_compact_at = max(512, m // 4)

    for step in range(1, m):
        nxt = -1
        if local_cands is not None:
            for c in local_cands[cur]:
                if not visited[c]:
                    nxt = c
                    break
        if nxt == -1:
            if step >= next_compact_at and len(active_idx) > 256:
                active_idx = np.flatnonzero(~visited).astype(np.int32)
                active_emb = sub_emb[active_idx]
                rem = len(active_idx)
                next_compact_at = step + max(256, rem // 2)
            sims = active_emb @ sub_emb[cur]
            if len(active_idx) == m:
                sims[visited] = -np.inf
                nxt = int(np.argmax(sims))
            else:
                sims[visited[active_idx]] = -np.inf
                nxt = int(active_idx[int(np.argmax(sims))])
        tour[step] = nxt
        visited[nxt] = True
        cur = nxt

    greedy_sim = _mean_closed_sim(sub_emb, tour)

    # Windowed + candidate-neighbor 2-opt on closed loop
    pos_of = np.empty(m, dtype=np.int32)
    pos_of[tour] = np.arange(m, dtype=np.int32)

    w = min(window, m - 2)
    eps = 1e-7
    passes = max_passes if m > 500 else 12
    for _pass in range(passes):
        improved = False
        tour_emb = sub_emb[tour]
        adj_sims = np.sum(tour_emb * np.roll(tour_emb, -1, axis=0), axis=1)
        for i in range(m):
            a = tour[i]
            i_next = (i + 1) % m
            b = tour[i_next]
            va = sub_emb[a]
            vb = sub_emb[b]
            ab_sim = float(adj_sims[i])

            best_j = -1
            best_gain = eps

            if m <= 500:
                j_end = m - 1 if i == 0 else m
                if i + 2 < j_end:
                    js = np.arange(i + 2, j_end)
                    cs = tour[js]
                    ds = tour[(js + 1) % m]
                    gains = (sub_emb[cs] @ va + sub_emb[ds] @ vb) - (ab_sim + adj_sims[js])
                    loc_best = int(np.argmax(gains))
                    if gains[loc_best] > best_gain:
                        best_gain = float(gains[loc_best])
                        best_j = int(js[loc_best])
            else:
                j_limit = m - 1 if i == 0 else m
                max_j = min(j_limit - 1, i + w)
                cand_js: list[int] = list(range(i + 2, max_j + 1)) if i + 2 <= max_j else []
                if local_cands is not None:
                    for c in local_cands[a]:
                        pj = int(pos_of[c])
                        if i + 2 <= pj < j_limit:
                            cand_js.append(pj)
                    for d_cand in local_cands[b]:
                        pj = int(pos_of[d_cand]) - 1
                        if i + 2 <= pj < j_limit:
                            cand_js.append(pj)
                if cand_js:
                    js = np.asarray(cand_js, dtype=np.int32)
                    cs = tour[js]
                    ds = tour[(js + 1) % m]
                    gains = (sub_emb[cs] @ va + sub_emb[ds] @ vb) - (ab_sim + adj_sims[js])
                    loc_best = int(np.argmax(gains))
                    if gains[loc_best] > best_gain:
                        best_gain = float(gains[loc_best])
                        best_j = int(js[loc_best])

            if best_j != -1:
                tour[i + 1 : best_j + 1] = tour[i + 1 : best_j + 1][::-1]
                pos_of[tour[i + 1 : best_j + 1]] = np.arange(i + 1, best_j + 1, dtype=np.int32)
                # Reversing a segment preserves every interior edge's cosine similarity.
                adj_sims[i + 1 : best_j] = adj_sims[i + 1 : best_j][::-1]
                adj_sims[i] = np.sum(sub_emb[tour[i]] * sub_emb[tour[i + 1]])
                adj_sims[best_j] = np.sum(sub_emb[tour[best_j]] * sub_emb[tour[(best_j + 1) % m]])
                improved = True

        if not improved:
            break

    opt_sim = _mean_closed_sim(sub_emb, tour)
    assert len(set(tour.tolist())) == m, "Walk tour is not a valid permutation"
    global_order = subset_indices[tour]
    if m >= 2:
        nxt_emb = sub_emb[np.roll(tour, -1)]
        step_sims = [round(float(x), 5) for x in np.sum(sub_emb[tour] * nxt_emb, axis=1).tolist()]
    else:
        step_sims = []
    return {
        "count": m,
        "is_closed_loop": True,
        "baseline_mean_adj_sim": round(baseline_sim, 6),
        "greedy_mean_adj_sim": round(greedy_sim, 6),
        "optimized_mean_adj_sim": round(opt_sim, 6),
        "step_sims": step_sims,
        "order_indices": global_order.tolist(),
    }


def select_highlight_indices(meta_rows: list[dict[str, Any]], target: int = 450, seed: int = 42) -> np.ndarray:
    """Stratified sample (~450) covering every group and category cleanly."""
    rng = np.random.default_rng(seed)
    n = len(meta_rows)
    if n <= target:
        return np.arange(n, dtype=np.int32)

    by_grp_cat: dict[tuple[str, str], list[int]] = defaultdict(list)
    by_grp: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(meta_rows):
        by_grp_cat[(r["group"], r["category"])].append(i)
        by_grp[r["group"]].append(i)

    chosen: set[int] = set()
    # At least 1 per group
    for grp, idxs in sorted(by_grp.items()):
        chosen.add(int(rng.choice(idxs)))
    # At least 1 per (group, category) if budget allows
    for key, idxs in sorted(by_grp_cat.items()):
        if len(chosen) < target:
            chosen.add(int(rng.choice(idxs)))

    # Fill remainder proportionally across (category, is_supplement) strata
    rem = target - len(chosen)
    if rem > 0:
        strata: dict[tuple[str, bool], list[int]] = defaultdict(list)
        for i, r in enumerate(meta_rows):
            if i not in chosen:
                strata[(r["category"], bool(r["is_supplement"]))].append(i)
        total_avail = sum(len(v) for v in strata.values())
        for key, idxs in sorted(strata.items()):
            quota = max(1, int(round(rem * len(idxs) / max(1, total_avail))))
            take = min(quota, len(idxs), max(0, target - len(chosen)))
            if take > 0:
                picks = rng.choice(idxs, size=take, replace=False).tolist()
                chosen.update(int(x) for x in picks)

    # Top up or trim to exact target
    if len(chosen) < target:
        pool = [i for i in range(n) if i not in chosen]
        extra = rng.choice(pool, size=min(target - len(chosen), len(pool)), replace=False).tolist()
        chosen.update(int(x) for x in extra)
    elif len(chosen) > target:
        chosen_list = sorted(chosen)
        chosen = set(rng.choice(chosen_list, size=target, replace=False).tolist())

    return np.array(sorted(chosen), dtype=np.int32)


def select_cross_corpus_matches(
    cross_candidates: list[tuple[float, int, int, float, float, float]],
    meta_rows: list[dict[str, Any]],
    mask32_u8: np.ndarray,
    desc: np.ndarray,
    target: int = 200,
) -> list[dict[str, Any]]:
    """Select top non-duplicate, non-blob cross-corpus matches prioritizing multi-continent parallels."""
    cross_candidates_sorted = sorted(cross_candidates, key=lambda x: -x[0])
    blob_cache: dict[int, bool] = {}

    def is_blob(idx: int) -> bool:
        val = blob_cache.get(idx)
        if val is None:
            val = _is_near_convex_blob(mask32_u8[idx], desc[idx])
            blob_cache[idx] = val
        return val

    seen_pairs: set[tuple[int, int]] = set()
    seen_site_pairs: set[tuple[str, str]] = set()
    seen_ids: set[int] = set()
    country_pair_counts: Counter[tuple[str, str]] = Counter()
    continent_pair_counts: Counter[tuple[str, str]] = Counter()
    chosen: list[dict[str, Any]] = []

    def try_add(
        comb: float,
        i: int,
        j: int,
        cosv: float,
        siou: float,
        chmv: float,
        *,
        require_unique_id: bool = True,
        require_non_blob: bool = True,
        max_per_country_pair: int | None = None,
        max_per_continent_pair: int | None = None,
    ) -> bool:
        if len(chosen) >= target:
            return False
        pair = (i, j) if i < j else (j, i)
        if pair in seen_pairs:
            return False
        if require_unique_id and (i in seen_ids or j in seen_ids):
            return False
        sa = meta_rows[i]["site_panel_id"]
        sb = meta_rows[j]["site_panel_id"]
        spair = (sa, sb) if sa <= sb else (sb, sa)
        if spair in seen_site_pairs:
            return False
        if require_non_blob and (is_blob(i) or is_blob(j)):
            return False

        ma, mb = meta_rows[i], meta_rows[j]
        ca, cb = ma.get("country", ""), mb.get("country", "")
        ka, kb = ma.get("continent", ""), mb.get("continent", "")
        cpair = (ca, cb) if ca <= cb else (cb, ca)
        kpair = (ka, kb) if ka <= kb else (kb, ka)

        if max_per_country_pair is not None and ca and cb:
            if country_pair_counts[cpair] >= max_per_country_pair:
                return False
        if max_per_continent_pair is not None and ka and kb:
            if continent_pair_counts[kpair] >= max_per_continent_pair:
                return False

        seen_pairs.add(pair)
        seen_site_pairs.add(spair)
        seen_ids.add(i)
        seen_ids.add(j)
        if ca and cb:
            country_pair_counts[cpair] += 1
        if ka and kb:
            continent_pair_counts[kpair] += 1

        chosen.append(
            {
                "rank": 0,
                "id_a": ma["id"],
                "group_a": ma["group"],
                "label_a": ma["label"],
                "category_a": ma["category"],
                "country_a": ca,
                "continent_a": ka,
                "site_a": ma["site_panel_id"],
                "id_b": mb["id"],
                "group_b": mb["group"],
                "label_b": mb["label"],
                "category_b": mb["category"],
                "country_b": cb,
                "continent_b": kb,
                "site_b": mb["site_panel_id"],
                "is_cross_country": bool(ca and cb and ca != cb),
                "is_cross_continent": bool(ka and kb and ka != kb),
                "combined_sim": round(comb, 6),
                "cosine_sim": round(cosv, 6),
                "soft_iou": round(siou, 6),
                "chamfer_sim": round(chmv, 6),
            }
        )
        return True

    def _has_classified(i: int, j: int) -> bool:
        return meta_rows[i]["category"] != "unclassified" or meta_rows[j]["category"] != "unclassified"

    def _both_classified(i: int, j: int) -> bool:
        return meta_rows[i]["category"] != "unclassified" and meta_rows[j]["category"] != "unclassified"

    def _is_xcont(i: int, j: int) -> bool:
        ka, kb = meta_rows[i].get("continent", ""), meta_rows[j].get("continent", "")
        ca, cb = meta_rows[i].get("country", ""), meta_rows[j].get("country", "")
        return bool(ka and kb and ka != kb and ca and cb and ca != cb)

    def _is_xctry(i: int, j: int) -> bool:
        ca, cb = meta_rows[i].get("country", ""), meta_rows[j].get("country", "")
        return bool(ca and cb and ca != cb)

    # Tier 1a: Multi-continent parallels where both motifs are classified (diversity-capped)
    t1_target = int(target * 0.65)
    for comb, i, j, cosv, siou, chmv in cross_candidates_sorted:
        if len(chosen) >= t1_target:
            break
        if _is_xcont(i, j) and _both_classified(i, j):
            try_add(comb, i, j, cosv, siou, chmv, max_per_country_pair=3, max_per_continent_pair=18)

    # Tier 1b: Multi-continent parallels (at least one classified, then any non-blob)
    for pred in (_has_classified, lambda _i, _j: True):
        for comb, i, j, cosv, siou, chmv in cross_candidates_sorted:
            if len(chosen) >= t1_target:
                break
            if _is_xcont(i, j) and pred(i, j):
                try_add(comb, i, j, cosv, siou, chmv, max_per_country_pair=4, max_per_continent_pair=24)

    # Tier 2: Cross-country parallels (same or different continent, diversity-capped)
    for pred in (_both_classified, _has_classified, lambda _i, _j: True):
        for comb, i, j, cosv, siou, chmv in cross_candidates_sorted:
            if len(chosen) >= target:
                break
            if _is_xctry(i, j) and pred(i, j):
                try_add(comb, i, j, cosv, siou, chmv, max_per_country_pair=5)

    # Tier 3: Remaining cross-country without country-pair cap, then cross-group non-blobs
    for pred in (_is_xctry, lambda _i, _j: True):
        for comb, i, j, cosv, siou, chmv in cross_candidates_sorted:
            if len(chosen) >= target:
                break
            if pred(i, j):
                try_add(comb, i, j, cosv, siou, chmv)

    # Tier 4: Fallback for tiny/synthetic corpora (relax unique-id, then non-blob)
    if len(chosen) < target:
        for comb, i, j, cosv, siou, chmv in cross_candidates_sorted:
            if len(chosen) >= target:
                break
            try_add(comb, i, j, cosv, siou, chmv, require_unique_id=False, require_non_blob=True)
    if len(chosen) < target:
        for comb, i, j, cosv, siou, chmv in cross_candidates_sorted:
            if len(chosen) >= target:
                break
            try_add(comb, i, j, cosv, siou, chmv, require_unique_id=False, require_non_blob=False)

    # Rank final selection cleanly: multi-continent & cross-country high-similarity first
    chosen.sort(
        key=lambda m: (
            -int(m["is_cross_continent"]),
            -int(m["is_cross_country"]),
            -m["combined_sim"],
        )
    )
    for rank_i, item in enumerate(chosen, start=1):
        item["rank"] = rank_i
    return chosen


def _load_or_rasterize_features(
    meta_rows: list[dict[str, Any]],
    svg_items: list[tuple[str, str, str]],
    ids_sha256: str,
    cache_path: Path,
    workers: int,
    save_cache: bool,
    seed_cache: Path | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Rasterize SVGs with exact-corpus AND incremental per-item content-hash cache reuse."""
    t1 = time.perf_counter()
    n = len(meta_rows)
    item_hashes = np.array(
        [_item_content_hash(meta_rows[i]["id"], vb, d, fr) for i, (vb, d, fr) in enumerate(svg_items)],
        dtype=np.uint64,
    )

    candidate_caches: list[Path] = []
    if cache_path.exists():
        candidate_caches.append(cache_path)
    if seed_cache is not None and seed_cache.exists() and seed_cache.resolve() != cache_path.resolve():
        candidate_caches.append(seed_cache)

    # Fast exact-corpus cache hit
    for cp in candidate_caches:
        try:
            with np.load(cp, allow_pickle=False) as cz:
                if str(cz["ids_sha256"].item()) == ids_sha256 and cz["sil32"].shape[0] == n:
                    soft64_u8 = cz["soft64_u8"]
                    sil32 = cz["sil32"]
                    signed_chamfer32 = cz["signed_chamfer32"]
                    mask32_u8 = cz["mask32_u8"]
                    desc = cz["desc"]
                    print(f"[raster] loaded exact cached features for {n} vectors from {cp.name} in {time.perf_counter() - t1:.2f}s")
                    return soft64_u8, sil32, signed_chamfer32, mask32_u8, desc
        except Exception:
            pass

    soft64_u8 = np.empty((n, 4096), dtype=np.uint8)
    sil32 = np.empty((n, 1024), dtype=np.float32)
    signed_chamfer32 = np.empty((n, 1024), dtype=np.float32)
    mask32_u8 = np.empty((n, 1024), dtype=np.uint8)
    desc = np.empty((n, 46), dtype=np.float32)
    filled = np.zeros(n, dtype=bool)
    reused_total = 0

    # Incremental per-item reuse from any cache containing item_hashes
    for cp in candidate_caches:
        if filled.all():
            break
        try:
            with np.load(cp, allow_pickle=False) as cz:
                if "item_hashes" not in cz:
                    continue
                old_hashes = cz["item_hashes"]
                h2old = {int(h): idx for idx, h in enumerate(old_hashes.tolist())}
                dst_idxs: list[int] = []
                src_idxs: list[int] = []
                for i in range(n):
                    if filled[i]:
                        continue
                    old_i = h2old.get(int(item_hashes[i]))
                    if old_i is not None:
                        dst_idxs.append(i)
                        src_idxs.append(old_i)
                if dst_idxs:
                    dst_arr = np.array(dst_idxs, dtype=np.int32)
                    src_arr = np.array(src_idxs, dtype=np.int32)
                    soft64_u8[dst_arr] = cz["soft64_u8"][src_arr]
                    sil32[dst_arr] = cz["sil32"][src_arr]
                    signed_chamfer32[dst_arr] = cz["signed_chamfer32"][src_arr]
                    mask32_u8[dst_arr] = cz["mask32_u8"][src_arr]
                    desc[dst_arr] = cz["desc"][src_arr]
                    filled[dst_arr] = True
                    reused_total += len(dst_idxs)
                    print(
                        f"[raster] incrementally reused {len(dst_idxs)}/{n} cached vectors "
                        f"from {cp} in {time.perf_counter() - t1:.2f}s"
                    )
        except Exception:
            continue

    missing_indices = np.flatnonzero(~filled).tolist()
    n_miss = len(missing_indices)
    if n_miss > 0:
        tasks = [(i, svg_items[i][0], svg_items[i][1], svg_items[i][2]) for i in missing_indices]
        if workers > 1 and n_miss >= 100:
            batch_size = max(128, min(512, n_miss // max(1, workers * 4)))
            batches = [tasks[i0 : i0 + batch_size] for i0 in range(0, n_miss, batch_size)]
            done_cnt = 0
            with ProcessPoolExecutor(max_workers=workers) as ex:
                for idxs, s64, sl32, sc32, m32, dvec in ex.map(_extract_batch, batches):
                    soft64_u8[idxs] = s64
                    sil32[idxs] = sl32
                    signed_chamfer32[idxs] = sc32
                    mask32_u8[idxs] = m32
                    desc[idxs] = dvec
                    done_cnt += len(idxs)
                    if done_cnt % 4000 < batch_size or done_cnt == n_miss:
                        print(f"[raster] {done_cnt}/{n_miss} new ({reused_total} cached, {time.perf_counter() - t1:.1f}s)")
        else:
            for t in tasks:
                idx, _, s64, sl32, sc32, m32, dvec = _extract_single(t)
                soft64_u8[idx] = s64
                sil32[idx] = sl32
                signed_chamfer32[idx] = sc32
                mask32_u8[idx] = m32
                desc[idx] = dvec

    assert not np.isnan(sil32).any() and not np.isnan(signed_chamfer32).any() and not np.isnan(desc).any()
    assert (mask32_u8.sum(axis=1) > 0).all()
    if save_cache:
        np.savez(
            cache_path,
            ids_sha256=np.array(ids_sha256),
            item_hashes=item_hashes,
            soft64_u8=soft64_u8,
            sil32=sil32,
            signed_chamfer32=signed_chamfer32,
            mask32_u8=mask32_u8,
            desc=desc,
        )
    print(
        f"[raster] ready {n} vectors ({n_miss} rasterized, {reused_total} reused) "
        f"in {time.perf_counter() - t1:.2f}s (0 NaNs, 0 empty masks)"
    )
    return soft64_u8, sil32, signed_chamfer32, mask32_u8, desc


def run_pipeline(
    limit: int,
    workers: int,
    seed: int,
    local_dir: Path,
    results_dir: Path,
    export_web: bool = False,
    seed_cache: Path | None = None,
    out_web_dir: Path | None = None,
) -> None:
    _require_cairo()
    t0 = time.perf_counter()
    local_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    meta_rows, svg_items = load_corpus(limit=limit, seed=seed)
    n = len(meta_rows)
    ids_sha256 = hashlib.sha256("\n".join(r["id"] for r in meta_rows).encode("utf-8")).hexdigest()
    print(f"[load] loaded {n} vectors in {time.perf_counter() - t0:.2f}s")

    # Multiprocessing rasterization & feature extraction (with exact + incremental per-item cache)
    cache_path = local_dir / "raster_cache.npz"
    soft64_u8, sil32, signed_chamfer32, mask32_u8, desc = _load_or_rasterize_features(
        meta_rows=meta_rows,
        svg_items=svg_items,
        ids_sha256=ids_sha256,
        cache_path=cache_path,
        workers=workers,
        save_cache=(limit == 0),
        seed_cache=seed_cache,
    )
    del svg_items

    # Build 128-dim PCA composite embedding + 64-dim web projection state
    t2 = time.perf_counter()
    emb, emb_64d_int8, pca_state = build_embedding_with_state(
        sil32, signed_chamfer32, desc, n_components=128, seed=seed
    )
    del sil32
    evr_sum = float(pca_state["evr_128"])
    evr64_sum = float(pca_state["evr_64"])
    assert not np.isnan(emb).any()
    np.save(local_dir / "emb_128d.npy", emb)
    np.save(local_dir / "emb_64d_int8.npy", emb_64d_int8)
    np.savez_compressed(local_dir / "pca_64d_state.npz", **pca_state)
    print(
        f"[embed] {emb.shape} embedding built in {time.perf_counter() - t2:.2f}s "
        f"(EVR128={evr_sum:.4f}, EVR64={evr64_sum:.4f})"
    )

    # Exact NxN cosine + top-50 re-ranking
    t3 = time.perf_counter()
    top50_idx, nn_idx, nn_comb, nn_cos, nn_siou, nn_chamf = compute_reranked_neighbors(
        emb, soft64_u8, signed_chamfer32, mask32_u8, cand_k=50, keep_k=15, batch_size=512, workers=workers
    )
    del soft64_u8, signed_chamfer32
    k_web = min(12, nn_idx.shape[1])
    np.savez_compressed(
        local_dir / "nn_top12.npz",
        nn_idx=nn_idx[:, :k_web],
        nn_comb=nn_comb[:, :k_web],
        nn_cos=nn_cos[:, :k_web],
        nn_siou=nn_siou[:, :k_web],
        nn_chamf=nn_chamf[:, :k_web],
        ids=np.array([r["id"] for r in meta_rows]),
        categories=np.array([r["category"] for r in meta_rows]),
    )
    print(f"[nn] exact search + top-50 rerank finished in {time.perf_counter() - t3:.2f}s")

    # Save nearest_neighbors_all.parquet + collect cross-wave near-duplicates (>=0.985 cos or >=0.96 soft-IoU)
    k_keep = nn_idx.shape[1]
    out_id: list[str] = []
    out_rank: list[int] = []
    out_nb_id: list[str] = []
    out_nb_grp: list[str] = []
    out_comb: list[float] = []
    out_cos: list[float] = []
    out_siou: list[float] = []
    out_chamf: list[float] = []
    out_cross: list[bool] = []

    cross_candidates: list[tuple[float, int, int, float, float, float]] = []
    near_dup_map: dict[tuple[int, int], dict[str, Any]] = {}

    for i in range(n):
        qi = meta_rows[i]
        qid = qi["id"]
        qgrp = qi["group"]
        for r in range(k_keep):
            j = int(nn_idx[i, r])
            nj = meta_rows[j]
            comb = float(nn_comb[i, r])
            cosv = float(nn_cos[i, r])
            siou = float(nn_siou[i, r])
            chmv = float(nn_chamf[i, r])
            is_cross = qgrp != nj["group"]

            out_id.append(qid)
            out_rank.append(r + 1)
            out_nb_id.append(nj["id"])
            out_nb_grp.append(nj["group"])
            out_comb.append(comb)
            out_cos.append(cosv)
            out_siou.append(siou)
            out_chamf.append(chmv)
            out_cross.append(is_cross)

            hit_siou = siou >= 0.96
            hit_xwave_cos = is_cross and cosv >= 0.985
            if hit_siou or hit_xwave_cos:
                a, b = (i, j) if i < j else (j, i)
                reason = "both" if (hit_siou and hit_xwave_cos) else ("soft_iou>=0.96" if hit_siou else "cross_wave_cos>=0.985")
                prev = near_dup_map.get((a, b))
                if prev is None or cosv > prev["cosine_sim"] or siou > prev["soft_iou"]:
                    near_dup_map[(a, b)] = {
                        "id_a": meta_rows[a]["id"],
                        "group_a": meta_rows[a]["group"],
                        "label_a": meta_rows[a]["label"],
                        "country_a": meta_rows[a]["country"],
                        "site_a": meta_rows[a]["site_panel_id"],
                        "id_b": meta_rows[b]["id"],
                        "group_b": meta_rows[b]["group"],
                        "label_b": meta_rows[b]["label"],
                        "country_b": meta_rows[b]["country"],
                        "site_b": meta_rows[b]["site_panel_id"],
                        "soft_iou": round(siou, 6),
                        "combined_sim": round(comb, 6),
                        "cosine_sim": round(cosv, 6),
                        "chamfer_sim": round(chmv, 6),
                        "is_cross_group": meta_rows[a]["group"] != meta_rows[b]["group"],
                        "flag_reason": reason,
                    }
            elif is_cross:
                cross_candidates.append((comb, i, j, cosv, siou, chmv))

    nn_table = pa.table(
        {
            "id": pa.array(out_id, type=pa.string()),
            "rank": pa.array(out_rank, type=pa.int16()),
            "neighbor_id": pa.array(out_nb_id, type=pa.string()),
            "neighbor_group": pa.array(out_nb_grp, type=pa.string()),
            "combined_sim": pa.array(out_comb, type=pa.float32()),
            "cosine_sim": pa.array(out_cos, type=pa.float32()),
            "soft_iou": pa.array(out_siou, type=pa.float32()),
            "chamfer_sim": pa.array(out_chamf, type=pa.float32()),
            "is_cross_group": pa.array(out_cross, type=pa.bool_()),
        }
    )
    pq.write_table(nn_table, local_dir / "nearest_neighbors_all.parquet", compression="zstd")
    del out_id, out_rank, out_nb_id, out_nb_grp, out_comb, out_cos, out_siou, out_chamf, out_cross, nn_table

    # Clean cross-corpus matches: exclude near-duplicates & near-convex blobs, highlight multi-continent parallels
    cross_matches = select_cross_corpus_matches(cross_candidates, meta_rows, mask32_u8, desc, target=200)
    del cross_candidates, mask32_u8, desc

    (results_dir / "cross_corpus_matches.json").write_text(
        json.dumps(cross_matches, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    csv_fields = [
        "rank", "id_a", "group_a", "label_a", "category_a", "country_a", "site_a",
        "id_b", "group_b", "label_b", "category_b", "country_b", "site_b",
        "combined_sim", "cosine_sim", "soft_iou", "chamfer_sim",
    ]
    with (results_dir / "cross_corpus_matches.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(cross_matches)

    near_dups = sorted(
        near_dup_map.values(),
        key=lambda x: (-int(x["is_cross_group"]), -x["cosine_sim"], -x["soft_iou"]),
    )
    (results_dir / "near_duplicates.json").write_text(
        json.dumps(near_dups, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Build walks
    t4 = time.perf_counter()
    walk_specs: list[tuple[str, np.ndarray]] = [
        ("entire_corpus", np.arange(n, dtype=np.int32)),
        ("entire_corpus_highlight", select_highlight_indices(meta_rows, target=min(450, n), seed=seed)),
        ("animals", np.array([i for i, r in enumerate(meta_rows) if r["category"] == "animal"], dtype=np.int32)),
        ("ships", np.array([i for i, r in enumerate(meta_rows) if r["category"] == "ship"], dtype=np.int32)),
        ("humans", np.array([i for i, r in enumerate(meta_rows) if r["category"] == "human"], dtype=np.int32)),
        ("symbols", np.array([i for i, r in enumerate(meta_rows) if r["category"] == "symbol"], dtype=np.int32)),
        ("new_global", np.array([i for i, r in enumerate(meta_rows) if r["is_supplement"]], dtype=np.int32)),
    ]

    walks_out: dict[str, Any] = {}
    walk_metrics: dict[str, Any] = {}
    for wname, idxs in walk_specs:
        passes_for_walk = 2 if len(idxs) > 10000 else 4
        win_for_walk = 200 if len(idxs) > 30000 else 250
        res = build_smooth_walk(idxs, emb, top50_global=top50_idx, window=win_for_walk, max_passes=passes_for_walk)
        ids_ordered = [meta_rows[int(g)]["id"] for g in res["order_indices"]]
        walks_out[wname] = {
            "name": wname,
            "count": res["count"],
            "is_closed_loop": res["is_closed_loop"],
            "baseline_mean_adj_sim": res["baseline_mean_adj_sim"],
            "greedy_mean_adj_sim": res["greedy_mean_adj_sim"],
            "optimized_mean_adj_sim": res["optimized_mean_adj_sim"],
            "mean_step_sim_before": res["baseline_mean_adj_sim"],
            "mean_step_sim_after": res["optimized_mean_adj_sim"],
            "step_sims": res["step_sims"],
            "ids": ids_ordered,
        }
        walk_metrics[wname] = {
            "count": res["count"],
            "baseline_mean_adj_sim": res["baseline_mean_adj_sim"],
            "greedy_mean_adj_sim": res["greedy_mean_adj_sim"],
            "optimized_mean_adj_sim": res["optimized_mean_adj_sim"],
        }
    (local_dir / "walks.json").write_text(
        json.dumps(walks_out, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[walks] built 7 walks in {time.perf_counter() - t4:.2f}s")

    # Summary JSON
    cat_counts = Counter(r["category"] for r in meta_rows)
    grp_counts = Counter(r["group"] for r in meta_rows)
    country_counts = Counter(r["country"] for r in meta_rows if r["country"])
    sup_cat_counts = Counter(r["category"] for r in meta_rows if r["is_supplement"])

    summary = {
        "total_vectors": n,
        "group_count": len(grp_counts),
        "groups": dict(sorted(grp_counts.items())),
        "category_counts": dict(sorted(cat_counts.items())),
        "supplement_category_counts": dict(sorted(sup_cat_counts.items())),
        "supplement_total": sum(1 for r in meta_rows if r["is_supplement"]),
        "countries_represented": len(country_counts),
        "top_countries": dict(country_counts.most_common(25)),
        "embedding_dim": int(emb.shape[1]),
        "pca_explained_variance_ratio_sum": round(evr_sum, 6),
        "pca_64_explained_variance_ratio_sum": round(evr64_sum, 6),
        "empty_masks": 0,
        "nan_count": 0,
        "top1_mean_combined_sim": round(float(nn_comb[:, 0].mean()), 6),
        "top1_mean_cosine_sim": round(float(nn_cos[:, 0].mean()), 6),
        "top1_mean_soft_iou": round(float(nn_siou[:, 0].mean()), 6),
        "top1_mean_chamfer_sim": round(float(nn_chamf[:, 0].mean()), 6),
        "top1_cross_group_count": int((np.array([meta_rows[int(nn_idx[i, 0])]["group"] != meta_rows[i]["group"] for i in range(n)])).sum()),
        "near_duplicate_pairs_count": len(near_dups),
        "near_duplicate_cross_group_count": sum(1 for d in near_dups if d["is_cross_group"]),
        "cross_corpus_matches_count": len(cross_matches),
        "cross_country_matches_count": sum(1 for m in cross_matches if m.get("is_cross_country")),
        "cross_continent_matches_count": sum(1 for m in cross_matches if m.get("is_cross_continent")),
        "walks": walk_metrics,
        "runtime_seconds": round(time.perf_counter() - t0, 2),
    }
    (results_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"[done] total={n} runtime={summary['runtime_seconds']}s "
        f"near_dups={len(near_dups)} (xgroup={summary['near_duplicate_cross_group_count']}) "
        f"cross={len(cross_matches)} (xctry={summary['cross_country_matches_count']}, "
        f"xcont={summary['cross_continent_matches_count']})"
    )
    for wn, wm in walk_metrics.items():
        print(
            f"  walk {wn:25s}: n={wm['count']:5d} base={wm['baseline_mean_adj_sim']:.4f} "
            f"greedy={wm['greedy_mean_adj_sim']:.4f} opt={wm['optimized_mean_adj_sim']:.4f}"
        )

    if export_web:
        import sys
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import export_web_similarity
        if out_web_dir is not None:
            export_web_similarity.export_web_artifacts(local_dir=local_dir, similarity_dir=out_web_dir)
        else:
            export_web_similarity.export_web_artifacts(local_dir=local_dir)


def run_svg_parser_unit_test() -> None:
    """Verify SVG path tokenizer & Cairo renderer on all 20 commands + both fill rules."""
    _require_cairo()
    test_paths = [
        ("evenodd", "M 10 10 L 90 10 90 90 10 90 Z M 30 30 H 70 V 70 H 30 z"),
        ("nonzero", "M 10 10 l 80 0 v 80 h -80 z m 20 20 h 40 v 40 h -40 z"),
        ("evenodd", "M 10 50 C 10 10, 90 10, 90 50 S 10 90, 10 50 Z"),
        ("evenodd", "M 10 50 c 0 -40 80 -40 80 0 s -80 40 -80 0 z"),
        ("evenodd", "M 10 50 Q 50 10 90 50 T 10 50 Z"),
        ("evenodd", "M 10 50 q 40 -40 80 0 t -80 0 z"),
        ("evenodd", "M 20 50 A 30 20 30 0180 50 A 30 20 30 1020 50 Z"),
        ("evenodd", "M 20 50 a 30 20 -20 0160 0 a 30 20 -20 01-60 0 z"),
    ]
    for idx, (fr, d) in enumerate(test_paths):
        _, pm, s64, sl32, sc32, m32, desc = _extract_single((idx, "0 0 100 100", d, fr))
        assert len(pm) == 512
        assert m32.sum() > 0
        assert not np.isnan(sl32).any() and not np.isnan(sc32).any() and not np.isnan(desc).any()
    print("[unit] SVG parser + rasterizer passed all 20-command and fill-rule checks.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Vector similarity & walk engine v4")
    parser.add_argument("--smoke-test", action="store_true", help="Run 500-vector smoke test into temp subdirs and verify")
    parser.add_argument("--limit", type=int, default=0, help="Optional vector count limit (0 = all)")
    parser.add_argument("--workers", type=int, default=max(1, min(8, os.cpu_count() or 4)), help="Worker processes")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--keep-smoke", action="store_true", help="Keep smoke-test output files")
    parser.add_argument("--export-web", action="store_true", help="Export web similarity artifacts after pipeline")
    parser.add_argument("--local-dir", type=Path, default=DEFAULT_LOCAL_DIR, help="Local artifacts & cache directory")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR, help="Research results output directory")
    parser.add_argument("--out-web-dir", type=Path, default=None, help="Optional override for web similarity output dir")
    parser.add_argument("--seed-cache", type=Path, default=None, help="Optional existing raster_cache.npz for incremental reuse")
    args = parser.parse_args()

    run_svg_parser_unit_test()

    if args.smoke_test:
        smoke_local = args.local_dir / "_smoke_test"
        smoke_res = args.results_dir / "_smoke_test"
        run_pipeline(
            limit=500,
            workers=args.workers,
            seed=args.seed,
            local_dir=smoke_local,
            results_dir=smoke_res,
            export_web=False,
        )
        if not args.keep_smoke:
            shutil.rmtree(smoke_local, ignore_errors=True)
            shutil.rmtree(smoke_res, ignore_errors=True)
            print("[smoke] cleaned up temporary smoke-test files.")
    else:
        run_pipeline(
            limit=args.limit,
            workers=args.workers,
            seed=args.seed,
            local_dir=args.local_dir,
            results_dir=args.results_dir,
            export_web=args.export_web,
            seed_cache=args.seed_cache,
            out_web_dir=args.out_web_dir,
        )


if __name__ == "__main__":
    main()
