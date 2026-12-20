/* The widget editor, drawn headless out of index.html.
 *
 * It exists because of one report — "אני לא רואה את האופציה לבחור עמודה" —
 * and the cause was not a missing picker. The default calculation is a
 * count, a count needs no column (R03: "ספירת רשומות אינה מושפעת מריק
 * בעמודה"), so the picker is genuinely absent until somebody chooses a sum
 * or an average. Absent and unexplained reads as broken, which is what this
 * now pins: the picker appears when it should, and when it does not there is
 * a sentence saying why.
 *
 * The other two emptinesses are here for the same reason — a dashboard with
 * no source boards, and a board with no numeric column.
 *
 * Driven by tests/test_dashboard_editor.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const esc = s=>(s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const from = src.indexOf('Dash.Editor = {');
const code = src.slice(from, src.indexOf('\n};', from) + 3);

let html = '';
const stub = () => {};
const Dash = {fmt: m => String(m.result), chartBody: () => '<chart/>',
              listBody: () => '<list/>', _onBoard: false,
              onBoard(){ return this._onBoard; }};
new Function('esc','Dash','document','setHTML','showModal','closeModals','toast','api','st',
  code + '\nreturn 0;')(
  esc, Dash, {getElementById: id => (id === 'dw-body' ? {} : null)},
  (_el, h) => { html = h; }, stub, stub, stub, stub, {});
const E = Dash.Editor;

let pass = 0, fail = 0;
const ck = (n, c, x='') => { c ? (pass++, console.log('  OK   ' + n))
                               : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

const BOARD = {name:'הלוח שלי', cols:[{id:'c1', title:'H20 פתיחת שנה', type:'number'}], dates:[]};
function draw(calc, {boards, sources, onBoard} = {}){
  Dash._onBoard = !!onBoard;
  Dash.d = {id:1, config_version:1, can_edit:true,
            sources: sources === undefined ? [{board_id:7, groups:null}] : sources};
  E.boards = boards === undefined ? {7: BOARD} : boards;
  E.draft = E.blank();
  E.draft.metrics[0].calc = calc;
  if(calc !== 'count') E.draft.metrics[0].field = 'amount';
  html = '';
  E.paint();
  return html;
}

// ── the report: a count has no column picker, and must say so ──
const counting = draw('count');
ck('a count shows no column picker', !counting.includes('בחר עמודה'));
ck('…and says why, rather than leaving a hole',
   counting.includes('ספירה סופרת רשומות ואינה זקוקה לעמודה'));
ck('…and says what to choose to get one',
   counting.includes('בחרי חישוב אחר'));

// ── and the two that do ──
for(const calc of ['sum','avg']){
  const h = draw(calc);
  ck(`a ${calc} asks for a column`, h.includes('בחר עמודה'));
  ck(`…and offers the board's own numeric column`, h.includes('H20 פתיחת שנה'));
  ck(`…naming the board it is on`, h.includes('הלוח שלי'));
  ck(`…and says the mapping has to be approved`,
     h.includes('יש לאשר את המיפוי'));
}

// ── the two other emptinesses ──
const noBoards = draw('sum', {sources: []});
ck('a dashboard with no source boards says so', noBoards.includes('לא נבחרו לוחות מקור'));
ck('…and offers the picker', noBoards.includes('Dash.sourcesPanel()'));
ck('…instead of an empty column list', !noBoards.includes('בחר עמודה'));

const noCols = draw('sum', {boards: {7: {name:'לוח ריק', cols:[], dates:[]}}});
ck('a board with no numeric column says so', noCols.includes('אין בלוח עמודה מספרית'));
ck('…naming the three kinds that can be summed',
   noCols.includes('מספר, נוסחה או מראה'));
ck('…instead of a select with one empty row', !noCols.includes('בחר עמודה'));

// ── switching the calculation is what reveals it ──
Dash.d = {id:1, config_version:1, can_edit:true, sources:[{board_id:7, groups:null}]};
E.boards = {7: BOARD};
E.draft = E.blank();
html = ''; E.paint();
const before = html.includes('בחר עמודה');
html = ''; E.calc('sum');
ck('choosing a sum reveals the picker', !before && html.includes('בחר עמודה'));
ck('…and clears whatever mapping the count was carrying',
   Object.keys(E.draft.mapping).length === 0);

// ── the third widget kind: a list of the records themselves ──
const LBOARD = {name:'הלוח שלי',
  cols:[{id:'c1', title:'H20 פתיחת שנה', type:'number'}], dates:[],
  all:[{id:'c1', title:'H20 פתיחת שנה', type:'number'},
       {id:'c2', title:'הערה', type:'text'}]};
function drawList({boards, sources, onBoard} = {}){
  Dash._onBoard = !!onBoard;
  Dash.d = {id:1, config_version:1, can_edit:true,
            sources: sources === undefined ? [{board_id:7, groups:null}] : sources};
  E.boards = boards === undefined ? {7: LBOARD} : boards;
  E.draft = E.blank();
  E.kind('list');
  html = ''; E.paint();
  return html;
}
const list = drawList();
ck('a list offers the board\'s columns to show', list.includes('הערה') && list.includes('H20 פתיחת שנה'));
ck('…and no calculation, because it measures nothing', !list.includes('עמודה בכל לוח מקור'));
ck('…and says how many rows it will show', list.includes('כמה שורות להציג'));
ck('…and why a link column is not on offer', list.includes('נפתחות מתוך הפריט עצמו'));
const listNoSrc = drawList({sources: []});
ck('a list with no source board says so too', listNoSrc.includes('לא נבחרו לוחות מקור'));

// ticking a column puts it in the draft, under its board
E.listCol(7, 'c2', true);
ck('ticking a column records it under its board',
   (E.draft.display.columns['7'] || []).includes('c2'));
E.listCol(7, 'c2', false);
ck('…and unticking takes it out', !(E.draft.display.columns['7'] || []).includes('c2'));

// switching kinds does not leak one kind's settings into another
E.draft = E.blank(); E.kind('chart');
ck('a chart sends no list settings', E.body().display && Object.keys(E.body().display).length === 0);
E.kind('list');
ck('a list sends no chart settings', E.body().chart && Object.keys(E.body().chart).length === 0);

// ── a board dashboard reads the board it is a tab on, and says nothing
//    about sources — DASH-06.1, "הלוח המארח יהיה המקור היחיד והקבוע" ──
const onBoard = draw('count', {onBoard:true});
ck('a board dashboard draws no sources section', !onBoard.includes('מקורות'));
ck('…but still asks which records', onBoard.includes('אוכלוסיית רשומות'));
const standalone = draw('count');
ck('a standalone one does draw it', standalone.includes('מקורות'));

// ── the condition builder ──
const CB = {name:'הלוח שלי',
  cols:[{id:'n1', title:'תקציב', type:'number'}], dates:[], all:[],
  filt:[{id:'n1', title:'תקציב', type:'number'},
        {id:'d1', title:'מועד פגישה', type:'date'}],
  statuses:[{key:'done', label:'בוצע'}],
  members:[{id:4, name:'דנה'}], groups:[]};
function drawConds(){
  Dash._onBoard = true;
  Dash.d = {id:1, config_version:1, can_edit:true, sources:[{board_id:7, groups:null}]};
  E.boards = {7: CB};
  E.draft = E.blank();
  html=''; E.paint();
  return html;
}
drawConds();
ck('the filter section offers to add a condition', html.includes('הוספת תנאי'));
const fields = E.filterFields().map(f=>f.key);
ck('…over the four built-ins', ['title','status','assignees','due'].every(k=>fields.includes(k)));
ck('…and the board\'s own filterable columns', fields.includes('n1') && fields.includes('d1'));

// "מספר פגישות של משתמש מסוים"
E.addRule(); E.ruleSet(0,'field','assignees'); E.ruleSet(0,'operator','has');
E.ruleSet(0,'value','4');
let r = E.rules()[0];
ck('a condition on a person is a people/has rule',
   r.field==='assignees' && r.operator==='has' && r.value==='4');
ck('…and the person is picked from the board, not typed', html.includes('דנה'));

// "פגישה אחרי תאריך מסוים"
E.addRule(); E.ruleSet(1,'field','d1'); E.ruleSet(1,'operator','after');
E.ruleSet(1,'value','2026-03-01');
r = E.rules()[1];
ck('a condition on a date offers after', r.operator==='after' && r.value==='2026-03-01');
ck('…and a board column is mapped so the server can run it',
   (E.draft.mapping['7']||{}).d1 === 'd1');
ck('…and relative periods are offered beside an exact date', html.includes('7 הימים האחרונים'));

// the shape the server reads
const adv = E.body().filters.adv;
ck('the conditions are one AND group', adv && adv.operator==='and' && adv.rules.length===2);
ck('…and every rule carries field, operator and value',
   adv.rules.every(x=>x.type==='rule' && x.field && x.operator));
E.dropRule(1); E.dropRule(0);
ck('removing the last condition clears the filter entirely',
   !E.body().filters.adv);

// ── finding the distribution at all ──
// The report that produced this: "ניסיתי ליצור לפי עמודה מנהלת תפעול ואני
// לא רואה אופציה". The column WAS offered — under a widget kind she had not
// chosen, with nothing saying the kind is where that lives.
const PB = {name:'הלוח', cols:[], dates:[], all:[], filt:[], hidden:[],
            statuses:[], members:[], groups:[],
            dims:[{id:'p1', title:'מנהלת תפעול', type:'people'},
                  {id:'s1', title:'שלב', type:'status'}]};
function drawKind(kind){
  Dash._onBoard = true;
  Dash.d = {id:1, config_version:1, can_edit:true, sources:[{board_id:7, groups:null}]};
  E.boards = {7: PB};
  E.draft = E.blank();
  E.kind(kind);
  html=''; E.paint();
  return html;
}
const asNumbers = drawKind('numbers');
ck('the three kinds are shown as a choice, not hidden in a select',
   asNumbers.includes('av-card') && asNumbers.includes('aria-pressed'));
ck('…and each says what it produces', asNumbers.includes('כמה בכל ערך של עמודה'));
ck('…so a distribution is findable from the kind that makes one',
   asNumbers.includes('התפלגות'));
const asChart = drawKind('chart');
ck('choosing it asks what to distribute by', asChart.includes('התפלגות לפי'));
ck('…and offers the board\'s own people column', asChart.includes('מנהלת תפעול'));
ck('…and its status column', asChart.includes('שלב'));
ck('…grouped apart from the four built-in kinds', asChart.includes('עמודות הלוח'));
ck('a numbers widget offers no distribution, which is why it is said above',
   !asNumbers.includes('התפלגות לפי'));

// choosing a column dimension maps it, so the server can resolve it
E.dim('p1');
ck('choosing a column names it per board', (E.draft.mapping['7']||{}).p1 === 'p1');

// ── the built-ins a board has taken off itself ──
// "העמודות שמופיעות הם אינם העמודות של הלוח הנבחר". A monday import switches
// all four built-in columns off (`col_hidden`), and three of the four
// built-in distributions ARE those fields — so on an imported board the list
// named סטטוס, אדם and תאריך יעד above the board's own columns, and grouping
// by one of them drew the default status, nobody, or one "ללא ערך" bar.
const HID = {name:'לוח מיובא', cols:[], all:[], filt:[],
             hidden:['assignees','status','priority','due'],
             statuses:[], members:[], groups:[],
             dates:[{id:'d1', title:'מועד', type:'date'}],
             dims:[{id:'d1', title:'מועד', type:'date'},
                   {id:'s1', title:'שלב', type:'status'}]};
function drawChart(board, chart){
  Dash._onBoard = true;
  Dash.d = {id:1, config_version:1, can_edit:true, sources:[{board_id:7, groups:null}]};
  E.boards = {7: board};
  E.draft = E.blank();
  E.kind('chart');
  if(chart) E.draft.chart = chart;
  html=''; E.paint();
  return html;
}
const hid = drawChart(HID);
const dims = E.dimOptions().map(([v])=>v);
ck('a board that hides סטטוס is not offered a status distribution', !dims.includes('status'));
ck('…nor one by person when it hides אחראים', !dims.includes('person'));
ck('…while קבוצה stays, because a board cannot hide its groups', dims.includes('group'));
ck('…and the board\'s own columns are still there', hid.includes('שלב') && hid.includes('מועד'));
ck('…with a line saying why the built-ins are absent',
   hid.includes('ההתפלגות היא לפי העמודות של הלוח עצמו'));
ck('…naming them', hid.includes('סטטוס ואחראים'));
ck('a split by a hidden built-in is not offered either',
   !E.splitOptions().map(([v])=>v).includes('status')
   && !E.splitOptions().map(([v])=>v).includes('person'));
ck('…while לוח מקור and קבוצה are',
   E.splitOptions().map(([v])=>v).join() === ',group,board');

// The date dimension reads the due date only while nothing better is named.
ck('תאריך survives on a board that has a date column of its own',
   E.dimOptions().map(([v])=>v).includes('date'));
const dated = drawChart(HID, {type:'vbar', dimension:'date'});
ck('…and the mapping stops offering the due date it does not have',
   !dated.includes('>תאריך יעד<') && dated.includes('בחרי עמודת תאריך'));
const NODATE = {...HID, dates:[], dims:[{id:'s1', title:'שלב', type:'status'}]};
drawChart(NODATE);
ck('a board with neither a due date nor a date column loses תאריך too',
   !E.dimOptions().map(([v])=>v).includes('date'));

// A widget already configured with one keeps its option, and says what is
// wrong with it — dropping it would show one grouping and compute another.
drawChart(HID, {type:'pie', dimension:'status'});
ck('a widget already grouped by a hidden built-in still shows it',
   E.dimOptions().some(([v,l])=>v==='status' && l.includes('אינו מוצג בלוח')));

// …and none of this touches a board that shows its built-ins.
drawChart(PB);
ck('a board that shows them is offered all four',
   E.dimOptions().map(([v])=>v).join() === 'group,status,person,date');

// ── קבוצות להצגה — each widget chooses the groups it reads ────────────────
// The server always took {board_id, groups} per widget source and filtered by
// it; the editor sent every board as `groups:null`, so a widget could only
// measure whole boards. Asked for on 2026-12-20, for the dashboard module and
// for a board's dashboard tab alike.
const GB = {name:'חוזים', cols:[], dates:[],
            groups:[{id:31,name:'חוזים פעילים',color:'#00c875'},
                    {id:32,name:'חוזים שהסתיימו',color:'#c4c4c4'},
                    {id:33,name:'נוהל הצעת מחיר',color:'bad;color:red'}]};
const GB2 = {name:'ספקים', cols:[], dates:[], groups:[{id:41,name:'ספקים זמינים',color:'#579bfc'}]};
function drawGroups({onBoard=false, sources, dashSources, wSources=[], boards}={}){
  Dash._onBoard = onBoard;
  Dash.d = {id:1, config_version:1, can_edit:true,
            sources: dashSources || [{board_id:7, groups:null}]};
  E.boards = boards || {7: GB};
  E.draft = E.blank();
  E.draft.sources = JSON.parse(JSON.stringify(wSources));
  E.allBoards = !wSources.length;
  html = '';
  E.paint();
  return html;
}
let g = drawGroups();
ck('the editor offers «קבוצות להצגה»', g.includes('קבוצות להצגה'));
ck('…one checkbox per group of the board',
   (g.match(/Dash\.Editor\.toggleGroup\(7,/g)||[]).length === 3, g);
ck('…none ticked for a widget that reads every group',
   !/toggleGroup\(7,\d+,this\.checked\)/.test(g.replace(/<input type="checkbox" (?!checked)[^>]*>/g,'')));
ck('…and the note says nothing ticked is every group, future ones included',
   g.includes('אם לא סומנה אף קבוצה') && g.includes('שיתווספו בהמשך'));
ck('a colour that is not a colour does not reach the style attribute',
   !g.includes('bad;color:red') && g.includes('background:var(--grey)'));
ck('a board dashboard tab offers it too',
   drawGroups({onBoard:true}).includes('קבוצות להצגה'));

drawGroups();
E.toggleGroup(7, 31, true);
ck('ticking a group stores it on the widget source',
   JSON.stringify(E.draft.sources) === JSON.stringify([{board_id:7, groups:[31]}]),
   JSON.stringify(E.draft.sources));
ck('…and the save sends it', JSON.stringify(E.body().sources) === '[{"board_id":7,"groups":[31]}]');
ck('…drawn ticked', /<input type="checkbox" checked\s+onchange="Dash\.Editor\.toggleGroup\(7,31,/.test(html));
E.toggleGroup(7, 32, true);
ck('a second group joins the first', JSON.stringify(E.draft.sources[0].groups) === '[31,32]');
E.toggleGroup(7, 31, false); E.toggleGroup(7, 32, false);
ck('unticking the last one goes back to every board, every group — not an empty list',
   JSON.stringify(E.draft.sources) === '[]', JSON.stringify(E.draft.sources));

// a widget that named its boards keeps naming them
drawGroups({dashSources:[{board_id:7,groups:null},{board_id:8,groups:null}],
            wSources:[{board_id:7,groups:null}], boards:{7:GB, 8:GB2}});
E.toggleGroup(7, 33, true); E.toggleGroup(7, 33, false);
ck('a widget that named one board still names it after the last untick',
   JSON.stringify(E.draft.sources) === '[{"board_id":7,"groups":null}]', JSON.stringify(E.draft.sources));

// two boards: each is headed, and ticking a board keeps the other's groups
g = drawGroups({dashSources:[{board_id:7,groups:null},{board_id:8,groups:null}], boards:{7:GB, 8:GB2}});
ck('with two boards each is named over its groups', g.includes('חוזים') && g.includes('ספקים זמינים'));
E.toggleGroup(7, 31, true);
E.toggleSource(8, false);
ck('unticking another board keeps this board\'s groups',
   JSON.stringify(E.draft.sources) === '[{"board_id":7,"groups":[31]}]', JSON.stringify(E.draft.sources));
E.toggleSource(8, true);
ck('…and ticking it back adds it with every group',
   JSON.stringify(E.draft.sources) === '[{"board_id":7,"groups":[31]},{"board_id":8,"groups":null}]',
   JSON.stringify(E.draft.sources));

// the dashboard's own choice bounds what the widget is offered
g = drawGroups({dashSources:[{board_id:7, groups:[31,33]}]});
ck('a dashboard limited to two groups offers only those two',
   g.includes('חוזים פעילים') && g.includes('נוהל הצעת מחיר') && !g.includes('חוזים שהסתיימו'));

// a group deleted since it was ticked is not sent
drawGroups({wSources:[{board_id:7, groups:[31, 99]}]});
ck('a group no longer on the board is dropped from the save',
   JSON.stringify(E.body().sources) === '[{"board_id":7,"groups":[31]}]', JSON.stringify(E.body().sources));
drawGroups({wSources:[{board_id:7, groups:[99]}]});
ck('…and if it was the only one, the widget reads every group rather than failing to save',
   JSON.stringify(E.body().sources) === '[{"board_id":7,"groups":null}]');
drawGroups({wSources:[{board_id:9, groups:[5]}], boards:{7:GB}});
ck('a board whose groups could not be read keeps its choice',
   JSON.stringify(E.body().sources) === '[{"board_id":9,"groups":[5]}]');

// ── after the review: the dashboard bounds the widget, and changes are said ──
// A widget saved with a group, on a dashboard later narrowed to others, kept
// that group as an invisible tick nobody could take off.
g = drawGroups({dashSources:[{board_id:7, groups:[31]}], wSources:[{board_id:7, groups:[32]}]});
ck('a tick on a group the dashboard no longer includes is not drawn',
   !g.includes('חוזים שהסתיימו'), g);
ck('…is not sent', JSON.stringify(E.body().sources) === '[{"board_id":7,"groups":null}]',
   JSON.stringify(E.body().sources));
ck('…and the editor says the widget will read every group the dashboard allows',
   g.includes('בשמירה הווידג׳ט יחושב מכל הקבוצות'));
drawGroups({dashSources:[{board_id:7, groups:[31,33]}], wSources:[{board_id:7, groups:[32,33]}]});
E.toggleGroup(7, 31, true);
ck('ticking another group does not carry the excluded one along',
   JSON.stringify(E.draft.sources[0].groups) === '[33,31]', JSON.stringify(E.draft.sources));
g = drawGroups({wSources:[{board_id:7, groups:[31, 99]}]});
ck('a deleted group among others is said to go, and the rest stay',
   g.includes('תוסר בשמירה') && JSON.stringify(E.body().sources[0].groups) === '[31]');
ck('nothing is said when every tick is still on offer',
   !drawGroups({wSources:[{board_id:7, groups:[31]}]}).includes('כבר אינה בלוח'));

// the note tells the truth about "nothing ticked"
ck('on a dashboard that takes every group, nothing ticked includes future groups',
   drawGroups().includes('כולל קבוצות שיתווספו בהמשך'));
g = drawGroups({dashSources:[{board_id:7, groups:[31,33]}]});
ck('on a dashboard that chose groups, nothing ticked means the dashboard\'s choice',
   g.includes('מהקבוצות שהדשבורד כולל') && !g.includes('שיתווספו בהמשך'));

// a board that could not be read is not "a board without groups"
g = drawGroups({boards:{7:{name:'לוח חסום', cols:[]}}});
ck('a board whose groups were not read says so',
   g.includes('לא ניתן לקרוא את קבוצות הלוח') && !g.includes('אין בלוח הזה קבוצות'));

// reopening: an explicit list of every board with no group is "every board"
Dash._onBoard = false;
Dash.d = {id:1, config_version:1, can_edit:true,
          sources:[{board_id:7,groups:null},{board_id:8,groups:null}],
          widgets:[{id:5, type:'numbers', title:'ס', sources:[{board_id:7,groups:null},{board_id:8,groups:null}],
                    metrics:[{key:'m1',calc:'count'}]},
                   {id:6, type:'numbers', title:'ס', sources:[{board_id:7,groups:null}],
                    metrics:[{key:'m1',calc:'count'}]}]};
const realOpen = E.open; E.open = ()=>{};
E.edit(5);
ck('a widget listing every board with no group reopens as "every board"', E.allBoards === true);
E.boards = {7:GB, 8:GB2};
E.toggleGroup(7, 31, true); E.toggleGroup(7, 31, false);
ck('…so unticking in a later session hands it back to every board, future ones included',
   JSON.stringify(E.draft.sources) === '[]', JSON.stringify(E.draft.sources));
E.edit(6);
ck('a widget that named one board does not', E.allBoards === false);
E.open = realOpen;

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
