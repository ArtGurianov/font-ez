import pickle, numpy as np, cv2, potrace, unicodedata
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
# no ReverseContourPen: after the y-flip in to_font() the winding is already
# correct — adding one re-inverts it (gotcha #2).

import sys, os; sys.path.insert(0, os.getcwd())   # cfg.py lives in the working dir
from cfg import *

G = pickle.load(open(GLYPHS_PKL,'rb'))


# ---------------------------------------------------------------- metrics
def ink_extent(pix, frac=INK_FRAC):
    """Robust top/bottom: the y where `frac` of ink mass lies beyond.
    Thin drips and spikes barely register, solid stems do."""
    rows = pix.sum(axis=1).astype(float)
    tot = rows.sum()
    cum = 0.0
    top = 0
    for k in range(len(rows)):
        cum += rows[k]
        if cum >= frac*tot: top = k; break
    cum = 0.0
    bot = len(rows)-1
    for k in range(len(rows)-1, -1, -1):
        cum += rows[k]
        if cum >= frac*tot: bot = k; break
    return top, bot

for ch, g in G.items():
    t, b = ink_extent(g['pix'])
    g['rt'] = g['y'] + t          # robust top, sheet coords
    g['rb'] = g['y'] + b          # robust bottom, sheet coords

# character classes are derived from LINES so a different sheet needs no edits
LINE_CHARS = {tag: chars for tag, _, chars in LINES}
LATIN_UC   = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
CYR_UC     = set("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ")
DIGITS     = set("0123456789")
LAT_LC     = set("abcdefghijklmnopqrstuvwxyz")
CYR_LC     = set("абвгдеёжзийклмнопрстуфхцчшщъыьэюя")
PUNCT      = set(".,:;!?'\"()[]{}+-=/&@#$%_")


# line-level baseline (non-descenders only)
line_base = {}
for tag in set(g['line'] for g in G.values()):
    members = [g for g in G.values() if g['line'] == tag and g['char'] not in PUNCT
               and g['char'] not in LAT_DESC and g['char'] not in CYR_DESC]
    if members:
        line_base[tag] = float(np.median([g['rb'] for g in members]))

# classify + h_above
for ch, g in G.items():
    if ch in PUNCT:
        g['cls'] = 'PUNCT'; continue
    desc = ch in LAT_DESC or ch in CYR_DESC
    g['desc'] = desc
    g['base'] = g['rb'] if not desc else None
    if ch in LATIN_UC or ch in CYR_UC:  g['cls'] = 'CAP'
    elif ch in DIGITS:                  g['cls'] = 'CAP'
    elif ch in CYR_LC:                  g['cls'] = 'CYRLC'
    elif ch in LAT_LC:                  g['cls'] = 'LATLC'
    else:
        cat = unicodedata.category(ch)
        if cat[0] in ('P', 'S'):
            print(f"warning: {ch!r} ({cat}) has no punctuation spec; "
                  f"it will be measured as a letter")
        g['cls'] = 'LATLC'

# provisional h_above for non-descenders, to split LATLC into x-height / ascender
for ch, g in G.items():
    if g['cls'] in ('PUNCT',) or g.get('desc'): continue
    g['hab'] = g['base'] - g['rt']

lat_core = [g['hab'] for g in G.values() if g['cls']=='LATLC' and not g.get('desc')]
if lat_core:
    med_lat = float(np.median(lat_core))
    for ch, g in G.items():
        if g['cls']=='LATLC' and not g.get('desc') and g['hab'] > ASC_SPLIT*med_lat:
            g['cls'] = 'LATASC'

# class targets
targets = {}
for cls in ('CAP','LATLC','LATASC','CYRLC'):
    vals = [g['hab'] for g in G.values() if g['cls']==cls and not g.get('desc')]
    if vals: targets[cls] = float(np.median(vals))
