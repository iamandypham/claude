"""analyze.py WORKDIR CITE_SEC
Expects WORKDIR/window.mp4 (+ window_start.txt = global offset) and optional full.*.json3 captions.
Writes cuts, both-sides frames, contact sheets, audio-at-cut table, window transcript."""
import sys, os, json, glob, subprocess, re
import numpy as np
if len(sys.argv) < 3:
    print('usage: python3 analyze.py WORKDIR CITE_SEC  (WORKDIR has window.mp4 + window_start.txt; optional full*.json3 captions)'); sys.exit(2)
D, CITE = sys.argv[1], float(sys.argv[2])
V = os.path.join(D, 'window.mp4')
S = float(open(os.path.join(D, 'window_start.txt')).read().strip() or 0)
FR = os.path.join(D, 'frames'); os.makedirs(FR, exist_ok=True)
def ts(x):
    x = x + S; return f"{int(x//60):02d}:{x%60:05.2f}"

# 1. cuts
out = subprocess.run(['ffmpeg', '-hide_banner', '-i', V, '-vf', "select='gt(scene,0.28)',showinfo", '-an', '-f', 'null', '-'],
                     capture_output=True, text=True).stderr
cuts = [float(m) for m in re.findall(r'pts_time:([0-9.]+)', out)]
dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', V], capture_output=True, text=True).stdout)

# 2. audio
import librosa
WAV = os.path.join(D, 'window.wav')  # librosa 1.x cannot open mp4
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', V, '-ac', '1', '-ar', '22050', WAV], check=True)
y, sr = librosa.load(WAV, sr=22050, mono=True)
hop = 512
rms = librosa.feature.rms(y=y, hop_length=hop)[0]; db = 20*np.log10(rms+1e-6)
t_rms = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, hop_length=hop, units='time', delta=0.25)
tempo, beats = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr, hop_length=hop, units='time')
tempo = float(np.atleast_1d(tempo)[0])
def mdb(a, b):
    m = (t_rms >= a) & (t_rms < b); return float(np.mean(db[m])) if m.any() else None
rows = []
for c in cuts:
    near = [o - c for o in onsets if abs(o - c) <= 0.5]
    nb = min(beats, key=lambda b: abs(b - c)) - c if len(beats) else None
    rows.append(dict(t=round(c, 3), gt=ts(c), db_before=mdb(c-0.5, c), db_after=mdb(c, c+0.5),
                     onset_offset_ms=round(1000*min(near, key=abs)) if near else None,
                     beat_offset_ms=round(1000*nb) if nb is not None else None))
# loudness timeline every 1 s (for music drop spotting)
lt = [(round(s), mdb(s, s+1)) for s in np.arange(0, dur, 1.0)]

# 3. frames both sides of each cut (cap 48 cuts nearest the cite)
order = sorted(cuts, key=lambda c: abs(c + S - CITE))[:48]
order.sort()
from PIL import Image, ImageDraw
pairs = []
for i, c in enumerate(order):
    a = os.path.join(FR, f'cut{i:02d}_A_{c:.2f}.jpg'); b = os.path.join(FR, f'cut{i:02d}_B_{c:.2f}.jpg')
    for t, p in ((max(c-0.06, 0), a), (c+0.06, b)):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', V, '-frames:v', '1', '-vf', 'scale=320:-2', p])
    if os.path.exists(a) and os.path.exists(b): pairs.append((c, a, b))
def sheet(items, path, cols):
    if not items: return
    im0 = Image.open(items[0][1]); w, h = im0.size
    rowsn = (len(items)+cols-1)//cols
    S_ = Image.new('RGB', (cols*w, rowsn*(h+16)), 'white'); dr = ImageDraw.Draw(S_)
    for k, (lab, p) in enumerate(items):
        x, yy = (k % cols)*w, (k//cols)*(h+16)
        S_.paste(Image.open(p).resize((w, h)), (x, yy+16)); dr.text((x+3, yy+2), lab, fill='black')
    S_.save(path, quality=80)
# pair sheets: 4 pairs per row (A,B,A,B...), 6 rows per sheet
items = []
for i, (c, a, b) in enumerate(pairs):
    items += [(f'#{i} A {ts(c)}', a), (f'#{i} B', b)]
for k in range(0, len(items), 48):
    sheet(items[k:k+48], os.path.join(D, f'cuts_sheet_{k//48}.jpg'), 8)
# overview: a frame every 4 s
ov = []
for k, t in enumerate(np.arange(0, dur, 4.0)):
    p = os.path.join(FR, f'ov_{k:03d}.jpg')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', V, '-frames:v', '1', '-vf', 'scale=320:-2', p])
    if os.path.exists(p): ov.append((ts(t), p))
sheet(ov, os.path.join(D, 'overview_sheet.jpg'), 8)

# 4. transcript (window + full skim)
tw, tf = [], []
js = sorted(glob.glob(os.path.join(D, 'full*.json3')))
if js:
    ev = json.load(open(js[0])).get('events', [])
    for e in ev:
        if 'segs' not in e: continue
        st = e.get('tStartMs', 0)/1000; txt = ''.join(s.get('utf8', '') for s in e['segs']).strip()
        if not txt: continue
        tf.append(f"{int(st//60):02d}:{st%60:04.1f} {txt}")
        if S - 1 <= st <= S + dur + 1: tw.append(f"{int(st//60):02d}:{st%60:04.1f} {txt}")
open(os.path.join(D, 'transcript_window.txt'), 'w').write('\n'.join(tw))
open(os.path.join(D, 'transcript_full.txt'), 'w').write('\n'.join(tf))
json.dump(dict(window_start=S, duration=dur, cite=CITE, n_cuts=len(cuts), tempo=tempo, cuts=rows,
               loudness_1s=lt, onsets=[round(o, 2) for o in onsets]), open(os.path.join(D, 'analysis.json'), 'w'), indent=1)
print(D, 'dur', round(dur), 'cuts', len(cuts), 'tempo', round(tempo), 'pairs', len(pairs), 'tw lines', len(tw))
