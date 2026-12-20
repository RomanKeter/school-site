import {env} from 'cloudflare:workers'
import lessons from '../../../lib/learn/content.json'
import {key,initial,advance,helper,bel} from '../../../lib/learn/model.js'
import {instruction} from '../../../lib/learn/masya.js'
export const dynamic='force-dynamic'
const send=(x,status=200)=>Response.json(x,{status,headers:{'cache-control':'no-store'}})
const fail=(error,status=400)=>send({error},status)
const bytes=x=>new TextEncoder().encode(x)
const hex=x=>Array.from(new Uint8Array(x),c=>c.toString(16).padStart(2,'0')).join('')
const sha=async x=>hex(await crypto.subtle.digest('SHA-256',bytes(x)))
const hash=async (pass,salt)=>hex(await crypto.subtle.deriveBits({name:'PBKDF2',hash:'SHA-256',salt:bytes(salt),iterations:100000},await crypto.subtle.importKey('raw',bytes(pass),'PBKDF2',false,['deriveBits']),256))
const catalog=lessons.map(({tasks,...t})=>({...t,tasks:tasks.map(({a,accept,why,...q})=>q)}))
const uid=()=>crypto.randomUUID()
const enabled=()=>!!env.MASYA_API_KEY&&env.MASYA_CHAT_ENABLED==='yes'&&!!env.MASYA_MODEL
async function mail(b,p,stmt){
 if(!env.RESEND_API_KEY||!env.MAIL_FROM)return fail('Отправка писем ещё не подключена.')
 const pending=JSON.parse(p.pending||'null'),now=Date.now()
 const v=String(b.value||'').trim(),type=b.type==='phone'?'phone':'email'
 async function start(mode){
  const code=String(crypto.getRandomValues(new Uint32Array(1))[0]%1e6).padStart(6,'0'),salt=uid()
  const to=mode==='new'?v:p.email
  const result=await fetch('https://api.resend.com/emails',{method:'POST',headers:{Authorization:'Bearer '+env.RESEND_API_KEY,'Content-Type':'application/json'},body:JSON.stringify({from:env.MAIL_FROM,to:[to],subject:'Подтверждение в «Учимся с Масей»',text:'Код для изменения '+(type==='phone'?'телефона':'почты')+' — '+code+'. Введи его в настройках в течение 10 минут. Если ты не менял контакт, игнорируй письмо.'})})
  if(!result.ok)return fail('Не удалось отправить письмо. Контакт остался прежним.')
  const ticket=JSON.stringify({v,type,mode,ts:now,salt,h:await sha(salt+code),tries:0})
  await stmt('UPDATE students SET pending=? WHERE owner=? AND id=?',ticket,p.owner,p.id).run()
  return send({stage:mode==='new'?'Письмо отправлено на новый адрес.':'Письмо отправлено на действующий адрес.'})
 }
 if(b.action==='contact'){
  if(pending&&now-pending.ts<60000)return fail('Новое письмо можно запросить через минуту.')
  if(type==='phone'){
   if(!p.email)return fail('Сначала подтверди почту.')
   if(!/^\+?\d{7,15}$/.test(v))return fail('Проверь номер телефона.')
  }else if(!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)||v.length>150)return fail('Проверь адрес.')
  return start(p.email?'old':'new')
 }
 if(!pending||pending.v!==v||pending.type!==type||now-pending.ts>600000||pending.tries>=5)return fail('Запроси новый код.')
 if(await sha(pending.salt+b.code)!==pending.h){
  pending.tries++
  await stmt('UPDATE students SET pending=? WHERE owner=? AND id=? AND pending=?',JSON.stringify(pending),p.owner,p.id,p.pending).run()
  return fail('Код не подошёл.')
 }
 if(type==='email'&&pending.mode==='old')return start('new')
 const s=await stmt('UPDATE students SET '+type+'=?,pending=NULL WHERE owner=? AND id=? AND pending=?',v,p.owner,p.id,p.pending).run()
 return s.meta.changes?send({saved:true}):fail('Код уже использован.')
}
async function handle(req){
 const owner=req.headers.get('oai-authenticated-user-id')||(import.meta.env.DEV?'preview':null)
 if(!owner)return fail('Войди через свою учётную запись.',401)
 if(req.headers.get('sec-fetch-site')==='cross-site'||!req.headers.get('content-type')?.includes('application/json'))return fail('Открой сайт заново.',403)
 const raw=await req.text()
 if(raw.length>9000)return fail('Слишком длинная запись.')
 const b=JSON.parse(raw),a=b.action,now=Date.now(),db=env.DB
 const sql=(s,...xs)=>db.prepare(s).bind(...xs)
 const list=async()=> (await sql('SELECT id,name,secret IS NOT NULL AS locked FROM students WHERE owner=? ORDER BY rowid',owner).all()).results
 if(a==='list')return send({profiles:await list()})
 let id=String(b.id||'default')
 if(a==='init'&&id==='default')await sql('INSERT OR IGNORE INTO students(owner,id,name) VALUES(?,?,?)',owner,id,'Яна').run()
 const name=String(b.name||'').trim()
 if(['rename','create'].includes(a)&&(!name||name.length>22||/[<>\n@]/.test(name)))return fail('Введи имя длиной до 22 букв.')
 if(a==='create'){
  if((await list()).length>=15)return fail('В семье уже 15 профилей.')
  id=uid()
  await sql('INSERT INTO students(owner,id,name) VALUES(?,?,?)',owner,id,name).run()
 }
 const find=()=>sql('SELECT * FROM students WHERE owner=? AND id=?',owner,id).first()
 let p=await find()
 if(!p)return fail('Профиль не найден.',404)
 const digest=await sha(String(b.token||''))
 if(a==='logout'){
  await sql('DELETE FROM devices WHERE owner=? AND student=? AND token=?',owner,id,digest).run()
  return send({profiles:await list()})
 }
 async function verify(){
  if(p.until_ms>now)return false
  if(p.secret&&await hash(String(b.password||''),p.salt)!==p.secret){
   await sql('UPDATE students SET failures=failures+1,until_ms=? WHERE owner=? AND id=?',p.failures%5===4?now+120000:0,owner,id).run()
   return false
  }
  await sql('UPDATE students SET failures=0,until_ms=0 WHERE owner=? AND id=?',owner,id).run()
  return true
 }
 async function device(){
  const token=uid()+uid()
  await sql('INSERT INTO devices VALUES(?,?,?,?)',owner,id,await sha(token),now+86400000).run()
  return send({token,id})
 }
 if(a==='login'){
  if(!await verify())return fail('Проверь пароль. После пяти попыток подожди две минуты.')
  return device()
 }
 if(p.secret&&!await sql('SELECT token FROM devices WHERE owner=? AND student=? AND token=? AND until_ms>?',owner,id,digest,now).first())return send({locked:true,profiles:await list()})
 if(a==='password'){
  if(typeof b.newPassword!=='string'||b.newPassword.length<8||b.newPassword.length>100)return fail('Нужно от 8 до 100 символов.')
  if(!await verify())return fail('Проверь прежний пароль.')
  const salt=uid()
  await db.batch([sql('UPDATE students SET secret=?,salt=? WHERE owner=? AND id=?',await hash(b.newPassword,salt),salt,owner,id),sql('DELETE FROM devices WHERE owner=? AND student=?',owner,id)])
  return device()
 }
 if(a==='contact'||a==='code')return mail(b,p,sql)
 if(a==='rename'){
  await sql('UPDATE students SET name=? WHERE owner=? AND id=?',name,owner,id).run()
  p.name=name
 }
 if(['init','rename','create'].includes(a))return send({id,ownerKey:(await sha(owner)).slice(0,16),name:p.name,protected:!!p.secret,mail:!!(env.RESEND_API_KEY&&env.MAIL_FROM),ai:enabled(),email:p.email||'',phone:p.phone||'',v:p.v,data:JSON.parse(p.data),lessons:catalog})
 const t=lessons.find(x=>x.id===b.topic),n=b.n
 if(a==='chat'){
  const q=String(b.query||'').slice(0,480),be=t?t.lang==='be':bel(b.subject)
  const answer=helper(q,t,lessons.filter(x=>!be||x.lang==='be'),be,Number(b.step)||0)
  if(enabled()&&!answer.private&&!/ответ|адказ|реши|рашы|answer/i.test(q)){
   try{
    const info=t?[t.title,t.term,t.definition,t.tasks[n]?.q].join('\n'):'Тема не выбрана'
    const r=await fetch('https://api.openai.com/v1/responses',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+env.MASYA_API_KEY},body:JSON.stringify({
     model:env.MASYA_MODEL,store:false,max_output_tokens:320,
     instructions:instruction+'\nЯзык '+(be?'белорусский':t?.lang==='en'?'простой английский':'русский')+'. Учебная тема\n'+info,input:q
    }),signal:AbortSignal.timeout(12000)})
    if(r.ok){
     const text=(await r.json()).output.flatMap(o=>o.content||[]).find(c=>c.type==='output_text')?.text
     if(text)return send({text})
    }
   }catch{}
  }
  return send({...answer,local:true})
 }
 const note=a==='note'
 if(note?!/^\d{1,2}\/\d{1,3}$/.test(b.page):!t||!Number.isInteger(n)||!t.tasks[n])return fail('Задание не найдено.')
 if(!/^[0-9a-f-]{36}$/.test(b.op))return fail('Повтори действие.')
 const k=note?'book.'+b.page:key(t,n)
 for(let retry=0;retry<4;retry++){
  const data=JSON.parse(p.data),prev=data[k]||initial()
  if(await sql('SELECT op FROM events WHERE owner=? AND student=? AND op=?',owner,id,b.op).first())return send({data,v:p.v})
  if(note)data[k]={note:String(b.note||'').slice(0,1200),at:now}
  else{
   const x=advance(t,n,prev,b)
   if(!x.item)return send({...x,data,v:p.v})
   data[k]={...x.item,stamp:prev.stamp+1,at:now}
  }
  const changed=await db.batch([
   sql('UPDATE students SET data=?,v=v+1 WHERE owner=? AND id=? AND v=? AND NOT EXISTS (SELECT op FROM events WHERE owner=? AND student=? AND op=?)',JSON.stringify(data),owner,id,p.v,owner,id,b.op),
   sql('INSERT OR IGNORE INTO events(owner,student,op,kind,task,recorded,attempt,points) SELECT ?,?,?,?,?,?,?,? WHERE changes()=1',owner,id,b.op,a,k,now,prev.round||0,data[k].last?.points??null)])
  if(changed[0].meta.changes)return send({data,v:p.v+1})
  p=await find()
 }
 return fail('Изменения в другой вкладке. Обнови страницу.',409)
}
export async function POST(req){
 try{return await handle(req)}catch(e){console.error('Study request failed',e?.name);return fail('Не удалось сохранить данные. Повтори попытку.',503)}
}
