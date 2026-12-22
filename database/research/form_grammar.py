import html
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from research.visual_morphology import raster

ROOT = Path.cwd()
DATA = ROOT / 'research/results/form-grammar-20261202.json'
PUBLIC = ROOT.parent / 'website/public'

def dates(r):
    a,b = r.get('from'),r.get('to')
    if a is None or b is None:
        return 'Undated'
    if a<0 and b<0:
        return f'{abs(a)}–{abs(b)} BCE'
    return f'{a} to {b} (assigned)'

def main():
    data=json.loads(DATA.read_bytes())
    a=json.loads((ROOT.parent/'website/atlas/figures.json').read_bytes())
    col=a['fields'].index('id')
    rows=data['groups']+data['comparisons']
    wanted={r['id'] for g in rows for r in g['items']}
    paths={}
    for i in range((len(a['rows'])+999)//1000):
        chunk=a['rows'][i*1000:(i+1)*1000]
        if not any(r[col] in wanted for r in chunk):
            continue
        thumbs=json.loads((ROOT.parent/f'website/atlas/thumbs-{i}.json').read_bytes())
        assert len(chunk)==len(thumbs)
        paths.update({r[col]:p for r,p in zip(chunk,thumbs) if r[col] in wanted})
    assert set(paths)==wanted and all(paths.values())
    esc=html.escape
    style='html{color-scheme:light dark}body{margin:0;background:light-dark(#f9f8f5,#101010);color:light-dark(#16191b,#eee);font:14px system-ui,sans-serif}main{max-width:1400px;margin:auto;padding:28px}header{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}h1{font-size:30px;font-weight:400;letter-spacing:-.04em;margin:0}a{color:inherit;text-decoration:none}nav a{border-bottom:1px solid light-dark(#666,#777)}h2{font-size:15px;font-weight:400;color:light-dark(#444442,#bbb);margin:0 0 14px}section{border-top:1px solid light-dark(#c8c8c7,#383838);margin:24px 0;padding-top:16px}.grid{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:10px}.glyph{min-width:0;margin:0}.glyph svg{display:block;width:100%;aspect-ratio:1;max-height:150px}.glyph a{display:block}.glyph a:hover{background:light-dark(#e8e7e2,#222)}.glyph figcaption{font-size:11px;color:light-dark(#535351,#aaa);line-height:1.35;overflow-wrap:anywhere}small{color:light-dark(#575654,#999);font-size:11px}.note{max-width:780px;color:light-dark(#535351,#aaa);line-height:1.5}.study .grid{grid-template-columns:repeat(5,minmax(0,1fr));max-width:950px}@media(max-width:700px){main{padding:16px}.grid,.study .grid{grid-template-columns:repeat(4,minmax(0,1fr))}.glyph figcaption{font-size:10px}}'
    page=['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Petroglyf | Form grammar</title><style>'+style+'</style></head><body><main><header><h1>Form grammar</h1><nav><a href="/morphology.html">50 forms</a> · <a href="/form-grammar.svg">Vector plate</a> · <a href="/form-grammar.png">Image</a></nav></header><p class="note">81 selected forms / 11 structural families. Existing tracings; scale normalized, orientation retained. Not a chronological sequence. Select a form for its archival source.</p>']
    for i,g in enumerate(rows):
        page.append('<section class="'+('study' if i>=len(data['groups']) else 'family')+'"><h2>'+esc(g['title'])+'</h2><div class="grid">')
        for r in g['items']:
            path=esc(paths[r['id']],quote=True)
            svg=f'<svg viewBox="0 0 100 100" role="img" aria-label="{esc(r.get("class_label") or "Motif",quote=True)}"><path fill="currentColor" fill-rule="evenodd" d="{path}"/></svg>'
            name=esc(str(r.get('site') or 'Unresolved site'))
            caption=esc(dates(r))
            if 'iou' in r:
                caption+=f' · IoU {r["iou"]:.2f}'
            url=r.get('url') or ''
            assert not url or url.startswith(('https://','http://'))
            page.append('<figure class="glyph">'+(f'<a href="{esc(url,quote=True)}" target="_blank" rel="noopener noreferrer" title="{name}">{svg}</a>' if url else svg)+f'<figcaption>{name}<br><small>{caption}</small></figcaption></figure>')
        page.append('</div>')
        if 'note' in g:page.append('<p class="note">'+esc(g['note'])+'</p>')
        page.append('</section>')
    s=data['screening']
    page.append(f'<footer class="note">Exploratory comparison of {s["rasterized"]:,} available retained atlas records ({s["quality_screened"]:,} passed the geometric screen). {s["not_in_atlas"]:,} catalogue records had no corresponding atlas thumbnail in this snapshot. Comparison uses normalized silhouette intersection over union and distinct recorded sites/source hashes. The negative control demonstrates that silhouette overlap alone does not establish structural equivalence. Date ranges are assigned catalogue intervals, not necessarily independently dated carvings. These selected vector records are provisional; they are not a count of unique authenticated carvings.</footer></main></body></html>')
    page=''.join(page)
    (PUBLIC/'form-grammar.html').write_text(page,encoding='utf8')

    w=1320; pitch=142; h=50+len(data['groups'])*pitch+20
    poster=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="#101010"/><text x="24" y="30" font-family="Arial,sans-serif" font-size="22" fill="#eee">FORM GRAMMAR</text>']
    im=Image.new('RGB',(w,h),'#101010')
    draw=ImageDraw.Draw(im)
    font=ImageFont.truetype('arial.ttf',15)
    title=ImageFont.truetype('arial.ttf',22)
    draw.text((24,9),'FORM GRAMMAR',font=title,fill='#eeeeee')
    for j,g in enumerate(data['groups']):
        y=50+j*pitch
        draw.text((24,y),g['title'],font=font,fill='#b8b8b8')
        poster.append(f'<text x="24" y="{y+15}" font-family="Arial,sans-serif" font-size="15" fill="#b8b8b8">{esc(g["title"])}</text>')
        for i,r in enumerate(g['items']):
            x=24+i*159
            path=esc(paths[r['id']],quote=True)
            poster.append(f'<svg x="{x}" y="{y+24}" width="150" height="111" viewBox="0 0 100 100"><path fill="currentColor" fill-rule="evenodd" d="{path}"/></svg>')
            mask=Image.fromarray(raster(paths[r['id']],256)).resize((111,111),Image.Resampling.LANCZOS)
            im.paste('#f5f5f5',(x+19,y+24,x+130,y+135),mask)
    poster.append('</svg>')
    (PUBLIC/'form-grammar.svg').write_text(''.join(poster),encoding='utf8')
    im.save(PUBLIC/'form-grammar.png')
    assert page.count('<figure class="glyph">')==sum(len(g['items']) for g in rows)
    assert ''.join(poster).count('<path ')==data['counts']['forms']==81
    print('Verified',data['counts'],len(wanted),'distinct displayed IDs',len(page),'HTML characters')
    print([(p.name,p.stat().st_size) for p in (PUBLIC/'form-grammar.html',PUBLIC/'form-grammar.svg',PUBLIC/'form-grammar.png')])

if __name__=='__main__':
    main()
