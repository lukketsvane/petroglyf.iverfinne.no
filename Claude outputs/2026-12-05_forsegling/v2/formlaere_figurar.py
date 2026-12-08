import json, pathlib
import numpy as np, pandas as pd, matplotlib as mpl, matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle, Ellipse, Arc
from matplotlib.ticker import FuncFormatter, FixedLocator, NullLocator
from matplotlib.lines import Line2D
from PIL import Image
from scipy.stats import gaussian_kde

INK, G1, G2, G3, G4 = '#111111', '#ececec', '#c4c4c4', '#8c8c8c', '#4d4d4d'
W = 7.2
LANG = 'nn'
HER = pathlib.Path(__file__).resolve().parent
IMG1 = None
SKIP = None
PETRO = None
FD = HER.parent / 'tables'
UT = HER.parent / 'figures'
KVIT = dict(fc='white', ec='none', pad=0.6)


def L(nn, en):
    return nn if LANG == 'nn' else en


def tal(v, nd=2):
    s = f'{round(v, nd) + 0.0:.{nd}f}'
    return s.replace('.', ',') if LANG == 'nn' else s


def stil():
    mpl.rcParams.update({
        'font.size': 9, 'axes.titlesize': 9, 'axes.labelsize': 9, 'legend.fontsize': 8,
        'xtick.labelsize': 7, 'ytick.labelsize': 7, 'axes.spines.top': False, 'axes.spines.right': False,
        'xtick.direction': 'out', 'ytick.direction': 'out', 'legend.frameon': False,
        'savefig.dpi': 300, 'savefig.bbox': 'tight', 'pdf.fonttype': 42, 'ps.fonttype': 42,
        'font.family': 'serif', 'font.serif': ['STIXGeneral', 'DejaVu Serif'],
        'font.monospace': ['DejaVu Sans Mono'], 'mathtext.fontset': 'stix',
        'axes.edgecolor': INK, 'axes.labelcolor': INK, 'text.color': INK,
        'xtick.color': INK, 'ytick.color': INK, 'axes.linewidth': 0.6,
        'xtick.major.width': 0.6, 'ytick.major.width': 0.6, 'lines.linewidth': 0.9,
        'hatch.linewidth': 0.45, 'hatch.color': INK})


def rad(fig, items, dy=0.012):
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    inv = fig.transFigure.inverted()
    boks_ = [a.get_tightbbox(r).transformed(inv) for a, _, _ in items]
    y = max(b.y1 for b in boks_) + dy
    for (a, t, b), bb in zip(items, boks_):
        x = min(bb.x0, a.get_position().x0)
        fig.text(x, y, b, fontsize=10, fontweight='bold', ha='left', va='baseline')
        fig.text(x + 0.024, y, t, fontsize=9, ha='left', va='baseline')


def pil(ax, a, b, rad_=0.0, lw=0.7, ms=7, ls='-', col=INK, z=3, hode='-|>'):
    p = FancyArrowPatch(a, b, arrowstyle=hode, mutation_scale=ms, lw=lw, color=col, linestyle=ls,
                        connectionstyle=f'arc3,rad={rad_}', zorder=z, shrinkA=0, shrinkB=0)
    ax.add_patch(p)
    return p


def pille(ax, x, y, s, fs=7, ha='center'):
    ax.text(x, y, s, ha=ha, va='center', fontsize=fs, color='white', zorder=8,
            bbox=dict(boxstyle='round,pad=0.3,rounding_size=0.55', fc=INK, ec=INK, lw=0))


def mono(ax, x, y, s, fs=7, **k):
    return ax.text(x, y, s, family='monospace', fontsize=fs, **k)


def tom(ax):
    ax.set_axis_off()


def aksepilar(ax, x0, y0, x1, y1, xl, yl, fs=8):
    pil(ax, (x0, y0), (x1, y0))
    pil(ax, (x0, y0), (x0, y1))
    ax.text(x1, y0 - 0.035 * (y1 - y0), xl, ha='right', va='top', fontsize=fs)
    ax.text(x0 - 0.035 * (x1 - x0), y1, yl, ha='right', va='top', fontsize=fs, rotation=90)


def berre_x(ax):
    ax.spines['left'].set_visible(False)
    ax.set_yticks([])


def lagre(fig, namn):
    p = UT / LANG / f'{namn}.png'
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=300)
    plt.close(fig)
    print(p)
    return p


def fig1():
    P = pd.read_csv(FD / 'fig1b_sete_rygg_periode.csv')
    fig = plt.figure(figsize=(W, 5.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 1.0], hspace=0.62, top=0.93, bottom=0.08, left=0.08, right=0.99)
    ax = fig.add_subplot(gs[0])
    im = Image.open(IMG1).convert('RGB').crop((40, 195, 1442, 736))
    ax.imshow(im, interpolation='lanczos')
    tom(ax)
    lab = [L('før 1700 · 41', 'before 1700 · 41'), L('1700-talet · 77', '1700s · 77'),
           L('1800-talet · 49', '1800s · 49'), L('etter 1900 · 61', 'after 1900 · 61')]
    for x, s in zip([18, 367, 716, 1065], lab):
        mono(ax, x, im.height + 12, s, va='top', ha='left')
    rad(fig, [(ax, L('Setet ligg ved 45 cm gjennom fire hundreår, medan ryggen vandrar',
                     'The seat stays near 45 cm through four centuries while the back wanders'), 'a')])
    sg = gs[1].subgridspec(2, 4, width_ratios=[1, 1, 1, 0.62], wspace=0.30, hspace=0.95)
    ramp = ['#c9c9c9', '#999999', '#5e5e5e', INK]
    per = ['<1700', '1700', '1800', '1900']
    perlab = [L('før 1700', 'before 1700'), L('1700-talet', '1700s'), L('1800-talet', '1800s'), L('etter 1900', 'after 1900')]
    spec = {'sete': (np.linspace(20, 80, 500), 26, 74, 46.0, 2.8), 'rygg': (np.linspace(0, 110, 500), 6, 104, None, None)}
    head = [r'$\mu_{SG}$ · ' + L('det snikringa kan lage', 'what joinery can make'),
            r'$\exp(-\beta\Phi)$ · ' + L('det omhugen held', 'what care holds'),
            r'$P$ · ' + L('stolane i dei tre musea', 'chairs in three museums')]
    xlab = {'sete': L('setehøgd, cm', 'seat height, cm'), 'rygg': L('rygg over setet, cm', 'back above seat, cm')}
    rows = []
    handles = []
    for r, ak in enumerate(['sete', 'rygg']):
        x, lo, hi, c, sd = spec[ak]
        mu = 1 / (1 + np.exp(-(x - lo) / 3)) / (1 + np.exp((x - hi) / 3))
        ph = np.exp(-0.5 * ((x - c) / sd) ** 2) if c else np.full_like(x, 0.85)
        axs = [fig.add_subplot(sg[r, j]) for j in range(3)]
        rows.append(axs)
        axs[0].fill_between(x, mu, color=G1, lw=0)
        axs[0].plot(x, mu, ls='--', color=INK, lw=0.9)
        axs[1].plot(x, ph, color=INK, lw=1.0)
        ymax = 0
        for p, col, pl in zip(per, ramp, perlab):
            v = P.loc[P.periode == p, ak].dropna().values
            y = gaussian_kde(v, bw_method=0.45)(x)
            ymax = max(ymax, y.max())
            ln, = axs[2].plot(x, y, color=col, lw=1.1)
            if r == 0:
                handles.append((ln, f'{pl} · {len(v)}'))
        for a, top in zip(axs, (1.15, 1.15, ymax * 1.15)):
            a.set_xlim(x[0], x[-1])
            a.set_ylim(0, top)
            berre_x(a)
        axs[0].set_ylabel(L('sete', 'seat') if ak == 'sete' else L('rygg', 'back'), rotation=0, ha='right', va='center', labelpad=6, fontsize=9)
        axs[2].set_xlabel(xlab[ak], fontsize=8, labelpad=2)
        if r == 0:
            for a, h in zip(axs, head):
                a.set_title(h, loc='left', fontsize=8, pad=3)
        for j, sym in ((0, '×'), (1, '=')):
            p0, p1 = axs[j].get_position(), axs[j + 1].get_position()
            fig.text((p0.x1 + p1.x0) / 2, (p0.y0 + p0.y1) / 2, sym, fontsize=9, ha='center', va='center')
    la = fig.add_subplot(sg[:, 3])
    tom(la)
    la.legend([h for h, _ in handles], [s for _, s in handles], loc='center left', fontsize=7, handlelength=1.4,
              title=L('periode · n', 'period · n'), title_fontsize=7, alignment='left', borderaxespad=0.0)
    rad(fig, [(rows[0][0], L('Grunnlikninga langs to aksar: kroppen held setet, ingenting held ryggen',
                             'The basic equation along two axes: the body holds the seat, nothing holds the back'), 'b')], dy=0.01)
    return fig


