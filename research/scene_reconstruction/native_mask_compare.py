import io
import math
import re
import xml.etree.ElementTree as ET

import cairocffi as cairo
import cairosvg
import numpy as np
from PIL import Image

NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
TOKEN = re.compile(r"[MLHVZ]|" + NUMBER)
SEPARATORS = re.compile(r"[\s,]*")


class UnsupportedPath(ValueError):
    pass


def parse_polyline(d):
    tokens = TOKEN.findall(d)
    if SEPARATORS.fullmatch(TOKEN.sub("", d)) is None:
        raise UnsupportedPath("Only absolute straight-line path commands are supported")
    i = 0
    op = None
    x = y = 0.0
    commands = []
    points = []
    closed = True
    while i < len(tokens):
        if tokens[i] in ("M", "L", "H", "V", "Z"):
            op = tokens[i]
            i += 1
            if closed and op != "M":
                raise UnsupportedPath("Expected move after closed contour")
            if not closed and op == "M":
                raise UnsupportedPath("Expected explicit contour closure")
            if op == "Z":
                commands.append(("Z",))
                closed = True
                op = None
                continue
        if op is None:
            raise UnsupportedPath("Missing command")
        n = 2 if op in ("M", "L") else 1
        if i+n > len(tokens) or any(t in ("M", "L", "H", "V", "Z") for t in tokens[i:i+n]):
            raise UnsupportedPath("Invalid coordinate count")
        values = tuple(map(float, tokens[i:i+n]))
        if not all(math.isfinite(v) and abs(v) < 1e7 for v in values):
            raise UnsupportedPath("Invalid native coordinates")
        i += n
        if op in ("M", "L"):
            x,y = values
        elif op == "H":
            x = values[0]
        else:
            y = values[0]
        commands.append(("M" if op == "M" else "L", x, y))
        points.append((x,y))
        if op == "M":
            closed = False
            op = "L"
    if not commands or commands[0][0] != "M" or commands[-1][0] != "Z":
        raise UnsupportedPath("Expected closed paths")
    return commands, points


def native_box(points, width, height):
    x = max(0, math.floor(min(p[0] for p in points))-2)
    y = max(0, math.floor(min(p[1] for p in points))-2)
    r = min(width, math.ceil(max(p[0] for p in points))+2)
    b = min(height, math.ceil(max(p[1] for p in points))+2)
    if r <= x or b <= y:
        raise UnsupportedPath("Empty visible native bounds")
    return x,y,r-x,b-y


def render_polylines(paths, box):
    x,y,w,h = box
    surface = cairo.ImageSurface(cairo.FORMAT_A8,w,h)
    ctx = cairo.Context(surface)
    ctx.translate(-x,-y)
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    ctx.set_source_rgba(0,0,0,1)
    for commands in paths:
        for command in commands:
            if command[0] == "M":
                ctx.move_to(*command[1:])
            elif command[0] == "L":
                ctx.line_to(*command[1:])
            else:
                ctx.close_path()
        ctx.fill()
    surface.flush()
    return np.frombuffer(surface.get_data(),dtype=np.uint8).reshape(h,surface.get_stride())[:,:w] >= 128


def render_polyline(commands, box):
    return render_polylines([commands], box)


def native_pair(d1,d2,width,height):
    a,ap = parse_polyline(d1)
    b,bp = parse_polyline(d2)
    box = native_box(ap+bp,width,height)
    return box,render_polyline(a,box),render_polyline(b,box)


def metrics(a,b):
    union = int((a|b).sum())
    return {"iou":float((a&b).sum()/union) if union else 1.0,"different_pixels":int((a^b).sum()),"a_pixels":int(a.sum()),"b_pixels":int(b.sum())}


def reference_mask(d, box):
    x,y,w,h = box
    root = ET.Element("svg", {"xmlns":"http://www.w3.org/2000/svg","width":str(w),"height":str(h),"viewBox":f"{x} {y} {w} {h}"})
    ET.SubElement(root,"path",{"d":d,"fill":"#161616","fill-rule":"evenodd"})
    data = cairosvg.svg2png(bytestring=ET.tostring(root))
    with Image.open(io.BytesIO(data)) as im:
        return np.array(im.convert("RGBA"))[:,:,3] >= 128


def compare_native_paths(d1,d2,width,height):
    try:
        _,a,b = native_pair(d1,d2,width,height)
    except UnsupportedPath:
        box = (0,0,width,height)
        a,b = reference_mask(d1,box),reference_mask(d2,box)
    return metrics(a,b)
