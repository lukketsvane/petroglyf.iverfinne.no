from matplotlib.patches import Rectangle, Polygon
from scipy.spatial.distance import pdist, squareform
exec((CACHE / 'hr_fig_bok.py').read_text()); STOY = np.load(CACHE / 'STOY.npy'); celler = pathlib.Path('/tmp/bok/celler')
s135 = (celler / 'c135.py').read_text(); exec(s135[s135.find('def params'):s135.find('def hi(')])
SAG = np.linspace(-0.10, 0.25, 8); RIS = np.linspace(0.0, 0.5, 8); NI = {(1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2), (2, 3), (2, 4), (2, 5)}
def celle(P): a = np.digitize(P[:, 0], SAG) - 1; b = np.digitize(P[:, 1], RIS) - 1; return a, b, np.array([(x, y) in NI for x, y in zip(a, b)])
def hi_atlas(ids_, flips, S=240):
    H = np.zeros((len(ids_), S, S), np.uint8)
    for n_, (i, fl) in enumerate(zip(ids_, flips)):
        i = int(i); th_ = R2_GEO['theta'][i]; c = np.array([R2_GEO['cx'][i], R2_GEO['cy'][i]]); a = -th_; Rm = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); P_ = [(p - c) @ Rm.T for p in contours(T[i])]
        allp = np.vstack(P_); x0 = allp[:, 0].min(); L_ = max(np.ptp(allp[:, 0]), 1e-9); ym = (allp[:, 1].max() + allp[:, 1].min()) / 2; sgn = -1 if fl else 1
        cv2.fillPoly(H[n_], [np.rint(np.c_[(p[:, 0] - x0) / L_ * (S - 1), (S - 1) / 2 + sgn * (p[:, 1] - ym) / L_ * (S - 1)]).astype(np.int32) for p in P_], 255)
    return H
rb5 = np.random.default_rng(RNG_SEED + 5)
def del_ki(L, m):
    st = site[L['ids'][m]].astype(str); u = np.unique(st); grp = [np.nonzero(st == s_)[0] for s_ in u]; inn = L['inn'][m]
    bo = [inn[np.concatenate([grp[j] for j in rb5.integers(0, len(u), len(u))])].mean() for _ in range(2000)]
    return dict(n=int(m.sum()), stader=int(len(u)), del_i_ni=round(float(inn.mean()), 3), ki95=[round(float(np.percentile(bo, 2.5)), 3), round(float(np.percentile(bo, 97.5)), 3)])
