/* שם של פריט נערך בתיבה שממלאת את השורה.

   titleEdit opens the item's name for editing IN PLACE. It used to swap the
   span for a one-line <input class="title-edit"> with a fixed min-width, which
   on a board whose first column wraps a name over three lines showed roughly a
   third of what was being edited: you renamed a sentence through a keyhole.
   It is a full-width <textarea class="title-edit"> that follows its content.

   A textarea brings a newline with it, and that is the hazard this file is
   mostly about. A title is one line — Enter means "done", not "new line", and
   a name pasted in out of a mail with a line break in it must not be SAVED
   with one, or the board row, the exports and the panel header each render the
   break differently.

   The other load-bearing half is the nothing-typed path. Blur fires on
   MOUSEDOWN, so a re-render there lands between the mousedown and the mouseup
   of the very click that caused it, and no click event is ever dispatched —
   the symptom was "+ הוסף פריט" doing nothing the first time it was pressed
   after creating an item. So when nothing was typed the ORIGINAL span node
   goes back, handlers and all, and nothing is saved.

   No DOM here: the function is pulled out of index.html and run against a
   stand-in whose scrollHeight is the height its content needs, which is what
   a real textarea reports once its height is set to auto.

   Driven by tests/test_an_item_is_renamed_in_a_box_that_fills_the_row.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

/* The stylesheet, and the same thing with every @media block taken out of it:
   a declaration that only holds on a phone must not be mistaken for the rule
   everybody gets, and the other way round. */
