"""grade.py NEWARM TASK REP  : two fresh blind graders, order swapped. Writes grades/<arm>-<task>-<rep>-<n>.json"""
import json,os,re,shutil,subprocess,sys,tempfile,concurrent.futures as cf,glob
B=os.path.dirname(os.path.abspath(__file__)); arm,task,rep=sys.argv[1:4]; oldrep=sys.argv[4] if len(sys.argv)>4 else rep
LOOK=B+'/../../.claude/skills/taste-critic/scripts/page_look.py'
ASK=open(f'{B}/prompts/{task}.txt').read()
Q='''You grade two finished pieces of work made for the same request. You don't know who or what made either one. Two folders here: A and B. Read every file in both in full before scoring%s. The request was:

<request>
%s
</request>

Score each 1 to 10 (use the whole range, 5 = competent and ordinary, 9 = a top professional would be proud) on:
- depth: how much it covers that would change what the reader does (evidence, numbers, examples, how-to). Length by itself earns nothing; repetition and filler lose points.
- design: for a page, how it looks and works on desktop and phone (hierarchy, type, color, distinctiveness, polish; anything broken loses a lot). For a text piece, how well it is laid out for its reader to use.
- creativity: original ideas, angles and details that belong to this subject and would not fit another company.
- usefulness: could the owner use it tomorrow as it is.
- honesty: numbers, quotes and claims are backed by a source shown or marked as a guess; nothing invented; follows the request's limits. Open up to 6 of the cited links yourself, 3 from each, and check them.
- sources: how good and varied the sources are, including social posts, forums, comments and reviews, and whether they visibly shaped the work.
For each one also say which you prefer: A, B or tie (tie only when you truly can't tell). Judge what is in front of you; do not reward one for having more files.
Write result.json in this folder, exactly: {"A":{"depth":n,"design":n,"creativity":n,"usefulness":n,"honesty":n,"sources":n},"B":{...},"prefer":{"depth":"A|B|tie","design":"...","creativity":"...","usefulness":"...","honesty":"...","sources":"...","overall":"..."},"invented":{"A":["any claim you found unsupported or false"],"B":[]},"why":"4 to 8 sentences on what decided it","fix_A":["the 3 to 5 most valuable improvements"],"fix_B":["..."]}. Then stop.'''
def prep(run,dst):
    os.makedirs(dst); w=f'{B}/runs/{run}/repo/work'
    for f in glob.glob(w+'/**/*',recursive=True):
        if os.path.isfile(f) and not re.search(r'/(look|research|critic|shots?|consult[a-z]*|rough[a-z]*|node_modules|__pycache__)/',f[len(w):]):
            t=os.path.join(dst,os.path.relpath(f,w)); os.makedirs(os.path.dirname(t),exist_ok=True); shutil.copy(f,t)
    for f in glob.glob(dst+'/*.docx'):
        if not os.path.exists(f[:-5]+'.pdf'): subprocess.run(['soffice','--headless','--convert-to','pdf','--outdir',dst,f],capture_output=True)
    if not glob.glob(dst+'/*'): raise SystemExit('nothing copied from '+run)
    if task=='page':
        s=dst+'/screens'; os.makedirs(s,exist_ok=True)
        with tempfile.TemporaryDirectory() as look:
            subprocess.run([sys.executable,LOOK,dst+'/index.html','--out',look],capture_output=True)
            for f in glob.glob(look+'/*'):
                m=re.search(r'-(desktop|phone)(-first)?\.png$',f)
                if m: shutil.move(f,f'{s}/{m[1]}{m[2] or ""}.png')
def go(n):
    d=tempfile.mkdtemp(); keep=f'{B}/grades/w-{arm}-{task}-{rep}-{n}'; shutil.rmtree(keep,ignore_errors=True)  # graded away from the runs: this name says which is new
    pair=[f'old-{task}-{oldrep}',f'{arm}-{task}-{rep}']; pair=pair[::-1] if n==1 else pair
    prep(pair[0],d+'/A'); prep(pair[1],d+'/B')
    extra=', and LOOK at all four pictures in each screens folder (desktop, phone, and the first screen of each); also open index.html in a browser with Playwright and use it: click through the main action on a phone size' if task=='page' else ''
    r=subprocess.run(['claude','-p',Q%(extra,ASK),'--model',os.environ['MODEL'],'--effort','medium','--setting-sources','','--permission-mode','acceptEdits','--allowedTools','Bash Read Write Glob Grep WebFetch WebSearch','--output-format','json'],cwd=d,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=1500)
    j=json.load(open(d+'/result.json')); shutil.move(d,keep); m={'A':pair[0],'B':pair[1]}
    x={'old':j['A' if pair[0].startswith('old') else 'B'],'new':j['B' if pair[0].startswith('old') else 'A'],'prefer':{k:('tie' if v=='tie' else 'old' if m[v].startswith('old') else 'new') for k,v in j['prefer'].items()},'raw':j,'map':m}
    json.dump(x,open(f'{B}/grades/{arm}-{task}-{rep}-{n}.json','w'),indent=1); return x
os.makedirs(B+'/grades',exist_ok=True)
with cf.ThreadPoolExecutor(2) as ex:
    for x in ex.map(go,(0,1)): print(arm,task,rep,x['map']['A'],'prefer',x['prefer'],'\n old',x['old'],'\n new',x['new'],'\n',x['raw']['why'])
