/* הכותרת של השיחה היא שם הפריט — אפשר לקרוא אותה, ואפשר לשנות אותה ממנה.

   The conversation slideover's header holds the item's name. Two things were
   wrong with it. A long name pushed the panel's header down the screen, line
   after line, because nothing clamped it — so it now stops at two lines with
   an ellipsis, and never takes a third. And it was read-only: the only way to
   rename the item you had open was to close the panel, find its row and edit
   it there.

   Clicking the header now opens the WHOLE name for editing — the clamp is the
   stylesheet's, so the text behind it is never cut down to what fitted — and
   saves through setField(id,'title',v), the same path the row's rename takes.
   That shared path is what keeps the two in step: a rename in the row shows in
   the open panel, and a rename in the panel shows in the row.

   Only someone who may edit the item gets any of this. For everybody else it
   is plain text, still clamped to two lines.

   The functions are pulled out of index.html and run against a stand-in DOM —
   what is being pinned is which node is edited, what value it is filled with,
   what reaches setField, and what is put back afterwards.

   Driven by tests/test_the_conversation_header_renames_its_item.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n))
                        :(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,300):''))); };

function grab(name){
  const m=new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) return null;
  let d=0;
  for(let j=src.indexOf('{',m.index); j<src.length; j++){
    if(src[j]==='{')d++; else if(src[j]==='}'&&!--d) return src.slice(m.index,j+1);
  }
  return null;
}
/* a method of one of the big object literals (Chat, Live…), taken from inside
   that object so another object's method of the same name is not picked up */
function grabMethod(obj,name){
  const o=new RegExp(`^const ${obj}\\s*=\\s*\\{`,'m').exec(src);
  if(!o) return null;
  const m=new RegExp(`\\n  (?:async )?${name}\\(`).exec(src.slice(o.index));
  if(!m) return null;
  const from=o.index+m.index+1;
  let d=0;
  for(let j=src.indexOf('{',from); j<src.length; j++){
    if(src[j]==='{')d++; else if(src[j]==='}'&&!--d) return src.slice(from,j+1);
  }
  return null;
}

function scope(env){
  env.__unknown=[];
  return new Proxy(env,{
    has:()=>true,
    get(t,k){
      if(k===Symbol.unscopables) return undefined;
      if(k in t) return t[k];
      if(typeof k==='string' && !env.__unknown.includes(k)) env.__unknown.push(k);
      return function(){};
    },
  });
}
const build=(code,ret,env)=>new Function('__s','with(__s){'+code+'\nreturn ('+ret+');}')(scope(env));

