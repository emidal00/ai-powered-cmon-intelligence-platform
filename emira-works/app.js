/* Emira Works: people, tasks, profiles and on-screen menus.
   Task data is the same as the first (2D) version: same storage key and role ids. */
{
const KEY='emira-works:v1';
const ROOM={executive:'المكتب التنفيذي',business:'تطوير الأعمال',lab:'مختبر CMON'};
const people=[
 {id:'executive-secretary',room:'executive',en:'Executive Secretary',ar:'سكرتير تنفيذي',about:'ينظّم جدولك ومراسلاتك، ويحوّل كل طلب إلى المختص المناسب في الفريق.',focus:['التقويم والمواعيد','المراسلات','المتابعة'],c:'#7a2234'},
 {id:'travel-analyst',room:'executive',name:'Abd',nameAr:'عبد',en:'Travel Analyst',ar:'محلل سفر',photo:'img/abd.jpg',about:'يقارن خيارات السفر والإقامة على أساس السعر الإجمالي الفعلي، شاملًا الضرائب والرسوم وشروط الإلغاء.',focus:['الفنادق','الطيران','شروط الإلغاء'],c:'#3b3e3a'},
 {id:'market-analyst',room:'business',en:'Market Analyst',ar:'محلل سوق',about:'يدرس حجم السوق والمنافسين والاتجاهات، ويلخّصها في نتائج قابلة للقرار.',focus:['حجم السوق','المنافسون','الاتجاهات'],c:'#7a2234'},
 {id:'commercial-analyst',room:'business',en:'Commercial Analyst',ar:'محلل تجاري',about:'يبني نماذج التسعير والإيرادات، ويقيّم جدوى الصفقات وهوامشها.',focus:['التسعير','الإيرادات','الهوامش'],c:'#1f2a44'},
 {id:'demand-validation-analyst',room:'business',en:'Demand Validation Analyst',ar:'محلل التحقق من الطلب',about:'يختبر وجود طلب حقيقي قبل الاستثمار، عبر فرضيات قابلة للقياس وإشارات من العملاء.',focus:['فرضيات الطلب','مقابلات العملاء','إشارات السوق'],c:'#5d6b7a'},
 {id:'requirements-analyst',room:'lab',en:'Requirements Analyst',ar:'محلل متطلبات',about:'يحوّل الاحتياجات إلى متطلبات واضحة ومعايير قبول لمنصة CMON.',focus:['قصص المستخدم','معايير القبول','نطاق العمل'],c:'#9c8a78'},
 {id:'ai-architect',room:'lab',en:'AI Architect',ar:'معماري الذكاء الاصطناعي',about:'يصمّم بنية النماذج وتدفّق البيانات وقواعد تجميع التنبيهات في منصة CMON.',focus:['بنية النماذج','تدفق البيانات','تجميع التنبيهات'],c:'#6b2232'},
 {id:'developer',room:'lab',en:'Developer',ar:'مطوّر',about:'يبني الميزات ويصلح الأخطاء في منصة CMON، ويكتب الشيفرة واختباراتها.',focus:['الميزات','إصلاح الأخطاء','الاختبارات الآلية'],c:'#222'},
 {id:'qa-tester',room:'lab',en:'QA Tester',ar:'مختبِر الجودة',about:'يتحقق من سلوك المنصة بحالات اختبار موثّقة، ويبلغ عن أي انحراف بالأدلة.',focus:['حالات الاختبار','الانحدار','الأدلة'],c:'#4a5a8a'}
];
const EMI={id:'emi',name:'Emi',nameAr:'إيمي',en:'Company Director',ar:'مديرة الشركة',photo:'img/emi.jpg',about:'مديرة إميرا ووركس. تتجول في المكتب، وتُسند المهام للفريق، وتتابع النتائج.'};
const P=Object.fromEntries(people.map(p=>[p.id,p]));
const ST={assigned:'مُسندة',copied:'نُسخت لإرسالها للوكيل',result:'النتيجة مسجّلة',closed:'مغلقة يدويًا'};
const PRI={normal:'عادية',high:'عالية'},PRIen={normal:'Normal',high:'High'};

const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const uid=()=>'EW-'+Math.random().toString(36).slice(2,6).toUpperCase();
const now=()=>new Date().toISOString();
const fmt=iso=>{try{return new Date(iso).toLocaleString('ar-EG-u-nu-latn',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})}catch(e){return iso}};
const fmtDay=d=>{if(!d)return'';const[y,m,dd]=d.split('-').map(Number);try{return new Date(y,m-1,dd).toLocaleDateString('ar-EG-u-nu-latn',{weekday:'short',day:'numeric',month:'short'})}catch(e){return d}};
const title=p=>p.name||p.en;
const sub=p=>p.name?`${p.en} · ${p.ar}`:p.ar;

