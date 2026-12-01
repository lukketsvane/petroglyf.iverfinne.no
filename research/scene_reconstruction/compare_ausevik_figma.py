import hashlib, json, io, copy
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image
import cairosvg

BASE = Path(__file__).resolve().parents[5] / 'data'
OUT = BASE / 'nordic-scenes/ausevik-review'
FIGMA = OUT / 'figma-19-279-current.svg'
NUMBERED = BASE / 'nordic-scenes/ausevik-numbered-001/candidate.svg'
DRAFT = OUT / 'pending-figma-revision-003/proposed-composition.svg'
SOURCE = BASE / 'helleristninger-com/raw/97d41c9931ae-image032c.jpg'
PREFIX = 'hs-306072b720f914f35c243af7'
SHA = '306072b720f914f35c243af7a2728184ba64defaa4aa8f65326b4dd0e4092cad'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def paths(root):
    nodes = [n for n in root.iter() if n.tag.endswith('}path') and n.get('id')]
    assert len(nodes) == len({n.get('id') for n in nodes})
    return {n.get('id'):n for n in nodes}

def render(root, keep=None):
    r = copy.deepcopy(root)
    for n in r.iter():
        for child in list(n):
            if child.tag.endswith('}path') and child.get('id') and keep is not None and child.get('id') not in keep:
                n.remove(child)
    rgba = np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=ET.tostring(r)))).convert('RGBA'))
    return (rgba[:,:,3] >= 128) & (rgba[:,:,:3].max(axis=2) < 180)

def metric(a,b):
    return dict(iou=float((a&b).sum()/(a|b).sum()),different=int((a^b).sum()),figma_only=int((a&~b).sum()),comparison_only=int((b&~a).sum()))

def main():
    assert sha(SOURCE) == SHA
    roots = [ET.parse(x).getroot() for x in (FIGMA, NUMBERED, DRAFT)]
    assert all(r.get('viewBox') == '0 0 2226 884' for r in roots)
    f,o,dr = roots
    pf,po,pd = map(paths,roots)
    assert len(pf) == 17 and set(pf) == set(po)
    m,n = render(f),render(o)
    assert 0 < m.sum() < m.size//2
    result = {'source_sha256':SHA,'figma_sha256':sha(FIGMA),'native_viewbox':f.get('viewBox'),'figma_path_count':len(pf),'numbered_001_union':metric(m,n),'numbered_001_individual':{},'revision_003_comparison':{}}
    for k in pf:
        result['numbered_001_individual'][k] = metric(render(f,{k}),render(o,{k}))
    nums = [27,31,32,33,34,36,44,43,40]
    rgb = np.array(Image.open(SOURCE).convert('RGB'))
    out = rgb.copy()
    for num in nums:
        k = PREFIX+'-n'+str(num)
        j = PREFIX+'-motif-'+('002' if num==43 else '003') if num in (43,40) else 'new-'+PREFIX+'-plate-'+str(num)
        a,b = render(f,{k}),render(dr,{j})
        result['revision_003_comparison'][str(num)] = metric(a,b)
        out[a&~b] = [18,120,190]
        out[b&~a] = [205,43,46]
    Image.fromarray(out).save(OUT/'figma-vs-draft-003.png')
    Image.fromarray(np.where(m,0,255).astype(np.uint8)).save(OUT/'figma-current-preview.png')
    (OUT/'figma-19-279-comparison.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'numbered_001_union':result['numbered_001_union'],'min_individual_iou':min(v['iou'] for v in result['numbered_001_individual'].values()),'revision_003_comparison':result['revision_003_comparison']},indent=2))

if __name__ == '__main__':
    main()