// ── a stand-in DOM ────────────────────────────────────────────────────────
const LINE=21;
function makeEl(tag,id){
  const el={
    tagName:String(tag).toUpperCase(), id:id||'', className:'', value:'', textContent:'',
    style:{}, dataset:{}, attrs:{}, children:[], parentNode:null, listeners:{},
    focused:false, selected:false, rows:0, scrollTop:0, onclick:null,
    get scrollHeight(){
      const text=String(this.value||this.textContent||'');
      const hard=text.split('\n').length;
      const wrapped=Math.max(1,Math.ceil(text.length/30));
      return Math.max(hard,wrapped)*LINE+6;
    },
    offsetWidth:380,
    classList:{
      _s:new Set(),
      add(...c){ c.forEach(x=>this._s.add(x)); el.className=[...this._s].join(' '); },
      remove(...c){ c.forEach(x=>this._s.delete(x)); el.className=[...this._s].join(' '); },
      contains(c){ return this._s.has(c); },
      toggle(c,on){ const want=on===undefined?!this._s.has(c):!!on; want?this.add(c):this.remove(c); return want; },
    },
    setAttribute(k,v){ this.attrs[k]=v; if(k==='class'){this.className=v; this.classList._s=new Set(v.split(' ').filter(Boolean));} if(k==='id')this.id=v; if(k==='rows')this.rows=+v; },
    getAttribute(k){ return k in this.attrs?this.attrs[k]:null; },
    removeAttribute(k){ delete this.attrs[k]; },
    addEventListener(t,f){ (this.listeners[t]=this.listeners[t]||[]).push(f); },
    removeEventListener(){},
    appendChild(k){ k.parentNode=this; this.children.push(k); return k; },
    insertBefore(k,ref){ const i=this.children.indexOf(ref);
                         this.children.splice(i<0?this.children.length:i,0,k);
                         k.parentNode=this; return k; },
    /* the editor may replace the header or be put beside it and the header
       hidden — both are "the header is out of the way", so both are modelled */
    insertAdjacentElement(where,k){
      const p=this.parentNode;
      if(where==='afterbegin'){ this.children.unshift(k); k.parentNode=this; return k; }
      if(where==='beforeend'){ this.children.push(k); k.parentNode=this; return k; }
      if(!p) return k;
      const i=p.children.indexOf(this);
      p.children.splice(where==='afterend'?i+1:i,0,k); k.parentNode=p; return k;
    },
    focus(){ this.focused=true; },
    select(){ this.selected=true; this.selectionStart=0; this.selectionEnd=String(this.value).length; },
    setSelectionRange(a,b){ this.selected=true; this.selectionStart=a; this.selectionEnd=b; },
    closest(){ return this.parentNode; },
    querySelector(sel){
      const want=String(sel).replace(/^[.#]/,'');
      let found=null;
      (function walk(n){ (n.children||[]).forEach(c=>{
        if(!found && (c.id===want || new RegExp('\\b'+want+'\\b').test(c.className))) found=c;
        walk(c); }); })(this);
      return found;
    },
    remove(){ if(this.parentNode){ this.parentNode.children=this.parentNode.children.filter(c=>c!==this); this.parentNode=null; } },
    replaceWith(n){ const p=this.parentNode; if(!p)return;
                    p.children=p.children.map(c=>c===this?n:c); n.parentNode=p; this.parentNode=null; },
    blur(){ this.focused=false; fire(this,'blur'); },
  };
  return el;
}
function fire(el,type,ev={}){
  ev.type=ev.type||type;
  ev.preventDefault=ev.preventDefault||(()=>{ ev.defaulted=true; });
  ev.stopPropagation=ev.stopPropagation||(()=>{});
  ev.target=ev.target||el; ev.currentTarget=el;
  const h=el['on'+type]; if(typeof h==='function') h.call(el,ev);
  (el.listeners[type]||[]).forEach(f=>f.call(el,ev));
  return ev;
}
const flush=()=>new Promise(r=>setTimeout(r,0));
/* "the header is on screen": still in its wrapper and not hidden. The editor
   may take the header's place or sit beside it with the header hidden — what
   matters is that exactly one of the two is showing at a time. */
const shown=el=>!!el.parentNode && el.style.display!=='none' && !el.hidden;

const TITLE='שם פריט ארוך במיוחד שנמשך הרבה מעבר לשתי שורות בכותרת של חלונית השיחה וממשיך עוד';

/* The header, as the panel builds it: a wrapper holding the title div and the
   description line under it. */
function head({title=TITLE, id=42}={}){
  const wrap=makeEl('div');
  const titleEl=makeEl('div','chat-title'); titleEl.className='chat-title';
  titleEl.classList._s=new Set(['chat-title']);
  titleEl.textContent=title;
  const sub=makeEl('div','chat-sub');
  wrap.appendChild(titleEl); wrap.appendChild(sub);
  return {wrap, titleEl, sub};
}
function docFor(nodes){
  return {
    createElement:t=>makeEl(t),
    getElementById:i=>nodes[i]||(nodes[i]=makeEl('div',i)),
    querySelector:sel=>{ const want=String(sel).replace(/^[.#]/,''); return nodes[want]||null; },
    body:makeEl('div'),
    activeElement:null,
  };
}

// ── the markup the panel ships with ───────────────────────────────────────
{
  const head=(/<div class="chat-head">[\s\S]*?<\/div>\s*<div class="chat-tabs">/.exec(src)||[''])[0];
  ck('the conversation header still holds the title node the panel fills',
     /id="chat-title"/.test(head) && /class="chat-title/.test(head), head.slice(0,400));
}

// ── two lines, and an ellipsis to say there is more ───────────────────────
{
  const rules=[...src.matchAll(/([^{}@\/]*\.chat-title(?![-\w])[^{}]*)\{([^}]*)\}/g)];
  const base=rules.filter(m=>!/:hover|\.editable|\.chat-title-edit/.test(m[1]))
                  .map(m=>m[2]).join(';');
  const all=rules.map(m=>m[1]+'{'+m[2]+'}').join('\n');
  ck('there is a .chat-title rule', rules.length>0);
  ck('the header stops at two lines — never a third, however long the name is',
     /-webkit-line-clamp:\s*2/.test(base)||/\bline-clamp:\s*2/.test(base), all);
  ck('…by clamping, which needs the box display and the vertical orient',
     /display:\s*-webkit-box/.test(base) && /-webkit-box-orient:\s*vertical/.test(base), all);
  ck('…with what overflows hidden', /overflow:\s*hidden/.test(base), all);
  ck('…and an ellipsis marking that there is more to read',
     /text-overflow:\s*ellipsis/.test(base)
     || (/-webkit-line-clamp:\s*2/.test(base) && /-webkit-box-orient:\s*vertical/.test(base)), all);
  ck('…and the clamp is the stylesheet\'s: no "3" smuggled in beside it',
     !/line-clamp:\s*[3-9]/.test(all), all);
  ck('the editor that opens over it is dressed too',
     /\.chat-title-edit[^{}]*\{/.test(src));
}

// ── what Chat.open puts there ─────────────────────────────────────────────
const OPEN=grabMethod('Chat','open');
if(!OPEN) ck('Chat.open can be read out of index.html', false, 'method not found');
else{
  const nodes={};
  const h=head();
  nodes['chat-title']=h.titleEl; nodes['chat-sub']=h.sub;
  function opened({editable=true, title=TITLE, id=42}={}){
    const task={id, title, description:''};
    const opens=[];                    // every time the header asked to be edited
    const env={
      document:docFor(nodes),
      findAnyTask:i=>i===id?task:null,
      canEditItem:t=>editable&&!!t,
      itemPerm:()=>editable?'edit':'view',
      st:{board:{id:1,my_role:'admin'}},
      Router:{set(){}},
      esc:s=>String(s),
      setField(){},
      chatTitleEdit:()=>{ opens.push(1); },
    };
    /* The real open(), and the real renderTitle() if the header has been moved
       into one, put back into an object that stands in for the rest of Chat:
       every other method it calls on itself answers as a no-op, so this stays
       about the header and not about the panel's wiring. */
    const parts=[OPEN, grabMethod('Chat','renderTitle')].filter(Boolean).join(',');
    const bare=build('','({taskId:null,task:null,_pre:null,_reveal:null,tabName:"chat",'
      +'comments:[],replyTo:null,atts:[],mentions:[],'+parts+'})',env);
    const chat=new Proxy(bare,{
      get(t,k){ return (k in t)?t[k]:function(){}; },
    });
    chat.open(id,{});
    return {chat, task, titleEl:h.titleEl, opens};
  }

  const e1=opened({editable:true});
  ck('opening the panel puts the item\'s name in the header',
     e1.titleEl.textContent===TITLE, e1.titleEl.textContent);
  ck('…the whole of it — the clamp belongs to the stylesheet, not to the text',
     !/…|\.\.\./.test(String(e1.titleEl.textContent)) && !/slice\(|substring\(/.test(OPEN),
     e1.titleEl.textContent);
  ck('…and marks it editable for somebody who may rename the item',
     e1.titleEl.classList.contains('editable'), e1.titleEl.className);

  // the same node, reopened on an item this person may only read
  const e2=opened({editable:false, id:43, title:'פריט של מישהו אחר'});
  ck('a reader gets the name as plain text', !e2.titleEl.classList.contains('editable'),
     e2.titleEl.className);
  ck('…with no click handler on it', !e2.titleEl.onclick, String(e2.titleEl.onclick).slice(0,80));
  ck('…and the editable mark from the previous item is cleared, not left behind',
     e2.titleEl.className.split(' ').filter(c=>c==='editable').length===0, e2.titleEl.className);

  const e3=opened({editable:true, id:44, title:'שוב ניתן לעריכה'});
  ck('…and comes back when the next item opened is one you may edit',
     e3.titleEl.classList.contains('editable'), e3.titleEl.className);

  /* Reachable without a mouse. A name you can only rename by clicking it is a
     control half the people on the board cannot use, and a tab stop that does
     nothing — which is what an unconditional tabindex would leave on a reader's
     screen — is worse than no stop at all. */
  const k=opened({editable:true, id:45, title:'ניתן לעריכה'});
  ck('the editable header is a stop in the tab order',
     k.titleEl.getAttribute('tabindex')==='0', k.titleEl.getAttribute('tabindex'));
  ck('…and announces itself as a control', k.titleEl.getAttribute('role')==='button',
     k.titleEl.getAttribute('role'));
  fire(k.titleEl,'keydown',{key:'Enter'});
  ck('…Enter on it opens the editor', k.opens.length===1, k.opens.length);
  const spaceEv=fire(k.titleEl,'keydown',{key:' '});
  ck('…and so does Space, which is what a button promises',
     k.opens.length===2 && spaceEv.defaulted===true, k.opens.length);
  fire(k.titleEl,'keydown',{key:'a'});
  ck('…while any other key is left alone', k.opens.length===2, k.opens.length);

  const r=opened({editable:false, id:46, title:'לקריאה בלבד'});
  ck('a reader\'s header is not a tab stop at all',
     !r.titleEl.getAttribute('tabindex'), r.titleEl.getAttribute('tabindex'));
  ck('…is not announced as a control', !r.titleEl.getAttribute('role'),
     r.titleEl.getAttribute('role'));
  fire(r.titleEl,'keydown',{key:'Enter'});
  ck('…and Enter on it opens nothing', r.opens.length===0, r.opens.length);
}

// ── clicking it ───────────────────────────────────────────────────────────
const EDIT=grab('chatTitleEdit');
if(!EDIT) ck('chatTitleEdit(e) exists', false,
             'no global function chatTitleEdit in frontend/index.html');
else{
  function scene({editable=true, title=TITLE, id=42}={}){
    const task={id, title, description:''};
    const saved=[];
    const h=head({title,id});
    /* renderTitle leaves an editable header as a control; the scene starts
       where it would have, so the focus the editor gives back has somewhere
       to go */
    if(editable){ h.titleEl.setAttribute('tabindex','0'); h.titleEl.setAttribute('role','button'); }
    const nodes={'chat-title':h.titleEl, 'chat-sub':h.sub};
    const env={
      document:docFor(nodes),
      findAnyTask:i=>i===id?task:null,
      canEditItem:t=>editable&&!!t,
      itemPerm:()=>editable?'edit':'view',
      setField:(i,f,v)=>{ saved.push({id:i,field:f,value:v}); if(f==='title')task.title=v;
                          return Promise.resolve(); },
      st:{board:{id:1,my_role:'admin'}},
      esc:s=>String(s),
      toast:()=>{},
      Chat:{taskId:id, task, render(){}, setTabUI(){}},
      Router:{set(){}},
      requestAnimationFrame:f=>f(),
      setTimeout:f=>{ f(); return 0; },
      clearTimeout:()=>{},
      window:{},
    };
    const fn=build(EDIT,'chatTitleEdit',env);
    fn({currentTarget:h.titleEl, target:h.titleEl, stopPropagation(){}, preventDefault(){}});
    const editor=()=>{
      const seen=[];
      (function walk(n){ (n.children||[]).forEach(c=>{ if(c!==h.titleEl){seen.push(c); walk(c);} }); })(h.wrap);
      return seen.find(c=>/\bchat-title-edit\b/.test(c.className))
             || seen.find(c=>c.tagName==='TEXTAREA'||c.tagName==='INPUT') || null;
    };
    return {task, saved, wrap:h.wrap, titleEl:h.titleEl, editor, env,
            type(v){ const e=editor(); e.value=v; fire(e,'input'); },
            key(k){ let stopped=false;
                    const ev=fire(editor(),'keydown',{key:k, stopPropagation(){stopped=true;}});
                    ev.stopped=stopped; return ev; }};
  }

  {
    const s=scene();
    ck('clicking the header opens an editor', !!s.editor(),
       s.wrap.children.map(c=>c.tagName+'.'+c.className).join(','));
    ck('…a textarea, so a two-line name is edited as two lines',
       s.editor() && s.editor().tagName==='TEXTAREA', s.editor()&&s.editor().tagName);
    ck('…carrying the class the stylesheet sizes',
       s.editor() && /\bchat-title-edit\b/.test(s.editor().className),
       s.editor()&&s.editor().className);
    ck('…holding the WHOLE name, not the two lines that were showing',
       s.editor() && s.editor().value===TITLE, s.editor()&&s.editor().value);
    ck('…focused, so it can be typed into straight away', s.editor()&&s.editor().focused);
    ck('…and the clamped header is out of the way while it is open',
       !shown(s.titleEl),
       s.wrap.children.map(c=>c.tagName+'.'+c.className+'/'+(c.style.display||'')).join(','));
    ck('…and the editor grows past one line rather than scrolling',
       s.editor() && (parseInt(s.editor().style.height||'',10)>0 || s.editor().rows>1),
       s.editor()&&(s.editor().style.height+' rows='+s.editor().rows));
  }

  // Enter saves, through the same path the row's rename takes
  {
    const s=scene();
    s.type('שם חדש לפריט');
    const ev=s.key('Enter');
    ck('Enter saves the name through setField, on this item\'s title',
       s.saved.length===1 && s.saved[0].id===42 && s.saved[0].field==='title'
       && s.saved[0].value==='שם חדש לפריט', JSON.stringify(s.saved));
    ck('…having stopped the browser putting a newline in first', ev.defaulted===true,
       'preventDefault was not called on Enter');
    await flush();
    /* The editor goes away and the header comes back on screen. WHAT it then
       says is the save's business, not the editor's — setField writes the name
       onto the item and repaints the header; that is pinned, end to end, in
       the "two stay in step" section at the foot of this file, with the real
       setField rather than the recording stub used here. */
    ck('…and the header is back on screen once the editor closes',
       shown(s.titleEl) && !s.editor(),
       s.wrap.children.map(c=>c.tagName+'/'+(c.style.display||'')).join(','));
    ck('…still the same node, found by id, so the next item has somewhere to land',
       s.titleEl.id==='chat-title' && s.env.document.getElementById('chat-title')===s.titleEl);
  }
  {
    const s=scene();
    s.type('שורה\nשורה אחרת');
    s.key('Enter');
    ck('a name with a line break in it is saved as one line',
       s.saved.length===1 && !/[\r\n]/.test(String(s.saved[0].value)), JSON.stringify(s.saved));
  }
  // blur saves too — clicking away is not cancelling
  {
    const s=scene();
    s.type('נשמר ביציאה');
    s.editor().blur();
    await flush();
    ck('clicking away saves what was typed',
       s.saved.length===1 && s.saved[0].value==='נשמר ביציאה', JSON.stringify(s.saved));
    ck('…once, however many times blur fires on the way out',
       (fire(s.editor()||s.titleEl,'blur'), s.saved.length===1), JSON.stringify(s.saved));
  }
  // Escape cancels
  {
    const s=scene();
    s.type('טעות');
    const ev=s.key('Escape');
    await flush();
    ck('Escape saves nothing', s.saved.length===0, JSON.stringify(s.saved));
    /* …and stops there. The panel closes on Escape, so a key that was meant to
       abandon the rename used to slide the whole conversation shut behind it. */
    ck('…and does not also close the conversation behind the editor',
       ev.stopped===true, 'the keydown was left to reach the panel');
    ck('…and the header is back on screen with the name it had',
       shown(s.titleEl) && s.titleEl.textContent===TITLE,
       s.titleEl.textContent+' | display='+(s.titleEl.style.display||''));
    ck('…and the item itself was not touched', s.task.title===TITLE, s.task.title);
    /* The editor had the focus; abandoning the rename must hand it back to the
       header rather than drop it on the document, where the next Tab starts
       from the top of the panel and a screen reader is left nowhere. */
    ck('…and the focus goes back to the header it came from',
       s.titleEl.focused===true, 'focus was left on nothing');
  }
  // nothing typed
  {
    const s=scene();
    s.editor().blur();
    await flush();
    ck('closing the editor without typing saves nothing', s.saved.length===0,
       JSON.stringify(s.saved));
    ck('…and gives the header back', shown(s.titleEl)
       && s.titleEl.textContent===TITLE,
       s.titleEl.textContent+' | display='+(s.titleEl.style.display||''));
  }
  {
    const s=scene();
    s.type('   ');
    s.key('Enter');
    ck('a name emptied to spaces is refused rather than saved blank',
       s.saved.length===0 && shown(s.titleEl) && s.titleEl.textContent===TITLE,
       JSON.stringify(s.saved)+' | '+s.titleEl.textContent);
  }
  // and the boundary
  {
    const s=scene({editable:false});
    ck('somebody who may not edit the item cannot open the header', !s.editor(),
       s.wrap.children.map(c=>c.tagName+'.'+c.className).join(','));
    ck('…the name stays as text', shown(s.titleEl)
       && s.titleEl.textContent===TITLE, s.titleEl.textContent);
    ck('…and nothing is saved', s.saved.length===0, JSON.stringify(s.saved));
  }
}

/* ── the panel closed while the name was still open for editing ───────────
   The editor hides #chat-title, marks it with dataset.editing and puts itself
   beside it; only the editor's own blur used to put any of that back. Every
   way the panel closes WITHOUT a pointer — Router.apply on back/forward,
   closeItemPanel when the board or the environment changes, Forms.open — left
   all three behind, and nothing ever came for them:

     · #chat-title stayed display:none for the life of the page, because
       renderTitle returns early while the marker is set, so the panel never
       showed a name again;
     · the stale editor stayed in the document holding the PREVIOUS item's
       text;
     · and committing it wrote that text onto whatever item is open now —
       commit() reads Chat.taskId at commit time, not at open time. With the
       panel merely closed that id is null, and the rename went out as
       PATCH /api/tasks/null.

   What is pinned is the observable end of it and not the mechanism: after any
   of these, opening the panel again shows a visible header with the right
   name, and nothing the editor was holding can land on another item. Whether
   the panel reclaims the editor or renderTitle does is the frontend's choice.

   The one case deliberately NOT asserted here is a marker set with no editor
   ever having existed: a panel that owns the editor's close can have nothing
   to call, and testing it would be testing one of the two mechanisms. Every
   route below is one a person can actually take. */
const CLOSE=grabMethod('Chat','close');
if(!EDIT||!OPEN||!CLOSE) ck('chatTitleEdit, Chat.open and Chat.close can all be read out of index.html',
                            false, 'edit:'+!!EDIT+' open:'+!!OPEN+' close:'+!!CLOSE);
else{
  /* The real open(), close() and renderTitle(), plus every Chat method with
     "title" in its name — whatever the fix called its own — so this holds
     whichever way the editor is reclaimed. */
  const chatSlice=(()=>{ const i=src.indexOf('\nconst Chat = {');
                         const j=src.indexOf('\n};',i);
                         return i<0?'':src.slice(i, j<0?src.length:j); })();
  const titled=[...new Set([...chatSlice.matchAll(/\n  (_?[A-Za-z][\w$]*[Tt]itle[\w$]*)\(/g)]
                             .map(m=>m[1]))];
  const parts=[...new Set(['open','close','renderTitle',...titled])]
                .map(n=>grabMethod('Chat',n)).filter(Boolean);

  function panel({items, editable=true}={}){
    const saved=[];
    const wrap=makeEl('div');
    const titleEl=makeEl('div','chat-title');
    titleEl.className='chat-title'; titleEl.classList._s=new Set(['chat-title']);
    const sub=makeEl('div','chat-sub');
    wrap.appendChild(titleEl); wrap.appendChild(sub);
    const nodes={'chat-title':titleEl, 'chat-sub':sub};
    const env={
      document:docFor(nodes),
      findAnyTask:i=>items.find(t=>t.id===i)||null,
      canEditItem:t=>editable&&!!t,
      itemPerm:()=>editable?'edit':'view',
      setField:(i,f,v)=>{ saved.push({id:i,field:f,value:v});
                          const t=items.find(x=>x.id===i); if(t&&f==='title')t.title=v;
                          return Promise.resolve(); },
      st:{board:{id:1,my_role:'admin'}, colSort:null},
      Router:{set(){}},
      esc:s=>String(s),
      toast:()=>{},
      renderView:()=>{},
      requestAnimationFrame:f=>f(),
      setTimeout:f=>{ f(); return 0; },
      clearTimeout:()=>{},
      Chat:null, chatTitleEdit:null,
    };
    // the real global editor, sharing this scope with the panel that owns it
    env.chatTitleEdit=build(EDIT,'chatTitleEdit',env);
    const chat=build('','({taskId:null,task:null,tabName:"chat",comments:[],replyTo:null,'
      +'atts:[],mentions:[],_pre:null,_reveal:null,'
      +'render(){},setTabUI(){},revealOpenRow(){},bindDnd(){},markOpenRow(){},'
      +'saveDraft(){},restoreDraft(){},prefetch(){},'
      +parts.join(',')+'})',env);
    env.Chat=chat;
    const editors=()=>{ const out=[];
      (function walk(n){ (n.children||[]).forEach(c=>{
        if(c.tagName==='TEXTAREA'||/\bchat-title-edit\b/.test(c.className)) out.push(c);
        walk(c); }); })(wrap);
      return out; };
    return {chat, saved, wrap, titleEl, items, editors, env,
            click(){ fire(titleEl,'click'); },          // how a person opens it
            type(v){ const e=editors()[0]; e.value=v; fire(e,'input'); }};
  }

  const A='שם הפריט שהיה פתוח', B='שם הפריט שנפתח אחריו', TYPED='מה שהספיקו להקליד';
  const twoItems=()=>[{id:1,title:A,description:''},{id:2,title:B,description:''}];

  /* Each of these leaves the editor open and then takes the panel somewhere
     else without a pointer ever touching the textarea — the three shapes the
     programmatic closes have. */
  const routes={
    'the panel closed while the name was open, then opened on another item':
      p=>{ p.chat.close(); p.chat.open(2,{}); },
    'another item opened straight over it, the way a deep link does':
      p=>{ p.chat.open(2,{}); },
    'the editor taken out of the document under it, then another item opened':
      p=>{ p.editors().forEach(e=>e.remove()); p.chat.open(2,{}); },
  };

  for(const [what,go] of Object.entries(routes)){
    const p=panel({items:twoItems()});
    p.chat.open(1,{});
    p.click();
    const opened=p.editors().length===1 && p.editors()[0].value===A;
    ck('('+what+') the editor opened on the first item', opened,
       p.editors().map(e=>e.tagName+':'+e.value).join(','));
    p.type(TYPED);
    go(p);

    ck('…the header is on screen again', p.titleEl.style.display!=='none',
       'display:'+(p.titleEl.style.display||'(none set)'));
    ck('…showing the name of the item the panel is now open on',
       p.titleEl.textContent===B, p.titleEl.textContent);
    ck('…with no editor left behind from the item before',
       p.editors().length===0, p.editors().map(e=>e.value).join(' | '));
    ck('…and nothing still marking the header as being typed in',
       p.titleEl.dataset.editing!=='1', String(p.titleEl.dataset.editing));

    /* the sharp one: whatever survived must not be able to write the first
       item's text onto the second. Anything still there is blurred, which is
       what would happen the moment the focus moved. */
    p.editors().forEach(e=>fire(e,'blur'));
    await flush();
    ck('…what was typed on the first item is never written onto the second',
       !p.saved.some(x=>x.id===2) && p.items[1].title===B,
       JSON.stringify(p.saved)+' | item 2 = '+p.items[1].title);
    ck('…and any save that did happen belongs to the item it was typed on',
       p.saved.every(x=>x.id===1), JSON.stringify(p.saved));
    ck('…and none of it went out with no item to rename',
       !p.saved.some(x=>x.id==null), JSON.stringify(p.saved));
  }

  /* …and the panel simply left closed. Chat.taskId is null there, so a commit
     that still believes it has an item sends PATCH /api/tasks/null and comes
     back as an error toast nobody can explain. */
  {
    const p=panel({items:twoItems()});
    p.chat.open(1,{});
    p.click();
    p.type(TYPED);
    p.chat.close();
    ck('closing the panel really does leave it with no item', p.chat.taskId==null,
       String(p.chat.taskId));
    p.editors().forEach(e=>fire(e,'blur'));   // the focus moving on, later
    await flush();
    ck('a rename is never sent for a null item', !p.saved.some(x=>x.id==null),
       JSON.stringify(p.saved));
    ck('…and no editor is left in the closed panel to send one',
       p.editors().length===0, p.editors().map(e=>e.value).join(' | '));
    ck('…and the header is not left hidden for the life of the page',
       p.titleEl.style.display!=='none', 'display:'+(p.titleEl.style.display||'(none set)'));
  }

  /* The property all of that adds up to: renderTitle cannot be left no-opping
     for good. Opening the panel on an item always leaves a visible header
     with that item's name — three items in a row, the first two left with
     the editor open. */
  {
    const p=panel({items:[{id:1,title:A,description:''},{id:2,title:B,description:''},
                          {id:3,title:'השלישי',description:''}]});
    p.chat.open(1,{}); p.click(); p.type('א');
    p.chat.open(2,{}); p.click(); p.type('ב');
    p.chat.close();
    p.chat.open(3,{});
    ck('however often the editor is abandoned, the next item still gets a header',
       p.titleEl.style.display!=='none' && p.titleEl.textContent==='השלישי',
       p.titleEl.textContent+' | display:'+(p.titleEl.style.display||'(none set)'));
    ck('…and none of the abandoned text follows it there',
       !p.saved.some(x=>x.id===3) && p.items[2].title==='השלישי',
       JSON.stringify(p.saved));
  }
}

/* ── the two stay in step ──────────────────────────────────────────────────
   The panel's header and the board's row show the same name, and renaming in
   either place has to show in the other while both are on screen. Saving goes
   through setField from both sides, so this runs the real setField (with the
   real refreshRow under it) and watches what the open panel's header says
   afterwards. Both branches of refreshRow are exercised: the single-row patch
   and the full re-render. A header updated in only one of them is a header
   that is right until the board happens to take the other path. */
{
  const SET=grab('setField'), REFRESH=grab('refreshRow');
  if(!SET||!REFRESH) ck('setField and refreshRow can be read out of index.html', false,
                        'setField:'+!!SET+' refreshRow:'+!!REFRESH);
  else{
    async function rename({openOn=42, id=42, to='שם חדש מהשורה', live=true}={}){
      const task={id, title:TITLE, group_id:3, custom_fields:{}};
      const h=head();
      const nodes={'chat-title':h.titleEl, 'chat-sub':h.sub};
      let rendered=0, failed=null;
      const env={
        document:docFor(nodes),
        findAnyTask:i=>i===id?task:null,
        api:async()=>({id, title:to}),
        withMe:b=>JSON.stringify(b),
        applyWriteEcho:()=>[],
        renderView:()=>{ rendered++; },
        Live:live?{dropsOutOfView:()=>false, patchRow:()=>true}:null,
        st:{board:{id:1,my_role:'admin'}, colSort:null},
        /* setField swallows anything that goes wrong into a toast, which would
           turn a broken sync into a silently passing test. Caught here so the
           failure is reported with its reason. */
        toast:m=>{ failed=m; },
        canEditItem:()=>true,
        esc:s=>String(s),
        Chat:null,
        STATUS_UNSET_KEY:'__unset',
      };
      /* The panel, with its REAL header painter: that method is how a rename
         from the row reaches the header, so stubbing it out would be stubbing
         out the thing under test. Everything else on Chat is a no-op. */
      const bare=build('','({taskId:'+openOn+', task:null, render(){}, setTabUI(){}'
        +(grabMethod('Chat','renderTitle')?','+grabMethod('Chat','renderTitle'):'')+'})',env);
      bare.task=(openOn===id)?task:{id:openOn, title:'פריט אחר'};
      env.Chat=new Proxy(bare,{get(t,k){ return (k in t)?t[k]:function(){}; }});
      const setField=build(REFRESH+'\n'+SET,'setField',env);
      await setField(id,'title',to);
      await flush();
      return {task, titleEl:h.titleEl, rendered, failed};
    }

    const a=await rename({live:true});
    ck('a rename goes through without the error toast', !a.failed, a.failed);
    ck('renaming an item puts the new name on the item the board is holding',
       a.task.title==='שם חדש מהשורה', a.task.title);
    ck('renaming in the row shows in the panel open on that item',
       a.titleEl.textContent==='שם חדש מהשורה', a.titleEl.textContent);

    const b=await rename({live:false});
    ck('…on the full-render path too, where the panel is not part of the board',
       b.titleEl.textContent==='שם חדש מהשורה', b.titleEl.textContent);

    const c=await rename({openOn:99});
    ck('…and a panel open on a DIFFERENT item is left alone',
       c.titleEl.textContent===TITLE, c.titleEl.textContent);
  }
}

/* The other direction needs nothing of its own: the header saves through
   setField, which writes the name onto the item the board is holding and
   refreshes its row. Pinned here so that a header that starts saving some
   other way is noticed. */
if(EDIT) ck('the header saves through setField, the same path the row uses',
            /setField\(\s*[A-Za-z_$][\w$]*\s*,\s*'title'/.test(EDIT)
            ||/setField\(\s*[A-Za-z_$][\w$.]*\s*,\s*'title'/.test(EDIT), EDIT.slice(0,400));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
