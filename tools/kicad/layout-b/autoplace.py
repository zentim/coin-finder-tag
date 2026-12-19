import sys,math,json,pcbnew
sys.argv=[sys.argv[0]]+sys.argv[1:]
BRD,PLF,OUTJ=sys.argv[1],sys.argv[2],sys.argv[3]
CX,CY=130.7249,141.95
PL=json.load(open(PLF)); R=PL['_R']; KO=PL['_KO']
FIXED=PL['_fixed']; ORDER=PL['_order']; AVOID=PL.get('_avoid',[])
b=pcbnew.LoadBoard(BRD)
fps={f.GetReference():f for f in b.GetFootprints()}
def local_shape(f):
    """return (courtyard pts local at rot0, pads local rects) """
    f2=pcbnew.FOOTPRINT(f); 
    if f2.IsFlipped(): f2.Flip(f2.GetPosition(),pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f2.SetOrientationDegrees(0); f2.SetPosition(pcbnew.VECTOR2I(0,0))
    cy=f2.GetCourtyard(pcbnew.F_CrtYd)
    if cy.OutlineCount()>0:
        o=cy.Outline(0); pts=[(o.CPoint(i).x/1e6,o.CPoint(i).y/1e6) for i in range(o.PointCount())]
    else:
        bb=f2.GetBoundingBox(False); x0,y0,x1,y1=bb.GetLeft()/1e6-0.1,bb.GetTop()/1e6-0.1,bb.GetRight()/1e6+0.1,bb.GetBottom()/1e6+0.1
        pts=[(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
    pads=[]
    for p in f2.Pads():
        bb=p.GetBoundingBox(); pads.append((p.GetNumber(),p.GetNetname(),(bb.GetLeft()/1e6,bb.GetTop()/1e6,bb.GetRight()/1e6,bb.GetBottom()/1e6)))
    return pts,pads
def xf(pts,dx,dy,rot):
    t=math.radians(rot); c,s=math.cos(t),math.sin(t)
    return [(dx+x*c+y*s, dy-x*s+y*c) for x,y in pts]
def hull(pts):
    pts=sorted(set((round(a,4),round(b,4)) for a,b in pts))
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
def sat(A,B,gap=0.0):
    for P in (A,B):
        for i in range(len(P)):
            x1,y1=P[i];x2,y2=P[(i+1)%len(P)]; nx,ny=y2-y1,x1-x2; L=math.hypot(nx,ny); nx/=L; ny/=L
            a=[nx*x+ny*y for x,y in A]; bb=[nx*x+ny*y for x,y in B]
            if max(a)+gap<=min(bb)+1e-9 or max(bb)+gap<=min(a)+1e-9: return False
    return True
SH={r:local_shape(f) for r,f in fps.items()}
placed={}  # ref -> (poly, side, pads world)
def put(ref,dx,dy,rot,side):
    pts,pads=SH[ref]
    if side=='B': pts=[(-x,y) for x,y in pts]; pads=[(n,nn,(-r[2],r[1],-r[0],r[3])) for n,nn,r in pads]
    poly=hull(xf(pts,dx,dy,rot))
    pw=[]
    for n,nn,(x0,y0,x1,y1) in pads:
        c=xf([(x0,y0),(x1,y0),(x1,y1),(x0,y1)],dx,dy,rot); pw.append((n,nn,c))
    return poly,pw
for ref,(dx,dy,rot,side) in FIXED.items():
    placed[ref]=put(ref,dx,dy,rot,side)+(side,)
ko=[(KO[0],KO[1]),(KO[2],KO[1]),(KO[2],KO[3]),(KO[0],KO[3])]
avoidpolys=[[(a[0],a[1]),(a[2],a[1]),(a[2],a[3]),(a[0],a[3])] for a in AVOID]
def ok(ref,poly,pw,side):
    for x,y in poly:
        if math.hypot(x,y)>R-0.05: return False
    for n,nn,c in pw:
        for x,y in c:
            if math.hypot(x,y)>R-0.25: return False
    if side=='F' and sat(poly,ko): return False
    for ap in avoidpolys:
        if sat(poly,ap): return False
    for r,(p2,pw2,s2) in placed.items():
        if s2==side and sat(poly,p2,0.05): return False
    return True
def anchor(ref):
    nets=[nn for n,nn,_ in SH[ref][1] if nn and nn not in ('GND',)]
    pref=PL.get('_anchor',{}).get(ref)
    if pref: return tuple(pref),None
    pts=[]
    for r,(p2,pw2,s2) in placed.items():
        for n,nn,c in pw2:
            if nn in nets and nn!='/Vout' or (nn=='/Vout' and r=='U2' and '/Vout' in nets):
                pts.append((sum(x for x,y in c)/4,sum(y for x,y in c)/4))
    if not pts: return (0,0),None
    return (sum(p[0] for p in pts)/len(pts),sum(p[1] for p in pts)/len(pts)),None
res={}
for ref in ORDER:
    (ax,ay),_=anchor(ref)
    best=None
    for rot in (0,90):
        for i in range(-60,61):
            for j in range(-60,61):
                dx=ax+i*0.1; dy=ay+j*0.1
                d=math.hypot(dx-ax,dy-ay)
                if best and d>=best[0]: continue
                poly,pw=put(ref,dx,dy,rot,'F')
                if ok(ref,poly,pw,'F'): best=(d,dx,dy,rot,poly,pw)
    if not best: print('FAIL',ref); continue
    d,dx,dy,rot,poly,pw=best
    placed[ref]=(poly,pw,'F'); res[ref]=[round(dx,2),round(dy,2),rot,'F']
    print(f'{ref:8s} anchor({ax:.1f},{ay:.1f}) -> ({dx:.2f},{dy:.2f}) r{rot} d={d:.2f}')
out=dict(PL); out.update(FIXED); out.update(res)
for k in ('_fixed','_order','_anchor','_avoid'): out.pop(k,None)
json.dump(out,open(OUTJ,'w'),indent=0)
