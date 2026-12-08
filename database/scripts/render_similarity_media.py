#!/usr/bin/env python3
"""Render similarity walk MP4s, looping GIFs, and visual QA sheets from vector-data."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTFORGE_BIN = Path(r"C:\Program Files\FontForgeBuilds\bin")
if FONTFORGE_BIN.is_dir():
    os.environ["PATH"] = f"{FONTFORGE_BIN};{os.environ.get('PATH', '')}"

import cairocffi  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
DEFAULT_WALKS_PATH = REPO_ROOT / "database" / ".local" / "vector-similarity-v4" / "walks.json"
DEFAULT_MATCHES_PATH = (
    REPO_ROOT / "database" / "research" / "results" / "vector-similarity-v4" / "cross_corpus_matches.json"
)
DEFAULT_MEDIA_DIR = REPO_ROOT / "database" / ".local" / "vector-similarity-v4" / "media"

NUM_RE = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")

WALK_MP4_SPECS = [
    ("entire_corpus", "nn-walk-entire-corpus-v4.mp4"),
    ("animals", "nn-walk-animals-v4.mp4"),
    ("ships", "nn-walk-ships-v4.mp4"),
    ("humans", "nn-walk-humans-v4.mp4"),
    ("symbols", "nn-walk-symbols-v4.mp4"),
    ("new_global", "nn-walk-new-global-v4.mp4"),
]

WALK_GIF_SPECS = [
    ("entire_corpus_highlight", "nn-walk-entire-corpus-v4-highlight.gif"),
    ("animals", "nn-walk-animals-v4.gif"),
    ("ships", "nn-walk-ships-v4.gif"),
    ("humans", "nn-walk-humans-v4.gif"),
    ("symbols", "nn-walk-symbols-v4.gif"),
    ("new_global", "nn-walk-new-global-v4.gif"),
]


def free_disk_gb(path: Path = REPO_ROOT) -> float:
    return shutil.disk_usage(path).free / 1e9


def _arc_to_cubic_segments(
    x0: float,
    y0: float,
    rx: float,
    ry: float,
    phi_deg: float,
    large_arc: int,
    sweep: int,
    x: float,
    y: float,
) -> list[tuple[float, float, float, float, float, float]]:
    """Convert SVG elliptical arc to cubic Bezier segments (SVG F.6.5/F.6.6)."""
    if x0 == x and y0 == y:
        return []
    rx = abs(rx)
    ry = abs(ry)
    if rx == 0.0 or ry == 0.0:
        return [(x0, y0, x, y, x, y)]

    phi = math.radians(phi_deg % 360.0)
    cos_p = math.cos(phi)
    sin_p = math.sin(phi)

    dx2 = (x0 - x) * 0.5
    dy2 = (y0 - y) * 0.5
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2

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
        return [(x0, y0, x, y, x, y)]
    num = max(0.0, rx_sq * ry_sq - denom)
    coef = math.sqrt(num / denom)
    if large_arc == sweep:
        coef = -coef

    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)

    cx = cos_p * cxp - sin_p * cyp + (x0 + x) * 0.5
    cy = sin_p * cxp + cos_p * cyp + (y0 + y) * 0.5

    def vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        if mag == 0.0:
            return 0.0
        val = max(-1.0, min(1.0, dot / mag))
        ang = math.acos(val)
        return -ang if (ux * vy - uy * vx) < 0 else ang

    ux = (x1p - cxp) / rx
    uy = (y1p - cyp) / ry
    vx = (-x1p - cxp) / rx
    vy = (-y1p - cyp) / ry
    theta1 = vec_angle(1.0, 0.0, ux, uy)
    dtheta = vec_angle(ux, uy, vx, vy)
    if sweep == 0 and dtheta > 0:
        dtheta -= 2.0 * math.pi
    elif sweep == 1 and dtheta < 0:
        dtheta += 2.0 * math.pi

    segs = max(1, int(math.ceil(abs(dtheta) / (math.pi * 0.5))))
    delta = dtheta / segs
    t_coef = (4.0 / 3.0) * math.tan(delta * 0.25)

    out: list[tuple[float, float, float, float, float, float]] = []
    t0 = theta1
    for _ in range(segs):
        t1 = t0 + delta
        c0, s0 = math.cos(t0), math.sin(t0)
        c1, s1 = math.cos(t1), math.sin(t1)

        epx1 = c0 - t_coef * s0
        epy1 = s0 + t_coef * c0
        epx2 = c1 + t_coef * s1
        epy2 = s1 - t_coef * c1

        c1x = cx + cos_p * (rx * epx1) - sin_p * (ry * epy1)
        c1y = cy + sin_p * (rx * epx1) + cos_p * (ry * epy1)
        c2x = cx + cos_p * (rx * epx2) - sin_p * (ry * epy2)
        c2y = cy + sin_p * (rx * epx2) + cos_p * (ry * epy2)
        ex = cx + cos_p * (rx * c1) - sin_p * (ry * s1)
        ey = cy + sin_p * (rx * c1) + cos_p * (ry * s1)
        out.append((c1x, c1y, c2x, c2y, ex, ey))
        t0 = t1
    return out


def build_cairo_path(ctx: cairocffi.Context, d_str: str) -> None:
    """Parse an SVG path string (all 20 SVG commands) into a Cairo path."""
    ctx.new_path()
    n = len(d_str)
    pos = 0
    cmd = ""
    cx = cy = 0.0
    sx = sy = 0.0
    last_cubic_x: float | None = None
    last_cubic_y: float | None = None
    last_quad_x: float | None = None
    last_quad_y: float | None = None

    def skip_sep() -> None:
        nonlocal pos
        while pos < n and d_str[pos] in " \t\r\n,":
            pos += 1

    def read_num() -> float:
        nonlocal pos
        skip_sep()
        m = NUM_RE.match(d_str, pos)
        if not m:
            raise ValueError(f"Expected number at pos {pos} in path: {d_str[pos:pos+24]!r}")
        pos = m.end()
        return float(m.group(0))

    def read_flag() -> int:
        nonlocal pos
        skip_sep()
        if pos >= n or d_str[pos] not in ("0", "1"):
            raise ValueError(f"Expected arc flag at pos {pos} in path: {d_str[pos:pos+24]!r}")
        val = 1 if d_str[pos] == "1" else 0
        pos += 1
        return val

    def has_num() -> bool:
        skip_sep()
        if pos >= n:
            return False
        ch = d_str[pos]
        return ch.isdigit() or ch in "+-."

    while True:
        skip_sep()
        if pos >= n:
            break
        ch = d_str[pos]
        if ch.isalpha():
            cmd = ch
            pos += 1
            if cmd in ("Z", "z"):
                ctx.close_path()
                cx, cy = sx, sy
                last_cubic_x = last_cubic_y = None
                last_quad_x = last_quad_y = None
                continue
        elif not cmd:
            raise ValueError(f"Unexpected token at pos {pos}: {d_str[pos:pos+24]!r}")

        if cmd in ("M", "m"):
            first = True
            while has_num():
                x, y = read_num(), read_num()
                if cmd == "m":
                    x += cx
                    y += cy
                if first:
                    ctx.move_to(x, y)
                    sx, sy = x, y
                    first = False
                else:
                    ctx.line_to(x, y)
                cx, cy = x, y
            cmd = "L" if cmd == "M" else "l"
            last_cubic_x = last_cubic_y = None
            last_quad_x = last_quad_y = None
        elif cmd in ("L", "l"):
            while has_num():
                x, y = read_num(), read_num()
                if cmd == "l":
                    x += cx
                    y += cy
                ctx.line_to(x, y)
                cx, cy = x, y
            last_cubic_x = last_cubic_y = None
            last_quad_x = last_quad_y = None
        elif cmd in ("H", "h"):
            while has_num():
                x = read_num()
                if cmd == "h":
                    x += cx
                ctx.line_to(x, cy)
                cx = x
            last_cubic_x = last_cubic_y = None
            last_quad_x = last_quad_y = None
        elif cmd in ("V", "v"):
            while has_num():
                y = read_num()
                if cmd == "v":
                    y += cy
                ctx.line_to(cx, y)
                cy = y
            last_cubic_x = last_cubic_y = None
            last_quad_x = last_quad_y = None
        elif cmd in ("C", "c"):
            while has_num():
                x1, y1 = read_num(), read_num()
                x2, y2 = read_num(), read_num()
                x, y = read_num(), read_num()
                if cmd == "c":
                    x1 += cx
                    y1 += cy
                    x2 += cx
                    y2 += cy
                    x += cx
                    y += cy
                ctx.curve_to(x1, y1, x2, y2, x, y)
                last_cubic_x, last_cubic_y = x2, y2
                cx, cy = x, y
            last_quad_x = last_quad_y = None
        elif cmd in ("S", "s"):
            while has_num():
                if last_cubic_x is not None and last_cubic_y is not None:
                    x1 = 2.0 * cx - last_cubic_x
                    y1 = 2.0 * cy - last_cubic_y
                else:
                    x1, y1 = cx, cy
                x2, y2 = read_num(), read_num()
                x, y = read_num(), read_num()
                if cmd == "s":
                    x2 += cx
                    y2 += cy
                    x += cx
                    y += cy
                ctx.curve_to(x1, y1, x2, y2, x, y)
                last_cubic_x, last_cubic_y = x2, y2
                cx, cy = x, y
            last_quad_x = last_quad_y = None
        elif cmd in ("Q", "q"):
            while has_num():
                qx, qy = read_num(), read_num()
                x, y = read_num(), read_num()
                if cmd == "q":
                    qx += cx
                    qy += cy
                    x += cx
                    y += cy
                c1x = cx + (2.0 / 3.0) * (qx - cx)
                c1y = cy + (2.0 / 3.0) * (qy - cy)
                c2x = x + (2.0 / 3.0) * (qx - x)
                c2y = y + (2.0 / 3.0) * (qy - y)
                ctx.curve_to(c1x, c1y, c2x, c2y, x, y)
                last_quad_x, last_quad_y = qx, qy
                cx, cy = x, y
            last_cubic_x = last_cubic_y = None
        elif cmd in ("T", "t"):
            while has_num():
                if last_quad_x is not None and last_quad_y is not None:
                    qx = 2.0 * cx - last_quad_x
                    qy = 2.0 * cy - last_quad_y
                else:
                    qx, qy = cx, cy
                x, y = read_num(), read_num()
                if cmd == "t":
                    x += cx
                    y += cy
                c1x = cx + (2.0 / 3.0) * (qx - cx)
                c1y = cy + (2.0 / 3.0) * (qy - cy)
                c2x = x + (2.0 / 3.0) * (qx - x)
                c2y = y + (2.0 / 3.0) * (qy - y)
                ctx.curve_to(c1x, c1y, c2x, c2y, x, y)
                last_quad_x, last_quad_y = qx, qy
                cx, cy = x, y
            last_cubic_x = last_cubic_y = None
        elif cmd in ("A", "a"):
            while has_num():
                rx, ry = read_num(), read_num()
                phi = read_num()
                large_arc = read_flag()
                sweep = read_flag()
                x, y = read_num(), read_num()
                if cmd == "a":
                    x += cx
                    y += cy
                for c1x, c1y, c2x, c2y, ex, ey in _arc_to_cubic_segments(
                    cx, cy, rx, ry, phi, large_arc, sweep, x, y
                ):
                    ctx.curve_to(c1x, c1y, c2x, c2y, ex, ey)
                cx, cy = x, y
            last_cubic_x = last_cubic_y = None
            last_quad_x = last_quad_y = None
        else:
            raise ValueError(f"Unsupported SVG path command {cmd!r} at pos {pos}")


class CairoMotifRenderer:
    """Reusable Cairo A8 renderer: pure black motif centered on pure white square."""

    def __init__(self, size: int, fill_ratio: float = 0.80) -> None:
        self.size = int(size)
        self.fill_ratio = float(fill_ratio)
        self.surface = cairocffi.ImageSurface(cairocffi.FORMAT_A8, self.size, self.size)
        self.ctx = cairocffi.Context(self.surface)
        self.ctx.set_antialias(cairocffi.ANTIALIAS_BEST)
        self.stride = self.surface.get_stride()

    def render_gray(self, d_str: str, fill_rule: str = "evenodd") -> np.ndarray:
        ctx = self.ctx
        ctx.identity_matrix()
        build_cairo_path(ctx, d_str)
        ctx.set_fill_rule(
            cairocffi.FILL_RULE_EVEN_ODD if fill_rule == "evenodd" else cairocffi.FILL_RULE_WINDING
        )
        xmin, ymin, xmax, ymax = ctx.fill_extents()
        if (xmax - xmin) <= 1e-6 or (ymax - ymin) <= 1e-6:
            xmin, ymin, xmax, ymax = ctx.path_extents()
        path_obj = ctx.copy_path()

        w = max(xmax - xmin, 1e-6)
        h = max(ymax - ymin, 1e-6)
        scale = (self.size * self.fill_ratio) / max(w, h)
        ox = (self.size - w * scale) * 0.5 - xmin * scale
        oy = (self.size - h * scale) * 0.5 - ymin * scale

        ctx.save()
        ctx.set_operator(cairocffi.OPERATOR_CLEAR)
        ctx.paint()
        ctx.set_operator(cairocffi.OPERATOR_OVER)
        ctx.new_path()
        ctx.translate(ox, oy)
        ctx.scale(scale, scale)
        ctx.append_path(path_obj)
        ctx.set_source_rgba(0.0, 0.0, 0.0, 1.0)
        ctx.fill()
        ctx.restore()

        buf = np.frombuffer(self.surface.get_data(), dtype=np.uint8).reshape(self.size, self.stride)
        frame = (255 - buf[:, : self.size]).copy()
        if int((frame < 255).sum()) == 0:
            ctx.save()
            ctx.set_operator(cairocffi.OPERATOR_OVER)
            ctx.new_path()
            ctx.translate(ox, oy)
            ctx.scale(scale, scale)
            ctx.append_path(path_obj)
            ctx.set_line_width(max(2.0 / scale, 1e-3))
            ctx.set_source_rgba(0.0, 0.0, 0.0, 1.0)
            ctx.stroke()
            ctx.restore()
            buf = np.frombuffer(self.surface.get_data(), dtype=np.uint8).reshape(self.size, self.stride)
            frame = (255 - buf[:, : self.size]).copy()
        return frame


_WORKER_RENDERER: CairoMotifRenderer | None = None


def _init_worker(size: int, fill_ratio: float) -> None:
    global _WORKER_RENDERER
    _WORKER_RENDERER = CairoMotifRenderer(size=size, fill_ratio=fill_ratio)


def _render_batch_bytes(items: list[tuple[str, str]]) -> bytes:
    assert _WORKER_RENDERER is not None
    chunks = [_WORKER_RENDERER.render_gray(d_str, fill_rule).tobytes() for d_str, fill_rule in items]
    return b"".join(chunks)


def load_vector_corpus(vector_data_dir: Path = VECTOR_DATA_DIR) -> tuple[dict[str, tuple[str, str]], dict[str, dict[str, Any]]]:
    """Load all vector paths (id -> (d, fill_rule)) and index metadata."""
    index = json.loads((vector_data_dir / "index.json").read_text(encoding="utf-8"))
    group_labels = {g["key"]: g.get("label", g["key"]) for g in index.get("groups", [])}
    meta: dict[str, dict[str, Any]] = {}
    for rec in index.get("records", []):
        vid, motif_class, group_key = rec[0], rec[1], rec[2]
        meta[vid] = {
            "motif_class": motif_class,
            "group": group_key,
            "group_label": group_labels.get(group_key, group_key),
        }

    vectors: dict[str, tuple[str, str]] = {}
    for ch in index["chunks"]:
        with gzip.open(vector_data_dir / ch["file"], "rt", encoding="utf-8") as f:
            payload = json.load(f)
        for vid, val in payload.items():
            vectors[vid] = (val[1], val[2] if len(val) > 2 else "evenodd")
    return vectors, meta


def stream_walk_to_mp4(
    walk_ids: list[str],
    vectors: dict[str, tuple[str, str]],
    out_mp4: Path,
    size: int = 1080,
    fps: int = 25,
    crf: int = 20,
    preset: str = "fast",
    workers: int = 4,
    batch_size: int = 48,
) -> dict[str, Any]:
    """Render walk frames in memory and pipe raw grayscale directly into ffmpeg H.264."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    free_before = free_disk_gb()
    t0 = time.perf_counter()

    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-s",
        f"{size}x{size}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        str(crf),
        "-preset",
        preset,
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    items = [vectors[vid] for vid in walk_ids]
    n_frames = len(items)

    try:
        if workers > 1 and n_frames >= batch_size * 2:
            batches = [items[i : i + batch_size] for i in range(0, n_frames, batch_size)]
            with ProcessPoolExecutor(
                max_workers=workers, initializer=_init_worker, initargs=(size, 0.80)
            ) as pool:
                for raw_bytes in pool.map(_render_batch_bytes, batches):
                    proc.stdin.write(raw_bytes)
        else:
            renderer = CairoMotifRenderer(size=size, fill_ratio=0.80)
            for d_str, fill_rule in items:
                proc.stdin.write(renderer.render_gray(d_str, fill_rule).tobytes())
        proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait()
    except Exception:
        proc.kill()
        proc.wait()
        raise

    if ret != 0:
        raise RuntimeError(f"ffmpeg failed for {out_mp4}: {stderr_bytes.decode('utf-8', 'replace')}")

    dt = time.perf_counter() - t0
    free_after = free_disk_gb()
    return {
        "file": str(out_mp4),
        "frames": n_frames,
        "seconds": round(dt, 2),
        "size_mb": round(out_mp4.stat().st_size / 1e6, 2),
        "free_gb_before": round(free_before, 2),
        "free_gb_after": round(free_after, 2),
    }


