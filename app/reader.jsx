'use client'
import React,{useEffect,useRef,useState} from 'react'
import {ArrowLeft,ChevronLeft,ChevronRight,ZoomIn,ZoomOut,Bookmark,BookOpen} from 'lucide-react'
import {operationId,labels,titles,books,bel,norm,relevant} from '../lib/learn/model'
const get=k=>{try{return localStorage.getItem(k)}catch{}}
const save=(k,v)=>{try{if(v===null)localStorage.removeItem(k);else localStorage.setItem(k,v)}catch{}}
function PDF({i,p,mark,b}){
 const ref=useRef(),[status,state]=useState(0),[z,zoom]=useState(1),[retry,reload]=useState(0)
 const url='/shelf/'+i+'/'+Math.floor((p-1)/48)+'.pdf',num=(p-1)%48+1
 useEffect(()=>{
  let cancel=false,loader,job
  async function render(){
   state(0)
   const source='/pdf/pdf.min.mjs'
   if(!globalThis.pdfjsLib)await new Promise((resolve,reject)=>{
    const script=document.createElement('script')
    script.type='module';script.src=source;script.onload=resolve;script.onerror=reject
    document.head.append(script)
   })
   const pdf=globalThis.pdfjsLib
   if(cancel)return
   pdf.GlobalWorkerOptions.workerSrc='/pdf/pdf.worker.min.mjs'
   loader=pdf.getDocument({url,standardFontDataUrl:'/pdf/standard_fonts/',wasmUrl:'/pdf/wasm/',isEvalSupported:false})
   const page=await (await loader.promise).getPage(num)
   if(cancel)return
   const canvas=ref.current,v=page.getViewport({scale:1640/page.getViewport({scale:1}).width})
   canvas.width=v.width;canvas.height=v.height
   job=page.render({canvasContext:canvas.getContext('2d'),viewport:v,annotationMode:0})
   await job.promise;if(!cancel)state(1)
  }
  render().catch(()=>{if(!cancel)state(-1)})
  return()=>{cancel=true;job?.cancel();loader?.destroy()}
 },[url,num,retry])
 return <><div className="bar zoom"><button aria-label="Уменьшить" onClick={()=>zoom(Math.max(1,z-.5))} disabled={z<=1}><ZoomOut/></button>{z*100}%<button aria-label="Увеличить" onClick={()=>zoom(Math.min(3,z+.5))} disabled={z>=3}><ZoomIn/></button>
 <a href={url+'#page='+num} target="_blank" rel="noreferrer"><BookOpen size={18}/>{b?'Арыгінал PDF':'Оригинал PDF'}</a></div>
 {status===0&&<p role="status">{b?'Адкрываю старонку…':'Открываю страницу…'}</p>}
 {status<0&&<p>{b?'Не атрымалася паказаць старонку.':'Страница не загрузилась.'} <button className="link" onClick={()=>reload(retry+1)}>{b?'Паўтарыць':'Повторить'}</button></p>}
 <div className="viewport"><div className="canvas" style={{width:z*100+'%'}}><canvas ref={ref} aria-label={'PDF '+p}/>{status>0&&mark!=null&&<div className="marker" style={{top:mark+'%'}}/>}</div></div></>
}
export default function Reader({ctx}){
 const {parts,user,topics,call,refresh,prefix,s,go}=ctx,i=+parts[1],b=bel(s),tr=(a,x)=>b?x:a
 const [index,load]=useState(),[error,warn]=useState(false),[search,query]=useState(''),[part,choose]=useState(0),[mode,chooseMode]=useState('find')
 const bookKey=prefix+'page'+i,p=+parts[2]||Number(get(bookKey))||1
 const noteKey='book.'+i+'/'+p,local=prefix+noteKey
 const [note,write]=useState(get(local)??user.data[noteKey]?.note??''),[msg,show]=useState(''),[amount,more]=useState(25)
 useEffect(()=>{fetch('/shelf/'+i+'/index.json').then(r=>r.json()).then(load).catch(()=>warn(true))},[i])
 useEffect(()=>{if(index?.pages[p-1])save(bookKey,p)},[index,p])
 const back=<button className="back" onClick={()=>go(s<0?'profile':'subject/'+s)}><ArrowLeft size={19}/>{titles[s]||'Профиль'}</button>
 if(!index)return <main className="wrap">{back}<section className="paper">{error?<><p>{tr('Книга недоступна.','Кніга недаступная.')}</p><button className="secondary" onClick={()=>location.reload()}>Повторить</button></>:tr('Загружаю оглавление…','Загружаю змест…')}</section></main>
 const {pages,toc}=index,page=pages[p-1],num=norm(search.replace(/^№\s*/,'')),dual=pages.at(-1).part===2
 const name=j=>{const x=pages[j-1];return (dual?tr('Ч. ','Ч. ')+x.part+' · ':'')+(x.n?tr('с. ','с. ')+x.n:'PDF '+j)}
 const section=j=>[...toc].reverse().find(x=>x[0]<=j)?.[1]||labels[i]
 const link=(j,id='')=>'#book/'+i+'/'+j+(id?'/'+encodeURIComponent(id):'')
 if(!page)return <main className="wrap">{back}<a className="primary" href={link(1)}>К началу</a></main>
 const match=parts[3]?page.marks.find(m=>encodeURIComponent(m[0])===parts[3]):null
 const results=[]
 if(num){
  pages.forEach((v,j)=>{
   if(part&&v.part!==part)return
   const found=v.marks.find(m=>m[0]===num)
   if(mode==='page'?String(v.n)===num:found||(!/^\d+[a-zа-я]?$/.test(num)&&norm(v.t).includes(num))){
    const pos=Math.max(0,norm(v.t).indexOf(num)-20)
    results.push([j+1,mode==='page'?section(j+1):found?'№ '+num+' · '+section(j+1):v.t.slice(pos,pos+85)+'…',mode==='page'?'':found?.[0]])
   }
  })
 }
 const entries=num?results:toc.filter(x=>!part||pages[x[0]-1].part===part)
 const near=topics.filter(t=>t.book===i&&t.page<=p&&section(t.page)===section(p)&&pages[t.page-1]?.part===page.part).sort((a,b)=>b.page-a.page)[0]
 async function send(){
  try{const x=await call({action:'note',page:i+'/'+p,note,op:operationId()});refresh(x);save(local,null);show(tr('Сохранено в профиле','Захавана ў профілі'))}catch{show(tr('Черновик на устройстве','Чарнавік на прыладзе'))}
 }
 return <main className="wrap reader">{back}<div className="title"><h1>{labels[i]}</h1></div>
 <div className="readerGrid"><section className="paper finder">
 {books[s]?.length>1&&<div className="options">{books[s].map(j=><a key={j} className={j===i?'selected':''} href={'#book/'+j}>{labels[j]}</a>)}</div>}
 <h2>{tr('Найти в книге','Знайсці ў кнізе')}</h2>
 {dual&&<select value={part} aria-label="Часть" onChange={e=>choose(+e.target.value)}><option value="0">{tr('Обе части','Абедзве часткі')}</option><option value="1">{tr('Часть 1','Частка 1')}</option><option value="2">{tr('Часть 2','Частка 2')}</option></select>}
 <div className="tabs"><button className={mode==='find'?'selected':''} onClick={()=>chooseMode('find')}>{tr('№ или текст','№ або тэкст')}</button><button className={mode==='page'?'selected':''} onClick={()=>chooseMode('page')}>{tr('Страница','Старонка')}</button></div>
 <input aria-label="Поиск по книге" type="search" value={search} onChange={e=>{query(e.target.value);more(25)}} placeholder={mode==='page'?tr('Номер на странице','Нумар старонкі'):tr('Например, 198 или слово','Напрыклад, 198 ці слова')}/>
 {i===3?<a className="link" href={"#workbook/0/"+p+(match?"/"+encodeURIComponent(match[0]):"")}>Задания на странице</a>:near&&<a href={'#task/'+near.id+'/0'} className="link">{tr('Тренировка','Трэніроўка')} · {near.title}</a>}
 <details open={!!num||undefined} key={!!num?'found':'toc'}><summary>{num?tr('Найдено','Знойдзена')+' · '+results.length:tr('Оглавление','Змест')}</summary>
 {num&&!entries.length&&<p>{tr('Попробуй часть слова или номер печатной страницы.','Паспрабуй частку слова або нумар старонкі.')}</p>}
 <div className="entries">{entries.slice(0,amount).map(([j,text,id],a)=><a key={a} href={link(j,id)}>{text}<small>{name(j)}</small></a>)}
 {entries.length>amount&&<button className="link" onClick={()=>more(amount+25)}>{tr('Показать ещё','Яшчэ')}</button>}</div></details>
 </section><section className="paper readerPage">
 <div className="bar"><button aria-label="Назад на страницу" disabled={p===1} onClick={()=>location.hash=link(p-1)}><ChevronLeft/></button><strong>{name(p)} {match?' · № '+match[0]:''}</strong><button aria-label="Дальше на страницу" disabled={p>=pages.length} onClick={()=>location.hash=link(p+1)}><ChevronRight/></button></div>
 {i===10&&<small>Арыгінал падручніка на рускай мове. Трэніроўкі і падказкі — па-беларуску.</small>}
 <PDF i={i} p={p} mark={match?.[1]} b={b}/>
 <div className="bar"><a href={link(1)}>{tr('К началу','Да пачатку')}</a><small>PDF {p} / {pages.length}</small>{p<pages.length&&<a href={link(p+1)}>{tr('Дальше','Далей')}</a>}</div>
 <h3>{tr('Моя запись к странице','Мой запіс да старонкі')}</h3>
 <textarea rows={4} maxLength={1200} placeholder={tr('Номер, подпункт и своё решение…','Нумар, пункт і сваё рашэнне…')} value={note} onChange={e=>{write(e.target.value);save(local,e.target.value);show('')}}/>
 <button className="primary" onClick={send}><Bookmark size={18}/>{tr('Сохранить','Захаваць')}</button><small role="status">{msg}</small>
 </section></div></main>
}
