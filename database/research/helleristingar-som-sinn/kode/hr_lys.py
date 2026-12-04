
for _f in ('LiberationSans-Regular.ttf', 'LiberationSans-Bold.ttf', 'LiberationSansNarrow-Bold.ttf'):
    fm.fontManager.addfont('/usr/share/fonts/truetype/liberation/' + _f)
apply_figure_style(font='Liberation Sans', sizes=(9, 8, 7))
WHITE, GREY, DIM, TEAL, ORANGE, PINK, GREEN, BLUE = '#000000', '#4d4d4d', '#8c8c8c', '#000000', '#000000', '#000000', '#4d4d4d', '#c4c4c4'
plt.rcParams.update({'figure.facecolor': 'white', 'axes.facecolor': 'white', 'savefig.facecolor': 'white', 'savefig.bbox': 'standard', 'text.color': WHITE,
    'axes.edgecolor': GREY, 'axes.labelcolor': GREY, 'xtick.color': GREY, 'ytick.color': GREY, 'axes.titlecolor': WHITE, 'savefig.dpi': 400})
CAPS = dict(family='Liberation Sans Narrow', weight='bold')
def hexrgb(c): c = c.lstrip('#'); return [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
def rgba(mask, color=WHITE, alpha=1.0):
    m = mask.astype(np.float32); m = m / 255 if m.max() > 1 else m
    out = np.zeros(m.shape + (4,), np.float32); out[..., :3] = hexrgb(color); out[..., 3] = m * alpha; return out
def crop(mask, pad=2):
    ys, xs = np.where(mask > 0)
    return mask if len(xs) == 0 else mask[max(ys.min() - pad, 0):ys.max() + pad + 1, max(xs.min() - pad, 0):xs.max() + pad + 1]
def ink(i, R=420): return crop(rast(int(i), R, 1))
def put(ax, img, cx, cy, w=None, h=None, color=WHITE, alpha=1.0, z=3):
    H_, W_ = img.shape[:2]
    if w is None: w = h * W_ / H_
    hh = w * H_ / W_
    if h is not None and hh > h: hh = h; w = h * W_ / H_
    ax.imshow(rgba(img, color, alpha) if img.ndim == 2 else img, extent=[cx - w / 2, cx + w / 2, cy + hh / 2, cy - hh / 2], interpolation='antialiased', zorder=z, aspect='auto')
    return w, hh
def nb(v, d=2): return f'{v:.{d}f}'.replace('.', ',').replace('-', '−')
def check(fig, path, final_w=7.2, min_pt=7):
    """rule 8.1 and 8.2: bounding-box check, then whole picture and panel crops into the scratch folder"""
    scratch = pathlib.Path(os.environ.get('CS_WORKDIR', '.')).absolute() / '.cache'; scratch.mkdir(parents=True, exist_ok=True)
    found = render_check(fig, final_width_in=final_w, min_pt=min_pt, bbox_inches=None); findings = {k: v for k, v in found.items() if v}
    saved_dpi = round(Image.open(path).info.get('dpi', (0,))[0], 1) or 400; saved_w = round(Image.open(path).size[0] / saved_dpi, 2)
    print(f'layout check: {saved_w} in wide (target {final_w} in);', f'found {findings}' if findings else 'not checked' if () in found.values() else 'nothing found')
    for stale in (*scratch.glob('whole.png'), *scratch.glob('crop_*.png')): stale.unlink(missing_ok=True)
    im = Image.open(path); w = round(final_w * 100); im.resize((w, round(im.height * w / im.width))).save(scratch / 'whole.png')
    for letter, box in panel_crops(fig, dpi=saved_dpi, bbox_inches=None).items(): Image.open(path).crop(box).save(scratch / f'crop_{letter}.png')
    print('saved in scratch: whole.png', *sorted(p.name for p in scratch.glob('crop_*.png')))

BG, PANEL, TRACK = 'white', '#f0f0f0', '#e2e2e2'