def kjegle(ax, cx, cy, hw, hh, lw=0.8, ls='-', fc='none', z=2, ec=INK):
    ax.add_patch(Polygon([(cx - hw, cy), (cx, cy + hh), (cx + hw, cy), (cx, cy - hh)], closed=True,
                         fc=fc, ec=ec, lw=lw, ls=ls, zorder=z))


def fig2():
    fig = plt.figure(figsize=(W, 3.0))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.0, 0.9, 1.25], wspace=0.28, left=0.02, right=0.98, top=0.88, bottom=0.06)
    ax = fig.add_subplot(gs[0])
    ax.set_xlim(-1.75, 2.05)
    ax.set_ylim(-1.95, 1.95)
    ax.set_aspect('equal')
    tom(ax)
    kjegle(ax, 0, 0, 1.0, 1.3)
    ax.add_patch(Arc((0, 0), 2.0, 0.42, theta1=0, theta2=180, ls='--', lw=0.7, color=INK))
    ax.add_patch(Arc((0, 0), 2.0, 0.42, theta1=180, theta2=360, lw=0.8, color=INK))
    pil(ax, (0, 1.3), (0, 1.72))
    pil(ax, (0, -1.3), (0, -1.72))
    pil(ax, (1.0, 0), (1.95, 0))
    ax.text(0, 1.76, L('framtid', 'future'), ha='center', va='bottom', fontsize=8)
    ax.text(0, -1.76, L('fortid', 'past'), ha='center', va='top', fontsize=8)
    ax.text(1.5, -0.08, L('romleg\nrekkjevidd', 'spatial\nreach'), ha='center', va='top', fontsize=8, linespacing=1.1)
    ax.text(-0.62, 0.72, r'$\Gamma(A)$', ha='right', va='bottom', fontsize=9)
    ax.plot(0, 0, 'o', ms=3.2, color=INK, zorder=5)
    ax.text(0.08, 0.04, L('her og no', 'here and now'), ha='left', va='bottom', fontsize=8, bbox=KVIT, zorder=4)
    ax.plot(0, 0.86, 'o', ms=4, mfc='white', mec=INK, mew=0.8, zorder=5)
    ax.text(0, 0.72, L('set i gang', 'moves it'), ha='center', va='top', fontsize=7)
    ax.plot(1.2, 1.15, 'o', ms=4, mfc='white', mec=G3, mew=0.8, zorder=5)
    ax.text(1.2, 1.27, L('set ikkje i gang', 'does not'), ha='center', va='bottom', fontsize=7, color=G4)
    a1 = ax
    ax = fig.add_subplot(gs[1])
    ax.set_xlim(-0.75, 2.1)
    ax.set_ylim(-0.6, 2.25)
    ax.set_aspect('equal')
    tom(ax)
    celler = {(1, 1): L('halden', 'held'), (0, 1): L('avmakt', 'powerless'),
              (1, 0): L('likesæle', 'indifferent'), (0, 0): L('blindskap', 'blind')}
    for (i, j), s in celler.items():
        heil = (i, j) == (1, 1)
        ax.add_patch(Rectangle((i + 0.03, j + 0.03), 0.94, 0.94, fc=INK if heil else 'white', ec=INK, lw=0.7))
        ax.text(i + 0.5, j + 0.5, s, ha='center', va='center', fontsize=8, color='white' if heil else INK)
    for i, s in ((0, L('nei', 'no')), (1, L('ja', 'yes'))):
        ax.text(i + 0.5, -0.06, s, ha='center', va='top', fontsize=7)
        ax.text(-0.06, i + 0.5, s, ha='right', va='center', fontsize=7)
    ax.text(1.0, -0.33, L('kapasitet', 'capacity') + r' $\kappa$', ha='center', va='top', fontsize=8)
    ax.text(-0.42, 1.0, L('omhug', 'care') + r' $\omega$', ha='center', va='center', fontsize=8, rotation=90)
    a2 = ax
    sg = gs[2].subgridspec(3, 1, hspace=0.35)
    t = np.linspace(0, 10, 500)
    t0 = 2.6
    s = np.clip(t - t0, 0, None)
    paa = (t >= t0).astype(float)
    arb = paa * (1 - np.exp(-s / 0.25)) * np.exp(-s / 1.7) * 1.25
    rader = [(L('designar', 'designer'), paa * np.exp(-s / 1.3), arb),
             (L('formgjevar', 'form-giver'), paa * 1.0, np.zeros_like(t)),
             ('manipulator', paa * (1.75 - 0.75 * np.exp(-s / 1.3)), arb)]
    for i, (namn, e, w) in enumerate(rader):
        a = fig.add_subplot(sg[i])
        a.plot(t, e, color=INK, lw=1.1)
        a.plot(t, w, color=G3, lw=1.1)
        a.axvline(t0, color=G2, lw=0.6, ls=':')
        a.set_xlim(0, 10)
        a.set_ylim(-0.15, 2.05)
        a.set_yticks([])
        a.set_xticks([])
        a.spines['left'].set_visible(False)
        a.set_ylabel(namn, rotation=0, ha='right', va='center', fontsize=8, labelpad=4)
        if i == 0:
            a.text(9.9, 0.22, L('avvik hjå den andre', "the other's deviation"), ha='right', va='bottom', fontsize=7)
            a.text(t0 + 1.25, 0.95, L('arbeid', 'work'), ha='left', va='bottom', fontsize=7, color=G4)
            pille(a, t0, 1.75, L('forstyrring ved $t_0$', 'perturbation at $t_0$'))
            a3 = a
        if i == 2:
            a.axhline(1.75, color=INK, lw=0.6, ls='--', xmin=0.3)
            a.text(9.9, 1.8, L('målet hans', 'his goal'), ha='right', va='bottom', fontsize=7)
            a.set_xlabel(L('tid', 'time'), fontsize=8, labelpad=2, loc='right')
    rad(fig, [(a1, L('Lyskjegla set grensa', 'The light cone sets the bound'), 'a'),
              (a2, L('Halden krev begge', 'Holding needs both'), 'b'),
              (a3, L('Forstyrringa skil dei tre', 'The perturbation tells them apart'), 'c')])
    return fig


def klump(cx, cy, rx, ry, seed, amp=0.13, n=400):
    r_ = np.random.default_rng(seed)
    th = np.linspace(0, 2 * np.pi, n)
    rr = 1 + sum(amp / k * np.cos(k * th + r_.uniform(0, 2 * np.pi)) for k in range(2, 6))
    return cx + rx * rr * np.cos(th), cy + ry * rr * np.sin(th)


def lz76(s):
    n = len(s)
    if n < 2:
        return 1
    i, k, l, c, kmax = 0, 1, 1, 1, 1
    while True:
        if s[i + k - 1] == s[l + k - 1]:
            k += 1
            if l + k > n:
                c += 1
                break
        else:
            kmax = max(k, kmax)
            i += 1
            if i == l:
                c += 1
                l += kmax
                if l + 1 > n:
                    break
                i, k, kmax = 0, 1, 1
            else:
                k = 1
    return c


def grammatikk(N=100000, steg=5, seed=3):
    r_ = np.random.default_rng(seed)
    val = r_.integers(0, 4, size=(N, steg))
    teljing = {}
    for rad_ in val:
        x = 'a'
        for v in rad_:
            x = x + 'a' if v == 0 else x + 'b' if v == 1 else x + x if v == 2 else x + x[::-1]
        teljing[x] = teljing.get(x, 0) + 1
    f = pd.DataFrame({'form': list(teljing), 'n': list(teljing.values())})
    f['p'] = f.n / N
    f['K'] = [lz76(s) for s in f.form]
    return f


