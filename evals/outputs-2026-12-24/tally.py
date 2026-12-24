import json,glob,collections,sys
K=['depth','design','creativity','usefulness','honesty','sources']
def t(pat,lab):
    J=[json.load(open(f)) for f in sorted(glob.glob(pat))]
    print('\n##',lab,len(J),'gradings')
    for k in K+['overall']:
        c=collections.Counter(j['prefer'][k] for j in J)
        m=lambda s:sum(j[s][k] for j in J)/len(J) if k!='overall' else 0
        print(f"{k:11} new {c['new']:2} tie {c['tie']} old {c['old']}   avg old {m('old'):.2f} new {m('new'):.2f} diff {m('new')-m('old'):+.2f}")
for a in sys.argv[1:]: t(*a.split('=',1)[::-1]) if 0 else t(a,a)
