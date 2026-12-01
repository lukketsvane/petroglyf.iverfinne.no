import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import cairosvg
import numpy as np
from PIL import Image

ROOT=Path(r'C:\Users\Iver\Documents\GitHub\petroglyf.iverfinne.no')
FOLDER=ROOT/'data/nordic-scenes/ausevik-numbered-001'
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
src=FOLDER/'figma-composition.svg'
meta=json.loads((FOLDER/'scene.json').read_text(encoding='utf8'))
elements=json.loads((FOLDER/'elements.json').read_text(encoding='utf8'))
want={e['element_id']:e for e in elements}
assert len(want)==51
tree=ET.parse(src).getroot()
assert tree.get('viewBox')=='0 0 2226 884'
parent={c:p for p in tree.iter() for c in p}
paths=list(tree.iter('{'+NS+'}path'))
assert len(paths)==len(want)
assert {p.get('id') for p in paths}==set(want)
for p in paths:
    assert p.get('fill-rule')=='evenodd'
    assert p.get('d')
    q=p
    while q is not None:
        assert not q.get('transform'),(p.get('id'),q.get('id'),q.get('transform'))
        q=parent.get(q)
    assert p.get('fill').lower()==('#969696' if want[p.get('id')]['status']=='unresolved_stroke' else '#755337' if want[p.get('id')]['touching_group'] else '#161616')
def export(name,selected):
    root=ET.Element('{'+NS+'}svg',{'width':'2226','height':'884','viewBox':'0 0 2226 884'})
    for p in selected:
        ET.SubElement(root,'{'+NS+'}path',{k:p.get(k) for k in ('id','d','fill','fill-rule')})
    b=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    (FOLDER/name).write_bytes(b)
    return b
def mask(b):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(bytestring=b))).convert('RGBA'))[:,:,3]>=128
def iou(a,b):
    union = np.count_nonzero(a|b)
    return float(np.count_nonzero(a&b)/union) if union else 1.0
def original(e):
    r=ET.Element('{'+NS+'}svg',{'width':'2226','height':'884','viewBox':'0 0 2226 884'})
    ET.SubElement(r,'{'+NS+'}path',{'d':e['path_d'],'fill':'#161616','fill-rule':'evenodd'})
    return ET.tostring(r)
full=export('figma-clean-composition.svg',paths)
candidate=export('figma-clean-candidate.svg',[p for p in paths if want[p.get('id')]['status']=='candidate_element'])
scores={}
for p in paths:
    e=want[p.get('id')]
    r=ET.Element('{'+NS+'}svg',{'width':'2226','height':'884','viewBox':'0 0 2226 884'})
    ET.SubElement(r,'{'+NS+'}path',{'d':p.get('d'),'fill':'#161616','fill-rule':'evenodd'})
    score=iou(mask(ET.tostring(r)),mask(original(e)))
    scores[p.get('id')]=score
    assert score>=.99999,(p.get('id'),score)
full_local=mask((FOLDER/'scene.svg').read_bytes())
candidate_local=mask((FOLDER/'candidate.svg').read_bytes())
full_score=iou(mask(full),full_local)
candidate_score=iou(mask(candidate),candidate_local)
assert min(full_score,candidate_score)>=.99999,(full_score,candidate_score)
report={'source_sha256':meta['source_sha256'],'figma_board_id':'9:110','figma_revision_id':'19:273','figma_composition_id':'19:277','native_frame':[2226,884],'candidate_regions':17,'unresolved_regions':34,'touching_groups':3,'source_labels':meta['source_numbers'],'raw_figma_export_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'clean_composition_sha256':hashlib.sha256(full).hexdigest(),'clean_candidate_sha256':hashlib.sha256(candidate).hexdigest(),'full_raster_iou':full_score,'candidate_raster_iou':candidate_score,'min_vector_raster_iou':min(scores.values()),'vector_scores':scores,'status':'verified_geometry_candidate_not_archaeological_approval'}
(FOLDER/'figma-export-check.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print(json.dumps({k:v for k,v in report.items() if k!='vector_scores'},indent=2))
