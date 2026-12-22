import hashlib
import html
import json
import math
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.spatial.distance import cdist

ROOT = Path.cwd()
INDEX = ROOT / 'research/results/visual-morphology-20261202.json'
PUBLIC = ROOT.parent / 'website/public'
GROUPS = ['The body and its transformations', 'From outline to mass',
          'Closed and divided geometries', 'The grammar of vessels', 'Composite and hybrid forms']


def raster(path, size):
    contours = []
    for sub in re.split('M', path)[1:]:
        values = np.fromstring(re.sub('[LZ,]', ' ', sub), sep=' ')
        if len(values) >= 6 and len(values) % 2 == 0:
            contours.append(values.reshape(-1, 2))
    if not contours:
        raise ValueError('No contours')
    mask = np.zeros((size, size), dtype=np.uint8)
    cv2.fillPoly(mask, [np.rint(p * (size-1)/100).astype(np.int32) for p in contours], 255)
    return mask


def optimize(masks):
    vectors = (np.array(masks) > 127).reshape(len(masks), -1)
    d = cdist(vectors, vectors, metric='jaccard')
    d[np.isnan(d)] = 0
    def cost(route):
        return float(d[route, route[1:] + route[:1]].sum())
    best = None
    for start in range(len(masks)):
        route = [start]
        left = set(range(len(masks))) - {start}
        while left:
            nxt = min(left, key=lambda i: (d[route[-1], i], i))
            route.append(nxt)
            left.remove(nxt)
        improved = True
        while improved:
            improved = False
            for i in range(1, len(route)-1):
                for j in range(i+1, len(route)):
                    a,b,c,e = route[i-1],route[i],route[j],route[(j+1)%len(route)]
                    if d[a,c]+d[b,e]+1e-10 < d[a,b]+d[c,e]:
                        route[i:j+1] = reversed(route[i:j+1])
                        improved = True
        if best is None or cost(route) < cost(best):
            best = route
    return best, cost(best), cost(list(range(len(masks))))


