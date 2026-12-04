
def plate(W, H):
    fig = plt.figure(figsize=(7.2, 7.2 * H / W)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis('off'); return fig, ax
def Tx(ax, x, y, s, size=8, color=GREY, ha='left', va='baseline', caps=False, bold=False, **k):
    f = dict(CAPS) if caps else (dict(fontweight='bold') if bold else {}); return ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, **f, **k)
def arrow(ax, p, q, color=GREY, lw=1.1, rad=0.0, ms=9, z=2):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle='-|>', mutation_scale=ms, lw=lw, color=color, connectionstyle=f'arc3,rad={rad}', zorder=z, shrinkA=0, shrinkB=0))
def glow(ax, mask, cx, cy, w, color=TEAL, sig=10, a=0.75):
    m = np.pad(mask.astype(np.float32) / 255, 60); g = np.clip(gaussian_filter(m, sig) * 2.2, 0, 1); put(ax, g, cx, cy, w * m.shape[1] / mask.shape[1], color=color, alpha=a, z=2)
