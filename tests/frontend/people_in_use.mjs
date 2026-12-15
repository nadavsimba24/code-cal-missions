/* Who a people column's filter offers, on a board the browser holds whole and
   on one it holds a page of.

   Whole: the rows in hand are the board, and colAssigned answers. Paged: they
   are one page, and a person whose items all sit further down would not be
   offered — so the server is asked (/people-in-use) over the whole board.
   Pinned here:
   - a board held whole never asks the server;
   - a paged board asks once, answers from the page meanwhile, and draws the
     open filter panel / builder again when the answer arrives;
   - a second look while the question is out does not ask again;
   - an answer for a board that is no longer open is thrown away;
   - after 30s the next look asks again; and the page in hand is added to
     the answer meanwhile, so a person just assigned on a row on screen is
     offered at once;
   - the open panel is not redrawn under somebody typing in it.
   Driven by tests/test_people_in_use.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const i = src.indexOf('const PeopleInUse={');
let d=0, j=src.indexOf('{',i);
for(;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){ d--; if(!d)break; } }
const code = src.slice(i, j+1)+';';

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+JSON.stringify(x):''))); };
const tick=()=>new Promise(r=>setTimeout(r,0));

function world(mode,{typingIn=null}={}){
  const log={asked:[], panel:0, adv:0};
  const st={board:{id:1}};
  let answer=null;
  const env={
    st,
    filterMode:()=>mode,
    colAssigned:f=>f.id==='c_ppl'?[9]:[],    // "the page in hand"
    api:url=>{ log.asked.push(url); return new Promise(r=>{ answer=r; }); },
    renderPop:name=>{ if(name==='arrange')log.panel++; },
    Adv:{draft:{}, redraw:()=>log.adv++},
    document:(()=>{
      const focus={};                        // the element being typed in
      const el=name=>({name, classList:{contains:c=>c==='open'}, contains:x=>x===focus&&typingIn===name});
      const els={'ctl-arrange':el('ctl-arrange'),'adv-body':el('adv-body')};
      return {body:{}, activeElement:typingIn?focus:null, getElementById:id=>els[id]||null};
    })(),
  };
  const P=new Function(...Object.keys(env), code+'\nreturn PeopleInUse;')(...Object.values(env));
  return {P, st, log, answer:r=>answer(r)};
}
const F={id:'c_ppl'};

{
  const w=world('client');
  ck('a board held whole answers from its rows', w.P.ids(F).join()==='9');
  ck('…and never asks the server', w.log.asked.length===0, w.log.asked);
}
{
  const w=world('server');
  ck('a paged board answers from the page while it asks', w.P.ids(F).join()==='9');
  ck('…and asks the server about this board', w.log.asked.join()==='/api/boards/1/people-in-use', w.log.asked);
  w.P.ids(F);
  ck('a second look while the question is out does not ask again', w.log.asked.length===1, w.log.asked);
  w.answer({columns:{c_ppl:[3,4], assignees:[4]}}); await tick();
  ck('once answered, the whole board\'s people are offered, with the page\'s own',
     [...w.P.ids(F)].sort().join()==='3,4,9', w.P.ids(F));
  ck('a column holding nobody offers nobody', w.P.ids({id:'c_other'}).length===0, w.P.ids({id:'c_other'}));
  ck('the open filter panel and builder are drawn again with it', w.log.panel===1 && w.log.adv===1, w.log);
  ck('within 30s the answer is reused, not asked again', w.log.asked.length===1, w.log.asked);
  w.P.at=Date.now()-31000; w.P.ids(F);
  ck('after 30s the next look asks again', w.log.asked.length===2, w.log.asked);
  ck('…still showing the last answer while it does', [...w.P.ids(F)].sort().join()==='3,4,9');
}
{
  const w=world('server');
  w.P.ids(F);
  w.st.board={id:2};                       // the board changed while the question was out
  w.answer({columns:{c_ppl:[3]}}); await tick();
  ck('an answer about a board no longer open is thrown away', w.P.cols===null && w.log.panel===0, w.P.cols);
}

{
  const w=world('server',{typingIn:'ctl-arrange'});
  w.P.ids(F); w.answer({columns:{c_ppl:[3]}}); await tick();
  ck('the filter panel is not redrawn under somebody typing in it', w.log.panel===0, w.log);
  ck('…while the builder, not being typed in, is', w.log.adv===1, w.log);
  ck('…and the answer is kept for the next redraw', w.P.cols&&w.P.cols.c_ppl.join()==='3');
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
