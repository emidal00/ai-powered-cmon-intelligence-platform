import json,sys
D=json.load(open('/tmp/claude-0/s/147304120023/scratchpad/aiops/modules_raw.json'))
E2=json.load(open('/tmp/claude-0/s/147304120023/scratchpad/aiops/engine_v3.json'))
kind={a:g['kind'] for c in D['full'].values() for g in c['groups'] for a in g['alert_ids']}
for a in D['alerts']: a['kind']=kind.get(a['id'],'problem')
def trim(p):
    if isinstance(p,dict) and 'findings' in p:
        p=dict(p);p['findings']=[{k:v for k,v in f.items() if k!='window'} for f in p['findings']]
    return p
for k in E2:
    E2[k]={kk:trim(v) for kk,v in E2[k].items()}
M='/tmp/claude-0/s/147304120023/scratchpad/aiops/mod/'
css=open(M+'core.css').read();core=open(M+'core.js').read()
PTS=[f'2026-03-10T{t}:00+00:00' for t in ['09:00','09:15','09:30','09:45']]
def page(name,title,data,js,body):
    s=json.dumps(data,separators=(',',':'));assert '</script' not in s.lower()
    html=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>CMON {title}: design mockup (synthetic data)</title><style>{css}</style></head><body>
{body}<script>const CM={s};
{core}
{js}
PAGE();</script></body></html>'''
    open(f'/home/user/ai-powered-cmon-intelligence-platform/docs/design/aiops-portal/{name}','w').write(html);print(name,len(html))
ref={c:{'catalogue':v.get('catalogue'),'policies':bool(v.get('policies'))} for c,v in D['ref'].items()}
base={'as_of':D['as_of'],'points':PTS,'alerts':D['alerts'],'ref':ref}
if 'noise' in sys.argv: page('noise.html','Noise reduction',{**base,'noise':E2['noise'],'noise_nokb':E2['noise_nokb']},open(M+'noise.js').read(),open(M+'noise.body.html').read())
if 'gaps' in sys.argv:
    tel=json.load(open('/tmp/claude-0/s/147304120023/scratchpad/aiops/dev2-s3/src/cmon/fixtures/intake/XA/sources/SynthMetrics_readings.json'))['readings']
    page('alert-gaps.html','Alert gap analysis',{**base,'gaps':E2['gaps'],'telemetry':tel},open(M+'gaps.js').read(),open(M+'gaps.body.html').read())

TABS=json.load(open('/tmp/claude-0/s/147304120023/scratchpad/aiops/tabs.json'))
for c in TABS.values():
    for card in c['cards']: card.pop('times',None)
slim={k:{kk:{'summary':v.get('summary'),'knowledge_basis':v.get('knowledge_basis')} for kk,v in E2[k].items()} for k in ('noise','gaps')}
for nm,act,title in [('overview','ov','Overview'),('knowledge','kb','Knowledge Base'),('intake','intake','Intake'),('incidents','inc','Incidents')]:
    if nm in sys.argv or 'tabs' in sys.argv:
        page(nm+'.html',title,{**base,'tabs':TABS,'noise':slim['noise'],'gaps':slim['gaps']},open(M+nm+'.js').read(),open(M+nm+'.body.html').read())

if 'kbw' in sys.argv or 'tabs' in sys.argv:
    page('kb-workspace.html','Knowledge Base workspace',{'as_of':'2026-03-10T09:45:00+00:00','points':PTS,'alerts':[],'ref':{}},open(M+'kb.data.js').read()+'\n'+open(M+'kb.js').read(),open(M+'kb.body.html').read())
