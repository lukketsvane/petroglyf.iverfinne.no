"""Svart blekk: gjer kvar grå flate og strek i figur-PDF-ane svart, utan å røre geometrien.

Kvar figur har ein tabell: grå fyll eller strek -> svart, grå flater som skil ei gruppe -> svart omriss
(ring for markørar), gråtonekart -> svarte ruter med flate etter verdien. Lesne frå urørte kopiar i ORG.
"""
import pathlib, numpy as np, pikepdf
from pikepdf import Name, Operator, Dictionary, Array, PdfImage, String

PATH = {'m', 'l', 'c', 'v', 'y', 'h', 're'}
FILLP = {'f', 'F', 'f*', 'B', 'B*', 'b', 'b*'}
PAINT = FILLP | {'S', 's', 'n'}


def _op(name, *args):
    return (list(args), Operator(name))


def _mul(m, ctm):
    a, b, c, d, e, f = m
    return np.array([[a, b, 0], [c, d, 0], [e, f, 1]], float) @ ctm


def _stil(st):
    lw, dash, cap = st.get('lw', 0.5), st.get('dash', []), st.get('cap', 0)
    return [_op('q'), _op('gs', Name('/SvOpq')), _op('G', 0), _op('w', lw), _op('J', cap), _op('d', Array(dash), 0)]


def _hol(pdf, R, nm, cache, st):
    """Hol kopi av ein markør (Form XObject): fyll -> strek."""
    key = (nm, st.get('lw', 0.3))
    if key in cache:
        return cache[key]
    xo = R.XObject[nm]
    new = [_op('q'), _op('gs', Name('/SvOpq')), _op('G', 0), _op('w', st.get('lw', 0.3)), _op('d', Array([]), 0)]   # ugjennomsiktig strek: markørar utan kant har CA 0
    for a, o in pikepdf.parse_content_stream(xo):
        new.append(([], Operator('S')) if str(o) in FILLP else (a, o))
    new.append(_op('Q'))
    s = pikepdf.Stream(pdf, pikepdf.unparse_content_stream(new))
    for k in xo.keys():
        if k not in ('/Length', '/Filter', '/DecodeParms'):
            s[k] = xo[k]
    res = Dictionary(s.get('/Resources', Dictionary())); eg = Dictionary(res.get('/ExtGState', Dictionary()))
    eg[Name('/SvOpq')] = Dictionary(Type=Name.ExtGState, CA=1, ca=1); res[Name('/ExtGState')] = eg; s.Resources = res
    p = 2 * st.get('lw', 0.3); bb = [float(x) for x in xo.BBox]; s.BBox = Array([bb[0] - p, bb[1] - p, bb[2] + p, bb[3] + p])
    nn = Name(nm + 'h'); R.XObject[nn] = s; cache[key] = nn
    return nn


def _ruter(img_xo, ctm, n, vmax, fyll):
    """Gråtonekart (imshow, Greys, 0..vmax, n x n celler) -> svarte ruter med flate etter verdien."""
    import matplotlib
    a = np.asarray(PdfImage(img_xo).as_pil_image().convert('L')).astype(float); H, W = a.shape
    lut = np.array([matplotlib.colormaps['Greys'](t)[0] for t in np.linspace(0, 1, 256)]) * 255
    A, B_, C_, D, E, F = ctm[0, 0], ctm[0, 1], ctm[1, 0], ctm[1, 1], ctm[2, 0], ctm[2, 1]
    cw, ch = abs(A) / n, abs(D) / n; side_max = min(cw, ch) * fyll; out = [_op('q'), _op('g', 0)]; vals = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            u, v = (j + 0.5) / n, (i + 0.5) / n
            px = a[int(min(H - 1, (1 - v) * H)), int(min(W - 1, u * W))]
            t = float(np.linspace(0, 1, 256)[np.argmin(np.abs(lut - px))]); vals[i, j] = t * vmax
            if t <= 0:
                continue
            s = side_max * np.sqrt(min(t, 1.0)); sx, sy = s / abs(A), s / abs(D)   # teikna i einingsruta til biletet (cm-en gjeld)
            out.append(_op('re', float(u - sx / 2), float(v - sy / 2), float(sx), float(sy))); out.append(_op('f'))
    out.append(_op('Q'))
    return out, vals


