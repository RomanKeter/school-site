'use client'
import React,{useEffect,useRef,useState,useContext,createContext} from 'react'
import {House,UserRound,PawPrint,Pointer,ArrowLeft,BookOpen,Lightbulb,Check,ChevronDown,ChevronRight,Star,Pencil,RotateCcw,Send,Search,X,LibraryBig,BookMarked,ArrowRight,LockKeyhole} from 'lucide-react'
import {titles,books,labels,bel,key,stats,initial,norm,helper} from '../lib/learn/model'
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
 <a className="secondary" href={'#book/'+books[s][0]}><Search size={19}/>{be?'Знайсці дамашняе заданне':'Найти домашнее задание'}</a>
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
  const message={action:kind,answer:state.value,help:state.help,topic:t.id,n,round:item.round,op:crypto.randomUUID()}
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
 <a className="source" href={'#book/'+t.book+'/'+(q.page||t.page)}><BookOpen size={18}/>{tr('Учебник','Падручнік','Book')}</a></div>
 <section className="paper question">
 <div className="ask"><h1>{bracelet?'Браслет для подруги':t.title}</h1><p>{q.q}</p>
 {bracelet&&<div className="beads" role="img" aria-label="Восемь бусин, три жёлтые со звёздочкой">{Array.from({length:8},(_,i)=><i className={i%3?'blue':'gold'} key={i}>{i%3===0&&<Star fill="white" color="white"/>}</i>)}</div>}
 </div>
 {done?<div className="answer success" role="status"><h2>{item.last.ok?tr('Верно!','Правільна!','Correct!'):tr('Можно вернуться позже','Можна вярнуцца пазней','You can come back later.')}</h2>
 {item.last.ok&&<strong>{answer} · +{item.last.points}</strong>}
 {st.stars===5&&start.current!==5&&<div className="cheer"><Stars count={5}/><Masya pose={3} celebrate/></div>}
 <button className="primary" onClick={follow}>{nextNo!==undefined?tr('Дальше','Далей','Next'):tr('Итоги','Вынікі','Results')}</button>
 <button className="link" onClick={()=>doIt('repeat')} disabled={busy}>{tr('Решить заново','Рашыць нанова','Try again')}</button></div>:
 <form className="answer" onSubmit={e=>{e.preventDefault();doIt('check')}}>
 <fieldset disabled={busy||!!conflict}>
 {bracelet?<Fraction value={answer} set={change}/>:q.options?<div className="options">{q.options.map(x=><button type="button" key={x} aria-pressed={answer===x} onClick={()=>change(x)}>{x}</button>)}</div>:
 <label>{tr('Твой ответ','Твой адказ','Your answer')}<input autoComplete="off" value={answer} maxLength={260} onChange={e=>change(e.target.value)}/></label>}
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
