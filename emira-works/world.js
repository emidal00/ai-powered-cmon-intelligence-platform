/* Emira Works: the walkable 3D office floor (three.js r128).
   Units are metres. The floor runs x -10..10 and z -8..8; the windows are on the back wall (z = -8). */
{
const EW=window.EW,$=id=>document.getElementById(id);
function fail(msg){$('load').classList.add('err');$('load').querySelector('p').textContent=msg}
function boot(saved){
if(!window.THREE){fail('تعذّر تحميل محرك العرض ثلاثي الأبعاد. تحقّقي من الاتصال ثم أعيدي فتح الصفحة. لا تزال قائمة الفريق والمهام تعمل.');return}
const T=THREE,canvas=$('gl');
let renderer;
try{renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:'high-performance'})}catch(e){fail('هذا المتصفح لا يدعم WebGL. لا تزال قائمة الفريق والمهام تعمل.');return}
renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));
renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
const scene=new T.Scene();scene.background=new T.Color('#cfe2ef');
scene.fog=new T.Fog('#dce8f0',28,70);
const camera=new T.PerspectiveCamera(50,1,.1,140);

/* ---------- helpers ---------- */
const mats={};
const M=(c,r=.8,m=0,extra)=>{const k=c+r+m+(extra?JSON.stringify(Object.keys(extra)):'');if(!extra&&mats[k])return mats[k];const x=new T.MeshStandardMaterial(Object.assign({color:c,roughness:r,metalness:m},extra||{}));if(!extra)mats[k]=x;return x};
function add(geo,mat,x,y,z,parent,shadow=true){const m=new T.Mesh(geo,mat);m.position.set(x||0,y||0,z||0);m.castShadow=m.receiveShadow=shadow;(parent||scene).add(m);return m}
const box=(w,h,d,mat,x,y,z,p,s)=>add(new T.BoxGeometry(w,h,d),mat,x,y,z,p,s);
const cyl=(rt,rb,h,mat,x,y,z,p,seg=18)=>add(new T.CylinderGeometry(rt,rb,h,seg),mat,x,y,z,p);
const sph=(r,mat,x,y,z,p,ws=16,hs=12)=>add(new T.SphereGeometry(r,ws,hs),mat,x,y,z,p);
const grp=(x,z,ry,p)=>{const g=new T.Group();g.position.set(x,0,z);g.rotation.y=ry||0;(p||scene).add(g);return g};
function ctex(w,h,draw,rep){const c=document.createElement('canvas');c.width=w;c.height=h;draw(c.getContext('2d'),w,h);const t=new T.CanvasTexture(c);t.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());if(rep){t.wrapS=t.wrapT=T.RepeatWrapping;t.repeat.set(rep[0],rep[1])}return t}
const rnd=(a,b)=>a+Math.random()*(b-a);

/* ---------- textures (drawn, so there is nothing to download) ---------- */
const stoneTex=(base,line,tiles,rep)=>ctex(512,512,(g,w,h)=>{
 g.fillStyle=base;g.fillRect(0,0,w,h);
 for(let i=0;i<260;i++){g.fillStyle=`rgba(${Math.random()<.5?'120,95,70':'255,250,240'},${rnd(.03,.08)})`;const y=rnd(0,h);g.fillRect(0,y,w,rnd(1,5))}
 for(let i=0;i<900;i++){g.fillStyle=`rgba(110,85,60,${rnd(.04,.12)})`;g.fillRect(rnd(0,w),rnd(0,h),rnd(1,3),rnd(1,2))}
 g.strokeStyle=line;g.lineWidth=3;const sx=w/tiles[0],sy=h/tiles[1];
 for(let i=0;i<=tiles[0];i++){g.beginPath();g.moveTo(i*sx,0);g.lineTo(i*sx,h);g.stroke()}
 for(let i=0;i<=tiles[1];i++){g.beginPath();g.moveTo(0,i*sy);g.lineTo(w,i*sy);g.stroke()}
},rep);
const floorTex=stoneTex('#ddcdb6','rgba(170,150,125,.55)',[2,2],[10,8]);
const wallStone=stoneTex('#ddd0bb','rgba(160,140,115,.5)',[2,4],[2.6,1.6]);
const wood=(c1,c2)=>ctex(256,256,(g,w,h)=>{g.fillStyle=c1;g.fillRect(0,0,w,h);for(let i=0;i<70;i++){g.strokeStyle=`rgba(${Math.random()<.5?'40,20,10':'255,220,180'},${rnd(.05,.16)})`;g.lineWidth=rnd(1,3);g.beginPath();const y=rnd(0,h);g.moveTo(0,y);g.bezierCurveTo(w*.3,y+rnd(-6,6),w*.7,y+rnd(-6,6),w,y+rnd(-4,4));g.stroke()}g.fillStyle=c2;g.globalAlpha=.08;g.fillRect(0,0,w,h)});
const walnutT=wood('#6e4428','#2a160b');
const slatT=ctex(256,128,(g,w,h)=>{g.fillStyle='#9a6a3e';g.fillRect(0,0,w,h);for(let x=0;x<w;x+=16){g.fillStyle='#b07c4a';g.fillRect(x,0,11,h);g.fillStyle='rgba(255,230,190,.25)';g.fillRect(x,0,2,h)}},[3,1]);
const rugT=ctex(512,384,(g,w,h)=>{
 g.fillStyle='#6d1f2c';g.fillRect(0,0,w,h);
 g.strokeStyle='#c9a46a';g.lineWidth=10;g.strokeRect(18,18,w-36,h-36);
 g.strokeStyle='#2c2340';g.lineWidth=14;g.strokeRect(38,38,w-76,h-76);
 g.fillStyle='#8c2b39';g.fillRect(56,56,w-112,h-112);
 for(let i=0;i<40;i++){g.fillStyle=['#c9a46a','#2c2340','#e6d6bd'][i%3];g.globalAlpha=.55;const x=70+((i*53)%(w-140)),y=70+((i*37)%(h-140));g.beginPath();g.moveTo(x,y-7);g.lineTo(x+7,y);g.lineTo(x,y+7);g.lineTo(x-7,y);g.fill()}
 g.globalAlpha=1;g.fillStyle='#2c2340';g.beginPath();g.ellipse(w/2,h/2,95,70,0,0,7);g.fill();
 g.fillStyle='#c9a46a';g.beginPath();g.ellipse(w/2,h/2,62,44,0,0,7);g.fill();
 g.fillStyle='#6d1f2c';g.beginPath();g.ellipse(w/2,h/2,30,20,0,0,7);g.fill();
});
const marbleT=ctex(256,256,(g,w,h)=>{g.fillStyle='#f3f0ea';g.fillRect(0,0,w,h);for(let i=0;i<14;i++){g.strokeStyle=`rgba(150,140,130,${rnd(.15,.35)})`;g.lineWidth=rnd(.5,2);g.beginPath();let x=rnd(0,w),y=0;g.moveTo(x,y);while(y<h){x+=rnd(-20,20);y+=rnd(10,30);g.lineTo(x,y)}g.stroke()}});
const cityT=ctex(2048,640,(g,w,h)=>{
 const sk=g.createLinearGradient(0,0,0,h);sk.addColorStop(0,'#9cc8e6');sk.addColorStop(.55,'#e3eef4');sk.addColorStop(1,'#efe6d6');g.fillStyle=sk;g.fillRect(0,0,w,h);
 for(let i=0;i<9;i++){g.fillStyle='rgba(255,255,255,.55)';g.beginPath();g.ellipse(rnd(0,w),rnd(40,170),rnd(60,140),rnd(10,22),0,0,7);g.fill()}
 const hill=(base,amp,col)=>{g.fillStyle=col;g.beginPath();g.moveTo(0,h);for(let x=0;x<=w;x+=32)g.lineTo(x,base+Math.sin(x/260)*amp+Math.sin(x/97)*amp*.3);g.lineTo(w,h);g.fill()};
 hill(330,30,'#cdbfa5');
 const town=(y0,amp,sz,n,shade)=>{for(let i=0;i<n;i++){const x=rnd(0,w),bw=rnd(sz*.6,sz*1.4),bh=rnd(sz*.5,sz*1.3),gy=y0+Math.sin(x/260)*amp;
  const c=200+Math.floor(rnd(-25,30))-shade;g.fillStyle=`rgb(${c+18},${c+8},${c-14})`;g.fillRect(x,gy-bh,bw,bh+80);
  g.fillStyle='rgba(60,50,40,.35)';for(let k=0;k<3;k++)g.fillRect(x+rnd(3,bw-8),gy-bh+rnd(4,bh-6),4,5);
  g.fillStyle='rgba(0,0,0,.08)';g.fillRect(x+bw*.7,gy-bh,bw*.3,bh+80)}};
 town(360,30,26,520,30);hill(420,26,'#c4b394');town(440,24,34,420,10);hill(500,20,'#bba985');town(520,18,44,300,0);
 for(let i=0;i<40;i++){const x=rnd(0,w),y=rnd(380,600);g.fillStyle='#4f5a3a';g.beginPath();g.ellipse(x,y,5,18,0,0,7);g.fill()}
 for(let i=0;i<5;i++){const x=rnd(100,w-100),y=rnd(300,420);g.fillStyle='#555';g.fillRect(x,y-40,2,40);g.fillStyle='#111';g.fillRect(x+2,y-40,18,4);g.fillStyle='#fff';g.fillRect(x+2,y-36,18,4);g.fillStyle='#0a7a3c';g.fillRect(x+2,y-32,18,4);g.fillStyle='#c8102e';g.beginPath();g.moveTo(x+2,y-40);g.lineTo(x+9,y-34);g.lineTo(x+2,y-28);g.fill()}
});
const screenTex=kind=>ctex(256,160,(g,w,h)=>{
 g.fillStyle=kind==='doc'?'#f4f6f8':'#151a26';g.fillRect(0,0,w,h);
 if(kind==='code'){for(let i=0;i<14;i++){g.fillStyle=['#7aa2f7','#9ece6a','#e0af68','#bb9af7','#c0caf5'][i%5];g.fillRect(14+(i%4)*10,12+i*10,rnd(40,170),5)}}
 else if(kind==='chart'){g.fillStyle='#0f1f1a';g.fillRect(0,0,w,h);[40,62,55,88,104].forEach((v,i)=>{g.fillStyle='#3fbf7f';g.fillRect(24+i*34,h-20-v,22,v)});g.strokeStyle='#d0f0e0';g.lineWidth=3;g.beginPath();g.moveTo(30,110);g.lineTo(90,90);g.lineTo(150,70);g.lineTo(220,30);g.stroke()}
 else if(kind==='alerts'){g.fillStyle='#9fb0d8';g.font='bold 15px system-ui';g.fillText('CMON · AE | SA',12,22);for(let i=0;i<24;i++){g.fillStyle=['#3fbf7f','#3fbf7f','#e0af68','#3fbf7f','#e4573d','#5b8fd6'][(i*7+1)%6];g.fillRect(12+(i%8)*29,34+Math.floor(i/8)*38,24,30)}}
 else if(kind==='building'){g.fillStyle='#dfe6ee';g.fillRect(0,0,w,h);g.fillStyle='#8792a3';g.fillRect(60,40,140,100);g.fillStyle='#c6d0dc';for(let i=0;i<5;i++)for(let j=0;j<4;j++)g.fillRect(68+i*26,48+j*22,18,14)}
 else{g.fillStyle='#e4573d';g.fillRect(14,14,90,10);g.fillStyle='#c9ced6';for(let i=0;i<8;i++)g.fillRect(14,36+i*14,rnd(120,220),6)}
});
const signT=ctex(1024,256,(g,w,h)=>{g.clearRect(0,0,w,h);g.font='600 150px Georgia,"Times New Roman",serif';g.textAlign='center';g.textBaseline='middle';g.fillStyle='rgba(60,40,10,.35)';g.fillText('Emira Works',w/2+5,h/2+6);const gr=g.createLinearGradient(0,40,0,210);gr.addColorStop(0,'#e9c77b');gr.addColorStop(.5,'#b8873a');gr.addColorStop(1,'#d9b062');g.fillStyle=gr;g.fillText('Emira Works',w/2,h/2)});

