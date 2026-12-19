import sys
from PIL import Image,ImageDraw,ImageFont
src,dst,side=sys.argv[1],sys.argv[2],sys.argv[3]
im=Image.open(src).convert('RGB'); W,H=im.size; px=im.load()
# board bbox: non-background pixels (background white-ish)
xs=[];ys=[]
for y in range(0,H,2):
    for x in range(0,W,2):
        r,g,b=px[x,y]
        if g>r+15 and g>b: xs.append(x); ys.append(y)
x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
cx,cy=(x0+x1)/2,(y0+y1)/2; s=(x1-x0)/27.0
def P(x,y):
    if side=='bot': x=-x
    return (cx+x*s, cy+y*s)
d=ImageDraw.Draw(im,'RGBA')
try: f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',int(0.9*s))
except: f=ImageFont.load_default()
# keepout
a=P(-4.6,-13.5); b=P(2.6,-7.25)
d.rectangle([min(a[0],b[0]),a[1],max(a[0],b[0]),b[1]],outline=(255,216,74,255),width=5,fill=(255,216,74,40))
# battery
c=P(0,2.9); r=10*s
d.ellipse([c[0]-r,c[1]-r,c[0]+r,c[1]+r],outline=(80,170,255,255),width=5)
d.text(P(-3.3 if side=='top' else 3.3,-9.6),'ANT KEEPOUT',font=f,fill=(255,216,74,255))
d.text(P(-5.5 if side=='top' else 5.5,12.0) ,'CR2032 (back side)',font=f,fill=(80,170,255,255))
im.save(dst); print(dst,(x0,x1,y0,y1))
