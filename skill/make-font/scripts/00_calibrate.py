"""
Stage 0 — measure the sheet, then write cfg.py.

Run this FIRST, before anything else and before asking the user anything. It
determines by measurement what would otherwise be guessed:

  INVERT     ink polarity, inferred from the border and validated
  THRESH     swept, not assumed
  INK_FRAC   from how spiky the letterforms actually are
  KEEP       proposed from the same roughness figure
  LINES      centres and component counts detected from the image

Usage:  python3 00_calibrate.py <image>
Writes: calibration.json, and cfg.py (or cfg.proposed.py if cfg.py exists).
"""
import sys, json, os
import numpy as np, cv2
from PIL import Image

if len(sys.argv) < 2:
    sys.exit("usage: python3 00_calibrate.py <image>")
SRC = os.path.abspath(sys.argv[1])
im = Image.open(SRC).convert('RGB')
A = np.array(im).astype(int)
LUM = A.max(axis=2)                      # max-channel survives coloured art
H, W = LUM.shape
print(f"image: {im.size[0]}x{im.size[1]}")

MIN_AREA = 8

# ------------------------------------------------------------------ polarity
# Infer which extreme is ink from the border alone — a sparse alphabet sheet
# is mostly background, so comparing border vs. interior medians lands on the
# same value for both polarities and can't tell them apart.
b = max(1, int(0.02 * min(H, W)))
ring = np.concatenate([LUM[:b].ravel(), LUM[-b:].ravel(),
                        LUM[:, :b].ravel(), LUM[:, -b:].ravel()])
ground = float(np.median(ring))
lo_p, hi_p = float(np.percentile(LUM, 1)), float(np.percentile(LUM, 99))
INVERT = abs(ground - hi_p) < abs(ground - lo_p)
print(f"border ground luminance: {ground:.1f}  (image range {lo_p:.0f}-{hi_p:.0f})")
print(f"inferred polarity: {'dark ink on light ground' if INVERT else 'light ink on dark ground'}")


def comps_at(sig, t, min_area=MIN_AREA):
    m = (sig > t).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    return [(st[i, 0], st[i, 1], st[i, 2], st[i, 3], st[i, 4])
            for i in range(1, n) if st[i, 4] >= min_area], m


def plateau_plausible(sig, run):
    """Shape-based rejection, not a fixed count floor — a digits sheet has 10
    glyphs and that's a valid plateau."""
    if run['n'] == 0:
        return False
    t_mid = (run['lo'] + run['hi']) // 2
    comps, _ = comps_at(sig, t_mid)
    if not comps:
        return False
    img_area = sig.shape[0] * sig.shape[1]
    if max(c[4] for c in comps) > 0.5 * img_area:
        return False
    sh, sw = sig.shape
    for x, y, w, h, a in comps:
        if x <= 0 and y <= 0 and x + w >= sw and y + h >= sh:
            return False
    return True


def sweep_pass(sig):
    """Sweep threshold on sig (ink assumed bright). Returns a result dict, or
    None if no plateau is plausible for this polarity."""
    sweep = [(t, len(comps_at(sig, t)[0])) for t in range(15, 201, 5)]
    runs, cur = [], None
    for t, n in sweep:
        if cur and cur['n'] == n:
            cur['hi'] = t
        else:
            cur = {'n': n, 'lo': t, 'hi': t}
            runs.append(cur)

    good = [r for r in runs if plateau_plausible(sig, r)]
    if not good:
        return None, sweep

    plateau = max(good, key=lambda r: r['hi'] - r['lo'])
    thresh = (plateau['lo'] + plateau['hi']) // 2
    comps, mask = comps_at(sig, thresh)
    ink_frac = float(mask.sum()) / (sig.shape[0] * sig.shape[1])
    if not (0.005 <= ink_frac <= 0.40):
        return None, sweep
    return dict(thresh=thresh, comps=comps, mask=mask, plateau=plateau,
                ink_frac=ink_frac), sweep


def print_sweep(sweep):
    print("threshold sweep (t: components):")
    for t, n in sweep:
        print(f"  {t:3d}: {n}")


