import json,sys,glob,os,re,collections
from urllib.parse import urlsplit
B=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','.claude','skills','research','scripts')); import research as R
URL=re.compile(r'https?://[A-Za-z0-9.-]+\.[a-z]{2,}[^\s"\'\\)<>|`;,\[\]${}*]*')
SEARCH=re.compile(r'(?i)[?&/](search|results|query|api/v1/search|searchPosts)')
def one(d):
    seen={};mk={};uses={};n=0;out=collections.Counter();cost=0;searches=0
    for l in open(d+'/log.jsonl'):
        try:o=json.loads(l)
        except: continue
        if o.get('type')=='result': cost=o.get('total_cost_usd');out['turns']=o.get('num_turns');out['min']=round(o.get('duration_ms',0)/60000)
        c=o['message'].get('content') if isinstance(o.get('message'),dict) else None
        for b in c if isinstance(c,list) else []:
            if b.get('type')=='tool_use':
                uses[b['id']]=b; searches+= b['name']=='WebSearch'
            elif b.get('type')=='tool_result' and b.get('tool_use_id') in uses:
                u=uses[b['tool_use_id']];inp=json.dumps(u['input']); 
                if u['name'] in('Write','Edit','WebSearch','mcp__hearthbot__post_message') or 'research.py note' in inp and 'read' not in inp: continue
                if u['name']=='Bash' and not re.search(r'curl|urlopen|requests|research\.py|goto|wget|https?://',inp): continue
                res=json.dumps(b.get('content'))
                for x in URL.findall(inp):
                    x=x.rstrip('.')
                    if 'localhost' in x or 'w3.org' in x or SEARCH.search(x) or 'fonts.g' in x: continue
                    h=R.host(x)
                    if not h or h in('github.com',) and x.endswith('.git'): continue
                    
                    if re.search(r'NOT OPENED '+re.escape(x),res): continue
                    seen[R.key(x)]=h
                    if not o.get('parent_tool_use_id'): mk[R.key(x)]=h
    for lf in glob.glob(d+'/**/ledger.jsonl',recursive=True)+glob.glob(d+'/tmp/**/ledger.jsonl',recursive=True):
        for l in open(lf):
            r=json.loads(l)
            if r['kind']=='open' and r['link'].startswith('http'):
                seen[R.key(r['link'])]=R.host(r['link'])
                if 'consult' not in lf: mk[R.key(r['link'])]=R.host(r['link'])
    cited=set()
    for f in glob.glob(d+'/repo/work/**/*',recursive=True):
        if f.endswith(('.md','.html')) :
            for x in URL.findall(open(f,errors='replace').read()): 
                if 'fonts.g' not in x and 'w3.org' not in x and 'schema.org' not in x: cited.add(R.key(x.rstrip('.')))
    words=sum(len(open(f,errors='replace').read().split()) for f in glob.glob(d+'/repo/work/*.md'))
    soc=[k for k,h in seen.items() if R.SOCIAL.search(h) or R.STORE.match('https://'+k)]
    both=set(seen)&cited
    return dict(maker=len(mk),maker_social=sum(bool(R.SOCIAL.search(h)) or bool(R.STORE.match('https://'+k)) for k,h in mk.items()),tried=len(seen),social_tried=len(soc),cited=len(cited),cited_opened=len(both),social_cited_opened=len(both&set(soc)),social_cited=sum(bool(R.social('https://'+k)) for k in cited),searches=searches,words=words,cost=round(cost or 0,2),**out)
for d in sorted(glob.glob(B+'/runs/'+(sys.argv[1] if len(sys.argv)>1 else '*'))): print(os.path.basename(d),one(d), open(d+'/err.txt').read().split('\n')[-2][:40])
