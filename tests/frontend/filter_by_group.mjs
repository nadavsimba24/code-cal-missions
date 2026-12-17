/* The advanced filter offers "קבוצה" (group): right after the item name, its
   values are the board's groups (id as the value, name and colour shown), a
   row is read by its group_id, and a group deleted since the filter was saved
   stays as a value that says it is gone.

   Driven by tests/test_filter_by_group.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const from = src.indexOf('const ADV_KINDS = {');
const to   = src.indexOf('const IS_ITEM_ID=');
if(from<0||to<0||to<from) throw new Error('the advanced-filter engine is no longer where this can read it');
const engine = src.slice(from, to);

const COLUMNS = [{id:'c_txt', title:'הערה', type:'text'}];
const st = {board:{columns:COLUMNS, tasks:[], col_order:[],
  groups:[{id:11,name:'נוהל הצעת מחיר',color:'#fdab3d'},{id:12,name:'חוזים פעילים',color:'#00c875'}]}};
const {advFields, advChoices, advCell, advKnownField} = new Function('st','meId','customColumns',
  'boardStatusList','boardPriorityList','boardPeople','statusColOpts','statusKeyOf','priorityKeyOf',
  engine + `\n  return {advFields, advChoices, advCell, advKnownField};`)(
  st, ()=>1, ()=>COLUMNS, ()=>[], ()=>[], ()=>[], ()=>[], x=>x, x=>x);

let fails = 0;
const ck = (label, ok, got) => { console.log(`${ok?'ok  ':'FAIL'} ${label}${ok?'':'\n     got '+JSON.stringify(got)}`); if(!ok) fails++; };

const ids = advFields().map(f=>f.id);
ck('קבוצה is offered, straight after the item name', ids[0]==='title' && ids[1]==='group', ids);
const g = advFields().find(f=>f.id==='group');
ck('…and is asked as a status, under the word קבוצה', g && g.kind==='status' && g.label==='קבוצה', g);

const ch = advChoices(g);
ck('its values are the board\'s groups, by id, with their names and colours',
   JSON.stringify(ch)===JSON.stringify([
     {v:'11',label:'נוהל הצעת מחיר',color:'#fdab3d'},{v:'12',label:'חוזים פעילים',color:'#00c875'}]), ch);

const gone = advChoices(g,'99').find(o=>o.v==='99');
ck('a group deleted since the filter was saved is kept and marked gone', gone && gone.gone===true, gone);

ck('a row is read by its group', advCell({group_id:12, custom_fields:{}}, g)==='12', advCell({group_id:12}, g));
ck('a row with no group reads as empty', advCell({group_id:null, custom_fields:{}}, g)===null, null);
ck('a saved rule on group is known, not "deleted"', advKnownField('group')===true, advKnownField('group'));

if(fails){ console.log(`\n${fails} failed`); process.exit(1); }
console.log('\nall passed');
