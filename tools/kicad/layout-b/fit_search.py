import math,sys
# math coords, board centre (0,0). Antenna at top (+y).
def rot(p,a): c,s=math.cos(a),math.sin(a); return (p[0]*c-p[1]*s,p[0]*s+p[1]*c)
def rectpts(cx,cy,w,h,n=4):
    return [(cx-w/2+w*i/n, cy-h/2+h*j/n) for i in range(n+1) for j in range(n+1)]
# holder (footprint coords, y flipped irrelevant by symmetry)
HOLD_PADS=[(-10.875,0,1.75,5.6),(10.875,0,1.75,5.6)]
HOLD_BODY=[(10.67,4.51),(10.03,5.40),(7.62,7.81),(-7.62,7.81),(-9.91,5.52),(-10.67,4.51),
           (10.67,-4.76),(7.62,-7.81),(-7.49,-7.81),(-10.54,-4.76),(-10.67,-4.13),(10.67,-4.13)]
# USB: local coords, mouth at +y=5.0 ; THT tabs and smd pads
USB_SMD=[(x,-2.362,0.6 if abs(x)>2 else 0.3,1.15) for x in (-3.2,-2.4,-1.75,-1.25,-0.75,-0.25,0.25,0.75,1.25,1.75,2.4,3.2)]
USB_THT=[(-4.32,-1.787,1.0,2.1),(4.32,-1.787,1.0,2.1),(-4.32,2.362,1.0,1.8),(4.32,2.362,1.0,1.8)]
USB_BODY=(-4.47,-2.94,4.47,5.0)
def dist_pt_rect(px,py,x0,y0,x1,y1):
    dx=max(x0-px,0,px-x1); dy=max(y0-py,0,py-y1); return math.hypot(dx,dy)
def search(R, ov_list=(0,0.5,1.0), strict_body=False, KO_DEPTH=6.05, KO_HALF=3.6, GAP=4.0):
    E=R-0.3
    sols=[]
    for ax in [x*0.5 for x in range(-6,7)]:
        ant=(ax-1.6, E-1.6, ax+1.6, E)              # antenna body rect
        ko=(ax-KO_HALF, R-KO_DEPTH, ax+KO_HALF, R+1) # keepout
        for bx10 in range(-50,51,2):
          for by10 in range(-50,51,2):
            B=(bx10/10,by10/10)
            if math.hypot(*B)>5.5: continue
            # cell gap to antenna
            g=dist_pt_rect(B[0],B[1],*ant)-10
            if g<GAP: continue
            # centre pad (r5) out of keepout
            if dist_pt_rect(B[0],B[1],*ko)<5.2: continue
            for al in range(0,180,5):
                a=math.radians(al)
                ok=True
                hp=[]
                for (px,py,w,h) in HOLD_PADS:
                    pts=[ (B[0]+q[0],B[1]+q[1]) for q in (rot(p,a) for p in rectpts(px,py,w,h,2))]
                    hp.append(pts)
                    for p in pts:
                        if math.hypot(*p)>E: ok=False;break
                        if ko[0]<=p[0]<=ko[2] and p[1]>=ko[1]: ok=False;break
                    if not ok:break
                if not ok: continue
                for p in HOLD_BODY:
                    q=rot(p,a); q=(B[0]+q[0],B[1]+q[1])
                    if math.hypot(*q)>R-0.1: ok=False;break
                if not ok: continue
                for bd in range(0,360,5):
                    b=math.radians(bd)
                    for ov in ov_list:
                        # USB local -> board: local +y outward along angle b
                        o=R+ov-5.0
                        vr=(math.cos(b),math.sin(b)); vt=(vr[1],-vr[0])
                        def P(x,y): return (vr[0]*(o+y)+vt[0]*x, vr[1]*(o+y)+vt[1]*x)
                        good=True
                        for (px,py,w,h) in USB_SMD+USB_THT:
                            for (x,y) in rectpts(px,py,w,h,2):
                                p=P(x,y)
                                if math.hypot(*p)>E: good=False;break
                                if ko[0]<=p[0]<=ko[2] and p[1]>=ko[1]: good=False;break
                            if not good:break
                        if not good: continue
                        for (px,py,w,h) in USB_THT:
                            for (x,y) in rectpts(px,py,w+0.4,h+0.4,2):
                                p=P(x,y)
                                if math.hypot(p[0]-B[0],p[1]-B[1])<10.3: good=False;break
                                for pts in hp:
                                    xs=[t[0] for t in pts]; ys=[t[1] for t in pts]
                                    # approx: distance to pad points
                                    if min(math.hypot(p[0]-t[0],p[1]-t[1]) for t in pts)<0.6: good=False;break
                                if not good:break
                            if not good:break
                        if not good: continue
                        # USB body out of keepout
                        x0,y0,x1,y1=USB_BODY
                        for (x,y) in rectpts((x0+x1)/2,(y0+y1)/2,x1-x0,y1-y0,8):
                            p=P(x,y)
                            if ko[0]<=p[0]<=ko[2] and p[1]>=ko[1]: good=False;break
                        if not good: continue
                        sols.append((ov,round(g,2),ax,B,al,bd))
    return sols
if __name__=="__main__":
    for D in map(float,sys.argv[1:]):
        s=search(D/2)
        print(D,"solutions",len(s))
        for ov in (0,0.5,1.0):
            ss=[x for x in s if x[0]==ov]
            if ss: print("  ov",ov,len(ss),"best gap",max(ss,key=lambda x:x[1]))
