/* The board log's "בטל": once, in place, and nothing printed raw.

   Three things were wrong on 6.12, all on one screen:
     - "בטל" stayed live, so every further click undid the line again and
       wrote another undo line (five "סטטוס · review" rows from one change);
     - each undo fetched the whole board, redrew it, and rebuilt the log from
       a spinner — the list jumped to the top under the pointer;
     - the undo's own line was drawn as one raw pill: the status's stored key
       ("review") instead of its name, and "null" for an emptied value.

   Pinned here:
     - a second click while the first is on its way sends nothing, and the
       button is disabled the moment it is pressed;
     - success replaces the button with "בוטל", draws the undo line at the top
       of the list, refreshes only the one item (Live.touch) — no showModal,
       no board fetch, no renderView;
     - a 409 (already undone elsewhere) leaves the line marked undone, and any
       other failure gives the button back;
     - an undo line reads "ביטול · סטטוס" and old → new by the status's name;
     - a line whose value is the stored "null" shows nothing, never "null";
     - a line the server says was undone draws "בוטל" instead of a button.

   The server half is pinned by tests/test_a_change_is_undone_once.py.
   Driven by tests/test_board_log_undo_once_in_place.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

function grabObj(name){
  const m = new RegExp(`^const ${name}\\s*=\\s*\\{`, 'm').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i = src.indexOf('{', m.index), d = 0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index, j+1)+';';} }
  throw new Error('unbalanced: '+name);
}
// Chat's value formatting, the real thing — it is what decides "null" vs "—".
// Cut from its signature to the next member's line: _decode's regex holds a
// bare "{", so counting braces would run off the end of the object.
function grabMethod(sig){
  const i = src.indexOf('\n  '+sig);
  if(i < 0) throw new Error('not found: '+sig);
  const rest = src.slice(i+1);
  const next = /\n  (?:\/\*|[A-Za-z_]+\()/.exec(rest.slice(sig.length+2));
  return rest.slice(0, next ? sig.length+2+next.index : undefined).trim().replace(/,\s*$/, '');
}

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+JSON.stringify(x).slice(0,400):''))); };
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const chatSrc = 'const Chat={' + ['_decode(v){','_checkState(f,v){','transVal(f,v){','short(v){','fieldHe(f){']
  .map(grabMethod).join(',\n') + '};';

function sandbox({answer='ok'} = {}){
  const env = {calls:[], toasts:[], touched:[], modals:0, renders:0, list:[], scrollTop:0};
  let resolveApi;
  const scroller = {style:{}, get scrollTop(){return env.scrollTop;}, set scrollTop(v){env.scrollTop=v;}};
  const list = {
    get scrollHeight(){ return env.list.length*40; },
    insertAdjacentHTML(where, html){ if(where==='afterbegin') env.list.unshift(html); else env.list.push(html); },
    querySelector(){ return null; },
    closest(){ return scroller; },
  };
  const sb = {
    esc, window:{},
    st:{board:{id:3, my_role:'admin'}, users:[{id:1, name:'רעות'}]},
    meId:()=>1,
    isBoardAdmin:()=>true,
    customColumns:()=>[],
    STATUS:{review:{he:'לבדיקה', c:'#579bfc'}, done:{he:'הושלם', c:'#00c875'}},
    PRIORITY:{},
    boardStatusMap:()=>({}), boardPriorityMap:()=>({}),
    avatarInner:u=>esc(u.user_name||u.name||''),
    fdatetime:d=>String(d), fdatetimeY:d=>String(d), fdateVal:d=>{ const m=/^(\d{4})-(\d{2})-(\d{2})/.exec(String(d==null?"":d)); return m?`${m[3]}/${m[2]}/${m[1]}`:""; }, _utc:d=>d,
    withMe:o=>JSON.stringify(o),
    toast:m=>env.toasts.push(m),
    showModal:()=>{ env.modals++; },
    renderView:()=>{ env.renders++; },
    Live:{ touch:id=>env.touched.push(id) },
    document:{ querySelector:sel=>sel==='#modal .logs-list'?list:null,
               createElement:()=>{ const el={set innerHTML(h){ el.firstElementChild={html:h}; }}; return el; } },
    api:(url,opt)=>{
      env.calls.push({url, method:opt&&opt.method});
      return new Promise((res,rej)=>{ resolveApi=()=>{
        if(answer==='ok') res({status:'reverted', field:'status', task_id:77});
        else if(answer==='409') rej({status:409, detail:'השינוי הזה כבר בוטל'});
        else rej({status:500});
      }; });
    },
  };
  const BoardLog = new Function('sb', `with(sb){ ${chatSrc}\n sb.Chat=Chat;\n ${grabObj('BoardLog')}\n return BoardLog; }`)(sb);
  return Object.assign(env, {BoardLog, settle:()=>resolveApi&&resolveApi(), scroller});
}
function button(){
  const b = {disabled:false, isConnected:true, attrs:{}, replacedWith:null,
    setAttribute(k,v){ this.attrs[k]=v; }, removeAttribute(k){ delete this.attrs[k]; },
    replaceWith(n){ this.replacedWith=n; this.isConnected=false; }};
  return b;
}
const STATUS_LINE = {id:501, action:'update', field:'status', old:'review', new:'done',
  task_id:77, task_title:'סיכומי פגישות', user_id:1, user_name:'רעות', can_undo:true,
  created_at:'2026-12-06 10:00:00'};
const tick = () => new Promise(r=>setTimeout(r,0));

const run = async () => {
  // ── once ──
  {
    const s = sandbox();
    s.BoardLog.keep([STATUS_LINE]);             // the page holds it, as a loaded log does
    const b = button();
    const p1 = s.BoardLog.undo(501, b);
    ck('the button is disabled the moment it is pressed', b.disabled === true && b.attrs['aria-busy'] === 'true');
    const p2 = s.BoardLog.undo(501, b);
    s.BoardLog.undo(501, button());
    ck('a second and third click while it is on its way send nothing', s.calls.length === 1, s.calls);
    s.settle(); await p1; await p2; await tick();
    ck('the undo goes to the line\'s own endpoint', s.calls[0].url === '/api/activity/501/undo' && s.calls[0].method === 'POST');
    ck('on success the button becomes "בוטל"', !!b.replacedWith && /בוטל/.test(b.replacedWith.html), b.replacedWith);
    ck('no spinner and no rebuilt log — the modal is not redrawn', s.modals === 0, s.modals);
    ck('the board is not fetched or redrawn', s.renders === 0 && s.calls.every(c=>!/^\/api\/boards\//.test(c.url)), s.calls);
    ck('only the one item is refreshed', JSON.stringify(s.touched) === '[77]', s.touched);
    ck('the undo\'s own line is put at the top of the list', s.list.length === 1 && /ביטול · סטטוס/.test(s.list[0]), s.list);
    ck('...reading old → new by the status\'s name, not its key',
       /לבדיקה/.test(s.list[0]) && /הושלם/.test(s.list[0]) && !/>review</.test(s.list[0]) && s.list[0].indexOf('הושלם') < s.list[0].indexOf('לבדיקה'), s.list[0]);
    ck('...and the undo line offers no undo of its own', !/BoardLog\.undo/.test(s.list[0]));
    await s.BoardLog.undo(501, button());
    ck('a click after it is done sends nothing either', s.calls.length === 1, s.calls.length);
  }
  // ── the view stays where it is ──
  {
    const s = sandbox();
    s.BoardLog.keep([STATUS_LINE]);
    s.env = null; s.scrollTop = 0;
    const scrolled = sandbox();
    scrolled.BoardLog.keep([STATUS_LINE]);
    scrolled.list.push('<div>a</div>','<div>b</div>','<div>c</div>');
    scrolled.scrollTop = 200;
    const p = scrolled.BoardLog.undo(501, button()); scrolled.settle(); await p;
    ck('scrolled down, the list is moved by the new line\'s height so nothing on screen shifts', scrolled.scrollTop === 240, scrolled.scrollTop);
    ck('...with the browser\'s own anchoring off, so it is not corrected twice', scrolled.scroller.style.overflowAnchor === 'none');
  }
  // ── failures ──
  {
    const s = sandbox({answer:'409'});
    s.BoardLog.keep([STATUS_LINE]);
    const b = button();
    const p = s.BoardLog.undo(501, b); s.settle(); await p;
    ck('already undone elsewhere (409): the line is marked "בוטל", not given its button back', !!b.replacedWith && /בוטל/.test(b.replacedWith.html));
    ck('...and says why', s.toasts.includes('השינוי הזה כבר בוטל'), s.toasts);
  }
  {
    const s = sandbox({answer:'500'});
    s.BoardLog.keep([STATUS_LINE]);
    const b = button();
    const p = s.BoardLog.undo(501, b); s.settle(); await p;
    ck('any other failure gives the button back', b.disabled === false && !b.replacedWith && !('aria-busy' in b.attrs), b);
    const p2 = s.BoardLog.undo(501, b); s.settle(); await p2;
    ck('...and it can be pressed again', s.calls.length === 2, s.calls.length);
  }
  // ── nothing raw ──
  {
    const s = sandbox();
    const L = s.BoardLog;
    const undoLine = {...STATUS_LINE, id:9, action:'undo', old:'done', new:'review', can_undo:false};
    ck('an undo line is labelled as an undo', L.fieldLabel(undoLine) === 'ביטול · סטטוס', L.fieldLabel(undoLine));
    ck('...and drawn old → new with the statuses\' names', /הושלם/.test(L.change(undoLine)) && /לבדיקה/.test(L.change(undoLine)) && !/review/.test(L.change(undoLine)), L.change(undoLine));
    const emptied = {id:10, action:'undo', field:'due_date', old:'2026-12-01', new:'null'};
    ck('an undo back to an empty value shows "—", never "null"', !/null/.test(L.change(emptied)) && /—/.test(L.change(emptied)), L.change(emptied));
    const created = {id:11, action:'create', field:'item', old:'null', new:'null'};
    ck('a line whose only value is the stored "null" shows nothing', L.change(created) === '', L.change(created));
    const createdNamed = {id:12, action:'create', field:'item', old:'null', new:'פריט חדש'};
    ck('...and a real value beside it still shows', /פריט חדש/.test(L.change(createdNamed)), L.change(createdNamed));
    const undone = {...STATUS_LINE, id:13, can_undo:false, undone:true};
    const html = L.lineHTML(undone);
    ck('a line the server says was undone draws "בוטל" instead of a button', /lg-undone/.test(html) && /בוטל/.test(html) && !/BoardLog\.undo/.test(html), html);
  }

  // ── every page of the log is held, so an undo on a later page draws its line too ──
  {
    const obj = grabObj('BoardLog');
    const body = n => { const i=obj.indexOf('\n  async '+n+'('); return obj.slice(i, obj.indexOf('\n  },', i)); };
    ck('the first page of the log is kept by id', /this\.keep\(d\.activity\)/.test(body('renderActivity')));
    ck('...and so is every page "טען עוד" brings', /this\.keep\(d\.activity\)/.test(body('loadMore')));
  }

  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
};
run();
