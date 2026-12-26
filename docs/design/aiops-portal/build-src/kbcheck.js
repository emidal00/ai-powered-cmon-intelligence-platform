const {chromium,devices}=require('playwright');const path=require('path');
const url='file://'+path.resolve('/home/user/ai-powered-cmon-intelligence-platform/docs/design/aiops-portal/kb-workspace.html');
(async()=>{const b=await chromium.launch();
for(const [nm,opt] of [['desktop',{viewport:{width:1440,height:900}}],['mobile',devices['iPhone 14']]]){
 const p=await b.newPage(opt);const errs=[];let ext=0;p.on('pageerror',e=>errs.push(e.message));p.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))ext++});
 await p.goto(url);const T=async(l,f)=>{try{console.log(nm,l,'=>',JSON.stringify(await f()))}catch(e){console.log(nm,l,'=> ERROR',e.message.split('\n')[0])}};
 const ev=(s)=>p.evaluate(s);const so=async(s,v)=>{if(await p.locator('#ctxbtn').isVisible()&&!(await p.locator(s).isVisible()))await p.locator('#ctxbtn').click();return p.selectOption(s,v,{timeout:5000})};

 await T('UX-1 sidebar order',()=>ev(()=>[...document.querySelectorAll('.side .nav > *')].map(e=>e.classList.contains('nav-h')?'['+e.textContent+']':e.querySelector('.lbl').textContent).join(' > ')));
 await T('bottom nav',()=>ev(()=>getComputedStyle(document.querySelector('.bnav')).display+' | '+[...document.querySelectorAll('.bnav a')].map(a=>a.textContent.trim()+(a.getAttribute('aria-current')==='page'?'*':'')).join(', ')));
 await T('header',()=>ev(()=>[document.querySelector('#crumb').textContent,document.querySelector('#asof').textContent,Math.round(document.querySelector('.topbar').getBoundingClientRect().height),getComputedStyle(document.querySelector('.ctx')).top]));
 await T('theme light',async()=>{await p.click('#theme');const r=await ev(()=>[document.documentElement.dataset.theme,getComputedStyle(document.body).backgroundColor,getComputedStyle(document.querySelector('#secD')).backgroundColor]);await p.screenshot({path:`shots3/ux1-light-${nm}.png`});await p.click('#theme');return r});
 await T('assistant',async()=>{await p.click(nm==='mobile'?'#fab':'#assist-toggle');await p.click('[data-kask=shared]');const r=await ev(()=>[document.querySelector('#app').classList.contains('with-assist'),document.querySelectorAll('#assist-body .msg.bot .stmt').length,document.querySelector('#assist-body .msg.bot .stmt .t')?.textContent.slice(0,60)]);await p.click('#assist-body [data-kev]');const r2=await ev(()=>[document.querySelector('#app').classList.contains('with-assist'),document.querySelector('#kpanel h2')?.textContent.slice(0,50)]);await p.click('#pclose');return r.concat(r2)});
 await T('AP-4 as creator editor-xa-1',()=>ev(()=>{document.querySelector('#secH').open=true;return document.querySelector('.vs-DRAFT .blk')?.textContent}));
 await T('prototype label',()=>ev(()=>document.querySelector('.proto')?.textContent+' | '+document.querySelector('#ctx .note').textContent.slice(0,40)));
 await T('counts',()=>ev(()=>[...document.querySelectorAll('.cnt')].map(c=>c.innerText.replace('\n','=')).join('; ')));
 await T('OCR badges/not read',()=>ev(()=>[document.querySelectorAll('.ocr').length,document.querySelectorAll('.nread').length,[...document.querySelectorAll('.nread')].map(x=>x.textContent)[0]]));
 // statement click via JS-dispatched click (works under overlays) then by real click on desktop
 await T('stmt click',async()=>{await p.locator('.kst').nth(3).scrollIntoViewIfNeeded();await p.locator('.kst').nth(3).click({timeout:4000});return ev(()=>document.querySelector('#kpanel h2').textContent+' | refs '+[...document.querySelectorAll('#kpanel .chp')].map(x=>x.textContent).join(','))});
 await T('close',async()=>{await p.click('#pclose');return ev(()=>document.querySelector('#kpanel').classList.contains('on'))});
 // select via search (works on mobile too)
 await T('search pay-api-01',async()=>{await p.fill('#ksearch','pay-api-01');return ev(()=>document.querySelector('#kpanel h2').textContent+' up '+document.querySelectorAll('.node.up').length+' down '+document.querySelectorAll('.node.down').length)});
 await p.fill('#ksearch','');await p.click('#pclose');
 // confirm inferred edge from review table (Section G)
 await T('open G + edge e22',async()=>{await ev(()=>{document.querySelector('#secG').open=true});await p.locator('[data-goto2="F-e22"]').click({timeout:4000});return ev(()=>document.querySelector('#kpanel .warnp')?.textContent.slice(0,50)+' | buttons '+[...document.querySelectorAll('#kpanel [data-act]')].map(b=>b.textContent).join('/'))});
 await T('confirm e22',async()=>{await p.locator('#kpanel [data-act=confirm]').click({timeout:4000});return ev(()=>[document.body.classList.contains('drafting'),document.querySelector('#msg').innerText.slice(0,70),document.querySelector('#kpanel .fst')?.textContent,document.querySelector('#kpanel .evb')?.textContent])});
 await T('narrative unchanged by draft (active only)',()=>ev(()=>[...document.querySelectorAll('.kst')].some(s=>s.textContent.includes('Not yet known: whether payment confirmations'))));
 await p.click('#pclose');
 // reject needs reason
 await T('reject w/o reason',async()=>{await p.locator('[data-goto2="F-x5"]').count().then(()=>0);await p.locator('[data-goto2="F-e16"]').click();await p.locator('#kpanel [data-act=reject]').click();await p.click('#rjs');return ev(()=>document.querySelector('#rjr').classList.contains('bad'))});
 await p.click('#pclose');
 // four-eyes: submit as editor-xa-1, approve as editor? approve as approver-xa-1
 await T('submit',async()=>{await p.locator('#rev [data-v=submit]').click();return ev(()=>document.querySelector('#msg').innerText.slice(0,80))});
 await T('approve as editor disabled',()=>ev(()=>document.querySelector('#rev [data-v=approve]').disabled));
 await T('switch approver-xa-1 & approve',async()=>{if(nm==='mobile'||true){await ev(()=>{});}await so('#c-actor','approver-xa-1');await p.locator('#rev [data-v=approve]').click();return ev(()=>document.querySelector('#msg').innerText.slice(0,120))});
 await T('activate as approver-xa-1 (not creator)',async()=>{await ev(()=>{document.querySelector('#secH').open=true});return ev(()=>[document.querySelector('[data-actv]')?.disabled,document.querySelector('.vs-APPROVED .blk')?.textContent||'no block'])});
 await T('rollback block for v6 creator? act as editor (role)',()=>ev(()=>[...document.querySelectorAll('.vs-SUPERSEDED .blk')].map(x=>x.textContent)));
 await T('editor-xa-2 (creator of v5, v7) rollback blocks',async()=>{await so('#c-actor','editor-xa-2');return ev(()=>[...document.querySelectorAll('.blk')].map(x=>x.textContent))});
 await T('activate v8',async()=>{await so('#c-actor','approver-xa-1');await p.locator('[data-actv]').click();return ev(()=>[document.querySelector('#msg').innerText.slice(0,60),document.querySelector('.vs-ACTIVE b').textContent,[...document.querySelectorAll('.kst')].some(s=>s.textContent.includes('Not yet known: whether payment confirmations'))])});
 // diff states
 await T('diff states',()=>ev(()=>{document.querySelector('#df').value='7';document.querySelector('#df').dispatchEvent(new Event('change'));return [...new Set([...document.querySelectorAll('#vers .dk')].map(x=>x.textContent))]}));
 // read-only shared in consuming country XB
 await T('XB read-only shr-mq-01',async()=>{await so('#c-actor','editor-xb-1');await p.click('#scope button[data-c=XB]');await p.fill('#ksearch','shr-mq-01');return ev(()=>[document.querySelector('#kpanel .ro')?.innerText.slice(0,110),document.querySelectorAll('#kpanel [data-edit]').length,!!document.querySelector('#kpanel #raise')])});
 await T('raise clarif',async()=>{await p.click('#raise');return ev(()=>document.querySelector('#msg').innerText.slice(0,90))});
 await T('XA owner view',async()=>{await p.fill('#ksearch','');await so('#c-actor','editor-xa-1');await p.click('#scope button[data-c=XA]');await p.fill('#ksearch','shr-mq-01');return ev(()=>[document.querySelector('#kpanel .ro')?.innerText.slice(0,80),document.querySelectorAll('#kpanel [data-edit]').length])});
 await p.screenshot({path:`shots3/chk-${nm}.png`});
 console.log(nm,'errors',errs,'external',ext,'sw',await ev(()=>document.documentElement.scrollWidth));await p.close()}
await b.close()})();
