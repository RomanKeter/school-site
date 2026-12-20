import {readFileSync as file} from 'node:fs'
import {DatabaseSync} from 'node:sqlite'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
import {check,stats,key,initial,advance,helper} from '../lib/learn/model.js'
const lessons=JSON.parse(file('lib/learn/content.json'))
let total=0
for(const t of lessons){
 assert(t.tasks.length>=1)
 if(t.subject>=4&&t.subject<=8)assert.equal(t.lang,'be')
 const states={}
 for(const [n,q] of t.tasks.entries()){
  assert.equal(check(q,q.a),'ok')
  if(q.options)assert.equal(q.options.filter(s=>check(q,s)==='ok').length,1,q.q)
  const {item}=advance(t,n,initial(),{action:'check',answer:q.a,round:0})
  states[key(t,n)]=item
  assert.equal(stats(t,states).stars,n<Math.min(5,t.tasks.length)-1?0:5)
  total++
 }
}
console.log(lessons.length,total)
assert(helper('код 123456',null,[],false).private)
const db=new DatabaseSync(':memory:')
db.exec(file('drizzle/0000_students.sql','utf8'))
globalThis.env={DB:{prepare(q){return {bind(...args){const s=db.prepare(q);return {first:()=>s.get(...args),all:()=>({results:s.all(...args)}),run:()=>({meta:s.run(...args)})}}}},batch:a=>a.map(x=>x.run())}}
const source=file('app/api/study/route.js','utf8').replace("import {env} from 'cloudflare:workers'","const env=globalThis.env").replace('import.meta.env.DEV','false').replace("content.json'","content.json' with {type:'json'}").replaceAll('../../../lib',pathToFileURL(resolve('lib')).href)
const {POST}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
async function api(action,body={},id='test'){
 const headers={'content-type':'application/json','oai-authenticated-user-id':id}
 return (await POST(new Request('https://localhost/api/study',{method:'POST',headers,body:JSON.stringify({action,...body})}))).json()
}
const u=await api('init')
assert.equal(u.lessons[0].tasks[0].a,undefined)
assert.equal(u.lessons[0].tasks[0].why,undefined)
assert.equal(lessons.filter(t=>t.subject===0).length,278)
const rows=JSON.parse(file('public/b03.json'))
assert.equal(rows.length,1308)
assert.equal(rows.reduce((n,r)=>n+r.parts.length,0),3477)
const links=new Set(lessons.filter(t=>t.subject===0).flatMap(t=>t.tasks.map((_,n)=>'#task/'+t.id+'/'+n)))
for(const row of rows)for(const p of row.parts)if(p.href)assert(links.delete(p.href))
assert.equal(links.size,0)
assert.equal(u.ai,false)
const t=lessons[0], k=key(t,0)
const task={topic:t.id,n:0,round:0,answer:'3/',op:crypto.randomUUID(),help:'second',stamp:0}
let res=await api('draft',task)
assert.equal(res.data[k].level,2)
const guide={...task,stamp:1,op:crypto.randomUUID(),help:'guide'}
await api('draft',guide)
res=await api('draft',guide)
assert.equal(res.v,2)
assert.equal(stats(t,res.data).cost,2)
assert.equal((await api('check',{...task,answer:'',op:crypto.randomUUID()})).format,true)
const correct={...task,op:crypto.randomUUID(),answer:t.tasks[0].a}
res=await api('check',correct)
assert.equal(res.data[k].last.points,8)
assert.equal(res.data[k].last.why,t.tasks[0].why)
assert.equal((await api('check',correct)).v,3)
assert.deepEqual((await api('init',{},'second')).data,{})
assert.equal((await api('rename',{name:'Тест'})).name,'Тест')
const token=(await api('password',{newPassword:crypto.randomUUID()})).token
assert.equal((await api('init')).locked,true)
assert.equal((await api('init',{token})).name,'Тест')
await api('logout',{token})
assert.equal((await api('init',{token})).locked,true)
console.log('PASS profile isolation, access, duplicate, hints, grading and content')
