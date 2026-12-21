/* מועדפים בסרגל הצד — what the Favorites object draws and what it sends.

   The section is a person's own shortlist, and three things about it are
   easy to get quietly wrong:

   · a name is user text — a board called `<img onerror>` must render inert;
   · "you have no favourites" is a claim: a list that failed to load says so
     and offers a retry, never the empty state in its place;
   · search and the kind chips are a VIEW: they hide, they open a folder that
     holds a match, and clearing them gives back exactly the folders she had
     collapsed and the order she had saved — nothing is sent.

   And for every change: the PUT /api/favorites/layout body is the shape the
   server takes ({root:[{type,id}], folders:{"<fid>":[ids]}}), a refused
   change puts the list back and says „השינוי לא נשמר. אפשר לנסות שוב”, a
   removal offers „ביטול” that re-POSTs with the folder and position the
   DELETE answered, and the drag is built with forceFallback (without it the
   browser's native drag eats the gesture) and never while filtering.

   The object is lifted whole out of frontend/index.html and run against
   stubs — no DOM. Driven by tests/test_favorites_sidebar.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grabObject(name){
  const m=new RegExp(`^const ${name}\\s*=\\s*\\{`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  const end=src.indexOf('\n};\n',m.index);
  if(end<0) throw new Error('unterminated: '+name);
  return src.slice(m.index,end+3);
}
function grabConst(name){
  const m=new RegExp(`^const ${name}\\s*=.*$`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  return m[0];
}

/* A fake element: enough for render()/renderList() to write into. */
function el(id){
  return {id, hidden:false, innerHTML:'', children:[], dataset:{},
    contains:()=>false, querySelector:()=>null, querySelectorAll:()=>[],
    classList:{add(){},remove(){},toggle(){},contains:()=>false}};
}

function world(opts={}){
  const calls=[], toasts=[], actions=[], sortables=[];
  const els={'fav-section':el('fav-section'),'fav-list':el('fav-list'),'fav-root':el('fav-root')};
  const document={
    getElementById:id=>els[id]||null,
    querySelector:()=>null, querySelectorAll:()=>[], activeElement:null,
    body:{classList:{add(){},remove(){}}},
  };
  const window={Sortable:opts.noSortable?undefined:function(){}};
  const st={me:{id:7}, boards:[], dashboards:[], favorites:null};
  let answer=opts.api||(()=>Promise.resolve({}));
  const api=(url,o)=>{ calls.push({url,method:(o&&o.method)||'GET',body:o&&o.body?JSON.parse(o.body):null});
    return answer(url,o); };
  const env={
    st, api, document, window,
    toast:m=>toasts.push(m),
    toastAction:(m,o)=>actions.push({m,o}),
    meId:()=>st.me&&st.me.id,
    isTouch:()=>false, isMobile:()=>false,
    sortableOn:(e,o)=>sortables.push({el:e,opts:o}),
    openCellPop:()=>null, closeCellPops:()=>{}, togglePopSub:()=>{},
    showModal:()=>{}, closeModals:()=>{}, askConfirm:(m,fn)=>fn(),
    Router:{_gen:0}, openBoard:async()=>{}, followBoardEnv:()=>{}, Dash:{}, rememberEnv:()=>{},
  };
  const names=Object.keys(env);
  const Favorites=new Function(...names,
    grabConst('esc')+'\n'+grabObject('Favorites')+'\nreturn Favorites;')(...names.map(n=>env[n]));
  return {Favorites, st, calls, toasts, actions, sortables, els,
          setApi:f=>{answer=f;}};
}

const fav=(id,name,o={})=>Object.assign({id,kind:'board',target_id:100+id,folder_id:null,position:0,
  name,icon:'📋',context:'',created_at:'2026-12-21T00:00:00'},o);

/* A list with one loose favourite, a folder (collapsed) of two, another
   loose one, and a second folder with a dashboard. */
function sample(w){
  w.st.favorites={section_collapsed:false,
    folders:[{id:10,name:'פרויקטים',position:1,collapsed:true},
             {id:11,name:'דוחות',position:3,collapsed:false}],
    favorites:[fav(1,'Alpha תכנון',{position:0}),
               fav(2,'בטא',{folder_id:10,position:0}),
               fav(3,'gamma ALPHA',{folder_id:10,position:1}),
               fav(4,'דלתא',{position:2}),
               fav(5,'דשבורד מנהלים',{kind:'dashboard',target_id:500,folder_id:11,position:0})]};
  w.Favorites.status='ready';
}

let pass=0,fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,300):''))); };
const flush=()=>new Promise(r=>setTimeout(r,0));

