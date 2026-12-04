# Methods: 23-sirkelen.pdf
# 1. Dei grå formene er rekna, ikkje teikna: kvar er ei mengd punkt i planet bygd av skiver, band og halvplan med sum (union), differanse og produkt (snitt), og med dreiing og flytting; mengda er evaluert på eit rutenett på 1001 x 1001 og omrisset er henta ut som polygon.
# 2. a: same to operasjonar (+ kross, - indre skive) i begge rekkjefylgjer. c: skive, ring, fire ringar i kvarandre, produkt med det nedre halvplanet, så anten sum med ein stamme eller sum med den ytre ringen og ein stamme. d: dei andre formene i familien.
# 3. Dei svarte figurane er omriss frå atlaset (kalkeringar, ikkje utelatne), valde med auga som døme på same struktur; staden står under.
# 4. b: runde hjul i atlaset (ytre omriss med rundleik minst 0,8 og sideforhold høgst 1,25) etter talet på rom ordna kring eit midtpunkt (hol som er minst 1 % av flata, med tyngdepunkt 0,15 til 0,85 av radien ut og samla kring midten), berre kalkeringar som ikkje er utelatne; svart er 1, 2, 4 og 8.
import numpy as np, cv2
GN = 1001; GL = 1.75; _xs = np.linspace(-GL, GL, GN); GX, GY = np.meshgrid(_xs, -_xs); GSTEP = 2 * GL / (GN - 1)
def rot(f, ang):
    c, s = np.cos(np.radians(ang)), np.sin(np.radians(ang))
    return lambda X, Y: f(c * X + s * Y, -s * X + c * Y)