# descenders inherit the core height of their script, when that script is on the sheet
if 'LATLC' in targets: targets['LATDESC'] = targets['LATLC']
if 'CYRLC' in targets: targets['CYRDESC'] = targets['CYRLC']

def core_for(ch):
    """Fallback chain for a descender's core height: own script's measured
    core -> the other script's -> a fraction of CAP. Single-script and
    caps-only sheets are advertised inputs, so this must always resolve."""
    own = 'LATLC' if ch in LAT_DESC else 'CYRLC'
    other = 'CYRLC' if own == 'LATLC' else 'LATLC'
    if own in targets: return targets[own]
    if other in targets:
        print(f"note: {ch!r} descender height falls back to {other} core (no {own} on this sheet)")
        return targets[other]
    print(f"note: {ch!r} descender height falls back to 0.72 x CAP (no lowercase on this sheet)")
    return targets['CAP'] * 0.72

for ch, g in G.items():
    if g['cls']=='PUNCT': continue
    if g.get('desc'):
        core = core_for(ch)
        g['base'] = g['rt'] + core          # infer baseline from the top
        g['hab']  = core
        g['tgt']  = core
    else:
        g['tgt'] = targets[g['cls']]

if 'CAP' in targets:
    CAP_PX = targets['CAP']
else:
    lc_core = targets.get('LATLC', targets.get('CYRLC'))
    if lc_core is None:
        sys.exit("no caps, digits or lowercase glyphs found — cannot establish a scale reference")
    print("note: CAP_PX falls back to lowercase core / 0.72 (no caps/digits on this sheet)")
    CAP_PX = lc_core / 0.72
K = CAP / CAP_PX                            # sheet px -> font units

if 'LATLC' in targets:
    XH_PX = targets['LATLC']
elif 'CYRLC' in targets:
    XH_PX = targets['CYRLC']
    print("note: XH_PX falls back to CYRLC core (no Latin lowercase on this sheet)")
else:
    XH_PX = CAP_PX * 0.72
    print("note: XH_PX falls back to 0.72 x CAP (no lowercase on this sheet)")

def _fmt(v): return f"{v:.1f}px" if v is not None else "n/a"
print(f"cap height {CAP_PX:.1f}px  x-height {_fmt(targets.get('LATLC'))}  "
      f"latin asc {_fmt(targets.get('LATASC'))}  cyr lc {_fmt(targets.get('CYRLC'))}")

# size + baseline correction, damped
for ch, g in G.items():
    if g['cls']=='PUNCT':
        g['s'] = 1.0; g['dy'] = 0.0; continue
    r  = g['hab'] / g['tgt']
    rp = 1 + KEEP*(r - 1)                   # keep 30% of the size deviation
    g['s'] = rp / r
    delta = g['base'] - line_base[g['line']]
    g['dy'] = -KEEP * delta * K             # keep 30% of the baseline drift

# ---------------------------------------------------------------- punctuation
XH   = XH_PX * K
AXIS = XH/2
# (bottom, top) vertical targets in font units.
#   both given  -> scale uniformly to fit that span exactly
#   one given   -> keep the drawn size, anchor that edge
#   'axis'      -> keep the drawn size, centre on the maths axis
BR = (-0.08*CAP, 1.03*CAP)
PUNCT_SPEC = {
    '.': (0, None),            ',': (-0.25*CAP, None),
    ':': (0, XH),              ';': (-0.25*CAP, XH),
    '!': (0, CAP),             '?': (0, CAP),
    "'": (None, CAP),          '"': (None, CAP),
    '(': BR, ')': BR, '[': BR, ']': BR, '{': BR, '}': BR,
    '+': 'axis', '-': 'axis', '=': 'axis',
    '/': (-0.10*CAP, 1.02*CAP),
    '&': (0, CAP),             '@': (0, CAP),
    '#': (-0.02*CAP, 1.02*CAP),
    '$': (-0.03*CAP, 1.03*CAP),
    '%': (0, CAP),
    '_': (None, -0.08*CAP),
}
assert set(PUNCT_SPEC) == PUNCT, f"PUNCT/PUNCT_SPEC out of sync: {set(PUNCT_SPEC) ^ PUNCT}"

