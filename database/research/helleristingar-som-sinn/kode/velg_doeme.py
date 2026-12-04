exec(open(os.environ['CS_WORKDIR'] + '/finn_stader.py').read())
kal = keep & (med == 'bw_tracing'); sitel = np.array([str(s).lower() for s in site], dtype=object)
def ved(sub): return [int(i) for i in np.nonzero(kal & np.array([sub.lower() in s for s in sitel]))[0]]
GRP = {}
for sub in ['skälv', 'baksidan', 'fossum', 'björke', 'lerbäck', 'störreberg', 'bardal', 'slänge', 'holländaröd', 'valla']:
    ids = ved(sub); rf = [(i, rundform(i)) for i in ids]; GRP[sub] = [i for i, f in rf if f is not None and f[0] <= 1.6 and f[1] >= 0.35]
    print(sub, len(ids), 'rundaktige', len(GRP[sub]), sorted(set(site[ids]))[:6])
z = np.load(CACHE / 'hjul.npz'); TRI, OKH, NSEK = z['TRI'], z['ok_hjul'], z['nsek']; kk = keep[TRI] & OKH
rng_ = np.random.default_rng(7)
def trekk(mask, n=20): q = TRI[mask]; return [int(i) for i in (rng_.choice(q, min(n, len(q)), replace=False) if len(q) else [])]
KAT = {'ring': trekk(kk & (NSEK == 1), 30), 'kross': trekk(kk & (NSEK == 4), 30), 'atte': trekk(kk & (NSEK == 8), 14), 'seks': trekk(kk & (NSEK == 6), 5), 'to': trekk(kk & (NSEK == 2), 10)}
ids = []; tit = []
for k, v in KAT.items(): ids += v; tit += [k[:4]] * len(v)
ark_titlar(ids, 'dk_hjul.png', tit, ncol=12, px=96)
ids = []; tit = []
for k in ['skälv', 'baksidan', 'fossum', 'björke', 'lerbäck', 'störreberg', 'bardal']: ids += GRP[k][:24]; tit += [k[:5]] * len(GRP[k][:24])
ark_titlar(ids, 'dk_stad.png', tit, ncol=12, px=96)
print('hjul-ark', len(sum(KAT.values(), [])), 'stad-ark', len(ids))
def struktur(i, S=128):
    m = (rast(i, S) > 0).astype(np.uint8); cs, hi = cv2.findContours(m, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    if not cs: return None
    hi = hi[0]; top = [k for k in range(len(cs)) if hi[k][3] < 0]; o = max(top, key=lambda k: cv2.contourArea(cs[k])); A = cv2.contourArea(cs[o])
    if A < 200: return None
    P = cv2.arcLength(cs[o], True); circ = 4 * np.pi * A / P ** 2; (w, h) = cv2.minAreaRect(cs[o])[1]; asp = max(w, h) / max(min(w, h), 1)
    Mo = cv2.moments(cs[o]); c0 = np.array([Mo['m10'] / Mo['m00'], Mo['m01'] / Mo['m00']]); R = np.sqrt(A / np.pi)
    hol = [k for k in range(len(cs)) if hi[k][3] == o and cv2.contourArea(cs[k]) >= 0.03 * A]
    inn = [k for h_ in hol for k in range(len(cs)) if hi[k][3] == h_ and cv2.contourArea(cs[k]) >= 0.004 * A]
    def sent(k):
        M_ = cv2.moments(cs[k]); return np.hypot(M_['m10'] / max(M_['m00'], 1e-9) - c0[0], M_['m01'] / max(M_['m00'], 1e-9) - c0[1]) / R
    innhol = [k for j in inn for k in range(len(cs)) if hi[k][3] == j and cv2.contourArea(cs[k]) >= 0.01 * A]
    ink = (m > 0).sum() / A
    return dict(circ=circ, asp=asp, nhol=len(hol), holA=(cv2.contourArea(cs[hol[0]]) / A if hol else 0), holS=(sent(hol[0]) if hol else 9), ninn=len(inn), innA=(cv2.contourArea(cs[inn[0]]) / A if inn else 0), innS=(sent(inn[0]) if inn else 9), ninnhol=len(innhol), ink=ink)
ST = {}
for i in np.nonzero(kal)[0]:
    f = rundform(int(i), 64)
    if f is None or f[0] > 1.35 or f[1] < 0.55: continue
    s = struktur(int(i))
    if s and s['asp'] <= 1.3 and s['circ'] >= 0.7: ST[int(i)] = s
print('runde', len(ST))
skive = [i for i, s in ST.items() if s['nhol'] == 0 and s['ink'] >= 0.95 and s['circ'] >= 0.82]
prikk = [i for i, s in ST.items() if s['nhol'] == 1 and s['holA'] >= 0.2 and s['holS'] <= 0.2 and s['ninn'] == 1 and s['innA'] <= 0.15 and s['innS'] <= 0.25 and s['ninnhol'] == 0]
kvar = [i for i, s in ST.items() if s['nhol'] == 1 and s['holA'] >= 0.2 and s['holS'] <= 0.2 and s['ninn'] >= 1 and s['innS'] <= 0.25 and s['ninnhol'] >= 1]
spir = [i for i, s in ST.items() if s['nhol'] == 0 and 0.3 <= s['ink'] <= 0.7 and s['circ'] >= 0.75]
print('skive', len(skive), 'prikk', len(prikk), 'kvarandre', len(kvar), 'spiralkand', len(spir))
ids = []; tit = []
for k, v in [('skive', skive), ('prikk', prikk), ('kvar', kvar), ('spir', spir)]:
    v = list(rng_.choice(v, min(30, len(v)), replace=False)) if v else []; ids += [int(x) for x in v]; tit += [k] * len(v)
ark_titlar(ids, 'dk_rund.png', tit, ncol=12, px=96)
