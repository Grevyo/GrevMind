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
  const drawers=[side,...document.querySelectorAll('.drawer')];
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

window.GM={el,pop,list,store,sound,thinking};
})();