def stream_walk_to_gif(
    walk_ids: list[str],
    vectors: dict[str, tuple[str, str]],
    out_gif: Path,
    size: int = 480,
    fps: int = 14,
) -> dict[str, Any]:
    """Render 480x480 grayscale walk frames and pipe to ffmpeg palettegen/paletteuse GIF."""
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    free_before = free_disk_gb()
    t0 = time.perf_counter()

    vf = (
        "split[s0][s1];"
        "[s0]palettegen=max_colors=32:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=none"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-s",
        f"{size}x{size}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-vf",
        vf,
        "-loop",
        "0",
        str(out_gif),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    renderer = CairoMotifRenderer(size=size, fill_ratio=0.80)
    try:
        for vid in walk_ids:
            d_str, fill_rule = vectors[vid]
            proc.stdin.write(renderer.render_gray(d_str, fill_rule).tobytes())
        proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait()
    except Exception:
        proc.kill()
        proc.wait()
        raise

    if ret != 0:
        raise RuntimeError(f"ffmpeg GIF failed for {out_gif}: {stderr_bytes.decode('utf-8', 'replace')}")

    dt = time.perf_counter() - t0
    free_after = free_disk_gb()
    return {
        "file": str(out_gif),
        "frames": len(walk_ids),
        "seconds": round(dt, 2),
        "size_mb": round(out_gif.stat().st_size / 1e6, 2),
        "free_gb_before": round(free_before, 2),
        "free_gb_after": round(free_after, 2),
    }


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf"]
        if bold
        else ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    ell = "..."
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + ell, font=font) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + ell


