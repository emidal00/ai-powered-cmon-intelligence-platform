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
/* SD-12: D-7 (KB Assistant questions) pending clarification. No KB Assistant functionality:
   the panel shows UX-1's notice and answers every question with UX-1's fixed reply. */
function assistInit(){
  $('#assist-body').innerHTML=`<div class="banner info" style="padding:10px 12px"><div class="grow small"><b>Answers come only from CMON's own results</b>No AI model and no network. Free-form questions need a language model <span class="tag tag-future">future · needs sponsor approval</span></div></div>`;
}
function kAsk(k){
  const body=$('#assist-body');
  body.insertAdjacentHTML('beforeend',`<div class="msg me">${esc(k)}</div><div class="msg bot small">I can only answer from CMON's results. Understanding free-form questions would need a language model: <span class="tag tag-future">future · needs sponsor approval</span></div>`);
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
  assistInit();
}