function seed(){
 const t=now();
 return {v:1,current:{
  'travel-analyst':{id:uid(),title:'مقارنة السعر الإجمالي لإقامة تسع ليالٍ في Holiday Inn Dubai Festival City',details:'Compare the total price of a nine-night stay at Holiday Inn Dubai Festival City across booking channels (hotel direct, IHG app, and major booking sites).\nInclude all taxes and fees, including the Dubai tourism dirham fee, and note breakfast and cancellation terms for each option.\nReturn: a ranked list by total price for 9 nights, with the cheapest refundable option highlighted.\nStay dates: add before sending.',due:'',priority:'normal',created:t,status:'assigned',statusAt:t,source:'manual',sample:true},
  'qa-tester':{id:uid(),title:'التحقق من فصل الدول في تجميع تنبيهات CMON',details:'Verify that CMON alert grouping never merges alerts from different countries into the same group.\nTest: identical site or device names in two countries, alerts with a missing or malformed country code, and bursts arriving within the same grouping window.\nReturn: pass/fail per case with evidence (alert IDs, group IDs, timestamps) and steps to reproduce any failure.',due:'',priority:'high',created:t,status:'assigned',statusAt:t,source:'manual',sample:true}
 },history:{}};
}
function load(){
 try{const s=localStorage.getItem(KEY);if(s){const d=JSON.parse(s);if(d&&d.v===1){d.current=d.current||{};d.history=d.history||{};return d}}}catch(e){}
 const d=seed();save(d);return d;
}
function save(d){try{localStorage.setItem(KEY,JSON.stringify(d))}catch(e){}}
let state=load();

const $=id=>document.getElementById(id);
const EW=window.EW={people,P,EMI,esc,state:()=>state,hasTask:id=>!!state.current[id]};

/* ---------- avatars ---------- */
function face(p,cls){
 if(p.photo)return `<img class="${cls}" src="${p.photo}" alt="${esc(title(p))}">`;
 const ini=p.en.split(' ').map(w=>w[0]).join('').slice(0,2);
 return `<span class="${cls} ini" style="background:${p.c}">${esc(ini)}</span>`;
}

/* ---------- status ---------- */
function statusTags(a){
 if(!a)return '';
 if(a.workflow&&a.workflow.state==='running')return `<span class="tag run">Running · قيد التشغيل</span>`;
 if(a.workflow&&a.workflow.state==='completed')return `<span class="tag done">Completed · مكتملة</span>`;
 return `<span class="tag man">متابعة يدوية</span><span class="tag st">${ST[a.status]||ST.assigned}</span>`;
}
function latestResult(pid){
 const a=state.current[pid];
 if(a&&a.result)return {text:a.result,at:a.resultAt,title:a.title,wf:a.workflow&&a.workflow.resultFrom};
 const h=(state.history[pid]||[]).find(x=>x.result);
 return h?{text:h.result,at:h.resultAt,title:h.title}:null;
}
function copyText(p,a){
 return `Emira Works · Assignment for ${p.name?p.name+' — ':''}${p.en} (${p.ar})
To: Claude agent — ${p.en}
Assignment ID: ${a.id}

Task: ${a.title}

Details:
${a.details||'—'}

Due: ${a.due||'Not set'}
Priority: ${PRIen[a.priority]||'Normal'}

Tracking: manual. Reply with your result so it can be recorded in Emira Works.`;
}