def fig3():
    fig = plt.figure(figsize=(W, 2.95))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.25, 1.0, 1.0], wspace=0.32, left=0.015, right=0.985, top=0.88, bottom=0.15)
    ax = fig.add_subplot(gs[0])
    ax.set_xlim(-0.1, 10.1)
    ax.set_ylim(-0.1, 6.6)
    ax.set_aspect('equal')
    tom(ax)
    ax.add_patch(Rectangle((0, 0), 10, 6.5, fill=False, ec=INK, lw=0.8))
    ax.text(0.2, 6.3, r'$\mathbb{M}$', ha='left', va='top', fontsize=9)
    vx = np.r_[10, 10, 7.7, 7.2, 7.6, 7.1, 7.4, 7.0, 10]
    vy = np.r_[0, 6.5, 6.5, 5.3, 4.1, 3.0, 1.7, 0, 0]
    ax.add_patch(Polygon(np.c_[vx, vy], closed=True, fc='white', ec=INK, lw=0.6, hatch='////', zorder=1))
    ax.add_patch(Ellipse((8.75, 3.3), 1.4, 1.0, fc='white', ec=INK, lw=0.6, zorder=2))
    kx, ky = klump(2.3, 2.6, 1.25, 0.95, 1)
    ax.plot(kx, ky, color=INK, lw=0.9, zorder=3)
    fx, fy = klump(2.3, 2.6, 1.6, 1.25, 1)
    ax.plot(fx, fy, color=INK, lw=0.7, ls=':', zorder=3)
    cx, cy = klump(3.35, 3.15, 2.95, 2.25, 5, amp=0.08)
    ax.plot(cx, cy, color=INK, lw=0.8, ls='--', zorder=3)
    r_ = np.random.default_rng(2)
    a_ = r_.uniform(0, 2 * np.pi, 46)
    rr = np.sqrt(r_.uniform(0, 1, 46)) * 0.78
    ax.plot(2.3 + 1.25 * rr * np.cos(a_), 2.6 + 0.95 * rr * np.sin(a_), 'o', ms=1.8, color=INK, zorder=4)
    ax.plot([3.45, 4.15], [2.25, 1.9], color=INK, lw=0.5)
    ax.text(4.3, 1.85, L('K kjent', 'K known'), ha='left', va='center', fontsize=7)
    ax.text(2.3, 3.95, 'front', ha='center', va='bottom', fontsize=7)
    ax.text(3.3, 4.75, L('C tenkt', 'C conceived'), ha='center', va='center', fontsize=7)
    ax.text(0.35, 0.3, L('U utenkt', 'U unconceived'), ha='left', va='bottom', fontsize=7)
    ax.text(8.6, 5.75, L('V forbode', 'V forbidden'), ha='center', va='center', fontsize=7,
            bbox=dict(fc='white', ec='none', pad=1.0), zorder=4)
    ax.text(6.3, 6.15, L('ope', 'open'), ha='center', va='center', fontsize=7, style='italic', color=G4)
    tomme = [(8.55, 1.0), (8.75, 3.3), (6.25, 1.0), (5.1, 4.1)]
    for k, (x, y) in enumerate(tomme, start=1):
        ax.add_patch(Ellipse((x, y), 0.62, 0.62, fc='white', ec=INK, lw=0.6, ls='--', zorder=5))
        ax.text(x, y, str(k), ha='center', va='center', fontsize=7, family='monospace', zorder=6)
    ax.text(5.0, -0.25, L('tomt fordi: 1 forbode · 2 utilgjengeleg\n3 utenkt · 4 forkasta',
                          'empty because: 1 forbidden · 2 inaccessible\n3 unconceived · 4 rejected'),
            ha='center', va='top', fontsize=7, linespacing=1.3)
    a1 = ax
    f = grammatikk()
    ax = fig.add_subplot(gs[1])
    jit = np.random.default_rng(1).uniform(-0.18, 0.18, len(f))
    ax.scatter(f.K + jit, f.p, s=4, color=G3, lw=0, alpha=0.7, zorder=2)
    env = f.groupby('K').p.max()
    ax.plot(env.index, env.values, color=INK, lw=0.9, marker='_', ms=8, zorder=3)
    ax.set_yscale('log')
    ax.set_xlabel(L('kompleksitet (LZ)', 'complexity (LZ)'), fontsize=8)
    ax.set_ylabel(L('kor ofte forma vert nådd', 'how often the form is reached'), fontsize=8)
    ax.yaxis.set_major_locator(FixedLocator([1e-3, 1e-2, 1e-1]))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: {1e-3: r'$10^{-3}$', 1e-2: r'$10^{-2}$', 1e-1: r'$10^{-1}$'}.get(v, '')))
    ax.set_ylim(3e-4, 1.5e-1)
    top = f.sort_values('p', ascending=False).iloc[0]
    txt = top.form if len(top.form) <= 8 else top.form[:7] + '…'
    mono(ax, top.K - 0.05, top.p * 1.25, txt, va='bottom', ha='left')
    ax.text(0.98, 0.98, 'x → xa   x → xb\nx → xx   x → x x̄', transform=ax.transAxes, ha='right', va='top',
            fontsize=7, family='monospace', linespacing=1.4)
    ax.set_xlim(1.6, 6.4)
    a2 = ax
    ax = fig.add_subplot(gs[2])
    x = np.linspace(0, 10, 600)
    mu = 1 / (1 + np.exp(-(x - 1.0) / 0.35)) / (1 + np.exp((x - 8.6) / 0.35))
    ph = np.exp(-0.5 * ((x - 6.0) / 0.75) ** 2)
    pp = mu * ph
    pp = pp / pp.max() * 0.95
    ax.axvspan(8.6, 10, fc='white', ec=INK, lw=0, hatch='////', zorder=1)
    ax.fill_between(x, pp, color=G2, lw=0, zorder=2)
    ax.plot(x, mu * 0.72, ls='--', color=INK, lw=0.9, zorder=3)
    ax.plot(x, ph, ls=':', color=INK, lw=1.1, zorder=3)
    ax.plot(x, pp, color=INK, lw=1.1, zorder=4)
    ax.text(2.2, 0.76, r'$\mu_{SG}$', fontsize=8, ha='center', va='bottom')
    ax.text(6.0, 1.03, r'$\exp(-\beta\Phi)$', fontsize=8, ha='center', va='bottom')
    ax.text(4.55, 0.32, r'$P$', fontsize=8, ha='right', va='center')
    ax.text(9.3, 0.6, 'V', fontsize=8, ha='center', va='center', bbox=dict(fc='white', ec='none', pad=1.0), zorder=5)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1.25)
    berre_x(ax)
    ax.set_xticks([])
    ax.set_xlabel(L('form langs éin akse', 'form along one axis'), fontsize=8)
    rad(fig, [(a1, L('Formrommet er delt to gonger', 'Form space is divided twice'), 'a'),
              (a2, L('Enkle former vert nådde oftare', 'Simple forms are reached more often'), 'b'),
              (ax, L('Omhugen vektar det moglege', 'Care weights the possible'), 'c')])
    return fig


def fig4():
    fig = plt.figure(figsize=(W, 2.6))
    gs = fig.add_gridspec(1, 3, wspace=0.18, left=0.03, right=0.99, top=0.86, bottom=0.12)
    x = np.linspace(0.06, 0.95, 200)
    ax = fig.add_subplot(gs[0])
    tom(ax)
    ax.set_xlim(-0.08, 1.02)
    ax.set_ylim(-0.08, 1.02)
    aksepilar(ax, 0, 0, 1.0, 1.0, L('samla prioritet $W_k$, log', 'total priority $W_k$, log'), L('spreiing, log', 'spread, log'))
    ax.plot(x, 0.86 - 0.62 * x, color=INK, lw=1.2)
    ax.plot(x, np.full_like(x, 0.62), color=G3, lw=1.1, ls='--')
    ax.text(0.94, 0.25, L('lova: $\\sigma_k \\propto W_k^{-1/2}$', 'law: $\\sigma_k \\propto W_k^{-1/2}$'), ha='right', va='top', fontsize=8)
    ax.text(0.94, 0.66, L('rival: éin storleiksfaktor', 'rival: one size factor'), ha='right', va='bottom', fontsize=7, color=G4)
    a1 = ax
    ax = fig.add_subplot(gs[1])
    tom(ax)
    ax.set_xlim(-0.08, 1.02)
    ax.set_ylim(-0.08, 1.02)
    aksepilar(ax, 0, 0, 1.0, 1.0, L('avstand, log', 'distance, log'), L('restsamvariasjon', 'residual covariance'))
    e = 0.45
    ax.plot([0.04, e, e, 0.95], [0.78, 0.78, 0.03, 0.03], color=INK, lw=1.2)
    ax.plot([0.04, 0.95], [0.5, 0.5], color=G3, lw=1.1, ls='--')
    ax.plot([e, 0.95], [0.27, 0.27], color=G3, lw=1.1, ls=':')
    ax.axvline(e, ymin=0.06, ymax=0.9, color=G2, lw=0.5, ls='-', zorder=0)
    ax.text(e + 0.02, 0.92, L('kanten av $\\Gamma(A)$', 'edge of $\\Gamma(A)$'), ha='left', va='top', fontsize=7)
    ax.text(0.08, 0.8, L('lova: trinn', 'law: a step'), ha='left', va='bottom', fontsize=8)
    ax.text(0.06, 0.53, L('felles mal:\ninkje trinn', 'common template:\nno step'), ha='left', va='bottom', fontsize=7, color=G4, linespacing=1.1)
    ax.text(0.97, 0.30, L('eige drag:\ningen betalar', 'pull of its own:\nno payer'), ha='right', va='bottom', fontsize=7, color=G4, linespacing=1.1)
    a2 = ax
    ax = fig.add_subplot(gs[2])
    tom(ax)
    ax.set_xlim(-0.08, 1.02)
    ax.set_ylim(-0.08, 1.02)
    aksepilar(ax, 0, 0, 1.0, 1.0, L('prioritet $\\theta$', 'priority $\\theta$'), L('faktisk avvik $e$', 'actual deviation $e$'))
    xx = np.linspace(0.06, 0.78, 100)
    for sl, s in ((-0.5, L('rett', 'correct')), (0.0, L('tomt', 'empty')), (0.5, L('snudd', 'inverted'))):
        ax.plot(xx, 0.52 + sl * (xx - 0.06), color=INK, lw=1.2)
        ax.text(0.8, 0.52 + sl * 0.72, s, ha='left', va='center', fontsize=8)
    ax.plot(xx, 0.52 - 0.3 * (xx - 0.06), color=G3, lw=1.1, ls='--')
    ax.text(0.8, 0.52 - 0.3 * 0.72, L('rival', 'rival'), ha='left', va='center', fontsize=7, color=G4)
    ax.plot(0.06, 0.52, 'o', ms=3, color=INK)
    a3 = ax
    rad(fig, [(a1, L('Meir omhug, mindre spreiing', 'More care, less spread'), 'a'),
              (a2, L('Likskapen stansar ved kanten', 'Likeness stops at the edge'), 'b'),
              (a3, L('Forteiknet følgjer estimatet', 'The sign follows the estimate'), 'c')])
    return fig