const css=[...src.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map(m=>m[1]).join('\n');
function mediaBlocks(sheet){
  const out=[]; let i=0;
  while((i=sheet.indexOf('@media',i))>=0){
    const open=sheet.indexOf('{',i); if(open<0)break;
    let d=0,j=open;
    for(;j<sheet.length;j++){ if(sheet[j]==='{')d++; else if(sheet[j]==='}'&&!--d) break; }
    out.push({cond:sheet.slice(i+6,open).trim(), body:sheet.slice(open+1,j), from:i, to:j});
    i=j+1;
  }
  return out;
}
const cssBase=(()=>{ let out='', at=0;
  for(const b of mediaBlocks(css)){ out+=css.slice(at,b.from); at=b.to+1; }
  return out+css.slice(at); })();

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

/* The scope the extracted function runs in. Anything this harness models is
   handed over for real; anything else — a helper the implementation reaches
   for that has nothing to do with renaming — answers as a no-op rather than
   throwing a ReferenceError, so the test reports on the behaviour it is about
   and not on the stub list. */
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

// ── a stand-in DOM, as much of one as renaming touches ────────────────────
const LINE=19;                       // px per line in the stand-in
function makeEl(tag){
  const el={
    tagName:String(tag).toUpperCase(), className:'', value:'', textContent:'',
    style:{}, dataset:{}, attrs:{}, children:[], parentNode:null, listeners:{},
    focused:false, selected:false, rows:0, scrollTop:0,
    /* the height the CONTENT needs — what a real textarea reports with
       height:auto. Wrapping is modelled at a crude 40 characters a line, which
       is the whole point of the change: the name is wider than the box. */
    get scrollHeight(){
      const text=String(this.value||this.textContent||'');
      const hard=text.split('\n').length;
      const wrapped=Math.max(1,Math.ceil(text.length/40));
      return Math.max(hard,wrapped)*LINE+8;
    },
    offsetWidth:420,
    classList:{
      _s:new Set(),
      add(...c){ c.forEach(x=>this._s.add(x)); el.className=[...this._s].join(' '); },
      remove(...c){ c.forEach(x=>this._s.delete(x)); el.className=[...this._s].join(' '); },
      contains(c){ return this._s.has(c); },
      toggle(c,on){ const want=on===undefined?!this._s.has(c):!!on;
                    want?this.add(c):this.remove(c); return want; },
    },
    setAttribute(k,v){ this.attrs[k]=v; if(k==='class')this.className=v; if(k==='rows')this.rows=+v; },
    getAttribute(k){ return k in this.attrs?this.attrs[k]:null; },
    removeAttribute(k){ delete this.attrs[k]; },
    addEventListener(t,f){ (this.listeners[t]=this.listeners[t]||[]).push(f); },
    removeEventListener(){},
    appendChild(k){ k.parentNode=this; this.children.push(k); return k; },
    focus(){ this.focused=true; },
    select(){ this.selected=true; this.selectionStart=0; this.selectionEnd=String(this.value).length; },
    setSelectionRange(a,b){ this.selected=true; this.selectionStart=a; this.selectionEnd=b; },
    closest(){ return this.parentNode; },
    querySelector(){ return null; },
    remove(){ if(this.parentNode){ this.parentNode.children=this.parentNode.children.filter(c=>c!==this); this.parentNode=null; } },
    replaceWith(n){
      const p=this.parentNode; if(!p)return;
      p.children=p.children.map(c=>c===this?n:c);
      n.parentNode=p; this.parentNode=null;
    },
    blur(){ this.focused=false; fire(this,'blur'); },
  };
  el.classList._s=new Set(String(el.className).split(' ').filter(Boolean));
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

const CODE=grab('titleEdit');
if(!CODE){
  console.log('  FAIL titleEdit(e,id) is not in frontend/index.html at all');
  console.log('\n0 passed, 1 failed');
  process.exit(1);
}

const TITLE='שם ארוך של פריט שנמתח על יותר משורה אחת בעמודה הראשונה של הלוח';

function scene({title=TITLE, editable=true, id=77}={}){
  const task={id, title, group_id:3};
  const saved=[];                                   // every setField that happened
  const span=makeEl('span');
  span.className='item-title editable'; span.textContent=title; span.__isTheOriginal=true;
  const cell=makeEl('td'); cell.appendChild(span);
  const env={
    document:{ createElement:t=>makeEl(t), querySelector:()=>null,
               getElementById:()=>null, body:makeEl('div') },
    canEditItem:()=>editable,
    itemPerm:()=>editable?'edit':'view',
    findAnyTask:i=>i===id?task:null,
    setField:(i,f,v)=>{ saved.push({id:i,field:f,value:v}); if(f==='title')task.title=v;
                        return Promise.resolve(); },
    esc:s=>String(s),
    toast:()=>{},
    requestAnimationFrame:f=>f(),
    setTimeout:f=>{ f(); return 0; },
    clearTimeout:()=>{},
    st:{board:{id:1,my_role:'admin'}},
    Chat:{taskId:null},
    window:{},
  };
  const fn=build(CODE,'titleEdit',env);
  fn({currentTarget:span, stopPropagation(){}, preventDefault(){}}, id);
  /* whatever took the span's place in the cell — found by its class first, so
     an editor the implementation chooses to wrap is still found */
  const editor=()=>{
    const seen=[];
    (function walk(n){ (n.children||[]).forEach(c=>{ if(c!==span){seen.push(c); walk(c);} }); })(cell);
    return seen.find(c=>/\btitle-edit\b/.test(c.className)) || seen[0] || null;
  };
  return {task, saved, span, cell, editor, env,
          /* what a person types: the box is replaced wholesale, which is what
             typing into a selected box does */
          type(v){ const e=editor(); e.value=v; fire(e,'input'); },
          key(k,extra={}){ return fire(editor(),'keydown',Object.assign({key:k},extra)); }};
}

// ── the box that opens ────────────────────────────────────────────────────
{
  const s=scene();
  ck('clicking a name opens an editor in the row', !!s.editor(),
     s.cell.children.map(c=>c.tagName).join(','));
  ck('…and the editor is a textarea, so a long name can wrap instead of scroll',
     s.editor() && s.editor().tagName==='TEXTAREA', s.editor()&&s.editor().tagName);
  ck('…carrying the class the stylesheet sizes',
     s.editor() && /\btitle-edit\b/.test(s.editor().className), s.editor()&&s.editor().className);
  ck('…and it opens holding the name that was there',
     s.editor() && s.editor().value===TITLE, s.editor()&&s.editor().value);
  ck('…focused, so typing goes into it', s.editor() && s.editor().focused);
  ck('…with the old name selected, so typing over it replaces it',
     s.editor() && s.editor().selected);
  ck('…and the span it replaced is out of the row while it is open',
     !s.cell.children.includes(s.span));
}

/* It is sized to FILL the cell, not left at the fixed narrow width the old
   one-line input had. The width is CSS, so that half is read off the sheet;
   the height follows the content, so that half is run. */
{
  /* every rule that dresses the rename box, whichever selector it was written
     under — "fills the row" is a question about the element, not about one
     line of the stylesheet. .chat-title-edit is a different box, below.
     Read off the sheet with the @media blocks taken out: what a phone is told
     is a separate question, asked at the foot of this section. */
  const rules=[...cssBase.matchAll(/([^{}@\/]*\.title-edit[^{}]*)\{([^}]*)\}/g)]
                .filter(m=>!/chat-title-edit/.test(m[1]));
  const rule=rules.map(m=>m[1]+'{'+m[2]+'}').join('\n');
  ck('there is a .title-edit rule', rules.length>0);
  ck('the rename box fills the cell instead of a fixed narrow width',
     /width:\s*(100%|calc\(100%)/.test(rule) || /flex:\s*1/.test(rule), rule);
  /* The old rule's whole sizing was min-width:200px — a box that stayed narrow
     whatever cell it opened in, and a floor like that also stops a filling box
     from shrinking back on a narrow column. Padding needs no box-sizing of its
     own here: the sheet sets border-box on everything at the top. */
  ck('…and the fixed narrow floor it used to have cannot hold it open',
     !/min-width:\s*200px/.test(rule) || /min-width:\s*0/.test(rule), rule);

  /* iOS zooms the whole page in when a text control smaller than 16px takes
     the focus, and never zooms back out: renaming one item left the board at
     a magnification the person then had to pinch their way out of. 16px is
     the threshold, and it belongs to the phone alone — a 16px editor on a
     desktop row would be bigger than every name around it. */
  const phone=mediaBlocks(css).filter(b=>/max-width/.test(b.cond));
  const zoomSafe=phone.filter(b=>/\.title-edit[^{}]*\{[^}]*font-size:\s*16px/.test(b.body));
  ck('on a phone the rename box is 16px, so opening it does not zoom the board in',
     zoomSafe.length>0, 'no phone media block raises .title-edit to 16px');
  ck('…and 16px is the phone\'s alone — the row elsewhere keeps the size of the text around it',
     /font-size:\s*14px/.test(rule) && !/font-size:\s*16px/.test(rule), rule);

  const cssGrows=/field-sizing:\s*content/.test(rule);
  const boxH=el=>parseInt(el.style.height||'',10) || (el.rows?el.rows*LINE:0);
  const s=scene({title:'שם קצר'});
  const h1=boxH(s.editor());
  ck('the box opens at the height its name needs', h1>0||cssGrows, s.editor().style.height);
  s.type('שורה\nשורה\nשורה');
  const h3=boxH(s.editor());
  ck('…and grows as the name does, instead of scrolling inside a fixed box',
     h3>h1||cssGrows, h1+' → '+h3);
  s.type('שורה');
  ck('…and gives the room back when it shrinks', boxH(s.editor())<h3||cssGrows,
     h3+' → '+boxH(s.editor()));
}

// ── Enter means done, not a new line ──────────────────────────────────────
{
  const s=scene();
  s.type('שם חדש');
  const ev=s.key('Enter');
  ck('Enter saves the new name', s.saved.length===1 && s.saved[0].value==='שם חדש',
     JSON.stringify(s.saved));
  ck('…through setField, on the title field of this very item',
     s.saved.length===1 && s.saved[0].field==='title' && s.saved[0].id===77,
     JSON.stringify(s.saved));
  ck('…and the browser is stopped from putting a newline in first',
     ev.defaulted===true, 'preventDefault was not called on Enter');
  ck('…so nothing saved carries a line break',
     s.saved.every(x=>!/[\r\n]/.test(String(x.value))), JSON.stringify(s.saved));
}
{
  // a name pasted out of a mail arrives WITH the break already in it
  const s=scene();
  s.type('שורה ראשונה\nשורה שנייה');
  s.key('Enter');
  ck('a name pasted in with a line break is saved as one line',
     s.saved.length===1 && !/[\r\n]/.test(String(s.saved[0].value)),
     JSON.stringify(s.saved));
  ck('…and nothing of it is thrown away',
     s.saved.length===1 && /שורה ראשונה/.test(s.saved[0].value)
                        && /שורה שנייה/.test(s.saved[0].value),
     JSON.stringify(s.saved));
}
{
  const s=scene();
  s.type('  שם עם רווחים  ');
  s.key('Enter');
  ck('spaces around a name are not part of it',
     s.saved.length===1 && s.saved[0].value==='שם עם רווחים', JSON.stringify(s.saved));
}

// ── Escape puts it back ───────────────────────────────────────────────────
{
  const s=scene();
  s.type('טעות');
  s.key('Escape');
  ck('Escape saves nothing', s.saved.length===0, JSON.stringify(s.saved));
  ck('…and the name that was there is back', s.task.title===TITLE, s.task.title);
  ck('…in the very node that was taken out, handlers and all',
     s.cell.children.length===1 && s.cell.children[0]===s.span
     && s.cell.children[0].__isTheOriginal===true,
     s.cell.children.map(c=>c.tagName+'.'+c.className).join(','));
  ck('…and the editor is gone', !s.editor());
}

// ── nothing typed is nothing saved, and the click after it must survive ───
{
  const s=scene();
  s.editor().blur();
  ck('closing the box without typing saves nothing', s.saved.length===0,
     JSON.stringify(s.saved));
  ck('…and puts the ORIGINAL span back rather than re-rendering the board — '
     +'a re-render on blur eats the click that caused it',
     s.cell.children.length===1 && s.cell.children[0]===s.span,
     s.cell.children.map(c=>c.tagName).join(','));
}
{
  const s=scene();
  s.type(TITLE);                      // typed, but the same thing it already said
  s.editor().blur();
  ck('re-typing the same name is also nothing to save', s.saved.length===0,
     JSON.stringify(s.saved));
  ck('…and the same node goes back', s.cell.children[0]===s.span);
}
{
  const s=scene();
  s.type('שם חדש');
  s.editor().blur();
  ck('blur saves what was typed', s.saved.length===1 && s.saved[0].value==='שם חדש',
     JSON.stringify(s.saved));
  const left=s.editor()||s.span;
  fire(left,'blur');                  // the second blur, as the box leaves the DOM
  ck('…once, however many times blur fires on the way out', s.saved.length===1,
     JSON.stringify(s.saved));
}
{
  const s=scene();
  s.type('   ');
  s.key('Enter');
  ck('a name emptied to spaces is refused rather than saved blank',
     s.saved.length===0 && s.cell.children[0]===s.span, JSON.stringify(s.saved));
}

// ── who may open it at all ────────────────────────────────────────────────
{
  const s=scene({editable:false});
  ck('somebody who may not edit the item gets no editor', !s.editor(),
     s.cell.children.map(c=>c.tagName).join(','));
  ck('…and the name stays exactly where it was',
     s.cell.children.length===1 && s.cell.children[0]===s.span);
  ck('…and nothing is saved', s.saved.length===0);
}

// ── the same editor on both kinds of row ──────────────────────────────────
{
  const calls=(src.match(/onclick="titleEdit\(event,/g)||[]).length;
  ck('both an item row and a sub-item row open the same editor', calls>=2, 'call sites: '+calls);
  const sub=/data-sid=/.test(src) && /<span class="item-title editable"[^>]*titleEdit\(event,\$\{sid\}\)/.test(src);
  ck('…the sub-item row among them', sub);
  ck('the name a brand-new item is created with opens in the same editor',
     /titleEdit\(\{currentTarget:span,stopPropagation\(\)\{\}\},\s*id\)/.test(src));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