/* ---------- sheet ---------- */
let open=null,mode='view',draft=null,copyFail=null;
function head(p,room){
 return `<div class="pro">${face(p,'ph')}<div><h3 id="pname"><bdi>${esc(title(p))}</bdi></h3><p>${esc(sub(p))}${room?' · '+esc(room):''}</p></div></div>`;
}
function teamRows(){
 return `<div class="list">${people.map(p=>{const a=state.current[p.id];
  return `<button class="row" type="button" data-open="${p.id}">${face(p,'av')}<div><b><bdi>${esc(title(p))}</bdi></b><span>${esc(sub(p))} · ${a?esc(a.title):'لا توجد مهمة حالية'}</span></div>${a?statusTags(a).replace('<span class="tag man">متابعة يدوية</span>',''):''}</button>`}).join('')}</div>`;
}
function renderSheet(){
 let h='';
 if(open==='team'){
  h=`<h3 class="sh" id="pname">الفريق</h3><p class="fine" style="margin-top:0">كل المهام محفوظة على هذا الجهاز وتُتابَع يدويًا.</p>${teamRows()}`;
 }else if(open==='emi'){
  const n=Object.keys(state.current).length;
  h=`<div class="hero">${face(EMI,'big')}<div><h3 id="pname"><bdi>Emi</bdi></h3><p>${esc(EMI.ar)} · <bdi>${esc(EMI.en)}</bdi></p></div></div>
  <p class="about">${esc(EMI.about)}</p>
  <div class="box"><h4>مهام الفريق <span class="meta">${n} مهمة حالية</span></h4>${teamRows()}</div>`;
 }else{
  const p=P[open];if(!p)return;
  const a=state.current[p.id],lr=latestResult(p.id),hist=state.history[p.id]||[];
  h=p.photo?`<div class="hero">${face(p,'big')}<div><h3 id="pname"><bdi>${esc(title(p))}</bdi></h3><p>${esc(sub(p))} · ${esc(ROOM[p.room])}</p></div></div>`:head(p,ROOM[p.room]);
  if(mode==='assign'||mode==='result'){
   const d=draft||{};
   if(mode==='assign')h+=`<form id="f"><label for="f-title">عنوان المهمة</label><input id="f-title" required value="${esc(d.title)}" autocomplete="off">
   <label for="f-details">التفاصيل والمطلوب تسليمه</label><textarea id="f-details">${esc(d.details)}</textarea>
   <div class="two"><div><label for="f-due">الموعد</label><input id="f-due" type="date" value="${esc(d.due)}"></div>
   <div><label for="f-pri">الأولوية</label><select id="f-pri"><option value="normal"${d.priority!=='high'?' selected':''}>عادية</option><option value="high"${d.priority==='high'?' selected':''}>عالية</option></select></div></div>
   <p class="fine">تُحفظ المهمة في قائمة مهام <bdi>${esc(title(p))}</bdi> على هذا الجهاز وتُتابَع يدويًا. ${a&&!d.editing?'المهمة الحالية ستنتقل إلى السجل.':''}</p>
   <div class="acts"><button class="btn" type="button" data-act="cancel">إلغاء</button><button class="btn p" type="submit">${d.editing?'حفظ التعديل':'إسناد المهمة'}</button></div></form>`;
   else h+=`<form id="f"><label for="f-result">النتيجة التي وصلتك من الوكيل</label><textarea id="f-result" required>${esc(d.result)}</textarea>
   <p class="fine">الصقي ردّ الوكيل هنا. ستُسجَّل كنتيجة يدوية.</p>
   <div class="acts"><button class="btn" type="button" data-act="cancel">إلغاء</button><button class="btn p" type="submit">حفظ النتيجة</button></div></form>`;
  }else{
   h+=`<p class="about">${esc(p.about)}</p><ul class="chips">${p.focus.map(f=>`<li>${esc(f)}</li>`).join('')}</ul>`;
   h+=`<div class="box"><h4>المهمة الحالية <span class="meta">${statusTags(a)}</span></h4>`;
   if(a){
    h+=`<p class="t">${esc(a.title)}</p><p class="d" dir="auto">${esc(a.details)}</p>
    <div class="meta"><span>${esc(a.id)}</span><span>· الأولوية ${PRI[a.priority]||PRI.normal}</span>${a.due?`<span>· الموعد ${esc(fmtDay(a.due))}</span>`:''}<span>· ${ST[a.status]?esc(ST[a.status])+' ':''}${esc(fmt(a.statusAt))}</span></div>
    ${a.sample?'<p class="fine">مهمة نموذجية للبدء.</p>':''}`;
    if(copyFail)h+=`<p class="fine">تعذّر النسخ التلقائي. حدّدي النص وانسخيه:</p><textarea id="copybox" readonly>${esc(copyFail)}</textarea>`;
   }else h+=`<p class="empty">لا توجد مهمة حالية.</p>`;
   h+=`</div><div class="acts">
    <button class="btn p${a?'':' w'}" type="button" data-act="assign">إسناد مهمة</button>
    ${a?`<button class="btn" type="button" data-act="copy">نسخ المهمة</button>
    <button class="btn" type="button" data-act="result">تسجيل نتيجة</button>
    <button class="btn" type="button" data-act="edit">تعديل</button>
    <button class="btn w" type="button" data-act="close">إغلاق المهمة يدويًا</button>`:''}
   </div>`;
   h+=`<div class="box"><h4>آخر نتيجة ${lr?`<span class="meta"><span class="tag ${lr.wf?'done':'man'}">${lr.wf?'من سير العمل':'مسجّلة يدويًا'}</span></span>`:''}</h4>${lr?`<p class="res" dir="auto">${esc(lr.text)}</p><div class="meta" style="margin-top:6px"><span>${esc(lr.title)}</span><span>· ${esc(fmt(lr.at))}</span></div>`:'<p class="empty">لا توجد نتيجة بعد.</p>'}</div>`;
   if(hist.length)h+=`<details><summary>السجل (${hist.length})</summary><ul class="hist">${hist.map(x=>`<li><b>${esc(x.title)}</b><br><span class="meta">${esc(ST[x.status]||'')} · ${esc(fmt(x.statusAt))}</span></li>`).join('')}</ul></details>`;
  }
 }
 $('sbody').innerHTML=h;
}
function openSheet(id,m){
 hideMenu();open=id;mode=m||'view';copyFail=null;
 draft=mode==='assign'?{title:'',details:'',due:'',priority:'normal'}:null;
 renderSheet();$('sheet').classList.add('on');$('veil').classList.add('on');$('sheet').setAttribute('aria-hidden','false');$('sheet').scrollTop=0;
 setTimeout(()=>{const f=$('f-title');(f||$('close')).focus({preventScroll:true})},60);snap();
}
function closeSheet(){open=null;mode='view';draft=null;$('sheet').classList.remove('on');$('veil').classList.remove('on');$('sheet').setAttribute('aria-hidden','true');snap()}
EW.openSheet=openSheet;EW.closeSheet=closeSheet;EW.sheetOpen=()=>!!open;