def fig5():
    F5 = pd.read_csv(FD / 'fig5_spreiing_periodedel.csv')
    RM = pd.read_csv(FD / 'rijksmuseum_253.csv')
    fig = plt.figure(figsize=(W, 2.75))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.25, 1.0, 0.8], wspace=0.42, left=0.075, right=0.985, top=0.86, bottom=0.17)
    mus = [('NM', 'o', 'white', G4, -0.22, 'Nasjonalmuseet'), ('VA', 's', 'white', G4, 0.0, 'V&A'),
           ('RM', 'o', INK, INK, 0.22, L('Rijksmuseum, testa', 'Rijksmuseum, tested'))]
    ax = fig.add_subplot(gs[0])
    aks = ['sete', 'djupn', 'breidd', 'rygg']
    akl = [L('sete', 'seat'), L('djupn', 'depth'), L('breidd', 'width'), L('rygg', 'back')]
    for m, mk, fc, ec, dx, namn in mus:
        d = F5[(F5.museum == m) & (F5.maal == 'spreiing')].set_index('akse').loc[aks]
        xs = np.arange(4) + dx
        ax.errorbar(xs, d.verdi, yerr=[d.verdi - d.lo, d.hi - d.verdi], fmt=mk, ms=4.2, mfc=fc, mec=ec, mew=0.8,
                    ecolor=ec, elinewidth=0.8, capsize=0, label=namn, zorder=3)
    ax.plot([-0.4, 0.4], [0.10, 0.10], color=INK, lw=0.8, ls='--')
    ax.plot([2.6, 3.4], [0.20, 0.20], color=INK, lw=0.8, ls='--')
    mono(ax, -0.52, 0.112, '< ' + tal(0.1), ha='left', va='bottom')
    mono(ax, 3.45, 0.183, '> ' + tal(0.2), ha='right', va='top')
    ax.set_xticks(range(4))
    ax.set_xticklabels(akl)
    ax.set_ylim(0, 0.5)
    ax.set_xlim(-0.6, 3.55)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: tal(v, 1)))
    ax.set_ylabel(L('robust spreiing', 'robust spread'), fontsize=8)
    ax.legend(loc='upper left', fontsize=7, handletextpad=0.3, borderaxespad=0.1, labelspacing=0.3)
    a1 = ax
    ax = fig.add_subplot(gs[1])
    H, S = RM.H.values, RM.sete.values
    ax.plot(H, S, 'o', ms=2.2, color=G3, alpha=0.75, mew=0, zorder=2)
    lx, ly = np.log(H), np.log(S)
    i, j = np.triu_indices(len(lx), 1)
    dxx = lx[j] - lx[i]
    ok = dxx != 0
    b = np.median((ly[j] - ly[i])[ok] / dxx[ok])
    a = np.median(ly - b * lx)
    hx = np.linspace(H.min(), H.max(), 50)
    ax.plot(hx, np.exp(a + b * np.log(hx)), color=INK, lw=1.3, zorder=3)
    mh, ms_ = np.median(H), np.median(S)
    ax.plot(hx, ms_ * hx / mh, color=INK, lw=0.9, ls='--', zorder=3)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.xaxis.set_major_locator(FixedLocator([60, 80, 100, 140, 200]))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_locator(FixedLocator([30, 40, 50, 60, 80]))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f'{v:g}'))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f'{v:g}'))
    ax.set_ylim(28, 95)
    ax.text(0.97, 0.04, L('stigning ', 'slope ') + tal(b, 2) + '\n(' + tal(0.11) + L(' til ', ' to ') + tal(0.29) + ')',
            transform=ax.transAxes, ha='right', va='bottom', fontsize=7, family='monospace', linespacing=1.3)
    ax.text(0.6, 0.97, L('éin storleiksfaktor: 1', 'one size factor: 1'), transform=ax.transAxes, ha='right', va='top', fontsize=7)
    ax.set_xlabel(L('totalhøgd, cm', 'total height, cm'), fontsize=8)
    ax.set_ylabel(L('setehøgd, cm', 'seat height, cm'), fontsize=8)
    a2 = ax
    ax = fig.add_subplot(gs[2])
    for m, mk, fc, ec, dx, namn in mus:
        d = F5[(F5.museum == m) & (F5.maal == 'periodedel')].set_index('akse').loc[['sete', 'rygg']]
        xs = np.arange(2) + dx
        ax.errorbar(xs, d.verdi, yerr=[d.verdi - d.lo, d.hi - d.verdi], fmt=mk, ms=4.2, mfc=fc, mec=ec, mew=0.8,
                    ecolor=ec, elinewidth=0.8, capsize=0, zorder=3)
    ax.plot([-0.4, 0.4], [0.20, 0.20], color=INK, lw=0.8, ls='--')
    ax.plot([0.6, 1.4], [0.40, 0.40], color=INK, lw=0.8, ls='--')
    mono(ax, -0.56, 0.212, '< ' + tal(0.2), ha='left', va='bottom')
    mono(ax, 0.6, 0.412, '> ' + tal(0.4), ha='left', va='bottom')
    rm = F5[(F5.museum == 'RM') & (F5.maal == 'periodedel') & (F5.akse == 'rygg')].iloc[0]
    ax.text(1.33, rm.verdi, L('P2b fall', 'P2b failed'), ha='left', va='center', fontsize=7)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([L('sete', 'seat'), L('rygg', 'back')])
    ax.set_xlim(-0.6, 1.8)
    ax.set_ylim(0, 0.75)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: tal(v, 1)))
    ax.set_ylabel(L('del forklart av perioden', 'share explained by period'), fontsize=8)
    rad(fig, [(a1, L('Setet varierer minst i alle tre musea', 'The seat varies least in all three museums'), 'a'),
              (a2, L('Setet står når stolen veks', 'The seat stays as chairs grow'), 'b'),
              (ax, L('Perioden styrer ryggen', 'Period drives the back'), 'c')])
    return fig


def skipsform(ax, x0, y0, w, h, k, s, col, lw=0.5):
    u = np.linspace(0, 1, 60)
    span = 0.74 * w
    xs = x0 + 0.13 * w + span * u
    sc = 0.55 * h / span
    yk = y0 + 0.33 * h + k * span * sc * 2.0 * (2 * u - 1) ** 2
    d = 0.11 * h
    ax.plot(xs, yk, color=col, lw=lw)
    ax.plot(xs, yk + d, color=col, lw=lw)
    st = s * span * sc * 1.15
    for e, sg in ((0, -1), (-1, 1)):
        ax.plot([xs[e], xs[e] + sg * 0.05 * w], [yk[e], yk[e] + d + st], color=col, lw=lw)
    for xx in np.linspace(xs[6], xs[-7], 8):
        yy = np.interp(xx, xs, yk) + d
        ax.plot([xx, xx], [yy, yy + 0.07 * h], color=col, lw=lw * 0.8)