def _normalize_matches(raw_matches: Any) -> list[dict[str, Any]]:
    if isinstance(raw_matches, dict):
        for key in ("matches", "pairs", "cross_corpus_matches", "items", "top_matches"):
            if isinstance(raw_matches.get(key), list):
                raw_matches = raw_matches[key]
                break
    if not isinstance(raw_matches, list):
        raise ValueError("Unsupported cross_corpus_matches.json structure")

    out: list[dict[str, Any]] = []
    for item in raw_matches:
        id_a = item.get("id_a") or item.get("id") or item.get("source_id") or item.get("a_id")
        id_b = item.get("id_b") or item.get("neighbor_id") or item.get("target_id") or item.get("b_id")
        grp_a = item.get("group_a") or item.get("group") or item.get("source_group") or ""
        grp_b = item.get("group_b") or item.get("neighbor_group") or item.get("target_group") or ""
        sim = item.get("combined_sim")
        if sim is None:
            sim = item.get("similarity", item.get("score", 0.0))
        iou = item.get("soft_iou")
        chamfer = item.get("chamfer_sim")
        out.append(
            {
                "id_a": str(id_a),
                "id_b": str(id_b),
                "group_a": str(grp_a),
                "group_b": str(grp_b),
                "country_a": str(item.get("country_a") or ""),
                "country_b": str(item.get("country_b") or ""),
                "combined_sim": float(sim or 0.0),
                "soft_iou": float(iou) if iou is not None else None,
                "chamfer_sim": float(chamfer) if chamfer is not None else None,
            }
        )
    return out


