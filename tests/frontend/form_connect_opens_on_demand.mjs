/* A connect question's list opens only when it is asked for.

   "שתפתח רשימה לבחירת ערך רק אם לוחצים על השדה או מתחילים להזין ערך לטובת
   חיפוש". The list of the linked board's items stood open under every connect
   question — a customer board of three hundred names was three hundred rows
   in the middle of the form before anybody reached the question.

   Pinned here:
   - the list is drawn shut, and the box says it is a combobox that is shut;
   - a click, a focus or typing in the box opens it; ↓ opens it and steps
     into the first row still shown;
   - Esc shuts it, and so does leaving the question — but not moving from the
     box to a row of its own list;
   - choosing the one item a single-choice question takes, by click or tap,
     shuts it, clears the search, shows the choice as a chip and puts the
     cursor back in the box; by arrow keys it stays open (arrows choose as
     they move), and Enter or Esc on a row ends it; ticking one of several
     keeps it open;
   - a chip's × takes the choice back (to "ללא" where there is one) and
     puts the cursor in the box without opening the list;
   - the CSS really shuts it: no min-height left standing, rows hidden so
     Tab cannot reach them, the "nothing found" note hidden with it;
   - the page pointing at a blank required question focuses the list, which
     opens it and hands the cursor to the search box;
   - the builder's canvas (not live) wires none of it — nothing there opens.
   Driven by tests/test_form_connect_opens_on_demand.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const PAPER = fs.readFileSync(path.join(ROOT, 'frontend', 'form-paper.js'), 'utf8');
const PUB = fs.readFileSync(path.join(ROOT, 'frontend', 'public-form.html'), 'utf8');
const IDX = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:''))); };

/* A small element tree: enough for the connect methods and nothing more. */
let focused=null;
class El{
  constructor(tag,cls='',attrs={}){ this.tag=tag; this.cls=new Set(cls.split(' ').filter(Boolean));
    this.attrs={...attrs}; this.kids=[]; this.parent=null; this.style={}; this.checked=false;
    this.value=attrs.value||''; this.type=attrs.type||''; this.disabled=false; this._text=''; }
  get classList(){ const s=this.cls; return {add:c=>s.add(c),remove:c=>s.delete(c),contains:c=>s.has(c)}; }
  setAttribute(k,v){ this.attrs[k]=String(v); } getAttribute(k){ return k in this.attrs?this.attrs[k]:null; }
  appendChild(k){ k.parent=this; this.kids.push(k); return k; }
  get textContent(){ return this._text+this.kids.map(k=>k.textContent).join(''); }
  set textContent(v){ this._text=String(v); this.kids=[]; }
  get id(){ return this.attrs.id||''; }
  contains(o){ for(let e=o;e;e=e.parent) if(e===this) return true; return false; }
  matches(sel){
    if(sel.startsWith('.')) return this.cls.has(sel.slice(1));
    const m=/^(\.[\w-]+) (\w+)(?::checked)?$/.exec(sel);
    return false;
  }
  closest(sel){ for(let e=this;e;e=e.parent) if(e.cls.has(sel.slice(1))) return e; return null; }
  all(){ const out=[]; const w=n=>n.kids.forEach(k=>{out.push(k);w(k);}); w(this); return out; }
  querySelector(sel){ return this.querySelectorAll(sel)[0]||null; }
  querySelectorAll(sel){
    const a=this.all();
    if(sel==='input:checked') return a.filter(e=>e.tag==='input'&&e.checked);
    if(sel==='input[value=""]') return a.filter(e=>e.tag==='input'&&e.value==='');
    if(sel==='.fv-opt input') return a.filter(e=>e.tag==='input'&&e.parent&&e.parent.cls.has('fv-opt'));
    if(sel==='.fv-opt[data-l]') return a.filter(e=>e.cls.has('fv-opt')&&e.getAttribute('data-l')!=null);
    if(sel.startsWith('.')) return a.filter(e=>e.cls.has(sel.slice(1)));
    throw new Error('selector not handled: '+sel);
  }
  focus(){ focused=this; if(this.onfocus) this.onfocus(); }
}
const byId={};
const document={
  getElementById:id=>byId[id]||null,
  createElement:tag=>new El(tag),
};
const FormPaper=new Function('document', PAPER+'\nreturn FormPaper;')(document);

