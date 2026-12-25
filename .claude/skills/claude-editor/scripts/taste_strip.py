"""strip.py: contact sheet of frames every STEP seconds between START and END, plus sound onsets in that range."""
import sys,os,subprocess,json
from PIL import Image,ImageDraw
if len(sys.argv) < 5:
    print('usage: python3 strip.py WORKDIR START_SEC END_SEC STEP_SEC  (times are global seconds; WORKDIR has window.mp4, window_start.txt, analysis.json)'); sys.exit(2)
D,a,b,step=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4])
S=float(open(D+'/window_start.txt').read()); V=D+'/window.mp4'
if a<S: sys.exit(f'the clip starts at {S:g} s: START_SEC must be {S:g} or later')
out=os.path.join(D,f'strip_{int(a)}_{int(b)}.jpg'); os.makedirs(D+'/frames',exist_ok=True)
items=[];t=a
while t<=b:
    p=f"{D}/frames/s_{t:.2f}.jpg"
    subprocess.run(['ffmpeg','-v','error','-y','-ss',f'{t-S:.3f}','-i',V,'-frames:v','1','-vf','scale=240:-2',p])
    if os.path.exists(p): items.append((f"{int(t//60):02d}:{t%60:05.2f}",p))
    t+=step
w,h=Image.open(items[0][1]).size; cols=8; rows=(len(items)+cols-1)//cols
I=Image.new('RGB',(cols*w,rows*(h+14)),'white');d=ImageDraw.Draw(I)
for k,(l,p) in enumerate(items):
    x,y=(k%cols)*w,(k//cols)*(h+14); I.paste(Image.open(p),(x,y+14)); d.text((x+2,y+1),l,fill='black')
I.save(out,quality=80); print(out)
# onsets in range
an=json.load(open(D+'/analysis.json'))
print('onsets', [round(o+S,2) for o in an['onsets'] if a<=o+S<=b])
