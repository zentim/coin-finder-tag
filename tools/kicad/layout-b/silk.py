import sys,os,pcbnew
B=sys.argv[1]; b=pcbnew.LoadBoard(B)
for f in b.GetFootprints():
    for fld in f.GetFields():
        if fld.GetName()=='Reference':
            fld.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8),pcbnew.FromMM(0.8))); fld.SetTextThickness(pcbnew.FromMM(0.15))
        elif fld.GetName()=='Value':
            fld.SetVisible(False)
        else:
            fld.SetVisible(False)
pcbnew.SaveBoard(B,b); print('silk ok'); sys.stdout.flush(); os._exit(0)