/* One question, built the way connectHTML lays it out. */
function question({multi=false, required=false}={}){
  for(const k in byId) delete byId[k];
  const wrap=new El('div','fv-connect');
  const sel=wrap.appendChild(new El('div','fv-cx-sel'));
  const inp=wrap.appendChild(new El('input','fv-in fv-cx-q',{'aria-controls':'fa-7','aria-expanded':'false',type:'search'}));
  inp.onfocus=()=>FormPaper.openConnect(inp);   // as the markup wires it
  const list=wrap.appendChild(new El('div','fv-in fv-multi fv-cx-list fv-cx-shut',{id:'fa-7'}));
  const none=wrap.appendChild(new El('div','fv-cx-empty',{id:'fa-7-none'}));
  byId['fa-7']=list; byId['fa-7-none']=none;
  const row=(label,value)=>{
    const l=list.appendChild(new El('label','fv-opt',{'data-l':label.toLowerCase()}));
    const i=l.appendChild(new El('input','',{type:multi?'checkbox':'radio',value:String(value)}));
    l._text=' '+label; return i;
  };
  const blank=(!multi&&!required)?row('ללא',''):null;
  if(blank){ blank.parent.attrs['data-l']=undefined; delete blank.parent.attrs['data-l']; }
  const a=row('עיריית חיפה',91), b=row('עיריית תל אביב',92);
  return {wrap,sel,inp,list,blank,a,b};
}
const isOpen=q=>!q.list.cls.has('fv-cx-shut') && q.inp.getAttribute('aria-expanded')==='true';

// ── the markup ───────────────────────────────────────────────────────────
{
  const c={id:7,label:'לקוח',type:'connect',multiple:false,
           options:[{value:91,label:'עיריית חיפה'},{value:92,label:'עיריית תל אביב'}]};
  const live=FormPaper.connectHTML(c,{editable:false},true);
  ck('the list is drawn shut', /class="fv-in fv-multi fv-cx-list fv-cx-shut"/.test(live));
  ck('the box is a combobox that says it is shut', /role="combobox"/.test(live) && /aria-expanded="false"/.test(live));
  ck('a click, a focus and typing in the box all open it',
     /onfocus="FormPaper.openConnect\(this\)"/.test(live) && /onclick="FormPaper.openConnect\(this\)"/.test(live)
     && /oninput="FormPaper.openConnect\(this\);FormPaper.filterConnect\(this\)"/.test(live));
  ck('the chosen items have a place above the box', /<div class="fv-cx-sel" id="fa-7-sel"/.test(live)
     && live.indexOf('fv-cx-sel') < live.indexOf('fv-cx-q'));
  ck('leaving the question is listened for', /onfocusout="FormPaper.leaveConnect\(this,event\)"/.test(live));
  const canvas=FormPaper.connectHTML(c,{editable:true},false);
  ck('the builder\'s canvas wires none of it', !/openConnect|leaveConnect|pickedConnect/.test(canvas), canvas.slice(0,300));
}

// ── opening and shutting ────────────────────────────────────────────────
{
  const q=question();
  ck('it starts shut', !isOpen(q));
  FormPaper.openConnect(q.inp);
  ck('a click or focus in the box opens it', isOpen(q));
  FormPaper.keyConnect(q.inp,{key:'Escape',preventDefault(){}});
  ck('Esc shuts it', !isOpen(q));
  q.inp.value='תל'; FormPaper.openConnect(q.inp); FormPaper.filterConnect(q.inp);
  ck('typing opens it, narrowed to what was typed', isOpen(q) && q.a.parent.style.display==='none' && q.b.parent.style.display==='');
  FormPaper.leaveConnect(q.wrap,{relatedTarget:q.b});
  ck('moving from the box to a row of its own list keeps it open', isOpen(q));
  FormPaper.leaveConnect(q.wrap,{relatedTarget:null});
  ck('leaving the question shuts it', !isOpen(q));
  let prevented=false;
  FormPaper.keyConnect(q.inp,{key:'ArrowDown',preventDefault(){prevented=true;}});
  // "ללא" is not narrowed by a search, so it is the first row still shown
  ck('↓ opens it and steps into the first row still shown', isOpen(q) && focused===q.blank && prevented, focused&&focused.value);
  let sent=false;
  FormPaper.keyConnect(q.inp,{key:'Enter',preventDefault(){sent=true;}});
  ck('Enter in the box still does not submit the form', sent);
}

