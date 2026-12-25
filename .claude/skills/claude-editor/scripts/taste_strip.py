"""strip.py: contact sheet of frames every STEP seconds between START and END, plus sound onsets in that range."""
import sys,os,subprocess,json
from PIL import Image,ImageDraw
if len(sys.argv) < 5:
    print('usage: python3 strip.py WORKDIR START_SEC END_SEC STEP_SEC  (times are global seconds; WORKDIR has window.mp4, window_start.txt, analysis.json)'); sys.exit(2)
D,a,b,step=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4])
if not step>0: sys.exit('STEP_SEC must be above 0')
S=float(open(D+'/window_start.txt').read()); V=D+'/window.mp4'
if a<S: sys.exit(f'the clip starts at {S:g} s: START_SEC must be {S:g} or later')
out=os.path.join(D,f'strip_{int(a)}_{int(b)}.jpg'); os.makedirs(D+'/frames',exist_ok=True)
def grab(want):
    """want = {jpg: seconds, rising}: the files one `ffmpeg -ss SECONDS -frames:v 1` each would write, decoding each stretch once."""
    for p in want:
        if os.path.exists(p): os.remove(p)  # an earlier run's frame must not stand in for one this file lacks
    z=subprocess.run(['ffprobe','-v','quiet','-show_entries','format=start_time','-of','csv=p=0',V],capture_output=True,text=True).stdout.strip()
    z=0 if z in ('','N/A') else float(z)  # -ss counts from here
    runs=[]
    for p,s in want.items():
        # 2 s: past that a fresh seek can cost less than decoding the gap. 100: 1,000 outputs in one ffmpeg took 0.9 GB, 100 take 0.2.
        if not runs or len(runs[-1])==100 or s-runs[-1][-1][1]>2: runs.append([])
        runs[-1].append((p,s))
    for r in runs:
        # one thread: every output would start a pool of its own, which took longer than the work
        c=['ffmpeg','-v','error','-y','-filter_threads','1','-ss',f'{r[0][1]:.3f}','-i',V]
        for p,s in r:  # one output per frame, as the JPEG encoder carries its quality setting over from frame to frame
            q=f"round({s+z:.6f}/TB)-round({r[0][1]+z:.6f}/TB)"  # where -ss would put this frame's zero, in the file's clock ticks
            c+=['-frames:v','1','-vf',f"select='gte(pts,{q})*eq(selected_n,0)',setpts='PTS-({q})',scale=240:-2",p]
        subprocess.run(c)
items=[];t=a;want={}
while t<=b:
    p=f"{D}/frames/s_{t:.2f}.jpg"
    want[p]=float(f'{t-S:.3f}'); items.append((f"{int(t//60):02d}:{t%60:05.2f}",p))
    t+=step
grab(want); items=[x for x in items if os.path.exists(x[1])]
w,h=Image.open(items[0][1]).size; cols=8; rows=(len(items)+cols-1)//cols
I=Image.new('RGB',(cols*w,rows*(h+14)),'white');d=ImageDraw.Draw(I)
for k,(l,p) in enumerate(items):
    x,y=(k%cols)*w,(k//cols)*(h+14); I.paste(Image.open(p),(x,y+14)); d.text((x+2,y+1),l,fill='black')
I.save(out,quality=80); print(out)
# onsets in range
an=json.load(open(D+'/analysis.json'))
print('onsets', [round(o+S,2) for o in an['onsets'] if a<=o+S<=b])
