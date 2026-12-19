_KEEP=[]
import sys,pcbnew,xml.etree.ElementTree as ET
BRD,NET=sys.argv[1],sys.argv[2]
KD='/home/claude/coin-finder-tag/hardware/kicad'
LIBS={'coin-finder-tag':KD+'/coin-finder-tag.pretty','JLCImport':KD+'/JLCImport.pretty'}
b=pcbnew.LoadBoard(BRD)
r=ET.parse(NET).getroot()
comps={}
for c in r.find('components'):
    ref=c.get('ref'); fields={f.get('name'):(f.text or '') for f in c.find('fields')} if c.find('fields') is not None else {}
    fields['Datasheet']=c.findtext('datasheet') or fields.get('Datasheet','')
    fields['Description']=c.findtext('description') or ''
    comps[ref]=dict(value=c.findtext('value'),fp=c.findtext('footprint'),ts=c.findtext('tstamps'),fields=fields)
nets={}
for n in r.find('nets'):
    for nd in n.findall('node'): nets[(nd.get('ref'),nd.get('pin'))]=n.get('name')
existing={f.GetReference():f for f in b.GetFootprints()}
removed=[];added=[];replaced=[]
for ref,f in existing.items():
    if ref not in comps: b.Remove(f); _KEEP.append(f); removed.append(ref)
netinfo={}
def getnet(name):
    if name not in netinfo:
        ni=b.FindNet(name)
        if ni is None: ni=pcbnew.NETINFO_ITEM(b,name); b.Add(ni)
        netinfo[name]=ni
    return netinfo[name]
for ref,c in comps.items():
    lib,name=c['fp'].split(':')
    f=existing.get(ref) if ref not in removed else None
    if f is not None and str(f.GetFPID().GetLibItemName())!=name:
        pos=f.GetPosition(); layer=f.GetLayer(); b.Remove(f); _KEEP.append(f); f=None; replaced.append(ref)
    if f is None:
        f=pcbnew.FootprintLoad(LIBS[lib],name); f.SetFPID(pcbnew.LIB_ID(lib,name))
        f.SetReference(ref); b.Add(f)
        f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(100),pcbnew.FromMM(100)))
        if ref not in replaced: added.append(ref)
    f.SetValue(c['value'])
    ds=r.find('components')
    f.SetPath(pcbnew.KIID_PATH('/'+c['ts']))
    for k,v in c['fields'].items():
        if k=='Footprint': continue
        if v or k in ('Datasheet','Description'):
            if k=='Description': f.SetLibDescription(v)
            f.SetField(k,v)
    for p in f.Pads():
        num=p.GetNumber()
        if not num: continue
        nm=nets.get((ref,num))
        if nm and nm.startswith('unconnected-('): nm='unconnected-('+nm[len('unconnected-('):].replace('/','{slash}')
        if nm is None: p.SetNetCode(0)
        else: p.SetNet(getnet(nm))
# remove nets no longer used
pcbnew.SaveBoard(BRD,b)
print('removed',removed,'added',added,'replaced',replaced)

import os,sys; sys.stdout.flush(); os._exit(0)
