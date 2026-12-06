/* «הוסף עמודה משמאל» — a column born beside the one whose menu is open.

   The header "+" has always put a new column at the far end of the table, and
   from there it had to be dragged back to where it was wanted. The column's
   own ⋯ menu now offers to add one to its left — the next column, in a table
   that reads right to left — through a flyout of the common types, with
   «עמודות נוספות» opening the full picker for the rest.

   What is pinned, because each is a way it fails without an error:
     - only a board admin is offered it (anybody else gets a 403 for pressing it);
     - it is on both menus — a custom column's and a built-in column's;
     - every quick type, and the full picker, carry the column it is next to;
     - the created column is moved to exactly one place after that column,
       in the order the table is drawn in, and nowhere else is disturbed;
     - the full picker opened from here is only about the type, so the
       "restore a hidden column" and sub-item lines stay with the header "+".

   Driven by tests/test_column_menu_add_column_left.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`, 'm').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i = src.indexOf('{', m.index), d = 0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index, j+1);} }
  throw new Error('unbalanced: '+name);
}
const konst = name => {
  const m = new RegExp(`^const ${name}\\s*=[\\s\\S]*?;$`, 'm').exec(src);
  if(!m) throw new Error('not found: const '+name);
  return m[0];
};

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+JSON.stringify(x):''))); };

const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function sandbox({role='admin', cols, hidden=[], refuse=false} = {}){
  const env = {pop:null, popClass:null, popAnchor:null, saved:[], orders:[], toasts:[], closed:0};
  const board = {id:5, my_role:role, columns:(cols||[
    {id:'c_a', type:'text', title:'א'},
    {id:'c_b', type:'number', title:'ב'},
  ]).map(c=>({...c})), col_hidden:hidden};
  const sb = {
    st:{board}, Views:{active:null}, esc,
    isSysAdmin:()=>false, formulaIsNumeric:()=>false,
    openCellPop:(a,h,cls)=>{ env.pop=h; env.popClass=cls; env.popAnchor=a; },
    closeCellPops:()=>{ env.closed++; },
    mobileBlocked:()=>false,
    toast:m=>env.toasts.push(m),
    prompt:()=>null,
    builtinLabel:(k,d)=>d,
    BUILTIN_COLS:[{key:'item',label:'פריט'},{key:'status',label:'סטטוס'},{key:'due',label:'תאריך יעד'}],
    // the table's drawn order: item, the built-ins, then customs in col_order
    orderedColumns:()=>{
      const all=[{id:'item'},{id:'status'},{id:'due'},...board.columns.map(c=>({id:c.id}))];
      const order=(board.col_order||[]).map(String);
      if(!order.length)return all;
      const rank=id=>{const i=order.indexOf(String(id));return i<0?1e6:i;};
      return all.map((c,i)=>[c,i]).sort((a,b)=>(rank(a[0].id)-rank(b[0].id))||(a[1]-b[1])).map(x=>x[0]);
    },
    saveColOrder:async ids=>{ env.orders.push(ids); board.col_order=['item',...ids.filter(k=>k!=='item')]; },
    // the server mints an id for the new column
    saveColumns:async next=>{
      if(refuse) return false;     // a 409 — saveColumns toasts and answers false
      env.saved.push(next);
      board.columns=next.map((c,i)=>c.id?c:{...c,id:'c_new'+i});
      return true;
    },
    saveSubOnly:async()=>{},
    openConnectConfig:()=>{ env.connect=true; }, openMirrorConfig:()=>{ env.mirror=true; },
    startColRename:()=>{}, manageStatuses:()=>{}, managePriorities:()=>{}, hideBuiltinCol:()=>{},
  };
  const body = [konst('COLUMN_TYPES'), konst('STATUS_OPTS'), konst('COL_DEFAULTS'), konst('RETYPE_TYPES'),
    konst('ADD_COL_QUICK'), 'let _addColAnchor=null;',
    grab('customColumns'), grab('isBoardAdmin'), grab('addColLeftHTML'), grab('moreColTypesAt'),
    grab('placeColAfter'), grab('addColMenu'), grab('addColumn'), grab('colTypeOptsHTML'),
    grab('colMenu'), grab('builtinColMenu')].join('\n');
  const fns = new Function('sb', `with(sb){ ${body}
    return {addColLeftHTML, moreColTypesAt, placeColAfter, addColMenu, addColumn, colMenu, builtinColMenu}; }`)(sb);
  return Object.assign(env, fns, {board});
}

// a header cell holding a ⋯ button — the button is drawn only on hover, so the
// full picker must be anchored to the cell
const th = {isConnected:true, getBoundingClientRect(){return {}}};
const ev = () => ({stopPropagation(){}, currentTarget:{closest:()=>th}});

// ── who is offered it, and where ──
{
  const s = sandbox();
  s.colMenu(ev(), 'c_a');
  ck('a custom column menu offers «הוסף עמודה משמאל»', s.pop.includes('הוסף עמודה משמאל'), s.pop);
  ck('...as a flyout opened by click as well as hover', /pop-sub[\s\S]*togglePopSub\(event\)[\s\S]*הוסף עמודה משמאל/.test(s.pop));
  const b = sandbox();
  b.builtinColMenu(ev(), 'status');
  ck('a built-in column menu offers it too', b.pop.includes('הוסף עמודה משמאל'), b.pop);
  b.builtinColMenu(ev(), 'item');
  ck('...including the item column, the first one in the table', b.pop.includes("addColumn('status',false,'item')"));
  const e = sandbox({role:'editor'});
  e.colMenu(ev(), 'c_a');
  ck('an editor is not offered it — the server would refuse the column', !e.pop.includes('הוסף עמודה משמאל'), e.pop);
}

// ── the flyout ──
{
  const s = sandbox();
  const html = s.addColLeftHTML('c_a', {closest:()=>th});
  for (const t of ['status','text','people','timeline','date','dropdown','number'])
    ck(`the flyout offers ${t}, placed after the column`, html.includes(`addColumn('${t}',false,'c_a')`), html);
  ck('connect and mirror are not quick types — they open a dialog, not a column',
     !html.includes("addColumn('connect'") && !html.includes("addColumn('mirror'"));
  ck('«עמודות נוספות» opens the full picker with the same position', html.includes("moreColTypesAt('c_a')"), html);
  const odd = s.addColLeftHTML(`x'"<y`, null);
  ck('the column id is escaped where it is written into the menu', !odd.includes(`'x'"<y'`) && odd.includes('x&#39;&quot;&lt;y'));
}

// ── the full picker, opened from the flyout ──
{
  const s = sandbox({hidden:['due']});
  s.addColLeftHTML('c_b', {closest:()=>th});
  s.moreColTypesAt('c_b');
  ck('the full picker opens', s.popClass === 'col-add-pop', s.popClass);
  ck('...anchored to the header cell, not the hover-only ⋯ button', s.popAnchor === th);
  ck('...and every type in it carries the position', s.pop.includes("addColumn('rating',false,'c_b')"), s.pop);
  ck('...without the "restore a hidden column" lines, which belong to the "+"', !s.pop.includes('עמודות מוסתרות'));
  ck('...and without the sub-item configuration line', !s.pop.includes('subColsConfig'));
  s.addColMenu(ev(), false);
  ck('the header "+" still offers what it always did', s.pop.includes('עמודות מוסתרות') && s.pop.includes("addColumn('rating')"), s.pop);
}

// ── the column lands beside the one it was added from ──
const run = async () => {
  {
    const s = sandbox();
    await s.addColumn('status', false, 'status');
    const added = s.board.columns.find(c=>c.id==='c_new2');
    ck('the column is created', !!added && added.type==='status', s.board.columns);
    ck('...and moved to directly after the column it was added from',
       JSON.stringify(s.orders.at(-1)) === JSON.stringify(['item','status','c_new2','due','c_a','c_b']), s.orders);
  }
  {
    const s = sandbox();
    s.board.col_order = ['item','c_b','status','due','c_a'];
    await s.addColumn('text', false, 'c_b');
    ck('placement follows the order the table is drawn in, not the list the columns are stored in',
       JSON.stringify(s.orders.at(-1)) === JSON.stringify(['item','c_b','c_new2','status','due','c_a']), s.orders);
  }
  {
    const s = sandbox();
    await s.addColumn('text', false, 'c_b');
    ck('added after the last column, it is simply last', s.orders.at(-1).at(-1) === 'c_new2', s.orders);
  }
  {
    const s = sandbox();
    await s.addColumn('text');
    ck('the header "+" does not touch the order', s.orders.length === 0, s.orders);
  }
  {
    const s = sandbox({refuse:true});
    await s.addColumn('text', false, 'c_a');
    ck('a refused column is not placed', s.orders.length === 0, s.orders);
  }
  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
};
run();
