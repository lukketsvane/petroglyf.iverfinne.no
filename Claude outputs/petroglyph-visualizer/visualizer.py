import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
D = json.loads((HERE / 'data.json').read_text(encoding='utf-8'))
W, H, FPS = D['width'], D['height'], D['fps']
ORDER = ['symbol', 'animal', 'vessel', 'human']
GR = [D['groups'][k] for k in ORDER]
LIT = np.array(D['lit'])
CUT = np.array(D['cuts'])
T = W // 8
S = 2 * T * 327 / 384 / 92
COLS = [(0, 3 - c) if c < 4 else (1, c - 4) for c in range(8)]


def polys(path):
    out = []
    for sub in path.split('M')[1:]:
        v = np.array(re.sub('[LZ,]', ' ', sub).split(), float)
        if len(v) >= 6 and len(v) % 2 == 0:
            out.append(v.reshape(-1, 2))
    return out


def tile(path):
    m = np.zeros((2 * T, 2 * T), np.uint8)
    cv2.fillPoly(m, [np.rint(((p - 50) * S + T - 0.5) * 16).astype(np.int32) for p in polys(path)], 255, cv2.LINE_8, shift=4)
    return cv2.resize(m, (T, T), interpolation=cv2.INTER_AREA)


def main():
    ff = shutil.which('ffmpeg') or next(iter(glob.glob(os.path.expandvars(
        r'%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\bin\ffmpeg.exe'), recursive=True)), None)
    if not ff:
        sys.exit('ffmpeg not found')
    out = HERE / D['output']
    p = subprocess.Popen([ff, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-i', str(HERE / D['audio']), '-c:v', 'libx264', *D['x264'], '-pix_fmt', 'yuv420p',
                          '-c:a', 'aac', '-b:a', '320k', '-shortest', '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    cache = {}
    pos = np.zeros(8, int)
    bottom = (H + 4 * T) // 2
    for i in range(len(LIT)):
        img = np.zeros((H, W), np.uint8)
        for c, (ch, b) in enumerate(COLS):
            pos[c] += CUT[i, ch, b]
            g = GR[b]
            for r in range(LIT[i, ch, b]):
                k = (pos[c] + (2 * r + ch) * len(g) // 8) % len(g)
                if (b, k) not in cache:
                    cache[b, k] = tile(g[k])
                img[bottom - (r + 1) * T:bottom - r * T, c * T:(c + 1) * T] = cache[b, k]
        p.stdin.write(img.tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit('ffmpeg failed')
    print('done', out, f'{out.stat().st_size / 2**20:.0f} MiB')


if __name__ == '__main__':
    main()
