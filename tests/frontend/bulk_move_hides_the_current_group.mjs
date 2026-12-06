/* The selection bar's "העברה → קבוצה" leaves out the group the ticked items
   are already in.

   The item's own ⋯ menu always did; the bar offered every group, so the
   group the items sat in was a choice that did nothing but answer
   "כבר בקבוצה". The rule pinned here is the one that keeps it honest for a
   mixed selection: a group is left out only when EVERY ticked item is in it.
   With items from two groups ticked, each group is still where some of them
   would go, so both stay.

   Driven by tests/test_bulk_move_hides_the_current_group.py. */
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

const ROWS = [
  {id:1, group_id:10, title:'א'}, {id:2, group_id:10, title:'ב'},
  {id:3, group_id:20, title:'ג'},
  {id:4, group_id:10, parent_id:1, title:'תת'},
];
function menuFor(selected, groups=[{id:10,name:'פתוחות'},{id:20,name:'בטיפול'},{id:30,name:'סגורות'}]){
  let html=null, toasted=null;
  const sb = {
    st:{selected:new Set(selected), board:{id:1, groups}, boards:[]},
    esc:s=>String(s),
    findAnyTask:id=>ROWS.find(r=>r.id===id),
    openCellPop:(_a,h)=>{ html=h; },
    toast:m=>{ toasted=m; },
  };
  new Function('sb', `with(sb){ ${grab('_selectedTopItems')}\n${grab('bulkMoveMenu')}
    bulkMoveMenu({stopPropagation(){}, currentTarget:{}}); }`)(sb);
  return {html, toasted};
}
const offers = (html, gid) => html.includes(`bulkMoveToGroup(event,${gid})`);

{
  const {html} = menuFor([1,2]);
  ck('items all in one group are not offered that group', !offers(html, 10), html);
  ck('...and are offered every other group', offers(html, 20) && offers(html, 30), html);
}
{
  const {html} = menuFor([1,3]);
  ck('items from two groups are offered both — each is a destination for some of them',
     offers(html, 10) && offers(html, 20) && offers(html, 30), html);
}
{
  const {html} = menuFor([1,4]);
  ck('a ticked sub-item does not count as being in a group of its own', !offers(html, 10) && offers(html, 20), html);
}
{
  const {html} = menuFor([3], [{id:20,name:'בטיפול'}]);
  ck('a board with no other group says so instead of offering the one the item is in',
     !offers(html, 20) && html.includes('אין קבוצה אחרת בלוח'), html);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
