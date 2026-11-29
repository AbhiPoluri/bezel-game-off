"""Contact sheet of every M2 district (qa/out/procgen/m2/seed_*.json) by shape family, all at one
scale: qa/out/procgen/m2/families.png.   python3 -I tools/procgen/family_sheet.py"""
import json, glob
from PIL import Image, ImageDraw, ImageFont
INK=(14,15,17); BONE=(230,228,222); GRID=(38,40,44); MUTED=(138,140,144)
TIER={"shared":(230,228,222),"speed":(143,85,255),"safe":(126,232,220),"bside":(255,210,31)}
S=2; C=330; cols=6; rows=5
W,H=cols*C, rows*C+60
img=Image.new("RGB",(W*S,H*S),INK); dr=ImageDraw.Draw(img)
F=lambda n,b=False: ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial%s.ttf"%(" Bold" if b else ""),n*S)
dr.text((20*S,16*S),"30 generated districts by shape family, from above (same scale; thicker and brighter = higher)",fill=BONE,font=F(20,True))
files=sorted(glob.glob("qa/out/procgen/m2/seed_*.json"),key=lambda f:(["ring","s","blocky","zigzag","spiral"].index(json.load(open(f))["family"]),int(f.split("_")[-1][:-5])))
k=(C-50)/180.0  # same scale for all: 180 m per cell
for n,f in enumerate(files):
    d=json.load(open(f)); ox=(n%cols)*C; oy=60+(n//cols)*C
    pts=[q for e in d["edges"].values() for q in e["line"]]
    x0,x1=min(q[0] for q in pts),max(q[0] for q in pts); z0,z1=min(q[2] for q in pts),max(q[2] for q in pts)
    ylo,yhi=min(q[1] for q in pts),max(q[1] for q in pts)
    cx,cz=(x0+x1)/2,(z0+z1)/2
    P=lambda x,z:((ox+C/2+(x-cx)*k)*S,(oy+C/2+10+(z-cz)*k)*S)
    dr.rectangle([(ox+8)*S,(oy+8)*S,(ox+C-8)*S,(oy+C-8)*S],outline=GRID,width=S)
    segs=[]
    for e in d["edges"].values():
        L=e["line"]
        for a,b in zip(L[::2],L[2::2]): segs.append(((a[1]+b[1])/2,a,b,e["tier"]))
    segs.sort(key=lambda q:q[0])
    for y,a,b,t in segs:
        u=(y-ylo)/max(1,yhi-ylo); w=1.5+u*4.5
        dr.line([P(a[0],a[2]),P(b[0],b[2])],fill=INK,width=int((w+4)*S))
        dr.line([P(a[0],a[2]),P(b[0],b[2])],fill=tuple(int(v*(0.45+0.55*u)) for v in TIER[t]),width=int(w*S))
    for h in d["hubs"].values():
        c=P(h["x"],h["z"]); r=4*S
        col=(255,255,255) if h["kind"] in("entry","exit") else BONE
        dr.ellipse([c[0]-r,c[1]-r,c[0]+r,c[1]+r],fill=INK,outline=col,width=2*S)
    e=d["hubs"]["entry"]; c=P(e["x"],e["z"]); dr.text((c[0]+6*S,c[1]-6*S),"in",fill=BONE,font=F(11,True))
    e=d["hubs"]["exit"]; c=P(e["x"],e["z"]); dr.text((c[0]+6*S,c[1]-6*S),"out",fill=BONE,font=F(11,True))
    times=sorted(r["secs"] for r in d["routes"].values())
    sk=d.get("drop_skips",[]); ez=sum(x["easy"] for x in sk); hd=len(sk)-ez
    dr.text(((ox+16)*S,(oy+14)*S),f"{d['family']}  ·  seed {d['seed']}",fill=BONE,font=F(13,True))
    dr.text(((ox+16)*S,(oy+34)*S),f"{x1-x0:.0f}x{z1-z0:.0f} m · {ylo:+.0f}..{yhi:+.0f} m · skips: {ez} easy, {hd} hard",fill=MUTED,font=F(10))
img.resize((W,H),Image.LANCZOS).save("qa/out/procgen/m2/families.png"); print("ok")
