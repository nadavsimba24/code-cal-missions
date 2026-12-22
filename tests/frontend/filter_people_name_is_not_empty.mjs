/* "מנהל פרויקט = ריק" on "ניהול פרויקטים 2026" answered with rows that show a
   project manager.

   The monday import keeps a person who has no account here AS their name — a
   string beside the real ids — so the board still says who was on the item
   (main.py, the people branch of the import). 34 items there hold
   ["Deleted member"]. The cell draws that name; advCell's people branch did
   Number() on every entry and dropped the NaN, so to the filter those cells
   held nothing, and "ריק" caught them.

   Pinned: a name is a value (ריק skips it, אינו ריק finds it), and "מוקצה ל"
   still compares ids only, so a name never matches a person by accident.

   Driven by tests/test_filter_people_name_is_not_empty.py. */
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
  throw new Error('unbalanced: '+name);
}
function grabConst(name){
  const m = new RegExp(`^const ${name}\\s*=`,'m').exec(src);
  if(!m) throw new Error('not found: const '+name);
  let d=0;
  for(let j=m.index;j<src.length;j++){
    const ch=src[j];
    if('([{'.includes(ch))d++;
    else if(')]}'.includes(ch))d--;
    else if(ch===';'&&d===0) return src.slice(m.index,j+1);
  }
  throw new Error('unbalanced: const '+name);
}

const COL={id:'c_pm',title:'מנהל פרויקט',type:'people'};
const ROWS=[
  {id:1,title:'עם מנהל',        custom_fields:{c_pm:[11]}},
  {id:2,title:'משתמש שנמחק',    custom_fields:{c_pm:['Deleted member']}},
  {id:3,title:'שם ומזהה',       custom_fields:{c_pm:['Deleted member',278]}},
  {id:4,title:'בלי מנהל',       custom_fields:{}},
  {id:5,title:'נוקה',           custom_fields:{c_pm:[]}},
  {id:6,title:'רווח',           custom_fields:{c_pm:['  ']}},
];

const st={board:{id:1,name:'לוח',tasks:ROWS.slice(),columns:[COL],
                 groups:[],my_role:'admin',col_perms:{},col_hidden:[]},
          users:[],me:{id:1},filters:{}};
const code=[
  grabConst('ADV_KINDS'), grab('advFields'), grab('advColGone'), grab('advColHidden'),
  grabConst('advField'), grabConst('DERIVED_CELL'), grab('advCell'),
  grabConst('advEmpty'), grab('advRuleMatch'),
  ';return {advRuleMatch};',
].join('\n');
const F=new Function('st','customColumns','Paged','ADV_DATES','meId',
                     'statusKeyOf','priorityKeyOf','advDay','advSpan','advColHiddenX',
                     code)(
  st, ()=>[COL], {on:false}, [], ()=>1,
  t=>t.status||null, t=>t.priority||null, v=>v, ()=>null, null);

let pass=0,fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,220):''))); };
const titles=r=>ROWS.filter(t=>F.advRuleMatch(t,r)).map(t=>t.title).sort().join('|');

ck('ריק finds only the rows that show no one',
   titles({field:'c_pm',op:'empty'})===['בלי מנהל','נוקה','רווח'].sort().join('|'),
   titles({field:'c_pm',op:'empty'}));
ck('אינו ריק finds every row that shows someone, a kept name included',
   titles({field:'c_pm',op:'filled'})===['עם מנהל','משתמש שנמחק','שם ומזהה'].sort().join('|'),
   titles({field:'c_pm',op:'filled'}));
ck('מוקצה ל still matches by id',
   titles({field:'c_pm',op:'has',v:'278'})==='שם ומזהה', titles({field:'c_pm',op:'has',v:'278'}));
ck('a name never answers מוקצה ל',
   !titles({field:'c_pm',op:'has',v:'11'}).includes('משתמש שנמחק'));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