/* ---------- materials ---------- */
const mWalnut=new T.MeshStandardMaterial({map:walnutT,roughness:.55});
const mBrass=M('#c9a45c',.32,.85),mBlack=M('#1c1c1e',.5,.2),mMetal=M('#2b2b2e',.4,.6);
const mBurg=M('#6e2333',.75),mBeige=M('#e7ddd0',.95),mPlaster=M('#efe7dc',.95),mGold=M('#d4af37',.3,.9);
const mGlass=new T.MeshStandardMaterial({color:'#d9edf7',roughness:.05,metalness:.1,transparent:true,opacity:.16,depthWrite:false,side:T.DoubleSide});
const mLeaf=new T.MeshStandardMaterial({color:'#6f8452',roughness:.9,flatShading:true});
const mLeafDark=new T.MeshStandardMaterial({color:'#4f6a3e',roughness:.9,flatShading:true});

/* ---------- lights: daylight through the back windows ---------- */
scene.add(new T.HemisphereLight('#fff4e6','#8f7a66',.55));
const sun=new T.DirectionalLight('#ffe9c8',.85);sun.position.set(-7,15,-14);sun.target.position.set(0,0,1);
sun.castShadow=true;sun.shadow.mapSize.set(1536,1536);const sc=sun.shadow.camera;sc.left=-15;sc.right=15;sc.top=13;sc.bottom=-13;sc.near=1;sc.far=45;sun.shadow.bias=-.0006;sun.shadow.normalBias=.02;
scene.add(sun,sun.target);

/* ---------- shell ---------- */
const floor=add(new T.PlaneGeometry(20,16),new T.MeshStandardMaterial({map:floorTex,color:'#e9dccb',roughness:.62}),0,0,0,scene);floor.rotation.x=-Math.PI/2;floor.castShadow=false;floor.userData.floor=1;
const ground=add(new T.PlaneGeometry(160,160),M('#d8ccb8',1),0,-.03,0,scene,false);ground.rotation.x=-Math.PI/2;
const city=add(new T.PlaneGeometry(90,28),new T.MeshBasicMaterial({map:cityT,fog:false}),0,3,-34,scene,false);
const city2=add(new T.PlaneGeometry(90,28),new T.MeshBasicMaterial({map:cityT,fog:false}),-36,3,0,scene,false);city2.rotation.y=Math.PI/2;
const H=3.2;
const fades=[];// walls that turn see-through when the camera is behind them
function wall(w,d,mat,x,z,nx,nz){const g=new T.Group();scene.add(g);const m=box(w,H,d,mat.clone(),x,H/2,z,g);m.material.transparent=true;fades.push({g,x,z,nx,nz,o:1});return g}
// back wall: stone section with the sign, glass windows, burgundy inside the CMON room
const back=wall(5.6,.25,new T.MeshStandardMaterial({map:wallStone,roughness:.85}),-7.2,-8.12,0,1);
const sign=add(new T.PlaneGeometry(3.4,.85),new T.MeshStandardMaterial({map:signT,transparent:true,roughness:.35,metalness:.6}),-7.2,2.05,-7.98,back,false);
box(1.6,.05,.06,mBrass,-7.6,2.72,-7.96,back);
const lightBar=box(1.5,.02,.03,new T.MeshBasicMaterial({color:'#fff3d0'}),-7.6,2.69,-7.93,back,false);
wall(7,.25,mBurg,6.5,-8.12,0,1);
const win=new T.Group();scene.add(win);
add(new T.PlaneGeometry(7.6,H),mGlass,-.8,H/2,-8.05,win,false);
for(let x=-4.4;x<=3.01;x+=1.48)box(.07,H,.09,mBlack,x,H/2,-8.03,win);
box(7.6,.08,.12,mBlack,-.8,H-.04,-8.03,win);box(7.6,.1,.14,mBlack,-.8,.05,-8.03,win);box(7.6,.04,.1,mBlack,-.8,2.45,-8.03,win);
fades.push({g:win,x:-.8,z:-8.05,nx:0,nz:1,o:1});
// side and front walls
const left=wall(.25,16,mPlaster,-10.12,0,1,0);
const lwin=new T.Group();scene.add(lwin);add(new T.PlaneGeometry(6,2.3),mGlass,-9.98,1.55,-3.4,lwin,false).rotation.y=Math.PI/2;
for(let z=-6.4;z<=-.39;z+=1.5)box(.09,2.3,.07,mBlack,-9.97,1.55,z,lwin);
fades.push({g:lwin,x:-9.98,z:-3.4,nx:1,nz:0,o:1});
left.children[0].geometry=new T.BoxGeometry(.25,H,16);// keep solid; the window strip sits on it
left.children[0].material.map=null;
wall(.25,16,mPlaster,10.12,0,-1,0);
wall(20.5,.25,mPlaster,0,8.12,0,-1);
// skirting
[[0,-7.98,20,.02],[0,7.98,20,.02]].forEach(([x,z,w,d])=>box(w,.1,d+.02,M('#cbbba5',.8),x,.05,z,scene,false));
// glass CMON room: x 3..10, z -8..-2.5, door at x 3.2..4.8
const glassRoom=new T.Group();scene.add(glassRoom);
const gpane=(w,x,z,ry)=>{const p=add(new T.PlaneGeometry(w,H),mGlass,x,H/2,z,glassRoom,false);p.rotation.y=ry||0};
gpane(5.2,7.4,-2.5);gpane(5.5,3,-5.25,Math.PI/2);
[4.8,6.5,8.2,10].forEach(x=>box(.05,H,.05,mBlack,x,H/2,-2.5,glassRoom));
[-8,-6.5,-5,-3.5,-2.5].forEach(z=>box(.05,H,.05,mBlack,3,H/2,z,glassRoom));
box(.05,H,.05,mBlack,3.2,H/2,-2.5,glassRoom);
box(7,.06,.06,mBlack,6.5,H-.03,-2.5,glassRoom);box(.06,.06,5.5,mBlack,3,H-.03,-5.25,glassRoom);
box(1.6,.06,.06,mBlack,4,2.3,-2.5,glassRoom);// door head
box(.04,.5,.04,mBrass,4.7,1.1,-2.45,glassRoom);// door handle
const doorSign=add(new T.PlaneGeometry(1.1,.28),new T.MeshBasicMaterial({map:ctex(256,64,(g,w,h)=>{g.fillStyle='#1c1c1e';g.fillRect(0,0,w,h);g.fillStyle='#e9c77b';g.font='600 34px system-ui';g.textAlign='center';g.textBaseline='middle';g.fillText('CMON Lab',w/2,h/2+2)}),transparent:true}),6.9,2.65,-2.46,glassRoom,false);

