/* "כאשר «סטטוס ההליך» משתנה ל«הכל חתום», העבר את הפריט לקבוצה" — board 245.
   Driven by tests/test_a_rule_files_the_row_on_a_paged_board.py.

   Past the client threshold a board arrives without its rows; they are held
   in Paged. The live stream's automation.ran makes Live.apply refresh the
   whole board — and that refresh re-read /api/boards/:id alone, which carries
   no rows, so the row the rule had filed into another group was drawn in the
   old one until F5. It hit everybody watching the board, and the person who
   made the change as well whenever the stream's event reached them in the
   same 150ms as their own answer, since apply() then refreshes the board and
   never fetches the row Live.touch asked for.

   Runs the real Live, Paged, revalidatePaged, setCell and pickStatusCell out
   of index.html against a server that files item 900 from group 1 into group
   2. What is pinned: after the refresh the row held is in group 2, for the
   person who changed the status (with the stream's event arriving alongside
   the answer) and for someone else watching; and a board that is not paged
   is refreshed as before, without asking for rows it already has. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const grab = name => {
  const m = new RegExp(`\\n(?:async )?function ${name}\\(([^)]*)\\)\\{[\\s\\S]*?\\n\\}`).exec(src);
  if(!m) throw new Error('not found: '+name);
  return m[0];
};
const grabObj = name => {
  const i = src.indexOf(`\nconst ${name} = {`); if(i<0) throw new Error('not found: '+name);
  const j = src.indexOf('\n};', i); return src.slice(i, j+3);
};

let pass=0,fail=0; const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};
const wait = ms => new Promise(r=>setTimeout(r,ms));

function world({paged}){
  const calls=[];
  let group=1;                                   // where the server has item 900
  const row=()=>({id:900,board_id:245,group_id:group,parent_id:null,title:'התקשרות',
                  custom_fields:{c_stat:{id:group===2?'d':'a'}}});
  const env={
    st:{board:{id:245,tasks:paged?[]:[row()],groups:[{id:1},{id:2}],columns:[]},colSort:null,filters:{}},
    document:{querySelector:()=>null,querySelectorAll:()=>[],body:{classList:{contains:()=>false}},activeElement:null},
    _pagedTimer:null,
    meId:()=>5, canEditCol:()=>true, withMe:b=>JSON.stringify(b), toast:()=>{},
    BulkEdit:{cellApplies:()=>false},
    statusColOpts:()=>[{id:'a',label:'בטיפול',color:'#fdab3d'},{id:'d',label:'הכל חתום',color:'#00c875'}],
    closeCellPops:()=>{}, advAnswerStale:()=>{}, applyFilters:x=>x,
    renderView:()=>calls.push('render'), refreshToolbar:()=>{}, Chat:{markOpenRow(){}},
    groupsOf:()=>[{id:1},{id:2}], groupCollapsed:()=>false, filterMode:()=>'server',
    api: async (url,o)=>{
      const m=(o&&o.method)||'GET'; calls.push(m+' '+url.split('?')[0]);
      if(m==='PATCH'){ group=2;                  // the rule ran inside the write
        return {id:900,group_id:2,custom_fields:row().custom_fields,automations_ran:1,event_ids:['e']}; }
      if(url.endsWith('/items/query'))
        return {items:[row()],matched:1,total:1,group_matched:{[group]:1},
                group_more:{'1':false,'2':false},group_next:{}};
      if(url.startsWith('/api/tasks/')) return row();
      if(url.startsWith('/api/boards/'))
        return {id:245,tasks:paged?[]:[row()],groups:[{id:1},{id:2}],columns:[]};
      throw new Error('unexpected '+url);
    },
  };
  const names=Object.keys(env);
  const body=`${grab('loadedRows')}${grab('findAnyTask')}${grab('applyWriteEcho')}${grab('refreshRow')}
    ${grab('setCell')}${grab('pickStatusCell')}${grab('revalidatePaged')}
    ${grabObj('Paged')}${grabObj('Live')}
    Paged.query=()=>({q:''});
    Paged.mergeLinkDisplay=()=>{};
    return {Live,Paged,pickStatusCell};`;
  const w=new Function(...names, body)(...names.map(n=>env[n]));
  if(paged)
    Object.assign(w.Paged,{on:true,rows:[row()],matched:1,total:1,group_matched:{'1':1},
      gMore:{'1':false,'2':false},gNext:{'1':1},question:'{}'});
  return {...w, calls,
    serverMoves:()=>{ group=2; },                // somebody else's write, as the server holds it
    held:()=>(paged?w.Paged.rows:env.st.board.tasks).find(t=>t.id===900)};
}

// ── the person who changed the status; the stream's event comes with the answer ──
{
  const w=world({paged:true});
  w.pickStatusCell({stopPropagation(){}},900,'c_stat',1);
  // the stream publishes at commit, so its automation.ran lands inside the
  // same 150ms batch as the touch the answer asked for
  setTimeout(()=>w.Live.onEvent({type:'automation.ran',board_id:245,task_id:900}),10);
  await wait(500);
  const q=w.calls.indexOf('POST /api/boards/245/items/query');
  ck('the row the rule filed is held in its new group', w.held()&&w.held().group_id===2,
     JSON.stringify(w.held()));
  ck('...because the rows on screen were asked for again', q>=0, w.calls.join(' | '));
  ck('...and the board was drawn after they arrived', w.calls.lastIndexOf('render')>q, w.calls.join(' | '));
}

// ── somebody else, watching the same board ──
{
  const w=world({paged:true});
  ck('the watcher starts with the row in group 1', w.held().group_id===1);
  w.serverMoves();
  w.Live.onEvent({type:'task.changed',board_id:245,task_id:900,actor_id:33});
  w.Live.onEvent({type:'automation.ran',board_id:245,task_id:900});
  await wait(500);
  ck('the watcher sees it in the group the rule filed it into', w.held().group_id===2,
     JSON.stringify(w.held())+'  '+w.calls.join(' | '));
}

// ── a board under the threshold holds its rows on the board itself ──
{
  const w=world({paged:false});
  w.serverMoves();
  w.Live.onEvent({type:'automation.ran',board_id:245,task_id:900});
  await wait(500);
  ck('a board that is not paged takes the moved row from the board read', w.held().group_id===2,
     JSON.stringify(w.held()));
  ck('...and asks for no rows besides', !w.calls.some(c=>c.endsWith('/items/query')), w.calls.join(' | '));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