// ── escaping ──────────────────────────────────────────────────────────────
{
  const w=world();
  const evil='<img src=x onerror="alert(1)">';
  w.st.favorites={section_collapsed:false,folders:[{id:10,name:evil,position:1,collapsed:false}],
    favorites:[fav(1,evil,{context:evil}),fav(2,evil,{context:evil}),fav(3,'x',{folder_id:10})]};
  const h=w.Favorites.listHTML();
  ck('a name holding markup renders inert — no raw <img in the list', !/<img/i.test(h), h);
  ck('the escaped name is shown as text', h.includes('&lt;img src=x onerror=&quot;alert(1)&quot;&gt;'), h);
}

// ── empty, loading, failed ────────────────────────────────────────────────
{
  const w=world();
  w.st.favorites={section_collapsed:false,folders:[],favorites:[]};
  const h=w.Favorites.listHTML();
  ck('an empty list says what favourites are for', h.includes('הלוחות והדשבורדים שחשובים לך'), h);
}
{
  const w=world({api:()=>Promise.reject(Object.assign(new Error('boom'),{status:500}))});
  await w.Favorites.load();
  const h=w.Favorites.listHTML();
  ck('a failed first load is an error state', w.Favorites.status==='error', w.Favorites.status);
  ck('the failure says the list could not be loaded', h.includes('לא הצלחנו לטעון את המועדפים'), h);
  ck('the failure offers #fav-retry', h.includes('id="fav-retry"'), h);
  ck('the failure is NOT the empty state', !h.includes('הלוחות והדשבורדים שחשובים לך'), h);
  ck('and the section on screen shows the same', w.els['fav-section'].innerHTML.includes('fav-retry')
     && !w.els['fav-section'].innerHTML.includes('הלוחות והדשבורדים שחשובים לך'));
  // a refresh that fails keeps a list already on screen
  sample(w);
  await w.Favorites.load();
  ck('a failed refresh keeps the list already shown', w.st.favorites && w.st.favorites.favorites.length===5);
}

// ── search and kind filter ────────────────────────────────────────────────
{
  const w=world(); sample(w);
  const F=w.Favorites;
  const layoutBefore=JSON.stringify(F.layout());
  const rows=h=>[...h.matchAll(/data-fav-id="([^"]+)"/g)].map(m=>m[1]);
  const folders=h=>[...h.matchAll(/data-fav-folder-id="(\d+)"/g)].map(m=>+m[1]);
  const callsBefore=w.calls.length;

  F.setQ('alpha');
  let h=w.els['fav-list'].innerHTML;
  ck('search is a case-insensitive substring match', JSON.stringify(rows(h))==='["1","3"]', rows(h));
  ck('a folder with no match is hidden while searching', !folders(h).includes(11), folders(h));
  ck('a collapsed folder holding a match is shown open while searching',
     folders(h).includes(10) && /data-fkey="folder-10" aria-expanded="true"/.test(h)
     && !/id="fav-fb-10"[^>]*hidden/.test(h), h);
  ck('opening it for the search does not save it', F.folderById(10).collapsed===true);

  F.setKind('dashboard');
  h=F.listHTML();
  ck('search and kind combine — no dashboard holds "alpha"', rows(h).length===0 && h.includes('לא נמצאו מועדפים מתאימים'), h);
  F.setQ('');
  h=F.listHTML();
  ck('the kind chip alone keeps dashboards only', JSON.stringify(rows(h))==='["5"]', rows(h));
  F.setQ('דשבורד'); F.setKind('board');
  h=F.listHTML();
  ck('a board-only chip hides a matching dashboard', rows(h).length===0, rows(h));

  F.setQ('ALPHA'); F.setKind('board');
  F.clearSearch();
  h=F.listHTML();
  ck('clearSearch empties the query and the chip', F.q==='' && F.kind==='all');
  ck('clearSearch gives back the collapsed folder', /data-fkey="folder-10" aria-expanded="false"/.test(h)
     && /id="fav-fb-10"[^>]*hidden/.test(h), h);
  ck('every row is back', rows(h).length===5, rows(h));
  ck('the saved order is untouched by searching', JSON.stringify(F.layout())===layoutBefore);
  ck('searching sends nothing to the server', w.calls.length===callsBefore, JSON.stringify(w.calls));
}