/* ---------- furniture ---------- */
const obstacles=[];// {b:[x0,z0,x1,z1]} boxes or {c:[x,z,r]} circles, used for walking
const ob=(x,z,w,d)=>obstacles.push({b:[x-w/2,z-d/2,x+w/2,z+d/2]});
const oc=(x,z,r)=>obstacles.push({c:[x,z,r]});
// glass room walls (with a door gap)
ob(7.4,-2.5,5.2,.1);ob(3,-5.25,.1,5.5);

function plant(x,z,s,leaf){const g=grp(x,z,0);g.scale.setScalar(s);cyl(.22,.17,.42,mGold,0,.21,0,g);cyl(.2,.2,.02,M('#3b2b20'),0,.42,0,g);
 for(let i=0;i<7;i++){const l=add(new T.IcosahedronGeometry(rnd(.14,.2),0),leaf||mLeafDark,Math.cos(i)*.12,.62+i*.07,Math.sin(i*2)*.12,g);l.scale.y=1.4}
 oc(x,z,.25*s);return g}
function olive(x,z){const g=grp(x,z,0);cyl(.55,.48,.6,M('#d9ccb6',.9),0,.3,0,g);cyl(.5,.5,.02,M('#3b2b20'),0,.6,0,g);
 const tr=M('#6b5a46',.9);const t=cyl(.07,.1,1.6,tr,0,1.4,0,g,8);t.rotation.z=.08;
 [[.5,2.2,.2,.5],[-.4,2.0,-.2,-.6],[.1,2.5,-.3,.2]].forEach(([bx,by,bz,rz])=>{const b=cyl(.035,.05,.9,tr,bx*.5,by-.3,bz*.5,g,6);b.rotation.z=rz});
 for(let i=0;i<26;i++){const a=i*2.4,r=rnd(.2,.95);const l=add(new T.IcosahedronGeometry(rnd(.2,.34),0),i%3?mLeaf:mLeafDark,Math.cos(a)*r,rnd(1.9,3),Math.sin(a)*r,g);l.scale.y=.7}
 oc(x,z,.58)}
function laptop(x,y,z,ry,p,tex){const g=new T.Group();g.position.set(x,y,z);g.rotation.y=ry;p.add(g);box(.34,.018,.24,M('#a7abb2',.35,.7),0,.009,0,g);
 const lid=new T.Group();lid.position.set(0,.018,-.12);lid.rotation.x=-.28;g.add(lid);box(.34,.23,.012,M('#a7abb2',.35,.7),0,.115,0,lid);
 if(tex){const s=add(new T.PlaneGeometry(.31,.2),new T.MeshBasicMaterial({map:tex}),0,.115,.007,lid,false)}return g}
function monitor(x,y,z,ry,p,kind){const g=new T.Group();g.position.set(x,y,z);g.rotation.y=ry;p.add(g);box(.2,.012,.14,mMetal,0,.006,0,g);box(.04,.26,.03,mMetal,0,.14,-.03,g);
 box(.58,.35,.03,mBlack,0,.42,0,g);add(new T.PlaneGeometry(.55,.32),new T.MeshBasicMaterial({map:screenTex(kind)}),0,.42,.016,g,false);return g}
function deskChair(x,z,ry,col){const g=grp(x,z,ry);const c=M(col||'#1f1f22',.7);
 cyl(.26,.26,.03,mMetal,0,.07,0,g,5);cyl(.025,.025,.38,mMetal,0,.27,0,g,8);box(.48,.08,.46,c,0,.47,0,g);
 const bk=box(.46,.58,.06,c,0,.83,-.24,g);bk.rotation.x=-.12;box(.04,.22,.3,c,-.25,.6,-.02,g);box(.04,.22,.3,c,.25,.6,-.02,g);
 oc(x,z,.3);return g}
function lounge(x,z,ry){const g=grp(x,z,ry);const c=M('#e9e2d6',.95);
 [[-.2,-.2],[.2,-.2],[-.2,.2],[.2,.2]].forEach(([a,b])=>cyl(.018,.014,.44,M('#7a5236',.6),a,.22,b,g,6));
 box(.52,.1,.5,c,0,.47,0,g);const bk=add(new T.CylinderGeometry(.3,.3,.5,16,1,true,Math.PI*.6,Math.PI*.8),c,0,.76,.04,g);bk.material.side=T.DoubleSide;
 oc(x,z,.3);return g}
function walnutDesk(x,z,w,d,ry){const g=grp(x,z,ry);box(w,.05,d,mWalnut,0,.74,0,g);
 [-1,1].forEach(s=>{box(.05,.72,d-.08,mMetal,s*(w/2-.08),.36,0,g);});box(w-.2,.3,.03,mWalnut,0,.56,-d/2+.06,g);
 ob(x,z,ry?d:w,ry?w:d);return g}

// reception
const rec=grp(-7,-5.6,0);
box(4.2,1.04,.6,[mWalnut,mWalnut,mWalnut,mWalnut,new T.MeshStandardMaterial({map:slatT,roughness:.6}),mWalnut],0,.52,0,rec);
box(4.4,.06,.78,new T.MeshStandardMaterial({map:marbleT,roughness:.25}),0,1.07,.04,rec);
box(4,.04,.55,mWalnut,0,.74,-.5,rec);
box(.06,.06,.6,mBrass,-2.1,.06,0,rec);
monitor(-.35,.76,-.48,Math.PI,rec,'doc');
const vase=cyl(.08,.06,.2,mGold,1.5,1.2,.05,rec,14);
for(let i=0;i<9;i++)sph(rnd(.06,.09),M('#8c1d32',.8),1.5+Math.cos(i*1.7)*.09,1.38+rnd(0,.1),.05+Math.sin(i*1.7)*.09,rec,8,6);
const phone=box(.2,.07,.16,mBlack,-1.4,1.13,.05,rec);
ob(-7,-5.6,4.4,.8);
deskChair(-7,-6.4,0,'#2a2a2e');
olive(-3.9,-6.7);
plant(-9.3,-1.6,1.3);plant(2.4,-7.4,1);plant(9.3,6.9,1.2);plant(-9.3,7,1.1);

// meeting table on a rug
const MT={x:-1,z:-2.2,r:.95};
const rug=add(new T.PlaneGeometry(5.6,4.2),new T.MeshStandardMaterial({map:rugT,roughness:1}),MT.x,.006,MT.z,scene,false);rug.rotation.x=-Math.PI/2;rug.receiveShadow=true;
cyl(MT.r,MT.r,.05,new T.MeshStandardMaterial({map:marbleT,roughness:.2}),MT.x,.745,MT.z,scene,40);
cyl(.07,.1,.7,mBlack,MT.x,.37,MT.z,scene,12);cyl(.45,.5,.04,mBlack,MT.x,.02,MT.z,scene,24);
oc(MT.x,MT.z,MT.r);
const seats={};
for(let k=0;k<6;k++){const a=(30+60*k)*Math.PI/180,x=MT.x+1.38*Math.cos(a),z=MT.z+1.38*Math.sin(a),ry=Math.atan2(MT.x-x,MT.z-z);
 lounge(x,z,ry);seats['meet'+k]={x,z,ry,h:.47,meet:1}}