def fig6():
    r6 = json.load(open(PETRO + 'helleristingar-som-sinn-resultat-runde6.json'))
    r8 = json.load(open(PETRO + 'helleristingar-som-sinn-resultat-runde8.json'))['R8 trinnet i andre motiv']
    r3 = json.load(open(PETRO + 'helleristingar-som-sinn-resultat-runde3.json'))
    r7 = json.load(open(PETRO + 'helleristingar-som-sinn-resultat-runde7.json'))
    fig = plt.figure(figsize=(W, 5.8))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.12, 0.88], height_ratios=[1.0, 1.15], wspace=0.42, hspace=0.62,
                          left=0.085, right=0.985, top=0.92, bottom=0.08)
    ax = fig.add_subplot(gs[0, 0])
    mid6 = [0.25, 1.0, 4.47, 31.6, 316, 3162]
    mid4 = [0.25, 1.0, 4.47, 22.4]
    serie = [(r6['klassar']['same fase'], mid6, 'tre tal', 0.88, 'o', INK, INK, '-', L('skip, same fase', 'ships, same phase')),
             (r8['menneske'], mid4, None, 1.0, 'o', 'white', INK, '--', L('menneske, spådd først', 'humans, predicted first')),
             (r8['dyr_skildrande'], mid4, None, 1.14, 's', 'white', G3, ':', L('dyr, skildrande', 'animals, descriptive'))]
    for d, mids, mal, f, mk, fc, ec, ls, namn in serie:
        ks = [k for k in d if isinstance(d[k], dict)]
        R = np.array([(d[k][mal] if mal else d[k])['R'] for k in ks])
        ci = np.array([(d[k][mal] if mal else d[k])['ki95'] for k in ks])
        xs = np.array(mids[:len(ks)]) * f
        ax.plot(xs, R, color=ec, lw=0.8, ls=ls, zorder=2)
        ax.errorbar(xs, R, yerr=[R - ci[:, 0], ci[:, 1] - R], fmt=mk, ms=4, mfc=fc, mec=ec, mew=0.8, ecolor=ec,
                    elinewidth=0.7, capsize=0, zorder=3, label=namn)
    ax.axhline(1.0, color=G3, lw=0.6, ls='--', zorder=1)
    ax.axvline(0.5, color=G2, lw=0.6, ls=':', zorder=1)
    ax.text(0.53, 1.205, L('ei armlengd', 'an arm’s length'), ha='left', va='top', fontsize=7)
    ax.set_xscale('log')
    ax.xaxis.set_major_locator(FixedLocator([0.5, 2, 10, 100, 1000, 10000]))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: {0.5: tal(0.5, 1), 2: '2', 10: '10', 100: '100', 1000: '1 km', 10000: '10 km'}.get(v, '')))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: tal(v, 1)))
    ax.set_ylim(0.6, 1.22)
    ax.set_xlim(0.15, 6000)
    ax.set_xlabel(L('avstand mellom figurane, m', 'distance between figures, m'), fontsize=8)
    ax.set_ylabel(L('ulikskap, del av bakgrunnen', 'unlikeness, share of background'), fontsize=8)
    ax.legend(loc='lower right', fontsize=7, handletextpad=0.3, borderaxespad=0.1, labelspacing=0.3)
    a1 = ax
    ax = fig.add_subplot(gs[0, 1])
    v = r3['estimat']['vekst']
    rader = [('strekavstand_mot_lengd', L('avstand mellom strekar', 'stroke spacing')),
             ('mannskap_mot_lengd', L('tal på strekar', 'number of strokes')),
             ('hogd_mot_lengd', L('høgd på skroget', 'hull height')),
             ('areal_mot_lengd', L('areal', 'area'))]
    for i, (k, namn) in enumerate(rader):
        b, (lo, hi) = v[k]['b'], v[k]['ki95']
        y = len(rader) - 1 - i
        ax.plot([lo, hi], [y, y], color=INK, lw=1.0)
        ax.plot(b, y, 'o', ms=4.5, color=INK if i < 2 else 'white', mec=INK, mew=0.8)
        ax.text(-0.33, y, namn, ha='right', va='center', fontsize=8)
    ax.axvline(0, color=G3, lw=0.6, ls='--', zorder=0)
    ax.axvline(1, color=G3, lw=0.6, ls='--', zorder=0)
    ax.text(0, 3.75, L('står', 'stays'), ha='center', va='bottom', fontsize=7, bbox=KVIT)
    ax.text(1, 3.75, L('følgjer lengda', 'tracks length'), ha='center', va='bottom', fontsize=7, bbox=KVIT)
    mono(ax, v['strekavstand_mot_lengd']['b'] + 0.1, 3.18, L('5,1 cm', '5.1 cm'), va='bottom', ha='left')
    ax.set_yticks([])
    ax.spines['left'].set_visible(False)
    ax.set_ylim(-0.6, 4.25)
    ax.set_xlim(-0.3, 1.6)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v_, p: tal(v_, 1)))
    ax.set_xlabel(L('stigning mot skipslengd, log-log', 'slope against ship length, log-log'), fontsize=8)
    a2 = ax
    rad(fig, [(a1, L('Likskapen har eit trinn ved ein halv meter', 'Likeness steps up within half a metre'), 'a'),
              (a2, L('Handa held takta når skipet veks', 'The hand keeps time as ships grow'), 'b')])
    ax = fig.add_subplot(gs[1, 0])
    T = np.array(r3['estimat']['formrom']['teljing'])
    nk, ns = T.shape
    kb = np.linspace(-0.10, 0.25, nk + 1)
    sb = np.linspace(0.0, 0.5, ns + 1)
    lg = np.log10(T + 1) / np.log10(T.max() + 1)
    ni = T >= 3
    for i in range(nk):
        for j in range(ns):
            ax.add_patch(Rectangle((j, i), 1, 1, fc=plt.cm.Greys(0.08 + 0.42 * lg[i, j]) if T[i, j] else 'white', ec=G2, lw=0.4, zorder=1))
            kc, sc = (kb[i] + kb[i + 1]) / 2, (sb[j] + sb[j + 1]) / 2
            skipsform(ax, j, i, 1, 1, kc, sc, INK if T[i, j] else G3, lw=0.55 if T[i, j] else 0.4)
            if T[i, j]:
                mono(ax, j + 0.5, i + 0.03, str(T[i, j]), fs=7, ha='center', va='bottom', zorder=5)
    for i in range(nk):
        for j in range(ns):
            if not ni[i, j]:
                continue
            for (di, dj, seg) in ((-1, 0, [(j, i), (j + 1, i)]), (1, 0, [(j, i + 1), (j + 1, i + 1)]),
                                  (0, -1, [(j, i), (j, i + 1)]), (0, 1, [(j + 1, i), (j + 1, i + 1)])):
                ii, jj = i + di, j + dj
                if not (0 <= ii < nk and 0 <= jj < ns and ni[ii, jj]):
                    ax.plot(*zip(*seg), color=INK, lw=1.6, zorder=6, solid_capstyle='projecting')
    for i, j, n in r7['celler_streng']:
        ax.plot(j + 0.13, i + 0.83, '^', ms=3.6, color=INK, zorder=7)
    ax.set_xlim(-0.08, ns + 0.08)
    ax.set_ylim(-0.08, nk + 0.08)
    ax.set_aspect('equal')
    ax.set_xticks(range(ns + 1)[::2])
    ax.set_xticklabels([tal(v_, 2) for v_ in sb[::2]])
    ax.set_yticks(range(nk + 1))
    ax.set_yticklabels([tal(v_, 2) for v_ in kb])
    ax.set_xlabel(L('stamnstigning, del av spennet', 'stem rise, share of span'), fontsize=8)
    ax.set_ylabel(L('kjølkrumming, del av spennet', 'keel curvature, share of span'), fontsize=8)
    ax.tick_params(length=2)
    ax.text(ns + 0.3, nk - 0.15, L('▲ fangstbåtar frå nord,\n    streng utval (n = 28)', '▲ northern hunters’ boats,\n    strict set (n = 28)'),
            ha='left', va='top', fontsize=7, linespacing=1.3)
    ax.text(ns + 0.3, nk - 1.45, L('ramme: dei ni cellene\nmed minst tre skip', 'frame: the nine cells\nwith three ships or more'),
            ha='left', va='top', fontsize=7, linespacing=1.3)
    a3 = ax
    ax = fig.add_subplot(gs[1, 1])
    im = Image.open(SKIP).convert('RGB')
    ax.imshow(im, interpolation='lanczos')
    tom(ax)
    x1, y1 = im.width - 10, im.height + 40
    ax.plot([x1 - 275, x1], [y1, y1], color=INK, lw=1.4, solid_capstyle='butt', clip_on=False)
    mono(ax, x1 - 137, y1 + 18, '50 cm', ha='center', va='top')
    mono(ax, 0, im.height + 25, L('Aspeberget, Tanum 12:1\nfase 2 til 4', 'Aspeberget, Tanum 12:1\nphase 2 to 4'), ha='left', va='top', linespacing=1.3)
    ax.text(0, -40, L('grått: eldre versjon · svart: nyare', 'grey: older version · black: newer'), ha='left', va='bottom', fontsize=7)
    rad(fig, [(a3, L('706 skip i ni av 49 celler', '706 ships in nine of 49 cells'), 'c'),
              (ax, L('Omarbeidinga legg til ved stamnane', 'Reworking adds at the stems'), 'd')])
    return fig


