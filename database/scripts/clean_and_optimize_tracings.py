"""Clean, deduplicate, policy-sanitize, and optimize SVG vector tracings into a staged output directory.

Reads from `website/public/vector-data/`, `website/public/vector-supplements/`,
`database/research/tracing-sources/`, and `database/.local/audit-v5/tracing_audit.json`.
Writes staged outputs strictly under `database/.local/audit-v5/staged-public/` and
QA sheets under `database/.local/audit-v5/sheets/`. Never modifies `website/public/`.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

_FONTFORGE_BIN = r"C:\Program Files\FontForgeBuilds\bin"
if os.path.isdir(_FONTFORGE_BIN) and _FONTFORGE_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _FONTFORGE_BIN + os.pathsep + os.environ.get("PATH", "")

import cairocffi
import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "database" / "scripts"))
import append_vector_supplement as avs
from vector_similarity_walk import replay_ops_to_cairo, tokenize_svg_path

PUBLIC_VECTOR_DATA = REPO_ROOT / "website" / "public" / "vector-data"
PUBLIC_SUPPLEMENTS = REPO_ROOT / "website" / "public" / "vector-supplements"
TRACING_SOURCES = REPO_ROOT / "database" / "research" / "tracing-sources"
AUDIT_DIR = REPO_ROOT / "database" / ".local" / "audit-v5"
AUDIT_JSON = AUDIT_DIR / "tracing_audit.json"
STAGED_DIR = AUDIT_DIR / "staged-public"
SHEETS_DIR = AUDIT_DIR / "sheets"

# Visually confirmed non-motif artifacts in `figures` (#220 Req 2)
CONFIRMED_ARTIFACT_IDS = {
    # 6 figures BLANK_FILL L-frames
    "hr_0262a0ad6e3e_000",
    "hr_0ca572632887_000",
    "hr_0cb26e74a7dd_000",
    "hr_6568446ba27f_000",
    "hr_72988960e22e_005",
    "hr_b6782d702b9a_001",
    # 1 HOLLOW_FRAME
    "hr_22d714ad703d_001",
    # 7 figures hairline/corner ticks
    "hr_2c6450b9a0b7_005",
    "hr_8b429d790834_001",
    "hr_8095bbfa2cf8_001",
    "hr_f86f1409c412_005",
    "hr_fbe0c6c2fa89_001",
    "hr_49331f553798_002",
    "hr_0ae582de85b1_010",
    # 1 solid black L-block
    "hr_2069ea62beb5_000",
}

PRESERVE_INTACT_GROUPS = {"outlines"}
PRESERVE_INTACT_IDS = {"americas-svg-au-nsw-mathews1897-pl4-fig60-pole"}

CURVE_CMDS = set("CcSsQqTtAa")
RE_WIKIMEDIA_PAREN = re.compile(r"\s*\((?:wikimedia_\d+|europeana_[^)]+)\)", re.I)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def parse_vb(vb: str) -> tuple[float, float, float, float]:
    parts = [float(x) for x in vb.strip().split()]
    if len(parts) != 4:
        raise ValueError(f"Invalid viewBox: {vb!r}")
    return parts[0], parts[1], max(1e-6, parts[2]), max(1e-6, parts[3])


def fmt_num(v: float, decimals: int) -> str:
    r = round(v, decimals)
    if abs(r) < 10 ** (-decimals - 1):
        r = 0.0
    if decimals <= 0 or abs(r - round(r)) < 1e-6:
        return str(int(round(r)))
    s = f"{r:.{decimals}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def join_coords(tokens: list[str]) -> str:
    """Join numeric/command tokens without redundant spaces."""
    out: list[str] = []
    for tok in tokens:
        if not out:
            out.append(tok)
        elif tok[0] in "-MmLlHhVvZz" or out[-1][-1] in "MmLlHhVvZz":
            out.append(tok)
        else:
            out.append(" " + tok)
    return "".join(out)


def shoelace_area(pts: list[tuple[float, float]]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def rdp_open(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    """Iterative Douglas-Peucker simplification on an open point sequence."""
    n = len(pts)
    if n <= 2:
        return pts[:]
    keep = bytearray(n)
    keep[0] = 1
    keep[-1] = 1
    stack = [(0, n - 1)]
    eps_sq = eps * eps
    while stack:
        lo, hi = stack.pop()
        if hi - lo <= 1:
            continue
        ax, ay = pts[lo]
        bx, by = pts[hi]
        dx = bx - ax
        dy = by - ay
        seg_sq = dx * dx + dy * dy
        max_d_sq = -1.0
        idx = -1
        for k in range(lo + 1, hi):
            px, py = pts[k]
            if seg_sq == 0.0:
                d_sq = (px - ax) ** 2 + (py - ay) ** 2
            else:
                # Perpendicular distance squared
                cross = (px - ax) * dy - (py - ay) * dx
                d_sq = (cross * cross) / seg_sq
            if d_sq > max_d_sq:
                max_d_sq = d_sq
                idx = k
        if idx != -1 and max_d_sq > eps_sq:
            keep[idx] = 1
            stack.append((lo, idx))
            stack.append((idx, hi))
    return [pts[i] for i in range(n) if keep[i]]


def rdp_closed(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    """Simplify a closed polygon ring by splitting at its farthest diameter."""
    # Remove consecutive duplicates
    clean: list[tuple[float, float]] = []
    for p in pts:
        if not clean or (abs(p[0] - clean[-1][0]) > 1e-6 or abs(p[1] - clean[-1][1]) > 1e-6):
            clean.append(p)
    if len(clean) > 1 and (abs(clean[-1][0] - clean[0][0]) <= 1e-6 and abs(clean[-1][1] - clean[0][1]) <= 1e-6):
        clean.pop()
    if len(clean) < 3:
        return []

    ax, ay = clean[0]
    far_idx = max(range(1, len(clean)), key=lambda i: (clean[i][0] - ax) ** 2 + (clean[i][1] - ay) ** 2)
    arc1 = rdp_open(clean[: far_idx + 1], eps)
    arc2 = rdp_open(clean[far_idx:] + [clean[0]], eps)
    merged = arc1[:-1] + arc2[:-1]
    if len(merged) < 3:
        return []

    # Drop strictly collinear vertices on closed ring
    out: list[tuple[float, float]] = []
    m = len(merged)
    for i in range(m):
        p0 = merged[(i - 1) % m]
        p1 = merged[i]
        p2 = merged[(i + 1) % m]
        vx1, vy1 = p1[0] - p0[0], p1[1] - p0[1]
        vx2, vy2 = p2[0] - p1[0], p2[1] - p1[1]
        l1 = math.hypot(vx1, vy1)
        l2 = math.hypot(vx2, vy2)
        if l1 < 1e-6 or l2 < 1e-6:
            continue
        cross = abs(vx1 * vy2 - vy1 * vx2)
        if cross <= 1e-4 * max(l1, l2) and (vx1 * vx2 + vy1 * vy2) > 0:
            continue
        out.append(p1)
    return out if len(out) >= 3 else []


def ops_to_subpaths(ops: list[tuple[str, list[float]]]) -> tuple[list[tuple[list[tuple[float, float]], bool]], bool]:
    """Convert polygon ops into list of `(points, closed)` subpaths. Returns `(subpaths, has_curves)`."""
    subpaths: list[tuple[list[tuple[float, float]], bool]] = []
    cur_pts: list[tuple[float, float]] = []
    cur_closed = False
    cx = cy = sx = sy = 0.0
    for cmd, args in ops:
        if cmd in CURVE_CMDS:
            return [], True
        if cmd == "M":
            if cur_pts:
                subpaths.append((cur_pts, cur_closed))
            cx, cy = args[0], args[1]
            sx, sy = cx, cy
            cur_pts = [(cx, cy)]
            cur_closed = False
        elif cmd == "m":
            if cur_pts:
                subpaths.append((cur_pts, cur_closed))
            cx += args[0]
            cy += args[1]
            sx, sy = cx, cy
            cur_pts = [(cx, cy)]
            cur_closed = False
        elif cmd == "L":
            cx, cy = args[0], args[1]
            cur_pts.append((cx, cy))
        elif cmd == "l":
            cx += args[0]
            cy += args[1]
            cur_pts.append((cx, cy))
        elif cmd == "H":
            cx = args[0]
            cur_pts.append((cx, cy))
        elif cmd == "h":
            cx += args[0]
            cur_pts.append((cx, cy))
        elif cmd == "V":
            cy = args[0]
            cur_pts.append((cx, cy))
        elif cmd == "v":
            cy += args[0]
            cur_pts.append((cx, cy))
        elif cmd in ("Z", "z"):
            cx, cy = sx, sy
            cur_closed = True
            if cur_pts:
                subpaths.append((cur_pts, True))
                cur_pts = []
                cur_closed = False
    if cur_pts:
        subpaths.append((cur_pts, cur_closed))
    return subpaths, False


def serialize_subpaths(subpaths: list[tuple[list[tuple[float, float]], bool]], decimals: int, ox: float, oy: float) -> str:
    """Serialize subpaths shifted by `(-ox, -oy)` into compact SVG path commands."""
    tokens: list[str] = []
    for pts, closed in subpaths:
        if not pts:
            continue
        x0 = round(pts[0][0] - ox, decimals)
        y0 = round(pts[0][1] - oy, decimals)
        tokens.append("M" + fmt_num(x0, decimals))
        tokens.append(fmt_num(y0, decimals))
        px, py = x0, y0
        for x, y in pts[1:]:
            rx = round(x - ox, decimals)
            ry = round(y - oy, decimals)
            if abs(rx - px) < 10 ** (-decimals - 1) and abs(ry - py) < 10 ** (-decimals - 1):
                continue
            if abs(ry - py) < 10 ** (-decimals - 1):
                tokens.append("H" + fmt_num(rx, decimals))
            elif abs(rx - px) < 10 ** (-decimals - 1):
                tokens.append("V" + fmt_num(ry, decimals))
            else:
                tokens.append("L" + fmt_num(rx, decimals))
                tokens.append(fmt_num(ry, decimals))
            px, py = rx, ry
        if closed:
            tokens.append("Z")
    return join_coords(tokens)


def render_mask_world(
    ops: list[tuple[str, list[float]]],
    fill_rule: str,
    wx: float,
    wy: float,
    ww: float,
    wh: float,
    size: int = 256,
    antialias: bool = False,
) -> np.ndarray:
    """Rasterize path operations mapped from `(wx, wy, ww, wh)` onto a `size x size` mask or float alpha."""
    surf = cairocffi.ImageSurface(cairocffi.FORMAT_A8, size, size)
    ctx = cairocffi.Context(surf)
    ctx.set_antialias(cairocffi.ANTIALIAS_DEFAULT if antialias else cairocffi.ANTIALIAS_NONE)
    ctx.set_fill_rule(cairocffi.FILL_RULE_WINDING if fill_rule == "nonzero" else cairocffi.FILL_RULE_EVEN_ODD)
    pad = size * 0.04
    avail = size - 2.0 * pad
    scale = avail / max(ww, wh, 1e-6)
    tx = (size - ww * scale) * 0.5 - wx * scale
    ty = (size - wh * scale) * 0.5 - wy * scale
    ctx.translate(tx, ty)
    ctx.scale(scale, scale)
    replay_ops_to_cairo(ctx, ops)
    ctx.set_source_rgba(1.0, 1.0, 1.0, 1.0)
    ctx.fill()
    surf.flush()
    buf = np.frombuffer(surf.get_data(), dtype=np.uint8)
    stride = surf.get_stride()
    arr = buf.reshape((size, stride))[:, :size]
    if antialias:
        return arr.astype(np.float32) / 255.0
    return arr >= 128


def compute_iou(m1: np.ndarray, m2: np.ndarray) -> float:
    inter = int(np.count_nonzero(m1 & m2))
    union = int(np.count_nonzero(m1 | m2))
    if union == 0:
        return 0.0
    return inter / float(union)


def path_metrics(ops: list[tuple[str, list[float]]]) -> tuple[int, int, float]:
    n_sub = 0
    n_cmds = len(ops)
    n_hv = 0
    for cmd, _ in ops:
        if cmd in ("M", "m"):
            n_sub += 1
        elif cmd in ("H", "h", "V", "v"):
            n_hv += 1
    hv_ratio = n_hv / max(1, n_cmds)
    return n_sub, n_cmds, hv_ratio


def optimize_one_worker(task: tuple[str, str, str, str, str]) -> dict[str, Any]:
    """Optimize a single vector `(mid, grp, vb, d, fr)` with strict 256x256 IoU gate."""
    mid, grp, vb, d, fr = task
    orig_len = len(d)
    new_fr = "evenodd" if fr == "nonzero" else fr

    if grp in PRESERVE_INTACT_GROUPS or mid in PRESERVE_INTACT_IDS:
        return {"id": mid, "vb": vb, "d": d, "fr": new_fr, "status": "preserved", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    ops = tokenize_svg_path(d)
    n_sub, n_cmds, hv_ratio = path_metrics(ops)
    should_opt = orig_len > 8192 or n_sub > 30 or hv_ratio > 0.4

    # Nonzero -> evenodd verification on non-optimized paths
    if not should_opt and fr != new_fr:
        vx, vy, vw, vh = parse_vb(vb)
        m1 = render_mask_world(ops, fr, vx, vy, vw, vh, 256)
        m2 = render_mask_world(ops, new_fr, vx, vy, vw, vh, 256)
        if int(np.count_nonzero(m1 ^ m2)) == 0:
            return {"id": mid, "vb": vb, "d": d, "fr": new_fr, "status": "fill_rule_only", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}
        return {"id": mid, "vb": vb, "d": d, "fr": fr, "status": "unchanged", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    if not should_opt:
        return {"id": mid, "vb": vb, "d": d, "fr": fr, "status": "unchanged", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    subpaths, has_curves = ops_to_subpaths(ops)
    if has_curves or not subpaths:
        return {"id": mid, "vb": vb, "d": d, "fr": new_fr if fr != new_fr else fr, "status": "unchanged", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    # Skip destructive simplification if any subpath is unclosed
    if any(not closed for _, closed in subpaths):
        return {"id": mid, "vb": vb, "d": d, "fr": fr, "status": "open_path_kept", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    all_xs = [p[0] for pts, _ in subpaths for p in pts]
    all_ys = [p[1] for pts, _ in subpaths for p in pts]
    if not all_xs:
        return {"id": mid, "vb": vb, "d": d, "fr": fr, "status": "unchanged", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    min_x, max_x = min(all_xs), max(all_xs)
    min_y, max_y = min(all_ys), max(all_ys)
    ink_w = max(1e-6, max_x - min_x)
    ink_h = max(1e-6, max_y - min_y)
    dim = max(ink_w, ink_h)

    vx, vy, vw, vh = parse_vb(vb)
    # Render original mask in ink-tight world box
    m_orig = render_mask_world(ops, fr, min_x, min_y, ink_w, ink_h, 256)
    orig_ink_px = int(np.count_nonzero(m_orig))
    if orig_ink_px == 0:
        return {"id": mid, "vb": vb, "d": d, "fr": fr, "status": "blank_fallback", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}

    # Check if fill_rule normalization is safe
    if fr != new_fr:
        m_eo = render_mask_world(ops, new_fr, min_x, min_y, ink_w, ink_h, 256)
        if int(np.count_nonzero(m_orig ^ m_eo)) != 0:
            new_fr = fr

    # Filter micro-specks when > 20 subpaths
    areas = [abs(shoelace_area(pts)) for pts, _ in subpaths]
    total_area = sum(areas)
    scale_256 = 256.0 / max(dim, 1e-6)
    if len(subpaths) > 20 and total_area > 0.0:
        kept_subs = [
            (pts, closed)
            for (pts, closed), a in zip(subpaths, areas)
            if not (a * (scale_256 * scale_256) < 4.0 and a < 0.001 * total_area)
        ]
        if not kept_subs:
            kept_subs = subpaths
    else:
        kept_subs = subpaths

    # Normalize viewBox origin/padding if excess margin (> 4px) or non-zero origin
    need_vb_norm = (
        abs(vx) > 0.5
        or abs(vy) > 0.5
        or (min_x - vx) > 4.0
        or (min_y - vy) > 4.0
        or (vx + vw - max_x) > 4.0
        or (vy + vh - max_y) > 4.0
    )

    decimals = 1 if dim >= 80.0 else 2
    base_eps = max(0.72, min(2.2, 0.0018 * dim)) if hv_ratio > 0.4 else max(0.35, min(1.8, 0.0014 * dim))

    # Lazily compute anti-aliased original render for texture/halftone mean-abs-diff gate
    aa_orig = render_mask_world(ops, fr, min_x, min_y, ink_w, ink_h, 256, antialias=True)

    # First try with micro-speck filtering; if texture/halftone gate rejects, retry preserving all subpaths
    sub_candidates = [kept_subs] if len(kept_subs) == len(subpaths) else [kept_subs, subpaths]
    attempts = [base_eps, base_eps * 0.45, 0.0]

    for src_subs in sub_candidates:
        for eps in attempts:
            if eps > 0.0:
                simp_subs = []
                for pts, closed in src_subs:
                    rp = rdp_closed(pts, eps)
                    if rp:
                        simp_subs.append((rp, closed))
            else:
                simp_subs = src_subs

            if not simp_subs:
                continue

            ox = min_x if need_vb_norm else 0.0
            oy = min_y if need_vb_norm else 0.0
            cand_d = serialize_subpaths(simp_subs, decimals, ox, oy)
            if not cand_d or len(cand_d) >= orig_len:
                continue

            # Update bounds for viewBox if normalized
            if need_vb_norm:
                cand_vb = f"0 0 {fmt_num(ink_w, decimals)} {fmt_num(ink_h, decimals)}"
                wx, wy = 0.0, 0.0
            else:
                cand_vb = vb
                wx, wy = min_x, min_y

            cand_ops = tokenize_svg_path(cand_d)
            m_new = render_mask_world(cand_ops, new_fr, wx, wy, ink_w, ink_h, 256)
            new_ink_px = int(np.count_nonzero(m_new))
            if new_ink_px == 0:
                continue
            ink_rel_diff = abs(new_ink_px - orig_ink_px) / float(max(1, orig_ink_px))
            if ink_rel_diff > 0.10:
                continue
            iou = compute_iou(m_orig, m_new)
            if iou < 0.96:
                continue
            aa_new = render_mask_world(cand_ops, new_fr, wx, wy, ink_w, ink_h, 256, antialias=True)
            aa_mad = float(np.mean(np.abs(aa_orig - aa_new)))
            if aa_mad <= 0.03:
                return {
                    "id": mid,
                    "vb": cand_vb,
                    "d": cand_d,
                    "fr": new_fr,
                    "status": "optimized",
                    "iou": round(iou, 6),
                    "aa_mad": round(aa_mad, 6),
                    "ink_rel_diff": round(ink_rel_diff, 6),
                    "orig_len": orig_len,
                    "new_len": len(cand_d),
                    "eps": round(eps, 3),
                    "orig_subpaths": n_sub,
                    "new_subpaths": cand_d.count("M"),
                }

    return {"id": mid, "vb": vb, "d": d, "fr": new_fr, "status": "fallback", "iou": 1.0, "orig_len": orig_len, "new_len": orig_len}


def sanitize_group_labels(g: dict[str, Any]) -> None:
    key = g["key"]
    if key == "global-north-america-rock-art-wave4":
        g["label"] = "Global North America rock art wave 4 (Mallery 1886, Lewis 1889)"
    elif key == "nordic-unimus-wave1":
        g["label"] = "Nordic Unimus & RAA rock-art tracings wave 1"
        if "archive" in g and isinstance(g["archive"], dict):
            g["archive"]["label"] = "194 Nordic Unimus & RAA tracings (23 plates)"
    elif key == "nordic-unimus-wave2":
        g["label"] = "Nordic Unimus rock-art tracings wave 2"
        if "archive" in g and isinstance(g["archive"], dict):
            g["archive"]["label"] = "165 Nordic Unimus tracings (43 plates)"


def sanitize_record_label(label: str) -> str:
    return RE_WIKIMEDIA_PAREN.sub("", label).strip()


def update_svg_bytes(orig_bytes: bytes, vb: str, d: str, fr: str) -> bytes:
    """Update SVG `viewBox`, `<path> d`, and `fill-rule` preserving outer attributes."""
    try:
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        root = ET.fromstring(orig_bytes)
        root.set("viewBox", vb)
        for el in root.iter():
            if el.tag.split("}")[-1] == "path":
                el.set("d", d)
                el.set("fill-rule", fr)
                break
        return ET.tostring(root, encoding="utf-8", xml_declaration=False)
    except Exception:
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}"><path fill="#171717" fill-rule="{fr}" d="{d}"/></svg>'.encode("utf-8")


def render_removed_sheet(removed_items: list[tuple[str, str, str, str, str, str]], out_path: Path) -> None:
    """Render side-by-side contact sheet of all removed exact duplicates / artifacts."""
    cols = 6
    cw, ch = 220, 220
    rows = max(1, math.ceil(len(removed_items) / cols))
    sheet = Image.new("RGB", (cols * cw, rows * ch), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)

    for idx, (mid, grp, reason, vb, d, fr) in enumerate(removed_items):
        r, c = divmod(idx, cols)
        cx, cy = c * cw, r * ch
        draw.rectangle([cx, cy, cx + cw - 1, cy + ch - 1], outline=(210, 210, 210))
        try:
            ops = tokenize_svg_path(d)
            vx, vy, vw, vh = parse_vb(vb)
            # Use stroke for open paths so BLANK_FILL L-frames remain clearly visible!
            surf = cairocffi.ImageSurface(cairocffi.FORMAT_A8, 170, 170)
            ctx = cairocffi.Context(surf)
            ctx.set_fill_rule(cairocffi.FILL_RULE_WINDING if fr == "nonzero" else cairocffi.FILL_RULE_EVEN_ODD)
            pad = 8.0
            sc = (170.0 - 2 * pad) / max(vw, vh, 1e-6)
            ctx.translate((170.0 - vw * sc) * 0.5 - vx * sc, (170.0 - vh * sc) * 0.5 - vy * sc)
            ctx.scale(sc, sc)
            replay_ops_to_cairo(ctx, ops)
            ctx.set_source_rgba(1, 1, 1, 1)
            ctx.fill_preserve()
            ctx.set_line_width(max(1.5 / sc, 0.5))
            ctx.stroke()
            surf.flush()
            buf = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape((170, surf.get_stride()))[:, :170]
            im = Image.fromarray(255 - buf).convert("RGB")
            sheet.paste(im, (cx + 25, cy + 8))
        except Exception:
            pass
        draw.text((cx + 4, cy + 182), f"{mid[:24]}", fill=(20, 20, 20))
        draw.text((cx + 4, cy + 198), f"{reason} ({grp})", fill=(170, 20, 20))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def render_before_after_sheet(top_items: list[tuple[str, str, str, str, str, str, str, float, int, int]], out_path: Path) -> None:
    """Render top 24 optimized SVGs (before vs after) with IoU and KB savings."""
    cols = 3
    pw, ph = 520, 220
    rows = max(1, math.ceil(len(top_items) / cols))
    sheet = Image.new("RGB", (cols * pw, rows * ph), (248, 248, 248))
    draw = ImageDraw.Draw(sheet)

    for idx, (mid, grp, ovb, od, ofr, nvb, nd, nfr, iou, olen, nlen) in enumerate(top_items):
        r, c = divmod(idx, cols)
        cx, cy = c * pw, r * ph
        draw.rectangle([cx, cy, cx + pw - 1, cy + ph - 1], outline=(205, 205, 205))
        draw.text((cx + 6, cy + 4), f"{mid[:30]} | {grp[:20]}", fill=(20, 20, 20))
        draw.text((cx + 6, cy + 20), f"{olen/1024:.1f}KB -> {nlen/1024:.1f}KB | IoU={iou:.4f}", fill=(170, 20, 20))

        for side, (svb, sd, sfr, ox) in enumerate([(ovb, od, ofr, cx + 10), (nvb, nd, nfr, cx + 265)]):
            ops = tokenize_svg_path(sd)
            vx, vy, vw, vh = parse_vb(svb)
            surf = cairocffi.ImageSurface(cairocffi.FORMAT_A8, 240, 175)
            ctx = cairocffi.Context(surf)
            ctx.set_fill_rule(cairocffi.FILL_RULE_WINDING if sfr == "nonzero" else cairocffi.FILL_RULE_EVEN_ODD)
            pad = 8.0
            sc = min((240.0 - 2 * pad) / vw, (175.0 - 2 * pad) / vh)
            ctx.translate((240.0 - vw * sc) * 0.5 - vx * sc, (175.0 - vh * sc) * 0.5 - vy * sc)
            ctx.scale(sc, sc)
            replay_ops_to_cairo(ctx, ops)
            ctx.set_source_rgba(1, 1, 1, 1)
            ctx.fill()
            surf.flush()
            buf = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape((175, surf.get_stride()))[:, :240]
            im = Image.fromarray(255 - buf).convert("RGB")
            sheet.paste(im, (ox, cy + 38))
            draw.text((ox, cy + 200), "BEFORE" if side == 0 else "AFTER", fill=(90, 90, 90))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 4))
    args = parser.parse_args()

    t0 = time.time()
    audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    exact_drop_ids = {did for g in audit["1_exact_duplicates"]["groups"] for did in g["drop_ids"]}
    all_drop_ids = exact_drop_ids | CONFIRMED_ARTIFACT_IDS
    print(f"Loaded drop IDs: {len(exact_drop_ids)} exact dupes + {len(CONFIRMED_ARTIFACT_IDS)} artifacts = {len(all_drop_ids)}")

    idx = json.loads((PUBLIC_VECTOR_DATA / "index.json").read_text(encoding="utf-8"))
    rec_meta = {r[0]: (r[1], r[2], r[3]) for r in idx["records"]}  # id -> (label, group, chunk_idx)

    # Load all chunks
    chunk_data: list[tuple[int, str, dict[str, list[str]]]] = []
    tasks: list[tuple[str, str, str, str, str]] = []
    removed_visual: list[tuple[str, str, str, str, str, str]] = []
    orig_store: dict[str, tuple[str, str, str, str]] = {}  # id -> (grp, vb, d, fr)

    for c_idx, ch in enumerate(idx["chunks"]):
        fname = ch["file"]
        with gzip.open(PUBLIC_VECTOR_DATA / fname, "rt", encoding="utf-8") as fh:
            cdata = json.load(fh)
        kept_chunk: dict[str, list[str]] = {}
        for mid, val in cdata.items():
            vb, d, fr = val[0], val[1], val[2]
            _, grp, _ = rec_meta[mid]
            if mid in all_drop_ids:
                reason = "EXACT_DUPE" if mid in exact_drop_ids else "ARTIFACT"
                if reason == "ARTIFACT" or len(removed_visual) < 60:
                    removed_visual.append((mid, grp, reason, vb, d, fr))
                continue
            kept_chunk[mid] = val
            orig_store[mid] = (grp, vb, d, fr)
            tasks.append((mid, grp, vb, d, fr))
        chunk_data.append((c_idx, fname, kept_chunk))

    print(f"Running optimization & 256x256 IoU gate on {len(tasks)} vectors using {args.workers} workers...")
    results: dict[str, dict[str, Any]] = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for res in pool.map(optimize_one_worker, tasks, chunksize=64):
            results[res["id"]] = res

    # Prepare clean staged-public directory
    staged_vd = STAGED_DIR / "vector-data"
    staged_sup = STAGED_DIR / "vector-supplements"
    staged_ts = STAGED_DIR / "tracing-sources"
    for dpath in (staged_vd, staged_sup, staged_ts):
        dpath.mkdir(parents=True, exist_ok=True)
        for old_f in dpath.glob("*"):
            if old_f.is_file():
                old_f.unlink()

    # Write staged chunks and collect stats
    new_chunks_meta = []
    orig_d_bytes = 0
    new_d_bytes = 0
    orig_gz_bytes = sum((PUBLIC_VECTOR_DATA / ch["file"]).stat().st_size for ch in idx["chunks"])
    new_gz_bytes = 0
    status_counts: dict[str, int] = {}
    opt_ious: list[float] = []
    opt_aa_mads: list[float] = []
    opt_ink_diffs: list[float] = []
    optimized_items: list[tuple[str, str, str, str, str, str, str, float, int, int]] = []
    changed_by_group: dict[str, dict[str, tuple[str, str, str]]] = {}

    for c_idx, fname, kept_chunk in chunk_data:
        out_chunk: dict[str, list[str]] = {}
        for mid, val in kept_chunk.items():
            res = results[mid]
            st = res["status"]
            status_counts[st] = status_counts.get(st, 0) + 1
            orig_d_bytes += res["orig_len"]
            new_d_bytes += res["new_len"]
            out_chunk[mid] = [res["vb"], res["d"], res["fr"]]
            grp, ovb, od, ofr = orig_store[mid]
            if st == "optimized":
                opt_ious.append(res["iou"])
                opt_aa_mads.append(res["aa_mad"])
                opt_ink_diffs.append(res["ink_rel_diff"])
                optimized_items.append((mid, grp, ovb, od, ofr, res["vb"], res["d"], res["fr"], res["iou"], res["orig_len"], res["new_len"]))
            if (res["vb"], res["d"], res["fr"]) != (ovb, od, ofr):
                changed_by_group.setdefault(grp, {})[mid] = (res["vb"], res["d"], res["fr"])

        out_path = staged_vd / fname
        raw_json = json.dumps(out_chunk, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        with gzip.GzipFile(out_path, "wb", mtime=0) as gz:
            gz.write(raw_json)
        new_gz_bytes += out_path.stat().st_size
        new_chunks_meta.append({"file": fname, "count": len(out_chunk)})

    # Rebuild staged records and group counts + sanitize policy labels
    new_records = []
    group_counts: dict[str, int] = {}
    cleaned_record_labels = 0
    for mid, label, grp, c_idx in idx["records"]:
        if mid in all_drop_ids:
            continue
        new_label = sanitize_record_label(label)
        if new_label != label:
            cleaned_record_labels += 1
        new_records.append([mid, new_label, grp, c_idx])
        group_counts[grp] = group_counts.get(grp, 0) + 1

    # Rebuild supplement ZIPs and staged tracing-sources manifests
    new_zip_shas: dict[str, str] = {}
    for g in idx["groups"]:
        gkey = g["key"]
        if "archive" not in g:
            continue
        zip_name = Path(g["archive"]["url"]).name
        src_zip = PUBLIC_SUPPLEMENTS / zip_name
        dst_zip = staged_sup / zip_name
        if gkey in changed_by_group:
            mod_map = changed_by_group[gkey]
            with zipfile.ZipFile(src_zip, "r") as zin, zipfile.ZipFile(
                dst_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
            ) as zout:
                for info in zin.infolist():
                    data = zin.read(info.filename)
                    if not info.filename.startswith("panels/") and info.filename.endswith(".svg"):
                        mid = Path(info.filename).stem
                        if mid in mod_map:
                            vb, d, fr = mod_map[mid]
                            data = update_svg_bytes(data, vb, d, fr)
                    zi = zipfile.ZipInfo(info.filename, date_time=(2026, 12, 8, 0, 0, 0))
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    zout.writestr(zi, data)
            new_zip_shas[gkey] = sha256_bytes(dst_zip.read_bytes())
        else:
            shutil.copy2(src_zip, dst_zip)
            new_zip_shas[gkey] = sha256_bytes(dst_zip.read_bytes())

    # Update staged index.json
    new_groups = []
    for g in idx["groups"]:
        ng = json.loads(json.dumps(g))
        ng["count"] = group_counts.get(ng["key"], 0)
        if "archive" in ng and ng["key"] in new_zip_shas:
            ng["archive"]["sha256"] = new_zip_shas[ng["key"]]
        sanitize_group_labels(ng)
        new_groups.append(ng)

    new_idx = dict(idx)
    new_idx["total"] = len(new_records)
    new_idx["groups"] = new_groups
    new_idx["chunks"] = new_chunks_meta
    new_idx["records"] = new_records
    (staged_vd / "index.json").write_text(json.dumps(new_idx, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    # Stage tracing-sources manifests (and updated SVGs from modified ZIPs or changed illustrations)
    zip_by_group = {g["key"]: Path(g["archive"]["url"]).name for g in idx["groups"] if "archive" in g}
    modified_svg_cache: dict[str, bytes] = {}
    for gkey, zip_name in zip_by_group.items():
        if gkey not in changed_by_group:
            continue
        with zipfile.ZipFile(staged_sup / zip_name, "r") as zf:
            for name in zf.namelist():
                if not name.startswith("panels/") and name.endswith(".svg"):
                    modified_svg_cache[Path(name).stem] = zf.read(name)

    all_changed: dict[str, tuple[str, str, str]] = {}
    for mp in changed_by_group.values():
        all_changed.update(mp)

    for mpath in sorted(TRACING_SOURCES.glob("*.json")):
        arr = json.loads(mpath.read_text(encoding="utf-8"))
        if isinstance(arr, list):
            for entry in arr:
                if not isinstance(entry, dict) or "id" not in entry:
                    continue
                mid = entry["id"]
                if "label" in entry and isinstance(entry["label"], str):
                    entry["label"] = sanitize_record_label(entry["label"])
                svg_file = entry.get("svg")
                if mid in modified_svg_cache:
                    svg_bytes = modified_svg_cache[mid]
                    vb, g_d, fr = avs.geometry(svg_bytes)
                    entry["geometry_sha256"] = sha256_bytes(g_d.encode("utf-8"))
                    entry["svg_sha256"] = sha256_bytes(svg_bytes)
                    if svg_file:
                        dst = staged_ts / svg_file
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        dst.write_bytes(svg_bytes)
                elif mid in all_changed and svg_file and (TRACING_SOURCES / svg_file).exists():
                    vb, d, fr = all_changed[mid]
                    svg_bytes = update_svg_bytes((TRACING_SOURCES / svg_file).read_bytes(), vb, d, fr)
                    vb2, g_d, fr2 = avs.geometry(svg_bytes)
                    entry["geometry_sha256"] = sha256_bytes(g_d.encode("utf-8"))
                    entry["svg_sha256"] = sha256_bytes(svg_bytes)
                    dst = staged_ts / svg_file
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(svg_bytes)
                elif svg_file and (TRACING_SOURCES / svg_file).exists():
                    dst = staged_ts / svg_file
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(TRACING_SOURCES / svg_file, dst)
        (staged_ts / mpath.name).write_text(json.dumps(arr, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Render sheets
    # Show all 15 confirmed artifacts + sample 21 exact duplicates
    artifacts_only = [x for x in removed_visual if x[2] == "ARTIFACT"]
    dupes_sample = [x for x in removed_visual if x[2] == "EXACT_DUPE"][:21]
    render_removed_sheet(artifacts_only + dupes_sample, SHEETS_DIR / "removed_items_sheet.png")

    optimized_items.sort(key=lambda x: x[9] - x[10], reverse=True)
    render_before_after_sheet(optimized_items[:24], SHEETS_DIR / "before_after_optimized.png")

    report = {
        "elapsed_sec": round(time.time() - t0, 2),
        "input_vectors": idx["total"],
        "removed_exact_duplicates": len(exact_drop_ids),
        "removed_artifacts": len(CONFIRMED_ARTIFACT_IDS),
        "output_vectors": len(new_records),
        "status_counts": status_counts,
        "optimized_count": len(opt_ious),
        "fallback_count": status_counts.get("fallback", 0),
        "min_iou": round(min(opt_ious), 6) if opt_ious else 1.0,
        "mean_iou": round(sum(opt_ious) / len(opt_ious), 6) if opt_ious else 1.0,
        "max_aa_mad": round(max(opt_aa_mads), 6) if opt_aa_mads else 0.0,
        "mean_aa_mad": round(sum(opt_aa_mads) / len(opt_aa_mads), 6) if opt_aa_mads else 0.0,
        "max_ink_rel_diff": round(max(opt_ink_diffs), 6) if opt_ink_diffs else 0.0,
        "orig_d_bytes": orig_d_bytes,
        "new_d_bytes": new_d_bytes,
        "saved_d_bytes": orig_d_bytes - new_d_bytes,
        "saved_d_pct": round(100.0 * (orig_d_bytes - new_d_bytes) / max(1, orig_d_bytes), 2),
        "orig_gz_bytes": orig_gz_bytes,
        "new_gz_bytes": new_gz_bytes,
        "saved_gz_bytes": orig_gz_bytes - new_gz_bytes,
        "modified_supplement_zips": sorted(changed_by_group.keys()),
        "cleaned_record_labels": cleaned_record_labels,
        "top_10_savings": [
            {
                "id": it[0],
                "group": it[1],
                "orig_bytes": it[9],
                "new_bytes": it[10],
                "saved_bytes": it[9] - it[10],
                "iou": it[8],
            }
            for it in optimized_items[:10]
        ],
    }
    (AUDIT_DIR / "optimization_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