// things on the meeting table
laptop(MT.x+.45*Math.cos(Math.PI*1.5),.77,MT.z+.45*Math.sin(Math.PI*1.5),0,scene,screenTex('doc'));
box(.22,.02,.3,M('#f6f2ea'),MT.x+.5*Math.cos(Math.PI*7/6),.78,MT.z+.5*Math.sin(Math.PI*7/6),scene);
cyl(.04,.035,.09,M('#fff',.4),MT.x+.4,.81,MT.z-.25,scene,12);cyl(.035,.035,.12,mGlass,MT.x-.3,.83,MT.z+.1,scene,12);

// glass CMON room furniture
const lab=grp(6.8,-5.2,0);
box(5.6,.05,1.3,mWalnut,0,.74,0,lab);[-2.7,0,2.7].forEach(x=>box(.05,.72,1.2,mMetal,x,.36,0,lab));box(5.5,.2,.03,mMetal,0,.6,0,lab);
ob(6.8,-5.2,5.6,1.3);
const labSeats=[[5.4,-6.12,0,'chart'],[8.2,-6.12,0,'code'],[5.4,-4.28,Math.PI,'alerts'],[8.2,-4.28,Math.PI,'building']];
labSeats.forEach(([x,z,ry,kind],i)=>{deskChair(x,z,ry,'#25252a');seats['lab'+i]={x,z,ry,h:.47};const f=ry?-1:1;monitor(x-6.8,.765,(z+5.2)+f*.5,ry,lab,kind)});
// shelf on the burgundy wall
const sh=grp(6.6,-7.78,0);box(3,2,.32,mWalnut,0,1,0,sh);box(2.9,1.9,.3,M('#3a141c'),0,1,.02,sh);
[.45,.95,1.45].forEach(y=>box(2.9,.04,.3,mWalnut,0,y,.03,sh));
for(let i=0;i<22;i++){const sx=-1.35+i*.125,row=[.47,.97,1.47][i%3];box(.08,rnd(.22,.34),.22,M(['#e9e2d6','#7a2234','#c9a45c','#2c2c34','#f3efe7'][i%5]),sx,row+.14,.05,sh)}
ob(6.6,-7.78,3,.4);
const pend=grp(6.8,-5.2,0);[-2,2].forEach(x=>box(.01,.6,.01,mBrass,x,2.9,0,pend,false));box(4.6,.05,.08,mBrass,0,2.58,0,pend,false);box(4.5,.012,.05,new T.MeshBasicMaterial({color:'#fff6dc'}),0,2.55,0,pend,false);

// Abd's analyst desk and Emi's director desk
walnutDesk(4.6,2.6,1.8,.8,0);
const abdDesk=grp(4.6,2.6,0);
laptop(-.1,.765,-.05,Math.PI,abdDesk,screenTex('doc'));
[0,1,2].forEach(i=>box(.24,.04,.32,M(['#6e2333','#e9e2d6','#2c2c34'][i]),.62,.785+i*.04,.12,abdDesk));
cyl(.045,.04,.11,mBurg,-.6,.82,.2,abdDesk,12);for(let i=0;i<3;i++)cyl(.006,.006,.15,mBlack,-.6+i*.012-.012,.9,.2,abdDesk,5);
plant(4.6+.78,2.6-.25,.45);obstacles.pop();
deskChair(4.6,1.86,0,'#1f1f22');seats.abd={x:4.6,z:1.86,ry:0,h:.47};
// brass floor lamp
const fl=grp(6.1,1.7,0);cyl(.16,.18,.03,mBrass,0,.015,0,fl);cyl(.012,.012,1.5,mBrass,0,.76,0,fl,6);const shade=add(new T.SphereGeometry(.22,18,10,0,Math.PI*2,0,Math.PI/2),mBrass,0,1.5,0,fl);shade.material=M('#c9a45c',.3,.85);
add(new T.CircleGeometry(.2,18),new T.MeshBasicMaterial({color:'#fff4d6',side:T.DoubleSide}),0,1.5,0,fl,false).rotation.x=Math.PI/2;
oc(6.1,1.7,.2);
walnutDesk(-4.2,4.25,1.9,.85,0);
const emiDesk=grp(-4.2,4.25,0);
laptop(.05,.765,-.05,Math.PI,emiDesk,screenTex('chart'));
box(.32,.03,.4,M('#6e2333',.6),-.55,.78,.05,emiDesk);
cyl(.05,.045,.12,mGold,.55,.82,.15,emiDesk,14);for(let i=0;i<2;i++)cyl(.007,.007,.16,M('#6e2333'),.55+i*.02,.9,.15,emiDesk,5);
cyl(.07,.06,.18,mGold,-.8,.85,-.25,emiDesk,14);for(let i=0;i<10;i++)sph(rnd(.05,.08),M('#8c1d32',.8),-.8+Math.cos(i*1.9)*.1,1.0+rnd(0,.1),-.25+Math.sin(i*1.9)*.1,emiDesk,8,6);
cyl(.045,.04,.1,M('#f6f2ea',.4),.25,.81,.25,emiDesk,12);
deskChair(-4.2,3.5,0,'#5e1c2a');
lounge(-8.4,5.4,Math.PI*.75);lounge(-8.4,3.8,Math.PI*.25);cyl(.3,.3,.04,new T.MeshStandardMaterial({map:marbleT,roughness:.25}),-9,4.6,0,scene,24).position.y=.5;cyl(.03,.03,.5,mBrass,-9,.25,4.6,scene,8);oc(-9,4.6,.3);