def svart(src, dst, fill=None, stroke=None, ring=None, ring_gs=None, xo_ring=None, palett=False, ruter=None):
    """fill/stroke: {grå: ny grå}. ring: {grå fyll: stil} -> omriss (stil: lw, dash, cap); ring_gs: berre under denne ExtGState.
    xo_ring: {grå fyll: stil} for markørar (Form XObject) -> hole ringar. palett: grå i indekserte bilete -> svart.
    ruter: (n, vmax, fyll) -> gråtonekart byter til svarte ruter."""
    fill, stroke, ring, xo_ring = fill or {}, stroke or {}, ring or {}, xo_ring or {}
    pdf = pikepdf.open(src); pg = pdf.pages[0]; R = pg.Resources
    if '/ExtGState' not in R:
        R.ExtGState = Dictionary()
    R.ExtGState[Name('/SvOpq')] = Dictionary(Type=Name.ExtGState, CA=1, ca=1)
    out, st, ps, cache, logg = [], [{'g': 0.0, 'G': 0.0, 'gs': None, 'ctm': np.eye(3)}], None, {}, {'ring': 0, 'xo_ring': 0, 'ruter': []}
    for operands, op in pikepdf.parse_content_stream(pg):
        o = str(op); s = st[-1]
        if o == 'q':
            st.append(dict(s)); out.append((operands, op)); continue
        if o == 'Q':
            st.pop(); out.append((operands, op)); continue
        if o == 'cm':
            s['ctm'] = _mul([float(x) for x in operands], s['ctm'])
        elif o == 'gs':
            s['gs'] = str(operands[0])
        elif o == 'g':
            v = round(float(operands[0]), 3); s['g'] = v; out.append(([fill.get(v, v)], op)); continue
        elif o == 'G':
            v = round(float(operands[0]), 3); s['G'] = v; out.append(([stroke.get(v, v)], op)); continue
        if o in PATH and ps is None:
            ps = len(out)
        if o in PAINT:
            if o in FILLP and s['g'] in ring and (ring_gs is None or s['gs'] == ring_gs) and ps is not None:
                out[ps:ps] = _stil(ring[s['g']]); out.append(_op('S')); out.append(_op('Q')); ps = None; logg['ring'] += 1; continue
            ps = None
        if o == 'Do':
            xo = R.XObject[str(operands[0])]
            if str(xo.get('/Subtype')) == '/Form' and s['g'] in xo_ring:
                operands = [_hol(pdf, R, str(operands[0]), cache, xo_ring[s['g']])]; logg['xo_ring'] += 1
            elif str(xo.get('/Subtype')) == '/Image' and ruter is not None:
                ins, vals = _ruter(xo, s['ctm'], *ruter); out += ins; logg['ruter'].append(vals); continue
        out.append((operands, op))
    pg.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))
    if palett and '/XObject' in R:
        for k, xo in R.XObject.items():
            cs = xo.get('/ColorSpace')
            if str(xo.get('/Subtype')) == '/Image' and isinstance(cs, Array) and str(cs[0]) == '/Indexed':
                lk = bytearray(bytes(cs[3]))
                for i in range(0, len(lk), 3):
                    if lk[i] == lk[i + 1] == lk[i + 2] and 16 <= lk[i] <= 239:
                        lk[i:i + 3] = b'\x00\x00\x00'
                cs[3] = String(bytes(lk))
    used = {str(n) for a, o in pikepdf.parse_content_stream(pg) if str(o) == 'Do' for n in a}
    if '/XObject' in R:
        for k in list(R.XObject.keys()):
            if k not in used:
                del R.XObject[k]
    pdf.save(dst); return logg


# Tabellen: kva som skjer med det grå i kvar figur.
DOT = dict(lw=0.4, dash=[0.01, 1.0], cap=1)
TABELL = {
    '00-hogd-om': dict(fill={0.7: 0}),
    '12-alle-omarbeidingane': dict(fill={0.72: 0}),
    '23-sirkelen': dict(fill={0.58: 0, 0.6: 0}),
    '24-mennesket': dict(fill={0.45: 0}, stroke={0.45: 0}),
    '22-grammatikken': dict(fill={0.3: 0, 0.75: 0}, stroke={0.3: 0, 0.7: 0}, palett=True),
    '25-samansetjingar': dict(fill={0.62: 0}, ring={0.62: dict(lw=0.5)}),
    '18-fangstbatane': dict(fill={0.72: 0}, ring={0.72: dict(lw=0.35)}, xo_ring={0.72: dict(lw=0.35)}),
    '10-fotavtrykket': dict(fill={0.93: 1, 0.55: 0, 0.6: 0}, stroke={0.55: 0, 0.6: 0}, xo_ring={0.55: dict(lw=0.25), 0.6: dict(lw=0.25)}),
    '26-trinnet': dict(fill={0.45: 0, 0.15: 0, 0.7: 0}, stroke={0.45: 0, 0.15: 0, 0.7: 0, 0.6: 0},
                       ring={0.15: dict(lw=0.45), 0.45: dict(lw=0.45, dash=[2.2, 1.4]), 0.7: DOT}, ring_gs='/A3'),
    '16-hjornet-i-tre-landskap': dict(ruter=(7, 0.30, 0.9)),
    '02-formrommet': dict(fill={0.45: 0}, stroke={0.5: 0, 0.45: 0}),
    '03-skipet-veks-i-lengda': dict(stroke={0.35: 0}),
    '05-slag-ramme-retning': dict(stroke={0.35: 0}),
    '28-stamnane': dict(stroke={0.55: 0, 0.75: 0}),
}
