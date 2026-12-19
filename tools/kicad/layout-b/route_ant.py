_KEEP=[]
import sys,os,pcbnew
B=sys.argv[1]; CX,CY=130.7249,141.95
b=pcbnew.LoadBoard(B)
NETS=('/RF_FEED','/RF_ANT','Net-(U2-VINTA)')
# remove previous antenna-section items
for t in list(b.GetTracks()):
    if t.GetNetname() in NETS or (t.GetNetname()=='GND' and t.GetLayer()!=pcbnew.UNDEFINED_LAYER and t.Type()==pcbnew.PCB_VIA_T and getattr(t,'_x',0)==0):
        b.Remove(t); _KEEP.append(t)
def P(x,y): return pcbnew.VECTOR2I(pcbnew.FromMM(CX+x),pcbnew.FromMM(CY+y))
def trk(net,pts,w):
    ni=b.FindNet(net)
    for a,c in zip(pts,pts[1:]):
        t=pcbnew.PCB_TRACK(b); t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(pcbnew.F_Cu); t.SetNet(ni); b.Add(t)
def via(x,y,net='GND'):
    v=pcbnew.PCB_VIA(b); v.SetPosition(P(x,y)); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3)); v.SetNet(b.FindNet(net)); b.Add(v)
# RF feed: antenna pad 1 -> R2.1, plus shunt C14
trk('/RF_FEED',[(0.7,-12.0),(2.3,-12.0),(3.1,-11.2),(3.1,-11.11)],0.6)
trk('/RF_FEED',[(3.1,-11.11),(4.02,-11.1)],0.5)
# RF ant: R2.2 -> U2 pin 21, plus shunt C15
trk('/RF_ANT',[(3.1,-10.09),(4.02,-10.05)],0.5)
trk('/RF_ANT',[(3.1,-10.09),(3.1,-6.9)],0.6)
trk('/RF_ANT',[(3.1,-6.9),(2.9,-6.0),(2.9,-5.0)],0.25)
# VINTA decoupling
trk('Net-(U2-VINTA)',[(3.95,-6.12),(3.95,-5.85),(3.3,-5.55),(3.3,-5.0)],0.2)
# GND: shunt caps and C13 to vias, stitching
trk('GND',[(4.98,-11.1),(5.7,-11.1)],0.4); via(5.7,-11.1)
trk('GND',[(4.98,-10.05),(5.7,-10.05)],0.4); via(5.7,-10.05)
trk('GND',[(3.95,-7.08),(3.95,-7.75)],0.4); via(3.95,-7.75)
for x,y in [(3.95,-8.9),(2.2,-6.0),(2.2,-6.9)]: via(x,y)
pcbnew.SaveBoard(B,b); print('routed'); sys.stdout.flush(); os._exit(0)