/* ---------- people ---------- */
const skin={a:'#e8bfa1',b:'#d9a988',c:'#c48c68',d:'#a8704e'};
const LOOK={
 emi:{skin:'#ebbda6',top:'#141416',pants:'#141416',hair:'long',part:1,hc:'#18100c',fem:1,tilt:-.62,pendant:1,lashes:1,arch:1,soft:1,browH:.0062,brow:'#15100d',eyes:'#24150d',lips:'#b55a62',lips2:'#c2676c',blush:'#e58f8a'},
 'travel-analyst':{skin:'#cfa186',top:'#3b3e3a',pants:'#151517',hair:'short',hc:'#141010',volume:1,tilt:-.62,beard:'#1d1612',grey:'#4a423c',browH:.0068,lips:'#94584e',lips2:'#a3665a',brow:'#120d0a',eyes:'#4a2e1c',mouth:'#7c3d36'},
 'executive-secretary':{skin:skin.a,top:'#ece4d6',inner:'#7a2234',pants:'#2a2a2e',hair:'bun',hc:'#2a1a12',fem:1},
 'market-analyst':{skin:skin.a,top:'#7a2234',pants:'#1f1f22',hair:'long',hc:'#3a2418',fem:1},
 'commercial-analyst':{skin:skin.c,top:'#1f2a44',inner:'#f2f2f4',pants:'#1f2a44',hair:'short',hc:'#151110',beard:'#1b1512',glasses:1},
 'demand-validation-analyst':{skin:skin.b,top:'#e8e8ee',pants:'#2b2f3a',hair:'short',hc:'#1a1412',beard:'#1d1613'},
 'requirements-analyst':{skin:skin.a,top:'#2b2b30',pants:'#2b2b30',hijab:'#d8c9b8'},
 'ai-architect':{skin:skin.c,top:'#6b2232',pants:'#22252b',hair:'short',hc:'#141110',glasses:1},
 'developer':{skin:skin.d,top:'#1d1d21',pants:'#2a2d33',hair:'curly',hc:'#120d0b',phones:1},
 'qa-tester':{skin:skin.b,top:'#f4f1ea',pants:'#2d3340',hair:'long',hc:'#20140e',fem:1}
};
// drawn faces: eyes with whites and irises, lids, brows, nose and lips
function features(head,L,z){
 const white=M('#f3eee8',.4),iris=M(L.eyes||'#3b2417',.3),lid=M('#1b120d',.6),bm=M(L.brow||L.hc||'#1d1410',.9);
 [-1,1].forEach(s=>{
  const w=sph(.018,white,s*.038,.012,z-.006,head,16,12);w.scale.set(1.35,.8,.5);
  sph(.0105,iris,s*.037,.011,z+.0002,head,14,10);
  sph(.0045,M('#050505',.3),s*.037,.011,z+.006,head,8,6);
  sph(.0018,M('#ffffff',.2),s*.034+.002,.015,z+.0085,head,6,4);
  const l=box(.04,L.lashes?.007:.005,.008,lid,s*.038,.024,z-.001,head,false);l.rotation.z=s*(L.lashes?-.16:-.08);
  if(L.lashes){const wg=box(.012,.004,.006,lid,s*.06,.028,z-.008,head,false);wg.rotation.z=s*.5}
  // eyebrow: a soft arc (arched for Emi, fuller and straighter for Abd)
  const R=L.soft?.036:L.arch?.03:.046,arc=L.soft?Math.PI*.46:L.arch?Math.PI*.6:Math.PI*.36,tube=L.browH||.0045;
  const br=add(new T.TorusGeometry(R,tube,6,16,arc),bm,s*.04,.053-R,z+.001,head,false);br.rotation.z=Math.PI/2-arc/2+s*(L.arch?-.12:.03);br.scale.set(1,.8,.6);
 });
 const sk=M(L.skin,.65);
 if(L.blush)[-1,1].forEach(s=>{const b=sph(.02,new T.MeshStandardMaterial({color:L.blush,roughness:.8,transparent:true,opacity:.35,depthWrite:false}),s*.052,-.022,z-.012,head,12,8);b.scale.set(1.2,.8,.4)});
 const n=sph(.011,sk,0,-.01,z+.008,head,12,10);n.scale.set(.8,1.9,.8);
 const nt=sph(.011,M(L.skin,.6),0,-.028,z+.009,head,12,8);nt.scale.set(1.3,.8,.8);
 [-1,1].forEach(s=>{const nn=sph(.006,M('#000',.9,0,{transparent:true,opacity:.18}),s*.008,-.032,z+.007,head,6,4)});
}
function smile(head,L,z){
 if(L.lips){const up=sph(.017,M(L.lips,.5),0,-.05,z-.002,head,14,8);up.scale.set(1.05,.3,.45);const lo=sph(.017,M(L.lips2||L.lips,.5),0,-.057,z-.003,head,14,8);lo.scale.set(.95,.36,.45);return}
 const m=add(new T.TorusGeometry(.019,.004,6,14,Math.PI*.9),M(L.mouth||'#8a4640',.6),0,-.046,z,head,false);m.rotation.z=Math.PI+Math.PI*.05;
}
function rig(L){
 const g=new T.Group(),sk=M(L.skin,.65),top=M(L.top,.9),pants=M(L.pants,.85),shoe=M('#121214',.45);
 const hips=new T.Group();hips.position.y=.9;g.add(hips);
 const narrow=L.fem||L.hijab?.9:1,V=(a,b)=>new T.Vector2(a,b);
 const pel=sph(.16,pants,0,.02,0,hips,20,14);pel.scale.set(narrow,.62,.72);
 // torso turned from a body profile: hips, waist, chest, sloping shoulders, neck
 const prof=[V(.001,-.04),V(.15,-.03),V(.165,.06),V(.152,.17),V(.168,.3),V(.19,.41),V(.198,.48),V(.18,.54),V(.12,.59),V(.055,.62),V(.001,.625)];
 const torso=add(new T.LatheGeometry(prof,28),top,0,0,0,hips);torso.scale.set(narrow,1,.66);
 [-1,1].forEach(s=>{const d=sph(.068,top,s*.2*narrow,.5,0,hips,14,10);d.scale.set(1,.9,.95)});
 if(L.inner){const v=box(.12,.3,.02,M(L.inner,.9),0,.42,.145,hips);}
 const head=new T.Group();head.position.y=.74;hips.add(head);
 cyl(.045,.05,.13,sk,0,-.095,0,head,14);
 const hcM=L.hc?M(L.hc,.85):null;
 if(L.hijab){
  // hijab: a smooth hood, with the face coming through it as an oval
  const hm=new T.MeshStandardMaterial({color:L.hijab,roughness:.95});
  const hood=sph(.128,hm,0,.008,-.012,head,32,24);hood.scale.set(.98,1.12,1.04);
  const fc=sph(.1,sk,0,-.008,.062,head,32,24);fc.scale.set(.8,1.04,.8);
  features(head,L,.13);smile(head,L,.134);
  const dm=new T.MeshStandardMaterial({color:L.hijab,roughness:.95,side:T.DoubleSide});
  const dp=[V(.105,-.07),V(.11,-.13),V(.14,-.2),V(.175,-.26),V(.19,-.31),V(.192,-.34)];
  const drape=add(new T.LatheGeometry(dp,30),dm,0,0,-.008,head);drape.scale.set(1,1,.8);
  const wrap=add(new T.TorusGeometry(.105,.024,10,24,Math.PI*1.15),hm,0,-.17,.03,head);wrap.rotation.x=Math.PI/2+.55;wrap.rotation.z=Math.PI*1.07;
 }else{
  const f=sph(.112,sk,0,0,0,head,28,20);f.scale.set(.92,1.1,1);
  const jaw=sph(.085,sk,0,-.052,L.fem?.004:.014,head,24,16);jaw.scale.set(L.fem?.93:.96,L.fem?.86:.9,L.fem?.98:1);
  [-1,1].forEach(s=>{const e=sph(.022,sk,s*.104,0,0,head,10,8);e.scale.set(.6,1.2,1)});
  features(head,L,.1);
  if(L.beard){const bm=M(L.beard,1);
   const b=add(new T.SphereGeometry(.118,28,14,-.25,Math.PI+.5,Math.PI*.585,Math.PI*.39),bm,0,0,0,head);b.scale.set(.93,1.1,1.02);
   const ch=sph(.06,bm,0,-.085,.05,head,16,10);ch.scale.set(1.1,.85,1);
   const mu=add(new T.TorusGeometry(.026,.008,8,16,Math.PI),bm,0,-.04,.108,head,false);mu.scale.set(1,.55,1);
   if(L.grey){const gc=sph(.026,M(L.grey,1),0,-.098,.088,head,12,8);gc.scale.set(1.2,.7,.55)}
   smile(head,L,.124)}
  else smile(head,L,.104);
 }
 if(L.hair){const cap=add(new T.SphereGeometry(L.volume?.117:.121,24,14,0,Math.PI*2,0,Math.PI*.5),hcM,0,.02,-.008,head);cap.scale.set(.96,1.02,1.05);cap.rotation.x=L.tilt||-.32;
  if(L.volume){const v=sph(.09,hcM,0,.088,-.004,head,18,10);v.scale.set(.98,.42,1.08);
   [-1,1].forEach(s=>{const sb=sph(.03,hcM,s*.098,.0,.012,head,10,8);sb.scale.set(.35,1.3,.8)});}
  if(L.hair==='bun')sph(.06,hcM,0,.1,-.1,head,10,8);
  if(L.part){// middle parting, with hair framing both sides of the face
   [-1,1].forEach(s=>{const fr=sph(.05,hcM,s*.088,-.03,.03,head,14,10);fr.scale.set(.42,2.1,.9)});}
  if(L.hair==='long'){const lh=add(new T.CylinderGeometry(.112,.15,.36,20,1,true,Math.PI*.38,Math.PI*1.24),hcM,0,-.1,-.016,head);lh.material.side=T.DoubleSide}
  if(L.hair==='curly')for(let i=0;i<10;i++){const a=i/10*Math.PI*2;sph(.05,hcM,Math.cos(a)*.1,.06+Math.abs(Math.sin(a))*.03,Math.sin(a)*.08-.02,head,8,6)}}
 if(L.glasses){const gm=M('#1a1a1a',.4,.3);[-1,1].forEach(s=>add(new T.TorusGeometry(.024,.004,6,16),gm,s*.041,.012,.115,head,false));box(.02,.004,.004,gm,0,.016,.116,head,false)}
 if(L.phones){const pm=M('#2a2a2e',.5);const band=add(new T.TorusGeometry(.13,.012,6,18,Math.PI),pm,0,.02,0,head);band.rotation.y=0;[-1,1].forEach(s=>{const c=cyl(.04,.04,.03,pm,s*.12,0,0,head,12);c.rotation.z=Math.PI/2})}
 if(L.pendant){sph(.016,M('#d0123f',.3,.2,{emissive:'#55000f'}),0,.43,.155,hips,10,8);add(new T.TorusGeometry(.05,.003,4,18,Math.PI),mGold,0,.48,.13,hips,false).rotation.z=Math.PI}
 const arms=[-1,1].map(s=>{const a=new T.Group();a.position.set(s*.215*narrow,.5,0);hips.add(a);
  cyl(.054,.044,.29,top,0,-.145,0,a,14);const el=new T.Group();el.position.y=-.29;a.add(el);sph(.044,top,0,0,0,el,12,8);
  cyl(.043,.033,.25,top,0,-.125,0,el,14);const cuff=cyl(.03,.03,.03,sk,0,-.255,0,el,12);
  const hand=sph(.04,sk,0,-.3,.004,el,14,10);hand.scale.set(.72,1.25,.46);const th=sph(.016,sk,-s*.026,-.285,.018,el,8,6);th.scale.set(1,1.6,1);return{a,el,s}});
 const legs=[-1,1].map(s=>{const t=new T.Group();t.position.set(s*.085*narrow,0,0);hips.add(t);
  cyl(.08,.06,.44,pants,0,-.22,0,t,14);const k=new T.Group();k.position.y=-.44;t.add(k);sph(.058,pants,0,0,0,k,12,8);
  cyl(.057,.042,.4,pants,0,-.2,0,k,14);const sh=sph(.055,shoe,0,-.43,.05,k,16,10);sh.scale.set(.82,.55,2.1);box(.09,.015,.22,M('#0a0a0b',.6),0,-.455,.05,k);return{t,k,s}});
 const hit=add(new T.CylinderGeometry(.42,.42,1.8,10),new T.MeshBasicMaterial({visible:false}),0,.9,0,g,false);hit.castShadow=false;
 g.traverse(o=>{if(o.isMesh&&o!==hit){o.castShadow=true;o.receiveShadow=false}});
 scene.add(g);return {g,hips,head,arms,legs,hit};
}
const chars={};
function makeChar(id,seat){
 const r=rig(LOOK[id]);r.hit.userData.pid=id;
 const c={id,r,x:0,z:0,ry:0,sit:0,walk:0,ph:Math.random()*6,path:[],seat:null,mode:'idle',typing:false,t0:Math.random()*10};
 chars[id]=c;if(seat)sitAt(c,seat,true);return c;
}
const occ={};// seat -> person id
function sitAt(c,key,instant){const s=seats[key];c.seat=key;occ[key]=c.id;c.x=s.x;c.z=s.z;c.ry=s.ry;c.sit=1;c.mode='seated';c.typing=!s.meet}
function standSpot(key){const s=seats[key];return {x:s.x-Math.sin(s.ry)*.72,z:s.z-Math.cos(s.ry)*.72}}