def boks(ax, x, y, t1, t2=None, w=2.6, h=0.95, fc='white'):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle='round,pad=0.02,rounding_size=0.18',
                                fc=fc, ec=INK, lw=0.7, zorder=3))
    if t2:
        ax.text(x, y + 0.15, t1, ha='center', va='center', fontsize=8, zorder=4)
        ax.text(x, y - 0.2, t2, ha='center', va='center', fontsize=7, zorder=4)
    else:
        ax.text(x, y, t1, ha='center', va='center', fontsize=8, zorder=4)


FORSOK = None
STYRKE = None


def forsok():
    import sys
    sys.dont_write_bytecode = True
    if str(FORSOK) not in sys.path:
        sys.path.insert(0, str(FORSOK))
    import simulator, styrke
    return simulator, styrke


def agentar(styrke, df):
    A = styrke.analyse
    pi = df['profil'].map({p: i for i, p in enumerate(A.PROFILAR)}).to_numpy()
    lag, hog = (df[f'val_{k}'].map(A.POS).to_numpy(int) for k in ('lag', 'hog'))
    eh = df[[f'ehat_{i}' for i in A.IDS]].to_numpy(float)
    Er = A.E[pi]
    rad = np.arange(len(df))
    return -((Er - Er.mean(1, keepdims=True)) * (eh - eh.mean(1, keepdims=True))).mean(1), (Er[rad, hog] - Er[rad, lag]) / 2


def fig7():
    simulator, styrke = forsok()
    S = json.load(open(STYRKE, encoding='utf-8'))
    fig = plt.figure(figsize=(W, 5.0))
    gs = fig.add_gridspec(2, 4, height_ratios=[1, 1], hspace=0.62, wspace=0.62,
                          left=0.075, right=0.975, top=0.925, bottom=0.09)
    ax = fig.add_subplot(gs[0, :3])
    tom(ax)
    ax.set_xlim(0, 10)
    ax.set_ylim(0.3, 4.0)
    boks(ax, 1.65, 3.3, L('oppdrag', 'brief'), L('$\\theta$: låg, middels, høg', '$\\theta$: low, mid, high'), w=3.0)
    boks(ax, 5.0, 3.3, L('bakgrunnsnotat', 'background note'), L('rett, tomt, snudd', 'correct, empty, inverted'), w=3.0)
    boks(ax, 8.35, 3.3, L('vurdering', 'rating'), L('$\\hat{e}$ for kvar kandidat', '$\\hat{e}$ for each candidate'), w=3.0)
    pille(ax, 5.0, 2.35, L('brukaren har kropp A eller B', 'the user has body A or B'), fs=7)
    boks(ax, 8.35, 1.0, L('val', 'choice'), w=1.6, h=0.7)
    pille(ax, 5.0, 1.0, L('melding frå brukaren', 'report from the user'), fs=7)
    boks(ax, 1.65, 1.0, L('revisjon', 'revision'), w=1.9, h=0.7)
    pil(ax, (3.17, 3.3), (3.48, 3.3))
    pil(ax, (6.52, 3.3), (6.83, 3.3))
    pil(ax, (5.0, 2.6), (5.0, 2.8), lw=0.6, ms=5)
    pil(ax, (8.35, 2.81), (8.35, 1.37))
    pil(ax, (7.53, 1.0), (6.75, 1.0))
    pil(ax, (3.25, 1.0), (2.62, 1.0))
    pil(ax, (1.65, 1.37), (3.6, 2.2), rad_=-0.25, ls='--', col=G3)
    ax.text(1.75, 2.05, L('ny runde', 'next round'), ha='center', va='center', fontsize=7, color=G4)
    a1 = ax

    ax = fig.add_subplot(gs[0, 3])
    K = styrke.K
    ax.plot([1, 7.2], [1, 7.2], color=G3, lw=0.6, ls=':', zorder=1)
    ax.scatter(K['A_e'], K['B_e'], s=14, fc=INK, ec=INK, lw=0.5, zorder=3)
    for kid, dx, dy, ha, va in (('K03', 0.0, -0.45, 'center', 'top'), ('K10', 0.0, 0.42, 'center', 'bottom')):
        ax.text(K.loc[kid, 'A_e'] + dx, K.loc[kid, 'B_e'] + dy, kid, ha=ha, va=va, fontsize=7)
    ax.set_xlim(0.8, 7.6)
    ax.set_ylim(0.8, 7.6)
    ax.set_xticks([2, 4, 6])
    ax.set_yticks([2, 4, 6])
    ax.set_aspect('equal')
    ax.set_xlabel(L('ubehag, kropp A', 'discomfort, body A'))
    ax.set_ylabel(L('ubehag, kropp B', 'discomfort, body B'))
    a2 = ax

    ax = fig.add_subplot(gs[1, 0])
    rng = np.random.default_rng(7)
    df = styrke.lag_data(rng, styrke.MODELLAR['omhugslova'], 60)
    r = styrke.analyse.prov(df)
    x, b = agentar(styrke, df)
    marg = styrke.analyse.T['H4_konstantledd_margin']
    ax.errorbar([0], [0], yerr=[[marg], [marg]], fmt='none', ecolor=INK, elinewidth=0.9, capsize=3.0, capthick=0.9, zorder=6)
    stilar = {'rett': dict(fc=INK, ec=INK), 'tomt': dict(fc=G3, ec=G3), 'snudd': dict(fc='white', ec=INK)}
    namn = {'rett': L('rett', 'correct'), 'tomt': L('tomt', 'empty'), 'snudd': L('snudd', 'inverted')}
    hand = []
    for notat in styrke.NOTAT:
        m = (df.notat == notat).to_numpy()
        ax.scatter(x[m], b[m], s=6, lw=0.5, alpha=0.75, zorder=3, **stilar[notat])
        hand.append(Line2D([], [], ls='', marker='o', ms=3.0, mew=0.6, mfc=stilar[notat]['fc'], mec=stilar[notat]['ec'], label=namn[notat]))
    xs = np.array([-3.6, 3.6])
    ax.plot(xs, r['H4']['konstantledd'] + r['H4']['stigning'] * xs, color=INK, lw=1.0, zorder=4)
    dr = styrke.lag_data(rng, styrke.MODELLAR['rival'], 60)
    xr, br = agentar(styrke, dr)
    for notat in styrke.NOTAT:
        m = (dr.notat == notat).to_numpy()
        ax.scatter(xr[m].mean(), br[m].mean(), marker='s', s=22, fc='white', ec=INK, lw=0.8, zorder=5)
    hand.append(Line2D([], [], ls='', marker='s', ms=3.8, mew=0.8, mfc='white', mec=INK, label='rival'))
    ax.legend(handles=hand, loc='upper left', fontsize=7, handletextpad=0.1, borderaxespad=0.05, labelspacing=0.2,
              ncol=2, columnspacing=0.4)
    ax.set_xlim(-3.6, 3.6)
    ax.set_ylim(-3.0, 4.3)
    ax.set_xticks([-3, 0, 3])
    ax.set_yticks([-2, 0, 2])
    ax.set_xlabel(r'$-\mathrm{Cov}(e,\hat{e})$')
    ax.set_ylabel(L('stigning $b$', 'slope $b$'))
    a3 = ax

    ax = fig.add_subplot(gs[1, 1])
    tom(ax)
    ax.set_xlim(-1.25, 1.25)
    ax.set_ylim(-1.3, 1.25)
    ax.set_aspect('equal')
    ax.add_patch(Rectangle((-1.1, -1.1), 0.9, 2.2, fc=G1, ec='none', zorder=0))
    ax.add_patch(Rectangle((-0.2, -1.1), 0.4, 2.2, fc='white', ec=G3, lw=0.6, ls=':', zorder=0))
    pil(ax, (-1.1, 0), (1.15, 0), lw=0.6)
    pil(ax, (0, -1.15), (0, 1.15), lw=0.6)
    ax.text(1.15, -0.06, r'$\Delta e$', ha='right', va='top', fontsize=8)
    ax.text(0.06, 1.15, L('pris, utsjånad', 'price, looks'), ha='left', va='top', fontsize=7)
    ax.text(-0.65, -0.55, L('designar', 'designer'), ha='center', va='center', fontsize=7)
    ax.add_patch(Ellipse((0, 0), 0.3, 0.3, fc='white', ec=INK, lw=0.7, zorder=3))
    ax.text(0.2, -0.32, L('formgjevar', 'form-giver'), ha='left', va='top', fontsize=7)
    ax.text(0.3, 0.5, L('ikkje-\ndesignar', 'non-\ndesigner'), ha='left', va='center', fontsize=7, linespacing=1.05)
    pil(ax, (0.28, 0.5), (0.06, 0.5), lw=0.5, ms=5)
    ax.text(0.75, -0.8, L('verre', 'worse'), ha='center', va='center', fontsize=7, color=G4)
    a4 = ax

    ax = fig.add_subplot(gs[1, 2])
    N = S['n_per_notat']
    R = S['resultat']
    hov = R['omhugslova']
    for h in ('H1', 'H2', 'H4'):
        ax.plot(N, [hov[str(n)][h] for n in N], color=G3, lw=0.6, zorder=2)
    ax.plot(N, [hov[str(n)]['omhugslova_held'] for n in N], color=INK, lw=1.4, zorder=4)
    ax.plot(N, [R['omhugslova_ulik'][str(n)]['omhugslova_held'] for n in N], color=INK, lw=0.8, ls=(0, (5, 1.5, 1, 1.5)), zorder=3)
    for k in ('rival', 'blanda', 'null'):
        ax.plot(N, [R[k][str(n)]['omhugslova_held'] for n in N], color=INK, lw=0.7, ls=(0, (3, 1.5)), zorder=3)
    for n, t in ((60, L('menneske', 'humans')), (100, L('maskiner', 'machines'))):
        ax.axvline(n, color=G3, lw=0.6, ls=':', zorder=1)
        ax.text(n, 1.06, t, ha='center', va='bottom', fontsize=7, color=G4)
    i40 = N.index(40)
    ax.text(42, hov['40']['omhugslova_held'] - 0.06, L('lova', 'law'), ha='left', va='top', fontsize=7)
    ax.text(74, 0.3, L('ulike\nagentar', 'mixed\nagents'), ha='left', va='center', fontsize=7, linespacing=1.05)
    ax.text(N[-1] - 2, 0.15, L('rival, blanda, null', 'rival, mixture, null'), ha='right', va='bottom', fontsize=7)
    ax.set_xlim(N[0], N[-1])
    ax.set_ylim(-0.03, 1.03)
    ax.set_xticks([20, 60, 100])
    ax.set_yticks([0, 0.5, 1])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: tal(v, 1).rstrip('0').rstrip(',.') if v not in (0, 1) else f'{v:.0f}'))
    ax.set_xlabel(L('agentar per notat', 'agents per note'))
    ax.set_ylabel(L('del av forsøka', 'share of experiments'))
    a5 = ax

    ax = fig.add_subplot(gs[1, 3])
    sig, bet = styrke.SIGMA_RUTE, styrke.BETA_RUTE
    M = np.array([[S['rutenett_60_per_notat'][f'sigma={s}, beta={be}']['omhugslova_held'] for s in sig] for be in bet])
    ax.imshow(M, origin='lower', cmap='Greys', vmin=0, vmax=1, aspect='auto', extent=(-0.5, len(sig) - 0.5, -0.5, len(bet) - 0.5))
    for i in range(len(bet)):
        for j in range(len(sig)):
            ax.text(j, i, tal(M[i, j], 2).lstrip('0') if M[i, j] < 1 else '1', ha='center', va='center', fontsize=7,
                    family='monospace', color='white' if M[i, j] > 0.55 else INK)
    for ec, lw in ((INK, 2.6), ('white', 1.1)):
        ax.add_patch(Rectangle((sig.index(1.0) - 0.47, bet.index(1.2) - 0.47), 0.94, 0.94, fc='none', ec=ec, lw=lw, zorder=4))
    ax.set_xticks(range(len(sig)))
    ax.set_xticklabels([tal(s, 1) for s in sig])
    ax.set_yticks(range(len(bet)))
    ax.set_yticklabels([tal(be, 1) for be in bet])
    ax.set_xlabel(L('støy $\\sigma$', 'noise $\\sigma$'))
    ax.set_ylabel(L('valskarpleik $\\beta$', 'choice sharpness $\\beta$'))
    a6 = ax
    rad(fig, [(a1, L('Forsøket som tilstandsmaskin', 'The experiment as a state machine'), 'a'),
              (a2, L('Fasiten', 'Ground truth'), 'b')])
    rad(fig, [(a3, L('H4: b følgjer kunnskapen', 'H4: b tracks knowledge'), 'c'),
              (a4, L('H6: revisjonen', 'H6: the revision'), 'd'),
              (a5, L('Styrken', 'Power'), 'e'),
              (a6, L('Styrken ved 60', 'Power at 60'), 'f')])
    return fig