def flytt(f, dx, dy): return lambda X, Y: f(X - dx, Y - dy)
def skive(r, cx=0.0, cy=0.0): return lambda X, Y: (X - cx) ** 2 + (Y - cy) ** 2 <= r * r
def band(r_ut, r_inn, cx=0.0, cy=0.0): return lambda X, Y: ((X - cx) ** 2 + (Y - cy) ** 2 <= r_ut ** 2) & ((X - cx) ** 2 + (Y - cy) ** 2 > r_inn ** 2)
def boks(x0, y0, x1, y1): return lambda X, Y: (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
def SUM(*fs): return lambda X, Y: np.logical_or.reduce([f(X, Y) for f in fs])
def DIFF(a, b): return lambda X, Y: a(X, Y) & ~b(X, Y)
def PROD(a, b): return lambda X, Y: a(X, Y) & b(X, Y)
def tom(): return lambda X, Y: np.zeros_like(X, bool)
def ringar_av(f):
    M = f(GX, GY).astype(np.uint8); cs, _ = cv2.findContours(M, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE); out = []
    for c in cs:
        c = cv2.approxPolyDP(c, 0.8, True).reshape(-1, 2).astype(float)
        if len(c) >= 3: out.append(np.c_[-GL + c[:, 0] * GSTEP, GL - c[:, 1] * GSTEP])
    return out
W = 0.17
S0 = skive(1.0); INNE = skive(1.0 - W); RING = DIFF(S0, INNE)
KROSS = PROD(SUM(boks(-1, -0.075, 1, 0.075), boks(-0.075, -1, 0.075, 1)), S0)
def spiral(s, n, w):
    fs = []
    for k in range(1, n + 1):
        c = (0.0, 0.0) if k % 2 else (s, 0.0); hp = boks(-9, 0, 9, 9) if k % 2 else boks(-9, -9, 9, 0)
        fs.append(PROD(band(k * s + w / 2, k * s - w / 2, *c), hp))
    return SUM(*fs)
F = {}
F['skive'] = S0
F['ring'] = RING
F['prikk'] = SUM(RING, skive(0.24))
F['kvarandre'] = SUM(RING, band(0.64, 0.47), band(0.30, 0.13))
F['kross'] = SUM(RING, KROSS)
F['atte'] = SUM(RING, PROD(SUM(KROSS, rot(KROSS, 45)), S0))
F['sol'] = SUM(RING, *[rot(boks(1.1, -0.065, 1.55, 0.065), 30 * k) for k in range(12)])
F['spiral'] = flytt(spiral(0.25, 4, 0.13), -0.25, 0.12)
_s = 0.19; _a = 1.2 * _s; _D = 3 * _s + _a; ARM = SUM(flytt(spiral(_s, 3, 0.085), _D, 0), boks(0, -0.0425, _a + 0.02, 0.0425))
F['triskele'] = SUM(*[rot(ARM, 120 * k) for k in range(3)])
KONS4 = SUM(band(1.0, 0.86), band(0.74, 0.60), band(0.48, 0.34), band(0.22, 0.08))
STAMME = boks(-0.07, -1.3, 0.07, 0.0); NEDRE = boks(-9, -9, 9, 0.0)
KJEDE = [S0, RING, KONS4, PROD(KONS4, NEDRE), SUM(PROD(KONS4, NEDRE), STAMME)]
A1 = [S0, SUM(S0, KROSS), DIFF(SUM(S0, KROSS), INNE)]
A2 = [S0, RING, SUM(RING, KROSS)]
GR = '0.58'
def teikn_alg(ax, f, x, y, k, s=1.0, fc=GR):
    R = ringar_av(f)
    if s is None: s = np.abs(np.vstack(R)).max()
    put_rings(ax, [p / s for p in R], x, y, k, fc=fc)
def teikn_atlas(ax, i, x, y, k):
    P = [np.c_[p[:, 0], 100 - p[:, 1]] for p in contours(T[int(i)])]; A_ = np.vstack(P); c = (A_.max(0) + A_.min(0)) / 2; s = np.abs(A_ - c).max()
    put_rings(ax, [(p - c) / s for p in P], x, y, k, fc='k')
def pil(ax, x0, x1, y, txt, dy=0.07, fs=8):
    ax.annotate('', xy=(x1, y), xytext=(x0, y), arrowprops=dict(arrowstyle='-|>', lw=0.6, color='k', mutation_scale=6, shrinkA=0, shrinkB=0))
    ax.text((x0 + x1) / 2, y + dy, txt, ha='center', va='bottom', fontsize=fs, linespacing=0.95)
def teikn_fig23(EKS, HJUL, H=5.3):
    fig = plt.figure(figsize=(TW, H)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, TW); ax.set_ylim(0, H); ax.set_aspect('equal'); ax.axis('off')
    # a: rekkjefylgja
    ax.text(0, H - 0.08, 'a', fontsize=10, fontweight='bold', va='top'); k = 0.22; xs_ = [0.30, 1.38, 2.46]
    for y_, seq, ops in [(H - 0.52, A1, ['+ kross', '− indre\nskive']), (H - 1.24, A2, ['− indre\nskive', '+ kross'])]:
        for x_, f in zip(xs_, seq): teikn_alg(ax, f, x_, y_, k)
        for j, o in enumerate(ops): pil(ax, xs_[j] + 0.27, xs_[j + 1] - 0.27, y_, o)
    # b: hjula i atlaset
    ax.text(2.82, H - 0.08, 'b', fontsize=10, fontweight='bold', va='top')
    bx = fig.add_axes([3.25 / TW, (H - 1.52) / H, 2.25 / TW, 1.22 / H]); keys = [1, 2, 3, 4, 5, 6, 7, 8, 9, 19]; v = [HJUL.get(q, 0) for q in keys]
    bx.bar(range(len(keys)), v, color=['k' if q in (1, 2, 4, 8) else '0.6' for q in keys], width=0.7)
    for j, q in enumerate(v): bx.text(j, q + 3, str(q), ha='center', va='bottom', fontsize=7.5)
    bx.set_xticks(range(len(keys))); bx.set_xticklabels([str(q) for q in keys], fontsize=8); bx.set_yticks([0, 50, 100, 150]); bx.tick_params(labelsize=8)
    bx.set_xlabel('rom kring midten', fontsize=8.5, labelpad=2); bx.set_ylabel('hjul', fontsize=8.5, labelpad=2); bx.set_ylim(0, 170); bx.spines[['top', 'right']].set_visible(False)
    # c: frå skiva til Borg
    yc = H - 2.55; ax.text(0, yc + 0.62, 'c', fontsize=10, fontweight='bold', va='top'); k = 0.21; X = [0.28, 1.12, 1.96, 2.80]
    for x_, f in zip(X, KJEDE[:4]): teikn_alg(ax, f, x_, yc, k)
    for j, o in enumerate(['− indre\nskive', '+ ringar\ninne', '· halvplan']): pil(ax, X[j] + 0.26, X[j + 1] - 0.26, yc, o)
    HALV = PROD(KONS4, NEDRE); V1 = SUM(HALV, STAMME); V2 = SUM(HALV, band(1.0, 0.86), STAMME)
    for dy_, f, o, ei in [(0.38, V1, '+ stamme', EKS['lysestake']), (-0.38, V2, '+ ytre ring\n+ stamme', EKS['lysestake_ring'])]:
        ax.annotate('', xy=(3.36, yc + dy_), xytext=(3.06, yc), arrowprops=dict(arrowstyle='-|>', lw=0.6, color='k', mutation_scale=6, shrinkA=0, shrinkB=0))
        teikn_alg(ax, f, 3.62, yc + dy_, k); ax.text(3.90, yc + dy_ + 0.02, o, fontsize=8, va='center', ha='left', linespacing=0.95)
        teikn_atlas(ax, ei, 5.22, yc + dy_, 0.27)
    ax.text(5.22, yc - 0.72, 'Borg 176:1', fontsize=7.5, ha='center', va='top')
    # d: familien
    yd = H - 3.68; ax.text(0, yd + 0.30, 'd', fontsize=10, fontweight='bold', va='top'); k = 0.235
    namn = ['skive', 'ring', 'ring med\nprikk', 'ringar i\nkvarandre', 'kross', 'åtte eiker', 'sol', 'spiral', 'triskele']
    nok = ['skive', 'ring', 'prikk', 'kvarandre', 'kross', 'atte', 'sol', 'spiral', 'triskele']
    stad = ['Störreberg\nBro 7:1', 'Askekärr\nSvenneby 19:1', 'Björke\nSkee 602:2', 'Bräcke\nBrastad 141:2', 'Kiviksgraven\nS. Mellby 42:1', 'Backa\nBrastad 18:1', 'Fossum\nTanum 255:1', 'Rished\nAskum 68:2', 'Aspeberget\nTanum 18:1']
    for j, (nm, kk_, st) in enumerate(zip(namn, nok, stad)):
        x_ = 0.31 + j * 0.615; ax.text(x_, yd + 0.05, nm, ha='center', va='bottom', fontsize=8.5, linespacing=0.95)
        teikn_alg(ax, F[kk_], x_, yd - 0.30, k * (1.12 if kk_ == 'triskele' else 1.0), s=None); teikn_atlas(ax, EKS[kk_], x_, yd - 0.92, k); ax.text(x_, yd - 1.22, st, ha='center', va='top', fontsize=7, linespacing=0.95)
    return fig