# ---------------------------------------------------------------- tracing
def trace(g):
    pix = np.pad(g['pix'], 2, constant_values=0)
    h, w = pix.shape
    big = cv2.resize(pix*255, (w*UP, h*UP), interpolation=cv2.INTER_CUBIC)
    big = cv2.GaussianBlur(big, (0,0), UP*BLUR)
    big = (big > 127).astype(np.uint8)
    bm = potrace.Bitmap(~big.astype(bool))   # potracer treats 0 as foreground
    path = bm.trace(turdsize=int(UP*UP*1.5), alphamax=ALPHAMAX, opttolerance=OPTTOL)
    # back to sheet px, origin at the glyph's own (x,y) minus the 2px pad
    out = []
    for curve in path:
        pts = [('m', (curve.start_point.x/UP - 2, curve.start_point.y/UP - 2))]
        for seg in curve:
            if seg.is_corner:
                pts.append(('l', (seg.c.x/UP - 2, seg.c.y/UP - 2)))
                pts.append(('l', (seg.end_point.x/UP - 2, seg.end_point.y/UP - 2)))
            else:
                pts.append(('c', ((seg.c1.x/UP - 2, seg.c1.y/UP - 2),
                                  (seg.c2.x/UP - 2, seg.c2.y/UP - 2),
                                  (seg.end_point.x/UP - 2, seg.end_point.y/UP - 2))))
        out.append(pts)
    return out

for ch, g in G.items():
    g['path'] = trace(g)

# ---------------------------------------------------------------- placement
def bbox_of(path):
    xs, ys = [], []
    for c in path:
        for kind, p in c:
            if kind == 'c':
                for q in p: xs.append(q[0]); ys.append(q[1])
            else:
                xs.append(p[0]); ys.append(p[1])
    return min(xs), min(ys), max(xs), max(ys)

for ch, g in G.items():
    x0, y0, x1, y1 = bbox_of(g['path'])
    g['bb'] = (x0, y0, x1, y1)
    if g['cls'] != 'PUNCT':
        # baseline in local crop coords
        g['baseline_local'] = g['base'] - g['y']
        g['sx'] = g['s'] * K
        g['sy'] = g['s'] * K
        g['oy'] = g['dy']
    else:
        spec = PUNCT_SPEC[ch]
        h_units = (y1 - y0) * K                 # drawn height at the global scale
        if spec == 'axis':
            s_p = 1.0
            bottom = AXIS - h_units/2
        else:
            bot, top = spec
            if bot is not None and top is not None:
                s_p = (top - bot) / h_units
                bottom = bot
            elif bot is not None:
                s_p = 1.0; bottom = bot
            else:
                s_p = 1.0; bottom = top - h_units
        g['sx'] = K * s_p
        g['sy'] = K * s_p
        g['baseline_local'] = y1
        g['oy'] = bottom

# ---------------------------------------------------------------- to font units
def to_font(g):
    x0, y0, x1, y1 = g['bb']
    sx, sy = g['sx'], g['sy']
    base = g.get('baseline_local', y1)
    sbv = SB*CAP*(ROUND_SB if g['char'] in ROUNDISH else 1.0)
    lsb = round(sbv)
    def T(p):
        return ((p[0]-x0)*sx + lsb, (base - p[1])*sy + g['oy'])
    out = []
    for c in g['path']:
        out.append([(k, T(p) if k != 'c' else tuple(T(q) for q in p)) for k, p in c])
    width = round((x1-x0)*sx + 2*lsb)
    return out, width

for ch, g in G.items():
    g['fpath'], g['width'] = to_font(g)

