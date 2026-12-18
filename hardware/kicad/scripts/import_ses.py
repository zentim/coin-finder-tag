import sys, re, pcbnew
def parse(t):
    tok=re.findall(r'\(|\)|"[^"]*"|[^\s()]+',t); st=[[]]
    for x in tok:
        if x=='(': st.append([])
        elif x==')': l=st.pop(); st[-1].append(l)
        else: st[-1].append(x.strip('"'))
    return st[0][0]
def find(n,k):
    for c in n:
        if isinstance(c,list) and c and c[0]==k: yield c
src,ses,dst=sys.argv[1:4]
b=pcbnew.LoadBoard(src)
for t in list(b.GetTracks()): b.Delete(t)
s=parse(open(ses).read())
res=next(find(next(find(s,'routes')),'resolution'))
scale=1e6/ {'um':1000,'mm':1}[res[1]]/float(res[2])  # units -> nm
def P(x,y): return pcbnew.VECTOR2I(int(float(x)*scale), int(-float(y)*scale))
nets={b.FindNet(n).GetNetname():b.FindNet(n) for n in [str(x) for x in []]}
def NET(n): return b.FindNet(n)
nt=nv=0
for net in find(next(find(next(find(s,'routes')),'network_out')),'net'):
    ni=NET(net[1]); assert ni, net[1]
    for w in find(net,'wire'):
        p=next(find(w,'path')); lay=b.GetLayerID(p[1]); wd=int(float(p[2])*scale); c=p[3:]
        pts=[P(c[i],c[i+1]) for i in range(0,len(c),2)]
        for a,z in zip(pts,pts[1:]):
            t=pcbnew.PCB_TRACK(b); t.SetStart(a); t.SetEnd(z); t.SetWidth(wd); t.SetLayer(lay); t.SetNet(ni); b.Add(t); nt+=1
    for v in find(net,'via'):
        m=re.search(r'_(\d+):(\d+)_um',v[1]); vv=pcbnew.PCB_VIA(b); vv.SetPosition(P(v[2],v[3]))
        vv.SetWidth(int(m.group(1))*1000); vv.SetDrill(int(m.group(2))*1000); vv.SetNet(ni); b.Add(vv); nv+=1
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(dst); print('tracks',nt,'vias',nv)
pcbnew.WriteDRCReport(b,'/tmp/drc2.rpt',pcbnew.EDA_UNITS_MILLIMETRES,True)