R5 = pickle.load(open(CACHE / 'r5.pkl', 'rb')); Ls = dict(R5['Ls']); Ls['ok'] = Ls['ok'] & ~np.isin(Ls['ids'], STOY)
TAB = R2_TAB; dk = R2_CHI['dyr_sel']; du = R2_CHI['dyr_udflip']; mk = ~TAB['dup'][dk] & ~TAB['direct'][dk] & keep[TAB['id'][dk].astype(int)]
ids_d = TAB['id'][dk[mk]].astype(int); Pd = params(hi_atlas(ids_d, du[mk]), np.zeros(len(ids_d), bool)); okd = np.isfinite(Pd[:, 0]); dd = hav(lat[ids_d], lon[ids_d], 58.70, 11.34); ad, bd, innd = celle(np.nan_to_num(Pd, nan=9))
Ld = dict(P=Pd, ok=okd, ids=ids_d, g=np.where(dd <= 50, 'A', np.where(dd <= 300, 'B', 'C')), a=ad, b=bd, inn=innd)
E5 = {'kalibrering': {'n': int((Ls['ok'] & (Ls['g'] == 'A')).sum()), 'median_kjolboge': round(float(np.median(Ls['P'][Ls['ok'] & (Ls['g'] == 'A'), 0])), 4)}, 'skip': {g: del_ki(Ls, Ls['ok'] & (Ls['g'] == g)) for g in 'ABC'}, 'dyr': {g: del_ki(Ld, Ld['ok'] & (Ld['g'] == g)) for g in 'ABC'}}
far = Ls['ok'] & (Ls['g'] != 'A'); E5['utanfor_fem_mil'] = {'n': int(far.sum()), 'arkiv': dict(C(arch[Ls['ids'][far]])), 'land': dict(C(ctry[Ls['ids'][far]]))}; E5['fjerna_i_utvalet'] = int(np.isin(R5['Ls']['ids'], STOY).sum())
r5p = RES / 'helleristingar-som-sinn-resultat-runde5.json'; J5 = json.loads(r5p.read_text(encoding='utf-8')); J5['etter_stoyreinsing'] = E5; r5p.write_text(json.dumps(J5, ensure_ascii=False, indent=1), encoding='utf-8'); print('R5', json.dumps(E5, ensure_ascii=False))
# Methods: 16-hjornet-i-tre-landskap.pdf
# 1. Skipsliknande kalkeringar frå det breie arkivet utan duplikatark og utan trykte merke, dreidde til vassrett lengdeakse og snudde med kjølen ned; formtala er lesne som for Moyano-skipa.
# 2. Tre avstandsband frå Aspeberget: inntil 50 km, 50 til 300 km, over 300 km. Fjerde rute: firbeinte dyr frå same arkiv, alle avstandar, som kontroll.
# 3. Kvar rute er same rutenett som i formrommet; gråtonen er delen av figurane i bandet som fell i cella, og ramma merkjer dei ni cellene som held Moyano-skipa.
exec((celler / 'c138.py').read_text())
# Methods: 19-skip-langt-unna.pdf, 20-skip-mellom.pdf
# 1. Skipsliknande kalkeringar frå det breie arkivet (runde 5), utan duplikatark, direkte avtrykk og trykte merke, med gyldige formtal.
# 2. 19: alle frå stader meir enn 300 km frå Aspeberget. 20: alle frå stader 50 til 300 km unna.
# 3. Kvar figur er dreidd til vassrett lengdeakse, snudd med kjølen ned etter opp-ned-malane og teikna i same lengd; ordna etter stamnreising, frå låg til høg.
sel8 = np.nonzero(TAB['SL2'] & ~TAB['dup'] & ~TAB['direct'] & np.isfinite(TAB['downx']))[0]; assert (TAB['id'][sel8].astype(int) == Ls['ids']).all()
th8 = R2_GEO['theta'][Ls['ids']]; fl8 = (TAB['downx'][sel8] * (-np.sin(th8)) + TAB['downy'][sel8] * np.cos(th8)) < 0
def atlas_rings(i, fl):
    i = int(i); th_ = R2_GEO['theta'][i]; c = np.array([R2_GEO['cx'][i], R2_GEO['cy'][i]]); a = -th_; Rm = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); P_ = [(p - c) @ Rm.T for p in contours(T[i])]
    allp = np.vstack(P_); x0, x1 = allp[:, 0].min(), allp[:, 0].max(); L_ = max(x1 - x0, 1e-9); ym = (allp[:, 1].max() + allp[:, 1].min()) / 2; sgn = -1 if fl else 1
    return [np.c_[(p[:, 0] - (x0 + x1) / 2) / L_, -sgn * (p[:, 1] - ym) / L_] for p in P_ if len(p) >= 3]
