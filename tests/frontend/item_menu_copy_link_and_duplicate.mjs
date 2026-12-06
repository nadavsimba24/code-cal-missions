/* The item row's ⋯ menu: «העתק קישור לפריט» and «שכפל פריט».

   The sub-item menu has offered both for a while; the item's own menu offered
   only "העבר" and "מחק", so copying a link to a task meant opening it first,
   and duplicating one meant ticking it and going through the bulk bar — which
   puts the copy at the foot of the group.

   Pinned here, because each fails without an error:
     - the link copied is the item's own URL (itemUrl), and copying changes
       nothing, so it is offered to anybody who can open the menu;
     - «שכפל פריט» is gated like moving — an assigned_editor edits the row but
       may not add items to the board;
     - the copy goes through POST /api/tasks/{id}/duplicate (which places it
       below the original and carries its permissions), not the bulk path;
     - it is drawn directly under the original, the rows below it move down a
       place, and the group count grows by one;
     - a refused duplicate draws nothing and says why.

   The server side is pinned by
   tests/test_a_sub_item_menu_duplicates_moves_and_inserts_below.py.
   Driven by tests/test_item_menu_copy_link_and_duplicate.py. */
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

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+JSON.stringify(x):''))); };
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function sandbox({mayBoard=true, refuse=null} = {}){
  const env = {pop:null, copied:null, toasts:[], calls:[], counts:{}, renders:0};
  const rows = [
    {id:1, group_id:10, position:0, title:'א'},
    {id:2, group_id:10, position:1, title:'ב'},
    {id:3, group_id:10, position:2, title:'ג'},
    {id:4, group_id:20, position:0, title:'ד'},
  ];
  const sb = {
    st:{board:{id:9, my_role:'editor', groups:[{id:10,name:'g1'},{id:20,name:'g2'}]}, boards:[]},
    window:{}, esc,
    findAnyTask:id=>rows.find(r=>r.id===id),
    canEditItem:()=>true,
    boardMayEdit:()=>mayBoard,
    openCellPop:(_a,h)=>{ env.pop=h; },
    closeCellPops:()=>{},
    loadedRows:()=>rows,
    itemUrl:id=>'https://x/item/'+id,
    copyToClipboard:(t,done)=>{ env.copied=t; done&&done(); },
    toast:m=>env.toasts.push(m),
    bumpGroupCount:(g,d)=>{ env.counts[g]=(env.counts[g]||0)+d; },
    renderView:()=>{ env.renders++; },
    api:async(url,opt)=>{
      env.calls.push({url, method:opt&&opt.method});
      if(refuse) throw {status:403, detail:refuse};
      return {id:99, group_id:10, position:2, title:'ב (עותק)'};
    },
  };
  const body = [grab('itemRowMenu'), grab('copyItemLink'), grab('duplicateItem')].join('\n');
  const fns = new Function('sb', `with(sb){ ${body}
    return {itemRowMenu, copyItemLink, duplicateItem}; }`)(sb);
  return Object.assign(env, fns, {rows});
}
const ev = () => ({preventDefault(){}, stopPropagation(){}, currentTarget:{}});

// ── the menu ──
{
  const s = sandbox();
  s.itemRowMenu(ev(), 2);
  ck('the item menu offers «העתק קישור לפריט»', s.pop.includes('העתק קישור לפריט') && s.pop.includes('copyItemLink(event,2)'), s.pop);
  ck('the item menu offers «שכפל פריט»', s.pop.includes('שכפל פריט') && s.pop.includes('duplicateItem(event,2)'), s.pop);
  ck('...and still offers moving and deleting', s.pop.includes('העבר') && s.pop.includes('deleteItem(event,2)'));
  const a = sandbox({mayBoard:false});
  a.itemRowMenu(ev(), 2);
  ck('someone who may not change the board still gets the link', a.pop.includes('copyItemLink(event,2)'), a.pop);
  ck('...but is not offered the duplicate the server would refuse', !a.pop.includes('duplicateItem'), a.pop);
}

// ── the link ──
{
  const s = sandbox();
  s.copyItemLink(ev(), 3);
  ck('the link copied is the item\'s own address', s.copied === 'https://x/item/3', s.copied);
  ck('...and says so', s.toasts.includes('הקישור הועתק'), s.toasts);
}

const run = async () => {
  {
    const s = sandbox();
    await s.duplicateItem(ev(), 2);
    ck('the copy goes through the item\'s own /duplicate', s.calls.length===1 && s.calls[0].url==='/api/tasks/2/duplicate' && s.calls[0].method==='POST', s.calls);
    ck('the copy is drawn directly under the original', s.rows.map(r=>r.id).join(',') === '1,2,99,3,4', s.rows.map(r=>r.id));
    const pos = id => s.rows.find(r=>r.id===id).position;
    ck('...one place below it, where the server put it', pos(99) === 2, pos(99));
    ck('the row that was below moves down a place', pos(3) === 3, pos(3));
    ck('rows above, and other groups, keep their place', pos(1)===0 && pos(2)===1 && pos(4)===0);
    ck('the group is one item bigger', s.counts[10] === 1, s.counts);
    ck('the board is redrawn and the copy announced', s.renders===1 && s.toasts.includes('הפריט שוכפל'), s.toasts);
  }
  {
    const s = sandbox({refuse:'אין הרשאה'});
    await s.duplicateItem(ev(), 2);
    ck('a refused duplicate draws nothing', s.rows.length === 4 && s.renders === 0, s.rows.length);
    ck('...and says what the server said', s.toasts.includes('אין הרשאה'), s.toasts);
    await s.duplicateItem(ev(), 2);
    ck('...and does not leave the double-submit guard stuck', s.calls.length === 2, s.calls.length);
  }
  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
};
run();
