_KEEP=[]
import sys,math,json,pcbnew
BRD=sys.argv[1]; PL=json.load(open(sys.argv[2])); OUT=sys.argv[3] if len(sys.argv)>3 else BRD
CX,CY=130.7249,141.95; R=float(PL.get('_R',13.5))
b=pcbnew.LoadBoard(BRD)
# edge circle
for d in b.GetDrawings():
    if d.GetLayer()==pcbnew.Edge_Cuts: b.Remove(d); _KEEP.append(d)
c=pcbnew.PCB_SHAPE(b); c.SetShape(pcbnew.SHAPE_T_CIRCLE); c.SetLayer(pcbnew.Edge_Cuts); c.SetWidth(pcbnew.FromMM(0.05))
c.SetCenter(pcbnew.VECTOR2I(pcbnew.FromMM(CX),pcbnew.FromMM(CY))); c.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(CX+R),pcbnew.FromMM(CY))); b.Add(c)
fps={f.GetReference():f for f in b.GetFootprints()}
for ref,v in PL.items():
    if ref.startswith('_'): continue
    dx,dy,rot,side=v
    f=fps[ref]
    want_back=(side=='B')
    if f.IsFlipped()!=want_back: f.Flip(f.GetPosition(),pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetOrientationDegrees(rot)
    f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(CX+dx),pcbnew.FromMM(CY+dy)))
pcbnew.SaveBoard(OUT,b)
# ---- checks
def poly(f):
    if f.GetReference()=='BT3':
        pts=[]
        for p in f.Pads():
            bb=p.GetBoundingBox(); pts+= [(bb.GetLeft()/1e6,bb.GetTop()/1e6),(bb.GetRight()/1e6,bb.GetBottom()/1e6),(bb.GetLeft()/1e6,bb.GetBottom()/1e6),(bb.GetRight()/1e6,bb.GetTop()/1e6)]
        px,py=f.GetPosition().x/1e6,f.GetPosition().y/1e6
        for a in range(0,360,15): pts.append((px+10.2*math.cos(math.radians(a)),py+10.2*math.sin(math.radians(a))))
        return pts,True
    lay=pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd
    cy=f.GetCourtyard(lay)
    if cy.OutlineCount()>0:
        o=cy.Outline(0); pts=[(o.CPoint(i).x/1e6,o.CPoint(i).y/1e6) for i in range(o.PointCount())]
        return pts,True
    # rotated bbox from rot-0 copy
    f2=pcbnew.FOOTPRINT(f); ang=f.GetOrientationDegrees(); f2.SetOrientationDegrees(0)
    bb=f2.GetBoundingBox(False); p=f2.GetPosition()
    x0,y0,x1,y1=(bb.GetLeft()-p.x)/1e6-0.1,(bb.GetTop()-p.y)/1e6-0.1,(bb.GetRight()-p.x)/1e6+0.1,(bb.GetBottom()-p.y)/1e6+0.1
    t=math.radians(ang); px,py=p.x/1e6,p.y/1e6
    if f.IsFlipped(): pass
    out=[]
    for (x,y) in [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]:
        out.append((px+x*math.cos(t)+y*math.sin(t), py-x*math.sin(t)+y*math.cos(t)))
    return out,False
def hull(pts):
    pts=sorted(set(pts))
    if len(pts)<3: return pts
    def cr(o,a,b): return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lo=[];up=[]
    for p in pts:
        while len(lo)>=2 and cr(lo[-2],lo[-1],p)<=0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up)>=2 and cr(up[-2],up[-1],p)<=0: up.pop()
        up.append(p)
    return lo[:-1]+up[:-1]
def sat(A,B):
    for P in (A,B):
        for i in range(len(P)):
            x1,y1=P[i];x2,y2=P[(i+1)%len(P)]; nx,ny=y2-y1,x1-x2
            a=[nx*x+ny*y for x,y in A]; bb=[nx*x+ny*y for x,y in B]
            if max(a)<=min(bb)+1e-9 or max(bb)<=min(a)+1e-9: return False
    return True
polys={}
for ref,f in fps.items():
    pts,_=poly(f); polys[ref]=(hull(pts),f.IsFlipped())
probs=[]
refs=sorted(polys)
for i,a in enumerate(refs):
    for bref in refs[i+1:]:
        (A,fa),(B,fb)=polys[a],polys[bref]
        if fa!=fb: continue
        if a.startswith('TP') or bref.startswith('TP'):
            pass
        if sat(A,B): probs.append(f'overlap {a}-{bref}')
# edge: pads inside R-0.25, courtyard inside R+0.0 (USB may stick out)
for ref,f in fps.items():
    for p in f.Pads():
        bb=p.GetBoundingBox()
        for x,y in [(bb.GetLeft(),bb.GetTop()),(bb.GetRight(),bb.GetTop()),(bb.GetLeft(),bb.GetBottom()),(bb.GetRight(),bb.GetBottom())]:
            r=math.hypot(x/1e6-CX,y/1e6-CY)
            if r>R-0.2: probs.append(f'edge pad {ref}.{p.GetNumber()} r={r:.2f}'); break
    for x,y in polys[ref][0]:
        r=math.hypot(x-CX,y-CY)
        if r>R+0.05 and ref not in ('USB2','AE1'): probs.append(f'edge court {ref} r={r:.2f}'); break
# keepout
KO=PL.get('_KO')
if KO:
    x0,y0,x1,y1=[v for v in KO]
    for ref,f in fps.items():
        if ref in ('AE1',): continue
        for p in f.Pads():
            bb=p.GetBoundingBox()
            if bb.GetRight()/1e6-CX>x0 and bb.GetLeft()/1e6-CX<x1 and bb.GetBottom()/1e6-CY>y0 and bb.GetTop()/1e6-CY<y1:
                probs.append(f'keepout pad {ref}.{p.GetNumber()}'); break
        if not f.IsFlipped():
            xs=[x-CX for x,y in polys[ref][0]]; ys=[y-CY for x,y in polys[ref][0]]
            if max(xs)>x0 and min(xs)<x1 and max(ys)>y0 and min(ys)<y1 and ref not in ('AE1',): probs.append(f'keepout court {ref}')
print('\n'.join(sorted(set(probs))) or 'OK')

import os,sys; sys.stdout.flush(); os._exit(0)