def _normalize_walks(raw_walks: Any) -> dict[str, dict[str, Any]]:
    if isinstance(raw_walks, dict) and "walks" in raw_walks and isinstance(raw_walks["walks"], dict):
        raw_walks = raw_walks["walks"]
    if not isinstance(raw_walks, dict):
        raise ValueError("Unsupported walks.json structure")

    aliases = {
        "entire_corpus": ["entire_corpus", "all", "corpus", "full_corpus"],
        "entire_corpus_highlight": ["entire_corpus_highlight", "highlight", "entire_corpus_loop"],
        "animals": ["animals", "animal"],
        "ships": ["ships", "ship", "boats"],
        "humans": ["humans", "human", "anthropomorph", "anthropomorphs"],
        "symbols": ["symbols", "symbol", "geometries"],
        "new_global": ["new_global", "new_supplements", "supplements", "global"],
    }
    normalized: dict[str, dict[str, Any]] = {}
    for canonical, keys in aliases.items():
        for k in keys:
            if k in raw_walks:
                entry = raw_walks[k]
                if isinstance(entry, list):
                    normalized[canonical] = {"ids": [str(x) for x in entry]}
                elif isinstance(entry, dict):
                    ids = entry.get("ids") or entry.get("walk") or entry.get("order") or entry.get("sequence")
                    if ids is not None:
                        normalized[canonical] = {**entry, "ids": [str(x) for x in ids]}
                break
    return normalized


