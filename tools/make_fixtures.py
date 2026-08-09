"""
Generate fixture alphabet sheets for exercising the make-font pipeline.

Renders six sheets from a system font (first match from a short candidate
list), plus a seventh fixture that is the first sheet with its ink polarity
inverted — a straight color invert, not an independent draw, since the point
is to exercise polarity inference on otherwise-identical input.

Usage:
  python3 tools/make_fixtures.py [outdir]     # default: ./fixtures
"""
import sys, os
from PIL import Image, ImageDraw, ImageFont, ImageOps

OUTDIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'fixtures')
os.makedirs(OUTDIR, exist_ok=True)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
]

def load_font(size):
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    sys.exit("no system font found — install one of: " + ", ".join(FONT_CANDIDATES))

LATIN_UC = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LATIN_LC = "abcdefghijklmnopqrstuvwxyz"
CYR_UC   = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
CYR_LC   = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
DIGITS   = "0123456789"
PUNCT    = ".,:;!?'\"()-"

def render(lines, path, fg=(235, 235, 235), bg=(16, 16, 16), size=64, pad=24, gap=90):
    """Light ink on a dark ground, one line per row, glyphs visibly separated
    by a double space — the supported-input contract this pipeline targets."""
    fnt = load_font(size)
    spaced = ["  ".join(line) for line in lines]
    width = max(int(fnt.getlength(s)) for s in spaced) + 2 * pad
    height = gap * len(lines) + 2 * pad
    img = Image.new('RGB', (width, height), bg)
    d = ImageDraw.Draw(img)
    for i, s in enumerate(spaced):
        d.text((pad, pad + i * gap), s, font=fnt, fill=fg)
    img.save(path)
    return path

SHEETS = {
    "latin_cyrillic.png":     [LATIN_UC, LATIN_LC, CYR_UC, CYR_LC, PUNCT],
    "latin_only.png":         [LATIN_UC, LATIN_LC, PUNCT],
    "cyrillic_only.png":      [CYR_UC, CYR_LC, PUNCT],
    "uppercase_only.png":     [LATIN_UC],
    "digits_only.png":        [DIGITS],
    "letters_no_punct.png":   [LATIN_UC, LATIN_LC],
}

def main():
    made = []
    for name, lines in SHEETS.items():
        path = os.path.join(OUTDIR, name)
        render(lines, path)
        made.append(path)
        print(f"wrote {path}")

    base = Image.open(os.path.join(OUTDIR, "latin_cyrillic.png")).convert('RGB')
    inv_path = os.path.join(OUTDIR, "latin_cyrillic_dark_on_light.png")
    ImageOps.invert(base).save(inv_path)
    made.append(inv_path)
    print(f"wrote {inv_path}")

    print(f"\n{len(made)} fixtures written to {OUTDIR}")
    print("Each still needs LINES filled in cfg.py by hand after running "
          "00_calibrate.py — component counts vary from a character-count "
          "guess because of split glyphs (dots, colon/semicolon pieces, etc).")

if __name__ == '__main__':
    main()
