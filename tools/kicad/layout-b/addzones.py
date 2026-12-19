_KEEP=[]
import sys,pcbnew,math
B=sys.argv[1]; CX,CY=130.7249,141.95
b=pcbnew.LoadBoard(B)
for z in list(b.Zones()):
    if z.GetZoneName() in ('ANT_KEEPOUT',): b.Remove(z); _KEEP.append(z)
for d in list(b.GetDrawings()):
    if d.GetLayer() in (pcbnew.Dwgs_User,) : b.Remove(d); _KEEP.append(d)
def mm(x,y): return pcbnew.VECTOR2I(pcbnew.FromMM(CX+x),pcbnew.FromMM(CY+y))
x0,y0,x1,y1=-4.6,-14.0,2.6,-7.25
z=pcbnew.ZONE(b); z.SetIsRuleArea(True); z.SetZoneName('ANT_KEEPOUT')
ls=pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu); z.SetLayerSet(ls)
z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowTracks(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
ol=z.Outline(); ol.NewOutline()
for x,y in [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]: ol.Append(pcbnew.FromMM(CX+x),pcbnew.FromMM(CY+y))
b.Add(z)
# user drawings: battery outline + keepout rect
c=pcbnew.PCB_SHAPE(b); c.SetShape(pcbnew.SHAPE_T_CIRCLE); c.SetLayer(pcbnew.Dwgs_User); c.SetWidth(pcbnew.FromMM(0.1))
c.SetCenter(mm(0,2.9)); c.SetEnd(mm(10.0,2.9)); b.Add(c)
r=pcbnew.PCB_SHAPE(b); r.SetShape(pcbnew.SHAPE_T_RECT); r.SetLayer(pcbnew.Dwgs_User); r.SetWidth(pcbnew.FromMM(0.1))
r.SetStart(mm(x0,-13.5)); r.SetEnd(mm(x1,y1)); b.Add(r)
for txt,(x,y) in [('CR2032 (back)',(0,8.5)),('ANT KEEPOUT',(-1.0,-8.3))]:
    t=pcbnew.PCB_TEXT(b); t.SetText(txt); t.SetLayer(pcbnew.Dwgs_User); t.SetPosition(mm(x,y)); t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8),pcbnew.FromMM(0.8))); b.Add(t)
pcbnew.SaveBoard(B,b); print('zones ok')

import os,sys; sys.stdout.flush(); os._exit(0)
