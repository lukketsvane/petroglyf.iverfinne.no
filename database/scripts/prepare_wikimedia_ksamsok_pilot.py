"""Normalize & validate Wikimedia Commons rock-art SVGs and audit K-samsök PDM 1.0 drawings.

Owned outputs under .local/pilots/wave4_staging/normalized/:
- wikimedia_svgs/<source_id>.svg (16 pure-vector normalized closed M/L/Z SVGs)
- wikimedia_normalized_manifest.json
- ksamsok_readiness_manifest.json
- report.json

Opens data/catalog.sqlite3 strictly read-only (?mode=ro). Pure stdlib + Pillow.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any
from xml.etree import ElementTree as ET

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WAVE4_DIR = ROOT / ".local/pilots/wave4_staging"
DEFAULT_OUTPUT_DIR = DEFAULT_WAVE4_DIR / "normalized"
DEFAULT_CATALOG_DB = ROOT / "data/catalog.sqlite3"
DEFAULT_BATCH_TRACE_DIR = ROOT / ".local/batch-trace"

SVG_NS = "http://www.w3.org/2000/svg"
SVG_TOKEN_RE = re.compile(
    r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?",
    re.ASCII,
)
TRANSFORM_RE = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")
NUM_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
MLZ_TOKEN_RE = re.compile(
    r"\s*(?:([MLZ])|([-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?))\s*,?",
    re.ASCII,
)
SKIP_CONTAINERS = {"defs", "metadata", "title", "desc", "style", "clipPath", "mask", "pattern", "linearGradient", "radialGradient", "filter"}
WHITE_FILLS = {"#fff", "#ffffff", "white", "rgb(255,255,255)", "rgb(100%,100%,100%)"}
ALLOWED_NORMALIZED_TAGS = {"svg", "g", "path"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def xml_attr(value: Any) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# 2D affine matrix represented as (a, b, c, d, e, f) matching SVG matrix(a b c d e f):
# x' = a*x + c*y + e, y' = b*x + d*y + f
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mat_mul(m1: tuple[float, ...], m2: tuple[float, ...]) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def apply_mat(m: tuple[float, ...], x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def parse_transform(attr: str | None) -> tuple[float, float, float, float, float, float]:
    if not attr:
        return IDENTITY
    mat = IDENTITY
    for kind, args_str in TRANSFORM_RE.findall(attr):
        nums = [float(v) for v in NUM_RE.findall(args_str)]
        if kind == "matrix" and len(nums) == 6:
            op = tuple(nums)
        elif kind == "translate" and len(nums) >= 1:
            tx = nums[0]
            ty = nums[1] if len(nums) > 1 else 0.0
            op = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif kind == "scale" and len(nums) >= 1:
            sx = nums[0]
            sy = nums[1] if len(nums) > 1 else sx
            op = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif kind == "rotate" and len(nums) >= 1:
            ang = math.radians(nums[0])
            ca, sa = math.cos(ang), math.sin(ang)
            rot = (ca, sa, -sa, ca, 0.0, 0.0)
            if len(nums) == 3:
                cx, cy = nums[1], nums[2]
                op = mat_mul(mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), rot), (1.0, 0.0, 0.0, 1.0, -cx, -cy))
            else:
                op = rot
        elif kind == "skewX" and len(nums) == 1:
            op = (1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0)
        elif kind == "skewY" and len(nums) == 1:
            op = (1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0)
        else:
            continue
        mat = mat_mul(mat, op)
    return mat


def _parse_style(el: ET.Element) -> dict[str, str]:
    style: dict[str, str] = {}
    raw = el.get("style", "")
    for part in raw.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            style[k.strip().lower()] = v.strip()
    for attr in ("fill", "stroke", "stroke-width", "display", "visibility", "opacity"):
        if el.get(attr) is not None:
            style[attr] = el.get(attr, "").strip()
    return style


def _sample_cubic(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], steps: int = 8) -> list[tuple[float, float]]:
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _sample_quad(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], steps: int = 8) -> list[tuple[float, float]]:
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**2 * p0[0] + 2 * mt * t * p1[0] + t**2 * p2[0]
        y = mt**2 * p0[1] + 2 * mt * t * p1[1] + t**2 * p2[1]
        pts.append((x, y))
    return pts


def _sample_arc(
    p0: tuple[float, float],
    rx: float,
    ry: float,
    x_rot_deg: float,
    large_arc: int,
    sweep: int,
    p1: tuple[float, float],
    steps: int = 12,
) -> list[tuple[float, float]]:
    if p0 == p1 or rx == 0 or ry == 0:
        return [p1]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(x_rot_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx2, dy2 = (p0[0] - p1[0]) / 2.0, (p0[1] - p1[1]) / 2.0
    x1p = cp * dx2 + sp * dy2
    y1p = -sp * dx2 + cp * dy2
    lam = (x1p**2) / (rx**2) + (y1p**2) / (ry**2)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = max(0.0, rx**2 * ry**2 - rx**2 * y1p**2 - ry**2 * x1p**2)
    den = rx**2 * y1p**2 + ry**2 * x1p**2
    coef = math.sqrt(num / den) if den > 1e-12 else 0.0
    if large_arc == sweep:
        coef = -coef
    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)
    cx = cp * cxp - sp * cyp + (p0[0] + p1[0]) / 2.0
    cy = sp * cxp + cp * cyp + (p0[1] + p1[1]) / 2.0

    def vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        ang = math.acos(max(-1.0, min(1.0, dot / mag))) if mag > 1e-12 else 0.0
        return -ang if ux * vy - uy * vx < 0 else ang

    t1 = vec_angle(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = vec_angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi

    pts = []
    for i in range(1, steps + 1):
        ang = t1 + dt * (i / steps)
        ex, ey = rx * math.cos(ang), ry * math.sin(ang)
        pts.append((cp * ex - sp * ey + cx, sp * ex + cp * ey + cy))
    return pts


def parse_svg_path_d(d: str) -> list[tuple[list[tuple[float, float]], bool]]:
    """Flatten an arbitrary SVG path d string into [(points, closed), ...]."""
    tokens = SVG_TOKEN_RE.findall(d)
    subpaths: list[tuple[list[tuple[float, float]], bool]] = []
    cur_pts: list[tuple[float, float]] = []
    x = y = sx = sy = 0.0
    last_c: tuple[float, float] | None = None
    last_q: tuple[float, float] | None = None
    cmd = ""
    i = 0

    def is_cmd(tok: str) -> bool:
        return len(tok) == 1 and tok.isalpha()

    def next_f() -> float:
        nonlocal i
        val = float(tokens[i])
        i += 1
        return val

    while i < len(tokens):
        if is_cmd(tokens[i]):
            cmd = tokens[i]
            i += 1
            if cmd in ("Z", "z"):
                if cur_pts:
                    subpaths.append((cur_pts, True))
                    cur_pts = []
                x, y = sx, sy
                last_c = last_q = None
                continue
        if not cmd:
            break

        if cmd in ("M", "m"):
            if cur_pts:
                subpaths.append((cur_pts, False))
                cur_pts = []
            nx, ny = next_f(), next_f()
            if cmd == "m":
                nx += x
                ny += y
            x, y = sx, sy = nx, ny
            cur_pts = [(x, y)]
            cmd = "L" if cmd == "M" else "l"
            last_c = last_q = None
        elif cmd in ("L", "l"):
            nx, ny = next_f(), next_f()
            if cmd == "l":
                nx += x
                ny += y
            x, y = nx, ny
            cur_pts.append((x, y))
            last_c = last_q = None
        elif cmd in ("H", "h"):
            nx = next_f()
            x = x + nx if cmd == "h" else nx
            cur_pts.append((x, y))
            last_c = last_q = None
        elif cmd in ("V", "v"):
            ny = next_f()
            y = y + ny if cmd == "v" else ny
            cur_pts.append((x, y))
            last_c = last_q = None
        elif cmd in ("C", "c"):
            x1, y1, x2, y2, nx, ny = next_f(), next_f(), next_f(), next_f(), next_f(), next_f()
            if cmd == "c":
                x1, y1, x2, y2, nx, ny = x + x1, y + y1, x + x2, y + y2, x + nx, y + ny
            cur_pts.extend(_sample_cubic((x, y), (x1, y1), (x2, y2), (nx, ny)))
            last_c = (x2, y2)
            last_q = None
            x, y = nx, ny
        elif cmd in ("S", "s"):
            x2, y2, nx, ny = next_f(), next_f(), next_f(), next_f()
            if cmd == "s":
                x2, y2, nx, ny = x + x2, y + y2, x + nx, y + ny
            x1, y1 = (2 * x - last_c[0], 2 * y - last_c[1]) if last_c is not None else (x, y)
            cur_pts.extend(_sample_cubic((x, y), (x1, y1), (x2, y2), (nx, ny)))
            last_c = (x2, y2)
            last_q = None
            x, y = nx, ny
        elif cmd in ("Q", "q"):
            x1, y1, nx, ny = next_f(), next_f(), next_f(), next_f()
            if cmd == "q":
                x1, y1, nx, ny = x + x1, y + y1, x + nx, y + ny
            cur_pts.extend(_sample_quad((x, y), (x1, y1), (nx, ny)))
            last_q = (x1, y1)
            last_c = None
            x, y = nx, ny
        elif cmd in ("T", "t"):
            nx, ny = next_f(), next_f()
            if cmd == "t":
                nx, ny = x + nx, y + ny
            x1, y1 = (2 * x - last_q[0], 2 * y - last_q[1]) if last_q is not None else (x, y)
            cur_pts.extend(_sample_quad((x, y), (x1, y1), (nx, ny)))
            last_q = (x1, y1)
            last_c = None
            x, y = nx, ny
        elif cmd in ("A", "a"):
            rx, ry, rot = next_f(), next_f(), next_f()
            la, sw = int(next_f()), int(next_f())
            nx, ny = next_f(), next_f()
            if cmd == "a":
                nx += x
                ny += y
            cur_pts.extend(_sample_arc((x, y), rx, ry, rot, la, sw, (nx, ny)))
            x, y = nx, ny
            last_c = last_q = None
        else:
            break

    if cur_pts:
        subpaths.append((cur_pts, False))
    return subpaths


def shoelace_area(pts: list[tuple[float, float]]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    return abs(sum(pts[k][0] * pts[(k + 1) % n][1] - pts[(k + 1) % n][0] * pts[k][1] for k in range(n))) / 2.0


def _ribbon_polygon(pts: list[tuple[float, float]], half_w: float = 0.5) -> list[tuple[float, float]]:
    """Expand an open polyline into a closed ribbon polygon of width 2*half_w."""
    clean = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-4:
            clean.append(p)
    if len(clean) < 2:
        return []
    left: list[tuple[float, float]] = []
    right: list[tuple[float, float]] = []
    for idx, (px, py) in enumerate(clean):
        if idx == 0:
            dx, dy = clean[1][0] - px, clean[1][1] - py
        elif idx == len(clean) - 1:
            dx, dy = px - clean[-2][0], py - clean[-2][1]
        else:
            dx, dy = clean[idx + 1][0] - clean[idx - 1][0], clean[idx + 1][1] - clean[idx - 1][1]
        norm = math.hypot(dx, dy)
        if norm < 1e-9:
            nx, ny = 0.0, 1.0
        else:
            nx, ny = -dy / norm, dx / norm
        left.append((px + nx * half_w, py + ny * half_w))
        right.append((px - nx * half_w, py - ny * half_w))
    return left + list(reversed(right))


def _clean_ring(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x, y in pts:
        rp = (round(x, 3), round(y, 3))
        if not out or rp != out[-1]:
            out.append(rp)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def validate_closed_mlz_path(path_d: str) -> dict[str, Any]:
    s = path_d.strip()
    tokens: list[str | float] = []
    pos = 0
    while pos < len(s):
        m = MLZ_TOKEN_RE.match(s, pos)
        if not m:
            raise ValueError(f"Unsupported normalized path syntax near: {s[pos:pos + 24]!r}")
        tokens.append(m.group(1) or float(m.group(2)))
        pos = m.end()
    subpaths: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    cmd: str | None = None
    used = True
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if isinstance(tok, str):
            if not used:
                raise ValueError("Path command without coordinates")
            cmd, used, i = tok, tok == "Z", i + 1
            if tok == "Z":
                if cur is None or cur["closed"]:
                    raise ValueError("Z without open subpath")
                cur["closed"] = True
            continue
        if i + 1 >= len(tokens) or isinstance(tokens[i + 1], str):
            raise ValueError("Incomplete coordinate pair")
        x, y = float(tok), float(tokens[i + 1])
        i += 2
        if cmd == "M":
            if cur is not None and not cur["closed"]:
                raise ValueError("Unclosed subpath before M")
            cur = {"points": [(x, y)], "closed": False}
            subpaths.append(cur)
            cmd = "L"
        elif cmd == "L" and cur is not None and not cur["closed"]:
            cur["points"].append((x, y))
        else:
            raise ValueError(f"Unexpected path command: {cmd!r}")
        used = True
    if not used or not subpaths:
        raise ValueError("Empty normalized path")
    area = 0.0
    vertices = 0
    for sp in subpaths:
        pts = sp["points"]
        if not sp["closed"] or len(pts) < 3:
            raise ValueError("Unclosed or degenerate subpath")
        area += shoelace_area(pts)
        vertices += len(pts)
    if area <= 0.0:
        raise ValueError("Zero-area normalized path")
    return {"subpaths": len(subpaths), "vertices": vertices, "area": area}


def normalize_wikimedia_svg(
    svg_bytes: bytes,
    source_id: str,
    licence: str,
    commercial_ok: int = 1,
) -> dict[str, Any]:
    """Normalize a pure-vector SVG into closed M/L/Z paths with fill-rule=evenodd and zero transforms."""
    root = ET.fromstring(svg_bytes)
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "image":
            raise ValueError(f"Embedded raster <image> not allowed in pure-vector normalization: {source_id}")

    vb_raw = root.get("viewBox")
    if not vb_raw:
        raise ValueError(f"Missing viewBox in SVG: {source_id}")
    vb_nums = [float(v) for v in re.split(r"[\s,]+", vb_raw.strip()) if v]
    if len(vb_nums) != 4 or not all(math.isfinite(v) for v in vb_nums) or min(vb_nums[2:]) <= 0:
        raise ValueError(f"Invalid viewBox {vb_raw!r} in {source_id}")
    vx, vy, vw, vh = vb_nums
    view_shift = (1.0, 0.0, 0.0, 1.0, -vx, -vy)

    normalized_paths: list[str] = []
    total_subpaths = 0
    total_vertices = 0

    def walk(node: ET.Element, parent_mat: tuple[float, ...], inherited_fill: str, inherited_stroke: str, inherited_sw: float) -> None:
        nonlocal total_subpaths, total_vertices
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in SKIP_CONTAINERS:
            return
        style = _parse_style(node)
        if style.get("display") == "none" or style.get("visibility") == "hidden":
            return
        cur_mat = mat_mul(parent_mat, parse_transform(node.get("transform")))
        fill = style.get("fill", inherited_fill)
        stroke = style.get("stroke", inherited_stroke)
        sw_raw = style.get("stroke-width")
        sw = inherited_sw
        if sw_raw:
            m_sw = NUM_RE.match(sw_raw)
            if m_sw:
                sw = max(0.25, float(m_sw.group(0)))

        raw_subpaths: list[tuple[list[tuple[float, float]], bool]] = []
        if tag == "path":
            d = node.get("d", "")
            if d.strip():
                raw_subpaths = parse_svg_path_d(d)
        elif tag == "polygon":
            nums = [float(v) for v in NUM_RE.findall(node.get("points", ""))]
            pts = list(zip(nums[0::2], nums[1::2]))
            if len(pts) >= 3:
                raw_subpaths = [(pts, True)]
        elif tag == "polyline":
            nums = [float(v) for v in NUM_RE.findall(node.get("points", ""))]
            pts = list(zip(nums[0::2], nums[1::2]))
            if len(pts) >= 2:
                raw_subpaths = [(pts, False)]
        elif tag == "rect":
            rx = float(NUM_RE.findall(node.get("x", "0"))[0]) if node.get("x") else 0.0
            ry = float(NUM_RE.findall(node.get("y", "0"))[0]) if node.get("y") else 0.0
            rw = float(NUM_RE.findall(node.get("width", "0"))[0]) if node.get("width") else 0.0
            rh = float(NUM_RE.findall(node.get("height", "0"))[0]) if node.get("height") else 0.0
            if rw > 0 and rh > 0:
                is_bg_rect = (
                    rw >= 0.95 * vw and rh >= 0.95 * vh
                    and fill.strip().lower() in WHITE_FILLS
                )
                if not is_bg_rect:
                    raw_subpaths = [([(rx, ry), (rx + rw, ry), (rx + rw, ry + rh), (rx, ry + rh)], True)]
        elif tag == "circle":
            cx = float(node.get("cx", "0"))
            cy = float(node.get("cy", "0"))
            r = float(node.get("r", "0"))
            if r > 0:
                pts = [(cx + r * math.cos(2 * math.pi * k / 24), cy + r * math.sin(2 * math.pi * k / 24)) for k in range(24)]
                raw_subpaths = [(pts, True)]
        elif tag == "ellipse":
            cx = float(node.get("cx", "0"))
            cy = float(node.get("cy", "0"))
            rx = float(node.get("rx", "0"))
            ry = float(node.get("ry", "0"))
            if rx > 0 and ry > 0:
                pts = [(cx + rx * math.cos(2 * math.pi * k / 24), cy + ry * math.sin(2 * math.pi * k / 24)) for k in range(24)]
                raw_subpaths = [(pts, True)]
        elif tag == "line":
            x1, y1 = float(node.get("x1", "0")), float(node.get("y1", "0"))
            x2, y2 = float(node.get("x2", "0")), float(node.get("y2", "0"))
            raw_subpaths = [([(x1, y1), (x2, y2)], False)]

        if raw_subpaths and not (fill.lower() == "none" and stroke.lower() == "none"):
            is_stroked_only = fill.lower() == "none"
            path_chunks: list[str] = []
            for pts, is_closed in raw_subpaths:
                tpts = [apply_mat(cur_mat, px, py) for px, py in pts]
                if is_stroked_only or (not is_closed and len(tpts) == 2):
                    ring = _clean_ring(_ribbon_polygon(tpts, half_w=max(0.4, sw / 2.0)))
                else:
                    ring = _clean_ring(tpts)
                    if len(ring) < 3 or shoelace_area(ring) <= 1e-4:
                        ring = _clean_ring(_ribbon_polygon(tpts, half_w=max(0.4, sw / 2.0)))
                if len(ring) >= 3 and shoelace_area(ring) > 1e-4:
                    seg = [f"M {ring[0][0]:.3f},{ring[0][1]:.3f}"]
                    seg.extend(f"L {px:.3f},{py:.3f}" for px, py in ring[1:])
                    seg.append("Z")
                    path_chunks.append(" ".join(seg))
                    total_subpaths += 1
                    total_vertices += len(ring)
            if path_chunks:
                d_str = " ".join(path_chunks)
                validate_closed_mlz_path(d_str)
                normalized_paths.append(d_str)

        for child in node:
            walk(child, cur_mat, fill, stroke, sw)

    walk(root, view_shift, "#000000", "none", 1.0)
    if not normalized_paths:
        raise ValueError(f"No drawable closed vector paths produced for {source_id}")

    vb_norm = f"0 0 {vw:.3f} {vh:.3f}"
    lines = [
        "<?xml version='1.0' encoding='utf-8'?>",
        (
            f'<svg xmlns="{SVG_NS}" version="1.1" viewBox="{vb_norm}" '
            f'width="{vw:.3f}" height="{vh:.3f}" '
            f'data-source-id="{xml_attr(source_id)}" '
            f'data-licence="{xml_attr(licence)}" '
            f'data-commercial-ok="{int(commercial_ok)}">'
        ),
        '  <g id="figures">',
    ]
    for idx, d_str in enumerate(normalized_paths):
        lines.append(
            f'    <path id="p_{idx:04d}" d="{d_str}" fill="#18181B" fill-rule="evenodd" stroke="none"/>'
        )
    lines.append("  </g>")
    lines.append("</svg>")
    out_bytes = ("\n".join(lines) + "\n").encode("utf-8")

    return {
        "svg_bytes": out_bytes,
        "normalized_svg_sha256": sha256_bytes(out_bytes),
        "view_box": vb_norm,
        "width": round(vw, 3),
        "height": round(vh, 3),
        "path_count": len(normalized_paths),
        "subpath_count": total_subpaths,
        "vertex_count": total_vertices,
        "fill_rule": "evenodd",
        "zero_foreign_tags": True,
        "zero_transforms": True,
        "zero_embedded_images": True,
    }


def _collect_batch_trace_keys(batch_trace_dir: Path) -> set[str]:
    keys: set[str] = set()
    if not batch_trace_dir.is_dir():
        return keys
    for date_dir in batch_trace_dir.iterdir():
        if not date_dir.is_dir():
            continue
        for plate_dir in date_dir.iterdir():
            if plate_dir.is_dir():
                keys.add(plate_dir.name.lower())
    return keys


def _load_catalog_fingerprints(catalog_db_path: Path) -> dict[str, set[str]]:
    db_uri = catalog_db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(db_uri, uri=True)) as db:
        source_ids = {r[0] for r in db.execute("SELECT source_id FROM sources")}
        source_urls = {r[0] for r in db.execute("SELECT source_url FROM sources WHERE source_url IS NOT NULL")}
        source_shas = {r[0] for r in db.execute("SELECT sha256 FROM sources WHERE sha256 IS NOT NULL")}
        svg_shas = {r[0] for r in db.execute("SELECT svg_sha256 FROM figure_audit WHERE svg_sha256 IS NOT NULL")}
    return {
        "source_ids": source_ids,
        "source_urls": source_urls,
        "source_shas": source_shas,
        "svg_shas": svg_shas,
    }


def run_pilot(
    wave4_dir: Path = DEFAULT_WAVE4_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    catalog_db_path: Path = DEFAULT_CATALOG_DB,
    batch_trace_dir: Path = DEFAULT_BATCH_TRACE_DIR,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    wave4_dir = Path(wave4_dir)
    output_dir = Path(output_dir)
    svg_out_dir = output_dir / "wikimedia_svgs"
    svg_out_dir.mkdir(parents=True, exist_ok=True)
    for stale in svg_out_dir.glob("*.svg"):
        stale.unlink()

    cat = _load_catalog_fingerprints(Path(catalog_db_path))
    batch_keys = _collect_batch_trace_keys(Path(batch_trace_dir))

    # 1. Normalize 16 pure-vector Wikimedia SVGs (exclude embedded raster)
    wm_manifest = json.loads((wave4_dir / "wikimedia_svgs_manifest.json").read_text(encoding="utf-8"))
    wm_normalized: list[dict[str, Any]] = []
    wm_excluded: list[dict[str, Any]] = []

    for it in sorted(wm_manifest["items"], key=lambda r: r["source_id"]):
        sid = it["source_id"]
        src_path = Path(repo_root) / it["local_path"]
        raw_bytes = src_path.read_bytes()
        raw_sha = sha256_bytes(raw_bytes)
        if raw_sha != it["sha256"]:
            raise ValueError(f"Wikimedia raw SHA mismatch for {sid}")
        if int(it["commercial_ok"]) != 1:
            raise ValueError(f"Non-commercial Wikimedia SVG unexpected: {sid}")
        overlap = (
            sid in cat["source_ids"]
            or it["description_url"] in cat["source_urls"]
            or raw_sha in cat["source_shas"]
            or raw_sha in cat["svg_shas"]
        )
        if overlap:
            raise ValueError(f"Unexpected catalog overlap for Wikimedia SVG: {sid}")

        if it.get("embedded_raster_image_tags", 0) > 0 or not it.get("viewBox"):
            wm_excluded.append(
                {
                    "source_id": sid,
                    "title": it["title"],
                    "reason": "embedded_raster_image_tag_and_missing_viewBox",
                    "embedded_raster_image_tags": it.get("embedded_raster_image_tags", 0),
                    "viewBox": it.get("viewBox"),
                }
            )
            continue

        norm = normalize_wikimedia_svg(
            svg_bytes=raw_bytes,
            source_id=sid,
            licence=it["licence"],
            commercial_ok=int(it["commercial_ok"]),
        )
        out_name = f"{sid}.svg"
        (svg_out_dir / out_name).write_bytes(norm["svg_bytes"])
        wm_normalized.append(
            {
                "source_id": sid,
                "pageid": it["pageid"],
                "title": it["title"],
                "licence": it["licence"],
                "commercial_ok": 1,
                "description_url": it["description_url"],
                "raw_sha256": raw_sha,
                "normalized_svg_path": f"wikimedia_svgs/{out_name}",
                "normalized_svg_bytes": len(norm["svg_bytes"]),
                "normalized_svg_sha256": norm["normalized_svg_sha256"],
                "view_box": norm["view_box"],
                "width": norm["width"],
                "height": norm["height"],
                "path_count": norm["path_count"],
                "subpath_count": norm["subpath_count"],
                "vertex_count": norm["vertex_count"],
                "fill_rule": norm["fill_rule"],
                "zero_foreign_tags": norm["zero_foreign_tags"],
                "zero_transforms": norm["zero_transforms"],
                "zero_embedded_images": norm["zero_embedded_images"],
                "catalog_overlap": False,
            }
        )

    wm_out = {
        "schema_version": 1,
        "source_archive": "wikimedia",
        "commercial_ok": 1,
        "normalized_count": len(wm_normalized),
        "excluded_count": len(wm_excluded),
        "excluded_items": wm_excluded,
        "items": wm_normalized,
    }
    wm_bytes = canonical_json_bytes(wm_out)
    (output_dir / "wikimedia_normalized_manifest.json").write_bytes(wm_bytes)

    # 2. Audit & index 43 K-samsök PDM 1.0 drawings for trace_source.py / new_source_prepare.py readiness
    ks_manifest = json.loads((wave4_dir / "ksamsok_pdm_manifest.json").read_text(encoding="utf-8"))
    ks_items: list[dict[str, Any]] = []
    for it in sorted(ks_manifest["items"], key=lambda r: r["source_id"]):
        sid = it["source_id"]
        img_path = Path(repo_root) / it["resolved_path"]
        if not img_path.is_file():
            raise ValueError(f"Missing K-samsök image on disk: {img_path}")
        raw_bytes = img_path.read_bytes()
        sha = sha256_bytes(raw_bytes)
        if sha != it["sha256"] or len(raw_bytes) != it["bytes"]:
            raise ValueError(f"K-samsök file checksum/size mismatch: {sid}")
        with Image.open(img_path) as im:
            w, h = im.size
            fmt = im.format
        if (w, h) != (it["width_px"], it["height_px"]):
            raise ValueError(f"K-samsök dimension mismatch: {sid}")
        if not it["commercial_ok"]:
            raise ValueError(f"Non-commercial K-samsök item unexpected: {sid}")

        cat_overlap = (
            sid in cat["source_ids"]
            or it["source_url"] in cat["source_urls"]
            or sha in cat["source_shas"]
        )
        bt_overlap = sha[:12].lower() in batch_keys
        if cat_overlap or bt_overlap:
            raise ValueError(f"Unexpected overlap for K-samsök {sid}: cat={cat_overlap}, batch_trace={bt_overlap}")

        pixels = w * h
        readiness_tier = (
            "ready_bw_tracing"
            if it["likely_bw_or_monochrome_drawing"]
            else "ready_warm_paper_visual_check"
        )
        ks_items.append(
            {
                "source_id": sid,
                "source_archive": "ksamsok",
                "organization_short": it["organization_short"],
                "title": it["title"],
                "site": it["site"],
                "media_type": it["media_type"],
                "licence": it["licence"],
                "commercial_ok": 1,
                "source_url": it["source_url"],
                "resolved_path": it["resolved_path"],
                "sha256": sha,
                "sha12_key": sha[:12],
                "bytes": len(raw_bytes),
                "width_px": w,
                "height_px": h,
                "pixels": pixels,
                "pillow_format": fmt,
                "mean_hsv_saturation_0_255": it["mean_hsv_saturation_0_255"],
                "likely_bw_or_monochrome_drawing": bool(it["likely_bw_or_monochrome_drawing"]),
                "catalog_overlap": False,
                "batch_trace_overlap": False,
                "readiness_tier": readiness_tier,
                "requires_catalog_source_registration": True,
                "target_archive_raw_path": f"sources/ksamsok_pdm_wave/raw/{img_path.name}",
            }
        )

    ks_out = {
        "schema_version": 1,
        "source_archive": "ksamsok",
        "licence": "Public Domain Mark 1.0",
        "commercial_ok": 1,
        "total_items": len(ks_items),
        "catalog_overlaps": 0,
        "batch_trace_overlaps": 0,
        "pipeline_prerequisites": {
            "trace_source_py": "Requires sources row in data/catalog.sqlite3 with raw_path under helleristninger/sources/.",
            "new_source_prepare_py": "Requires sources + source_frames rows in data/catalog.sqlite3 before claiming and tracing.",
        },
        "by_readiness_tier": dict(sorted(Counter(r["readiness_tier"] for r in ks_items).items())),
        "by_organization": dict(sorted(Counter(r["organization_short"] for r in ks_items).items())),
        "items": ks_items,
    }
    ks_bytes = canonical_json_bytes(ks_out)
    (output_dir / "ksamsok_readiness_manifest.json").write_bytes(ks_bytes)

    report = {
        "wikimedia": {
            "manifest_sha256": sha256_bytes(wm_bytes),
            "normalized_pure_vector_svgs": len(wm_normalized),
            "excluded_embedded_raster_svgs": len(wm_excluded),
            "excluded_ids": [e["source_id"] for e in wm_excluded],
            "total_normalized_paths": sum(r["path_count"] for r in wm_normalized),
            "total_normalized_subpaths": sum(r["subpath_count"] for r in wm_normalized),
            "total_normalized_vertices": sum(r["vertex_count"] for r in wm_normalized),
            "total_normalized_bytes": sum(r["normalized_svg_bytes"] for r in wm_normalized),
            "commercial_ok_count": sum(r["commercial_ok"] for r in wm_normalized),
            "catalog_overlaps": 0,
        },
        "ksamsok": {
            "manifest_sha256": sha256_bytes(ks_bytes),
            "total_audited": len(ks_items),
            "total_bytes": sum(r["bytes"] for r in ks_items),
            "commercial_ok_count": sum(r["commercial_ok"] for r in ks_items),
            "catalog_overlaps": 0,
            "batch_trace_overlaps": 0,
            "by_readiness_tier": ks_out["by_readiness_tier"],
            "by_organization": ks_out["by_organization"],
        },
    }
    (output_dir / "report.json").write_bytes(canonical_json_bytes(report))
    return report


def validate_normalized(output_dir: Path = DEFAULT_OUTPUT_DIR, repo_root: Path = ROOT) -> dict[str, Any]:
    output_dir = Path(output_dir)
    wm = json.loads((output_dir / "wikimedia_normalized_manifest.json").read_text(encoding="utf-8"))
    assert wm["commercial_ok"] == 1
    assert wm["normalized_count"] == len(wm["items"])

    for it in wm["items"]:
        assert it["commercial_ok"] == 1
        assert it["fill_rule"] == "evenodd"
        svg_path = output_dir / it["normalized_svg_path"]
        raw = svg_path.read_bytes()
        assert sha256_bytes(raw) == it["normalized_svg_sha256"]
        assert len(raw) == it["normalized_svg_bytes"]
        root = ET.fromstring(raw)
        assert root.tag == f"{{{SVG_NS}}}svg"
        assert root.get("viewBox") == it["view_box"]
        assert root.get("data-commercial-ok") == "1"
        for el in root.iter():
            tag = el.tag.removeprefix(f"{{{SVG_NS}}}")
            assert el.tag.startswith(f"{{{SVG_NS}}}") and tag in ALLOWED_NORMALIZED_TAGS
            assert "transform" not in el.attrib
        fig_g = root.find(f"{{{SVG_NS}}}g[@id='figures']")
        assert fig_g is not None
        paths = fig_g.findall(f"{{{SVG_NS}}}path")
        assert len(paths) == it["path_count"]
        for p in paths:
            assert p.get("fill-rule") == "evenodd"
            validate_closed_mlz_path(p.get("d", ""))

    ks = json.loads((output_dir / "ksamsok_readiness_manifest.json").read_text(encoding="utf-8"))
    assert ks["commercial_ok"] == 1
    assert ks["catalog_overlaps"] == 0 and ks["batch_trace_overlaps"] == 0
    for it in ks["items"]:
        assert it["commercial_ok"] == 1
        p = Path(repo_root) / it["resolved_path"]
        assert p.is_file()
        assert sha256_bytes(p.read_bytes()) == it["sha256"]

    return {
        "status": "ok",
        "wikimedia_svgs_verified": len(wm["items"]),
        "wikimedia_excluded": wm["excluded_count"],
        "ksamsok_verified": len(ks["items"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize Wikimedia SVGs and audit K-samsök PDM drawings.")
    parser.add_argument("action", choices=["prepare", "check"], default="prepare", nargs="?")
    parser.add_argument("--wave4-dir", type=Path, default=DEFAULT_WAVE4_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--catalog-db", type=Path, default=DEFAULT_CATALOG_DB)
    parser.add_argument("--batch-trace-dir", type=Path, default=DEFAULT_BATCH_TRACE_DIR)
    args = parser.parse_args()

    if args.action == "prepare":
        report = run_pilot(args.wave4_dir, args.output_dir, args.catalog_db, args.batch_trace_dir)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        summary = validate_normalized(args.output_dir)
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
