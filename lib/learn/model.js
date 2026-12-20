export const titles=['Математика','Английский язык','Русская литература','Русский язык','Беларуская літаратура','Беларуская мова','Чалавек і свет','Сусветная гісторыя','Мастацтва','Труды']
export const books=[[3,7],[4],[8],[6],[9],[5],[10],[],[0],[1,2]]
export const labels=['Мастацтва','Технический труд','Обслуживающий труд','Матэматыка','English','Беларуская мова','Русский язык','Сборник задач','Русская литература','Беларуская літаратура','Чалавек і свет','ОБЖ · 5–6 классы']
export const MIN=5, PRICE=2, MAX=10
export const norm=s=>String(s??'').normalize('NFC').trim().toLowerCase().replace(/ё/g,'е').replace(/,/g,'.').replace(/[–−]/g,'-').replace(/[’‘]/g,"'").replace(/\s*\/\s*/g,'/').replace(/\s+/g,' ').replace(/[.!?]$/,'').trim()
export const key=(t,n)=>t.id+'.'+n
export const initial=()=>({round:0,wrong:0,level:0,draft:'',stamp:0})
export const bel=s=>s>=4&&s<=8
export function stats(t,data){
 const rows=t.tasks.map((_,n)=>data[key(t,n)]||initial())
 const graded=rows.filter(q=>q.last)
 const count=graded.length,ok=graded.filter(q=>q.last.ok).length
 const points=graded.reduce((a,x)=>a+x.last.points,0), pct=count?points/(count*MAX):0
 return {count,ok,points,stars:count<Math.min(MIN,t.tasks.length)?0:pct>=.95?5:pct>=.8?4:pct>=.6?3:pct>=.4?2:1,
   cost:rows.reduce((z,x)=>z+(x.level===3?PRICE:0),0),
   weak:rows.flatMap((x,n)=>x.last&&x.last.points<MAX?[n]:[]).sort((a,b)=>rows[a].last.points-rows[b].last.points),
   history:rows.flatMap((x,n)=>x.last?[n]:[])}
}
// Client-side operation IDs also work when the browser lacks randomUUID on HTTP.
export function operationId(){
 const c=globalThis.crypto
 if(c.randomUUID)return c.randomUUID()
 const bytes=c.getRandomValues(new Uint8Array(16))
 bytes[6]=bytes[6]&15|64
 bytes[8]=bytes[8]&63|128
 return Array.from(bytes,(b,i)=>([4,6,8,10].includes(i)?'-':'')+b.toString(16).padStart(2,'0')).join('')
}
// Exact non-negative rational numbers for exercises which ask for a value.
// Do not apply this to exercises asking for a specific form (e.g. reducing a fraction).
function rational(raw){
 const v=raw.trim().replace(/\s*\/\s*/g,'/').replace(/\s+/g,' ')
 const f=/^(?:(\d+) )?(\d+)\/(\d+)$/.exec(v)
 if(f){
  const [,whole,n,d]=f,b=BigInt(d),a=BigInt(n)
  if(!b||(whole!==undefined&&a>=b))return null
  return [BigInt(whole||0)*b+a,b]
 }
 const dec=/^(\d+)(?:[.,](\d+))?$/.exec(v)
 if(!dec)return null
 return [BigInt(dec[1]+(dec[2]||'')),10n**BigInt((dec[2]||'').length)]
}
function series(q,raw){
 const values=String(raw??'').split(';').map(rational)
 if(values.length!==q.answerCount||values.some(x=>!x))return 'format'
 const ref=q.a.split(';').map(rational)
 if(ref.length!==values.length||ref.some(x=>!x))return 'format'
 return values.every(([a,b],i)=>a*ref[i][1]===b*ref[i][0])?'ok':'wrong'
}
export function check(q,value){
 if(q.answerCount){
  if(String(value??'').length>260)return 'format'
  return series(q,value)
 }
 const v=norm(value)
 if(!v||v.length>300)return 'format'
 const valid=[q.a,...q.accept||[]].map(norm)
 if(q.context&&!q.options){
  const math=x=>x.replace(/\s*([+*=<>·:()-])\s*/g,'$1').replace(/[×*]/g,'·')
  if(valid.some(a=>math(a)===math(v)))return 'ok'
  if(valid.every(a=>/^\d+$/.test(a))&&/^\d{1,3}( \d{3})+$/.test(v))
   return valid.includes(v.replace(/ /g,''))?'ok':'wrong'
 }
 if(valid.includes(v))return 'ok'
 if(!q.options&&valid.every(x=>/^-?\d+(\.\d+)?$/.test(x))){
  if(!/^-?\d+(\.\d+)?$/.test(v))return 'format'
  return valid.some(n=>Number(n)===Number(v))?'ok':'wrong'
 }
 if(!q.options&&/^\d+\/\d+$/.test(valid[0])&&(!/^\d+\/\d+$/.test(v)||/\/0+$/.test(v)))return 'format'
 if(q.options&&!q.options.some(x=>norm(x)===v))return 'format'
 return 'wrong'
}
export function advance(t,n,a,b){
 const item={...a}
 if(b.round!==item.round)return {conflict:true}
 if(b.action==='repeat')return {item:item.done?{...initial(),last:a.last,round:a.round+1}:item}
 if(item.done)return {item}
 if(b.action==='draft'){
  if(b.stamp!==item.stamp&&b.answer!==item.draft)return {conflict:true}
  item.draft=String(b.answer||'').slice(0,300)
  item.help=['first','second','guide','brief','detail','none'].includes(b.help)?b.help:'none'
  if(item.help==='guide'&&item.level<2)item.help='second'
  item.level=Math.max(item.level,{first:1,second:2,guide:3}[item.help]||0)
  return {item}
 }
 if(!['check','skip'].includes(b.action))return {format:true}
 const result=b.action==='skip'?'skip':check(t.tasks[n],b.answer)
 if(result==='format')return {format:true}
 item.draft=String(b.answer||'').slice(0,300)
 if(result==='wrong'){item.wrong++;return {item}}
 const ok=result==='ok',points=ok?Math.max(1,MAX-(item.level===3?PRICE:0)-Math.min(6,item.wrong*2)):0
 item.last={ok,points,wrong:item.wrong,level:item.level,answer:ok?item.draft:'',at:Date.now(),round:a.round}
 if(ok&&t.tasks[n].why)item.last.why=t.tasks[n].why
 item.done=true
 return {item}
}
export function relevant(list,query){
 const words=norm(query).split(/[^a-zа-яіў0-9]+/).filter(x=>x.length>2&&!/^(что|дай|как|это|мне|почему|объясни|пример|такое|што|про|хочу|задание|падкажы|ответ|поясни|приклад|еще|могу|тему)$/.test(x))
 if(!words.length)return []
 return list.map(t=>{
  const head=norm(t.title+' '+t.term),body=norm(t.brief+' '+t.definition)
  return [t,words.reduce((v,w)=>{const a=w.slice(0,w.length>5?-2:w.length>4?-1:undefined);return v+(head.includes(w)?8:head.includes(a)?5:body.includes(w)?2:body.includes(a)?1:0)},0)]
 }).filter(a=>a[1]>=2).sort((a,b)=>b[1]-a[1]).map(a=>a[0])
}
export function helper(s,t,list,be,step=0){
 if(/убить себя|убью себя|суицид|покончить с собой|хочу умереть|хачу памерці|не хочу жить|не хачу жыць|трогает меня|меня бьют|мяне б'юць|бь[её]т меня|насили|пагражае|угрожа|избива|страшно дома|режу себя|kill myself|hurt me/i.test(s))return {private:true,text:be?'Звярніся зараз да дарослага побач, якому давяраеш. Калі табе пагражае небяспека, перайдзі ў бяспечнае месца і патэлефануй у мясцовую службу экстраннай дапамогі.':'Мне жаль, что тебе так тяжело. Обратись сейчас к взрослому рядом, которому доверяешь. Если тебе угрожает опасность, перейди в безопасное место и позвони в местную экстренную службу.'}
 if(/@|(?:\d[ ()+\-]*){6,}|парол|код\s*(из|для|[0-9])|смс|мой адрес|я живу|тэлефон|мая пошта|мой телефон/i.test(s))return {private:true,text:be?'Пакінь асабістыя звесткі і коды пры сабе. Для заняткаў яны не патрэбныя.':'Оставь личные данные и коды при себе. Для занятия они не нужны.'}
 if(/глуп|туп(ая|ой)|дур[аы]|дурн|нічога не атрымліваецца|ничего не получается/i.test(s))return {private:true,text:be?'Крыўдна, калі не атрымліваецца. Памылка нічога не кажа пра цябе. Зробім адзін маленькі крок разам?':'Обидно, когда не получается. Ошибка ничего не говорит о тебе. Сделаем вместе один маленький шаг?'}
 const wrap=(text,x)=>({text:x?text.replaceAll('[term]',x.term):text,topic:x?.id})
 if(/^(прив[іе]т|добры дзень|здравств|hello|добрый день)/i.test(s))return wrap(be?'Прывітанне! Я Мася, твая лічбавая памочніца. Пра што пагаворым?':'Привет! Я Мася, твоя цифровая помощница. Какую тему разберём?')
 if(/спасиб|дзяку|я понял|зразумел|thank/i.test(s))return wrap(be?'Рада дапамагчы! Цяпер паспрабуй патлумачыць сваімі словамі.':'Рада помочь! А теперь попробуй объяснить своими словами.')
 if(/готов.{0,6}ответ|реши|адказ|ответ|правильно|подска|решение|падказ|answer|раш[ыэ]/i.test(s))return wrap(t?t.hint:be?'З якога слова пачынаецца заданне? Яно падкажа, што трэба зрабіць.':'Какое действие просит выполнить задание? Давай начнём с него.',t)
 const x=t||relevant(list,s)[0]
 if(!x)return wrap(be?'Напішы назву тэмы з урока. Я пашукаю яе ў нашых матэрыялах.':'Пока не нашла такую тему в уроках. Напиши название или одно ключевое слово, например «дроби».')
 if(x.book===7&&x.title.includes('дроби')&&/верх|низ|числит|знаменат|дробь|путаю/i.test(s))return wrap('Представь пиццу из четырёх равных кусочков. Внизу дроби пишут, сколько всего равных кусочков. Наверху — сколько ты выбрала. Что поставишь вниз, если пиццу разрезали на шесть равных частей?',x)
 if(/пример|падрабяз|подроб|прыклад|example|иначе|яшчэ/i.test(s))return wrap(step%2?x.definition:x.detail,x)
 if(/значит|слово|термин|азначае|гэта|такое|определен/i.test(s))return wrap(x.definition,x)
 return wrap(step%3===0?x.brief:step%3===1?x.detail:x.hint2,x)
}