SIG = (255 - LUM) if INVERT else LUM
result, sweep = sweep_pass(SIG)
if result is None:
    print("no plausible threshold plateau at inferred polarity — retrying opposite polarity")
    INVERT = not INVERT
    SIG = (255 - LUM) if INVERT else LUM
    result, sweep2 = sweep_pass(SIG)
    if result is None:
        print_sweep(sweep)
        print_sweep(sweep2)
        sys.exit("no plausible threshold plateau at either polarity — "
                 "sheet may not match the supported-input contract "
                 "(row-oriented, visually separated glyphs, uniform background)")
    print(f"opposite polarity confirmed: {'dark ink on light ground' if INVERT else 'light ink on dark ground'}")

THRESH = result['thresh']
comps = result['comps']
mask = result['mask']
plateau = result['plateau']
print(f"polarity: {'inverted (dark ink on light ground)' if INVERT else 'normal (light ink on dark ground)'}  "
      f"ink fraction: {result['ink_frac']:.3f}")
print(f"threshold: {THRESH}  (stable {plateau['lo']}-{plateau['hi']} "
      f"at {plateau['n']} components)")
print(f"components: {len(comps)}")

# ---------------------------------------------------------------- de-merge
med_h = float(np.median([c[3] for c in comps if c[3] > 0.3*np.median([d[3] for d in comps])]))
n_tall = sum(1 for c in comps if c[3] > med_h*1.35)
if n_tall:
    print(f"note: {n_tall} component(s) span two lines and will be de-merged in stage 1")

# ---------------------------------------------------------------- lines
main = [c for c in comps if c[3] > 0.5*med_h and c[3] < med_h*1.35]
cys = sorted((c[1] + c[3]/2) for c in main)
if not cys:
    sys.exit("no line-sized components found after filtering by height — "
             "check the image matches the supported-input contract, or that "
             "the inferred polarity above is correct")
groups, cur = [], [cys[0]]
for v in cys[1:]:
    if v - cur[-1] > 0.5*med_h: groups.append(cur); cur = [v]
    else: cur.append(v)
groups.append(cur)
centres = [float(np.median(g)) for g in groups]

assigned = {i: 0 for i in range(len(centres))}
for c in comps:
    cy = c[1] + c[3]/2
    i = min(range(len(centres)), key=lambda k: abs(cy - centres[k]))
    assigned[i] += 1
print(f"\ndetected {len(centres)} text lines:")
for i, y in enumerate(centres):
    print(f"  line {i+1}: centre y={y:.0f}  ~{assigned[i]} components")

# ---------------------------------------------------------------- roughness
def robust_extent(sub, frac):
    rows = sub.sum(axis=1).astype(float); tot = rows.sum()
    if tot <= 0: return 0, len(rows)-1
    cum = 0; top = 0
    for k in range(len(rows)):
        cum += rows[k]
        if cum >= frac*tot: top = k; break
    cum = 0; bot = len(rows)-1
    for k in range(len(rows)-1, -1, -1):
        cum += rows[k]
        if cum >= frac*tot: bot = k; break
    return top, bot

ratios = []
for x, y, w, h, a in main:
    sub = mask[y:y+h, x:x+w]
    t, b = robust_extent(sub, 0.06)
    rh = b - t + 1
    if rh > 4: ratios.append(h / rh)
ROUGH_ASSUMED = not ratios
if ratios:
    ROUGH = float(np.median(ratios))
else:
    ROUGH = 1.15   # mid-range default; see the note printed below
    print("note: roughness could not be measured (every component's robust "
          "height was <=4px — glyphs may be too small to resolve reliably); "
          "falling back to a moderate roughness assumption")

# baseline scatter: how much of it is real drift vs drips
line0 = [c for c in main if abs((c[1]+c[3]/2) - centres[0]) < 0.5*med_h]
raw_spread = rob_spread = None
if len(line0) > 3:
    raws = [c[1]+c[3] for c in line0]
    robs = []
    for x, y, w, h, a in line0:
        t, b = robust_extent(mask[y:y+h, x:x+w], 0.06)
        robs.append(y + b)
    raw_spread, rob_spread = max(raws)-min(raws), max(robs)-min(robs)

print(f"\nroughness: {ROUGH:.2f}  (bounding box height / robust height)")
if raw_spread is not None:
    print(f"line 1 baseline scatter: {raw_spread}px raw -> {rob_spread}px robust")

# ---------------------------------------------------------------- proposals
if   ROUGH <= 1.10: STYLE_KIND, INK_FRAC, KEEP = "clean / geometric", 0.02, 0.10
elif ROUGH <= 1.22: STYLE_KIND, INK_FRAC, KEEP = "lightly irregular", 0.04, 0.20
elif ROUGH <= 1.40: STYLE_KIND, INK_FRAC, KEEP = "irregular / drawn", 0.06, 0.30
else:               STYLE_KIND, INK_FRAC, KEEP = "very spiky / organic", 0.08, 0.35

