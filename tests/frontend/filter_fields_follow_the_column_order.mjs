/* The filter offers the board's columns in the order the board draws them.

   advFields() is the one list both the toolbar's filter panel and the
   advanced builder are built from, and it came out built-ins first and then
   the custom columns in the order they were CREATED. A column added to the
   board and dragged to second place was still offered last — the filter and
   the board disagreed about what the board looks like.

   Pinned: col_order decides; "שם הפריט" stays first whatever col_order says,
   because a new rule starts on advFields()[0]; a column col_order does not
   name keeps its place after the named ones; a board with no col_order keeps
   the old order.

   "קבוצה" (group) comes second, straight after the name, on every board: it
   is not a column, so col_order never names it, and the item's group is the
   cut people reach for first ("only the groups נוהל הצעת מחיר and …").

   Driven by tests/test_advanced_filter.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const from = src.indexOf('const ADV_KINDS = {');
const to   = src.indexOf('const IS_ITEM_ID=');
if(from<0||to<0||to<from) throw new Error('the advanced-filter engine is no longer where this can read it');
const engine = src.slice(from, to);

const COLUMNS = [
  {id:'c_old', title:'ישנה',  type:'text'},
  {id:'c_num', title:'מספר',  type:'number'},
  {id:'c_new', title:'חדשה',  type:'text'},     // created last
];
const st = {board:{columns:COLUMNS, tasks:[], col_order:[]}};
const {advFields} = new Function('st','meId','customColumns','boardStatusList','boardPriorityList',
  'boardPeople','statusColOpts','statusKeyOf','priorityKeyOf',
  engine + `\n  return {advFields};`)(
  st, ()=>1, ()=>COLUMNS, ()=>[], ()=>[], ()=>[], ()=>[], x=>x, x=>x);

let fails = 0;
function check(label, order, want){
  st.board.col_order = order;
  const got = advFields().map(f=>f.id).join(',');
  const ok = got === want.join(',');
  console.log(`${ok?'ok  ':'FAIL'} ${label}${ok?'':`\n     got  ${got}\n     want ${want.join(',')}`}`);
  if(!ok) fails++;
}

check('a board with no column order keeps the old one', [],
  ['title','group','status','priority','assignees','due','c_old','c_num','c_new']);
check('a new column dragged to second place is offered second',
  ['item','c_new','assignees','status','priority','due','c_old','c_num'],
  ['title','group','c_new','assignees','status','priority','due','c_old','c_num']);
check('the item name stays first even where the order puts it elsewhere',
  ['c_num','item','due','c_old','c_new','status','priority','assignees'],
  ['title','group','c_num','due','c_old','c_new','status','priority','assignees']);
check('a column the order does not name comes after the named ones, in its own place',
  ['item','c_num','status'],
  ['title','group','c_num','status','priority','assignees','due','c_old','c_new']);

/* …and under the names the board gives them. A board that renamed its
   built-ins (col_labels) offered "אחראים" and "שם הפריט" in the filter — a
   column the board does not show — while the one people know by its board
   name seemed to be missing. */
st.board.col_order = [];
st.board.col_labels = {item: 'שם הלקוח', assignees: 'רכזת', due: 'מועד יעד'};
{
  const got = Object.fromEntries(advFields().map(f => [f.id, f.label]));
  const ok = got.title === 'שם הלקוח' && got.assignees === 'רכזת' && got.due === 'מועד יעד'
          && got.status === 'סטטוס' && got.c_old === 'ישנה';
  console.log(`${ok ? 'ok  ' : 'FAIL'} the filter offers renamed columns under the board\u2019s names${ok ? '' : '  got ' + JSON.stringify(got)}`);
  if(!ok) fails++;
}
st.board.col_labels = {};

process.exit(fails ? 1 : 0);