def main():
    data = json.loads(INDEX.read_text(encoding='utf-8'))
    selection = data['selection']
    a = json.loads((ROOT.parent/'website/atlas/figures.json').read_text(encoding='utf-8'))
    idcol = a['fields'].index('id')
    wanted = {r['id'] for r in selection}
    paths = {}
    for i in range((len(a['rows'])+999)//1000):
        rows = a['rows'][i*1000:(i+1)*1000]
        if not any(r[idcol] in wanted for r in rows):
            continue
        thumbs = json.loads((ROOT.parent/f'website/atlas/thumbs-{i}.json').read_text(encoding='utf-8'))
        for row,path in zip(rows,thumbs):
            if row[idcol] in wanted:
                paths[row[idcol]] = path
    assert len(selection) == len(wanted) == len(paths) == 50
    assert all(paths[r['id']] and not re.search(r'[a-kN-Yb-km-y]', paths[r['id']]) for r in selection)
    masks = [raster(paths[r['id']],64) for r in selection]
    assert all(m.sum()>0 for m in masks)
    route, optimized, baseline = optimize(masks)
    assert sorted(route) == list(range(50)) and optimized <= baseline + 1e-9
    frames = []
    for i in route:
        m = raster(paths[selection[i]['id']],768)
        m = Image.fromarray(m).resize((384,384),Image.Resampling.LANCZOS)
        frames.append(m.convert('P',palette=Image.Palette.ADAPTIVE,colors=32))
    gif = PUBLIC/'morphology-loop.gif'
    frames[0].save(gif,save_all=True,append_images=frames[1:],duration=180,loop=0,disposal=2,optimize=False)
    with Image.open(gif) as check:
        assert check.n_frames == 50 and check.size == (384,384)
    style = 'html{color-scheme:light dark}body{background:light-dark(#f9f8f5,#101010);color:light-dark(#16191b,#eee);margin:0;font:14px system-ui,sans-serif}main{max-width:1280px;padding:24px;margin:auto}header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}h1{font-size:23px;font-weight:400;letter-spacing:-.03em;margin:0}nav{display:flex;gap:14px}a{color:inherit;text-decoration:none;border-bottom:1px solid light-dark(#555,#999)}section{border-top:1px solid light-dark(#d1d1cf,#333);margin-top:24px;padding-top:13px}h2{font-size:13px;font-weight:400;color:light-dark(#535351,#aaa);margin:0 0 10px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));gap:6px}.glyph{margin:0;aspect-ratio:1;display:grid;place-items:center}.glyph svg{width:100%;height:100%;max-width:170px;max-height:170px;display:block}#loop img{display:block;width:min(100%,480px);margin:20px auto}footer{color:light-dark(#575654,#999);font-size:12px;margin:24px 0}@media(max-width:480px){main{padding:16px}.grid{grid-template-columns:repeat(4,minmax(0,1fr));gap:4px}nav{font-size:12px}}@media(prefers-color-scheme:light){img{filter:invert(1)}}'
    page = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Petroglyf | Morphology</title><style>'+style+'</style></head><body><main><header><h1>50 forms</h1><nav><a href="#loop">Similarity loop</a><a href="morphology-poster.svg">Poster</a></nav></header>']
    poster = ['<svg xmlns="http://www.w3.org/2000/svg" width="1320" height="650" viewBox="0 0 1320 650"><rect width="1320" height="650" fill="#101010"/>']
    short = ['Bodies','Animals','Geometries','Vessels','Composites']
    for j,group in enumerate(GROUPS):
        items = [r for r in selection if r['group'] == group]
        page.append('<section><h2>'+html.escape(group)+'</h2><div class="grid">')
        y = 20+j*128
        poster.append(f'<text x="20" y="{y+14}" fill="#aaa" font-family="Arial,sans-serif" font-size="13">{short[j]}</text>')
        for i,r in enumerate(items):
            p = html.escape(paths[r['id']],quote=True)
            svg = '<path fill="currentColor" fill-rule="evenodd" d="'+p+'"/>'
            page.append('<figure class="glyph"><svg viewBox="0 0 100 100" role="img" aria-label="Selected rock-art form">'+svg+'</svg></figure>')
            poster.append(f'<svg x="{20+i*106}" y="{y+20}" width="100" height="100" viewBox="0 0 100 100">{svg}</svg>')
        page.append('</div></section>')
    poster.append('</svg>')
    page.append('<section id="loop"><h2>Similarity sequence</h2><img src="morphology-loop.gif" alt="Fifty archived forms ordered by shape similarity"></section><footer>Selected traced forms; normalized display scale, original orientation. Similarity and visual grouping do not establish chronology or ancestry.</footer></main></body></html>')
    (PUBLIC/'morphology.html').write_text(''.join(page),encoding='utf-8')
    (PUBLIC/'morphology-poster.svg').write_text(''.join(poster),encoding='utf-8')
    assert ''.join(page).count('<figure class="glyph">') == 50
    assert ''.join(poster).count('<path ') == 50
    data['similarity_loop']={'distance':'Jaccard distance on normalized 64px masks; 50 nearest-neighbor starts, closed 2-opt tours, no rotations or reflections','original_grouped_cost':round(baseline,6),'optimized_cost':round(optimized,6),'frame_duration_ms':180,'order':[selection[i]['id'] for i in route]}
    data['artifacts']={name:hashlib.sha256((PUBLIC/name).read_bytes()).hexdigest() for name in ['morphology.html','morphology-poster.svg','morphology-loop.gif']}
    INDEX.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('VERIFIED',len(selection),'forms',len(frames),'frames','distance',round(baseline,3),'to',round(optimized,3))
    print('bytes',[(p.name,p.stat().st_size) for p in [PUBLIC/'morphology.html',PUBLIC/'morphology-poster.svg',gif]])


if __name__ == '__main__':
    main()
