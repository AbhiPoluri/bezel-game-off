# Wren, elegant take: front-facing, calm half-lidded gaze, sharp cheekbones, centre part, long
# straight hair falling past the shoulders. The hair is a separate mask so the ASCII pass can draw
# it as vertical strands (| ! : .) and the face as a dense ramp.
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import numpy as np, random, math
W=H=400
random.seed(5)
face=Image.new('L',(W,H),0); fd=ImageDraw.Draw(face)
hair=Image.new('L',(W,H),0); hd=ImageDraw.Draw(hair)
# hair mass: crown to the bottom edge, falling in front of the shoulders
hd.polygon([(200,30),(150,42),(118,80),(104,140),(100,220),(92,320),(84,400),(316,400),(308,320),(300,220),(296,140),(282,80),(250,42)],fill=255)
# neck and a little shoulder/collar (mostly behind hair)
fd.polygon([(176,250),(224,250),(230,320),(170,320)],fill=150)
fd.polygon([(120,400),(150,330),(185,312),(215,312),(250,330),(280,400)],fill=70)
# face: oval with a narrow chin
fd.polygon([(146,130),(150,100),(172,80),(200,74),(228,80),(250,100),(254,130),(252,175),(242,215),(222,250),(200,262),(178,250),(158,215),(148,175)],fill=210)
fa=np.array(face,dtype=float)
yy,xx=np.mgrid[0:H,0:W]
# soft modelling: darker toward the face edges, light on the cheekbones and nose bridge
edge=np.exp(-(((xx-200)/62)**2+((yy-170)/110)**2))
fa=np.where(fa>180, 120+95*edge, fa)
for cx in (166,234):
    fa+=np.where(fa>100, 28*np.exp(-(((xx-cx)/16)**2+((yy-190)/10)**2)),0)
fa+=np.where(fa>100, 22*np.exp(-(((xx-200)/5)**2+((yy-175)/30)**2)),0)
face=Image.fromarray(np.clip(fa,0,255).astype('uint8')); fd=ImageDraw.Draw(face)
# eye sockets, eyes (almond, half-lidded, dark iris, a catchlight), heavy upper lid lines
for cx,s in ((174,-1),(226,1)):
    fd.ellipse((cx-26,148,cx+26,180),fill=130)
    fd.polygon([(cx-22,166),(cx-8,158),(cx+10,158),(cx+22,165),(cx+8,171),(cx-10,171)],fill=230)
    fd.ellipse((cx-9,157,cx+9,172),fill=5)
    fd.pieslice((cx-23,152,cx+23,178),195,345,fill=20)   # lid closes over the top of the eye
    fd.line([(cx-24,165),(cx-8,156),(cx+10,156),(cx+24,163)],fill=5,width=5)
    fd.point((cx+2*s,164),fill=240)
    # thin arched brows
    fd.line([(cx-22*1,147),(cx-6,140),(cx+10,140),(cx+22,145)] if s>0 else [(cx-22,145),(cx-10,140),(cx+6,140),(cx+22,147)],fill=40,width=5)
# nose: a shadow down one side, a soft tip
fd.line([(204,176),(207,206),(200,214)],fill=120,width=2)
fd.ellipse((193,206,207,216),fill=170)
# lips: defined upper, fuller lower with a highlight
fd.polygon([(181,232),(193,228),(200,230),(207,228),(219,232),(200,236)],fill=55)
fd.polygon([(183,233),(200,237),(217,233),(210,242),(200,244),(190,242)],fill=120)
fd.line([(196,239),(204,239)],fill=185,width=2)
face=face.filter(ImageFilter.GaussianBlur(1.2))
# hair falls over the face edges: cut the hair mask out where the face is, but leave the
# temples and cheeks partly covered (strands in front)
ha=np.array(hair,dtype=float)/255
fm=np.array(face,dtype=float)>90
# strands in front of the face sides
front=np.zeros_like(ha)
for x0 in list(range(140,160,3))+list(range(242,262,3)):
    for y in range(90,300):
        x=int(x0+3*math.sin(y/40+x0))
        if 0<=x<W: front[y,x]=1
ha=np.where(fm, front, ha)
# centre part
for y in range(30,80): ha[y,198:202]=0
np.save('hair_mask.npy',ha)
face.save('face_src.png')
