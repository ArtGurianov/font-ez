# REFERENCE.md — Alphabet image → web font

Full specification for the `make-font` skill. Turns one raster image of drawn
letterforms into a production `.woff` / `.woff2` / `.ttf` with correct
metrics and kerning.

```
scripts/00_calibrate.py        measure the sheet, generate cfg.py      <- run first
scripts/01_segment.py          isolate and label every glyph
scripts/01b_contact_sheet.py   VERIFICATION GATE — check before continuing
scripts/02_build.py            metrics, normalization, vectorize, assemble TTF
scripts/03_derive.py           .notdef plus derived punctuation
scripts/04_kern.py             optical class kerning
scripts/05_export.py           woff/woff2, specimen, templated preview page
```

`cfg.py` is not in this bundle by design. It is **generated** by
`scripts/00_calibrate.py` from the actual image, so no value from a previous
font can survive into a new run. Never write one by hand.

**Read [Gotchas](#gotchas) before changing any code.** Each entry cost real
debugging time and several are non-obvious enough to be rediscovered the hard
way.

---

## Supported-input contract

The pipeline supports:

- **Row-oriented** layout — glyphs in horizontal lines, one script row per
  line.
- **Visually separated** glyphs (touching neighbours are handled only to the
  extent the grouping width guard allows — see [Segmentation](#segmentation-01)).
- **Predominantly uniform background** — a single global threshold is used,
  so gradients, page shadows and heavy texture are out of scope.
- **Latin and/or Cyrillic**, upper and/or lower case, in any combination.
- **Punctuation optional.**
- **Either ink polarity** — auto-detected, see [Input polarity](#input-polarity).

Anything outside this contract should produce an actionable error naming the
assumption that failed, not a traceback. If a stage does crash instead of
refusing cleanly, that is a bug in the stage, not a limit of the input.

## Input polarity

`scripts/00_calibrate.py` infers whether the sheet is light ink on a dark
ground or dark ink on a light ground by sampling a thin ring around the image
border (2% of the shorter side) and comparing its median luminance against
the image's 1st/99th percentile extremes. It does **not** compare border vs.
interior medians — a sparse alphabet sheet is mostly background, so both
medians land on the same value regardless of polarity and can't distinguish
it.

The inferred polarity is then validated by checking the resulting ink mask:
ink fraction in roughly `[0.005, 0.40]`, largest component under ~50% of the
image, no component touching all four borders. If validation fails, the
script retries the opposite polarity; if both fail, it prints the threshold
sweep and exits rather than guessing.

The result is written into `cfg.py` as `INVERT` (a MEASURED value) and must
be consumed identically by every stage that re-derives the ink mask from the
source image — currently `scripts/01_segment.py`. If a stage recomputes the
mask without reading `INVERT`, it will silently disagree with stage 0's
calibration.

## Paths and environment

`WORK` and `OUT` in `cfg.py` default to `.font-work` and `out`, resolved
relative to cwd and made absolute — but that resolution is **recomputed on
every `from cfg import *`**, not fixed once when stage 0 generates the file.
Every stage already has to run from the same working directory for `cfg.py`
itself to be importable in the first place (`sys.path.insert(0, os.getcwd())`
— see gotcha #14), so in normal use these relative defaults land on the same
absolute directory at every stage automatically. They diverge only if you
change directories partway through a run without exporting the env vars.

Override with environment variables for true cwd-independence — for example,
a shared location across a sandboxed environment:

```bash
export MAKE_FONT_WORK=/path/to/work
export MAKE_FONT_OUT=/path/to/out
```

Both directories are created if missing. `SRC`, by contrast, **is** baked in
as an absolute path at generation time (`os.path.abspath`), since stage 0
reads the source image directly and that read must not depend on any later
stage's cwd.

## Required source glyphs for stage 3

`scripts/03_derive.py` derives several glyphs from others already on the
sheet. Each row below is skipped — not a crash — when its source glyph isn't
present, and the skip is reported in the stage's output:

| Source glyph | Enables |
|---|---|
| `hyphen` | `endash`, `emdash`, guillemets, minus sign / figure dash / non-breaking + soft hyphen remaps |
| `period` | `ellipsis`, `bullet` |
| `quotesingle` | curly and low-9 single quotes (U+2018/2019/201A) |
| `quotedbl` | curly and low-9 double quotes (U+201C/201D/201E) |

An alphabet-only sheet with no punctuation is a supported input; it simply
produces a font without these derived glyphs, and stage 3 says so.

---

## The three tiers

`cfg.py` separates values by how they fail. This distinction is the point of
the whole structure — do not collapse it back into one flat list.

| Tier | Examples | If wrong |
|---|---|---|
| **MEASURED** | `THRESH`, `INVERT`, `INK_FRAC`, `LINES` | Caught by the stage 1b gate, loudly |
| **ANSWERED** | `KEEP`, `FAMILY`, `HOMOGLYPH`, `SB` | **No failure signal at all** |
| **FIXED** | `UPEM`, `LEGACY_CAP`, `MAXD_F` | Format facts; not preferences |

The ANSWERED tier is why the interview below is mandatory. A stale `KEEP`
produces a font that is quietly wrong in a way nobody notices — unlike a stale
`LINES`, which fails immediately and visibly.

---

## Step 1 — Calibrate before asking anything

```bash
python3 scripts/00_calibrate.py <path/to/image>
```

Do this **before** the interview, not after. It measures what would otherwise be
guessed, and its findings become the recommendation you put to the user:

- `INVERT` — ink polarity, inferred from the border and validated against the
  resulting mask. See [Input polarity](#input-polarity).
- `THRESH` — swept across luminance, taking the midpoint of the widest
  plausible plateau where component count is stable. Do not hand-pick this.
  On a previous run a hand-picked 45 fused a Д into the У below it; the swept
  value of 127 separated them and removed the need to de-merge at all.
  Plateaus are rejected by shape (zero components, a background-sized
  component, a component touching all four borders), never by a fixed count
  floor — a digits sheet legitimately has 10 glyphs.
- `INK_FRAC` and a proposed `KEEP` — both derived from a measured **roughness**
  figure: median bounding-box height over median robust height. 1.05 is a clean
  geometric face; 1.34 was a spiky organic one.
- `LINES` — detected line centres with per-line component counts.
- Resolution verdict from glyph height in pixels.

It writes `calibration.json` and `cfg.py`, refusing to clobber an existing
`cfg.py` (it writes `cfg.proposed.py` instead).

## Step 2 — Interview

Use interactive options, not prose questions. Lead with the measured
recommendation rather than asking cold.

1. **Normalization strength** — Full / Strong / Moderate / Light, presenting the
   calibrated proposal as the default and naming the measured roughness as the
   reason. Moderate (`KEEP` 0.30) suits drawn or display faces; full uniformity
   flattens exactly the irregularity that makes such a font worth having. A
   clean geometric face should go Strong or Full.
2. **Ambiguous characters** — anything you cannot read confidently off the
   sheet. Hyphen vs tilde, apostrophe vs prime, comma vs quote. Guessing here
   silently mislabels a codepoint.
3. **Homoglyph sharing** — if the sheet has both scripts, offer to map
   `А Е С О Р Н К М Т Х В` onto the Latin outlines. Nearly always yes: it
   guarantees they match and shrinks the file. `HOMOGLYPH` defaults to `{}`
   in the generated `cfg.py` (with the full mapping shown in a comment) —
   this is an ANSWERED-tier value and must not ship unanswered.

Then fill `LINES` and `FAMILY` in `cfg.py`.

Also report, without being asked: the resolution verdict; anything the sheet
lacks that its scripts need (`« »` and `—` for Cyrillic require a drawn
hyphen — see [Required source glyphs](#required-source-glyphs-for-stage-3);
`№` cannot be synthesized at all); and whether the sheet is single-script,
caps-only, or otherwise triggers one of the fallbacks in
[Metrics](#metrics-02).

## Step 3 — Segment, then STOP at the gate

```bash
python3 scripts/01_segment.py && python3 scripts/01b_contact_sheet.py
```

Do not continue until **both** hold:

1. **The arithmetic balances.** `components == characters + expected pieces`,
   where extras are `i j` (+1 each), `Ё ё` (+2), `Й й Ы ы` (+1),
   `: ; ! ? "` (+1 each), `%` (+1 or +2), `=` (+1 if drawn as two bars).
2. **The contact sheet reads correctly.** View it. Every cell must show the
   character its label claims. A line reported as having zero components is
   printed as a warning rather than crashing the gate — that emptiness is
   exactly the kind of problem this gate exists to surface.

A correct multi-part list on a Latin+Cyrillic sheet looked exactly like:
`i j Ё Й Ы ё й ы : ; ! ? " = %`

This gate is cheap and catches the expensive class of error. A row shifted by
one is invisible in the numbers alone but obvious in the contact sheet.

## Step 4 — Build, derive, kern, export

```bash
python3 scripts/02_build.py && python3 scripts/03_derive.py \
  && python3 scripts/04_kern.py && python3 scripts/05_export.py
```

Verify kerning before shipping:

| Check | Expected |
|---|---|
| `H+H`, `n+n`, `o+o` | 0 — control pairs must stay neutral |
| `T+A`, `L+T` | strongly negative, −110…−140 |
| `T+period`, `F+comma` | at or near the clamp (when those Latin letters are on the sheet) |
| punctuation-to-punctuation | well under half of pairs, mean around −25 |
| `nnnooommm` rendered | width unchanged versus unkerned |

The first two rows are structural — they follow from how the target is
calibrated and clamped (`04_kern.py`'s `TARGET`/`MINK`), and held on every
sheet tested during hardening, including sheets rendered from plain system
fonts. The punctuation-to-punctuation figure is different: it was measured
once, on this skill's original hand-drawn reference sheet, and is guidance
for what a well-balanced face tends to look like, not a threshold every sheet
must hit. A face built from crisp, geometric letterforms can legitimately
kern more punctuation pairs, and by larger magnitudes, than a loosely-drawn
one — that reflects the input, not a bug in the pipeline. Treat a large
deviation as a prompt to look at the specimen, not as a failure on its own.

Render a specimen and look at it. Check polarity, baseline, punctuation
alignment, and that no pair collides. If the environment's Pillow lacks
`raqm` support, `05_export.py` says so explicitly — `specimen.png` won't show
kerning at all in that case; use `preview.html` in a browser instead, which
shapes independently of Pillow.

---

## How the stages work

### Segmentation (01)

Threshold on `.max(axis=2)` — the max channel survives coloured artwork on dark
grounds where a luminance average fails — with the sign flipped first when
`INVERT` says the sheet is dark ink on a light ground (see
[Input polarity](#input-polarity)). Then connected components, de-merge of
anything taller than `DEMERGE × median` (a descender touching the line below),
line assignment by nearest centre-y, and agglomerative grouping.

Grouping merges by **smallest horizontal gap**, with a width guard:

```python
def affinity(g1, g2, wmax):
    gap = g2['x'] - (g1['x'] + g1['w'])
    merged_w = max(g1.right, g2.right) - min(g1.x, g2.x)
    return -gap - (1e6 if merged_w > wmax else 0)
```

Both halves matter. Gap rather than x-overlap, because `Ы` and `ы` are two
pieces side by side with zero overlap. And the width guard, because `С` and `Т`
touched at gap 0 while `Ы`'s internal gap was 1px — without it the merge takes
`С`+`Т` first and shifts the whole row.

### Metrics (02)

Never measure by bounding box. Boxes include spikes and drips, and snapping box
bottoms to a common baseline destroys intentional design features. Use robust
extent: the y where `INK_FRAC` of ink mass lies beyond. Thin drips barely
register; solid stems do.

Correction is damped, keeping `KEEP` of the original deviation:

```python
r  = own_height_above / class_target
s  = (1 + KEEP*(r-1)) / r
dy = -KEEP * (own_baseline - line_median_baseline) * K
```

Descenders have no measurable baseline; infer it as
`robust_top + class_median_height_above_baseline`, where the class core
height comes from a fallback chain when the sheet is single-script or
caps-only: own script's measured core → the other script's → `0.72 × CAP`.
`CAP_PX` itself falls back to `lowercase core / 0.72` when there are no caps
or digits at all, since it feeds `K`, the global scale, and must resolve for
any advertised input. **Every fallback taken is logged** — treat
uppercase-only and lowercase-only specimens as requiring visual sign-off,
since `0.72` is a design assumption, not a measurement.

### Punctuation (02)

Declarative `(bottom, top)` targets, never per-character branching. The first
attempt at this used ad-hoc rules and produced `;` at −383…364 and `&` towering
at 909 units against a 700 cap. Both edges given → scale uniformly to fit; one
edge → keep drawn size and anchor it; `'axis'` → centre on `XH/2`. Scale x and y
together or stroke weight breaks. Apply punctuation alignment at full strength
even when metrics are damped — these are functional alignments, not style.

A startup assertion keeps `PUNCT` and `PUNCT_SPEC` in sync, since a
`PUNCT_SPEC` miss is a `KeyError` deep in the placement code. Characters that
land in neither `PUNCT` nor a recognized letter set (LAT_LC/CYR_LC/etc.) are
classified by Unicode category: punctuation and symbols (`P*`, `S*`) get a
warning that they'll be measured as a letter, since drawing e.g. an em dash
or guillemet on the sheet — exactly what stage 3 can also derive — is a
realistic way to hit an unspecced character.

### Derived glyphs (03)

Missing characters render as **invisible gaps** unless `.notdef` has an outline.
Always give it one. Then derive `– — … • « »` and remap curly quotes, the minus
sign and soft/non-breaking hyphens onto existing outlines — conditionally, per
[Required source glyphs](#required-source-glyphs-for-stage-3): a sheet missing
`hyphen` or `period` just doesn't get the glyphs derived from them, and stage 3
reports exactly what was skipped and why.

Guillemets come from the **hyphen rotated**, not the slash. A slash squashed
into a short arm loses stroke weight and reads visibly lighter than its
neighbours; the hyphen is a thick bar, so rotating it preserves weight.

`hmtx` left sidebearing is fixed once, at the end of this stage, after every
glyph in both scripts exists: `to_font()` in stage 2 shifts every contour
right by `lsb`, so `hmtx[n].lsb` should equal `glyf[n].xMin`, but every write
up to this point recorded `0`. Rendering is mostly unaffected — HarfBuzz and
CoreText position from outlines and take only advance width from `hmtx` — but
an uncorrected `lsb` violates the spec and breaks consumers that compute
`rsb = aw - lsb - (xMax - xMin)`.

### Kerning (04)

Class-based optical kerning: profile each outline every `STEP` units, cluster
into `NCLS` classes per side by shape, measure the gap between class centroids.

The critical line:

```python
m = ink_a & ink_b                      # only where BOTH glyphs have ink
if m.sum() < MINROWS: return None
```

Filling empty rows with a maximum distance counts the blank space above and
below small glyphs as removable. That crushed 185 of 196 punctuation pairs by an
average of −56 and made `.,:;!?` run together.

Calibrate the target on flat control pairs (`HH`, `nn`, `oo`… and their
Cyrillic equivalents `НН`, `нн`, `оо`…, so a Cyrillic-only sheet has a control
set too), never on the median of all pairs — the latter *loosens*
straight-sided pairs, but the sidebearings were drawn for exactly those.
`CONTROL` pairs are keyed by **glyph name**, not character — `gname()` in
stage 2 names every non-ASCII glyph `uniXXXX` (Cyrillic `Н` becomes glyph
`uni041D`), so the Cyrillic entries in `cfg.py`'s `CONTROL` list use those
names, not the literal Cyrillic characters. If
no control pair can be measured at all — the sheet is missing every glyph
`CONTROL` names — the stage exits naming which glyphs were needed, rather
than crashing inside a `min()` over an empty list. Kerning mostly removes
space, hence the asymmetric clamp `[-140, +35]`.

---

## Gotchas

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Glyphs render as filled boxes with letter-shaped holes | `potracer` treats **0** as foreground, so it traces the background | Pass `~mask` |
| 2 | Still inverted after fixing #1 | Reversing pen added on top | After the y-flip the winding is already correct — use **no** reversing pen |
| 3 | A whole row shifted by one character | Two neighbours touch at gap 0, merged before a genuine two-piece glyph | Width guard in the grouping affinity |
| 4 | One glyph twice the height of its neighbours | Descender touching the line below | De-merge at the narrowest waist, or raise `THRESH` |
| 5 | `Ы` / `ы` never group; a neighbour loses a piece | x-overlap metric — the halves don't overlap | Use horizontal **gap** |
| 6 | Punctuation runs together after kerning | Empty rows counted as removable space | Measure only where both glyphs have ink |
| 7 | `;` sits far too low, `&` towers over the caps | Per-character branching rules that never scaled | Declarative `(bottom, top)` table |
| 8 | Straight pairs get *looser* after kerning | Target calibrated on all-pair median | Calibrate on flat control pairs |
| 9 | `kern` overflow warning; garbled kerning in old apps | 16-bit length field | Cap at `LEGACY_CAP` pairs; GPOS carries the full set |
| 10 | Missing characters vanish silently | Empty `.notdef` | Give `.notdef` an outline |
| 11 | Traced glyph has a rectangular outer contour | Ink touches the crop edge | Pad 2px before tracing |
| 12 | Guillemets look too light | Derived from the slash, squashing the stroke | Rotate the hyphen instead |
| 13 | Filling `LINES` lands one slot out | A literal placeholder token repeated across slots | **Fixed at source** — `00_calibrate.py` now emits a distinct token per slot (`<line N chars>`, `<family name>`); fill by index defensively regardless |
| 14 | `ModuleNotFoundError: No module named 'cfg'` | Python puts the *script's* directory on `sys.path`, not the working directory | Scripts insert `os.getcwd()` at the front of `sys.path` before importing cfg |
| 15 | Sheet segments into ~30 giant blobs, or the whole page becomes one component | Wrong ink polarity assumed — thresholding selected the background, not the ink | Polarity is auto-inferred from the border and validated by mask plausibility (ink fraction, component size, border-touching); see [Input polarity](#input-polarity) |
| 16 | `KeyError: 'CYRLC'` (or `'A'`, or similar) deep in stage 2 or fontTools | Sheet has only one script, or only caps, and downstream code assumed both | Class targets are built conditionally with a fallback chain — see [Metrics](#metrics-02) |
| 17 | Cyrillic `CONTROL` pair never matches; kerning falls back to Latin-only control (or fails on a Cyrillic-only sheet) | `CONTROL` entry used the literal Cyrillic character, but the glyph is named `uniXXXX` | Key `CONTROL` pairs by glyph name — see [Kerning](#kerning-04) |

---

## Setup

```bash
pip install potracer brotli --break-system-packages
```

`fontTools`, `PIL`, `cv2` and `scipy` are already present. `potracer` is a pure
Python potrace port; `brotli` is required for woff2.

## Deliverables

`scripts/05_export.py` names everything from `FAMILY` and `STYLE`:

- `<PSName>.woff2`, `.woff`, `.ttf`
- `preview.html` — templated from the config, with a size slider, editable text
  and a kerning toggle; must sit beside the web fonts
- `kern.fea` — editable kerning source
- `segmentation_check.png`, `specimen.png`, `calibration.json`

Produce by hand when relevant: an alignment check over drawn baseline and cap
guides, and a before/after comparison if normalization was significant.

## Verification

No automated CI yet; verify a change against this fixture matrix by hand.
`tools/make_fixtures.py` (see the repo `README.md`) generates six sheets from
a system font, plus a seventh that is the first sheet's ink polarity
inverted. Run each sheet through the seven pipeline stages in order, stage
00 through 05, stopping wherever the sheet legitimately can't go further —
require exit 0 at the end, or a readable, actionable error partway through;
never a traceback:

| Sheet | Exercises |
|---|---|
| Latin+Cyrillic, light on dark | happy path — must not regress |
| Same sheet, dark on light | polarity inference + mask validation |
| Latin only | `CYRLC` fallback — the common single-script case |
| Cyrillic only | `HOMOGLYPH` default, Cyrillic `CONTROL` pairs |
| Uppercase only | `LATLC`/`LATASC` fallbacks + the `0.72` assumption |
| Digits only (10 glyphs) | plateau selection must not apply a count floor; **expected to stop at stage 4** — no letters means no kerning control pair, and `04_kern.py` refusing cleanly there (rather than raising inside `min()`) is the pass condition, not a failure |
| Letters, no punctuation | conditional derivation in stage 3 |

Per-run checks:

- Stage 0 prints the border ground value, chosen polarity, ink fraction and a
  plausible line count; polarity must agree between the two variants of the
  same sheet.
- No stage raises an unhandled exception; every refusal names the glyph or
  assumption that's missing.
- Any `0.72` fallback or skipped derivation appears in that stage's output.
- Output TTF: `GPOS` present, `cmap` has no dangling glyph names,
  `hmtx[n].lsb == glyf[n].xMin` for every non-empty glyph.
- Kerning: `H+H`/`n+n`/`o+o` = 0 and `T+A`/`L+T` strongly negative on every
  fixture that has those letters — these are structural, see
  [Step 4](#step-4--build-derive-kern-export). The punctuation-to-punctuation
  figure is guidance from the hand-drawn reference face, not a per-fixture
  assertion — system-font fixtures kern more punctuation pairs, and more
  strongly, without that indicating a defect. A sheet with no full control
  pair (e.g. digits-only) should refuse cleanly at stage 4 naming which
  glyphs it needed, not raise inside `min()`.
- Open `preview.html` and look at `specimen.png` — polarity, baseline and
  punctuation alignment by eye. Mandatory for the uppercase-only and
  digits-only fixtures, where metric fallbacks are in play.

Installer: `./install.sh --list`; `--project` into a throwaway directory;
`--uninstall` (with `--project` if that's how it was installed); `--target`
with no value (a clean error, not a silent `set -e` exit); a run with
`python3` absent from `PATH` (must not advise `pip install python3`).

Portability: run one full fixture with `MAKE_FONT_WORK`/`MAKE_FONT_OUT`
unset (cwd-relative) and once with both set, and confirm the resulting
directories match expectations in each case.

## Reporting

State plainly: glyph count, codepoint count, outline count and why they differ,
the measured roughness and resolution and what they imply, what was derived
rather than drawn and what was skipped (per
[Required source glyphs](#required-source-glyphs-for-stage-3)), whether any
`0.72` metric fallback was used (per [Metrics](#metrics-02)), and what is
still missing. Show verification numbers rather than asserting the result is
correct. If a stage needed several attempts, say what was wrong and what
fixed it — that is how this file grew.