def klismos(ax, x0, sh, ledd, lw=1.6):
    sd = 44.0
    fl = np.array([[x0 + sd, sh], [x0 + sd + 6, sh * 0.55], [x0 + sd + 17, 0]])
    bl = np.array([[x0, sh], [x0 - 6, sh * 0.55], [x0 - 17, 0]])
    t = np.linspace(0, 1, 40)[:, None]
    for p in (fl, bl):
        c = (1 - t) ** 2 * p[0] + 2 * (1 - t) * t * p[1] + t ** 2 * p[2]
        ax.plot(c[:, 0], c[:, 1], color=INK, lw=lw, solid_capstyle='round')
    ax.plot([x0, x0 + sd], [sh, sh], color=INK, lw=lw + 1.2, solid_capstyle='butt')
    st = np.array([[x0, sh], [x0 - 3, sh + 20], [x0 - 10, sh + 37]])
    c = (1 - t) ** 2 * st[0] + 2 * (1 - t) * t * st[1] + t ** 2 * st[2]
    ax.plot(c[:, 0], c[:, 1], color=INK, lw=lw, solid_capstyle='round')
    bb = np.array([[x0 - 13, sh + 26], [x0 - 7, sh + 35], [x0 - 9, sh + 42]])
    c = (1 - t) ** 2 * bb[0] + 2 * (1 - t) * t * bb[1] + t ** 2 * bb[2]
    ax.plot(c[:, 0], c[:, 1], color=INK, lw=lw + 2.2, solid_capstyle='round')
    if ledd == 'tapp':
        for xx in (x0 + 1.5, x0 + sd - 4.5):
            ax.add_patch(Rectangle((xx, sh - 4.5), 3, 3, fc='white', ec=INK, lw=0.6, zorder=5))
    elif ledd == 'bolt':
        for xx in (x0 + 3, x0 + sd - 3):
            ax.plot(xx, sh - 3, 'o', ms=3.2, mfc='white', mec=INK, mew=0.7, zorder=5)
    else:
        ax.text(x0 + sd / 2, sh - 3, '?', ha='center', va='top', fontsize=7, color=G4)