// ── layout(), move(), moveToFolder() ──────────────────────────────────────
{
  const w=world(); sample(w);
  const F=w.Favorites;
  const lay=F.layout();
  ck('layout() is the PUT body shape',
     JSON.stringify(lay)===JSON.stringify({
       root:[{type:'favorite',id:1},{type:'folder',id:10},{type:'favorite',id:4},{type:'folder',id:11}],
       folders:{'10':[2,3],'11':[5]}}), JSON.stringify(lay));
}
{
  const w=world({api:()=>Promise.resolve({})}); sample(w);
  const F=w.Favorites;
  F.move('favorite','4',-1);
  await flush();
  const put=w.calls.find(c=>c.method==='PUT');
  ck('move up sends PUT /api/favorites/layout', put && put.url==='/api/favorites/layout', JSON.stringify(w.calls));
  ck('move up swaps it with the folder above',
     put && JSON.stringify(put.body.root)===JSON.stringify(
       [{type:'favorite',id:1},{type:'favorite',id:4},{type:'folder',id:10},{type:'folder',id:11}]),
     put && JSON.stringify(put.body));
  ck('the screen shows the new order at once',
     JSON.stringify(F.layout().root)===JSON.stringify(put.body.root), JSON.stringify(F.layout()));
}
{
  const w=world(); sample(w);
  const F=w.Favorites;
  F.move('favorite','2',1);
  await flush();
  const put=w.calls.find(c=>c.method==='PUT');
  ck('move down inside a folder reorders that folder only',
     put && JSON.stringify(put.body.folders['10'])==='[3,2]'
         && JSON.stringify(put.body.root)===JSON.stringify(F.layout().root), put && JSON.stringify(put.body));
  w.calls.length=0;
  F.move('folder',11,-1);
  await flush();
  const p2=w.calls.find(c=>c.method==='PUT');
  ck('a folder moves up the root list',
     p2 && JSON.stringify(p2.body.root.map(n=>n.type+n.id))==='["favorite1","folder10","folder11","favorite4"]',
     p2 && JSON.stringify(p2.body));
  w.calls.length=0;
  F.move('favorite','1',-1);
  await flush();
  ck('moving the first one up sends nothing', !w.calls.some(c=>c.method==='PUT'));
}
{
  const w=world(); sample(w);
  const F=w.Favorites;
  F.moveToFolder('4',11);
  await flush();
  const put=w.calls.find(c=>c.method==='PUT');
  ck('moveToFolder takes it off the root list', put && !put.body.root.some(n=>n.type==='favorite'&&n.id===4),
     put && JSON.stringify(put.body));
  ck('moveToFolder appends it to the folder', put && JSON.stringify(put.body.folders['11'])==='[5,4]',
     put && JSON.stringify(put.body));
  ck('and the row now lives in that folder', F.byKey('4').folder_id===11);
  w.calls.length=0;
  F.moveToFolder('2',null);
  await flush();
  const p2=w.calls.find(c=>c.method==='PUT');
  ck('moveToFolder(null) puts it at the end of the root list',
     p2 && JSON.stringify(p2.body.root[p2.body.root.length-1])==='{"type":"favorite","id":2}'
        && JSON.stringify(p2.body.folders['10'])==='[3]', p2 && JSON.stringify(p2.body));
}
{
  const w=world(); sample(w);
  const F=w.Favorites;
  F.setQ('alpha');
  F.move('favorite','4',-1); F.moveToFolder('4',11);
  await flush();
  ck('nothing is moved while a search is on', !w.calls.some(c=>c.method==='PUT'), JSON.stringify(w.calls));
}

// ── a refused change is undone on screen ──────────────────────────────────
{
  const w=world({api:()=>Promise.reject(Object.assign(new Error('no'),{status:500}))}); sample(w);
  const F=w.Favorites;
  const before=JSON.stringify(w.st.favorites);
  const r2=await F.mutate(()=>{ w.st.favorites.favorites=[]; w.st.favorites.section_collapsed=true; },
                          ()=>Promise.reject(new Error('x')));
  ck('mutate reports the failure', r2.ok===false);
  ck('mutate puts the list back as it was', JSON.stringify(w.st.favorites)===before,
     JSON.stringify(w.st.favorites));
  ck('and says the change was not saved', w.toasts.includes('השינוי לא נשמר. אפשר לנסות שוב'), JSON.stringify(w.toasts));
}
{
  const w=world({api:()=>Promise.reject(new Error('down'))}); sample(w);
  const F=w.Favorites;
  const before=JSON.stringify(w.st.favorites);
  F.move('favorite','4',-1);
  await flush(); await flush();
  ck('a refused move is rolled back', JSON.stringify(w.st.favorites)===before, JSON.stringify(F.layout()));
  ck('a refused move toasts the not-saved line', w.toasts.includes('השינוי לא נשמר. אפשר לנסות שוב'), JSON.stringify(w.toasts));
}

