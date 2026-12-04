
import os, re, json, collections, pathlib, time
import numpy as np, cv2
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
ATLAS = pathlib.Path('/home/claude/lukketsvane/petroglyf.iverfinne.no/atlas')
REPO = ATLAS.parent
CACHE = pathlib.Path(os.environ['CS_WORKDIR']) / '.cache'
_d = json.loads((ATLAS / 'figures.json').read_bytes()); ix = {f: i for i, f in enumerate(_d['fields'])}; rows = _d['rows']
T = []
for _s in range((len(rows) + 999) // 1000): T += json.loads((ATLAS / f'thumbs-{_s}.json').read_bytes())
assert len(T) == len(rows)
EX = set(json.loads((ATLAS / 'excluded-figures.json').read_bytes())) | set(json.loads((ATLAS / 'review-figures.json').read_bytes()))
lat = np.array([r[ix['lat']] for r in rows]); lon = np.array([r[ix['lon']] for r in rows])
cls = np.array([_d['motif_classes'][r[ix['motif_class']]] for r in rows]); fam = np.array([_d['families'][r[ix['family']]] for r in rows])
med = np.array([_d['media_types'][r[ix['media_type']]] for r in rows]); arch = np.array([_d['archives'][r[ix['archive']]] for r in rows])
site = np.array([r[ix['site']] for r in rows], dtype=object); fid = np.array([r[ix['id']] for r in rows], dtype=object)
dfrom = np.array([np.nan if r[ix['date_from']] is None else r[ix['date_from']] for r in rows], float)
dto = np.array([np.nan if r[ix['date_to']] is None else r[ix['date_to']] for r in rows], float)
keep = np.array([r[ix['id']] not in EX for r in rows])
SCENES = json.loads((ATLAS / 'scenes.json').read_bytes())['scenes']
MEM = {}                      # trace index -> (scene index, scale, x, y)
for _n, _sc in enumerate(SCENES):
    for _m in _sc['members']: MEM[int(_m[0])] = (_n, float(_m[1]), float(_m[2]), float(_m[3]))
def contours(path):
    cs = []
    for sub in re.split('M', path)[1:]:
        v = np.array(re.sub('[LZ,]', ' ', sub).split(), dtype=np.float64)
        if len(v) >= 6 and len(v) % 2 == 0: cs.append(v.reshape(-1, 2))
    return cs
def rast(i, size=96, ss=1):
    S = size * ss; m = np.zeros((S, S), np.uint8); cs = contours(T[i])
    if cs: cv2.fillPoly(m, [np.rint(p * (S - 1) / 100).astype(np.int32) for p in cs], 255)
    return m if ss == 1 else cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA)
def feats(ids, size=32, blur=1.2):
    X = np.zeros((len(ids), size * size), np.float32)
    for k, i in enumerate(ids):
        m = cv2.GaussianBlur(rast(i, size * 2).astype(np.float32) / 255, (0, 0), blur * 2); X[k] = cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA).ravel()
    return X
def hav(la1, lo1, la2, lo2):
    p = np.pi / 180; a = np.sin((la2 - la1) * p / 2) ** 2 + np.cos(la1 * p) * np.cos(la2 * p) * np.sin((lo2 - lo1) * p / 2) ** 2
    return 2 * 6371.0088 * np.arcsin(np.sqrt(a))
def screened(name):
    """kept black-and-white tracings of one motif class with 3-50 % ink at 64 px"""
    ids = np.where((cls == name) & keep & (med == 'bw_tracing'))[0]; ink = np.array([(rast(i, 64) > 0).mean() for i in ids])
    return ids[(ink > 0.03) & (ink < 0.5)]
HR = True
