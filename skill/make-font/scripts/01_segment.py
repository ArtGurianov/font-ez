import numpy as np, cv2, pickle
from PIL import Image
import sys, os; sys.path.insert(0, os.getcwd())   # cfg.py lives in the working dir
from cfg import *

im = Image.open(SRC).convert('RGB')
LUM = np.array(im).astype(int).max(axis=2)
SIG = (255 - LUM) if INVERT else LUM      # must agree with stage 0's calibration
mask = (SIG > THRESH).astype(np.uint8)
H, W = mask.shape

# ---------- components ----------
def components(m):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a < MIN_AREA: continue
        out.append(dict(x=int(x), y=int(y), w=int(w), h=int(h), a=int(a),
                        pix=(lab[y:y+h, x:x+w] == i).astype(np.uint8)))
    return out

comps = components(mask)
if not comps:
    sys.exit(f"no components found at THRESH={THRESH} — cfg.py may have been "
             f"hand-edited with a bad THRESH/INVERT; rerun 00_calibrate.py")
# Same relative floor as 00_calibrate.py's med_h, not a fixed pixel count —
# an absolute floor here disagreed with stage 0 on low-resolution sheets and
# could go NaN when every component was under it.
all_h = [c['h'] for c in comps]
med_h = float(np.median([h for h in all_h if h > 0.3*np.median(all_h)]))

# ---------- de-merge vertically fused components ----------
def demerge(c):
    """Split a component that spans two text lines at its narrowest waist."""
    rows = c['pix'].sum(axis=1)
    lo, hi = int(c['h'] * 0.35), int(c['h'] * 0.65)
    band = rows[lo:hi]
    k = lo + int(np.argmin(band))
    top = dict(c); bot = dict(c)
    top['pix'] = c['pix'][:k]; top['h'] = k
    bot['pix'] = c['pix'][k:]; bot['h'] = c['h'] - k; bot['y'] = c['y'] + k
    res = []
    for p in (top, bot):
        ys, xs = np.nonzero(p['pix'])
        if len(ys) < 8: continue
        p['pix'] = p['pix'][ys.min():ys.max()+1, xs.min():xs.max()+1]
        p['y'] += int(ys.min()); p['x'] += int(xs.min())
        p['h'] = p['pix'].shape[0]; p['w'] = p['pix'].shape[1]
        p['a'] = int(p['pix'].sum())
        res.append(p)
    return res

fixed = []
for c in comps:
    if c['h'] > med_h * DEMERGE:
        parts = demerge(c)
        print(f"de-merged blob at x={c['x']} y={c['y']} h={c['h']} -> "
              f"{[(p['y'], p['h']) for p in parts]}")
        fixed.extend(parts)
    else:
        fixed.append(c)
comps = fixed
print("components after de-merge:", len(comps))

# ---------- assign to lines by nearest line centre ----------
for c in comps:
    cy = c['y'] + c['h'] / 2
    c['line'] = min(LINES, key=lambda L: abs(cy - L[1]))[0]

for tag, _, chars in LINES:
    got = sum(1 for c in comps if c['line'] == tag)
    print(f"line {tag}: {got:3d} components for {len(chars):3d} characters")

# ---------- agglomerate components into characters ----------
def affinity(g1, g2, wmax):
    """Higher = more likely the same character. Gap-based so it catches
    side-by-side pieces like the two halves of Ы, but a merge that would
    produce an implausibly wide group is rejected — that guards against
    fusing two touching neighbours such as С and Т."""
    gap = g2['x'] - (g1['x'] + g1['w'])
    merged_w = max(g1['x']+g1['w'], g2['x']+g2['w']) - min(g1['x'], g2['x'])
    penalty = 1e6 if merged_w > wmax else 0
    return -gap - penalty

def group_line(cs, n_target):
    wmax = np.percentile([c['w'] for c in cs], 90) * WIDTH_GUARD
    groups = [dict(members=[c], x=c['x'], w=c['w']) for c in sorted(cs, key=lambda c: c['x'])]
    while len(groups) > n_target:
        best, bi = -1e9, None
        for i in range(len(groups) - 1):
            s = affinity(groups[i], groups[i+1], wmax)
            if s > best: best, bi = s, i
        g = groups[bi]; h = groups[bi+1]
        merged = dict(members=g['members'] + h['members'])
        merged['x'] = min(g['x'], h['x'])
        merged['w'] = max(g['x']+g['w'], h['x']+h['w']) - merged['x']
        groups[bi:bi+2] = [merged]
    return groups

glyphs = {}
for tag, _, chars in LINES:
    cs = [c for c in comps if c['line'] == tag]
    gs = group_line(cs, len(chars))
    for ch, g in zip(chars, gs):
        ms = g['members']
        x0 = min(m['x'] for m in ms); x1 = max(m['x']+m['w'] for m in ms)
        y0 = min(m['y'] for m in ms); y1 = max(m['y']+m['h'] for m in ms)
        canvas = np.zeros((y1-y0, x1-x0), np.uint8)
        for m in ms:
            canvas[m['y']-y0:m['y']-y0+m['h'], m['x']-x0:m['x']-x0+m['w']] |= m['pix']
        glyphs[ch] = dict(char=ch, line=tag, x=x0, y=y0, w=x1-x0, h=y1-y0,
                          nparts=len(ms), pix=canvas)

print("total glyphs:", len(glyphs))
multi = {k: v['nparts'] for k, v in glyphs.items() if v['nparts'] > 1}
print("multi-part glyphs:", multi)

with open(GLYPHS_PKL, 'wb') as f:
    pickle.dump(glyphs, f)
