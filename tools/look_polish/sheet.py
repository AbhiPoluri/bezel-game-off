import sys,os
from PIL import Image
d=sys.argv[1]; out=sys.argv[2]
names=sorted(f[:-4] for f in os.listdir(d) if f.endswith('.png'))
ims=[Image.open(os.path.join(d,n+'.png')).convert('RGB') for n in names]
W,H=480,270
sheet=Image.new('RGB',(W*3,H*((len(ims)+2)//3)))
for i,im in enumerate(ims): sheet.paste(im.resize((W,H)),((i%3)*W,(i//3)*H))
sheet.save(out,quality=85)
