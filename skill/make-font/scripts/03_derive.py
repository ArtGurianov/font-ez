from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.misc.transform import Transform
import math
import sys, os; sys.path.insert(0, os.getcwd())   # cfg.py lives in the working dir
from cfg import *

f = TTFont(BASE_TTF)
glyf, hmtx, gsx = f['glyf'], f['hmtx'], f.getGlyphSet()
XH = int(f['OS/2'].sxHeight)
AXIS = XH//2
order = f.getGlyphOrder()[:]
cmap = f.getBestCmap()

def bbox(n):
    g = glyf[n]; g.recalcBounds(glyf)
    return g.xMin, g.yMin, g.xMax, g.yMax

def add(name, draws, width, codes):
    """draws = list of (source glyph, Transform)"""
    pen = TTGlyphPen(gsx)
    for src, tr in draws:
        gsx[src].draw(TransformPen(pen, tr))
    glyf[name] = pen.glyph()
    hmtx[name] = (int(width), 0)
    if name not in order: order.append(name)
    for c in codes: cmap[c] = name
    return name

# ---- visible .notdef so missing characters are obvious instead of invisible
pen = TTGlyphPen(gsx)
def rect(p, x0, y0, x1, y1):
    p.moveTo((x0,y0)); p.lineTo((x0,y1)); p.lineTo((x1,y1)); p.lineTo((x1,y0)); p.closePath()
rect(pen, 60, 0, 500, CAP)                     # outer, clockwise
pen.moveTo((130,70)); pen.lineTo((430,70)); pen.lineTo((430,CAP-70)); pen.lineTo((130,CAP-70)); pen.closePath()
glyf['.notdef'] = pen.glyph(); hmtx['.notdef'] = (560, 0)

# Derivations below each require a source glyph that may not be on every
# sheet (alphabet-only and single-punctuation sheets are advertised inputs).
# A missing source is skipped rather than crashing — guarding just the first
# read isn't enough, since a plain cmap-remap onto a name that was never
# built would instead crash later at f.save() during cmap compile.
skipped = []

# ---- dashes and guillemets, both derived from the hyphen
if 'hyphen' in order:
    hx0, hy0, hx1, hy1 = bbox('hyphen')
    hw = hx1 - hx0
    for nm, target, codes in [('endash', 500, [0x2013]), ('emdash', 1000, [0x2014])]:
        sx = target / hw
        lsb = 30 if nm == 'emdash' else 38
        add(nm, [('hyphen', Transform(sx, 0, 0, 1, -hx0*sx + lsb, 0))], target + 2*lsb, codes)
    # figure dash / minus sign / non-breaking + soft hyphen reuse the hyphen itself
    for c in (0x2212, 0x2011, 0x00AD):
        cmap[c] = 'hyphen'

    # guillemets, built from the hyphen rotated into chevron arms. Deriving
    # them from the slash squashed the stroke and came out too light; the
    # hyphen is a thick bar, so rotating it keeps the stem weight.
    hcy = (hy0+hy1)/2
    ARM_W, HALF, GAP = 140, 172, 122
    MID = AXIS
    L   = math.hypot(ARM_W, HALF)
    ANG = math.atan2(HALF, ARM_W)
    sxA = L / hw                       # stretch the bar to arm length
    syA = 0.55                         # thickness, tuned to match stem weight

    def arm(vx, vy, theta):
        return Transform().translate(vx, vy).rotate(theta).scale(sxA, syA)\
                          .translate(-hx0, -hcy)

    def chevron(px, point_left):
        if point_left:
            v = (px, MID)
            return [('hyphen', arm(*v,  ANG)), ('hyphen', arm(*v, -ANG))]
        v = (px + ARM_W, MID)
        return [('hyphen', arm(*v, math.pi-ANG)), ('hyphen', arm(*v, math.pi+ANG))]

    for nm, left, codes in [('guillemotleft', True, [0x00AB]),
                            ('guillemotright', False, [0x00BB])]:
        draws = chevron(38, left) + chevron(38+GAP, left)
        add(nm, draws, ARM_W + GAP + 76, codes)
else:
    skipped.append("endash, emdash, minus/figure-dash/non-breaking/soft-hyphen "
                    "remaps, guillemets (no hyphen on the sheet)")

# ---- ellipsis and bullet, both derived from the period
if 'period' in order:
    pa = hmtx['period'][0]
    px0, py0, px1, py1 = bbox('period')
    add('ellipsis',
        [('period', Transform(1,0,0,1, i*pa, 0)) for i in range(3)],
        pa*3, [0x2026])

    ps = 1.45
    pcy = (py0+py1)/2
    add('bullet', [('period', Transform(ps,0,0,ps, 0, AXIS - pcy*ps))],
        (px1-px0)*ps + 2*40, [0x2022])
else:
    skipped.append("ellipsis, bullet (no period on the sheet)")

# ---- typographic quotes reuse the straight ones
if 'quotesingle' in order:
    for c in (0x2018, 0x2019, 0x201A): cmap[c] = 'quotesingle'
else:
    skipped.append("curly/low-9 single quotes (no quotesingle on the sheet)")

if 'quotedbl' in order:
    for c in (0x201C, 0x201D, 0x201E): cmap[c] = 'quotedbl'
else:
    skipped.append("curly/low-9 double quotes (no quotedbl on the sheet)")

f.setGlyphOrder(order)
for t in f['cmap'].tables: t.cmap = cmap

# ---- hmtx left sidebearing: to_font() in 02_build.py shifts every contour
# right by lsb, so glyf xMin should equal hmtx lsb, but every hmtx write so
# far (base build and this stage's derivations) recorded 0. Fix once here,
# after every glyph in both scripts exists and before the font is saved.
for n in order:
    g = glyf[n]; g.recalcBounds(glyf)
    aw, _ = hmtx[n]
    hmtx[n] = (aw, getattr(g, 'xMin', 0) if g.numberOfContours else 0)

f.save(BASE_TTF)
print("glyphs now:", len(order), " codepoints:", len(cmap))
print("added:", [n for n in order if n in
      ('endash','emdash','ellipsis','bullet','guillemotleft','guillemotright')])
if skipped:
    print("skipped derivations (source glyph not on the sheet):")
    for s in skipped: print(f"  - {s}")