// ── remove and undo ───────────────────────────────────────────────────────
{
  const w=world(); sample(w);
  const F=w.Favorites;
  w.setApi((url,o)=>{
    if(o&&o.method==='DELETE') return Promise.resolve({status:'removed',
      favorite:fav(3,'gamma ALPHA',{folder_id:10,position:1})});
    if(o&&o.method==='POST') return Promise.resolve(fav(33,'gamma ALPHA',{folder_id:10,position:1}));
    return Promise.resolve({section_collapsed:false,folders:w.st.favorites.folders,favorites:w.st.favorites.favorites});
  });
  await F.remove('3');
  const del=w.calls.find(c=>c.method==='DELETE');
  ck('remove sends DELETE /api/favorites/{id}', del && del.url==='/api/favorites/3', JSON.stringify(w.calls));
  ck('the row leaves the list at once', !F.byKey('3'));
  const a=w.actions[0];
  ck('remove offers an undo toast „הוסר מהמועדפים”', a && a.m==='הוסר מהמועדפים', JSON.stringify(w.actions));
  ck('the undo button is „ביטול”', a && a.o && a.o.label==='ביטול', a && JSON.stringify(a.o));
  w.calls.length=0;
  await a.o.onAction();
  const post=w.calls.find(c=>c.method==='POST');
  ck('undo re-POSTs to /api/favorites', post && post.url==='/api/favorites', JSON.stringify(w.calls));
  ck('undo sends kind, target, folder_id and position from the DELETE answer',
     post && JSON.stringify(post.body)===JSON.stringify({kind:'board',target_id:103,folder_id:10,position:1}),
     post && JSON.stringify(post.body));
}

// ── the star ──────────────────────────────────────────────────────────────
{
  const w=world(); sample(w);
  const F=w.Favorites;
  const off=F.starHTML('board',999), on=F.starHTML('board',101);
  ck('an unstarred star is fa-regular', /fa-regular fa-star/.test(off) && !/fa-solid fa-star/.test(off), off);
  ck('an unstarred star is aria-pressed=false', off.includes('aria-pressed="false"'), off);
  ck('an unstarred star says „הוספה למועדפים”', off.includes('aria-label="הוספה למועדפים"'), off);
  ck('a starred star is fa-solid', /fa-solid fa-star/.test(on), on);
  ck('a starred star is aria-pressed=true', on.includes('aria-pressed="true"'), on);
  ck('a starred star says „הסרה ממועדפים”', on.includes('aria-label="הסרה ממועדפים"'), on);
  ck('a dashboard star is told apart from a board star', F.starHTML('dashboard',101).includes('aria-pressed="false"')
     && F.starHTML('dashboard',500).includes('aria-pressed="true"'));
}

// ── the context line only between namesakes ───────────────────────────────
{
  const w=world();
  w.st.favorites={section_collapsed:false,folders:[],favorites:[
    fav(1,'תקציב',{context:'עירייה א',position:0}),
    fav(2,'  תקציב ',{context:'עירייה ב',position:1}),
    fav(3,'יחיד',{context:'עירייה ג',position:2})]};
  const F=w.Favorites;
  const h=F.listHTML();
  const ctxCount=(h.match(/class="fav-ctx"/g)||[]).length;
  ck('two favourites with one name both carry a context line', ctxCount===2 && h.includes('עירייה א') && h.includes('עירייה ב'), h);
  ck('a favourite with a name of its own carries none', !h.includes('עירייה ג'), h);
  F.setQ('יחיד');
  F.setQ('תקציב'); F.setKind('board');
  w.st.favorites.favorites[1].kind='dashboard';
  const h2=F.listHTML();
  ck('a namesake hidden by the filter no longer earns a context line', !/class="fav-ctx"/.test(h2), h2);
}

// ── drag ──────────────────────────────────────────────────────────────────
{
  const w=world(); sample(w);
  const F=w.Favorites;
  F.initDrag();
  ck('drag is built on the root list', w.sortables.length>=1, w.sortables.length);
  ck('every Sortable has forceFallback:true', w.sortables.length && w.sortables.every(s=>s.opts.forceFallback===true),
     JSON.stringify(w.sortables.map(s=>s.opts.forceFallback)));
  w.sortables.length=0;
  F.setQ('alpha');
  w.sortables.length=0;
  F.initDrag();
  ck('no drag is built while searching', w.sortables.length===0, w.sortables.length);
  F.clearSearch(); F.setKind('dashboard');
  w.sortables.length=0;
  F.initDrag();
  ck('no drag is built while a kind chip filters', w.sortables.length===0, w.sortables.length);
}
{
  const src2=grabObject('Favorites');
  ck('the drag source names forceFallback:true', /forceFallback:\s*true/.test(src2));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
