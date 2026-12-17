/* A group's ⋯ opens a menu, and that menu duplicates the group — with its
   updates or without them — for the board's admin.

   "שכפול קבוצה, עם או בלי העדכונים", the way monday offers it: the ⋯ used to
   open the edit modal directly; it now opens groupMenu, which holds
   «עריכת קבוצה», a «שכפול קבוצה» flyout of «שכפול משימות» /
   «שכפול משימות ועדכונים», and «מחיקת קבוצה».

   Pinned, by running the real groupMenu and duplicateGroup out of index.html
   against stubs (no DOM, no browser):
     · the duplicate flyout and both its labels are offered to an admin only —
       an editor is refused by the server anyway, and a button whose answer is
       always no is not offered;
     · each option sends its own body: with_updates false / true, plus a
       request_id, to POST /api/groups/{id}/duplicate;
     · a second click on the same group while the first is in flight sends
       nothing — a slow copy of a big group is exactly when people click twice;
     · a refusal toasts the server's words and does not refresh the board;
     · success toasts and asks the board again (the server decides where the
       copy sits);
     · Escape closes the menu and gives focus back to the ⋯.
   Driven by tests/test_group_menu_duplicates_a_group.py. */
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
function grabConst(name){
  const m = new RegExp(`^const ${name}=[^\\n]*;`,'m').exec(src);
  if(!m) throw new Error('not found: const '+name);
  return m[0];
}
let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

// ── stubs ───────────────────────────────────────────────────────────────────
const env = {
  admin: true,
  popHtml: null, popClass: null, pop: null,
  closed: 0, toasts: [], calls: [], opened: [],
  apiImpl: null,
};
const st = {board:{id:7, my_role:'admin', groups:[{id:42,name:'מקור',position:0,color:'#e2445c'}]}};
function makePop(html){
  const first = {focused:false, focus(){this.focused=true;}};
  return {html, onkeydown:null, querySelector:q=>q==='.rm-item'?first:null, _first:first};
}
const stubs = {
  st,
  isBoardAdmin: ()=>env.admin,
  // the menu also offers "ייצוא קבוצה לאקסל" to whoever may export
  hasCap: ()=>true,
  openCellPop: (anchor,html,cls)=>{ env.popHtml=html; env.popClass=cls; env.pop=makePop(html); return env.pop; },
  closeCellPops: ()=>{ env.closed++; },
  toast: m=>env.toasts.push(m),
  api: (url,opts)=>{ env.calls.push({url,opts}); return env.apiImpl(url,opts); },
  openBoard: async id=>{ env.opened.push(id); },
  window: {crypto:{randomUUID:()=>'uuid-'+(++uuidN)}},
  crypto: {randomUUID:()=>'uuid-'+(++uuidN)},
};
let uuidN=0;
const code = [grab('groupMenu'), grabConst('_groupDupBusy'), grab('_groupDupRequestId'),
              grab('duplicateGroup')].join('\n')
           + '\nreturn {groupMenu,duplicateGroup,_groupDupBusy,_groupDupRequestId};';
const names = Object.keys(stubs);
const F = new Function(...names, code)(...names.map(k=>stubs[k]));

const anchor = {isConnected:true, focused:false, focus(){this.focused=true;}};
const click = ()=>({stopPropagation(){}, currentTarget:anchor});
const tick = ()=>new Promise(r=>setTimeout(r,0));

// ── the menu ────────────────────────────────────────────────────────────────
env.admin = true;
F.groupMenu(click(), 42);
const adminHtml = env.popHtml||'';
ck('the ⋯ opens a menu through the shared popover', env.popClass==='row-menu-pop', env.popClass);
ck('the menu offers «עריכת קבוצה» → editGroup', /editGroup\(42\)[^]*?עריכת קבוצה/.test(adminHtml));
ck('…and «מחיקת קבוצה» → deleteGroup', /deleteGroup\(42\)[^]*?מחיקת קבוצה/.test(adminHtml));
ck('an admin is offered «שכפול קבוצה» as a flyout',
   /class="pop-sub"[^]*שכפול קבוצה[^]*class="pop-subm"/.test(adminHtml), adminHtml.slice(0,300));
