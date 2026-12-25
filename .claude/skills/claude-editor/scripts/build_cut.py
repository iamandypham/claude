"""Cut, caption and render one short from a config.

Usage: python3 build_cut.py config.json [brief.json] [--draft]
Writes WORK/NAME_master.mp4, NAME_preview.mp4 and NAME_report.json. --draft writes only WORK/draft/NAME_draft.mp4 (720p, same
cuts, captions and hook, fast encode, rough loudness) and leaves the master's files alone. Use it while you change cuts or titles, then render once without it: checks
and delivery need the master.
"""
import json, os, re, subprocess, sys
DRAFT="--draft" in sys.argv
if DRAFT: sys.argv.remove("--draft")
if len(sys.argv)<2: sys.exit(__doc__)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_brief import find, validate, words_in_cut
from check_render import probe, upright
cfg=json.load(open(sys.argv[1])); BASE=os.path.dirname(os.path.abspath(sys.argv[1]))
W=find(cfg["work"],BASE); SRC=find(cfg["src"],BASE)
if DRAFT: W=os.path.join(W,"draft"); os.makedirs(W,exist_ok=True)  # own captions and words, so the master's files stay true
_errs,_warns=validate(cfg, json.load(open(sys.argv[2])) if len(sys.argv)>2 else None, base=BASE)
for _w in _warns: print("WARN",_w)
if _errs:
    for _e in _errs: print("ERROR",_e)
    sys.exit("check_brief failed: fix the config/brief, nothing rendered")
