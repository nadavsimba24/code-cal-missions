/* Going back to a paged board brings its rows back from memory.

   Past the client threshold a board arrives with no rows and Paged fetches
   them fifty at a time. Switching away called Paged.reset() and the rows were
   gone, so the board cache brought the board back instantly and EMPTY, and
   every return to a heavy board asked for its rows again. Lowering the
   threshold to 300 put board 244 on that path, and on QA the speed-up of its
   first open was cancelled by every return to it.

   Pinned here, over the real Paged and the real stash/restore/revalidate:
     · a return restores the rows and asks the server for no page to draw them;
     · only the unfiltered answer comes back — a stash taken under a search is
       an answer to a question the returning board does not ask;
     · the restored rows are checked once, and redrawn only when they differ;
     · a check overtaken by something newer (a scroll page, a search) is dropped;
     · a board the server now refuses is forgotten.

   Driven by tests/test_a_paged_board_keeps_its_rows_on_return.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function slice(from){
  let i=src.indexOf('{',from), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d)return j+1;} }
  throw new Error('unbalanced');
}
function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  return src.slice(m.index, slice(m.index));
}
function grabConst(name){
  const m = new RegExp(`^const ${name} = \\{`,'m').exec(src);
  if(!m) throw new Error('not found: const '+name);
  return src.slice(m.index, slice(m.index));
}
let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };
const tick=()=>new Promise(r=>setTimeout(r,0));

const rows=(n,from=1,tag='')=>Array.from({length:n},(_,i)=>({id:from+i,group_id:1,title:'פריט '+(from+i)+tag}));
/* A board of `matched` rows in one group, answering the way /items/query
   does since the H3 report: per_group → the head of every group, group_id →
   one group's page at an offset inside it, neither → a board-order page. The
   harness used to hand back fixed board-order pages; the browser no longer
   asks for those, so the stub speaks what it asks. `first` is where the row
   ids start (a different answer), `tag` marks the titles. */
const board=(matched,{total=973,tag='',first=1}={})=>b=>{
  const page=(off,lim)=>rows(Math.max(0,Math.min(lim,matched-off)),first+off,tag);
  const base={matched,total,group_matched:{'1':matched}};
  if(b.group_id!=null){ const it=page(b.offset,b.limit), nx=b.offset+it.length;
    return {...base,items:it,group_next:{'1':nx},group_more:{'1':nx<matched},has_more:nx<matched,next_offset:nx}; }
  if(b.per_group!=null){ const it=page(0,b.per_group);
    return {...base,items:it,group_next:{'1':it.length},group_more:{'1':it.length<matched},
            has_more:it.length<matched,next_offset:it.length}; }
  const it=page(b.offset,b.limit), nx=b.offset+it.length;
  return {...base,items:it,has_more:nx<matched,next_offset:nx};
};

function world(){
  const seen={requests:[], renders:0};
  let answer=null, fails=false;
  const st={board:{id:7,item_count:973,tasks:[],groups:[{id:1}]}, filters:{q:''}, view:'table'};
  const env={
    st, document:{getElementById:()=>null, querySelectorAll:()=>[]},
    api:async(url,opt)=>{ seen.requests.push({url, body:JSON.parse(opt.body)});
                          if(fails) throw {detail:'403'};
                          return typeof answer==='function'?answer(JSON.parse(opt.body)):answer; },
    advQuery:()=>({}), withMe:o=>JSON.stringify({...(o||{}), user_id:1}),
    renderView:()=>{ seen.renders++; }, refreshToolbar:()=>{}, toast:()=>{},
    filterMode:()=>'server', BOARD_CACHE_MAX:8,
  };
  const names=Object.keys(env);
  const made=new Function(...names, `
    let _pagedTimer=null;
    ${grabConst('Paged')};
    const _pagedCache=new Map();
    ${grab('stashPaged')}
    ${grab('restorePaged')}
    ${grab('revalidatePaged')}
    return {Paged, _pagedCache, stashPaged, restorePaged, revalidatePaged};`)(...names.map(k=>env[k]));
  return Object.assign(made,{seen, st, set:(a,f=false)=>{answer=a; fails=f;}});
}

/* A board as it stands after somebody scrolled it: the head of its group
   and a page more, more to come. */
async function scrolled(w){
  w.set(board(973));
  await w.Paged.load(true);
  await w.Paged.load(false);
  return w.Paged.rows.length;
}

// ── going back costs no request to draw ───────────────────────────────────
{
  const w=world(); const held=await scrolled(w);
  const gn=w.Paged.gNext['1'];
  const before=w.seen.requests.length;
  w.stashPaged(7); w.Paged.reset();                    // switched away…
  const back=w.restorePaged(7);                        // …and back again
  ck('the rows held on leaving come back with the board',
     back && w.Paged.on && held>50 && w.Paged.rows.length===held, w.Paged.rows.length);
  ck('and drawing them asked the server for nothing',
     w.seen.requests.length===before, w.seen.requests.length-before);
  // was Paged.offset===100: the next page is now counted per group (gNext)
  ck('the next page starts where it did, so scrolling on continues the board',
     w.Paged.gNext['1']===held && gn===held && w.Paged.gMore['1']===true && w.Paged.more===true,
     JSON.stringify({gNext:w.Paged.gNext, held}));
  ck('it is not mistaken for a request still running',
     !w.Paged.loading && !w.Paged.pending && !w.Paged.failed);
}

