/* An action on several ticked items shows that it is working until it is done.

   Deleting, copying or moving forty ticked items is forty requests one after
   another, and the selection bar sat unchanged through all of them: nothing
   said the press was heard, a second press started the whole thing again, and
   a click on the board landed on rows that were about to go.

   Pinned here, for מחיקה, שכפול, העברה לקבוצה and העברה ללוח:
   - the cover is up BEFORE the first request goes, and painted (paintFirst),
     or the wait looks like the freeze it is there to explain;
   - where the items go one at a time, it counts them off ("3 מתוך 5");
   - it comes down when the work is done — and also when a request fails or
     the redraw throws, because a cover left up is a page nobody can use;
   - an edit made across ticked rows (BulkEdit) puts the cover up only once
     it is slow, and never takes over or takes down a cover already up —
     there is one cover for the page, and an upload may be holding it.
   Driven by tests/test_bulk_actions_show_a_loader.py. */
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
let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:''))); };

/* Everything the bulk functions touch, recorded in one timeline so the order
   of "cover up", "request", "cover down" can be read off it. */
function world({failIds=[], renderThrows=false}={}){
  const log=[];
  const top=[{id:1,group_id:10,title:'א'},{id:2,group_id:10,title:'ב'},{id:3,group_id:10,title:'ג'}];
  const sub={id:9,parent_id:1,title:'ת'};
  const all=new Map([...top,sub].map(t=>[t.id,t]));
  const st={selected:new Set([1,2,3]), board:{id:5,groups:[{id:10},{id:11}]}, boards:[{id:6,name:'יעד',my_role:'editor'}]};
  const env={
    st, log,
    busyCover:t=>log.push('cover:'+t),
    busyCoverDone:()=>log.push('done'),
    paintFirst:()=>{ log.push('paint'); return Promise.resolve(); },
    api:async(url,o)=>{ log.push('api:'+((o&&o.method)||'GET')+' '+url);
      const id=+((/\/api\/tasks\/(\d+)/.exec(url)||[])[1]);
      if(failIds.includes(id)) throw new Error('500');
      if(url.endsWith('/items/move')) return {order:[{group_id:11,ids:[1,2,3]}],moved:[1,2,3],unchanged:[]};
      if(url==='/api/tasks') return {id:100+log.length,group_id:10};
      return {}; },
    withMe:b=>JSON.stringify(b), meId:()=>1,
    _selectedTopItems:()=>[...st.selected].map(id=>all.get(id)).filter(t=>t&&!t.parent_id),
    _selectedSubItems:()=>[...st.selected].map(id=>all.get(id)).filter(t=>t&&t.parent_id),
    findAnyTask:id=>all.get(id)||null,
    canDeleteItem:()=>true, deleteBlockReason:()=>'', recycleDays:()=>30,
    askConfirm:(q,fn)=>{ log.push('confirm'); env._pending=fn(); },
    removeTaskLocal:()=>{}, loadedRows:()=>[], bumpGroupCount:()=>{}, bumpSubTotal:()=>{}, keepSubShown:()=>{},
    clearSelection:()=>log.push('clear'),
    renderView:()=>{ log.push('render'); if(renderThrows) throw new Error('render'); },
    toast:m=>log.push('toast:'+m), closeCellPops:()=>{},
  };
  const names=Object.keys(env).filter(k=>k!=='log'&&k!=='_pending');
  const body=['bulkCover','bulkCoverSay','bulkCoverDone','bulkDelete','bulkDuplicate','bulkMoveToGroup','bulkMoveToBoard'].map(grab).join('\n');
  const fns=new Function(...names, body+'\nreturn {bulkDelete,bulkDuplicate,bulkMoveToGroup,bulkMoveToBoard};')(...names.map(k=>env[k]));
  return {env,log,fns,run:async p=>{ await p; if(env._pending) await env._pending.catch(()=>{}); }};
}
const ev={stopPropagation(){}};
const before=(log,a,b)=>{ const i=log.findIndex(x=>x.startsWith(a)), j=log.findIndex(x=>x.startsWith(b)); return i>=0&&j>=0&&i<j; };

for(const [what, call, verb] of [
  ['delete',        f=>f.bulkDelete(),              'מוחק'],
  ['duplicate',     f=>f.bulkDuplicate(),           'משכפל'],
  ['move to group', f=>f.bulkMoveToGroup(ev,11),    'מעביר'],
  ['move to board', f=>f.bulkMoveToBoard(ev,6),     'מעביר'],
]){
  const w=world();
  await w.run(call(w.fns));
  const L=w.log;
  ck(`${what}: the cover says what is happening`, L.some(x=>x.startsWith('cover:'+verb)), L.join(' | '));
  ck(`${what}: it is up and painted before the first request`, before(L,'cover:','paint')&&before(L,'paint','api:'), L.join(' | '));
  ck(`${what}: it comes down after the last request`, L.lastIndexOf('done')>L.map(x=>x.startsWith('api:')).lastIndexOf(true), L.join(' | '));
}

