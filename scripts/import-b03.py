"""Integrate the verified B03 Android dataset into the existing private Site.
Run from the site root, passing the generated Android assets directory.
"""
import sys, json
from pathlib import Path
from collections import Counter
dest=Path('lib/learn/content.json')
src=Path(sys.argv[1])
load=lambda p:json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'))+'\n')
math=[t for t in load(src/'practice.json') if t['subject']==0]
rows=load(src/'b03.json')
pages=load(Path('public/shelf/3/index.json'))['pages']
assert len(math)==278 and all(t['book']==3 and t['lang']=='be' for t in math)
assert len(rows)==1308 and sum(len(r['parts']) for r in rows)==3477
links={p['href'] for r in rows for p in r['parts'] if p['href']}
assert links=={'#task/'+t['id']+'/'+str(n) for t in math for n,_ in enumerate(t['tasks'])}
assert len(links)==2517
for r in rows:
    p=pages[r['pdf']-1]
    assert p['part']==r['part_estimate']
    r['printed_page']=p['n'] or None
preserved=[t for t in load(dest) if t['subject']!=0]
write(dest, math+preserved)
write(Path('public/b03.json'),rows)
print('B03 topics:',len(math),'Exercises:',len(rows),'Other topics preserved:',len(preserved))