# ---------------------------------------------------------------- glyph names
def gname(ch):
    special = {'.':'period', ',':'comma', ':':'colon', ';':'semicolon',
               '!':'exclam', '?':'question', "'":'quotesingle', '"':'quotedbl',
               '(':'parenleft', ')':'parenright', '[':'bracketleft',
               ']':'bracketright', '{':'braceleft', '}':'braceright',
               '+':'plus', '-':'hyphen', '=':'equal', '/':'slash',
               '&':'ampersand', '@':'at', '#':'numbersign', '$':'dollar',
               '%':'percent', '_':'underscore'}
    if ch in special: return special[ch]
    if ch.isascii() and ch.isalpha(): return ch
    if ch.isdigit(): return {'0':'zero','1':'one','2':'two','3':'three','4':'four',
                             '5':'five','6':'six','7':'seven','8':'eight','9':'nine'}[ch]
    return 'uni%04X' % ord(ch)

# A HOMOGLYPH mapping is only valid when its Latin target is itself drawn on
# the sheet (i.e. present in G). Decide validity against G — not against the
# glyphset being built below — so it doesn't depend on iteration order; an
# invalid mapping must not cost the Cyrillic character its own outline.
valid_homoglyph = {cy: la for cy, la in HOMOGLYPH.items() if la in G}
for cy, la in HOMOGLYPH.items():
    if cy not in valid_homoglyph:
        print(f"warning: HOMOGLYPH {cy}->{la} skipped ({la} not on the sheet); "
              f"{cy} keeps its own drawn outline")

order = ['.notdef', 'space']
glyphset, widths, cmap = {}, {'.notdef':560, 'space':SPACE_ADV}, {32:'space'}

pen = TTGlyphPen(None); glyphset['.notdef'] = pen.glyph()
pen = TTGlyphPen(None); glyphset['space']   = pen.glyph()

for ch, g in sorted(G.items(), key=lambda kv: ord(kv[0])):
    if ch in valid_homoglyph:  continue
    n = gname(ch); order.append(n)
    tp = TTGlyphPen(None); cp = Cu2QuPen(tp, max_err=CU2QU_ERR)
    for c in g['fpath']:
        started = False
        for kind, p in c:
            if kind == 'm': cp.moveTo(p); started = True
            elif kind == 'l': cp.lineTo(p)
            else: cp.curveTo(*p)
        if started: cp.closePath()
    glyphset[n] = tp.glyph()
    widths[n] = g['width']
    cmap[ord(ch)] = n

for cy, la in valid_homoglyph.items():
    cmap[ord(cy)] = gname(la)
cmap[160] = 'space'
print(f"outlines: {len(glyphset)}   codepoints mapped: {len(cmap)}   "
      f"shared via homoglyph: {len(valid_homoglyph)}")

# ---------------------------------------------------------------- assemble
allys = []
for ch, g in G.items():
    for c in g['fpath']:
        for k, p in c:
            allys += [q[1] for q in p] if k=='c' else [p[1]]
YMAX, YMIN = int(max(allys))+10, int(min(allys))-10
print("ink extremes:", YMIN, YMAX)

fb = FontBuilder(UPEM, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(cmap)
fb.setupGlyf(glyphset)
fb.setupHorizontalMetrics({n: (widths.get(n, 600), 0) for n in order})
fb.setupHorizontalHeader(ascent=YMAX, descent=YMIN, lineGap=0)
fb.setupNameTable({
    "familyName": FAMILY, "styleName": STYLE,
    "uniqueFontIdentifier": f"{PSNAME}-{VERSION}",
    "fullName": FULLNAME, "psName": PSNAME,
    "version": f"Version {VERSION}",
})
fb.setupOS2(sTypoAscender=YMAX, sTypoDescender=YMIN, sTypoLineGap=0,
            usWinAscent=YMAX, usWinDescent=abs(YMIN),
            sxHeight=int(XH), sCapHeight=CAP, fsType=0)
fb.setupPost(isFixedPitch=0)
fb.font['head'].unitsPerEm = UPEM
fb.save(BASE_TTF)
print("TTF written")
