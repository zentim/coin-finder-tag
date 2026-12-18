FC,BC=pcbnew.F_Cu,pcbnew.B_Cu
def trk(pts,w,n,layer=FC):
    for a,c in zip(pts,pts[1:]):
        t=pcbnew.PCB_TRACK(b); t.SetStart(V(*a)); t.SetEnd(V(*c)); t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(net(n)); b.Add(t)
def via(x,y,n,d=0.6,dr=0.3):
    v=pcbnew.PCB_VIA(b); v.SetPosition(V(x,y)); v.SetWidth(mm(d)); v.SetDrill(mm(dr)); v.SetNet(net(n)); v.SetLayerPair(FC,BC); b.Add(v)
def padpos(ref,num):
    f=b.FindFootprintByReference(ref)
    for p in f.Pads():
        if p.GetNumber()==num:
            q=p.GetPosition(); return (round(pcbnew.ToMM(q.x),4),round(pcbnew.ToMM(q.y),4))
def poly_zone(pts,layer,n=None,keepout=False,name=''):
    z=pcbnew.ZONE(b)
    if keepout:
        z.SetIsRuleArea(True); z.SetDoNotAllowCopperPour(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        ls=pcbnew.LSET(); ls.AddLayer(FC); ls.AddLayer(BC); z.SetLayerSet(ls)
    else:
        z.SetLayer(layer); z.SetNet(net(n)); z.SetLocalClearance(mm(0.2)); z.SetMinThickness(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL); z.SetThermalReliefGap(mm(0.25)); z.SetThermalReliefSpokeWidth(mm(0.3))
    z.SetZoneName(name)
    o=z.Outline(); o.NewOutline()
    for x,y in pts: o.Append(mm(x),mm(y))
    b.Add(z); return z
poly_zone([(99,99),(120.0,99),(120.0,106.5),(99,106.5)],None,keepout=True,name='ANT_KEEPOUT')
for k in [('U1','21'),('U1','20'),('R2','1'),('R2','2'),('AE1','1'),('AE1','2'),('C7','1'),('C7','2'),('C8','1'),('C8','2'),('C5','1'),('C6','1'),('C6','2'),('U1','22')]:
    print(k,padpos(*k))
# RF chain
p21=padpos('U1','21')
trk([p21,(113.6,110.3)],0.2,'RF_ANT')
trk([(113.6,110.3),(114.3,110.3),padpos('R2','1')],0.4,'RF_ANT')
trk([(114.3,109.4),padpos('C7','1')],0.4,'RF_ANT')
trk([padpos('R2','2'),padpos('AE1','1')],0.4,'RF_FEED')
trk([(114.3,107.0),padpos('C8','1')],0.4,'RF_FEED')
# shunt grounds and stitching
for x,y in [(116.9,109.4),(116.9,107.0),(113.5,108.3),(113.5,107.0),(115.3,108.2),(117.2,110.3)]:
    via(x,y,'GND')
trk([padpos('C7','2'),(116.9,109.4)],0.4,'GND'); trk([padpos('AE1','2'),(116.4,106.6),(116.9,107.0)],0.4,'GND'); trk([padpos('C8','2'),(116.9,107.0)],0.4,'GND')
# EP vias
for dx in (-0.6,0.6):
    for dy in (-0.6,0.6):
        via(111.0+dx,111.5+dy,'GND')
# ground stitching along keepout edge and board edges
for x in (101.5,104,106.5,109,111,118.6):
    via(x,106.9,'GND')
for y in (110,114,117.5):
    via(100.9,y,'GND')
poly_zone([(100,100),(135,100),(135,145),(100,145)],FC,'GND',name='GND_F')
poly_zone([(100,100),(135,100),(135,145),(100,145)],BC,'GND',name='GND_B')
