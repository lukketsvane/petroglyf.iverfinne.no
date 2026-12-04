import numpy as np, cv2, matplotlib.pyplot as plt
def ark_titlar(ids, navn, titlar=None, ncol=10, px=110):
    nr = max(1, int(np.ceil(len(ids) / ncol))); fig, axs = plt.subplots(nr, ncol, figsize=(ncol * 1.15, nr * 1.3))
    for a in np.ravel(axs): a.axis('off')
    for n_, i in enumerate(ids):
        a = np.ravel(axs)[n_]; a.imshow(255 - rast(int(i), px), cmap='gray', vmin=0, vmax=255)
        a.set_title(f'{n_}' + (f' {titlar[n_]}' if titlar is not None else ''), fontsize=8, pad=1)
    fig.tight_layout(pad=0.3); fig.savefig(CACHE / 'prev' / navn, dpi=70); plt.close(fig)
def rundform(i, S=96):
    m = (rast(i, S) > 0).astype(np.uint8); cs, hi = cv2.findContours(m, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    if not cs: return None
    o = max(range(len(cs)), key=lambda k: cv2.contourArea(cs[k])); A = cv2.contourArea(cs[o]); P = cv2.arcLength(cs[o], True)
    if A < 50: return None
    (w, h) = cv2.minAreaRect(cs[o])[1]; asp = max(w, h) / max(min(w, h), 1); circ = 4 * np.pi * A / max(P * P, 1)
    hull = cv2.contourArea(cv2.convexHull(cs[o])); sol = A / max(hull, 1); ink = m.sum() / max(A, 1)
    return asp, circ, sol, ink