// one at a time → counted off
{
  const w=world(); await w.run(w.fns.bulkDelete());
  ck('delete counts the items off as they go', ['מוחק 1 מתוך 3…','מוחק 2 מתוך 3…','מוחק 3 מתוך 3…'].every(t=>w.log.includes('cover:'+t)), w.log.join(' | '));
  const w2=world(); w2.env.st.selected.add(9); await w2.run(w2.fns.bulkDuplicate());
  ck('duplicate counts the ticked sub-item in the total', w2.log.includes('cover:משכפל 4 מתוך 4…'), w2.log.join(' | '));
  const w3=world(); await w3.run(w3.fns.bulkMoveToBoard(ev,6));
  ck('move to board names the board while it counts', w3.log.includes('cover:מעביר 2 מתוך 3 ללוח יעד…'), w3.log.join(' | '));
}

// failures never leave the page covered
{
  const w=world({failIds:[2]}); await w.run(w.fns.bulkDelete());
  ck('a request that fails midway does not stop the rest, and the cover still comes down',
     w.log.filter(x=>x.startsWith('api:DELETE')).length===3 && w.log.includes('done'), w.log.join(' | '));
  for(const [what, call] of [['delete',f=>f.bulkDelete()],['duplicate',f=>f.bulkDuplicate()],['move to board',f=>f.bulkMoveToBoard(ev,6)],['move to group',f=>f.bulkMoveToGroup(ev,11)]]){
    const r=world({renderThrows:true}); await r.run(Promise.resolve(call(r.fns)).catch(()=>{}));
    ck(`${what}: a redraw that throws still takes the cover down`, r.log.includes('done'), r.log.join(' | '));
  }
}

// lifted alone, without the cover beside it, the move still works (the guard)
{
  const g=grab('bulkMoveToGroup');
  ck('bulkMoveToGroup asks whether the cover exists before using it', /typeof bulkCover==='function'/.test(g));
}

// BulkEdit: one request — the cover waits, and only its own comes down.
// The method itself is run, on an object of its own, with a clock we move.
{
  const i=src.indexOf('  async _send(job){');
  let d=0, j=src.indexOf('{',i);
  for(;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){ d--; if(!d)break; } }
  const method=src.slice(i,j+1).trim();
  async function edit({ms, throws=false, alreadyCovered=false}){
    const log=[]; let cover=alreadyCovered, timers=[];
    const env={
      busyCover:t=>{ cover=true; log.push('cover:'+t); },
      busyCoverDone:()=>{ cover=false; log.push('done'); },
      document:{getElementById:id=>id==='imp-busy'&&cover?{}:null},
      setTimeout:(fn,t)=>{ const h={fn,t}; timers.push(h); return h; },
      clearTimeout:h=>{ timers=timers.filter(x=>x!==h); },
    };
    const obj=new Function(...Object.keys(env), 'return {'+method+'};')(...Object.values(env));
    let finish, fail;
    obj._write=()=>new Promise((res,rej)=>{ finish=res; fail=rej; });
    const p=obj._send({ids:[1,2,3]});
    // the request takes `ms`: every timer due before then fires
    timers.filter(h=>h.t<=ms).forEach(h=>{ timers=timers.filter(x=>x!==h); h.fn(); });
    throws?fail(new Error('500')):finish('answer');
    let r; try{ r=await p; }catch(e){ r='threw'; }
    return {log, cover, r};
  }
  const quick=await edit({ms:100});
  ck('an edit that answers quickly never covers the page', !quick.log.length, quick.log.join(' | '));
  ck('…and hands back the answer unchanged', quick.r==='answer');
  const slow=await edit({ms:2000});
  ck('a slow edit puts the cover up, saying how many items', slow.log[0]==='cover:מעדכן 3 פריטים…', slow.log.join(' | '));
  ck('…and takes it down when the answer is in', !slow.cover && slow.r==='answer', slow.log.join(' | '));
  const broke=await edit({ms:2000, throws:true});
  ck('a slow edit that fails still takes its cover down', !broke.cover && broke.r==='threw', broke.log.join(' | '));
  const other=await edit({ms:2000, alreadyCovered:true});
  ck('a cover already up (an upload) is neither taken over nor taken down', other.cover && !other.log.length, other.log.join(' | '));
}
{
  const g=grab('bulkCover');
  ck('the pressed button lets go of the keyboard, so Enter under the cover cannot press it again', /activeElement\.blur\(\)/.test(g));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
