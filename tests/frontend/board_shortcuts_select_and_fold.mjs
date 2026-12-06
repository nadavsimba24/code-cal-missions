/* Ctrl+A ticks every item on the board, Ctrl+G folds or unfolds every group.

   The real BoardKeys object is lifted out of index.html and run against a
   stand-in DOM. What is pinned is the edge of each shortcut as much as the
   shortcut: inside a field, or with a dialog open, or off the table view,
   Ctrl+A must stay the browser's own — taking it over there would swallow
   "select this text" in every input in the product.
   Driven by tests/test_board_shortcuts_select_and_fold.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

let pass=0,fail=0; const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

const m=/const BoardKeys=\{[\s\S]*?\n\};/.exec(src);
ck('BoardKeys is in the page', !!m);
const listener=/document\.addEventListener\('keydown',e=>\{[\s\S]*?\n\}\);/.exec(src)[0];
ck('the one keydown listener hands the key to it', /BoardKeys\.key\(e\)/.test(listener));

/* ---- a stand-in board: two groups, one row this person may not edit ---- */
const cls=(init=[])=>{ const s=new Set(init); return {contains:c=>s.has(c), add:c=>s.add(c), remove:c=>s.delete(c), toggle:(c,on)=>on?s.add(c):s.delete(c)}; };
const mkRow=id=>({dataset:{tid:String(id)}, classList:cls(), box:{checked:false}, querySelector(){return this.box;}});
const rows=[1,2,3].map(mkRow);
const heads=[{classList:cls()},{classList:cls(['collapsed'])}];
const modal={classList:cls()};
const st={board:{id:1}, view:'table', selected:new Set()};
const groups=[{id:1,tasks:[{id:1},{id:2}]},{id:2,tasks:[{id:3},{id:4,locked:true}]}];
const document={
  getElementById:id=>id==='modal'?modal:null,
  querySelector:s=>s==='#view .group-head'?heads[0]:null,
  querySelectorAll:s=>s==='#view .group-head'?heads:s==='#view tr[data-tid]'?rows:[],
};
let cleared=0, bars=0;
const BoardKeys=new Function('st','document','groupsOf','groupSelectable','clearSelection','renderSelBar','syncGroupChecks','foldGroup',
  m[0]+'\nreturn BoardKeys;')(
  st, document, ()=>groups, g=>g.tasks.filter(t=>!t.locked),
  ()=>{ cleared++; st.selected.clear(); }, ()=>{bars++;}, ()=>{},
  (h,shut)=>h.classList.toggle('collapsed',shut));

const press=(key,o={})=>{ const e={key, code:'Key'+key.toUpperCase(), ctrlKey:true, metaKey:false, altKey:false, shiftKey:false,
  defaultPrevented:false, target:{tagName:'DIV'}, prevented:false, preventDefault(){this.prevented=true;}, ...o}; BoardKeys.key(e); return e; };

/* ---- Ctrl+A ---- */
let e=press('a');
ck('Ctrl+A is taken from the browser on the board', e.prevented);
ck('every editable item is selected', [1,2,3].every(i=>st.selected.has(i)) && st.selected.size===3, [...st.selected].join());
ck('…not the one she may not edit', !st.selected.has(4));
ck('the rows are painted ticked', rows.every(r=>r.classList.contains('row-sel')&&r.box.checked));
ck('the bulk bar is told', bars>0);
press('a');
ck('pressed again with all of it ticked, it clears', cleared===1 && st.selected.size===0);
e=press('a',{key:'ש'});
ck('a Hebrew layout still reaches it through e.code', e.prevented && st.selected.size===3);
st.selected.clear();
e=press('a',{metaKey:true,ctrlKey:false});
ck('Cmd+A on a Mac does the same', e.prevented && st.selected.size===3);
st.selected.clear();

/* ---- where Ctrl+A stays the browser's ---- */
e=press('a',{target:{tagName:'INPUT'}});
ck('inside a field it selects the text, not the board', !e.prevented && st.selected.size===0);
e=press('a',{target:{tagName:'DIV',isContentEditable:true}});
ck('…and inside an editable cell', !e.prevented);
modal.classList.add('open'); e=press('a'); modal.classList.remove('open');
ck('with a dialog open the board is not in front of her', !e.prevented && st.selected.size===0);
st.view='kanban'; e=press('a'); st.view='table';
ck('off the table view there are no rows to tick', !e.prevented);
e=press('a',{ctrlKey:false});
ck('a plain "a" is typing, not a shortcut', !e.prevented);
e=press('a',{shiftKey:true});
ck('Ctrl+Shift+A is left alone', !e.prevented);

/* ---- Ctrl+G ---- */
e=press('g');
ck('Ctrl+G is taken from the browser on the board', e.prevented);
ck('one group open → every group folds', heads.every(h=>h.classList.contains('collapsed')));
press('g');
ck('all shut → every group unfolds', heads.every(h=>!h.classList.contains('collapsed')));
e=press('g',{target:{tagName:'TEXTAREA'}});
ck('inside a field it does nothing', !e.prevented && heads.every(h=>!h.classList.contains('collapsed')));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
