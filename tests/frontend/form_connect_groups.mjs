/* "קבוצות להצגה" — the form builder's setting that cuts a connect question to
   some groups of the linked board.

   Pinned here, on the real FormEditor methods out of index.html:
   - the setting is drawn for a connect question and for nothing else, and
     not for a connect column that links no board;
   - the linked board's groups are fetched once per board, shown "טוען…"
     meanwhile, and drawn as one native checkbox each (keyboard-reachable,
     inside a role="group" that names itself), the saved ones ticked;
   - a group's name is escaped, and its colour cannot break out of the style
     attribute it is put in;
   - ticking and unticking edits settings.groups through editComp, keeps the
     question's other settings, never mutates the saved object in place, and
     an empty choice is no key at all rather than an empty list;
   - a board the builder may not open is said in words; a failed fetch
     offers a retry, and the retry asks again;
   - a saved group that is on none of the linked boards is shown as deleted
     (still ticked, so it can be unticked) — but only once every board has
     answered, since a group on a board we could not read is not deleted;
   - two linked boards are headed by their names;
   - an answer that arrives after another form was opened is thrown away.

   The api stub answers both the board route and GET /api/boards/{id}/groups
   (the route the backend added for this picker), so the behaviour here holds
   whichever one the builder asks. Which one it SHOULD ask is pinned by the
   driving pytest file, against the source.

   Driven by tests/test_form_connect_groups.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

function grabLine(re){ const m = re.exec(src); if(!m) throw new Error('not found: ' + re); return m[0]; }
/* a method of a top-level object literal, up to where the next member begins */
function grabMethod(obj, name){
  const o = new RegExp(`^const ${obj} *= *\\{`, 'm').exec(src);
  if(!o) throw new Error('not found: ' + obj);
  const re = new RegExp(`^  (?:async )?${name}\\(`, 'mg'); re.lastIndex = o.index;
  const m = re.exec(src);
  if(!m) throw new Error('not found: ' + obj + '.' + name);
  const next = /\n  (?:\/\*|(?:async )?[A-Za-z_$][\w$]*\(|[A-Za-z_$][\w$]*:)/g; next.lastIndex = m.index + 1;
  const n = next.exec(src);
  return src.slice(m.index, n ? n.index : undefined).trim().replace(/,$/, '');
}

const METHODS = ['groupsHTML', 'safeColor', 'loadLinkGroups', 'retryLinkGroups',
                 'paintGroups', 'setGroup'];

/* ── the world the methods run in ── */
let cols = [];
const st = {boards: []};
const calls = [];                 // every api path asked
let answer = () => { throw new Error('no answer set'); };
const api = async p => { calls.push(p); return answer(p); };
const painted = {html: null};
const document = {getElementById: id => id === 'fv-c-groups'
  ? {set outerHTML(h){ painted.html = h; }} : null};

const make = new Function('customColumns', 'st', 'api', 'document',
  [grabLine(/^const esc = .*$/m),
   'const FE={', METHODS.map(m => grabMethod('FormEditor', m)).join(',\n'), '};',
   'return {FE, esc};'].join('\n'));
const {FE: methods, esc} = make(() => cols, st, api, document);

const edits = [];
function editor(components, sel){
  const fe = Object.assign({}, methods);
  fe.id = 9; fe.linkGroups = {}; fe.sel = sel;
  fe.form = {components};
  fe.editComp = (cid, key, value) => edits.push({cid, key, value});
  fe.selected = function(){ return this.form.components.find(c => c.id === this.sel) || null; };
  fe.fieldOf = key => {
    const c = cols.find(x => x.id === key);
    return c ? {key, type: c.type} : (key === 'title' ? {key, type: 'text'} : null);
  };
  return fe;
}
const tick = () => new Promise(r => setTimeout(r, 0));

/* A board's groups, answered in whichever shape the route asked has. */
function boardAnswer(boards){
  return p => {
    const m = /^\/api\/boards\/(\d+)(\/groups)?(?:\?.*)?$/.exec(p);
    if(!m) throw new Error('unexpected request: ' + p);
    const b = boards[m[1]];
    if(b instanceof Error) throw b;
    return m[2] ? b.groups.map(g => ({...g})) : {id: +m[1], name: b.name, groups: b.groups, tasks: []};
  };
}
const err = status => Object.assign(new Error('x ' + status), {status});

let fails = 0;
function check(label, ok, got){
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${ok ? '' : `\n     got: ${String(got).slice(0, 600)}`}`);
  if(!ok) fails++;
}
const boxes = h => (h.match(/type="checkbox"/g) || []).length;
const ticked = (h, gid) => new RegExp(`<input type="checkbox" checked\\s+onchange="FormEditor\\.setGroup\\(\\d+,${gid},this\\.checked\\)"`).test(h);
const unticked = (h, gid) => new RegExp(`<input type="checkbox" \\s*onchange="FormEditor\\.setGroup\\(\\d+,${gid},this\\.checked\\)"`).test(h);

const CONTRACTS = 50, ACTIVE = 501, INACTIVE = 502;
const BOARDS = {[CONTRACTS]: {name: 'חוזים', groups: [
  {id: ACTIVE, name: 'חוזים פעילים', color: '#00c875'},
  {id: INACTIVE, name: 'חוזים לא פעילים', color: '#c4c4c4'}]}};

/* ── not every question has it ── */
cols = [{id: 'c_link', type: 'connect', title: 'חוזה', connect: {board_ids: [CONTRACTS]}},
        {id: 'c_none', type: 'connect', title: 'לא מקושר', connect: {board_ids: []}},
        {id: 'c_text', type: 'text', title: 'הערות'}];
{
  const fe = editor([]);
  check('a text question has no groups setting',
    fe.groupsHTML({id: 1, kind: 'question', field_key: 'c_text'}, {type: 'text'}) === '');
  check('a built-in question has no groups setting',
    fe.groupsHTML({id: 1, kind: 'question', field_key: 'title'}, {type: 'text'}) === '');
  check('a connect column that links no board has no groups setting',
    fe.groupsHTML({id: 1, kind: 'question', field_key: 'c_none'}, {type: 'connect'}) === '');
  check('nothing was fetched for them', calls.length === 0, calls);
}

/* ── loading, then the list ── */
{
  calls.length = 0; painted.html = null;
  answer = boardAnswer(BOARDS);
  const q = {id: 7, kind: 'question', field_key: 'c_link', settings: {groups: [ACTIVE], default: 'x'}};
  const fe = editor([q], 7);
  let h = fe.groupsHTML(q, {type: 'connect'});
  check('a connect question is offered "קבוצות להצגה"', h.includes('קבוצות להצגה'), h);
  check('…shown loading while the groups are fetched', h.includes('טוען קבוצות'), h);
  check('…and the linked board is asked for once', calls.length === 1 &&
    new RegExp(`^/api/boards/${CONTRACTS}(/groups)?(\\?|$)`).test(calls[0]), calls);
  fe.groupsHTML(q, {type: 'connect'});
  check('a second draw while loading does not ask again', calls.length === 1, calls);
  await tick(); await tick();
  check('the answer repaints the setting in place', painted.html && painted.html.includes('חוזים פעילים'),
    painted.html);
  h = fe.groupsHTML(q, {type: 'connect'});
  check('a third draw, after the answer, does not ask again', calls.length === 1, calls);
  check('one checkbox per group', boxes(h) === 2, h);
  check('the saved group is ticked', ticked(h, ACTIVE), h);
  check('the other is not', unticked(h, INACTIVE), h);
  check('each group is named', h.includes('חוזים פעילים') && h.includes('חוזים לא פעילים'), h);
  check('every box is inside a label, so its name is its accessible name',
    (h.match(/<label class="fv-chk"><input type="checkbox"/g) || []).length === 2, h);
  check('the list is a group that names itself',
    /role="group"[^>]*aria-labelledby="fv-c-groups-l"/.test(h) && h.includes('id="fv-c-groups-l"'), h);
  check('the note says an empty choice is every group', h.includes('מכל הקבוצות'), h);
  check('one board is still named, so it is clear whose groups these are',
    (h.match(/fv-grp-b/g) || []).length === 1 && h.includes('מהלוח:'), h);
  check('a single linked board shows nothing as deleted', !h.includes('קבוצה שנמחקה'), h);
}

/* ── names and colours cannot break the markup ── */
{
  calls.length = 0;
  answer = boardAnswer({[CONTRACTS]: {name: 'חוזים', groups: [
    {id: 601, name: '<img src=x onerror=alert(1)>', color: 'red;background:url(//evil)'},
    {id: 602, name: 'בטוח', color: '"><script>x</script>'},
    {id: 603, name: 'ירוק', color: '#00c875'}]}});
  const q = {id: 8, kind: 'question', field_key: 'c_link', settings: {}};
  const fe = editor([q], 8);
  fe.groupsHTML(q, {type: 'connect'}); await tick(); await tick();
  const h = fe.groupsHTML(q, {type: 'connect'});
  check('a group name is escaped', !h.includes('<img') && h.includes('&lt;img src=x'), h);
  check('a colour cannot add a second declaration', !h.includes('url(//evil)'), h);
  check('a colour cannot close the attribute', !h.includes('<script>'), h);
  check('a real colour is kept', h.includes('background:#00c875'), h);
  check('a bad colour is drawn grey', (h.match(/background:var\(--grey\)/g) || []).length === 2, h);
  check('nothing ticked when nothing is saved', !/type="checkbox" checked/.test(h), h);
  check('safeColor keeps a short hex', methods.safeColor('#0af') === '#0af');
  check('safeColor keeps a palette variable', methods.safeColor('var(--green)') === 'var(--green)');
  check('safeColor turns an expression grey', methods.safeColor('expression(alert(1))') === 'var(--grey)');
}

/* ── ticking and unticking ── */
{
  edits.length = 0;
  const saved = {groups: [ACTIVE], default: 'x', min: '1'};
  const q = {id: 7, kind: 'question', field_key: 'c_link', settings: saved};
  const fe = editor([q], 7);
  fe.setGroup(7, INACTIVE, true);
  let e = edits.pop();
  check('ticking adds the group through editComp', e && e.cid === 7 && e.key === 'settings'
    && JSON.stringify([...e.value.groups].sort()) === JSON.stringify([ACTIVE, INACTIVE]), JSON.stringify(e));
  check('…keeping the question\'s other settings', e && e.value.default === 'x' && e.value.min === '1',
    JSON.stringify(e));
  check('…and not mutating the saved settings in place',
    JSON.stringify(saved.groups) === JSON.stringify([ACTIVE]), JSON.stringify(saved));
  fe.setGroup(7, ACTIVE, true);
  e = edits.pop();
  check('ticking a group already there does not list it twice',
    e && e.value.groups.filter(g => g === ACTIVE).length === 1, JSON.stringify(e));
  fe.setGroup(7, ACTIVE, false);
  e = edits.pop();
  check('unticking the last group leaves no groups key at all',
    e && !('groups' in e.value) && e.value.default === 'x', JSON.stringify(e));
  q.settings = {groups: [ACTIVE, 999]};
  fe.setGroup(7, ACTIVE, false);
  e = edits.pop();
  check('unticking one keeps the others, even one not on screen',
    e && JSON.stringify(e.value.groups) === JSON.stringify([999]), JSON.stringify(e));
  fe.setGroup(12345, ACTIVE, true);
  check('a question that is not on the form is not edited', edits.length === 0, JSON.stringify(edits));
  const h = (() => { const f2 = editor([q], 7); f2.linkGroups[CONTRACTS] = {state: 'ok', name: 'חוזים',
    groups: BOARDS[CONTRACTS].groups}; return f2.groupsHTML({...q, settings: {groups: [ACTIVE]}}, {type: 'connect'}); })();
  check('each box calls setGroup with its own group and its tick',
    h.includes(`FormEditor.setGroup(7,${ACTIVE},this.checked)`)
    && h.includes(`FormEditor.setGroup(7,${INACTIVE},this.checked)`), h);
}

/* ── a board the builder cannot open, and a fetch that fails ── */
{
  calls.length = 0;
  answer = boardAnswer({[CONTRACTS]: err(403)});
  const q = {id: 7, kind: 'question', field_key: 'c_link', settings: {groups: [ACTIVE]}};
  const fe = editor([q], 7);
  fe.groupsHTML(q, {type: 'connect'}); await tick(); await tick();
  let h = fe.groupsHTML(q, {type: 'connect'});
  check('403 is said in words', h.includes('אין לך גישה ללוח המקושר'), h);
  check('…with no boxes to tick', boxes(h) === 0, h);
  check('…and a saved group on it is not called deleted', !h.includes('קבוצה שנמחקה'), h);

  calls.length = 0;
  answer = boardAnswer({[CONTRACTS]: err(404)});
  const fe4 = editor([q], 7);
  fe4.groupsHTML(q, {type: 'connect'}); await tick(); await tick();
  check('404 is the same as 403 to the builder',
    fe4.groupsHTML(q, {type: 'connect'}).includes('אין לך גישה ללוח המקושר'));

  calls.length = 0;
  answer = boardAnswer({[CONTRACTS]: err(500)});
  const fe5 = editor([q], 7);
  fe5.groupsHTML(q, {type: 'connect'}); await tick(); await tick();
  h = fe5.groupsHTML(q, {type: 'connect'});
  check('a failed fetch says so and offers a retry',
    h.includes('טעינת הקבוצות נכשלה') && h.includes(`FormEditor.retryLinkGroups(${CONTRACTS})`), h);
  check('…a retry that is a real button', /<button type="button"[^>]*fv-grp-retry/.test(h), h);
  check('…and a saved group is not called deleted while we do not know', !h.includes('קבוצה שנמחקה'), h);
  answer = boardAnswer(BOARDS);
  const before = calls.length;
  fe5.retryLinkGroups(CONTRACTS); await tick(); await tick();
  check('the retry asks again', calls.length === before + 1, calls);
  h = fe5.groupsHTML(q, {type: 'connect'});
  check('…and the list arrives', boxes(h) === 2 && ticked(h, ACTIVE), h);
}

/* ── a saved group the board no longer has ── */
{
  answer = boardAnswer(BOARDS);
  const q = {id: 7, kind: 'question', field_key: 'c_link', settings: {groups: [ACTIVE, 777]}};
  const fe = editor([q], 7);
  fe.groupsHTML(q, {type: 'connect'}); await tick(); await tick();
  const h = fe.groupsHTML(q, {type: 'connect'});
  check('a saved group that is gone is shown as deleted', h.includes('קבוצה שנמחקה'), h);
  check('…ticked, so unticking it is how it is dropped', ticked(h, 777), h);
}

/* ── two linked boards ── */
{
  calls.length = 0;
  cols = [{id: 'c_two', type: 'connect', title: 'חוזה או הצעה', connect: {board_ids: [CONTRACTS, 60]}}];
  st.boards = [{id: 60, name: 'הצעות מחיר'}];
  answer = boardAnswer({...BOARDS, 60: {name: 'הצעות מחיר', groups: [{id: 701, name: 'הצעות פתוחות', color: '#579bfc'}]}});
  const q = {id: 7, kind: 'question', field_key: 'c_two', settings: {groups: [701]}};
  const fe = editor([q], 7);
  fe.groupsHTML(q, {type: 'connect'}); await tick(); await tick();
  const h = fe.groupsHTML(q, {type: 'connect'});
  check('each linked board is asked once', calls.length === 2, calls);
  check('each board is headed by its name',
    (h.match(/fv-grp-b/g) || []).length === 2 && h.includes('חוזים') && h.includes('הצעות מחיר'), h);
  check('the groups of both boards are offered', boxes(h) === 3 && ticked(h, 701), h);
}

/* ── an answer for a form no longer open ── */
{
  cols = [{id: 'c_link', type: 'connect', title: 'חוזה', connect: {board_ids: [CONTRACTS]}}];
  painted.html = null;
  let release;
  answer = () => new Promise(r => { release = () => r({id: CONTRACTS, name: 'חוזים', groups: BOARDS[CONTRACTS].groups, tasks: []}); })
    .then(x => x);
  const answerGroups = answer;
  answer = p => /\/groups$/.test(p.split('?')[0])
    ? answerGroups(p).then(b => b.groups) : answerGroups(p);
  const q = {id: 7, kind: 'question', field_key: 'c_link', settings: {}};
  const fe = editor([q], 7);
  fe.groupsHTML(q, {type: 'connect'});
  fe.id = 10;                         // another form was opened meanwhile
  release(); await tick(); await tick(); await tick();
  check('a late answer for another form is not painted', painted.html === null, painted.html);
}

process.exit(fails ? 1 : 0);