/* ---------- walking grid and A* ---------- */
const CS=.2,NX=100,NZ=80,R=.3,X0=-10,Z0=-8;
const grid=new Uint8Array(NX*NZ);
for(let j=0;j<NZ;j++)for(let i=0;i<NX;i++){
 const x=X0+(i+.5)*CS,z=Z0+(j+.5)*CS;let b=x<X0+R||x>-X0-R||z<Z0+R||z>-Z0-R;
 if(!b)for(const o of obstacles){if(o.b){if(x>o.b[0]-R&&x<o.b[2]+R&&z>o.b[1]-R&&z<o.b[3]+R){b=true;break}}else{const dx=x-o.c[0],dz=z-o.c[1],rr=o.c[2]+R;if(dx*dx+dz*dz<rr*rr){b=true;break}}}
 grid[j*NX+i]=b?1:0;
}
const cell=(x,z)=>[Math.max(0,Math.min(NX-1,Math.floor((x-X0)/CS))),Math.max(0,Math.min(NZ-1,Math.floor((z-Z0)/CS)))];
const free=(i,j)=>i>=0&&j>=0&&i<NX&&j<NZ&&!grid[j*NX+i];
const cx=i=>X0+(i+.5)*CS,cz=j=>Z0+(j+.5)*CS;
function nearestFree(i,j){if(free(i,j))return[i,j];for(let r=1;r<40;r++){let best=null,bd=1e9;for(let dj=-r;dj<=r;dj++)for(let di=-r;di<=r;di++){if(Math.max(Math.abs(di),Math.abs(dj))!==r)continue;if(free(i+di,j+dj)){const d=di*di+dj*dj;if(d<bd){bd=d;best=[i+di,j+dj]}}}if(best)return best}return null}
function los(ax,az,bx,bz){const d=Math.hypot(bx-ax,bz-az),n=Math.ceil(d/(CS*.4));for(let k=1;k<n;k++){const[i,j]=cell(ax+(bx-ax)*k/n,az+(bz-az)*k/n);if(!free(i,j))return false}return true}
function findPath(sx,sz,tx,tz){
 const s=nearestFree(...cell(sx,sz)),t=nearestFree(...cell(tx,tz));if(!s||!t)return null;
 const N=NX*NZ,gS=new Float32Array(N).fill(1e9),from=new Int32Array(N).fill(-1),closed=new Uint8Array(N);
 const si=s[1]*NX+s[0],ti=t[1]*NX+t[0];gS[si]=0;
 const heap=[[0,si]];const push=(f,n)=>{heap.push([f,n]);let k=heap.length-1;while(k){const p=(k-1)>>1;if(heap[p][0]<=heap[k][0])break;[heap[p],heap[k]]=[heap[k],heap[p]];k=p}};
 const pop=()=>{const top=heap[0],last=heap.pop();if(heap.length){heap[0]=last;let k=0;for(;;){const l=2*k+1,r=l+1;let m=k;if(l<heap.length&&heap[l][0]<heap[m][0])m=l;if(r<heap.length&&heap[r][0]<heap[m][0])m=r;if(m===k)break;[heap[m],heap[k]]=[heap[k],heap[m]];k=m}}return top};
 const hh=(i,j)=>{const dx=Math.abs(i-t[0]),dy=Math.abs(j-t[1]);return Math.max(dx,dy)+.414*Math.min(dx,dy)};
 let found=false;
 while(heap.length){const[,n]=pop();if(closed[n])continue;closed[n]=1;if(n===ti){found=true;break}const i=n%NX,j=(n/NX)|0;
  for(let dj=-1;dj<=1;dj++)for(let di=-1;di<=1;di++){if(!di&&!dj)continue;const ni=i+di,nj=j+dj;if(!free(ni,nj))continue;if(di&&dj&&(!free(i+di,j)||!free(i,j+dj)))continue;
   const m=nj*NX+ni,c=gS[n]+(di&&dj?1.414:1);if(c<gS[m]){gS[m]=c;from[m]=n;push(c+hh(ni,nj),m)}}}
 if(!found)return null;
 const pts=[];for(let n=ti;n!==-1;n=from[n])pts.push({x:cx(n%NX),z:cz((n/NX)|0)});pts.reverse();
 const endFree=free(...cell(tx,tz));if(endFree)pts[pts.length-1]={x:tx,z:tz};
 // string-pull: keep only the corners we need
 const out=[];let a={x:sx,z:sz};let k=0;
 while(k<pts.length){let far=k;for(let m=pts.length-1;m>k;m--){if(los(a.x,a.z,pts[m].x,pts[m].z)){far=m;break}}out.push(pts[far]);a=pts[far];k=far+1}
 return out;
}

/* ---------- characters: Emi and the team ---------- */
const emi=makeChar('emi');emi.x=2;emi.z=5.4;emi.ry=Math.PI*.8;emi.mode='idle';emi.r.hit.userData.pid='emi';
seats.__rec={x:-7,z:-6.4,ry:0,h:.47};
makeChar('executive-secretary','__rec');
makeChar('travel-analyst','abd');
makeChar('market-analyst','meet3');makeChar('commercial-analyst','meet4');makeChar('demand-validation-analyst','meet5');
['requirements-analyst','ai-architect','developer','qa-tester'].forEach((id,i)=>makeChar(id,'lab'+i));
chars['market-analyst'].typing=true;
const abd=chars['travel-analyst'];abd.home='abd';

/* ---------- labels and speech ---------- */
const labelBox=$('labels');
const labels={};
Object.values(chars).forEach(c=>{
 const p=c.id==='emi'?EW.EMI:EW.P[c.id];const d=document.createElement('div');d.className='lab'+(c.id==='emi'?' self':'')+(p.name?' named':'');
 d.innerHTML=c.id==='emi'?`<b>Emi</b>`:p.name?`<b>${EW.esc(p.name)}</b><span>${EW.esc(p.en)}</span>`:`<b>${EW.esc(p.en)}</b><span>${EW.esc(p.ar)}</span>`;
 const dot=document.createElement('i');d.appendChild(dot);labelBox.appendChild(d);labels[c.id]={d,dot};
});
function refreshDots(){Object.keys(labels).forEach(id=>{labels[id].dot.hidden=!EW.hasTask(id)})}
EW.onState=refreshDots;refreshDots();
const bubble=$('bubble');let bubbleFor=null,bubbleT=0;
function say(id,text,sec){bubbleFor=id;bubble.textContent=text;bubble.hidden=false;bubbleT=sec||2.6}

