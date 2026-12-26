/* UX-1 shell behaviour for the KB workspace page: same controls as docs/design/prototype/index.html
   (theme switch, country scope, crumb, as-of, CMON Assistant). Deterministic, no network. */
function ux1Head(){
  $('#crumb').innerHTML=`CMON <span class="muted">/ Knowledge Base</span>`;
  $$('#scope button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.c===ST.country)));
  $('#assist-scope').textContent=ST.country;
  const av=AV(),dv=DV();
  $('#asof').textContent=`as of ${fmtT(KB.as_of)} · ${vname(av)} active${dv?' · '+vname(dv)+' '+dv.status.replace('_',' ').toLowerCase():''} · synthetic`;
  document.title='Knowledge Base · CMON Intelligence Hub (design mockup)';
}
const AQ=[['deps','What does this application depend on?'],['shared','What is shared with other countries?'],['unknown','What does CMON not know yet?']];
function assistInit(){
  $('#assist-body').innerHTML=`<div class="banner info" style="padding:10px 12px"><div class="grow small"><b>Answers come only from CMON's own results</b>Here: the active knowledge version. No AI model and no network. Each answer links to its evidence. Free-form questions need a language model <span class="tag tag-future">future · needs sponsor approval</span></div></div><div class="assist-q">${AQ.map(q=>`<button type="button" data-kask="${q[0]}">${q[1]}</button>`).join('')}</div>`;
}
function kAsk(k){
  const body=$('#assist-body');const q=AQ.find(x=>x[0]===k);
  body.insertAdjacentHTML('beforeend',`<div class="msg me">${esc(q?q[1]:k)}</div>`);
  if(!q){body.insertAdjacentHTML('beforeend',`<div class="msg bot small">I can only answer from CMON's results. Try one of the suggested questions. Understanding free-form questions would need a language model: <span class="tag tag-future">future · needs sponsor approval</span></div>`);return}
  const N=narrative();const want={deps:['How a request flows','Dependencies'],shared:['Shared and country-specific'],unknown:['Unknowns']}[k];
  const rows=[];N.forEach(([h,ss],i)=>{if(want.includes(h))ss.forEach((s,j)=>rows.push([s,i,j]))});
  body.insertAdjacentHTML('beforeend',`<div class="msg bot"><div class="small muted">${esc(ST.country)} · ${esc(vname(AV()))} · active facts only</div>${rows.map(([s,i,j])=>`<div class="stmt">${badge(s.cls)}<span class="t">${esc(s.text)} <span class="refs"><button type="button" class="ref" data-kev="${i}.${j}">evidence</button></span></span></div>`).join('')||'<div class="small">Nothing stated in this context.</div>'}</div>`);
  body.scrollTop=body.scrollHeight;
}
function setAssist(on){$('#app').classList.toggle('with-assist',on);$('#assist-toggle').setAttribute('aria-expanded',String(on));if(on){if(ST.sel){ST.sel=null;RENDER()}setTimeout(()=>$('#assist-in').focus(),30)}}
function ux1Bind(){
  $('#scope').addEventListener('click',e=>{const b=e.target.closest('button');if(b)setCountry(b.dataset.c)});
  $('#theme').addEventListener('click',()=>{const d=document.documentElement,t=d.dataset.theme==='dark'?'light':'dark';d.dataset.theme=t;$('#theme').setAttribute('aria-label',`Switch to ${t==='dark'?'light':'dark'} theme`)});
  $('#assist-toggle').addEventListener('click',()=>setAssist(!$('#app').classList.contains('with-assist')));
  $('#fab').addEventListener('click',()=>setAssist(true));$('#assist-close').addEventListener('click',()=>setAssist(false));
  $('#assist-send').addEventListener('click',()=>{const v=$('#assist-in').value.trim();if(v){kAsk(v);$('#assist-in').value=''}});
  $('#assist-in').addEventListener('keydown',e=>{if(e.key==='Enter')$('#assist-send').click()});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){if($('#app').classList.contains('with-assist'))setAssist(false);else if(ST.sel){ST.sel=null;RENDER()}}});
  $('#assist').addEventListener('click',e=>{const a=e.target.closest('[data-kask]');if(a)return kAsk(a.dataset.kask);const v=e.target.closest('[data-kev]');if(v){setAssist(false);ST.sel={t:'stmt',id:v.dataset.kev};RENDER()}});
  assistInit();
}
