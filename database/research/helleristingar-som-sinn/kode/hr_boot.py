
import os, pathlib, json, collections, time
import numpy as np
CACHE = pathlib.Path(os.environ['CS_WORKDIR']) / '.cache'
if 'rows' not in globals():
    exec((CACHE / 'hr_setup.py').read_text())
if '_BOOT2' not in globals():
    C = collections.Counter
    S = np.load(CACHE / 'sets.npz'); G = np.load(CACHE / 'geom.npz'); A = np.load(CACHE / 'aligned.npz')
    SHIP, HUMAN = S['SHIP'], S['HUMAN']; N = len(rows)
    ctry = np.array([_d['countries'][r[ix['country']]] for r in rows], dtype=object)
    nS = len(SCENES); sc_site = np.array([s['site'] for s in SCENES], dtype=object); sc_ctry = np.array([s['country'] for s in SCENES], dtype=object)
    sc_ids = [np.array([int(m[0]) for m in s['members']], int) for s in SCENES]
    sc_med = np.array([(C(med[i]).most_common(1)[0][0] if len(i) else '') for i in sc_ids], dtype=object)
    RES = pathlib.Path('/home/claude/results'); RNG_SEED = 20261203
    _BOOT2 = True
for _f in sorted(CACHE.glob('r2_*.npz')):
    if _f.stem.upper() not in globals(): globals()[_f.stem.upper()] = dict(np.load(_f, allow_pickle=True))