/* ---------- toast + undo ---------- */
let undoFn=null,tt=0;
function toast(msg,label,fn,ms){undoFn=fn||null;$('tmsg').textContent=msg;$('undo').textContent=label||'تراجع';$('undo').hidden=!fn;$('toast').classList.add('on');clearTimeout(tt);tt=setTimeout(()=>$('toast').classList.remove('on'),ms||(fn?6000:2600))}
EW.toast=toast;
const clone=o=>JSON.parse(JSON.stringify(o));
function commit(fn,msg,undoable=true){
 const prev=clone(state);fn(state);save(state);if(open)renderSheet();EW.onState&&EW.onState();
 toast(msg,'تراجع',undoable?()=>{state=prev;save(state);if(open)renderSheet();EW.onState&&EW.onState()}:null);
}

/* ---------- interaction menu (shown when Emi reaches someone) ---------- */
let menuFor=null;
function showMenu(id,opts){
 const p=P[id];if(!p)return;menuFor=id;
 const o=opts||{};
 $('menu').innerHTML=`<div class="mh">${face(p,'av')}<div><b><bdi>${esc(title(p))}</bdi></b><span><bdi>${esc(p.en)}</bdi></span><span>${esc(p.ar)}</span></div><button class="mx" type="button" data-m="x" aria-label="إغلاق">×</button></div>
 <button type="button" data-m="tasks">عرض المهام<small>View tasks</small></button>
 <button type="button" data-m="assign">إسناد مهمة<small>Assign task</small></button>
 ${o.meet?`<button type="button" data-m="${o.meet}">${o.meet==='meet'?'قابلني في غرفة الاجتماعات<small>Meet me in the meeting room</small>':'ارجع إلى مكتبك<small>Back to your desk</small>'}</button>`:''}`;
 $('menu').hidden=false;
}
function hideMenu(){menuFor=null;$('menu').hidden=true}
EW.showMenu=showMenu;EW.hideMenu=hideMenu;EW.menuFor=()=>menuFor;
$('menu').addEventListener('click',e=>{
 const b=e.target.closest('[data-m]');if(!b||!menuFor)return;const id=menuFor,m=b.dataset.m;
 if(m==='x')hideMenu();
 else if(m==='tasks')openSheet(id,'view');
 else if(m==='assign')openSheet(id,'assign');
 else{hideMenu();EW.onMeet&&EW.onMeet(id,m)}
});

/* ---------- workflow hook (for a future connected workflow) ---------- */
window.emiraWorkflow={
 report({role,state:st,result}){
  if(!P[role]||!['running','completed'].includes(st))return false;
  commit(s=>{const a=s.current[role];if(!a)return;a.workflow={state:st,reportedAt:now(),resultFrom:!!result};if(result){a.result=String(result);a.resultAt=now()}},'وصل تحديث من سير العمل',false);
  return true;
 }
};

