import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import cairosvg
import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parents[5] / 'data'
FOLDER = BASE / 'nordic-scenes/ausevik-review'
SOURCE = BASE / 'helleristninger-com/raw/97d41c9931ae-image032c.jpg'
NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)
TAG = '{' + NS + '}'
VIEWBOX = '0 0 2226 884'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def paths(p):
    root = ET.parse(p).getroot()
    assert root.get('viewBox') == VIEWBOX
    parent = {c: n for n in root.iter() for c in n}
    nodes = list(root.iter(TAG + 'path'))
    assert len(nodes) == len({n.get('id') for n in nodes})
    for n in nodes:
        assert n.get('id') and n.get('d') and n.get('fill-rule') == 'evenodd'
        q = n
        while q is not None:
            assert not q.get('transform')
            q = parent.get(q)
    return {n.get('id'): n for n in nodes}

def flat(nodes):
    root = ET.Element(TAG + 'svg', {'width':'2226','height':'884','viewBox':VIEWBOX})
    for n in nodes:
        ET.SubElement(root, TAG + 'path', {k:n.get(k) for k in ('id','d','fill','fill-rule')})
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)

def mask(data):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data))).convert('RGBA'))[:,:,3] >= 128

def compare(a,b):
    return {'iou':float((a&b).sum()/(a|b).sum()),'different_pixels':int((a^b).sum()),'a_pixels':int(a.sum()),'b_pixels':int(b.sum())}

def main():
    proposal = json.loads((FOLDER/'n33-boundary-proposal-004.json').read_text(encoding='utf8'))
    assert sha(SOURCE) == proposal['source_sha256']
    names = ['figma-19-279-current.svg','figma-19-278-original-unresolved.svg','figma-22-1024-proposal.svg','figma-22-988-unresolved.svg']
    files = [FOLDER/n for n in names]
    c0,u0,c1,u1 = map(paths,files)
    items = proposal['items']
    target = items[0]['id']
    moved = {i['id'] for i in items[1:]}
    assert len(c0)==len(c1)==17 and len(u0)==34 and len(u1)==37
    assert set(c0)==set(c1) and set(u1)==set(u0)|moved and not set(u1)&set(c1)
    unchanged = {k:n for k,n in c0.items() if k!=target}|u0
    new = c1|u1
    for k,n in unchanged.items():
        assert all(n.get(a)==new[k].get(a) for a in ('d','fill','fill-rule')), k
    scores={}
    for item in items:
        p = ET.Element(TAG+'path',{'id':item['id'],'d':item['d'],'fill':item['fill'],'fill-rule':'evenodd'})
        scores[item['id']] = compare(mask(flat([new[item['id']]])),mask(flat([p])))
        assert scores[item['id']]['iou'] >= .99999, item['id']
    original_partition = mask(flat([c0[target]]))
    updated_partition = mask(flat([c1[target],*(u1[k] for k in sorted(moved))]))
    partition = compare(original_partition,updated_partition)
    full = compare(mask(flat([*c0.values(),*u0.values()])),mask(flat([*c1.values(),*u1.values()])))
    assert partition['iou']>=.99999 and full['iou']>=.99999
    output = {'candidate':flat(c1.values()),'unresolved':flat(u1.values()),'composition':flat(new.values())}
    hashes={}
    for k,v in output.items():
        p=FOLDER/('figma-004-clean-'+k+'.svg')
        p.write_bytes(v)
        hashes[k]=sha(p)
    report = {'source_sha256':sha(SOURCE),'native_viewbox':VIEWBOX,'figma_board_id':'9:110','figma_base_revision_id':'19:273','figma_revision_id':'22:983','figma_candidate_id':'22:1024','figma_unresolved_id':'22:988','candidate_regions':17,'unresolved_regions':37,'touching_groups':3,'unchanged_paths':len(unchanged),'partition_comparison':partition,'full_comparison':full,'updated_vector_checks':scores,'raw_export_sha256':{n:sha(p) for n,p in zip(names,files)},'clean_export_sha256':hashes,'source_partition_sha256':sha(FOLDER/'n33-boundary-proposal-004.json'),'status':'verified_geometry_review_proposal_not_archaeological_approval'}
    (FOLDER/'figma-004-validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    main()
