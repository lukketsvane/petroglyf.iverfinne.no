import os, pathlib, json, pickle, datetime, struct, ast, collections
import numpy as np
CACHE = pathlib.Path(os.environ['CS_WORKDIR']) / '.cache'
if '_HSS2' not in globals():
    exec((CACHE / 'hr_boot.py').read_text())
    STOY = np.load(CACHE / 'STOY.npy'); keep = keep & ~np.isin(np.arange(len(keep)), STOY)
    import cv2
    from scipy.spatial.distance import pdist, squareform
    from scipy.stats import binomtest
    _head = (pathlib.Path(os.environ['CS_WORKDIR']) / 'rerun_stoy.py').read_text().splitlines(); exec('\n'.join(_head[:13]))

    def read_dbf(path):
        b = pathlib.Path(path).read_bytes(); n, hlen, rlen = struct.unpack('<IHH', b[4:12]); flds = []; o = 32
        while b[o] != 0x0D:
            flds.append((b[o:o + 11].split(b'\0')[0].decode('latin-1'), chr(b[o + 11]), b[o + 16])); o += 32
        out = []
        for r in range(n):
            rec = b[hlen + r * rlen: hlen + (r + 1) * rlen]; p = 1; d = {}
            for nm, t, ln in flds:
                v = rec[p:p + ln].decode('utf-8', 'replace').strip(); p += ln
                d[nm] = (float(v) if v not in ('', '*' * ln) and t in 'NF' else (np.nan if t in 'NF' else v))
            out.append(d)
        return out

    MOY = pathlib.Path('/mnt/user-data/uploads/petroglyf.iverfinne.no/database/.local/pilots/moyano/extracted/data/shp')
    A_att = read_dbf(MOY / 'AspebergetFigures.dbf'); B_att = read_dbf(MOY / 'BohuslanShips.dbf')
    MOYD = pickle.load(open(CACHE / 'r3_moy.pkl', 'rb')); TA, TB, UA, UB = MOYD['TA'], MOYD['TB'], MOYD['UA'], MOYD['UB']
    _zh = np.load(CACHE / 'r3_moy_hi.npz'); HA, HB = _zh['HA'], _zh['HB']
    meta = pickle.load(open(CACHE / 'r3_meta.pkl', 'rb'))

    _fs = (pathlib.Path(os.environ['CS_WORKDIR']) / 'finn_stader.py').read_text()
    for _nd in ast.parse(_fs).body:
        if isinstance(_nd, ast.FunctionDef) and _nd.name == 'rundform': exec(compile(ast.Module([_nd], []), 'finn_stader', 'exec'))
    _z = np.load(CACHE / 'hjul.npz'); W = []
    for _j in np.nonzero(_z['ok_hjul'])[0]:
        _i, _k = int(_z['TRI'][_j]), int(_z['nsek'][_j])
        if keep[_i]:
            _r = rundform(_i)
            if _r is not None and _r[0] <= 1.25 and _r[1] >= 0.8: W.append((_i, _k))
    W = np.array(W); wi = W[:, 0]; wt = np.array([str(k) if k in (1, 4, 8) else 'anna' for k in W[:, 1]])
    wlat = lat[wi].astype(float); wlon = lon[wi].astype(float); wsite = site[wi].astype(str); wland = ctry[wi].astype(str)

    NB = NP_ = 1999

    def silD(H, ud, idx):
        V = np.zeros((len(idx), 32, 32), np.float32)
        for k, i in enumerate(idx):
            a = (H[i][::-1] if ud[i] else H[i]).astype(np.float32); a = a / (a.max() if a.max() > 0 else 1)
            V[k] = cv2.resize(cv2.GaussianBlur(a, (0, 0), 4.0), (32, 32), interpolation=cv2.INTER_AREA)
        Va = V.reshape(len(idx), -1); Va = Va / np.linalg.norm(Va, axis=1, keepdims=True)
        Vf = V[:, :, ::-1].reshape(len(idx), -1); Vf = Vf / np.linalg.norm(Vf, axis=1, keepdims=True)
        D = np.sqrt(np.maximum(0, 2 - 2 * np.maximum(Va @ Va.T, Va @ Vf.T))); D = np.minimum(D, D.T); np.fill_diagonal(D, 0); return D

    def klassetest(D, grp, MASK, BG, hoeg=False, seed=None):
        seed = RNG_SEED if seed is None else seed
        n = len(grp); offd = ~np.eye(n, dtype=bool); up, pinv = np.unique(grp, return_inverse=True); nP = len(up)
        Pm = np.zeros((n, nP)); Pm[np.arange(n), pinv] = 1; BG = BG & offd
        S0 = Pm.T @ (D * BG) @ Pm; N0 = Pm.T @ BG.astype(float) @ Pm; out = {}
        for nm, mk in MASK.items():
            mk = mk & offd; npar = int(mk.sum() // 2); nf = int((mk.any(1)[:, None] * Pm).any(0).sum())
            r = float(D[mk].mean() / D[BG].mean()) if npar else np.nan
            S1 = Pm.T @ (D * mk) @ Pm; N1 = Pm.T @ mk.astype(float) @ Pm; rb = np.random.default_rng(seed + 1); bo = np.full(NB, np.nan)
            for b in range(NB):
                c = np.bincount(rb.integers(0, nP, nP), minlength=nP).astype(float)
                tot = lambda A_: c @ A_ @ c - (c * c * np.diag(A_)).sum() + (c * np.diag(A_)).sum()
                n1, n0 = tot(N1), tot(N0)
                if n1 > 0 and n0 > 0: bo[b] = (tot(S1) / n1) / (tot(S0) / n0)
            rp = np.random.default_rng(seed + 2); cnt = 0
            for _ in range(NP_):
                pi = rp.permutation(n); Dp = D[np.ix_(pi, pi)]; v = Dp[mk].mean() / Dp[BG].mean(); cnt += (v >= r) if hoeg else (v <= r)
            out[nm] = dict(par=npar, felt=nf, R=round(r, 4), ki95=[round(float(np.nanpercentile(bo, 2.5)), 4), round(float(np.nanpercentile(bo, 97.5)), 4)], p=round((1 + cnt) / (1 + NP_), 4))
        return out

    def js(o):
        if isinstance(o, dict): return {k: js(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [js(v) for v in o]
        if isinstance(o, np.floating): return float(o)
        if isinstance(o, np.integer): return int(o)
        return o
    _HSS2 = True
