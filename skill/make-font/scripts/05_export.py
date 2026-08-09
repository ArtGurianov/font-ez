import os
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont, features
import sys, os; sys.path.insert(0, os.getcwd())   # cfg.py lives in the working dir
from cfg import *

# ---------------------------------------------------------------- export
TTFont(KERNED_TTF).save(FINAL['ttf'])
for ext in ('woff', 'woff2'):
    f = TTFont(KERNED_TTF); f.flavor = ext; f.save(FINAL[ext])

for ext in ('ttf', 'woff', 'woff2'):
    t = TTFont(FINAL[ext])
    assert 'GPOS' in t, f"{ext}: kerning feature missing"
    print(f"{ext}: {os.path.getsize(FINAL[ext])//1024} KB  "
          f"glyphs {len(t.getGlyphOrder())}  codepoints {len(t.getBestCmap())}")

CMAP = TTFont(FINAL['ttf']).getBestCmap()
HAVE = ''.join(chr(c) for c in sorted(CMAP) if c > 32)

# ---------------------------------------------------------------- specimen
def sample(chars, n=None):
    s = ''.join(c for c in chars if ord(c) in CMAP)
    return s[:n] if n else s

rows = [r for r in [
    sample(''.join(chars for _, _, chars in LINES if chars[:1].isupper())[:26]),
    *[sample(chars) for _, _, chars in LINES],
    sample("–—…•«»"),
] if r]

if not features.check_feature('raqm'):
    print("warning: Pillow has no raqm/harfbuzz support in this environment — "
          "specimen.png below will render with NO OpenType shaping at all, so "
          "GPOS kerning will NOT be visible in it. Install libraqm and "
          "reinstall Pillow to fix the specimen, or verify kerning instead by "
          "opening preview.html in a browser, which shapes with the browser's "
          "own text engine regardless of this warning.")

fnt = ImageFont.truetype(FINAL['ttf'], 46, layout_engine=ImageFont.Layout.RAQM)
img = Image.new('L', (1500, 90*len(rows)+40), 255)
d = ImageDraw.Draw(img)
for i, t in enumerate(rows):
    d.text((20, 30+i*90), t, font=fnt, fill=0)
    d.line([(20, 30+i*90+70), (1480, 30+i*90+70)], fill=210)
img.save(SPECIMEN)
print("specimen written")

# ---------------------------------------------------------------- preview
GRID = ''.join(HAVE).replace('\\', '\\\\').replace('"', '\\"')
SAMPLE = sample("The quick brown fox jumps over the lazy dog") or HAVE[:40]

HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{FULLNAME} — specimen</title>
<style>
  @font-face {{
    font-family: "{FAMILY}";
    src: url("{PSNAME}.woff2") format("woff2"),
         url("{PSNAME}.woff")  format("woff");
    font-weight: 400; font-style: normal; font-display: swap;
  }}
  :root {{ --ink:#e8e8e8; --bg:#101010; --dim:#6a6a6a; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; padding:48px 40px 96px; background:var(--bg); color:var(--ink);
         font-family: ui-monospace, Menlo, Consolas, monospace; }}
  h1 {{ font-family:"{FAMILY}"; font-size:76px; font-weight:400; margin:0 0 4px;
        line-height:1.2; }}
  .sub {{ color:var(--dim); font-size:12px; letter-spacing:.14em;
          text-transform:uppercase; margin-bottom:44px; }}
  section {{ border-top:1px solid #262626; padding:26px 0; }}
  .label {{ color:var(--dim); font-size:11px; letter-spacing:.16em;
            text-transform:uppercase; margin-bottom:14px; }}
  .spec {{ font-family:"{FAMILY}"; line-height:1.4; word-break:break-word;
           font-size:56px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(64px,1fr));
           gap:6px; }}
  .cell {{ font-family:"{FAMILY}"; font-size:38px; text-align:center;
           padding:12px 4px; background:#1a1a1a; border-radius:4px; }}
  .controls {{ position:sticky; top:0; background:var(--bg); padding:14px 0;
               border-bottom:1px solid #262626; margin-bottom:8px; z-index:5;
               display:flex; gap:18px; align-items:center; flex-wrap:wrap; }}
  input[type=range]{{ accent-color:var(--ink); width:220px; }}
  input[type=text]{{ background:#1a1a1a; border:1px solid #303030; color:var(--ink);
                     padding:9px 12px; border-radius:4px; font:inherit; flex:1;
                     min-width:240px; }}
  #live {{ font-family:"{FAMILY}"; margin-top:18px; line-height:1.4;
           word-break:break-word; }}
  pre {{ background:#1a1a1a; padding:16px; border-radius:6px; overflow:auto;
         color:#9a9a9a; font-size:13px; line-height:1.6; }}
</style>
</head>
<body>

<h1>{FULLNAME}</h1>
<div class="sub">{len(CMAP)} codepoints &middot; kerned &middot; v{VERSION}</div>

<div class="controls">
  <input type="text" id="txt" value="{SAMPLE}">
  <input type="range" id="size" min="12" max="150" value="58">
  <span id="val" style="color:var(--dim);font-size:12px">58px</span>
  <label style="color:var(--dim);font-size:12px;display:flex;gap:7px;
                align-items:center;cursor:pointer">
    <input type="checkbox" id="kern" checked style="accent-color:var(--ink)"> kerning
  </label>
</div>
<div id="live">{SAMPLE}</div>

<section>
  <div class="label">Size ladder</div>
  <div class="spec" style="font-size:96px">{sample(SAMPLE, 8)}</div>
  <div class="spec" style="font-size:40px">{SAMPLE}</div>
  <div class="spec" style="font-size:20px">{SAMPLE}</div>
</section>

<section>
  <div class="label">Full character set</div>
  <div class="grid" id="grid"></div>
</section>

<section>
  <div class="label">Usage</div>
<pre>@font-face {{
  font-family: "{FAMILY}";
  src: url("{PSNAME}.woff2") format("woff2"),
       url("{PSNAME}.woff")  format("woff");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}}

h1 {{
  font-family: "{FAMILY}", sans-serif;
  font-kerning: normal;
  line-height: 1.4;
}}</pre>
</section>

<script>
  const CHARS = "{GRID}".split("");
  const grid = document.getElementById("grid");
  CHARS.forEach(c => {{
    const d = document.createElement("div");
    d.className = "cell"; d.textContent = c; grid.appendChild(d);
  }});
  const txt=document.getElementById("txt"), size=document.getElementById("size"),
        live=document.getElementById("live"), val=document.getElementById("val"),
        kern=document.getElementById("kern");
  function sync() {{
    live.textContent = txt.value || " ";
    live.style.fontSize = size.value + "px";
    val.textContent = size.value + "px";
    const on = kern.checked ? "normal" : "none";
    live.style.fontKerning = on;
    document.querySelectorAll(".spec, .cell").forEach(e => e.style.fontKerning = on);
  }}
  txt.addEventListener("input", sync);
  size.addEventListener("input", sync);
  kern.addEventListener("change", sync);
  sync();
</script>
</body>
</html>
"""
open(PREVIEW, 'w').write(HTML)
print("preview written:", PREVIEW)