if not cfg["words"]: sys.exit("no words file: nothing to caption or check, nothing rendered")
segs=cfg["segments"]
out=words_in_cut(cfg,BASE); off=sum(b-a for a,b in segs)
FONTS=os.path.expanduser(cfg.get("fonts_dir","~/.fonts"))
tail=cfg.get("tail",0.3)  # R-104 end hold
total=off+tail
def ts(t):
    h=int(t//3600);m=int(t%3600//60);s=t%60;return f"{h}:{m:02d}:{s:05.2f}"
cap_y=cfg.get("cap_margin_v",540); hook=cfg["hook"]
look=cfg.get("hook_look","V1"); hm=cfg.get("hook_margin_v",310)
from design_rules import HOOK_LOOKS as HS, CAP, ACCENT, rgb  # one copy of the looks; validate() checks fonts/contrast
fn,fs,pc,oc,bc,sx,sy,sp,bs,ol,sh=HS[look]
fn=cfg.get('font_hook',fn); r,g,b=rgb(cfg.get('accent',ACCENT)); acc=f"&H00{b:02X}{g:02X}{r:02X}&"
HOOK_STYLE=f"Style: Hook,{fn},{cfg.get('hook_size',fs)},{pc},{pc},{oc},{bc},-1,0,0,0,{sx},{sy},{sp},0,{bs},{ol},{sh},8,70,70,{hm},1"
hook=re.sub(r"\*([^*]+)\*",lambda m:"{\\c"+acc+"}"+m.group(1)+"{\\c}",hook)
if cfg.get("hook_sub"): hook+="\\N{\\fs"+str(int(cfg.get('hook_size',fs)*0.62))+"}"+cfg["hook_sub"]
ass=f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{cfg.get('font_caps',CAP[0])},{cfg.get('cap_size',78)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,1,0,1,6,3,8,60,60,{cap_y},1
{HOOK_STYLE}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
he=cfg.get("hook_end","full")  # "full" = whole video (single-shot take); else seconds, e.g. the first cut away
ass+=f"Dialogue: 1,{ts(0)},{ts(total if he=='full' else he)},Hook,,0,0,0,,{hook}\n"
# the title alone on a frame three times as wide shows how wide it really is
open(f"{W}/caps.ass","w").write(ass.replace("PlayResX: 1080","PlayResX: 3240"))
_box=re.search(r" w:(\d+)",subprocess.run(["ffmpeg","-hide_banner","-f","lavfi","-i","color=c=black:s=3240x1920:d=0.1","-vf",
  f"subtitles={W}/caps.ass:fontsdir={FONTS},bbox","-frames:v","1","-f","null","-"],capture_output=True,text=True).stderr)
if _box and int(_box[1])>1040: sys.exit(f"ERROR hook title is {_box[1]} px wide, 1040 fits: break the line with \\N or set a smaller hook_size")
n=cfg.get("group",3)
groups=[];g=[]
for x in out:
    if g and x["seg"]!=g[-1]["seg"]: groups.append(g); g=[]
    g.append(x)
    if len(g)==n or x["w"].rstrip()[-1:] in ".?!": groups.append(g); g=[]
if g: groups.append(g)
for i,g in enumerate(groups):
    st=g[0]["s"]; en=groups[i+1][0]["s"] if i+1<len(groups) else total
    if en-g[-1]["e"]>0.6: en=g[-1]["e"]+0.3
    txt=" ".join(x["w"] for x in g).upper()
    ass+=f"Dialogue: 0,{ts(st)},{ts(en)},Cap,,0,0,0,,{{\\q0}}{txt}\n"  # q0: a caption too wide for the frame wraps
open(f"{W}/caps.ass","w").write(ass)
from design_rules import fallbacks
_fb=fallbacks(f"{W}/caps.ass",FONTS)
if _fb: sys.exit("ERROR "+"; ".join(_fb))
json.dump(out,open(f"{W}/cut_words.json","w"),indent=0)
fd=0.03
fc=[]
for i,(a,b) in enumerate(segs):
    d=b-a
    fc.append(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS,afade=t=in:d={fd},afade=t=out:st={d-fd:.3f}:d={fd}[a{i}]")
fc.append("".join(f"[v{i}][a{i}]" for i in range(len(segs)))+f"concat=n={len(segs)}:v=1:a=1[vc0][ac0];[vc0]tpad=stop_mode=clone:stop_duration={tail}[vc];[ac0]apad=pad_dur={tail}[ac]")
clip=probe(SRC); cw,ch=upright(clip)
if cw>ch: print(f"WARN source is {cw}x{ch}: only the middle {ch*9/16/cw:.0%} of its width is kept, check he is in frame")
hdr="zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv444p," \
    if clip.get("color_transfer") in ("arib-std-b67","smpte2084") else ""  # iPhone HLG / PQ to normal colour
fit="scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"
fc.append(f"[vc]{hdr}{fit},subtitles={W}/caps.ass:fontsdir={FONTS},format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709[vo];[ac]LOUDNORM,aresample=48000[ao]")
if DRAFT:
    fc[-1]=fc[-1].replace("LOUDNORM","loudnorm=I=-14:TP=-1.5:LRA=11").replace("format=yuv420p","scale=720:-2,format=yuv420p")
    draft=f"{W}/{cfg['name']}_draft.mp4"
    subprocess.run(["ffmpeg","-loglevel","error","-y","-i",SRC,"-filter_complex",";".join(fc),"-map","[vo]","-map","[ao]",
      "-c:v","libx264","-crf","28","-preset","veryfast","-r","30","-c:a","aac","-b:a","128k","-movflags","+faststart",draft],check=True)
    print(json.dumps({"draft":draft,"duration_s":round(total,2),"note":"look only; render without --draft before checks or delivery"}))
    sys.exit(0)
fc1=";".join(fc[:-1])+f";[ac]loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json[ao];[vc]nullsink"
r=subprocess.run(["ffmpeg","-hide_banner","-y","-i",SRC,"-filter_complex",fc1,"-map","[ao]","-f","null","-"],capture_output=True,text=True)
m=json.loads(re.findall(r"\{[^{}]*\}",r.stderr)[-1])
ln=f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
fc[-1]=fc[-1].replace("LOUDNORM",ln)
subprocess.run(["ffmpeg","-loglevel","error","-y","-i",SRC,"-filter_complex",";".join(fc),"-map","[vo]","-map","[ao]",
  "-c:v","libx264","-profile:v","high","-crf","10","-preset","medium","-r","30","-c:a","aac","-b:a","192k","-movflags","+faststart",f"{W}/{cfg['name']}_master.mp4"],check=True)
subprocess.run(["ffmpeg","-loglevel","error","-y","-i",f"{W}/{cfg['name']}_master.mp4","-vf","scale=720:-2","-c:v","libx264","-crf","28","-preset","fast","-c:a","aac","-b:a","128k","-movflags","+faststart",f"{W}/{cfg['name']}_preview.mp4"],check=True)
report={"master":f"{W}/{cfg['name']}_master.mp4","duration_s":round(total,2),"segments":len(segs),"joins":len(segs)-1,
        "hook":cfg["hook"],"words":" ".join(x["w"] for x in out)}
json.dump(report,open(f"{W}/{cfg['name']}_report.json","w"),indent=1)  # quote these numbers in notes; don't estimate
print(json.dumps(report))