def fig8():
    fig = plt.figure(figsize=(W, 3.2))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 1.0], wspace=0.14, left=0.01, right=0.975, top=0.84, bottom=0.05)
    ax = fig.add_subplot(gs[0])
    tom(ax)
    xs = [21, 100, 179]
    for x0, sh, ledd in zip(xs, (37, 46, 45), ('?', 'tapp', 'bolt')):
        klismos(ax, x0, sh, ledd)
    ax.plot([-2, 244], [0, 0], color=INK, lw=0.8)
    ax.plot([-2, 244], [45, 45], color=G3, lw=0.7, ls='--', zorder=0)
    mono(ax, 86, 43.5, '45 cm', ha='center', va='top', color=G4)
    for x0, s in zip(xs, (L('vasemåleri\n400-talet f.Kr.', 'vase painting\n5th c. BC'), L('kring 1800', 'c. 1800'), L('1960-talet', '1960s'))):
        mono(ax, x0 + 22, -5, s, ha='center', va='top', linespacing=1.2)
    ax.text(112, 104, L('kjem att: sabelbein og boga ryggbrett', 'returns: sabre legs and curved back board'), ha='center', va='bottom', fontsize=8)
    for x0 in xs:
        pil(ax, (112 + (x0 - 100) * 0.45, 102), (x0 - 7, 90 if x0 != xs[0] else 81), lw=0.5, ms=5, col=G4)
    ax.text(-2, -27, L('tilpassa: setehøgda (stipla 45 cm)\nvarierer: samanføyingane (□ tapp, ○ bolt, ? ukjent)',
                       'adapted: seat height (dashed 45 cm)\nvaries: the joints (□ tenon, ○ bolt, ? unknown)'),
            ha='left', va='top', fontsize=7, linespacing=1.3)
    ax.set_xlim(-6, 248)
    ax.set_ylim(-44, 116)
    ax.set_aspect('equal')
    a1 = ax
    sg = gs[1].subgridspec(3, 2, wspace=0.08, hspace=0.22)
    t = np.linspace(0, 10, 400)
    t0 = 3.0
    s = np.clip(t - t0, 0, None)
    r_ = np.random.default_rng(4)
    noise = np.cumsum(r_.normal(0, 0.012, t.size))
    drift = np.where(t < t0, 0.95, 0.95 - 0.06 * s)
    att = np.where(t < t0, 0.95, 0.95 - 0.6 * np.exp(-s / 1.2))
    vekk = np.where(t < t0, 0.95, 0.35 - 0.025 * s)
    form = {(0, 0): drift, (0, 1): drift - 0.03, (1, 0): att, (1, 1): vekk, (2, 0): att, (2, 1): att}
    radn = [L('sverm', 'swarm'), L('kollektivt\nsjølv', 'collective\nself'), L('held seg\nsjølv', 'self-\nmaintaining')]
    koln = [L('institusjonen står', 'institution stands'), L('institusjonen fell', 'institution falls')]
    first = None
    for (i, j), y in form.items():
        a = fig.add_subplot(sg[i, j])
        if first is None:
            first = a
        a.plot(t, np.clip(y + noise * 0.6, 0.02, 1.0), color=INK, lw=1.0)
        a.axvline(t0, color=G2, lw=0.6, ls=':')
        a.set_ylim(0, 1.12)
        a.set_xlim(0, 10)
        a.set_xticks([])
        a.set_yticks([])
        a.spines['left'].set_visible(j == 0)
        if j == 0:
            a.set_ylabel(radn[i], rotation=0, ha='right', va='center', fontsize=8, labelpad=4, linespacing=1.1)
        if i == 0:
            a.set_title(koln[j], loc='left', fontsize=8, pad=3)
        if i == 2:
            a.set_xlabel(L('tid', 'time'), fontsize=7, labelpad=1, loc='right')
        if (i, j) == (0, 0):
            pille(a, t0, 0.22, L('samanbrot ved $t_0$', 'collapse at $t_0$'))
    rad(fig, [(a1, L('Gjenopplivinga som regenereringsforsøk', 'Revival as a regeneration experiment'), 'a'),
              (first, L('Tre lagnader etter eit samanbrot', 'Three fates after a collapse'), 'b')])
    return fig


def fig9():
    fig = plt.figure(figsize=(W, 4.4))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.35, 1.0], hspace=0.42, wspace=0.12, left=0.01, right=0.975, top=0.9, bottom=0.03)
    ax = fig.add_subplot(gs[0, :])
    tom(ax)
    pil(ax, (0.3, 0), (0.3, 1.75), lw=0.7)
    pil(ax, (0.3, 0), (0.3, -1.75), lw=0.7)
    pil(ax, (0.3, 0), (10.6, 0), lw=0.7)
    ax.text(0.3, 1.8, L('framtid', 'future'), ha='center', va='bottom', fontsize=8)
    ax.text(0.3, -1.8, L('fortid', 'past'), ha='center', va='top', fontsize=8)
    ax.text(10.6, -0.1, L('rom', 'space'), ha='right', va='top', fontsize=8)
    kjegle(ax, 1.75, 0, 1.05, 1.3)
    kjegle(ax, 3.8, 0, 1.15, 1.15)
    kjegle(ax, 5.95, 0, 1.15, 1.05)
    kjegle(ax, 8.55, 0, 1.75, 1.6)
    kjegle(ax, 4.25, 0, 0.22, 0.22, lw=0.7)
    kjegle(ax, 9.05, 0, 0.24, 0.26, lw=0.7)
    kjegle(ax, 9.65, 0, 0.24, 0.26, lw=0.7)
    for x, y, s, fs in ((1.75, 0.75, L('tre', 'tree'), 8), (3.65, 0.6, L('dyr', 'animal'), 8), (4.25, 0.28, L('celle', 'cell'), 7),
                        (5.95, 0.55, L('designar', 'designer'), 8), (8.4, 0.75, L('koloni', 'colony'), 8),
                        (9.35, 0.33, L('maur', 'ants'), 7)):
        ax.text(x, y, s, ha='center', va='bottom', fontsize=fs)
    pil(ax, (5.2, 1.55), (4.93, 0.38), rad_=0.25, lw=0.6, ms=6)
    ax.text(5.2, 1.58, L('overlapp', 'overlap'), ha='center', va='bottom', fontsize=7)
    pil(ax, (7.2, -1.45), (7.05, -0.25), rad_=-0.25, lw=0.6, ms=6)
    ax.text(7.2, -1.48, L('overlapp', 'overlap'), ha='center', va='top', fontsize=7)
    pil(ax, (4.6, -1.3), (4.3, -0.24), rad_=-0.2, lw=0.6, ms=6)
    ax.text(4.6, -1.33, L('innleiring', 'embedding'), ha='center', va='top', fontsize=7)
    ax.set_xlim(0, 10.8)
    ax.set_ylim(-2.0, 2.0)
    ax.set_aspect('equal')
    rad(fig, [(ax, L('Kjeglene ligg inne i kvarandre og over kvarandre', 'Cones nest inside and overlap one another'), 'a')])
    ax = fig.add_subplot(gs[1, 0])
    tom(ax)
    kjegle(ax, 0.9, 0, 0.55, 0.62)
    kjegle(ax, 2.45, 0, 0.55, 0.62)
    pil(ax, (1.2, 0.72), (2.15, 0.72), rad_=-0.35, lw=0.6, ms=6, hode='<|-|>')
    ax.text(1.68, 0.98, L('avvik delt', 'deviation shared'), ha='center', va='bottom', fontsize=7)
    pil(ax, (3.25, 0), (4.05, 0), lw=0.8)
    kjegle(ax, 5.7, 0, 1.45, 1.05, fc=G1, z=1)
    kjegle(ax, 5.15, 0, 0.5, 0.56)
    kjegle(ax, 6.25, 0, 0.5, 0.56)
    ax.text(5.7, 1.1, L('felles kjegle', 'shared cone'), ha='center', va='bottom', fontsize=7)
    ax.set_xlim(0, 7.3)
    ax.set_ylim(-1.15, 1.45)
    ax.set_aspect('equal')
    b1 = ax
    ax = fig.add_subplot(gs[1, 1])
    tom(ax)
    kjegle(ax, 1.5, 0, 1.3, 1.0, fc=G1, z=1)
    kjegle(ax, 1.75, 0, 0.32, 0.34)
    ax.text(1.75, 0.38, L('celle', 'cell'), ha='center', va='bottom', fontsize=7)
    pil(ax, (3.05, 0), (3.85, 0), lw=0.8)
    ax.text(3.45, 0.12, L('signalet brest', 'signal lost'), ha='center', va='bottom', fontsize=7)
    kjegle(ax, 5.3, 0, 0.32, 0.34, ls='--', ec=G3)
    kjegle(ax, 5.3, 0, 0.16, 0.17)
    ax.text(5.3, 0.42, L('kjegla krympar\ntil seg sjølv', 'the cone shrinks\nto itself'), ha='center', va='bottom', fontsize=7, linespacing=1.1)
    ax.set_xlim(0, 7.3)
    ax.set_ylim(-1.15, 1.45)
    ax.set_aspect('equal')
    rad(fig, [(b1, L('Binding: delt avvik gjev ei større kjegle', 'Binding: shared deviation, a larger cone'), 'b'),
              (ax, L('Frakopling: kjegla krympar', 'Decoupling: the cone shrinks'), 'c')])
    return fig


FIGURAR = {'figur1': fig1, 'figur2': fig2, 'figur3': fig3, 'figur4': fig4, 'figur5': fig5,
           'figur6': fig6, 'figur7': fig7, 'figur8': fig8, 'figur9': fig9}


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--fire-hundrear', required=True)
    ap.add_argument('--omarbeidd-skip', required=True)
    ap.add_argument('--helleristingar', required=True)
    ap.add_argument('--forsok', required=True)
    a = ap.parse_args()
    IMG1, SKIP, PETRO = a.fire_hundrear, a.omarbeidd_skip, str(pathlib.Path(a.helleristingar)) + '/'
    FORSOK = pathlib.Path(a.forsok)
    STYRKE = FORSOK / 'STYRKE.json'
    stil()
    for LANG in ('nn', 'en'):
        for namn, f in FIGURAR.items():
            lagre(f(), namn)
