// Shared by every GrevMind page: the header's model state, and the folder sidebar Chat and Code both use.
(()=>{
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
const store={get(k){try{return JSON.parse(localStorage.getItem('gm-ui-'+k))}catch(e){return null}},set(k,v){try{localStorage.setItem('gm-ui-'+k,JSON.stringify(v))}catch(e){}}};

// Header
const nav=document.querySelector('.gm-nav');
if(nav)nav.querySelectorAll('a').forEach(a=>a.classList.toggle('on',a.getAttribute('href')===location.pathname));
const menu=document.getElementById('menu'),side=document.getElementById('side');
if(menu&&side){document.body.classList.add('has-side');menu.onclick=()=>side.classList.toggle('open');
  // On a phone sidebars slide over the page: tapping the dimmed space beside one closes it.
  const drawers=[side,...document.querySelectorAll('.drawer,.notes')];
  const scrim=el('div','gm-scrim');scrim.onclick=()=>drawers.forEach(d=>d.classList.remove('open'));document.body.append(scrim);
  drawers.forEach(d=>{let was=d.classList.contains('open');
    new MutationObserver(()=>{const now=d.classList.contains('open');if(now===was)return;was=now;scrim.classList.toggle('on',drawers.some(x=>x.classList.contains('open')));
      if(matchMedia('(max-width:820px)').matches)sound(now?'open':'close')}).observe(d,{attributes:true,attributeFilter:['class']})})}
const LABEL={awake:'Awake',asleep:'Asleep',waking:'Waking up',saving:'Going to sleep',stopping:'Going to sleep'};
async function state(){const box=document.getElementById('gmState');if(!box)return;
  try{const r=await fetch('/api/state',{cache:'no-store'});const s=r.ok?await r.json():null;const st=s&&s.state||'unknown';
    box.querySelector('i').className=st;box.querySelector('span').textContent='Gemma · '+(LABEL[st]||'Unreachable');
    box.title=st==='asleep'?'GrevMind\'s chat model is asleep and wakes on the next message':st==='awake'?'GrevMind\'s chat model is loaded':''}catch(e){}}
state();setInterval(state,20000);

// Little sounds, made on the fly (no files to load). The ♪ in the header turns them off.
let audio=null,muted=!!store.get('muted'),thinkTimer=null;
function ctx(){if(muted)return null;if(!audio){const A=window.AudioContext||window.webkitAudioContext;if(!A)return null;audio=new A()}
  if(audio.state==='suspended')audio.resume().catch(()=>{});return audio}
function tone(c,freq,at,len,vol,type,to){const t=c.currentTime+at,o=c.createOscillator(),g=c.createGain();o.type=type||'sine';o.frequency.setValueAtTime(freq,t);
  if(to)o.frequency.exponentialRampToValueAtTime(to,t+len);g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(vol,t+.012);g.gain.exponentialRampToValueAtTime(.0001,t+len);
  o.connect(g);g.connect(c.destination);o.start(t);o.stop(t+len+.03)}
const SOUNDS={
  open:c=>tone(c,420,0,.11,.05,'sine',720),
  close:c=>tone(c,640,0,.1,.04,'sine',380),
  send:c=>{tone(c,520,0,.06,.06,'triangle',880);tone(c,1040,.05,.09,.035,'sine')},
  first:c=>tone(c,880,0,.08,.03,'sine',990),
  done:c=>{tone(c,784,0,.14,.04,'sine');tone(c,1175,.09,.22,.035,'sine')},
  error:c=>tone(c,240,0,.28,.05,'triangle',150),
  think:c=>{const n=[392,440,494][Math.floor(Math.random()*3)];tone(c,n,0,.16,.018,'sine');tone(c,n*1.5,.18,.2,.012,'sine')}};
function sound(name){const c=ctx();if(c&&SOUNDS[name])try{SOUNDS[name](c)}catch(e){}}
// A soft two-note blip every couple of seconds while GrevMind is thinking.
function thinking(on){clearInterval(thinkTimer);thinkTimer=null;if(on){sound('think');thinkTimer=setInterval(()=>sound('think'),2200)}}
const soundBtn=document.getElementById('gmSound');
function showSound(){if(!soundBtn)return;soundBtn.classList.toggle('off',muted);soundBtn.title=muted?'Sounds off':'Sounds on';soundBtn.setAttribute('aria-label',soundBtn.title)}
if(soundBtn){showSound();soundBtn.onclick=()=>{muted=!muted;store.set('muted',muted);if(muted)thinking(false);showSound();sound('open')}}
// Phones only allow sound after a tap, so wake the audio on the first one.
addEventListener('pointerdown',()=>ctx(),{once:true});

// Pop-up menus
let open=null;
function pop(anchor,entries){close();const box=el('div','gm-pop');
  entries.forEach(entry=>{if(entry==='-')return box.append(el('hr'));if(entry.label&&!entry.run)return box.append(el('div','label',entry.label));
    const b=el('button',entry.cls||null,entry.text);b.type='button';b.onclick=e=>{e.stopPropagation();close();entry.run()};box.append(b)});
  document.body.append(box);const r=anchor.getBoundingClientRect();
  box.style.left=Math.min(r.left,innerWidth-box.offsetWidth-8)+'px';box.style.top=(r.bottom+box.offsetHeight>innerHeight-8?Math.max(8,r.top-box.offsetHeight):r.bottom+2)+'px';open=box}
function close(){if(open){open.remove();open=null}}
document.addEventListener('click',close);document.addEventListener('keydown',e=>{if(e.key==='Escape')close()});addEventListener('resize',close);

function groupOf(t){const d=new Date(t*1000),now=new Date(),day=86400000,start=new Date(now.getFullYear(),now.getMonth(),now.getDate()).getTime();
  return d>=start?'Today':d>=start-day?'Yesterday':d>=start-6*day?'Previous 7 days':'Older'}

/* A list of chats or projects with search, pins, folders and an archive.
   o: {box, key, noun, items:[{id,title,updated,folder,pinned,archived,badge,note}], folders:[{id,name}], current,
       byDate, onOpen(item), change(item,{title|folder|pinned|archived}), remove(item)?, folder(id|null,{name}|{delete})} */
function list(o){
  const keep=store.get(o.key)||{shut:[],archive:false};const old=o.box.querySelector('.sb-search');let query=old?old.value:'';
  const typing=old&&document.activeElement===old,caret=typing?old.selectionStart:0;
  o.box.textContent='';o.box.classList.add('sb');
  const tools=el('div','sb-tools'),search=el('input','sb-search');search.placeholder='Search '+o.noun+'s';search.value=query;search.type='search';
  const add=el('button',null,'+ Folder');add.type='button';add.title='New folder';
  add.onclick=async()=>{const name=prompt('Folder name');if(name&&name.trim())await o.folder(null,{name})};
  tools.append(search,add);const listBox=el('div','sb-list');o.box.append(tools,listBox);
  search.oninput=()=>draw();if(typing){search.focus();search.setSelectionRange(caret,caret)}
  function save(){store.set(o.key,keep)}
  function row(item,inFolder){
    const r=el('div','sb-item'+(item.id===o.current?' on':'')+(inFolder?' in':''));r.draggable=!item.archived;
    if(item.badge){const b=el('i','badge'+(item.badge.busy?' busy':''));b.style.background=item.badge.color;r.append(b)}
    r.append(el('span','title',item.title));if(item.pinned&&!item.archived)r.append(el('span','pin','▲'));if(item.note)r.append(el('small',null,item.note));
    const more=el('button','more','⋯');more.type='button';more.title='More';more.onclick=e=>{e.stopPropagation();actions(more,item)};r.append(more);
    r.onclick=()=>o.onOpen(item);r.oncontextmenu=e=>{e.preventDefault();actions(r,item)};
    r.ondragstart=e=>{e.dataTransfer.setData('text/gm-item',item.id);e.dataTransfer.effectAllowed='move'};
    return r}
  function actions(anchor,item){
    if(item.archived){const entries=[{text:'Restore',run:()=>o.change(item,{archived:false})}];
      if(o.remove)entries.push('-',{text:'Delete for good',cls:'danger',run:()=>{if(confirm('Delete "'+item.title+'" for good? This cannot be undone.'))o.remove(item)}});
      return pop(anchor,entries)}
    const entries=[{text:'Rename',run:()=>{const name=prompt('Rename '+o.noun,item.title);if(name&&name.trim()&&name!==item.title)o.change(item,{title:name})}},
      {text:item.pinned?'Unpin':'Pin to top',run:()=>o.change(item,{pinned:!item.pinned})},'-',{label:'Move to folder'}];
    o.folders.forEach(f=>entries.push({text:f.name,cls:'sub'+(item.folder===f.id?' current':''),run:()=>o.change(item,{folder:f.id})}));
    if(item.folder)entries.push({text:'No folder',cls:'sub',run:()=>o.change(item,{folder:''})});
    entries.push({text:'New folder…',cls:'sub',run:async()=>{const name=prompt('Folder name');if(!name||!name.trim())return;const made=await o.folder(null,{name});if(made&&made.id)o.change(item,{folder:made.id})}},
      '-',{text:'Archive',run:()=>o.change(item,{archived:true})});
    if(o.remove)entries.push({text:'Delete',cls:'danger',run:()=>{if(confirm('Delete "'+item.title+'"? This cannot be undone.'))o.remove(item)}});
    pop(anchor,entries)}
  function dropTo(target,folder){
    target.ondragover=e=>{if(e.dataTransfer.types.includes('text/gm-item')){e.preventDefault();target.classList.add('drop')}};
    target.ondragleave=()=>target.classList.remove('drop');
    target.ondrop=e=>{e.preventDefault();target.classList.remove('drop');const item=o.items.find(i=>i.id===e.dataTransfer.getData('text/gm-item'));
      if(item&&(item.folder||'')!==folder)o.change(item,{folder})}}
  function draw(){
    listBox.textContent='';const q=search.value.trim().toLowerCase();const match=i=>!q||i.title.toLowerCase().includes(q);
    const live=o.items.filter(i=>!i.archived&&match(i)),gone=o.items.filter(i=>i.archived&&match(i));
    const known=new Set(o.folders.map(f=>f.id));
    const pinned=live.filter(i=>i.pinned);
    if(pinned.length){listBox.append(el('div','sb-group','Pinned'));pinned.forEach(i=>listBox.append(row(i,false)))}
    o.folders.forEach(f=>{const inside=live.filter(i=>i.folder===f.id&&!i.pinned);if(q&&!inside.length)return;
      const shut=keep.shut.includes(f.id)&&!q;const head=el('div','sb-group folder'+(shut?' shut':''));
      head.append(el('span','caret','▾'),el('span',null,f.name),el('span','count',String(inside.length)));
      const more=el('button','more','⋯');more.type='button';
      more.onclick=e=>{e.stopPropagation();pop(more,[{text:'Rename folder',run:()=>{const name=prompt('Rename folder',f.name);if(name&&name.trim())o.folder(f.id,{name})}},
        {text:'Delete folder',cls:'danger',run:()=>{if(confirm('Delete the folder "'+f.name+'"? Its '+o.noun+'s stay, just unfiled.'))o.folder(f.id,{delete:true})}}])};
      head.append(more);head.onclick=()=>{keep.shut=shut?keep.shut.filter(x=>x!==f.id):keep.shut.concat(f.id);save();draw()};
      dropTo(head,f.id);listBox.append(head);
      if(!shut){inside.forEach(i=>listBox.append(row(i,true)));if(!inside.length)listBox.append(el('div','sb-empty','Drag '+o.noun+'s here'))}});
    const loose=live.filter(i=>!i.pinned&&!(i.folder&&known.has(i.folder)));
    const looseBox=el('div','sb-loose');dropTo(looseBox,'');let last=null;
    if(!o.byDate&&loose.length&&o.folders.length)looseBox.append(el('div','sb-group',o.noun==='project'?'Projects':'Chats'));
    loose.forEach(i=>{if(o.byDate){const g=groupOf(i.updated);if(g!==last){looseBox.append(el('div','sb-group',g));last=g}}looseBox.append(row(i,false))});
    if(!live.length)looseBox.append(el('div','sb-empty',q?'Nothing matches':'No '+o.noun+'s yet'));
    listBox.append(looseBox);
    if(gone.length){const head=el('div','sb-group folder'+(keep.archive||q?'':' shut'));head.append(el('span','caret','▾'),el('span',null,'Archived'),el('span','count',String(gone.length)));
      head.onclick=()=>{keep.archive=!keep.archive;save();draw()};const box=el('div','sb-archive');listBox.append(head,box);
      if(keep.archive||q)gone.forEach(i=>box.append(row(i,false)))}}
  draw()}

function allowance(agent){
  const box=el('section','gm-allowance');box.dataset.agent=agent.id;box.setAttribute('aria-label',agent.name+' usage');
  const heading=el('div','gm-allowance-heading');heading.append(el('b',null,agent.name));
  // Only offer a destination supplied by the existing data; never guess a billing URL.
  let url=null;try{const parsed=new URL(agent.upgrade_url);if(parsed.protocol==='https:'&&!parsed.username&&!parsed.password)url=parsed.href}catch(e){}
  const upgrade=el(url?'a':'button','gm-upgrade','Upgrade');
  if(url){upgrade.href=url;upgrade.target='_blank';upgrade.rel='noopener noreferrer'}else{upgrade.type='button';upgrade.disabled=true;upgrade.title='Upgrade link not available'}
  heading.append(upgrade);box.append(heading);
  const windows=Array.isArray(agent.usage?.windows)?agent.usage.windows:[];
  const grid=el('div','gm-allowance-windows'),ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 108 108');svg.setAttribute('aria-hidden','true');svg.classList.add('gm-allowance-chart');grid.append(svg);
  for(const [key,title] of [['5h','5-hour limit'],['week','Weekly limit']]){
    const w=windows.find(w=>w.label===key),raw=w?.used,known=typeof raw==='number'&&Number.isFinite(raw)&&raw>=0&&raw<=100;
    const weekly=key==='week',row=el('div','gm-allowance-window '+(weekly?'weekly':'hourly')),text=el('div','gm-allowance-text');
    text.append(el('b',null,title),el('small','gm-ring-label',weekly?'Inner ring':'Outer ring'));
    for(const used of [false,true]){if(used&&!known)continue;const c=document.createElementNS(ns,'circle');
      c.dataset.window=key;c.dataset.part=used?'used':'remaining';c.setAttribute('cx','54');c.setAttribute('cy','54');c.setAttribute('r',weekly?'29':'43');c.setAttribute('fill','none');c.setAttribute('stroke-width','9');c.setAttribute('pathLength','100');
      c.setAttribute('stroke',used?(weekly?'var(--allowance-inner)':'var(--allowance-colour)'):'var(--allowance-track)');
      if(used){c.setAttribute('stroke-dasharray',raw+' '+(100-raw));c.setAttribute('transform','rotate(-90 54 54)')}else if(!known)c.setAttribute('stroke-dasharray','3 3');svg.append(c)}
    text.append(el('span',null,known?raw+'% used · '+Math.round((100-raw)*10)/10+'% remaining':'Usage unavailable'));
    const reset=el('strong','gm-allowance-reset');const at=w?.resets_at;
    const timestamp=typeof at==='number'?at*1000:typeof at==='string'?Date.parse(at):NaN;
    if(Number.isFinite(timestamp)){reset.dataset.reset=String(timestamp);reset.title='Reset: '+new Date(timestamp).toLocaleString('en-GB')}else reset.textContent='Reset time unavailable';
    text.append(reset);row.append(text);grid.append(row)}
  box.append(grid);
  if(!url)box.append(el('small','gm-allowance-note','Upgrade link not available'));
  const checked=agent.usage?.checked;if(typeof checked==='number'&&Number.isFinite(checked))box.append(el('small','gm-allowance-note','Last reported '+new Date(checked*1000).toLocaleString('en-GB')));
  updateResets(box);return box}
function updateResets(root=document){root.querySelectorAll('.gm-allowance-reset[data-reset]').forEach(e=>{
  const minutes=Math.ceil((Number(e.dataset.reset)-Date.now())/60000);
  if(minutes<=0){e.textContent='Reset due · awaiting update';return}
  const days=Math.floor(minutes/1440),hours=Math.floor(minutes%1440/60),mins=minutes%60;
  e.textContent='Resets in '+[days?days+'d':'',hours?hours+'h':'',mins?mins+'m':''].filter(Boolean).join(' ')})}
setInterval(()=>updateResets(),30000);

window.GM={el,pop,list,store,sound,thinking,allowance};
})();

