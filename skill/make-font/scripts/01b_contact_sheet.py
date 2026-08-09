import pickle, numpy as np
import sys, os; sys.path.insert(0, os.getcwd())   # cfg.py lives in the working dir
from cfg import *
from PIL import Image, ImageDraw, ImageFont

glyphs = pickle.load(open(GLYPHS_PKL,'rb'))

# Candidates must cover Cyrillic — load_default() ignores size=20 and renders
# labels too small to read on the one mandatory visual check.
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
fnt = None
for path in FONT_CANDIDATES:
    try:
        fnt = ImageFont.truetype(path, 20)
        break
    except Exception:
        continue
if fnt is None:
    print("warning: no candidate font found (checked "
          f"{', '.join(FONT_CANDIDATES)}) — falling back to the tiny default "
          "font; Cyrillic labels in particular may be unreadable")
    fnt = ImageFont.load_default()

order = [tag for tag, _, _ in LINES]
byline = {}
for g in glyphs.values():
    byline.setdefault(g['line'], []).append(g)
for k in byline:
    byline[k].sort(key=lambda g: g['x'])

CELL_W, CELL_H, LABEL = 110, 120, 28
rows = []
for tag in order:
    gs = byline.get(tag, [])
    if not gs:
        print(f"warning: line {tag} has zero components")
    for i in range(0, len(gs), 14):
        rows.append(gs[i:i+14])

img = Image.new('RGB', (14*CELL_W, len(rows)*(CELL_H+LABEL)), 'white')
d = ImageDraw.Draw(img)
for r, chunk in enumerate(rows):
    y0 = r*(CELL_H+LABEL)
    for c, g in enumerate(chunk):
        x0 = c*CELL_W
        sc = min((CELL_W-16)/g['w'], (CELL_H-16)/g['h'])
        tile = Image.fromarray((1-g['pix'])*255).convert('L')
        tile = tile.resize((max(1,int(g['w']*sc)), max(1,int(g['h']*sc))), Image.NEAREST)
        img.paste(tile, (x0+(CELL_W-tile.width)//2, y0+LABEL+(CELL_H-tile.height)//2))
        col = 'red' if g['nparts'] > 1 else 'black'
        d.text((x0+6, y0+4), f"{g['char']}  [{g['nparts']}]", fill=col, font=fnt)
        d.rectangle([x0, y0, x0+CELL_W-1, y0+CELL_H+LABEL-1], outline='#ccc')
img.save(CONTACT)
print("saved", img.size)