def select_gif_slice(walk_ids: list[str], step_sims: list[float] | None = None, target_max: int = 420) -> list[str]:
    """Select a smooth contiguous 300-450 frame window (or full walk if shorter)."""
    n = len(walk_ids)
    if n <= target_max:
        return walk_ids
    if step_sims and len(step_sims) >= n - 1:
        arr = np.asarray(step_sims[: n - 1], dtype=np.float64)
        w = target_max - 1
        csum = np.concatenate([[0.0], np.cumsum(arr)])
        win_means = (csum[w:] - csum[:-w]) / w
        best_start = int(np.argmax(win_means))
        return walk_ids[best_start : best_start + target_max]
    start = max(0, (n - target_max) // 2)
    return walk_ids[start : start + target_max]


def render_cross_corpus_gif(
    matches: list[dict[str, Any]],
    vectors: dict[str, tuple[str, str]],
    meta: dict[str, dict[str, Any]],
    out_gif: Path,
    top_n: int = 40,
    size: int = 480,
    hold_fps: float = 0.8,
) -> dict[str, Any]:
    """Render 480x480 looping GIF showcasing top 40 cross-corpus matches side-by-side."""
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    free_before = free_disk_gb()
    t0 = time.perf_counter()

    selected = [m for m in matches if m["id_a"] in vectors and m["id_b"] in vectors][:top_n]
    if not selected:
        raise ValueError("No valid cross-corpus matches found in vector corpus")

    glyph_size = 204
    renderer = CairoMotifRenderer(size=glyph_size, fill_ratio=0.84)
    font_title = _load_font(16, bold=True)
    font_sub = _load_font(13, bold=False)
    font_small = _load_font(11, bold=False)

    vf = (
        "split[s0][s1];"
        "[s0]palettegen=max_colors=32:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=none"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-s",
        f"{size}x{size}",
        "-r",
        str(hold_fps),
        "-i",
        "-",
        "-vf",
        vf,
        "-loop",
        "0",
        str(out_gif),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for idx, m in enumerate(selected, start=1):
            img = Image.new("L", (size, size), 255)
            draw = ImageDraw.Draw(img)

            sim_text = f"#{idx}/{len(selected)}  sim={m['combined_sim']:.3f}"
            if m.get("soft_iou") is not None:
                sim_text += f"  iou={m['soft_iou']:.2f}"
            draw.rectangle((0, 0, size, 48), fill=244)
            draw.line((0, 48, size, 48), fill=200, width=1)
            draw.text((16, 13), sim_text, fill=0, font=font_title)

            ga = m["group_a"] or meta.get(m["id_a"], {}).get("group", "")
            gb = m["group_b"] or meta.get(m["id_b"], {}).get("group", "")
            if m.get("country_a"):
                ga = f"{ga} [{m['country_a']}]"
            if m.get("country_b"):
                gb = f"{gb} [{m['country_b']}]"

            left_x, right_x, top_y = 22, 254, 92
            for gx, vid, grp in ((left_x, m["id_a"], ga), (right_x, m["id_b"], gb)):
                d_str, fill_rule = vectors[vid]
                glyph = renderer.render_gray(d_str, fill_rule)
                img.paste(Image.fromarray(glyph), (gx, top_y))
                draw.rectangle((gx - 1, top_y - 1, gx + glyph_size, top_y + glyph_size), outline=215, width=1)
                g_txt = _truncate_text(draw, grp, font_sub, glyph_size)
                id_txt = _truncate_text(draw, vid, font_small, glyph_size)
                draw.text((gx, top_y + glyph_size + 14), g_txt, fill=30, font=font_sub)
                draw.text((gx, top_y + glyph_size + 34), id_txt, fill=100, font=font_small)

            draw.line((size // 2, 64, size // 2, size - 48), fill=225, width=1)
            progress_w = int((size - 32) * (idx / len(selected)))
            draw.rectangle((16, size - 24, size - 16, size - 16), fill=230)
            draw.rectangle((16, size - 24, 16 + progress_w, size - 16), fill=40)

            proc.stdin.write(np.asarray(img, dtype=np.uint8).tobytes())

        proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait()
    except Exception:
        proc.kill()
        proc.wait()
        raise

    if ret != 0:
        raise RuntimeError(f"ffmpeg cross-corpus GIF failed: {stderr_bytes.decode('utf-8', 'replace')}")

    dt = time.perf_counter() - t0
    free_after = free_disk_gb()
    return {
        "file": str(out_gif),
        "frames": len(selected),
        "seconds": round(dt, 2),
        "size_mb": round(out_gif.stat().st_size / 1e6, 2),
        "free_gb_before": round(free_before, 2),
        "free_gb_after": round(free_after, 2),
    }


def render_cross_corpus_sheet(
    matches: list[dict[str, Any]],
    vectors: dict[str, tuple[str, str]],
    meta: dict[str, dict[str, Any]],
    out_png: Path,
    top_n: int = 36,
) -> dict[str, Any]:
    """Render static high-res side-by-side grid sheet of top 36 cross-corpus matches."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    selected = [m for m in matches if m["id_a"] in vectors and m["id_b"] in vectors][:top_n]
    cols = 4
    rows = max(1, math.ceil(len(selected) / cols))
    glyph = 180
    cell_w = glyph * 2 + 44
    cell_h = glyph + 74
    pad = 24
    header_h = 72
    w = pad * 2 + cols * cell_w + (cols - 1) * 18
    h = header_h + pad + rows * cell_h + (rows - 1) * 16 + pad

    sheet = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(sheet)
    font_h1 = _load_font(26, bold=True)
    font_title = _load_font(15, bold=True)
    font_small = _load_font(12, bold=False)

    draw.text(
        (pad, 20),
        f"Cross-Corpus Morphological Matches (Top {len(selected)}, Original Orientation)",
        fill=0,
        font=font_h1,
    )
    draw.line((pad, header_h - 8, w - pad, header_h - 8), fill=180, width=2)

    renderer = CairoMotifRenderer(size=glyph, fill_ratio=0.84)
    for idx, m in enumerate(selected):
        r, c = divmod(idx, cols)
        x0 = pad + c * (cell_w + 18)
        y0 = header_h + pad + r * (cell_h + 16)
        draw.rectangle((x0, y0, x0 + cell_w, y0 + cell_h), outline=200, width=1)
        draw.rectangle((x0, y0, x0 + cell_w, y0 + 28), fill=244)
        sim_lbl = f"#{idx + 1}  sim={m['combined_sim']:.3f}"
        if m.get("soft_iou") is not None:
            sim_lbl += f"  IoU={m['soft_iou']:.2f}"
        if m.get("chamfer_sim") is not None:
            sim_lbl += f"  ch={m['chamfer_sim']:.2f}"
        draw.text((x0 + 10, y0 + 6), sim_lbl, fill=0, font=font_title)

        ga = m["group_a"] or meta.get(m["id_a"], {}).get("group", "")
        gb = m["group_b"] or meta.get(m["id_b"], {}).get("group", "")
        if m.get("country_a"):
            ga = f"{ga} [{m['country_a']}]"
        if m.get("country_b"):
            gb = f"{gb} [{m['country_b']}]"
        for side, (vid, grp) in enumerate(((m["id_a"], ga), (m["id_b"], gb))):
            gx = x0 + 12 + side * (glyph + 20)
            gy = y0 + 34
            d_str, fill_rule = vectors[vid]
            arr = renderer.render_gray(d_str, fill_rule)
            sheet.paste(Image.fromarray(arr), (gx, gy))
            draw.text((gx, gy + glyph + 4), _truncate_text(draw, grp, font_small, glyph), fill=20, font=font_small)
            draw.text((gx, gy + glyph + 20), _truncate_text(draw, vid, font_small, glyph), fill=90, font=font_small)

    sheet.save(out_png, optimize=True)
    return {"file": str(out_png), "pairs": len(selected), "size": [w, h], "size_mb": round(out_png.stat().st_size / 1e6, 2)}


def render_walk_preview_strip(
    walks: dict[str, dict[str, Any]],
    vectors: dict[str, tuple[str, str]],
    out_png: Path,
    samples_per_walk: int = 16,
) -> dict[str, Any]:
    """Render static filmstrip sheet showing evenly sampled frames across all walks."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    order = [
        ("entire_corpus", "Entire Corpus"),
        ("entire_corpus_highlight", "Entire Corpus Highlight"),
        ("animals", "Animals"),
        ("ships", "Ships"),
        ("humans", "Humans"),
        ("symbols", "Symbols"),
        ("new_global", "New Global Supplements"),
    ]
    rows_data = [(k, lbl, walks[k]) for k, lbl in order if k in walks and walks[k].get("ids")]
    if not rows_data:
        for k, entry in walks.items():
            if entry.get("ids"):
                rows_data.append((k, k, entry))

    tile = 136
    gap = 8
    pad = 24
    header_h = 68
    row_header_h = 30
    w = pad * 2 + samples_per_walk * tile + (samples_per_walk - 1) * gap
    h = header_h + pad + len(rows_data) * (row_header_h + tile + 18) + pad

    sheet = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(sheet)
    font_h1 = _load_font(24, bold=True)
    font_row = _load_font(16, bold=True)

    draw.text((pad, 18), "Nearest-Neighbor Similarity Walk Filmstrips (v4)", fill=0, font=font_h1)
    draw.line((pad, header_h - 8, w - pad, header_h - 8), fill=180, width=2)

    renderer = CairoMotifRenderer(size=tile, fill_ratio=0.82)
    for r_idx, (k, lbl, entry) in enumerate(rows_data):
        ids = [vid for vid in entry["ids"] if vid in vectors]
        y0 = header_h + pad + r_idx * (row_header_h + tile + 18)
        sim_info = ""
        if "mean_step_sim_after" in entry:
            sim_info = f" | mean_step_sim={entry['mean_step_sim_after']:.3f}"
        elif "mean_step_sim" in entry:
            sim_info = f" | mean_step_sim={entry['mean_step_sim']:.3f}"
        draw.text((pad, y0 + 4), f"{lbl} ({len(ids):,} frames{sim_info})", fill=0, font=font_row)

        n = len(ids)
        sample_indices = (
            [int(round(i * (n - 1) / max(1, samples_per_walk - 1))) for i in range(samples_per_walk)]
            if n > 1
            else [0] * samples_per_walk
        )
        for c_idx, s_idx in enumerate(sample_indices):
            vid = ids[s_idx]
            d_str, fill_rule = vectors[vid]
            arr = renderer.render_gray(d_str, fill_rule)
            tx = pad + c_idx * (tile + gap)
            ty = y0 + row_header_h
            sheet.paste(Image.fromarray(arr), (tx, ty))
            draw.rectangle((tx, ty, tx + tile - 1, ty + tile - 1), outline=215, width=1)

    sheet.save(out_png, optimize=True)
    return {"file": str(out_png), "rows": len(rows_data), "size": [w, h], "size_mb": round(out_png.stat().st_size / 1e6, 2)}


def verify_mp4(path: Path, expected_frames: int, expected_size: int = 1080, expected_fps: int = 25) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)["streams"][0]
    w, h = int(info["width"]), int(info["height"])
    codec = info["codec_name"]
    num, den = (int(x) for x in info["r_frame_rate"].split("/"))
    fps = num / den
    nb_frames = int(info["nb_frames"])
    assert w == expected_size and h == expected_size, f"{path}: got {w}x{h}"
    assert codec == "h264", f"{path}: got codec {codec}"
    assert abs(fps - expected_fps) < 0.01, f"{path}: got fps {fps}"
    assert nb_frames == expected_frames, f"{path}: nb_frames={nb_frames} != {expected_frames}"
    return {"file": path.name, "codec": codec, "width": w, "height": h, "fps": fps, "nb_frames": nb_frames}


def verify_gif(path: Path, expected_size: int = 480, expected_frames: int | None = None) -> dict[str, Any]:
    with Image.open(path) as im:
        n_frames = getattr(im, "n_frames", 1)
        size = im.size
        assert size == (expected_size, expected_size), f"{path}: got size {size}"
        assert n_frames > 0, f"{path}: 0 frames"
        if expected_frames is not None:
            assert n_frames == expected_frames, f"{path}: n_frames={n_frames} != {expected_frames}"
        sample_indices = sorted({0, n_frames // 2, n_frames - 1})
        non_blank = 0
        for idx in sample_indices:
            im.seek(idx)
            arr = np.asarray(im.convert("L"))
            if int((arr < 245).sum()) > 10:
                non_blank += 1
        assert non_blank == len(sample_indices), f"{path}: blank frames detected"
    return {
        "file": path.name,
        "size": list(size),
        "n_frames": n_frames,
        "size_mb": round(path.stat().st_size / 1e6, 2),
    }


def run_smoke_test(vectors: dict[str, tuple[str, str]], meta: dict[str, dict[str, Any]], media_dir: Path) -> None:
    smoke_dir = media_dir / "_smoke_test"
    smoke_dir.mkdir(parents=True, exist_ok=True)
    try:
        ids = list(vectors.keys())
        # Include at least one 'nonzero' fill_rule and diverse groups
        nonzero_ids = [k for k, v in vectors.items() if v[1] == "nonzero"][:3]
        supp_ids = [k for k in ids if not k.startswith("hr_")][:8]
        fig_ids = [k for k in ids if k.startswith("hr_")][:12]
        dummy_walk = (nonzero_ids + supp_ids + fig_ids)[:20]

        dummy_matches = []
        for i in range(4):
            a = fig_ids[i]
            b = supp_ids[i % len(supp_ids)]
            dummy_matches.append(
                {
                    "id_a": a,
                    "id_b": b,
                    "group_a": meta.get(a, {}).get("group", "figures"),
                    "group_b": meta.get(b, {}).get("group", "supplement"),
                    "combined_sim": 0.91 - i * 0.03,
                    "soft_iou": 0.85 - i * 0.04,
                }
            )

        # Verify full SVG path command parser on synthetic complex path (C, S, Q, T, A, H, V, m, l, z)
        r_test = CairoMotifRenderer(size=256)
        synth_d = (
            "M 20 80 L 40 20 H 60 V 40 C 70 10, 90 10, 100 40 "
            "S 130 70, 140 40 Q 150 10, 160 40 T 180 40 "
            "A 20 20 0 01 200 60 a 10 10 0 10 -20 20 z"
        )
        arr = r_test.render_gray(synth_d, "evenodd")
        assert int((arr < 200).sum()) > 100, "Synthetic full-SVG-command test rendered blank!"

        mp4_path = smoke_dir / "smoke-walk.mp4"
        mp4_stats = stream_walk_to_mp4(dummy_walk, vectors, mp4_path, workers=2, batch_size=10)
        mp4_chk = verify_mp4(mp4_path, expected_frames=len(dummy_walk))

        gif_path = smoke_dir / "smoke-walk.gif"
        gif_stats = stream_walk_to_gif(dummy_walk, vectors, gif_path, size=480, fps=14)
        gif_chk = verify_gif(gif_path, expected_size=480, expected_frames=len(dummy_walk))

        cc_gif_path = smoke_dir / "smoke-cross.gif"
        cc_gif_stats = render_cross_corpus_gif(dummy_matches, vectors, meta, cc_gif_path, top_n=4, size=480)
        cc_gif_chk = verify_gif(cc_gif_path, expected_size=480, expected_frames=4)

        cc_sheet_path = smoke_dir / "smoke-cross-sheet.png"
        cc_sheet_stats = render_cross_corpus_sheet(dummy_matches, vectors, meta, cc_sheet_path, top_n=4)

        strip_path = smoke_dir / "smoke-strip.png"
        strip_stats = render_walk_preview_strip(
            {"entire_corpus": {"ids": dummy_walk, "mean_step_sim_after": 0.912}},
            vectors,
            strip_path,
            samples_per_walk=8,
        )

        print(
            json.dumps(
                {
                    "smoke_test": "PASS",
                    "free_gb": round(free_disk_gb(), 2),
                    "mp4": {**mp4_stats, **mp4_chk},
                    "gif": {**gif_stats, **gif_chk},
                    "cross_gif": {**cc_gif_stats, **cc_gif_chk},
                    "cross_sheet": cc_sheet_stats,
                    "strip": strip_stats,
                },
                indent=2,
            )
        )
    finally:
        shutil.rmtree(smoke_dir, ignore_errors=True)


def run_production(
    walks_path: Path,
    matches_path: Path,
    media_dir: Path,
    vectors: dict[str, tuple[str, str]],
    meta: dict[str, dict[str, Any]],
    workers: int,
) -> None:
    walks = _normalize_walks(json.loads(walks_path.read_text(encoding="utf-8")))
    matches = _normalize_matches(json.loads(matches_path.read_text(encoding="utf-8")))
    media_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {"mp4": [], "gif": [], "sheets": [], "free_gb_start": round(free_disk_gb(), 2)}

    for key, filename in WALK_MP4_SPECS:
        if key not in walks:
            raise KeyError(f"Missing walk {key!r} in {walks_path}")
        ids = [vid for vid in walks[key]["ids"] if vid in vectors]
        out_mp4 = media_dir / filename
        stats = stream_walk_to_mp4(ids, vectors, out_mp4, size=1080, fps=25, workers=workers)
        chk = verify_mp4(out_mp4, expected_frames=len(ids), expected_size=1080, expected_fps=25)
        report["mp4"].append({**stats, **chk})
        print(f"MP4 OK: {filename} ({len(ids)} frames, {stats['size_mb']} MB, free={stats['free_gb_after']} GB)")

    for key, filename in WALK_GIF_SPECS:
        if key not in walks:
            raise KeyError(f"Missing walk {key!r} in {walks_path}")
        entry = walks[key]
        ids = [vid for vid in entry["ids"] if vid in vectors]
        if key != "entire_corpus_highlight":
            ids = select_gif_slice(ids, entry.get("step_sims"), target_max=420)
        out_gif = media_dir / filename
        stats = stream_walk_to_gif(ids, vectors, out_gif, size=480, fps=14)
        chk = verify_gif(out_gif, expected_size=480, expected_frames=len(ids))
        report["gif"].append({**stats, **chk})
        print(f"GIF OK: {filename} ({len(ids)} frames, {stats['size_mb']} MB, free={stats['free_gb_after']} GB)")

    cc_gif = media_dir / "cross-corpus-matches-v4.gif"
    cc_stats = render_cross_corpus_gif(matches, vectors, meta, cc_gif, top_n=40, size=480, hold_fps=0.8)
    cc_chk = verify_gif(cc_gif, expected_size=480, expected_frames=min(40, len(matches)))
    report["gif"].append({**cc_stats, **cc_chk})
    print(f"GIF OK: {cc_gif.name} ({cc_chk['n_frames']} frames, {cc_stats['size_mb']} MB)")

    cc_sheet = media_dir / "cross-corpus-matches-sheet.png"
    report["sheets"].append(render_cross_corpus_sheet(matches, vectors, meta, cc_sheet, top_n=36))
    strip_sheet = media_dir / "walk-preview-strip.png"
    report["sheets"].append(render_walk_preview_strip(walks, vectors, strip_sheet, samples_per_walk=16))

    report["free_gb_end"] = round(free_disk_gb(), 2)
    (media_dir / "render_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render v4 similarity walk media.")
    parser.add_argument("--smoke-test", action="store_true", help="Run 20-frame dummy smoke test.")
    parser.add_argument("--walks", type=Path, default=DEFAULT_WALKS_PATH)
    parser.add_argument("--matches", type=Path, default=DEFAULT_MATCHES_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_MEDIA_DIR)
    parser.add_argument("--workers", type=int, default=max(1, min(6, (os.cpu_count() or 4) - 1)))
    args = parser.parse_args()

    vectors, meta = load_vector_corpus(VECTOR_DATA_DIR)
    print(f"Loaded {len(vectors)} vectors from {VECTOR_DATA_DIR}; free disk: {free_disk_gb():.2f} GB")

    if args.smoke_test:
        run_smoke_test(vectors, meta, args.out_dir)
    else:
        run_production(args.walks, args.matches, args.out_dir, vectors, meta, workers=args.workers)


if __name__ == "__main__":
    main()
