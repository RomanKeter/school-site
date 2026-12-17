"""Сборка частной полки. Ожидает 0.pdf … 11.pdf в указанном каталоге."""
import re,fitz,json,sys,subprocess,tempfile,unicodedata
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
source=Path(sys.argv[1]); dest=Path('public/shelf');dest.mkdir(exist_ok=True,parents=True)
offset={3:(159,6,164),5:(151,6,156),6:(151,6,156),8:(151,6,156),9:(150,1,154),4:(150,5,154),1:(0,6,0),2:(0,6,0),10:(0,3,0)}
def tidy(s):return ' '.join(unicodedata.normalize("NFKC",s).replace('\xad','').replace('\x1c','-').split())
def convert(i):
 fitz.TOOLS.mupdf_display_errors(False)
 path=source/f'{i}.pdf'
 d=fitz.open(path);off=offset.get(i,(0,1,0));pages=[];toc=[];out=dest/str(i);out.mkdir(exist_ok=True)
 for l,title,p in sorted(d.get_toc(),key=lambda x:x[2]):
  if p<1 or p>len(d) or i==11:continue
  t=tidy(title)
  if not t or re.search('Форзац|Обложка|Вокладка|Титул|Title page',t):continue
  if t not in [x[1] for x in toc[-1:]]:toc.append((p,t))
 for j,p in enumerate(d,1):
  part=2 if off[0] and j>=off[0] else 1
  num=j-off[part]
  marks=[]
  if i in (3,4,5,6,7):
   for b in p.get_text('dict',flags=0)['blocks']:
    for l in b.get('lines',[]):
     for s in l['spans'][:2]:
      if not ('Bold' in s['font'] and s['color'] not in [0,2301728,3026477] and s['bbox'][0]<p.rect.width*.35):continue
      m=re.match(r'^(\d{1,4}[a-eа-д]?)\s*[.*°]',tidy(s['text']))
      if m:marks.append([m[1],round(100*s['bbox'][1]/p.rect.height,1)])
  t=tidy(re.sub('[-\xad] *\n(?=[а-яa-zіў])','',p.get_text()))
  pages.append(dict(n=max(0,num),part=part,marks=marks,t=t))
 (out/'index.json').write_text(json.dumps(dict(toc=toc,pages=pages),ensure_ascii=False,separators=(',',':')))
 with tempfile.TemporaryDirectory() as tmp:
  opt=Path(tmp)/'o.pdf'
  cmd=['gs','-dSAFER','-q','-dNOPAUSE','-dBATCH','-sDEVICE=pdfwrite','-dCompatibilityLevel=1.6','-dPDFSETTINGS=/ebook','-dColorImageResolution=102','-dGrayImageResolution=102','-dColorImageDownsampleThreshold=1.1','-dGrayImageDownsampleThreshold=1.1','-dAutoRotatePages=/None','-dShowAnnots=false','-dPassThroughJPEGImages=false','-sOutputFile='+str(opt),str(path)]
  if subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0 and opt.stat().st_size<path.stat().st_size:
   x=fitz.open(opt)
   if len(x)==len(d):d=x
  for start in range(0,len(d),48):
   seg=fitz.open()
   seg.insert_pdf(d,from_page=start,to_page=min(start+47,len(d)-1),links=False,annots=False,widgets=False)
   seg.save(out/f'{start//48}.pdf',garbage=3,deflate=True,use_objstms=1)
   seg.close()
 print(i,len(d),sum(len(p['marks']) for p in pages),flush=True)
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=4) as pool:list(pool.map(convert,range(12)))