ck('…holding «שכפול משימות» → duplicateGroup(42,false)',
   /duplicateGroup\(42,false\)"[^>]*>[^]*?שכפול משימות</.test(adminHtml));
ck('…and «שכפול משימות ועדכונים» → duplicateGroup(42,true)',
   /duplicateGroup\(42,true\)"[^>]*>[^]*?שכפול משימות ועדכונים</.test(adminHtml));
ck('the first entry takes the focus, so the keyboard reaches the menu',
   env.pop && env.pop._first.focused);

// Escape closes it and hands focus back to the ⋯
const closedBefore = env.closed;
let prevented = false;
env.pop.onkeydown({key:'Escape', target:{closest:()=>null},
                   preventDefault(){prevented=true;}, stopPropagation(){}});
ck('Escape closes the menu and gives focus back to the ⋯',
   env.closed>closedBefore && anchor.focused && prevented);

env.admin = false;
F.groupMenu(click(), 42);
const editorHtml = env.popHtml||'';
ck('someone who is not the board admin is not offered «שכפול קבוצה»',
   !/שכפול/.test(editorHtml) && !/duplicateGroup/.test(editorHtml), editorHtml);
ck('…but still gets «עריכת קבוצה» and «מחיקת קבוצה»',
   /editGroup\(42\)/.test(editorHtml) && /deleteGroup\(42\)/.test(editorHtml));

// ── what each option sends ──────────────────────────────────────────────────
function reset(){ env.calls=[]; env.toasts=[]; env.opened=[]; }
const ok = (n={})=>async()=>({group:{id:99,name:'מקור – עותק',position:1,color:'#e2445c'},
                              items:2, subitems:0, updates:0, ...n});

reset(); env.apiImpl = ok();
await F.duplicateGroup(42,false);
let c = env.calls[0]||{opts:{}};
let body = {}; try{ body = JSON.parse(c.opts.body); }catch(_){}
ck('«שכפול משימות» POSTs to /api/groups/42/duplicate',
   env.calls.length===1 && c.url==='/api/groups/42/duplicate' && c.opts.method==='POST', JSON.stringify(c));
ck('…with with_updates false and a request_id',
   body.with_updates===false && typeof body.request_id==='string' && body.request_id.length>0
   && body.request_id.length<=100, c.opts.body);
const firstId = body.request_id;

reset(); env.apiImpl = ok({updates:3});
await F.duplicateGroup(42,true);
c = env.calls[0]||{opts:{}}; body = {}; try{ body = JSON.parse(c.opts.body); }catch(_){}
ck('«שכפול משימות ועדכונים» sends with_updates true',
   env.calls.length===1 && body.with_updates===true, c.opts.body);
ck('each click is its own request_id', body.request_id && body.request_id!==firstId);

// ── success ────────────────────────────────────────────────────────────────
reset(); env.apiImpl = ok({items:2, subitems:0, updates:0});
await F.duplicateGroup(42,false);
const last = env.toasts[env.toasts.length-1]||'';
ck('success toasts the new group by name', last.includes('הקבוצה "מקור – עותק" נוצרה'), last);
ck('…saying the counts that are not zero, and not the ones that are',
   last.includes('2 משימות') && !/0 /.test(last) && !last.includes('עדכונ'), last);
ck('success asks for the board again', env.opened.length===1 && env.opened[0]===7, JSON.stringify(env.opened));

// ── a second click while the first runs ────────────────────────────────────
reset();
let release;
env.apiImpl = ()=>new Promise(r=>{ release=()=>r(ok()()); });
const p1 = F.duplicateGroup(42,false);
await tick();
const p2 = F.duplicateGroup(42,true);
await tick();
ck('a second call for the same group while one is in flight sends nothing',
   env.calls.length===1, env.calls.length+' requests');
release(); await p1; await p2;
ck('…and the board is refreshed once, for the one copy made', env.opened.length===1, JSON.stringify(env.opened));
ck('…and once it has finished, the group can be duplicated again', !F._groupDupBusy.has(42));
reset(); env.apiImpl = ok();
await F.duplicateGroup(42,false);
ck('…which then sends again', env.calls.length===1);

// ── failure ────────────────────────────────────────────────────────────────
reset();
env.apiImpl = async()=>{ throw {status:403, detail:'רק מנהל הלוח יכול לשכפל קבוצות'}; };
await F.duplicateGroup(42,false);
ck('a refusal toasts the server\'s own words',
   env.toasts[env.toasts.length-1]==='רק מנהל הלוח יכול לשכפל קבוצות', JSON.stringify(env.toasts));
ck('…and does not refresh the board', env.opened.length===0, JSON.stringify(env.opened));
ck('…and leaves the group free to try again', !F._groupDupBusy.has(42));

reset();
env.apiImpl = async()=>{ throw {status:422, detail:[{msg:'x'}]}; };
await F.duplicateGroup(42,true);
ck('a detail that is not words falls back to «שכפול הקבוצה נכשל»',
   env.toasts[env.toasts.length-1]==='שכפול הקבוצה נכשל', JSON.stringify(env.toasts));
ck('…and does not refresh either', env.opened.length===0);

// ── the button itself ──────────────────────────────────────────────────────
ck('the group header\'s ⋯ opens groupMenu, not the edit modal',
   /<button class="g-menu-btn"[^>]*onclick="groupMenu\(event,\$\{g\.id\}\)"/.test(src));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
