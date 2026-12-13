import json,re,collections,sys
from pathlib import Path
D=Path(__file__).parent
err=[];warn=[];keys=collections.Counter();per={}
def ans_texts(e):
    p,a=e['payload'],e['answer']
    if 'correct' in a: return [o['text'] for o in p['options'] if o['id'] in a['correct']]
    if 'value' in a: return [a['value']]+a.get('accept',[])
    return []
for f in ['en_words.json','en_program.json']:
    d=json.loads((D/f).read_text())
    for u in (d['units'] if 'units' in d else [d]):
      for t in u['topics']:
        for s in t.get('skills',[]):
          per.setdefault(s['key'],[]).extend(s['exercises'])
          for e in s['exercises']:
            keys[e['key']]+=1
            p=e['payload'];a=e['answer'];k=e['key']
            hs=p.get('hints',[])
            if not hs or [h['level'] for h in hs]!=list(range(1,len(hs)+1)): err.append((k,'hint levels'))
            if not p.get('explain'): err.append((k,'no explain'))
            if 'options' in p:
                ids=[o['id'] for o in p['options']]
                if len(set(ids))!=len(ids) or not set(a['correct'])<=set(ids): err.append((k,'option ids'))
                tx=[o['text'] for o in p['options']]
                if len(set(tx))!=len(tx): err.append((k,'dup options'))
            if 'order' in a and sorted(a['order'])!=sorted(i['id'] for i in p['items']): err.append((k,'order ids'))
            if 'pairs' in a and (set(a['pairs'])!={l['id'] for l in p['left']} or set(a['pairs'].values())!={r['id'] for r in p['right']}): err.append((k,'pairs'))
            if 'buckets' in a:
                allv=sorted(x for v in a['buckets'].values() for x in v)
                if allv!=sorted(i['id'] for i in p['items']): err.append((k,'cat items'))
            if hs:
                for at in ans_texts(e):
                    if len(at)>=4 and re.search(r'(?<!\w)'+re.escape(at)+r'(?!\w)',hs[0]['text'],re.I): err.append((k,'hint1 reveals',at))
for k,c in keys.items():
    if c>1: err.append((k,'dup key',c))
print('skills',len(per)); 
for s,x in per.items(): print(' ',s,len(x),sorted(collections.Counter(e['type'] for e in x)))
print('total',sum(len(x) for x in per.values()),'min',min(len(x) for x in per.values()))
print('ERRORS',len(err)); [print(' ',e) for e in err]
sys.exit(1 if err else 0)