// Move existing panels by changing their order, so forms, listeners and live replies stay intact.
(()=>{
const head=document.querySelector('.gm-head');if(!head)return;
const {el,store}=window.GM,phone=matchMedia('(max-width:820px)');
const toggle=el('button','gm-layout-toggle','Layout');toggle.type='button';toggle.setAttribute('aria-pressed','false');head.append(toggle);
const bar=el('div','gm-layout-bar');bar.hidden=true;
const label=el('label',null,'Move '),select=el('select');select.setAttribute('aria-label','Panels to arrange');label.append(select);
const hint=el('span',null,'Drag a handle onto another panel, or use its arrow keys. Layouts stay in this browser.');
const reset=el('button',null,'Reset page'),done=el('button',null,'Done');reset.type=done.type='button';
const status=el('span','gm-layout-status');status.setAttribute('role','status');
bar.append(label,hint,reset,done,status);document.body.append(bar);
const layer=el('div','gm-layout-handles');document.body.append(layer);
const names={side:'Sidebar',studio:'Studio',notes:'Notes',log:'Conversation',form:'Message box',top:'Conversation title',usage:'Usage',gpu0:'Main GPU',gpu1:'Second GPU',hostcard:'Host',gmState:'Model state',gmSound:'Sounds',menu:'Menu'};
const groups=[];
function group(selector,name,stack=false){const parent=document.querySelector(selector);if(!parent)return;
  const g={parent,name,key:selector,items:[],stack};groups.push(g);const option=el('option',null,name);option.value=String(groups.length-1);select.append(option)}
group('.gm-head','Header');group('.app','Main panels');group('.app > main','Conversation');group('#notes','Notes');
if(!document.querySelector('.app')){group('body > main','Page sections',location.pathname==='/rate');group('body > .pagebar','Page heading')}
group('#list','Blind test cards',true);
select.value=String(Math.max(0,groups.findIndex(g=>g.name===(document.querySelector('.app')?'Main panels':'Page sections'))));
let editing=false,drag=null,handles=[],saved={},frame=0;
function key(){return 'layout-v1-'+location.pathname+'-'+(phone.matches?'phone':'desktop')}
function read(){const value=store.get(key());saved=value&&typeof value==='object'&&!Array.isArray(value)?value:{}}
function visible(e){const r=e.getBoundingClientRect();return !e.hidden&&r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'}
function refresh(){groups.forEach(g=>{
  const children=[...g.parent.children].filter(e=>e!==toggle&&!['SCRIPT','STYLE'].includes(e.tagName));
  g.items=children.map((node,i)=>({node,id:node.dataset.layoutKey||node.id||String(i),name:node.dataset.layoutName||names[node.id]||node.querySelector('h1,h2,h3')?.textContent.trim()||({MAIN:'Chat window',NAV:'Navigation',FORM:'Message box'}[node.tagName])||node.getAttribute('aria-label')||node.textContent.trim().slice(0,28)||'Panel '+(i+1)}));
  if(g.stack)g.parent.classList.add('gm-layout-stack');
  const order=Array.isArray(saved[g.key])?saved[g.key].filter(id=>typeof id==='string'):[];
  const ids=[...new Set([...order.filter(id=>g.items.some(p=>p.id===id)),...g.items.map(p=>p.id)])];
  g.items.forEach(p=>{if(order.length)p.node.style.order=String(ids.indexOf(p.id));else p.node.style.removeProperty('order')});
})}
function ordered(g){return [...g.items].sort((a,b)=>(Number(a.node.style.order)||0)-(Number(b.node.style.order)||0))}
function move(g,from,to){if(from===to)return;const items=ordered(g),start=items.findIndex(p=>p.node===from.node),end=items.findIndex(p=>p.node===to.node);if(start<0||end<0)return;
  items.splice(start,1);items.splice(end,0,from);saved[g.key]=items.map(p=>p.id);store.set(key(),saved);refresh();status.textContent=from.name+' moved.'}
function clearDrag(){if(drag){drag.button.classList.remove('dragging');drag=null}handles.forEach(h=>h.item.node.classList.remove('gm-layout-target'))}
function buildHandles(){clearDrag();layer.replaceChildren();handles=[];const g=groups[Number(select.value)];if(!g)return;
  g.items.forEach(item=>{const button=el('button','gm-layout-handle','↔ '+item.name);button.type='button';button.setAttribute('aria-label','Move '+item.name);button.title='Drag to move; arrow keys move one place';
    button.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();button.focus();button.setPointerCapture(e.pointerId);drag={g,item,button,x:e.clientX,y:e.clientY,target:null};button.classList.add('dragging')};
    button.onpointermove=e=>{if(!drag||drag.button!==button)return;drag.x=e.clientX;drag.y=e.clientY;drag.moved=true};
    button.onpointerup=()=>{if(!drag)return;targetAtPointer();const target=drag.moved&&drag.target;clearDrag();button.style.transform='';if(target)move(g,item,target)};
    button.onpointercancel=button.onlostpointercapture=()=>{clearDrag();button.style.transform=''};
    button.onkeydown=e=>{if(e.key==='Escape'){clearDrag();button.style.transform='';return}const delta={ArrowLeft:-1,ArrowUp:-1,ArrowRight:1,ArrowDown:1}[e.key];if(!delta)return;e.preventDefault();const items=ordered(g).filter(p=>visible(p.node)),target=items[items.findIndex(p=>p.node===item.node)+delta];if(target)move(g,item,target)};
    layer.append(button);handles.push({button,item})})}
function targetAtPointer(){if(!drag)return;drag.target=null;handles.forEach(h=>{const r=h.item.node.getBoundingClientRect(),over=h.item.node!==drag.item.node&&visible(h.item.node)&&drag.x>=r.left&&drag.x<=r.right&&drag.y>=r.top&&drag.y<=r.bottom;h.item.node.classList.toggle('gm-layout-target',over);if(over)drag.target=h.item})}
function position(){if(!editing)return;
  if(drag&&drag.moved){const edge=innerHeight-bar.offsetHeight-40;window.scrollBy(0,drag.y>edge?12:drag.y<40?-12:0);targetAtPointer()}
  handles.forEach(({button,item})=>{const r=item.node.getBoundingClientRect();button.hidden=!visible(item.node)||r.bottom<0||r.top>innerHeight-bar.offsetHeight||r.right<0||r.left>=innerWidth;
  if(drag?.button===button){button.hidden=false;button.style.left=Math.max(4,Math.min(innerWidth-button.offsetWidth-4,drag.x-8))+'px';button.style.top=Math.max(0,drag.y-8)+'px';return}
  if(!button.hidden){button.style.left=Math.max(4,Math.min(innerWidth-button.offsetWidth-4,r.left+4))+'px';button.style.top=Math.max(0,r.top+4)+'px'}});frame=requestAnimationFrame(position)}
function edit(on){editing=on;bar.hidden=!on;toggle.setAttribute('aria-pressed',String(on));document.body.classList.toggle('gm-layout-edit',on);cancelAnimationFrame(frame);clearDrag();
  if(on){refresh();buildHandles();position()}else{layer.replaceChildren();handles=[];toggle.focus();if(phone.matches)window.scrollTo(0,0)}}
toggle.onclick=()=>edit(!editing);done.onclick=()=>edit(false);select.onchange=()=>{refresh();buildHandles()};
reset.onclick=()=>{saved={};store.set(key(),saved);refresh();buildHandles();status.textContent='Default layout restored for this page and screen size.'};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&editing)edit(false)});
phone.addEventListener('change',()=>{read();refresh();if(editing)buildHandles()});
read();refresh();
// Live cards can arrive after startup; observe content only, not our order styles.
let pending=false;new MutationObserver(()=>{if(pending)return;pending=true;queueMicrotask(()=>{pending=false;refresh();if(editing&&!drag){const items=groups[Number(select.value)]?.items||[];if(items.length!==handles.length||items.some((p,i)=>p.node!==handles[i].item.node))buildHandles()}})}).observe(document.querySelector('.app')||document.querySelector('main'),{childList:true,subtree:true});
})();