// ── choosing ─────────────────────────────────────────────────────────────
{
  const q=question();
  q.inp.value='חיפה'; FormPaper.openConnect(q.inp); FormPaper.filterConnect(q.inp);
  q.list._ptr=true;                         // the row's mousedown, as wired
  q.a.checked=true; FormPaper.pickedConnect(q.list,{target:q.a});
  ck('choosing the one item by click shuts the list', !isOpen(q));
  ck('…clears the search, so it opens whole next time', q.inp.value==='' && q.b.parent.style.display==='');
  ck('…shows the choice as a chip', q.sel.kids.length===1 && q.sel.textContent.includes('עיריית חיפה'), q.sel.textContent);
  ck('…and puts the cursor back in the box without opening it again', focused===q.inp && !isOpen(q));
  FormPaper.openConnect(q.inp);
  const x=q.sel.kids[0].kids[1]; x.onclick();
  FormPaper.shutConnect(q.inp);
  focused=null; x.onclick();
  ck('the chip\'s × takes the choice back', !q.a.checked && q.sel.kids.length===0);
  ck('…to "ללא", as a fresh question starts', q.blank && q.blank.checked);
}
{
  const q=question(); const x={key:'',preventDefault(){}};
  q.a.checked=true; q.sel.kids.length||FormPaper.drawConnectChosen(q.list);
  const chip=q.sel.kids[0].kids[1]; focused=null; chip.onclick();
  ck('after a chip\'s × the cursor is in the box, and the list stays shut', focused===q.inp && !isOpen(q));
  FormPaper.openConnect(q.inp);
  FormPaper.keyList(q.list,{key:'ArrowDown',preventDefault(){}});
  q.b.checked=true; FormPaper.pickedConnect(q.list,{target:q.b});
  ck('an arrow key that chooses as it moves leaves the list open', isOpen(q));
  let stop=false; FormPaper.keyList(q.list,{key:'Enter',preventDefault(){stop=true;}});
  ck('Enter on a row ends the question, without submitting the form', !isOpen(q) && stop && focused===q.inp);
  FormPaper.openConnect(q.inp); q.inp._quiet=false; FormPaper.openConnect(q.inp);
  FormPaper.keyList(q.list,{key:'Escape',preventDefault(){}});
  ck('Esc on a row shuts it too', !isOpen(q));
  q.inp.value='זזז'; FormPaper.openConnect(q.inp); FormPaper.filterConnect(q.inp);
  FormPaper.leaveConnect(q.wrap,{relatedTarget:null});
  ck('a search walked away from is forgotten', q.inp.value==='' && q.a.parent.style.display==='');
}

// ── the CSS really shuts it, on the page and in the builder's preview ────
for(const [where,src] of [['the public page',PUB],['the builder',IDX]]){
  const rule=(/\.fv-cx-list\.fv-cx-shut\{([^}]*)\}/.exec(src)||[])[1]||'';
  ck(`${where}: a shut list has no height left — min-height too, which .fv-in sets`,
     /max-height:0/.test(rule) && /min-height:0/.test(rule), rule);
  ck(`${where}: its rows are hidden, so Tab and a click cannot reach them`,
     /\.fv-cx-list\.fv-cx-shut>\*\{visibility:hidden\}/.test(src));
  ck(`${where}: "לא נמצאו פריטים" goes with it`, /\.fv-cx-shut~\.fv-cx-empty\{display:none\}/.test(src));
}
{
  const phone=(/@media\(max-width:480px\)\{([\s\S]*?)\n\}/.exec(PUB)||[])[1]||'';
  ck('on a phone a chip\'s × is a 44px touch target', /\.fv-cx-x\{min-width:44px;min-height:44px\}/.test(phone));
}
{
  const q=question({multi:true});
  FormPaper.openConnect(q.inp);
  q.a.checked=true; FormPaper.pickedConnect(q.list,{target:q.a});
  q.b.checked=true; FormPaper.pickedConnect(q.list,{target:q.b});
  ck('ticking one of several keeps the list open', isOpen(q));
  ck('…with a chip for each', q.sel.kids.length===2, q.sel.textContent);
  ck('a chip names the item through its text, never as markup',
     q.sel.kids.every(k=>k.kids[0]._text && !k.kids[0].innerHTML));
}

// ── the page pointing at a blank required question ─────────────────────
{
  const q=question({required:true});
  ck('a required single choice has no "ללא"', !q.blank);
  q.inp.onfocus=null;   // the hand-off itself is what is checked here
  FormPaper.openConnect(q.list);
  ck('focusing the list opens it and hands the cursor to the box', isOpen(q) && focused===q.inp);
  q.inp.disabled=true; FormPaper.shutConnect(q.inp); FormPaper.openConnect(q.inp);
  ck('a disabled box opens nothing', !isOpen(q));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