/* ---------- movement ---------- */
let pendingTalk=null;
function goTo(c,x,z,then){const p=findPath(c.x,c.z,x,z);c.then=then||null;if(!p||!p.length){c.path=[];c.mode=c.sit>.5?'seated':'idle';then&&then();return false}c.path=p;c.mode='walk';return true}
function standThen(c,fn){if(c.seat){const sp=standSpot(c.seat);occ[c.seat]=null;c.from={x:c.x,z:c.z,ry:c.ry};c.to=sp;c.seat=null;c.mode='standing';c.k=0;c.after=fn}else fn()}
function sitInto(c,key){const s=seats[key];occ[key]=c.id;c.from={x:c.x,z:c.z,ry:c.ry};c.to={x:s.x,z:s.z,ry:s.ry};c.mode='sitting';c.k=0;c.target=key;c.typing=!s.meet}
const lerpA=(a,b,t)=>{let d=((b-a+Math.PI)%(Math.PI*2)+Math.PI*2)%(Math.PI*2)-Math.PI;return a+d*t};
function update(c,dt){
 if(c.mode==='walk'){
  const tgt=c.path[0];if(!tgt){c.mode='idle';return}
  const dx=tgt.x-c.x,dz=tgt.z-c.z,d=Math.hypot(dx,dz),sp=c.id==='emi'?1.75:1.45,mv=sp*dt;
  if(d<=mv){c.x=tgt.x;c.z=tgt.z;c.path.shift();if(!c.path.length){c.mode='idle';const f=c.then;c.then=null;f&&f()}}
  else{c.x+=dx/d*mv;c.z+=dz/d*mv;c.ry=lerpA(c.ry,Math.atan2(dx,dz),1-Math.exp(-12*dt))}
  c.walk=Math.min(1,c.walk+dt*6);c.ph+=dt*sp*5.2;
 }else c.walk=Math.max(0,c.walk-dt*6);
 if(c.mode==='standing'||c.mode==='sitting'){
  c.k=Math.min(1,c.k+dt/.55);const e=c.k*c.k*(3-2*c.k);
  c.x=c.from.x+(c.to.x-c.from.x)*e;c.z=c.from.z+(c.to.z-c.from.z)*e;
  if(c.mode==='sitting'){c.ry=lerpA(c.from.ry,c.to.ry,Math.min(1,e*1.6));c.sit=e}else c.sit=1-e;
  if(c.k>=1){if(c.mode==='sitting'){c.mode='seated';c.seat=c.target;const f=c.afterSit;c.afterSit=null;f&&f()}else{c.mode='idle';const f=c.after;c.after=null;f&&f()}}
 }
 if(c.face!=null&&c.mode==='idle'){c.ry=lerpA(c.ry,c.face,1-Math.exp(-8*dt))}
 pose(c,dt);
}
function pose(c,dt){
 const r=c.r,s=c.sit,w=c.walk,ph=c.ph,t=(performance.now()/1000)+c.t0;
 r.g.position.set(c.x,w*Math.abs(Math.sin(ph))*.035,c.z);r.g.rotation.y=c.ry;
 r.hips.position.y=.9+(.5-.9)*s;
 r.legs.forEach(L=>{const sw=Math.sin(ph+(L.s>0?Math.PI:0));L.t.rotation.x=(sw*.55*w)*(1-s)+(-Math.PI/2)*s;L.k.rotation.x=(Math.max(0,-sw)*.9*w)*(1-s)+(Math.PI/2)*s});
 const talk=c.id!=='emi'&&(EW.menuFor()===c.id||bubbleFor===c.id);
 const typing=c.typing&&s>.9&&!talk;
 r.arms.forEach(A=>{const sw=Math.sin(ph+(A.s>0?0:Math.PI));
  const stand=-sw*.45*w, sitA=typing?-.62:-.45, sitE=typing?-1.05+Math.sin(t*11+A.s)*.06:-1.2;
  A.a.rotation.x=stand*(1-s)+sitA*s;A.a.rotation.z=A.s*(.06+.06*s);A.el.rotation.x=(-.12-.25*w)*(1-s)+sitE*s});
 let hy=Math.sin(t*.4)*.12*(1-w);if(talk){const a=Math.atan2(emi.x-c.x,emi.z-c.z)-c.ry,d=Math.atan2(Math.sin(a),Math.cos(a));hy=Math.max(-1.1,Math.min(1.1,d))}
 r.head.rotation.y+=(hy-r.head.rotation.y)*Math.min(1,dt*6);
 r.head.rotation.x+=((typing?.18:talk?-.06:0)-r.head.rotation.x)*Math.min(1,dt*6);
}

/* ---------- Emi meets someone ---------- */
function approach(id){endSelfie();
 const c=chars[id];if(!c)return;EW.hideMenu();
 const d=Math.hypot(c.x-emi.x,c.z-emi.z);
 const open=()=>{emi.face=Math.atan2(c.x-emi.x,c.z-emi.z);if(c.mode==='idle')c.face=Math.atan2(emi.x-c.x,emi.z-c.z);
  EW.showMenu(id,{meet:id==='travel-analyst'?(c.seat&&seats[c.seat].meet?'home':'meet'):null})};
 if(d<1.9){emi.path=[];emi.mode='idle';open();return}
 // a free spot about a metre from them, on Emi's side
 const ux=(emi.x-c.x)/d,uz=(emi.z-c.z)/d;
 let best=null;const base=c.mode==='seated'?c.ry:Math.atan2(ux,uz);
 for(const rr of [1.15,1.55,1.95]){for(let a=0;a<14&&!best;a++){const ang=base+(a%2?1:-1)*Math.ceil(a/2)*.3;const px=c.x+Math.sin(ang)*rr,pz=c.z+Math.cos(ang)*rr;const[i,j]=cell(px,pz);if(free(i,j))best={x:px,z:pz}}if(best)break}
 if(!best){const n=nearestFree(...cell(c.x,c.z));best={x:cx(n[0]),z:cz(n[1])}}
 emi.face=null;pendingTalk=id;
 if(!goTo(emi,best.x,best.z,()=>{if(pendingTalk===id){pendingTalk=null;open()}}))open();
}
function freeMeetSeat(near,exclude){let best=null,bd=1e9;for(let k=0;k<6;k++){const key='meet'+k;if(occ[key]||key===exclude)continue;const s=seats[key],d=Math.hypot(s.x-near.x,s.z-near.z);if(d<bd){bd=d;best=key}}return best}
EW.onMeet=(id,what)=>{
 const c=chars[id];if(!c)return;c.face=null;
 if(what==='meet'){
  const key=freeMeetSeat(c);if(!key){EW.toast('لا يوجد كرسي شاغر عند طاولة الاجتماعات');return}
  occ[key]=c.id;say(id,'حاضر، في الطريق!',2.4);
  standThen(c,()=>{const sp=standSpot(key);goTo(c,sp.x,sp.z,()=>{occ[key]=null;sitInto(c,key);c.afterSit=()=>{say(id,'أنا عند طاولة الاجتماعات',2.6);EW.snap()}})});
  EW.toast('Abd في طريقه إلى طاولة الاجتماعات','انضمّي إليه',()=>joinMeeting(key),7000);
 }else{
  say(id,'راجع إلى مكتبي',2);
  standThen(c,()=>{const sp=standSpot('abd');goTo(c,sp.x,sp.z,()=>{sitInto(c,'abd');c.afterSit=()=>EW.snap()})});
 }
 EW.snap();
};
function joinMeeting(key){const k2=freeMeetSeat(seats[key],key)||key;const sp=standSpot(k2);goTo(emi,sp.x,sp.z,()=>{emi.face=Math.atan2(MT.x-emi.x,MT.z-emi.z);EW.snap()})}

/* ---------- camera and touch ---------- */
const cam={yaw:-.32,pitch:.58,dist:7.2,tx:emi.x,ty:1,tz:emi.z};
const cur={yaw:cam.yaw,pitch:cam.pitch,dist:cam.dist};let selfie=false;
function placeCam(dt){const k=1-Math.exp(-6*dt),k2=1-Math.exp(-3.5*dt),mid=EW.menuFor()&&chars[EW.menuFor()];
 let gx=emi.x,gz=emi.z,gy=1,gyaw=cam.yaw,gp=cam.pitch,gd=cam.dist;
 if(selfie){gyaw=emi.ry;gp=.2;gd=2.3;gy=1.5}
 else if(mid){gx=emi.x*.4+mid.x*.6;gz=emi.z*.4+mid.z*.6;gy=1.2;gp=.34;gd=Math.min(cam.dist,3.6);gyaw=Math.atan2(emi.x-mid.x,emi.z-mid.z)+.45}
 cam.tx+=(gx-cam.tx)*k;cam.tz+=(gz-cam.tz)*k;cam.ty+=(gy-cam.ty)*k2;
 cur.yaw=lerpA(cur.yaw,gyaw,k2);cur.pitch+=(gp-cur.pitch)*k2;cur.dist+=(gd-cur.dist)*k2;
 const cp=Math.cos(cur.pitch);camera.position.set(cam.tx+Math.sin(cur.yaw)*cp*cur.dist,cam.ty+Math.sin(cur.pitch)*cur.dist,cam.tz+Math.cos(cur.yaw)*cp*cur.dist);camera.lookAt(cam.tx,cam.ty,cam.tz)}
