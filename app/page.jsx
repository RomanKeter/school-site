'use client'
import React,{useEffect,useRef,useState,useContext,createContext} from 'react'
import {House,UserRound,PawPrint,Pointer,ArrowLeft,BookOpen,Lightbulb,Check,ChevronDown,ChevronRight,Star,Pencil,RotateCcw,Send,Search,X,LibraryBig,BookMarked,ArrowRight,LockKeyhole} from 'lucide-react'
import {operationId,titles,books,labels,bel,key,stats,initial,norm,helper} from '../lib/learn/model'
import Reader from './reader'
const C=createContext(null),useApp=()=>useContext(C)
const val=(lang,ru,be,en)=>lang==='be'?be:lang==='en'&&en?en:ru
const read=(k,d=null)=>{try{return JSON.parse(localStorage.getItem(k))??d}catch{return d}}
const keep=(k,x)=>{try{x===null?localStorage.removeItem(k):localStorage.setItem(k,JSON.stringify(x))}catch{}}
async function post(data){
 const r=await fetch('/api/study',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(data),signal:AbortSignal.timeout(20000)})
 let v=await r.json()
 if(v.error)throw new Error(v.error)
 return v
}
function Masya({pose=0,home=false,celebrate=false}){
 const [active,set]=useState(false),timer=useRef()
 function play(){
  if(timer.current)return
  set(true);timer.current=setTimeout(()=>{timer.current=null;set(false)},920)
 }
 useEffect(()=>{if(celebrate)play();return()=>{clearTimeout(timer.current);timer.current=null}},[celebrate])
 return <button type="button" className={'pet pose'+pose+(active?' alive':'')+(home?' sticker':'')} onClick={play} aria-label="Оживить Масю">
 {home&&<svg className="shiny" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1Q13 11 23 12Q13 13 12 23Q11 13 1 12Q11 11 12 1Z"/></svg>}
 <span className="art"/>{active&&<span className="reaction" aria-hidden="true">{['♥','✎','♫','★'][pose]}</span>}
 {home&&<span className="tap"><Pointer size={20}/><span>Нажми на меня</span></span>}</button>
}
function Stars({count}){return <span className="stars" aria-label={count+' из 5'}>{[1,2,3,4,5].map(i=><Star size={29} key={i} fill={i<=count?'#ffbc43':'none'} color={i<=count?'#986314':'#72a29a'} strokeWidth={1.3}/>)}</span>}
function SubjectIcon({s}){return <img alt="" className="obj" src={'/art/'+s+'.webp'}/>}
function Header(){
 const {route,go}=useApp()
 return <header><div className="top"><a className="brand" href="#home"><img alt="" src="/favicon.svg"/><b>Учимся с Масей</b></a><nav>{[['home','Главная',House],['profile','Профиль',UserRound],['chat','Мася',PawPrint]].map(([id,name,Icon])=><a key={id} className={route===id||id==='profile'&&route==='settings'?'on':''} href={'#'+id} onClick={e=>{e.preventDefault();go(id)}}><Icon size={21} fill={id==='chat'?'currentColor':'none'}/>{name}</a>)}</nav></div></header>
}
function Home(){
 const {user}=useApp()
 return <main className="home">
 <div className={'hello '+(user.name.length>9?'long':'')}><h1>Что изучим, <b>{user.name}?</b></h1></div>
 <Masya home/>
 <div className="subjects">{titles.map((x,i)=><a href={'#subject/'+i} key={x}><SubjectIcon s={i}/><strong>{x}</strong></a>)}</div></main>
}
function Back({to,children}){const {go,back}=useApp();return <button className="back" onClick={()=>to?go(to):back()}><ArrowLeft size={21}/>{children||'Назад'}</button>}
function TopicCard({t}){
 const {user}=useApp(),a=stats(t,user.data)
 return <a className="topic" href={'#task/'+t.id+'/'+next(t,user.data)}><span><strong>{t.title}</strong><small>{a.count} / {t.tasks.length} · {labels[t.book]}</small></span>{a.stars>0&&<b className="medal">{a.stars} ★</b>}<ChevronRight/></a>
}
function next(t,data){const i=t.tasks.findIndex((q,n)=>!data[key(t,n)]?.done);return i<0?0:i}
function Workbook(){
 const {parts}=useApp()
 const [rows,set]=useState(null),[query,search]=useState(parts[3]?decodeURIComponent(parts[3]):''),[part,choose]=useState(''),[printed,setPrinted]=useState(''),[limit,more]=useState(20)
 useEffect(()=>{fetch('/b03.json').then(r=>{if(!r.ok)throw Error();return r.json()}).then(r=>{if(!Array.isArray(r))throw Error();return r}).then(set).catch(()=>set(false))},[])
 const page=Number(parts[2]),word=norm(query.replace(/^№\s*/,''))
 const list=(rows||[]).filter(x=>(!page||x.pdf===page)&&(!part||x.part_estimate===+part)&&(!printed||x.printed_page===+printed)&&(!word||(/^\d+$/.test(word)?x.number===word:norm(x.number+' '+x.section+' '+x.context).includes(word))))
 return <main className="wrap compact"><Back to="subject/0">Математика</Back>
 <section className="paper topics workbook"><h1>Матэматыка · 5 клас</h1>
 {page>0&&<a className="link" href="#workbook/0">Показать задания всех страниц</a>}
 <input type="search" value={query} aria-label="Номер упражнения" placeholder="Номер упражнения или слова" onChange={e=>{search(e.target.value);more(20)}}/>
 <select value={part} aria-label="Часть" onChange={e=>{choose(e.target.value);more(20)}}><option value="">Обе части</option><option value="1">Часть 1</option><option value="2">Часть 2</option></select>
 <input type="number" min="1" max="152" inputMode="numeric" value={printed} aria-label="Печатная страница" placeholder="Страница учебника (необязательно)" onChange={e=>{setPrinted(e.target.value);more(20)}}/>
 <p role="status">{rows===null?'Загрузка…':rows===false?'Не удалось загрузить задания. Обнови страницу.':list.length?'Найдено · '+list.length:'Нет совпадений. Попробуй другой номер или часть.'}</p>
 {list.slice(0,limit).map(x=><details key={x.id+'-'+(list.length===1)} open={list.length===1}>
 <summary>{x.number?'№ '+x.number:'Заданне'} · Часть {x.part_estimate} · {x.printed_page?'стр. '+x.printed_page:'PDF '+x.pdf}<br/><small>{x.section}</small></summary>
 <a className="link" href={'#book/3/'+x.pdf}>Оригинал учебника</a>
 <p className="condition">{x.context}</p>
 {x.parts.map(p=>p.href?<a key={p.label} className="topic" href={p.href}><span>{p.label&&<strong>{p.label} · </strong>}{p.q}</span></a>:p.hint?<div className="selfReview" key={p.label}>
 <p>{p.label&&<strong>{p.label} · </strong>}{p.q}</p>
 {p.pdf&&<a className="link" href={'#book/3/'+p.pdf}>Працяг на наступнай старонцы</a>}
 <details><summary>Падказка</summary><p>{p.hint}</p></details>
 <details><summary>Правер сябе · без адзнакі</summary><p className="condition">{p.why}</p></details>
 </div>:<p key={p.label}>{p.label&&<b>{p.label} · </b>}{p.q}<br/><small>Самостоятельно в тетради · без оценки</small></p>)}
 </details>)}
 {limit<list.length&&<button className="secondary" onClick={()=>more(limit+20)}>Ещё задания</button>}</section></main>
}

function Subject(){
 const {s,user,topics}=useApp(),[query,set]=useState(''),be=bel(s)
 const list=topics.filter(t=>t.subject===s),matching=list.filter(t=>norm(t.title+' '+t.term+' '+labels[t.book]).includes(norm(query)))
 const tasks=list.flatMap(t=>t.tasks.map((q,n)=>({t,n,a:user.data[key(t,n)]}))).filter(x=>x.a).sort((a,b)=>b.a.at-a.a.at)
 const recent=tasks.find(x=>!x.a.done)||tasks.find(x=>next(x.t,user.data)>0)
 const repeat=list.map(t=>({t,...stats(t,user.data)})).filter(x=>x.weak.length).sort((a,b)=>(a.stars||2)-(b.stars||2))[0]
 const day=Math.floor(Date.now()/86400000)
 const link=recent?'#task/'+recent.t.id+'/'+(recent.a.done?next(recent.t,user.data):recent.n):'#task/'+list[0]?.id+'/0'
 return <main className="wrap"><Back to="home">К предметам</Back><div className="title"><SubjectIcon s={s}/><h1>{titles[s]}</h1></div>
 {!list.length?<div className="paper empty"><Masya pose={1}/><div><h2>Чакаем падручнік па гісторыі</h2><p>Пакуль можна выбраць іншы прадмет.</p><a className="primary" href="#home">Да прадметаў</a></div></div>:
 <div className="subjectLayout"><section className="paper shelfActions">
 <Masya pose={1}/><h2>{recent?recent.t.title:list[0].title}</h2>
 <a className="primary" href={link}>{be?(recent?'Працягнуць урок':'Пачаць урок'):recent?'Продолжить урок':'Начать урок'}</a>
 <a className="secondary" href={s===0?'#workbook/0':'#book/'+books[s][0]}><Search size={19}/>{s===0?'Найти домашнее задание по номеру':be?'Знайсці дамашняе заданне':'Найти домашнее задание'}</a>
 {s===0&&<><a className="link" href="#workbook/0/209/140">Дроби · задание № 140</a><a className="link" href="#book/3"><BookOpen size={18}/>Открыть учебник</a></>}
 {repeat&&day%Math.max(1,repeat.stars-1)===0&&<a className="link" href={'#review/'+repeat.t.id+'/'+repeat.weak.join(',')+'/'+repeat.weak[0]}>{be?'Паўтарыць':'Повторить'} · {repeat.t.title}</a>}
 <a className="link" href={'#words/'+s}><BookMarked size={18}/>{be?'Слоўнік':'Словарик'}</a></section>
 <section className="paper topics"><h2>{be?'Тэмы ўрокаў':'Темы уроков'}</h2><input type="search" aria-label="Поиск темы" value={query} onChange={e=>set(e.target.value)} placeholder={be?'Пошук па тэмах':'Поиск по темам'}/>
 {matching.map(t=><TopicCard key={t.id} t={t}/>)}{!matching.length&&<p>{be?'Змяні запыт':'Попробуй другое слово'}</p>}</section></div>}
 </main>
}
function Words(){
 const {s,topics}=useApp(),[str,set]=useState(''),list=topics.filter(t=>t.subject===s&&norm(t.term+' '+t.title).includes(norm(str))).sort((a,b)=>a.term.localeCompare(b.term))
 return <main className="wrap"><Back to={'subject/'+s}>{titles[s]}</Back><section className="paper topics"><h1>{bel(s)?'Слоўнік':'Словарик'}</h1><input aria-label="Поиск" value={str} onChange={e=>set(e.target.value)} placeholder={bel(s)?'Знайсці слова':'Найти слово'}/>{list.map(t=><details key={t.id}><summary>{t.term}</summary><p>{t.definition}</p><TopicCard t={t}/></details>)}{!list.length&&<p>{bel(s)?'Паспрабуй іншае слова':'Попробуй другое слово'}</p>}</section></main>
}
function Diagram({t}){
 const [n,set]=useState(2)
 if(t.subject===0&&/дроб/.test(norm(t.title)))return <div className="diagram"><div>{[1,2,3,4,5,6].map(i=><button key={i} aria-label={String(i)} aria-pressed={i<=n} onClick={()=>set(i)}/>)}</div><b>{n} / 6</b> · {t.lang==='be'?'Выберы, колькі частак зафарбаваць.':'Выбери, сколько частей закрасить.'}</div>
 if(t.subject===0&&/перыметр|периметр|плошча|площадь/.test(norm(t.title)))return <div className="diagram"><div className="gridpic">4 × 3</div></div>
 return null
}
function TermText({text}){
 const {open,t}=useApp()
 return <>{text.split('[term]').map((s,i)=><React.Fragment key={i}>{i>0&&<button className="term" onClick={()=>open({})}>{t.term}</button>}{s}</React.Fragment>)}</>
}
function Overlay({stack,close}){
 const {open,t}=useApp(),{example}=stack.at(-1),ref=useRef(),tr=(...args)=>val(t.lang,...args)
 useEffect(()=>{ref.current.showModal();return()=>ref.current?.close()},[])
 return <dialog ref={ref} onCancel={()=>close(true)} className="paper overlay"><div className="bar"><button className="back" onClick={()=>close()}><ArrowLeft/> {tr('Назад','Назад','Back')}</button><button className="icon" aria-label="Закрыть" onClick={()=>close(true)}><X/></button></div>
 <h2>{example?tr('Твой прошлый пример','Твой мінулы прыклад','Your earlier example'):t.term}</h2>
 {example?<><p>{example.q}</p><p><b>{tr('Твой ответ','Твой адказ','Your answer')} · {example.answer}</b></p><p><TermText text={t.brief}/></p><button className="term" onClick={()=>open({})}>{t.term}</button></>:<><p>{t.definition}</p><Diagram t={t}/><p>{t.detail.replaceAll('[term]',t.term)}</p></>}
 <button className="primary" onClick={()=>close(true)}>{tr('К заданию','Да задання','Back to task')}</button></dialog>
}
function Fraction({value,set}){
 const [which,pick]=useState(0),refs=useRef([]),parts=value.split('/')
 function enter(i,v){
  const a=[parts[0]||'',parts[1]||''];a[i]=v.replace(/\D/g,'').slice(0,3);set(a.join('/'))
  if(!i&&a[0])refs.current[1]?.focus()
 }
 return <div className="build"><div className="fraction">{[0,1].map(i=><input key={i} inputMode="numeric" ref={el=>refs.current[i]=el} value={parts[i]||''} aria-label={i?'Знаменатель':'Числитель'} onFocus={e=>{pick(i);e.target.select()}} onChange={e=>enter(i,e.target.value)} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();enter(i,e.dataTransfer.getData('text'))}}/>)}</div>
 <div><h3>Собери дробь</h3><small>Выбери или перетащи число в окошко.</small><div className="tiles">{[2,3,5,8].map(d=><button key={d} draggable onDragStart={e=>e.dataTransfer.setData('text',String(d))} type="button" onClick={()=>enter(which,String(d))}>{d}</button>)}</div></div></div>
}
function Exercise(){
 const {t,n,user,s,go,open,prefix,call,refresh,route,parts}=useApp(),q=t.tasks[n],k=key(t,n),item=user.data[k]||initial(),st=stats(t,user.data)
 const repeat=route==='review',queue=repeat?parts[2].split(',').map(Number).filter(x=>t.tasks[x]):t.tasks.map((_,i)=>i)
 const tr=(...args)=>val(t.lang,...args),bracelet=t.id==='math0'&&n===0
 const storage=prefix+k+'-'+item.round,local=read(storage)
 const [answer,setAns]=useState(local?.value??item.draft),[help,setHelp]=useState(local?.help||item.help||'none')
 const [busy,wait]=useState(false),[warning,warn]=useState(''),[conflict,choose]=useState(null)
 const ref=useRef({value:answer,help,stamp:local?.stamp??item.stamp}),chain=useRef(Promise.resolve()),timer=useRef()
 const previous=t.tasks.map((x,i)=>({q:x.q,i,...user.data[key(t,i)]?.last})).find(x=>x.i!==n&&x.ok&&!x.level&&!x.wrong)
 const start=useRef(st.stars)
 const paid=item.level===3||help==='guide'
 function action(kind,state){
  const message={action:kind,answer:state.value,help:state.help,topic:t.id,n,round:item.round,op:operationId()}
  const job=chain.current.then(async()=>{
   const r=await call({...message,stamp:ref.current.stamp})
   refresh(r)
   if(r.conflict){choose(r.data[k]||initial());return}
   ref.current.stamp=r.data[k]?.stamp||0
   if(kind!=='draft'||ref.current.value===state.value&&ref.current.help===state.help)keep(storage,null)
   else keep(storage,ref.current)
   if(r.format)warn(tr('Проверь формат ответа. Попытка не засчитана.','Правер запіс адказу. Спроба не залічана.','Check the format. This try does not count.'))
   else if(kind==='check'&&!r.data[k].done)warn(tr('Пока не сходится. Проверь условие и попробуй ещё раз.','Пакуль не супадае. Перачытай умову і паспрабуй яшчэ раз.','Not quite. Read the question and try once more.'))
   else warn('')
   return r
  })
  chain.current=job.catch(()=>{warn(kind==='draft'?tr('Черновик на устройстве. Повторю сохранение при подключении.','Чарнавік на прыладзе. Паўтару захаванне пасля падключэння.','Draft saved on this device.'):tr('Нет связи. Проверка не завершена. Попробуй ещё раз.','Няма сувязі. Паспрабуй яшчэ раз.','No connection. Please try again.'))})
  return chain.current
 }
 function flush(){
  clearTimeout(timer.current);timer.current=null
  if(!item.done&&read(storage))return action('draft',{...ref.current})
  return chain.current
 }
 useEffect(()=>{
  const sync=()=>{if(read(storage))flush()}
  window.addEventListener('online',sync)
  if(local&&!item.done)timer.current=setTimeout(sync,500)
  return ()=>{window.removeEventListener('online',sync);if(timer.current)flush()}
 },[])
 function change(v,h=help){
  warn('');setAns(v);setHelp(h)
  if(item.done)return
  ref.current={...ref.current,value:v,help:h};keep(storage,ref.current)
  clearTimeout(timer.current)
  if(h==='second'||h==='guide')flush()
  else timer.current=setTimeout(flush,h!==help?60:450)
 }
 async function doIt(kind){
  if(busy)return
  if(kind==='check'&&(!answer.trim()||bracelet&&!/^\d+\/\d+$/.test(answer))){warn(tr('Сначала заполни ответ.','Спачатку запішы адказ.','Enter your answer first.'));return}
  wait(true)
  const pending=!!read(storage),result=await flush()
  if(!pending||result&&!result.conflict)await action(kind,{...ref.current})
  wait(false)
 }
 const toggle=h=>change(answer,h===help?'none':h)
 const mode=['brief','detail'].includes(help),done=item.done
 const idx=queue.indexOf(n),nextNo=queue[idx+1]
 const first=help==='first',second=help==='second',guide=help==='guide'
 const hints={first:tr('Подсказка 1','Падказка 1','Hint 1'),second:tr('Подсказка 2','Падказка 2','Hint 2'),guide:tr('Подсказка','Падказка','Hint'),brief:tr('Объяснение','Тлумачэнне','Explanation'),detail:tr('Подробнее','Падрабязней','A closer look')}
 const content=first?q.hint||t.hint:second?q.hint2||t.hint2:guide?q.guide||t.guide:mode?t.brief:''
 const switchTask=i=>go((repeat?'review/'+t.id+'/'+parts[2]:'task/'+t.id)+'/'+i)
 const follow=()=>nextNo!==undefined?switchTask(nextNo):go('summary/'+t.id)
 return <main className="wrap exercise" lang={t.lang}>
 <div className="path"><Back to={'subject/'+s}>{titles[s]}</Back><span>{bracelet?'Дроби':tr('Задание','Заданне','Task')} · {idx+1} / {queue.length}</span>
 <a className="source" href={'#book/'+t.book+'/'+(q.page||t.page)}><BookOpen size={18}/>{tr('Учебник','Падручнік','Book')}</a>{q.context&&<a className="source" href={'#workbook/0/'+q.page}>{tr('Задания страницы','Заданні старонкі','Page exercises')}</a>}</div>
 <section className="paper question">
 <div className="ask"><h1>{bracelet?'Браслет для подруги':t.title}</h1>{q.context&&<details open><summary>Умова з падручніка</summary><div className="condition">{q.context}</div></details>}<p>{q.q}</p>
 {bracelet&&<div className="beads" role="img" aria-label="Восемь бусин, три жёлтые со звёздочкой">{Array.from({length:8},(_,i)=><i className={i%3?'blue':'gold'} key={i}>{i%3===0&&<Star fill="white" color="white"/>}</i>)}</div>}
 </div>
 {done?<div className="answer success" role="status"><h2>{item.last.ok?tr('Верно!','Правільна!','Correct!'):tr('Можно вернуться позже','Можна вярнуцца пазней','You can come back later.')}</h2>
 {item.last.ok&&item.last.why&&<p className="condition">{item.last.why}</p>}{item.last.ok&&<strong>{answer} · +{item.last.points}</strong>}
 {st.stars===5&&start.current!==5&&<div className="cheer"><Stars count={5}/><Masya pose={3} celebrate/></div>}
 <button className="primary" onClick={follow}>{nextNo!==undefined?tr('Дальше','Далей','Next'):tr('Итоги','Вынікі','Results')}</button>
 <button className="link" onClick={()=>doIt('repeat')} disabled={busy}>{tr('Решить заново','Рашыць нанова','Try again')}</button></div>:
 <form className="answer" onSubmit={e=>{e.preventDefault();doIt('check')}}>
 <fieldset disabled={busy||!!conflict}>
 {bracelet?<Fraction value={answer} set={change}/>:q.options?<div className="options">{q.options.map(x=><button type="button" key={x} aria-pressed={answer===x} onClick={()=>change(x)}>{x}</button>)}</div>:
 <label>{tr('Твой ответ','Твой адказ','Your answer')}{q.answerCount&&<small className="answerFormat">Можна ўвесці 1/2, 0,5 ці змешаны лік 1 2/3.{q.answerCount>1&&' Колькасць адказаў — '+q.answerCount+'. Падзялі іх знакам «;».'}</small>}<input autoComplete="off" value={answer} maxLength={260} onChange={e=>change(e.target.value)}/></label>}
 {warning&&<p className="warn" role="status">{warning}</p>}
 <button className="primary" disabled={busy}>{tr('Проверить','Праверыць','Check')} <Check size={23}/></button>
 <button type="button" className="link quiet" onClick={()=>doIt('skip')}>{tr('Пропустить','Прапусціць','Skip')}</button></fieldset>
 {conflict&&<div><p>В другой вкладке сохранено «{conflict.draft}». Здесь введено «{answer}».</p><button type="button" className="link" onClick={()=>{ref.current.stamp=conflict.stamp;choose(null);change(answer)}}>Оставить мой вариант</button> <button type="button" className="link" onClick={()=>{keep(storage,null);location.reload()}}>Загрузить сохранённый</button></div>}</form>}
 </section>
 <section className="paper help"><div className="tabs">
 {!done&&<button className={'secondary '+(first||second||guide?'selected':'')} onClick={()=>toggle(first||second||guide?help:item.level===3?'guide':item.level===2?'second':'first')}><Lightbulb size={20}/>{tr('Подсказка','Падказка','Hint')}</button>}
 <button className={'secondary '+(mode?'selected':'')} onClick={()=>toggle(mode?help:'brief')}><BookOpen size={21}/>{hints.brief}</button></div>
 <Masya pose={1}/>
 <div className="explain" aria-live="polite">
 {help==='none'?<><h3>{tr('Разберём вместе?','Разбяром разам?','Shall we try together?')}</h3><p>{tr('Можно взять намёк или вспомнить правило на другом примере.','Можна ўзяць падказку ці ўспомніць правіла на іншым прыкладзе.','Choose a hint or look at a different example.')}</p></>:<>
 <h3>{hints[help]}</h3><p><TermText text={content}/></p>
 {first&&<button className="link more" onClick={()=>change(answer,'second')}>{tr('Ещё подсказка','Яшчэ падказка','Another hint')} <ArrowRight size={20}/></button>}
 {second&&<div className="more"><small>{paid?tr('Уже учтено','Ужо ўлічана','Already counted'):tr('За тему можно будет заработать на 2 балла меньше.','За тэму можна будзе атрымаць на 2 балы менш.','You can earn 2 fewer points for the topic.')}</small>
 <button className="link" onClick={()=>change(answer,'guide')}>{tr('Открыть подсказку','Адкрыць падказку','Open hint')} {paid?'':'−2'}</button></div>}
 {guide&&<><small>{tr('Стоимость уже учтена. Максимум за тему','Кошт ужо ўлічаны. Максімум за тэму','Already counted. Topic maximum')} · {t.tasks.length*10-st.cost-(item.level===3?0:2)}</small>
 {previous&&<button className="link" onClick={()=>open({example:previous})}>{tr('Вспомнить свой пример','Успомніць свой прыклад','See your example')}</button>}</>}
 {help==='brief'&&<button className="link more" onClick={()=>change(answer,'detail')}>{tr('Объяснить подробнее','Растлумачыць падрабязней','Explain more')} <ArrowRight size={20}/></button>}
 {help==='detail'&&<><p><TermText text={t.detail}/></p><Diagram t={t}/></>}
 {(mode||guide)&&!content.includes('[term]')&&<button className="term" onClick={()=>open({})}>{t.term}</button>}</>}
 </div></section>
 <div className="sequence">{queue.map((j,i)=><button key={j} className={j===n?'current':user.data[key(t,j)]?.last?.ok?'right':''} onClick={()=>switchTask(j)}>{i+1}</button>)}<small>{tr('Тренировка Маси','Трэніроўка Масі','Practice with Masya')}</small></div>
 </main>
}
function Report({topic:t}){
 const {user}=useApp(),a=stats(t,user.data),be=t.lang==='be'
 const title=['сыщиков пропавших чисел','ловцов английских слов','книжных следопытов','знатоков слова','знаўцаў кніг','майстроў слова','даследчыкаў планеты','знаўцаў гісторыі','знаўцаў мастацтва','мастеров на все руки'][t.subject]
 const all=a.history.join(','),bad=a.weak.join(',')
 return <div className="award"><div className="awardHead"><Masya pose={a.stars===5?3:1} celebrate={a.stars===5}/><div><b>{titles[t.subject]} · {t.title}</b>
 <h2>{a.stars===5?(be?'Вось гэта дакладнасць!':'Вот это точность!'):a.stars?(be?'Разбяром вынік':'Разберём результат'):(be?'Збіраем вынікі':'Собираем результаты')}</h2></div></div>
 <p>{be?'Правільна':'Верно'} · {a.ok} / {a.count} &nbsp; {be?'Балы':'Баллы'} · {a.points} / {a.count*10}</p>
 {a.stars?<><Stars count={a.stars}/><p>{a.stars===5?be?'Ты ўважліва чытаеш умовы і знаходзіш рашэнне. Вітаю ў клубе '+title+'!':'Ты внимательно читаешь условия и находишь решение. Принимаю тебя в клуб '+title+'!':be?'Заданняў для паўтору — '+a.weak.length+'. Магчыма, дэталь схавалася ў апошнім радку. У мяне там нават хвост часам хаваецца! Давай праверым разам.':'Для повтора осталось заданий — '+a.weak.length+'. Может, в последней строчке спряталась важная деталь? У меня там иногда целый хвост прячется. Давай поищем вместе.'}</p></>:<p>{t.tasks.length<5?'Завяршы ўсе заданні гэтай тэмы, каб атрымаць зоркі.':be?'Для зорак патрэбна пяць розных заданняў.':'Для звёзд нужно пять разных заданий. Повторы одного примера не считаются.'}</p>}
 {bad&&<a className="primary" href={'#review/'+t.id+'/'+bad+'/'+a.weak[0]}>{be?'Папрацаваць над цяжкасцямі':'Разобрать трудные задания'}</a>}
 {all&&<a className={bad?'link':'primary'} href={'#review/'+t.id+'/'+all+'/'+a.history[0]}>{be?'Паўтарыць заданні':'Повторить задания'} <RotateCcw size={18}/></a>}
 {a.count<t.tasks.length&&<a className="link" href={'#task/'+t.id+'/'+next(t,user.data)}>{be?'Працягнуць урок':'Продолжить урок'}</a>}</div>
}
function Profile(){
 const {user,topics}=useApp(),groups=[[],[],[],[],[],[]]
 for(const t of topics){const a=stats(t,user.data);if(a.count)groups[a.stars].push(t)}
 const [selected,select]=useState([5,4,3,2,1,0].find(x=>groups[x].length)??5)
 const show=i=>groups[i]?.length?groups[i].map(t=><Report key={t.id} topic={t}/>):<div className="award emptyAward"><Masya pose={1}/><h2>Здесь будут твои темы</h2><p>Звёзды появятся после пяти разных заданий одной темы или всех заданий короткой темы. Пробуй в своём темпе.</p><a href="#home" className="primary">Выбрать предмет</a></div>
 return <main className="wrap profile"><div className="bar"><h1><span className="initial">{user.name[0]}</span>{user.name}</h1><a href="#settings">Настройки <Pencil size={18}/></a></div>
 <section className="paper rates"><div><h2>Мои звёзды</h2><div className="scales">{[5,4,3,2,1,0].map(i=><React.Fragment key={i}>{(i>0||groups[0].length>0)&&<button className={selected===i?'chosen':''} aria-expanded={selected===i} onClick={()=>select(selected===i?-1:i)}>{i?<Stars count={i}/>:<b>В работе</b>}<span>{groups[i].length} {groups[i].length===1?'тема':groups[i].length>1&&groups[i].length<5?'темы':'тем'}</span><ChevronDown size={19}/></button>}{selected===i&&<div className="mobileReport">{show(i)}</div>}</React.Fragment>)}</div></div>
 <div className="wideReport">{selected>=0?show(selected):<p>Выбери ряд со звёздами.</p>}</div></section>
 <details className="paper"><summary>Как считаются звёзды</summary><p>За верное решение можно набрать 10 баллов. Каждая из первых трёх ошибок уменьшает результат на два балла. Развёрнутая подсказка стоит 2 балла один раз за попытку. За пропуск начисляется 0. Объяснение и первые две подсказки бесплатны.</p><p>Учитывается последняя завершённая попытка каждого задания. Пять звёзд — от 95%, четыре — от 80%, три — от 60%, две — от 40%. Ниже 40% — одна звезда.</p></details>
 <a className="link" href="#book/11"><LibraryBig/> Дополнительное чтение · ОБЖ, 5–6 классы</a></main>
}
function Settings(){
 const {user,call,switchProfile,reload}=useApp(),[msg,show]=useState(''),[type,setType]=useState('email'),[stage,setStage]=useState(''),[loading,setLoading]=useState(false)
 async function submit(e,action){
  e.preventDefault();const f=e.currentTarget,values=Object.fromEntries(new FormData(f));setLoading(true);show('')
  try{
   const r=await call({action,...values,type})
   if(r.stage){setStage(r.stage);if(f.elements.code)f.elements.code.value=''}
   else{if(r.token)sessionStorage.setItem('masya-token',r.token);await reload();setStage('');show('Изменения сохранены.');if(action==='password')f.reset()}
  }catch(e){show(e.message)}finally{setLoading(false)}
 }
 return <main className="wrap compact"><Back to="profile">Профиль</Back><h1>Настройки</h1>
 <div role="status" className={msg?'notice':''}>{msg}</div><fieldset disabled={loading}>
 <form className="paper" onSubmit={e=>submit(e,'rename')}><h2>Имя в приложении</h2><input required name="name" aria-label="Имя" defaultValue={user.name} maxLength={22}/><button className="primary">Сохранить имя</button></form>
 <form className="paper" onSubmit={e=>submit(e,'password')}><h2>Пароль профиля</h2>{user.protected&&<input type="password" required name="password" placeholder="Текущий пароль" autoComplete="current-password"/>}<input type="password" required name="newPassword" minLength={8} maxLength={100} placeholder="Новый пароль, от 8 символов" autoComplete="new-password"/><button className="secondary">{user.protected?'Сменить пароль':'Задать пароль'}</button></form>
 <form className="paper" onSubmit={e=>submit(e,stage?'code':'contact')}><h2>Почта и телефон</h2><p>{user.email||'Почта не указана'} · {user.phone||'Телефон не указан'}</p>
 {user.mail?<><select aria-label="Контакт" disabled={!!stage} value={type} onChange={e=>setType(e.target.value)}><option value="email">Почта</option><option value="phone">Телефон</option></select><input required type={type==='email'?'email':'tel'} name="value" placeholder="Новый контакт" readOnly={!!stage}/>{stage&&<><p>{stage}</p><input name="code" required placeholder="Код из письма" inputMode="numeric"/><button type="button" className="link" onClick={()=>setStage('')}>Отменить</button></>}<button className="secondary">{stage?'Подтвердить':'Получить код'}</button></>:<small>Для изменения контактов нужен код из письма. Отправка почты пока не подключена.</small>}</form>
 <button className="secondary" onClick={switchProfile}>Сменить ученика</button></fieldset></main>
}
function Login({profiles,load}){
 const [id,set]=useState(''),[error,warn]=useState('')
 return <main className="wrap compact"><section className="paper login"><Masya/><h1>Кто занимается?</h1>
 {profiles.map(p=><button key={p.id} className="secondary" onClick={()=>p.locked?set(p.id):load({action:'init',id:p.id}).catch(e=>warn(e.message))}>{p.name} {!!p.locked&&<LockKeyhole size={18}/>}</button>)}
 {id&&<form onSubmit={async e=>{e.preventDefault();try{const r=await post({action:'login',id,password:e.currentTarget.password.value});sessionStorage.setItem('masya-token',r.token);await load({action:'init',id})}catch(e){warn(e.message)}}}><input required type="password" name="password" placeholder="Пароль ученика"/><button className="primary">Войти</button></form>}
 <details><summary>Новый ученик</summary><form onSubmit={e=>{e.preventDefault();load({action:'create',name:e.currentTarget.elements.namedItem('student').value}).catch(e=>warn(e.message))}}><input name="student" placeholder="Имя ученика" required maxLength={22}/><button className="primary">Создать профиль</button></form></details><p role="alert">{error}</p></section></main>
}
function Chat(){
 const {t,s,n,user,topics,call,chat}=useApp()
 const tr=(ru,b,en)=>val(t?.lang||(bel(s)?'be':'ru'),ru,b,en),store=chat.current,ctx=t?.id||'s'+s
 const [msgs,set]=useState(store[ctx]?.msgs||[]),[input,write]=useState(store[ctx]?.text||''),[busy,wait]=useState(false),feed=useRef()
 useEffect(()=>{store[ctx]={msgs,text:input};if(feed.current)feed.current.scrollTop=feed.current.scrollHeight},[msgs,input])
 async function ask(raw){
  const query=raw.trim();if(!query||busy)return
  const step=msgs.filter(x=>!x.mine).length
  const offline=helper(query,t,topics.filter(x=>!bel(s)||x.lang==='be'),bel(s)||t?.lang==='be',step)
  wait(true);write('')
  const mine=offline.private?msgs:[...msgs,{mine:true,text:query}]
  set(mine)
  const result=offline.private||!user.ai?offline:await call({action:'chat',query,topic:t?.id,n,subject:s,step}).catch(()=>({...offline,local:true}))
  set([...mine,result].slice(-30));wait(false)
 }
 return <main className="wrap chat"><aside><div><h1>Чат с Масей</h1><p>{t?t.title:titles[s]||'Учимся вместе'}</p></div><Masya pose={2}/><Back>{t?'К заданию':'Назад'}</Back></aside>
 <div className="dialog"><div className="messages" ref={feed} aria-live="polite"><div className="bubble">{tr('Я Мася, твоя цифровая помощница. Что разберём?','Я Мася, твая лічбавая памочніца. Што разбяром?','I’m Masya, your digital helper. What would you like to try?')}</div>
 {msgs.map((m,i)=><React.Fragment key={i}><div className={'bubble '+(m.mine?'mine':'')}>{m.text}{m.topic&&!t&&<a href={'#task/'+m.topic+'/0'} className="link">{topics.find(x=>x.id===m.topic)?.title}</a>}</div>{!m.mine&&m.text.includes('пиццу')&&<span className="pizza" aria-label="Пицца из четырёх частей"/>}</React.Fragment>)}{busy&&<small>…</small>}</div>
 <div className="chips">{(t?[tr('Объясни тему','Растлумач тэму','Explain'),tr('Дай пример','Дай прыклад','Example'),tr('Я поняла','Зразумела','Thanks')]:topics.filter(x=>s==null||x.subject===s).slice(0,3).map(x=>x.title)).map(x=><button key={x} disabled={busy} onClick={()=>ask(x)}>{x}</button>)}</div>
 <form className="writebox" onSubmit={e=>{e.preventDefault();ask(input)}}><input aria-label="Сообщение" value={input} onChange={e=>write(e.target.value)} placeholder={tr('Спроси Масю…','Спытай Масю…','Ask Masya…')} maxLength={480}/><button className="primary" disabled={busy||!input.trim()} aria-label="Отправить"><Send size={22}/></button></form>
 <small>{user.ai?tr('Не отправляй личные данные.','Не дасылай асабістыя звесткі.','Keep personal information private.'):tr('Отвечаю по материалам уроков на этом устройстве.','Адказваю паводле матэрыялаў урокаў на гэтай прыладзе.','I use the lessons on this device.')}</small></div></main>
}
export default function App(){
 const [user,set]=useState(null),[profiles,login]=useState(),[error,warn]=useState(''),[path,nav]=useState('home'),[stack,modals]=useState([]),chat=useRef({}),scrolls=useRef({}),prev=useRef('home')
 const go=p=>{if(p==='chat'&&path==='chat')return;location.hash=p}
 async function load(args){
  const u=await post({...args,token:sessionStorage.getItem('masya-token')})
  if(u.profiles){login(u.profiles);set(null);return}
  sessionStorage.setItem('masya-id',u.id);login(null);set(u);warn('')
 }
 useEffect(()=>{
  let current=location.hash.slice(1)||'home'
  prev.current=sessionStorage.getItem('masya-back')||'home'
  nav(current)
  const id=sessionStorage.getItem('masya-id')
  load(id==='out'?{action:'list'}:{action:'init',id:id||'default'}).catch(e=>warn(e.message))
  function update(){
   scrolls.current[current]=window.scrollY
   const dest=location.hash.slice(1)||'home'
   if(dest==='chat'){prev.current=current;sessionStorage.setItem('masya-back',current)}
   const y=current==='chat'?scrolls.current[dest]||0:0
   current=dest;modals([]);nav(dest);requestAnimationFrame(()=>window.scrollTo(0,y))
  }
  window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update)
 },[])
 if(profiles)return <Login profiles={profiles} load={load}/>
 if(!user)return <div className="loading"><img src="/favicon.svg" alt=""/><h2>Учимся с Масей</h2>{error?<><p>{error}</p><button className="primary" onClick={()=>{sessionStorage.removeItem('masya-id');location.reload()}}>Попробовать снова</button></>:<span>Открываю учебники…</span>}</div>
 const route=path.split('/')[0],parts=(route==='chat'?prev.current:path).split('/'),topics=user.lessons
 const t=topics.find(x=>x.id===parts[1]),n=Number(parts.at(-1)),s=t?.subject??(parts[0]==='book'?books.findIndex(x=>x.includes(+parts[1])):parts[1]!=null?+parts[1]:null)
 const prefix='masya:'+user.ownerKey+':'+user.id+':'
 async function call(b){
  const x=await post({...b,id:user.id,token:sessionStorage.getItem('masya-token')})
  if(x.locked){login(x.profiles);set(null);throw Error('Войди заново.')}
  return x
 }
 const refresh=x=>set(old=>old&&old.id===user.id&&old.v<=x.v?{...old,data:x.data,v:x.v}:old)
 async function switchProfile(){
  try{
   const r=await call({action:'logout'})
   sessionStorage.removeItem('masya-token');sessionStorage.setItem('masya-id','out');sessionStorage.removeItem('masya-back')
   chat.current={};prev.current='home';go('home');login(r.profiles);set(null)
  }catch{warn('Не удалось выйти. Проверь подключение.')}
 }
 const back=()=>go(prev.current==='chat'?'home':prev.current)
 const ctx={t,s,n,user,topics,route,parts,call,refresh,go,back,prefix,chat,switchProfile,reload:()=>load({action:'init',id:user.id}),open:x=>modals(old=>[...old,x])}
 const current=user.data[t&&key(t,n)]
 const page=route==='subject'&&titles[s]?<Subject/>:route==='words'&&titles[s]?<Words/>:
 route==='chat'?<Chat/>:route==='profile'?<Profile/>:route==='settings'?<Settings/>:
 route==='workbook'?<Workbook key={path}/>:route==='book'&&labels[parts[1]]?<Reader key={path} ctx={ctx} />:
 route==='summary'&&t?<main className="wrap compact"><Back to={'subject/'+s}>{titles[s]}</Back><div className="paper"><Report topic={t}/></div></main>:
 (route==='task'||route==='review')&&t?.tasks[n]?<Exercise key={path+':'+(current?.round||0)}/>:<Home/>
 return <C.Provider value={ctx}><Header/>{error&&<p role="alert">{error}</p>}{page}{t&&stack.length>0&&<Overlay key={stack.length} stack={stack} close={all=>modals(old=>all?[]:old.slice(0,-1))}/>}</C.Provider>
}