def plansje_skip(grp, navn, ncol=13):
    jj = np.nonzero(Ls['ok'] & (Ls['g'] == grp))[0]; jj = jj[np.argsort(Ls['P'][jj, 1])]; nrow = int(np.ceil(len(jj) / ncol)); fig = plt.figure(figsize=(TW, nrow * 0.47)); ax = fig.add_axes([0, 0, 1, 1]); bare(ax); ax.set_xlim(0, ncol); ax.set_ylim(0, nrow * 1.1); ax.set_aspect('auto')
    for n_, j in enumerate(jj): put_rings(ax, atlas_rings(Ls['ids'][j], bool(fl8[j])), n_ % ncol + 0.5, (nrow - 1 - n_ // ncol) * 1.1 + 0.55, 0.86)
    return lagre(fig, navn, sjekk=False), len(jj), len(set(site[Ls['ids'][jj]]))
print('19', plansje_skip('C', '19-skip-langt-unna'), '20', plansje_skip('B', '20-skip-mellom'))
# breie arkivet i runde 6, utan støy
okb = Ls['ok']; P5 = Ls['P'][okb]; ids5 = Ls['ids'][okb]; m5 = np.median(P5, 0); s5 = 1.4826 * np.median(np.abs(P5 - m5), 0); Z5 = np.clip((P5 - m5) / s5, -4, 4)
us, inv5 = np.unique(site[ids5].astype(str), return_inverse=True); nS5 = len(us); sla = np.array([np.nanmedian(lat[ids5][inv5 == k]) for k in range(nS5)]); slo = np.array([np.nanmedian(lon[ids5][inv5 == k]) for k in range(nS5)])
DSk = hav(sla[:, None], slo[:, None], sla[None, :], slo[None, :]); np.fill_diagonal(DSk, 0.0); n5 = len(Z5); D5 = squareform(pdist(Z5)); Sm = np.zeros((n5, nS5), np.float32); Sm[np.arange(n5), inv5] = 1
SS = Sm.T @ D5.astype(np.float32) @ Sm; cnt5 = np.bincount(inv5, minlength=nS5).astype(float); NN_ = np.outer(cnt5, cnt5); np.fill_diagonal(NN_, cnt5 * (cnt5 - 1)); same_site = np.eye(nS5, dtype=bool)
cl5 = [('same stad', same_site), ('0–1 km', (DSk < 1) & ~same_site), ('1–5 km', (DSk >= 1) & (DSk < 5)), ('5–50 km', (DSk >= 5) & (DSk < 50)), ('50–300 km', (DSk >= 50) & (DSk < 300))]; bg5 = DSk >= 300
def R5f(c, mk_):
    W = np.outer(c, c); np.fill_diagonal(W, c); return ((W * SS)[mk_].sum() / max((W * NN_)[mk_].sum(), 1e-9)) / ((W * SS)[bg5].sum() / max((W * NN_)[bg5].sum(), 1e-9))
rbb = np.random.default_rng(RNG_SEED + 5); BA = {'n': int(n5), 'stader': int(nS5)}
for nm_, mk_ in cl5:
    bs = [R5f(np.bincount(rbb.integers(0, nS5, nS5), minlength=nS5).astype(float), mk_) for _ in range(499)]; BA[nm_] = {'R': round(float(R5f(np.ones(nS5), mk_)), 3), 'ki95': [round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)]}
r6p = RES / 'helleristingar-som-sinn-resultat-runde6.json'; J6 = json.loads(r6p.read_text(encoding='utf-8')); J6['breie_arkivet_etter_stoyreinsing'] = BA; r6p.write_text(json.dumps(J6, ensure_ascii=False, indent=1), encoding='utf-8'); print('R6 breie', json.dumps(BA, ensure_ascii=False))
# runde 7: kontrollen utan støy
M7 = pickle.load(open(CACHE / 'r7.pkl', 'rb')); Mk = pickle.load(open(CACHE / 'r7_merke.pkl', 'rb')); cand7 = Mk['cand']; merkt = set(Mk['streng']) | set(Mk['brei_tillegg']) | {116, 188, 256, 317, 319}
assert not np.isin(cand7[M7['sU']], STOY).any(); rest = [k for k in range(len(cand7)) if k not in merkt and cand7[k] not in set(STOY.tolist())]
P0 = params(hi_atlas(cand7[rest], [False] * len(rest)), np.zeros(len(rest), bool)); P1 = params(hi_atlas(cand7[rest], [True] * len(rest)), np.zeros(len(rest), bool))
i0 = celle(np.nan_to_num(P0, nan=9))[2] & np.isfinite(P0[:, 0]); i1 = celle(np.nan_to_num(P1, nan=9))[2] & np.isfinite(P1[:, 0]); gy = np.isfinite(P0[:, 0]) | np.isfinite(P1[:, 0])
E7 = {'kandidatar': int((~np.isin(cand7, STOY)).sum()), 'umerkte': len(rest), 'gyldige': int(gy.sum()), 'gunstigaste': round(float((i0 | i1)[gy].mean()), 3), 'som_teikna': round(float(i0[np.isfinite(P0[:, 0])].mean()), 3)}
r7p = RES / 'helleristingar-som-sinn-resultat-runde7.json'; J7 = json.loads(r7p.read_text(encoding='utf-8')); J7['kontroll_etter_stoyreinsing'] = E7; r7p.write_text(json.dumps(J7, ensure_ascii=False, indent=1), encoding='utf-8'); print('R7', E7)
