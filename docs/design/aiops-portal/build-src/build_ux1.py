"""Build docs/design/aiops-portal/kb-workspace.html inside the UX-1 shell (SD-11).
The UX-1 CSS and shell markup are read from docs/design/prototype/index.html, which is never written."""
import os,re
H=os.path.dirname(os.path.abspath(__file__));D=os.path.dirname(H);P=os.path.join(os.path.dirname(D),'prototype','index.html')
ux=open(P,encoding='utf-8').read()
ux_css=ux[ux.index('<style>')+7:ux.index('</style>')]
shell=ux[ux.index('<a class="skip"'):ux.index('<script>')]
shell=re.sub(r'href="#(overview|alerts|investigate|recommend|decisions|predict)"',r'href="../prototype/index.html#\1"',shell)
KBICON='<svg viewBox="0 0 24 24"><path d="M4 5a2 2 0 012-2h12v16H6a2 2 0 00-2 2z"/><path d="M4 19V5M8 7h6M8 11h6"/></svg>'
side_item='<a href="kb-workspace.html" data-r="kb" aria-current="page">'+KBICON+'<span class="lbl">Knowledge Base</span><span class="tag tag-later" title="Proposed placement, pending Owner approval (ux1-deviations.md D-1)">New</span></a>'
anchor='<span class="lbl">Recommendation</span></a>'
assert shell.count(anchor)==1
shell=shell.replace(anchor,anchor+'\n      '+side_item)
bn_anchor='Advice</a>'
assert shell.count(bn_anchor)==1
shell=shell.replace(bn_anchor,bn_anchor+'\n  <a href="kb-workspace.html" data-r="kb" aria-current="page">'+KBICON+'Knowledge</a>')
shell=shell.replace('<span>Design prototype · UX-1</span>','<span>Design mockup · UX-1 shell</span>')
i=shell.index('<div class="side-foot">');j=shell.index('</div>',i)+6
shell=shell[:i]+'<div class="side-foot">Synthetic data only. XA and XB are invented country codes. Every value on this page is illustrative and computed from mock records, not by CMON.<br><br>UX-1 shell by Nour · KB workspace by Lara (UI/UX)</div>'+shell[j:]
a='<span class="asof hide-m" id="asof">as of 09:08:30 UTC · snapshot T1 · synthetic</span>'
assert a in shell
shell=shell.replace(a,'<span class="asof hide-m" id="asof"></span>')
shell=shell.replace('placeholder="Ask about this situation…"','placeholder="Ask about this knowledge…"')
body=open(os.path.join(H,'kb.ux1.body.html'),encoding='utf-8').read()
k=body.index('<aside id="kpanel"')
a='<main class="content" id="main" tabindex="-1"></main>'
assert a in shell
shell=shell.replace(a,'<main class="content" id="main" tabindex="-1">'+body[:k]+'</main>')
shell=shell.replace('<button class="btn primary fab"',body[k:].strip()+'\n<button class="btn primary fab"',1)
kbcss=open(os.path.join(H,'kb.ux1.css'),encoding='utf-8').read()+'\n/* D-2: seven bottom-nav items instead of six */\n@media (max-width: 820px){.bnav{grid-template-columns:repeat(7,1fr)}.bnav a{font-size:9.5px}}\n'
core=open(os.path.join(H,'ux1-core.js'),encoding='utf-8').read()
js=core+open(os.path.join(H,'kb.data.js'),encoding='utf-8').read()+'\n'+open(os.path.join(H,'kb.js'),encoding='utf-8').read()+'\n'+open(os.path.join(H,'ux1-shell.js'),encoding='utf-8').read()+'\nux1Bind();PAGE();\n'
head=('<!DOCTYPE html>\n<html lang="en" data-theme="dark">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
 '<title>Knowledge Base · CMON Intelligence Hub (design mockup)</title>\n'
 '<meta name="description" content="KB workspace design mockup inside the UX-1 shell (SD-11). Synthetic data only. Not the product.">\n<style>\n'
 '/* ===== UX-1 design system, copied unchanged from docs/design/prototype/index.html ===== */\n')
html=head+ux_css+'\n'+kbcss+'</style>\n</head>\n<body>\n'+shell+'<script>\n'+js+'</script>\n</body>\n</html>\n'
open(os.path.join(D,'kb-workspace.html'),'w',encoding='utf-8').write(html)
print('wrote',os.path.join(D,'kb-workspace.html'),len(html))
