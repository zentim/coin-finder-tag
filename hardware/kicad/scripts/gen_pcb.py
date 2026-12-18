import pcbnew, re, sys, os
K='/home/claude/coin-finder-tag/hardware/kicad'
SYS='/usr/share/kicad/footprints'
NET='/tmp/n.net'
OUT=sys.argv[1]
mm=pcbnew.FromMM
def V(x,y): return pcbnew.VECTOR2I(mm(x),mm(y))
s=open(NET).read()
comps=re.findall(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)\s*\(footprint "([^"]*)"\)',s)
padnet={}
for m in re.finditer(r'\(net \(code "\d+"\) \(name "([^"]+)"\)(.*?)\)\)\s*(?=\(net|\)$)',s,re.S):
    n=m.group(1).lstrip('/')
    if n.startswith('unconnected'): continue
    for ref,pin in re.findall(r'\(ref "([^"]+)"\) \(pin "([^"]+)"',m.group(2)):
        padnet[(ref,pin)]=n
b=pcbnew.BOARD()
b.SetCopperLayerCount(2)
ds=b.GetDesignSettings()
ds.SetBoardThickness(mm(1.0))
ds.m_TrackMinWidth=mm(0.15); ds.m_MinClearance=mm(0.15); ds.m_ViasMinSize=mm(0.5); ds.m_MinThroughDrill=mm(0.3)
ds.m_CopperEdgeClearance=mm(0.3); ds.m_HoleToHoleMin=mm(0.25); ds.m_HoleClearance=mm(0.25)
nc=ds.m_NetSettings.m_DefaultNetClass
nc.SetClearance(mm(0.15)); nc.SetTrackWidth(mm(0.2)); nc.SetViaDiameter(mm(0.6)); nc.SetViaDrill(mm(0.3))
nets={}
def net(n):
    if n not in nets:
        ni=pcbnew.NETINFO_ITEM(b,n); b.Add(ni); nets[n]=ni
    return nets[n]
for n in sorted(set(padnet.values())): net(n)
# outline 35x45 with 1 mm corner radius
X0,Y0,W,H=100,100,35,45; R=1.0
def seg(a,b_):
    sh=pcbnew.PCB_SHAPE(b); sh.SetShape(pcbnew.SHAPE_T_SEGMENT); sh.SetStart(V(*a)); sh.SetEnd(V(*b_)); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(mm(0.1)); b.Add(sh)
def arc(c,st,ang):
    sh=pcbnew.PCB_SHAPE(b); sh.SetShape(pcbnew.SHAPE_T_ARC); sh.SetCenter(V(*c)); sh.SetStart(V(*st)); sh.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(ang,pcbnew.DEGREES_T)); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(mm(0.1)); b.Add(sh)
x1,y1=X0+W,Y0+H
seg((X0+R,Y0),(x1-R,Y0)); seg((x1,Y0+R),(x1,y1-R)); seg((x1-R,y1),(X0+R,y1)); seg((X0,y1-R),(X0,Y0+R))
arc((x1-R,Y0+R),(x1-R,Y0),90); arc((x1-R,y1-R),(x1,y1-R),90); arc((X0+R,y1-R),(X0+R,y1),90); arc((X0+R,Y0+R),(X0,Y0+R),90)
PL={ # ref: (x,y,rot)
 'AE1':(114.3,106.0,0),
 'U1':(111.0,111.5,0),
 'R2':(114.3,108.0,90),
 'C7':(115.75,109.4,0),
 'C8':(115.75,107.0,0),
 'C5':(115.2,111.1,0),
 'Y1':(116.6,113.4,0),
 'Y2':(106.0,108.9,180),
 'C6':(112.6,107.9,90),
 'C4':(103.4,110.1,90),
 'L1':(105.0,112.0,180),
 'C2':(107.6,113.4,90),
 'C3':(106.3,113.8,90),
 'C1':(103.5,127.2,90),
 'TP1':(101.8,121.7,90),
 'BT1':(117.5,134.0,0),
 'BZ1':(129.5,116.2,0),
 'SW1':(130.6,104.3,0),
 'Q1':(122.0,114.0,0),
 'R3':(121.6,117.0,0),
 'D1':(124.0,109.8,0),
 'R4':(121.2,110.2,90),
 'R5':(119.4,119.6,0),
 'D2':(122.2,119.6,0),
}
for ref,val,fp in comps:
    lib,name=fp.split(':')
    path=os.path.join(K,'coin-finder-tag.pretty') if lib=='coin-finder-tag' else os.path.join(SYS,lib+'.pretty')
    f=pcbnew.FootprintLoad(path,name)
    if f is None: raise SystemExit('missing '+fp)
    f.SetReference(ref); f.SetValue(val); f.SetFPID(pcbnew.LIB_ID(lib,name))
    b.Add(f)
    x,y,r=PL[ref]; f.SetPosition(V(x,y)); f.SetOrientationDegrees(r)
    for p in f.Pads():
        n=padnet.get((ref,p.GetNumber()))
        if n: p.SetNet(net(n))
    if ref in ('C7','C8','Y2','TP1'):
        f.SetAttributes(f.GetAttributes()|pcbnew.FP_EXCLUDE_FROM_BOM|pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    f.Reference().SetTextSize(V(0.8,0.8)); f.Reference().SetTextThickness(mm(0.15))
exec(open('/home/claude/work/pcb_route.py').read())
b.Save(OUT)
