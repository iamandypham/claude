import json,sys,glob,html,os,re,collections
from urllib.parse import urlsplit
B=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','.claude','skills','research','scripts')); import research as R
URL=re.compile(r'https?://[A-Za-z0-9.-]+\.[a-z]{2,}[^\s"\'\\)<>|`;,\[\]${}*]*')
SEARCH=re.compile(r'(?i)[?&/](search-?results|search|results|query|api/v1/search|searchPosts)(?=[/?=&.]|$)')
FETCH=re.compile(r'\b(curl|wget|urlopen|yt-dlp)\b|requests\.|\.goto\(|\bfetch\(|research\.py read\b|page_(look|compare)\.py')
HEREDOC=re.compile(r'^(.*<<-?\s*[\'"]?(\w+).*)\n([\s\S]*?)\n\s*\2\s*$',re.M)
REFUSED=re.compile(r'(?i)(status(?: code)?:?|HTTP/[\d.]+) [45]\d\d\b')
def fetched(u):
    """The part of a tool call that opens links: a link in a file it writes, an echo or a comment is only typed."""
    if u['name']=='WebFetch': return u['input'].get('url','')
    if u['name']!='Bash': return json.dumps(u['input']) if u['name'].startswith('mcp__') and 'hearthbot' not in u['name'] else ''
    c=HEREDOC.sub(lambda m:m[0] if FETCH.search(m[0]) else m[1],u['input'].get('command',''))
    c=re.sub(r'(?m)(^|[;|&]|\bdo\b)\s*(echo |printf |#|git |[^;|&\n]*research\.py note )[^;|&\n]*',r'\1',c)
    return c if FETCH.search(c) else ''
def one(d):
    seen={};mk={};uses={};out=collections.Counter();cost=0;searches=0
    for l in open(d+'/log.jsonl'):
        try:o=json.loads(l)
        except: continue
        if o.get('type')=='result': cost=o.get('total_cost_usd');out['turns']=o.get('num_turns');out['min']=round(o.get('duration_ms',0)/60000)
        c=o['message'].get('content') if isinstance(o.get('message'),dict) else None
        for b in c if isinstance(c,list) else []:
            if b.get('type')=='tool_use':
                uses[b['id']]=b; searches+= b['name']=='WebSearch'
            elif b.get('type')=='tool_result' and b.get('tool_use_id') in uses:
                inp=fetched(uses[b['tool_use_id']]);res=json.dumps(b.get('content'))
                if b.get('is_error') or REFUSED.search(res[:300]): continue
                for x in URL.findall(inp):
                    x=x.rstrip('.')
                    if 'localhost' in x or 'w3.org' in x or SEARCH.search((p:=urlsplit(x)).path+'?'+p.query) or 'fonts.g' in x: continue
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
            for x in URL.findall(html.unescape(open(f,errors='replace').read())): 
                if 'fonts.g' not in x and 'w3.org' not in x and 'schema.org' not in x: cited.add(R.key(x.rstrip('.')))
    words=sum(len(open(f,errors='replace').read().split()) for f in glob.glob(d+'/repo/work/*.md'))
    soc=[k for k in seen if R.social('https://'+k)]
    both=set(seen)&cited
    return dict(maker=len(mk),maker_social=sum(R.social('https://'+k) for k in mk),tried=len(seen),social_tried=len(soc),cited=len(cited),cited_opened=len(both),social_cited_opened=len(both&set(soc)),social_cited=sum(R.social('https://'+k) for k in cited),searches=searches,words=words,cost=round(cost or 0,2),**out)
if __name__=='__main__':
  for d in sorted(glob.glob(B+'/runs/'+(sys.argv[1] if len(sys.argv)>1 else '*'))): print(os.path.basename(d),one(d), open(d+'/err.txt').read().split('\n')[-2][:40])
