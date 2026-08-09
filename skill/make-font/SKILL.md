---
name: make-font
description: Convert an image of drawn letterforms (an alphabet sheet, glyph specimen, or hand-lettered character set) into a production web font — .woff, .woff2 and .ttf with normalized metrics, punctuation alignment and optical kerning. Use when the user supplies a picture of letters and wants a usable font file, mentions turning artwork or AI-generated letterforms into a typeface, or asks to fix metrics, baselines, spacing or kerning in a font built this way. Not for editing an existing font binary, subsetting, or converting between formats when no image is involved.
---

# Alphabet image → web font

Seven stages. Run them in order. Full specification, rationale and the gotcha
table are in `REFERENCE.md` — **read it before changing any code**, because
several failure modes are non-obvious enough to be rediscovered the hard way.

**Supported inputs**: row-oriented, visually separated glyphs on a
predominantly uniform background; Latin and/or Cyrillic, upper and/or lower
case, in any combination; punctuation optional; either ink polarity (this is
auto-detected — see Step 1). Outside that contract, expect an actionable
error rather than a silent wrong font. Full contract in `REFERENCE.md`.

```
scripts/00_calibrate.py        measure the sheet, generate cfg.py   <- run first
scripts/01_segment.py          isolate and label every glyph
scripts/01b_contact_sheet.py   VERIFICATION GATE — check before continuing
scripts/02_build.py            metrics, normalization, vectorize, assemble TTF
scripts/03_derive.py           .notdef plus derived punctuation
scripts/04_kern.py             optical class kerning
scripts/05_export.py           woff/woff2, specimen, templated preview page
```

## Setup

```bash
pip install potracer brotli --break-system-packages
```

`fontTools`, `PIL`, `cv2` and `scipy` are normally already present.

## Workflow

**1. Calibrate before asking the user anything.**

```bash
python3 scripts/00_calibrate.py <image>
```

This measures what would otherwise be guessed — ink polarity (light-on-dark vs.
dark-on-light, auto-inferred from the border and validated), threshold by
sweeping for a stable plateau, letterform roughness, line centres and
component counts — then writes `calibration.json` and generates `cfg.py`.

`cfg.py` is deliberately **not** shipped with this skill. It is generated per
run so no value from a previous font can survive into a new one. Never write one
by hand.

Working directories default to `.font-work` and `out`, relative to cwd. Run
every stage from the same working directory (already required for `cfg.py`
to be importable at all) and these agree automatically; override with
`MAKE_FONT_WORK` / `MAKE_FONT_OUT` for a location independent of cwd.

**2. Interview the user.** Use interactive options, not prose questions, and
lead with the measured recommendation rather than asking cold:

- Normalization strength, presenting the calibrated proposal and naming the
  measured roughness as the reason
- Any characters you cannot confidently read off the sheet
- Homoglyph sharing, if the sheet has both Latin and Cyrillic. `HOMOGLYPH`
  defaults to `{}` in the generated `cfg.py` — it must be answered, not left
  at its silent default, whenever both scripts are present

Then fill `LINES` and `FAMILY` in `cfg.py`. Report the resolution verdict and
anything the sheet lacks that its scripts need without being asked.

**3. Segment, then stop at the gate.**

```bash
python3 scripts/01_segment.py && python3 scripts/01b_contact_sheet.py
```

Do not continue until the component arithmetic balances **and** the contact
sheet visually reads correctly. This gate is cheap and catches the expensive
class of error — see `REFERENCE.md`.

**4. Build and ship.**

```bash
python3 scripts/02_build.py && python3 scripts/03_derive.py \
  && python3 scripts/04_kern.py && python3 scripts/05_export.py
```

Verify kerning before shipping: control pairs `H+H`, `n+n`, `o+o` must be 0;
`T+A` and `L+T` strongly negative. Punctuation-to-punctuation kerning varies
with what's actually drawn — see `REFERENCE.md` before treating a given
fraction or magnitude as a target. Render a specimen and actually look at it.

## The three tiers

`cfg.py` separates values by how they fail. Do not collapse this back into one
flat list.

| Tier | If wrong |
|---|---|
| MEASURED — `THRESH`, `INK_FRAC`, `LINES` | Caught loudly at the stage 1b gate |
| ANSWERED — `KEEP`, `FAMILY`, `HOMOGLYPH`, `SB` | **No failure signal at all** |
| FIXED — `UPEM`, `LEGACY_CAP`, `MAXD_F` | Format facts, not preferences |

The ANSWERED tier is why the interview is mandatory: a stale `KEEP` produces a
font that is quietly wrong in a way nobody notices.

## Reporting

State glyph count, codepoint count, outline count and why they differ; the
measured roughness and resolution and what they imply; what was derived rather
than drawn and what was skipped because a source glyph was missing; whether
any `0.72` metric fallback was used (single-script or caps-only sheets); and
what is still missing. Show verification numbers rather than asserting the
result is correct.
