import numpy as np, pickle
from scipy.cluster.hierarchy import linkage, fcluster
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.basePen import BasePen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
import sys, os; sys.path.insert(0, os.getcwd())   # cfg.py lives in the working dir
from cfg import *

font = TTFont(BASE_TTF); gs = font.getGlyphSet(); hmtx = font['hmtx']


YLO, YHI = int(-0.30*CAP), int(1.10*CAP)
ROWS = np.arange(YLO, YHI, STEP)

class PolyPen(BasePen):
    def __init__(self, g): super().__init__(g); self.polys=[]; self.cur=[]
    def _moveTo(self,p): self.cur=[p]
    def _lineTo(self,p): self.cur.append(p)
    def _curveToOne(self,c1,c2,p):
        p0=self.cur[-1]
        for i in range(1,13):
            t=i/12; m=1-t
            self.cur.append((m**3*p0[0]+3*m*m*t*c1[0]+3*m*t*t*c2[0]+t**3*p[0],
                             m**3*p0[1]+3*m*m*t*c1[1]+3*m*t*t*c2[1]+t**3*p[1]))
    def _qCurveToOne(self,c,p):
        p0=self.cur[-1]
        for i in range(1,9):
            t=i/8; m=1-t
            self.cur.append((m*m*p0[0]+2*m*t*c[0]+t*t*p[0],
                             m*m*p0[1]+2*m*t*c[1]+t*t*p[1]))
    def _closePath(self):
        if len(self.cur)>2: self.polys.append(self.cur)
        self.cur=[]
    def _endPath(self): self._closePath()

def profiles(name):
    pen=PolyPen(gs); gs[name].draw(pen)
    if not pen.polys: return None
    L=np.full(len(ROWS),np.nan); R=np.full(len(ROWS),np.nan)
    for poly in pen.polys:
        a=np.asarray(poly); x,y=a[:,0],a[:,1]
        x2,y2=np.roll(x,-1),np.roll(y,-1)
        lo=np.minimum(y,y2); hi=np.maximum(y,y2)
        for i,yy in enumerate(ROWS):
            m=(lo<=yy)&(hi>yy)
            if not m.any(): continue
            t=(yy-y[m])/(y2[m]-y[m]); xs=x[m]+t*(x2[m]-x[m])
            L[i]=np.nanmin([L[i],xs.min()]); R[i]=np.nanmax([R[i],xs.max()])
    ink=~np.isnan(R)
    aw=hmtx[name][0]
    dL=np.clip(np.where(ink, aw-R, MAXD), -MAXD, MAXD)
    dR=np.clip(np.where(ink, L,    MAXD), -MAXD, MAXD)
    return dL,dR,ink

names=[n for n in font.getGlyphOrder() if n not in ('.notdef','space')]
P={}
for n in names:
    r=profiles(n)
    if r: P[n]=r
gl=list(P)
DL=np.array([P[n][0] for n in gl]); DR=np.array([P[n][1] for n in gl])
INK=np.array([P[n][2] for n in gl])

cR=fcluster(linkage(DL,method='ward'),NCLS,criterion='maxclust')
cL=fcluster(linkage(DR,method='ward'),NCLS,criterion='maxclust')

centR={c:(np.median(DL[cR==c],axis=0), INK[cR==c].mean(axis=0)>=0.5) for c in set(cR)}
centL={c:(np.median(DR[cL==c],axis=0), INK[cL==c].mean(axis=0)>=0.5) for c in set(cL)}

def gap(a, b):
    """Only measure where BOTH glyphs actually have ink. Empty rows are not
    space that can be removed — counting them is what crushed the punctuation."""
    dl,ia = a; dr,ib = b
    m = ia & ib
    if m.sum() < MINROWS: return None
    g = (dl+dr)[m]
    return 0.35*g.min() + 0.65*np.percentile(g,25)

cv=[]
missing=set()
for a,b in CONTROL:
    if a in P and b in P:
        v=gap((P[a][0],P[a][2]),(P[b][1],P[b][2]))
        if v is not None: cv.append(v)
    else:
        missing.update(ch for ch in (a,b) if ch not in P)
if not cv:
    sys.exit("no kerning control pair could be measured — the sheet is missing "
             f"all of: {', '.join(sorted(missing)) or '(none)'}  "
             "(need at least one full flat-sided pair, e.g. H+H or Н+Н)")
TARGET=float(np.median(cv))
print(f"target {TARGET:.0f} units (control {min(cv):.0f}-{max(cv):.0f})")

pairs={}
for a in centR:
    for b in centL:
        e=gap(centR[a],centL[b])
        if e is None: continue
        k=int(round(DAMP*(TARGET-e)))
        k=max(MINK,min(MAXK,k))
        if abs(k)>=EMIT: pairs[(a,b)]=k
v=np.array(list(pairs.values()))
print(f"class pairs {len(pairs)} of {NCLS*NCLS}   range {v.min()}..{v.max()}  mean {v.mean():.0f}")

R_of={n:cR[i] for i,n in enumerate(gl)}; L_of={n:cL[i] for i,n in enumerate(gl)}
Rmem={}; Lmem={}
for n in gl:
    Rmem.setdefault(R_of[n],[]).append(n); Lmem.setdefault(L_of[n],[]).append(n)

fea=[]
for c,ms in sorted(Rmem.items()): fea.append(f"@KR{c} = [{' '.join(sorted(ms))}];")
for c,ms in sorted(Lmem.items()): fea.append(f"@KL{c} = [{' '.join(sorted(ms))}];")
fea.append("feature kern {")
for (a,b),k in sorted(pairs.items()): fea.append(f"    pos @KR{a} @KL{b} {k};")
fea.append("} kern;")
fea="\n".join(fea)
open(KERN_FEA,'w').write(fea)
addOpenTypeFeaturesFromString(font, fea)

flat={}
for n1 in gl:
    for n2 in gl:
        k=pairs.get((R_of[n1],L_of[n2]))
        if k: flat[(n1,n2)]=k
LIMIT=LEGACY_CAP
if len(flat)>LIMIT:
    flat=dict(sorted(flat.items(),key=lambda kv:-abs(kv[1]))[:LIMIT])
    print(f"legacy kern capped to {LIMIT} (GPOS has all)")
from fontTools.ttLib.tables._k_e_r_n import KernTable_format_0
st=KernTable_format_0(); st.version=0; st.coverage=1; st.format=0; st.kernTable=flat
kt=newTable("kern"); kt.version=0; kt.kernTables=[st]
font['kern']=kt
print("legacy kern pairs:", len(flat))

font.save(KERNED_TTF)
pickle.dump((R_of,L_of,pairs), open(KERN_PKL,'wb'))

PU=[n for n in ['period','comma','colon','semicolon','exclam','question','hyphen',
                'equal','slash','parenleft','parenright','percent']
    if n in R_of and n in L_of]
pp=[pairs.get((R_of[a],L_of[b]),0) for a in PU for b in PU]
nz=[x for x in pp if x]
print(f"punct-punct: {len(nz)} of {len(PU)**2} kerned, mean {np.mean(nz) if nz else 0:.0f}")
for a,b in [("H","H"),("n","n"),("T","A"),("L","T"),("T","period"),("F","comma"),
            ("Y","o"),("period","comma"),("hyphen","hyphen"),("colon","period"),
            ("semicolon","period"),("H","period")]:
    print(f"  {a}+{b}: {pairs.get((R_of.get(a),L_of.get(b)),0)}")