cap_px = float(np.median([c[3] for c in main]))
if   cap_px >= 150: RES = "good"
elif cap_px >= 90:  RES = "workable; curves simplify slightly at display sizes"
else:               RES = "low; expect visible simplification at large sizes"

print(f"\nstyle read: {STYLE_KIND}")
print(f"  proposed INK_FRAC = {INK_FRAC}   (trim for robust measurement)")
print(f"  proposed KEEP     = {KEEP}   = {round((1-KEEP)*100)}% corrected")
print(f"glyph height ~{cap_px:.0f}px -> {RES}")
print("\nNext: confirm normalization strength with the user, then fill in LINES.")

json.dump(dict(source=SRC, invert=INVERT, thresh=THRESH, roughness=ROUGH, style=STYLE_KIND,
               ink_frac=INK_FRAC, keep=KEEP, cap_px=cap_px, resolution=RES,
               line_centres=centres, line_counts=list(assigned.values()),
               components=len(comps)),
          open('calibration.json','w'), indent=2)

# ---------------------------------------------------------------- write cfg
LINES_BLOCK = "\n".join(
    f'    ("L{i+1}", {y:.0f}, "<line {i+1} chars>"),  # ~{assigned[i]} components'
    for i, y in enumerate(centres))

# A fallback ROUGH is indistinguishable from a measured one in cfg.py unless
# flagged — the whole point of the MEASURED tier is that a stale value there
# is supposed to be impossible, so an assumption sitting in it unmarked is
# exactly the confusion the three-tier split exists to prevent.
ROUGH_NOTE = " (assumed — not measurable on this sheet)" if ROUGH_ASSUMED else ""

