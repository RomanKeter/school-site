"""Integrate the verified B03 Android dataset into the existing private Site.
Run from the site root, passing the generated Android assets directory.
"""
import sys, json
from pathlib import Path

dest=Path('lib/learn/content.json')
src=Path(sys.argv[1])
load=lambda p:json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'))+'\n')
math=[t for t in load(src/'practice.json') if t['subject']==0]
rows=load(src/'b03.json')
pages=load(Path('public/shelf/3/index.json'))['pages']
assert len(math)==299 and all(t['book']==3 and t['lang']=='be' for t in math)
assert len(rows)==1310 and sum(len(r['parts']) for r in rows)==3481
links={p['href'] for r in rows for p in r['parts'] if p['href']}
assert links=={'#task/'+t['id']+'/'+str(n) for t in math for n,_ in enumerate(t['tasks'])}
assert len(links)==2585
for r in rows:
    p=pages[r['pdf']-1]
    assert p['part']==r['part_estimate']
    r['printed_page']=p['n'] or None
old=load(dest)
preserved=[t for t in old if t['subject']!=0]
assert len({t['id'] for t in math+preserved})==len(math)+len(preserved)
assert sum(bool(p.get('hint')) for r in rows for p in r['parts'])==9
assert len(links)==sum(bool(p['href']) for r in rows for p in r['parts'])
before={t['id']:[q['q'] for q in t['tasks']] for t in old if t['id'].startswith('b03_')}
after={t['id']:[q['q'] for q in t['tasks']] for t in math}
assert all(after.get(k)==v for k,v in before.items()),'Check for newer or changed B03 data before importing'
write(dest, math+preserved)
write(Path('public/b03.json'),rows)
print('B03 topics:',len(math),'Exercises:',len(rows),'Other topics preserved:',len(preserved))
