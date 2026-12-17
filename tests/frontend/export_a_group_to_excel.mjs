/* "ייצוא קבוצה לאקסל" in a group's ⋯ menu.

   Pinned, by running the real groupMenu and exportGrid out of index.html
   against stubs (no DOM, no browser):
     · the menu offers «ייצוא קבוצה לאקסל» → exportBoardExcel(<that group>) to
       whoever holds the export_excel capability, and not to whoever does not
       (the server refuses them anyway — see guest_cannot_take_data_out);
     · exportGrid(<group>) is the sheet of that one group: its header row and
       its items, none of the other group's;
     · exportGrid() with no group is still the whole board;
     · exportBoardExcel names the group to the server (group_id).
   Driven by tests/test_export_a_group_to_excel.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
}
let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

// ── the menu ────────────────────────────────────────────────────────────────
const env = {cap:true, popHtml:''};
const st = {board:{id:7, my_role:'admin', groups:[{id:42,name:'נוהל הצעת מחיר'},{id:43,name:'ארכיון'}]}};
const menuStubs = {
  st, isBoardAdmin:()=>true, hasCap:k=>k==='export_excel'&&env.cap,
  openCellPop:(a,html)=>{ env.popHtml=html; return {querySelector:()=>null}; },
  closeCellPops:()=>{}, togglePopSub:()=>{},
};
const mn = Object.keys(menuStubs);
const M = new Function(...mn, grab('groupMenu')+'\nreturn {groupMenu};')(...mn.map(k=>menuStubs[k]));
const click = ()=>({stopPropagation(){}, currentTarget:{}});

M.groupMenu(click(), 42);
ck('the group menu offers «ייצוא קבוצה לאקסל» → exportBoardExcel(42)',
   /exportBoardExcel\(42\)"[^>]*>[^]*?ייצוא קבוצה לאקסל</.test(env.popHtml), env.popHtml);
env.cap = false;
M.groupMenu(click(), 42);
ck('…and not to someone who may not export', !/exportBoardExcel/.test(env.popHtml));

// ── the grid ────────────────────────────────────────────────────────────────
const groups = [
  {id:42, name:'נוהל הצעת מחיר', color:'#fdab3d', tasks:[{id:1,title:'חוזה מטה יהודה'}]},
  {id:43, name:'ארכיון', color:'#c4c4c4', tasks:[{id:2,title:'חוזה ישן'}]},
];
const COLS=[{kind:'builtin', key:'item'}];
const gridStubs = {
  st, groupsOf:()=>groups, orderedColumns:()=>COLS, subColumns:()=>[],
  exportable:c=>c, sortedSubs:x=>x, subColLabel:()=>'פריט',
  exportCell:(c,t)=>t.title,
};
const gn = Object.keys(gridStubs);
const G = new Function(...gn, grab('exportGrid')+'\nreturn {exportGrid};')(...gn.map(k=>gridStubs[k]));

const one = G.exportGrid(42).rows;
ck('the group\'s sheet holds its header and its item',
   one.length===2 && one[0].group && one[0].cells[0]==='נוהל הצעת מחיר' && one[1].cells[0]==='חוזה מטה יהודה',
   JSON.stringify(one));
ck('…and nothing of the other group', !JSON.stringify(one).includes('חוזה ישן'));
const all = G.exportGrid().rows;
ck('with no group the sheet is still the whole board', all.length===4, JSON.stringify(all));

// ── the request ─────────────────────────────────────────────────────────────
const exp = grab('exportBoardExcel');
ck('the export names the group to the server', /group_id:onlyGid/.test(exp));
ck('…and builds the grid of that group', /exportGrid\(onlyGid\)/.test(exp));

console.log(`\n${pass} passed, ${fail} failed`);
if(fail) process.exit(1);