// ── a redraw of the board on screen is not a return to it ─────────────────
{
  const w=world(); await scrolled(w);
  w.stashPaged(7);                                     // an old stash of this board…
  w.set(board(973,{first:500}));
  await w.Paged.load(true);                            // …and newer rows on screen now
  ck('the board being redrawn keeps what it holds now, not an older stash',
     w.restorePaged(7)===false && w.Paged.rows[0].id===500, w.Paged.rows[0].id);
}

// ── the check: one request, a redraw only for a real difference ───────────
{
  const w=world(); const held=await scrolled(w);
  w.stashPaged(7); w.Paged.reset(); w.restorePaged(7);
  const n=w.seen.requests.length, r0=w.seen.renders;
  await w.revalidatePaged(7);
  const asked=w.seen.requests.slice(n).map(r=>r.body);
  /* Was "one request, offset 0 / limit 100" — a board-order prefix as long as
     the rows held. The rows are held per group now, so the check is the head
     of every group (per_group), then that group's own pages from where the
     head ends, at most the server's largest page each, until every held row
     is covered — and nothing beyond what is held. */
  const [head,...rest]=asked;
  const k=head&&head.per_group;
  ck('the restored rows are checked: the head of every group, then each group\'s held remainder',
     head && typeof k==='number' && head.group_id==null
     && rest.every(q=>q.group_id===1 && q.limit<=200)
     && rest.length>=1 && rest[0].offset===k
     && rest.reduce((m,q)=>Math.max(m,q.offset+q.limit),k)===held,
     JSON.stringify(asked.map(q=>[q.per_group,q.group_id,q.offset,q.limit])));
  ck('an unchanged answer redraws nothing', w.seen.renders===r0, w.seen.renders-r0);

  w.set(board(973,{tag:' (עודכן)'}));
  await w.revalidatePaged(7);
  ck('a changed answer replaces the rows and redraws once',
     w.seen.renders===r0+1 && w.Paged.rows[0].title.endsWith('(עודכן)'));
}

// ── only the unfiltered board is brought back ─────────────────────────────
{
  const w=world();
  w.st.filters.q='חומרים';
  w.set(board(3));
  await w.Paged.load(true);
  w.stashPaged(7); w.Paged.reset();
  w.st.filters.q='';                                   // openBoard clears the filters on the way in
  ck('a stash taken under a search is not shown as the whole board',
     w.restorePaged(7)===false && !w.Paged.on);
}

// ── nothing is kept that is not a finished answer ─────────────────────────
{
  const w=world();
  w.stashPaged(7);
  ck('a board that had no rows yet stashes nothing', !w._pagedCache.has(7));
  w.set(null,true);
  await w.Paged.load(true);
  w.stashPaged(7);
  ck('nor does a board whose page failed', !w._pagedCache.has(7));
}

// ── a check overtaken by something newer is dropped ───────────────────────
{
  const w=world(); await scrolled(w);
  w.stashPaged(7); w.Paged.reset(); w.restorePaged(7);
  w.set(board(973,{tag:' (ישן)'}));
  const check=w.revalidatePaged(7);
  w.Paged.seq++;                                       // a scroll page / a search went out meanwhile
  await check;
  ck('the older check does not overwrite what the newer question brought',
     !w.Paged.rows[0].title.endsWith('(ישן)'));

  const w2=world(); await scrolled(w2);
  w2.stashPaged(7); w2.Paged.reset(); w2.restorePaged(7);
  w2.set(board(973,{tag:' (ישן)'}));
  const c2=w2.revalidatePaged(7);
  w2.st.board={id:9,item_count:500,tasks:[]};         // another board was opened meanwhile
  await c2;
  ck('nor does it touch the board opened since', w2.seen.renders===2, w2.seen.renders);
}

// ── refused now: forgotten ────────────────────────────────────────────────
{
  const w=world(); await scrolled(w);
  w.stashPaged(7); w.Paged.reset(); w.restorePaged(7);
  w.set(null,true);
  await w.revalidatePaged(7);
  ck('a board the server now refuses is not kept to be shown again',
     !w._pagedCache.has(7));
}

// ── held past the largest page: every held row is checked, a page at a time ─
/* It used to check the first two hundred and keep the rest as they were. On a
   sorted board an edit moves rows across that line, and a fresh head glued to
   a stale tail loses the row that crossed it — so every held row is asked for
   again, never more than the server's largest page in one request. */
{
  const w=world();
  w.set(board(973));
  await w.Paged.load(true);
  for(let i=0;i<10 && w.Paged.rows.length<250;i++) await w.Paged.load(false,'1');
  const held=w.Paged.rows.length;
  w.stashPaged(7); w.Paged.reset(); w.restorePaged(7);
  const before=w.seen.requests.length;
  w.set(board(973,{tag:' (עודכן)'}));
  await w.revalidatePaged(7);
  const asked=w.seen.requests.slice(before).map(r=>r.body);
  // the request shape moved from offset/limit to per_group/group_id; the
  // largest-page bound and "every held row" are unchanged guarantees
  ck('the check asks for no more than the server\'s largest page at a time',
     asked.length>=1 && asked.every(q=>(q.per_group||q.limit||0)<=200),
     JSON.stringify(asked.map(q=>[q.per_group,q.group_id,q.offset,q.limit])));
  ck('and refreshes every held row, with the next page where it was',
     held>=250 && w.Paged.rows.length===held && w.Paged.gNext['1']===held
     && w.Paged.rows.every(r=>r.title.endsWith('(עודכן)')),
     JSON.stringify({held, now:w.Paged.rows.length, gNext:w.Paged.gNext}));
}

await tick();
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
