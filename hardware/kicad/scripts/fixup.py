import sys, pcbnew
src,dst=sys.argv[1:3]
b=pcbnew.LoadBoard(src)
mm=pcbnew.FromMM
gnd=b.FindNet('GND')
def via(x,y):
    v=pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(mm(x),mm(y))); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd); b.Add(v)
def trk(a,z,w=0.3):
    t=pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(mm(a[0]),mm(a[1]))); t.SetEnd(pcbnew.VECTOR2I(mm(z[0]),mm(z[1]))); t.SetWidth(mm(w)); t.SetLayer(pcbnew.F_Cu); t.SetNet(gnd); b.Add(t)
for (px,py),(vx,vy) in [((106.3,113.32),tuple(map(float,sys.argv[3].split(',')))),((117.7,114.25),tuple(map(float,sys.argv[4].split(','))))]:
    via(vx,vy); trk((px,py),(vx,vy))
for r in ['C2','C3','C5','C6','R2','R3','Q1','AE1','L1']:
    b.FindFootprintByReference(r).Reference().SetVisible(False)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(dst)
pcbnew.WriteDRCReport(b,'/tmp/drc4.rpt',pcbnew.EDA_UNITS_MILLIMETRES,True)