/* ---------- events ---------- */
$('sheet').addEventListener('click',e=>{
 const o=e.target.closest('[data-open]');if(o){openSheet(o.dataset.open);return}
 const t=e.target.closest('[data-act]');if(!t)return;
 const act=t.dataset.act,p=P[open],a=p&&state.current[p.id];if(!p)return;
 if(act==='assign'){mode='assign';draft={title:'',details:'',due:'',priority:'normal'};renderSheet();$('f-title').focus()}
 else if(act==='edit'){mode='assign';draft={title:a.title,details:a.details,due:a.due,priority:a.priority,editing:true};renderSheet()}
 else if(act==='result'){mode='result';draft={result:a.result||''};renderSheet();$('f-result').focus()}
 else if(act==='cancel'){mode='view';draft=null;renderSheet()}
 else if(act==='copy'){
  const txt=copyText(p,a);
  const ok=()=>{copyFail=null;commit(s=>{const x=s.current[p.id];if(x.status==='assigned'){x.status='copied';x.statusAt=now()}},'نُسخت المهمة. الصقيها في محادثة وكيل '+p.en,false)};
  const fail=()=>{copyFail=txt;renderSheet();const b=$('copybox');b&&(b.focus(),b.select())};
  try{navigator.clipboard.writeText(txt).then(ok,fail)}catch(err){fail()}
 }
 else if(act==='close'){commit(s=>{const x=s.current[p.id];x.status='closed';x.statusAt=now();(s.history[p.id]=s.history[p.id]||[]).unshift(x);delete s.current[p.id]},'أُغلقت المهمة يدويًا')}
 snap();
});
$('sheet').addEventListener('submit',e=>{
 e.preventDefault();const p=P[open];if(!p)return;
 if(mode==='assign'){
  const t=$('f-title').value.trim();if(!t){$('f-title').focus();return}
  const f={title:t,details:$('f-details').value.trim(),due:$('f-due').value,priority:$('f-pri').value};
  const editing=draft&&draft.editing;
  commit(s=>{
   if(editing){Object.assign(s.current[p.id],f);delete s.current[p.id].sample}
   else{const old=s.current[p.id];if(old)(s.history[p.id]=s.history[p.id]||[]).unshift(old);const ts=now();s.current[p.id]={id:uid(),...f,created:ts,status:'assigned',statusAt:ts,source:'manual'}}
  },editing?'حُفظ التعديل':'أُسندت المهمة إلى '+title(p));
 }else if(mode==='result'){
  const v=$('f-result').value.trim();if(!v){$('f-result').focus();return}
  commit(s=>{const x=s.current[p.id];x.result=v;x.resultAt=now();x.status='result';x.statusAt=now()},'سُجّلت النتيجة');
 }
 mode='view';draft=null;renderSheet();snap();
});
$('sheet').addEventListener('input',e=>{if(!draft||!e.target.id)return;const k={'f-title':'title','f-details':'details','f-due':'due','f-pri':'priority','f-result':'result'}[e.target.id];if(k){draft[k]=e.target.value;snap()}});
$('close').addEventListener('click',closeSheet);
$('veil').addEventListener('click',closeSheet);
$('undo').addEventListener('click',()=>{const f=undoFn;undoFn=null;$('toast').classList.remove('on');f&&f()});
$('team').addEventListener('click',()=>openSheet('team'));
$('me').addEventListener('click',()=>openSheet('emi'));
addEventListener('keydown',e=>{if(e.key==='Escape'){if(open)closeSheet();else hideMenu()}});
addEventListener('claude:export',e=>e.detail.setRows('#sbody',people.map(p=>{const a=state.current[p.id];return{'Name':p.name||'','Role':p.en,'الدور':p.ar,'Current assignment':a?a.title:'','Status':a?(a.workflow?a.workflow.state:'Manual · '+(ST[a.status]||'')):'','Latest result':(latestResult(p.id)||{}).text||''}})));

/* ---------- live reload: keep the open profile, any unsent draft, and the scene ---------- */
function snap(){window.claude?.hot?.snapshot?.(()=>({open,mode,draft,world:EW.worldState?EW.worldState():null}))}
EW.snap=snap;
EW.restoreUI=d=>{if(d&&d.open&&(P[d.open]||d.open==='team'||d.open==='emi')){openSheet(d.open,d.mode);if(d.draft){draft=d.draft;renderSheet()}}};
}