CFG = f'''"""
Generated by 00_calibrate.py from {os.path.basename(SRC)}.

Three tiers, and they fail differently — keep them apart:

  MEASURED  derived from the image. Regenerate rather than hand-tune.
  ANSWERED  judgment. A stale value here has NO failure signal, so each one
            records why it is set the way it is.
  FIXED     format and toolchain facts. Not preferences.
"""
import os
from pathlib import Path

# ===========================================================================
#  MEASURED  — from 00_calibrate.py; rerun it rather than editing by hand
# ===========================================================================

SRC      = "{SRC}"
INVERT   = {INVERT}      # {'dark ink on light ground' if INVERT else 'light ink on dark ground'}, inferred from the border
THRESH   = {THRESH}      # stable across luminance {plateau['lo']}-{plateau['hi']}
INK_FRAC = {INK_FRAC}     # roughness {ROUGH:.2f} -> {STYLE_KIND}{ROUGH_NOTE}
# glyph height ~{cap_px:.0f}px: {RES}

# Detected line centres with component counts. Fill in each placeholder with
# that line's characters in left-to-right order. Component count exceeds
# character count wherever glyphs have separate pieces: dots on i/j/e-diaeresis,
# and colon, semicolon, exclam, question, quotedbl, percent.
LINES = [
{LINES_BLOCK}
]

# ===========================================================================
#  ANSWERED  — judgment calls; nothing downstream will catch a stale value
# ===========================================================================

# Normalization strength. Proposed {KEEP} because the sheet measured
# {ROUGH:.2f} roughness ({STYLE_KIND}){ROUGH_NOTE}; full uniformity would flatten that.
# Full 0.00 | Strong 0.15 | Moderate 0.30 | Light 0.45
KEEP = {KEEP}

FAMILY  = "<family name>"
STYLE   = "Regular"
VERSION = "1.0"

# Cyrillic capitals whose design matches a Latin letter: both codepoints point
# at one outline. Empty dict keeps every glyph separate — offer this mapping
# in the interview only when the sheet has both scripts; an unanswered
# ANSWERED-tier value must not ship with a silent default.
#   HOMOGLYPH = {{'А':'A','Е':'E','С':'C','О':'O','Р':'P','Н':'H',
#                'К':'K','М':'M','Т':'T','Х':'X','В':'B'}}
HOMOGLYPH = {{}}

# Letters descending below the baseline, per script. Used to infer a baseline
# for glyphs that have none of their own.
LAT_DESC = set("gjpqy")
CYR_DESC = set("друфцщ")

# Sidebearings. Raise for airier spacing, lower for tighter.
SB       = 0.055    # fraction of cap height
ROUND_SB = 0.75     # multiplier for round-sided glyphs
ROUNDISH = set("OCGQSocesq0ОСЭЮЗФофсэюз")

# ===========================================================================
#  FIXED  — format and toolchain facts, not preferences
# ===========================================================================

MIN_AREA   = 8        # speckle floor
DEMERGE    = 1.35     # split components taller than this x median height
WIDTH_GUARD= 1.25     # reject merges wider than this x p90 component width
ASC_SPLIT  = 1.18     # lowercase above this x median counts as an ascender
UPEM       = 1000
CAP        = 700      # target cap height in font units
SPACE_ADV  = 280

UP         = 6        # raster upscale before tracing
BLUR       = 0.55     # gaussian sigma = UP * BLUR
ALPHAMAX   = 1.0      # potrace curve fitting
OPTTOL     = 0.2
CU2QU_ERR  = 1.0

STEP       = 16       # kerning scan pitch, font units
MAXD_F     = 0.45     # distance cap as a fraction of cap height
DAMP       = 0.70
MINK, MAXK = -140, 35 # asymmetric: kerning mostly removes space
EMIT       = 12       # minimum magnitude worth recording
NCLS       = 34       # kerning classes per side
MINROWS    = 4        # ink overlap needed before trusting a pair
LEGACY_CAP = 9000     # legacy 'kern' table length field is 16-bit
# Latin and Cyrillic control pairs — a Cyrillic-only sheet needs its own
# flat-sided pairs to calibrate the kerning target against. Pairs are keyed
# by glyph NAME, not character: ASCII letters name their own glyph, but
# gname() in 02_build.py names every non-ASCII glyph "uniXXXX" (e.g. Cyrillic
# "Н" -> glyph "uni041D") — 04_kern.py looks pairs up by that glyph name.
CONTROL    = [("H","H"),("H","O"),("O","H"),("O","O"),("H","N"),("N","H"),
              ("n","n"),("n","o"),("o","n"),("o","o"),("m","m"),("u","m"),
              ("uni041D","uni041D"),("uni041D","uni041E"),           # Н+Н, Н+О
              ("uni041E","uni041D"),("uni041E","uni041E"),           # О+Н, О+О
              ("uni043D","uni043D"),("uni043D","uni043E"),           # н+н, н+о
              ("uni043E","uni043D"),("uni043E","uni043E"),           # о+н, о+о
              ("uni043F","uni043F"),("uni0438","uni043F")]           # п+п, и+п

MAXD = int(MAXD_F * CAP)

# ===========================================================================
#  PATHS  — derived. WORK/OUT are recomputed on every `from cfg import *`,
#  relative to THAT PROCESS's cwd — not fixed once here at generation time.
#  Every stage already has to run from the same working directory as this
#  one for cfg.py itself to be importable (see gotcha #14), so relative
#  defaults agree automatically as long as you don't change directories
#  mid-run. Set the env vars instead for true cwd-independence, e.g. a
#  shared location across a sandboxed environment.
# ===========================================================================

WORK = Path(os.environ.get("MAKE_FONT_WORK", ".font-work")).resolve()
OUT  = Path(os.environ.get("MAKE_FONT_OUT",  "out")).resolve()
WORK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

PSNAME   = FAMILY.replace(" ", "") + "-" + STYLE
FULLNAME = f"{{FAMILY}} {{STYLE}}"

GLYPHS_PKL = str(WORK / "glyphs.pkl")
BASE_TTF   = str(WORK / "base.ttf")
KERNED_TTF = str(WORK / f"{{PSNAME}}.ttf")
KERN_PKL   = str(WORK / "kerndata.pkl")

KERN_FEA = str(OUT / "kern.fea")
FINAL    = {{ext: str(OUT / f"{{PSNAME}}.{{ext}}") for ext in ("ttf","woff","woff2")}}
PREVIEW  = str(OUT / "preview.html")
CONTACT  = str(OUT / "segmentation_check.png")
SPECIMEN = str(OUT / "specimen.png")
'''

target = 'cfg.py' if not os.path.exists('cfg.py') else 'cfg.proposed.py'
open(target, 'w').write(CFG)
print(f"\nwrote {target}" + ("" if target == 'cfg.py' else
      "  (cfg.py exists — merge the MEASURED block by hand)"))