function endSelfie(){if(selfie){selfie=false;cam.yaw=cur.yaw}}
const ptrs=new Map();let drag=null,pinch=0,downT=0,moved=false;
canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});if(ptrs.size===1){downT=performance.now();moved=false;drag={x:e.clientX,y:e.clientY,sx:e.clientX,sy:e.clientY}}else{moved=true;const[a,b]=[...ptrs.values()];pinch=Math.hypot(a.x-b.x,a.y-b.y)}});
canvas.addEventListener('pointermove',e=>{if(!ptrs.has(e.pointerId))return;ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
 if(ptrs.size===2){const[a,b]=[...ptrs.values()],d=Math.hypot(a.x-b.x,a.y-b.y);if(pinch){cam.dist=Math.max(4,Math.min(14,cam.dist*pinch/d))}pinch=d;return}
 if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.hypot(e.clientX-drag.sx,e.clientY-drag.sy)>9)moved=true;
 if(moved){if(selfie||EW.menuFor()){endSelfie();cam.pitch=cur.pitch;cam.yaw=cur.yaw}cam.yaw-=dx*.0065;cam.pitch=Math.max(.22,Math.min(1.18,cam.pitch+dy*.004));}drag.x=e.clientX;drag.y=e.clientY});
const endP=e=>{if(!ptrs.has(e.pointerId))return;ptrs.delete(e.pointerId);if(ptrs.size<2)pinch=0;if(!ptrs.size){if(!moved&&performance.now()-downT<500&&e.type==='pointerup')tap(e.clientX,e.clientY);drag=null}};
canvas.addEventListener('pointerup',endP);canvas.addEventListener('pointercancel',endP);
canvas.addEventListener('wheel',e=>{e.preventDefault();cam.dist=Math.max(4,Math.min(14,cam.dist*(1+e.deltaY*.001)))},{passive:false});
const ray=new T.Raycaster(),v2=new T.Vector2();
const hits=Object.values(chars).map(c=>c.r.hit);
const marker=add(new T.RingGeometry(.16,.24,28),new T.MeshBasicMaterial({color:'#e4573d',transparent:true,opacity:0,depthWrite:false}),0,.02,0,scene,false);marker.rotation.x=-Math.PI/2;let markT=0;
function tap(px,py){
 $('hint').classList.add('gone');
 const rc=canvas.getBoundingClientRect();v2.set((px-rc.left)/rc.width*2-1,-((py-rc.top)/rc.height)*2+1);ray.setFromCamera(v2,camera);
 const h=ray.intersectObjects(hits,false)[0];
 if(h){const id=h.object.userData.pid;if(id==='emi'){EW.hideMenu();emi.path=[];emi.mode='idle';selfie=!selfie;if(selfie){EW.toast('هذه أنتِ، Emi','ملفي',()=>EW.openSheet('emi'),5000)}else endSelfie();return}approach(id);return}
 const f=ray.intersectObject(floor,false)[0];if(!f)return;
 EW.hideMenu();endSelfie();pendingTalk=null;emi.face=null;
 const[i,j]=nearestFree(...cell(f.point.x,f.point.z))||[];if(i==null)return;
 const tx=free(...cell(f.point.x,f.point.z))?f.point.x:cx(i),tz=free(...cell(f.point.x,f.point.z))?f.point.z:cz(j);
 marker.position.set(tx,.02,tz);markT=1;goTo(emi,tx,tz,()=>EW.snap());
}

/* ---------- render loop ---------- */
const tmp=new T.Vector3();
function project(c,yOff){tmp.set(c.x,(c.r.hips.position.y)+.74+yOff,c.z);tmp.project(camera);return{x:(tmp.x+1)/2*innerWidth,y:(1-tmp.y)/2*innerHeight,vis:tmp.z<1}}
function resize(){const w=innerWidth,h=innerHeight;renderer.setSize(w,h,false);camera.aspect=w/h;camera.fov=w<h?58:46;camera.updateProjectionMatrix()}
addEventListener('resize',resize);resize();
let last=performance.now();
function frame(now){
 const dt=Math.min(.05,(now-last)/1000);last=now;
 Object.values(chars).forEach(c=>update(c,dt));
 if(!EW.debug.freeze)placeCam(dt);
 fades.forEach(f=>{const s=(camera.position.x-f.x)*f.nx+(camera.position.z-f.z)*f.nz,tg=s<0?.08:1;if(Math.abs(f.o-tg)>.01){f.o+=(tg-f.o)*Math.min(1,dt*8);f.g.traverse(o=>{if(o.isMesh&&o.material!==mGlass){o.material.transparent=true;o.material.opacity=f.o;o.material.depthWrite=f.o>.9;o.castShadow=f.o>.9}})}});
 if(markT>0){markT=Math.max(0,markT-dt*1.2);marker.material.opacity=markT;marker.scale.setScalar(1+(1-markT)*.6)}
 const menuId=EW.menuFor();
 Object.entries(labels).forEach(([id,L])=>{const c=chars[id],p=project(c,.22),dist=Math.hypot(c.x-camera.position.x,c.z-camera.position.z);
  const key=id==='travel-analyst'||id==='emi';if(!p.vis||id===menuId||(!key&&dist>10.5)){L.d.style.opacity=0;return}L.d.style.opacity=key?1:.92;L.d.style.transform=`translate(${p.x}px,${p.y}px) translate(-50%,-100%)`});
 if(bubbleFor){bubbleT-=dt;const p=project(chars[bubbleFor],.62);bubble.style.transform=`translate(${p.x}px,${p.y}px) translate(-50%,-100%)`;if(bubbleT<=0){bubbleFor=null;bubble.hidden=true}}
 renderer.render(scene,camera);
 requestAnimationFrame(frame);
}

/* ---------- save and restore the scene across live reloads ---------- */
EW.worldState=()=>({emi:[+emi.x.toFixed(2),+emi.z.toFixed(2),+emi.ry.toFixed(2)],abd:abd.seat||null,cam:[cam.yaw,cam.pitch,cam.dist]});
if(saved){
 if(saved.emi){emi.x=saved.emi[0];emi.z=saved.emi[1];emi.ry=saved.emi[2];cam.tx=emi.x;cam.tz=emi.z}
 if(saved.cam){[cam.yaw,cam.pitch,cam.dist]=saved.cam}
 if(saved.abd&&seats[saved.abd]&&saved.abd!=='abd'&&!occ[saved.abd]){occ.abd=null;sitAt(abd,saved.abd,true)}
}
EW.debug={chars,emi,abd,seats,occ,tap,approach,camera,cam,findPath};
/* character portraits for profiles: drawn from each 3D character, no photos */
function portraits(){
 Object.values(chars).forEach(c=>update(c,0));
 const w=canvas.width,h=canvas.height,out=document.createElement('canvas');out.width=300;out.height=400;const g2=out.getContext('2d');
 const fov=camera.fov,asp=camera.aspect;camera.fov=26;camera.updateProjectionMatrix();
 const key=new T.PointLight('#fff4e8',.9,4);scene.add(key);
 const hp=new T.Vector3();
 Object.values(chars).forEach(c=>{
  c.r.head.getWorldPosition(hp);const a=c.ry+.18;
  camera.position.set(hp.x+Math.sin(a)*1.45,hp.y+.08,hp.z+Math.cos(a)*1.45);camera.lookAt(hp.x,hp.y-.14,hp.z);key.position.set(hp.x+Math.sin(a-.6)*1.2,hp.y+.5,hp.z+Math.cos(a-.6)*1.2);
  renderer.render(scene,camera);
  const ch=Math.min(h,w*4/3)*.9,cw=ch*.75;g2.drawImage(canvas,(w-cw)/2,(h-ch)/2,cw,ch,0,0,300,400);
  let url='';try{url=out.toDataURL('image/jpeg',.86)}catch(e){}
  if(!url)return;
  if(c.id==='emi'){EW.EMI.photo=url;const im=$('meimg');im.src=url;im.hidden=false}else EW.P[c.id].photo=url;
 });
 scene.remove(key);camera.fov=fov;camera.aspect=asp;camera.updateProjectionMatrix();
}
try{portraits()}catch(e){console.error(e)}
requestAnimationFrame(t=>{last=t;$('load').classList.add('gone');frame(t)});
}
function start(d){d=d||{};try{boot(d.world)}catch(e){console.error(e);fail('تعذّر تشغيل المكتب ثلاثي الأبعاد على هذا الجهاز. لا تزال قائمة الفريق والمهام تعمل.')}EW.restoreUI(d);EW.snap()}
window.claude?.hot?.ready?window.claude.hot.ready(start):start(window.claude?.hot?.data??{});
}
