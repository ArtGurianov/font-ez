# font-ez

Turn an image of drawn letterforms — an alphabet sheet, glyph specimen, or
hand-lettered character set — into a production web font: `.woff`, `.woff2`
and `.ttf` with normalized metrics, punctuation alignment and optical
kerning.

Packaged as `make-font`, a cross-agent [SKILL.md](https://github.com/anthropics/skills)-format
skill that works in Claude Code, Codex, and any other agent that reads
`SKILL.md`.

## Install

```bash
./install.sh                 # install for every agent detected on this machine
./install.sh --list          # show where it would install, change nothing
./install.sh --project       # install into ./ instead of $HOME
./install.sh --target codex  # install for one agent only
./install.sh --uninstall     # remove it again
```

Then, in any session:

| Agent | Invocation |
|---|---|
| Claude Code | `/make-font` |
| Codex | `$make-font` (or `/skills` to browse) |
| others | mention "make a font from this image" |

Attach an image of letterforms. The skill measures the sheet, asks what it
cannot infer, and produces `.woff` / `.woff2` / `.ttf` plus a preview page.

## What it supports

Row-oriented, visually separated glyphs on a predominantly uniform
background; Latin and/or Cyrillic, upper and/or lower case, in any
combination; punctuation optional; either ink polarity (auto-detected).
Outside that contract, expect a named, actionable error rather than a
traceback or a silently wrong font.

Full specification, the three-tier config model, and the gotcha table that
documents every non-obvious failure mode: [`skill/make-font/REFERENCE.md`](./skill/make-font/REFERENCE.md).

## Repository layout

```
install.sh                     installer for all supported agents
skill/make-font/
  SKILL.md                     entry point agents read to invoke the skill
  REFERENCE.md                 canonical spec, rationale, gotchas — read before editing
  scripts/                     the seven pipeline stages, run in order
tools/make_fixtures.py         generates the verification fixture matrix
requirements-dev.txt           dependencies for running the pipeline locally
```

`AGENTS.md` and `CLAUDE.md` at the repo root are pointers into
`skill/make-font/REFERENCE.md`, not copies — see the note in either file for
why.

## Verification

The pipeline has no automated CI yet; verify changes by hand against a
fixture matrix that exercises single-script sheets, both ink polarities, and
sheets with no punctuation:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python tools/make_fixtures.py        # writes ./fixtures/*.png
```

For each generated sheet, run the seven stages in order from a scratch
working directory, stopping wherever the sheet legitimately can't go
further:

```bash
cd /path/to/scratch/dir
python3 /path/to/font-ez/skill/make-font/scripts/00_calibrate.py /path/to/fixtures/<sheet>.png
# fill LINES and FAMILY in the generated cfg.py, then:
python3 /path/to/font-ez/skill/make-font/scripts/01_segment.py
python3 /path/to/font-ez/skill/make-font/scripts/01b_contact_sheet.py
python3 /path/to/font-ez/skill/make-font/scripts/02_build.py
python3 /path/to/font-ez/skill/make-font/scripts/03_derive.py
python3 /path/to/font-ez/skill/make-font/scripts/04_kern.py
python3 /path/to/font-ez/skill/make-font/scripts/05_export.py
```

Require exit 0 at the end, or a readable, actionable error partway through —
never a traceback. The `digits_only` fixture is expected to refuse at stage 4
(no letters means no kerning control pair); that's the pass condition for
that fixture, not a failure. Per-run assertions and the full
fixture-to-finding mapping are documented under Verification in
`REFERENCE.md`.

## License

[MIT](./LICENSE)
