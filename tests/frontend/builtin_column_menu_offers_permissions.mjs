/* «הרשאות עמודה» on the built-in columns' menu.
   Driven by tests/test_builtin_column_menu_offers_permissions.py.

   The custom-column menu (colMenu) has long offered «הרשאות עמודה» to a board
   admin inside a saved table view. The four columns every board is born with
   — אחראים, סטטוס, עדיפות, תאריך יעד — now carry the same per-user permission
   on the server, and their menu is builtinColMenu. What is pinned:

   - the entry is there for those four keys, and opens ColPerms on that key;
   - it is not there for "item" (the item's own name cannot be withheld);
   - it is the board admin's, on the main table as well as inside a saved
     view, exactly the gate colMenu uses — from 21.10 it was offered only in a
     saved view, and someone checking the main table of board after board
     found it on no column and took the feature for missing;
   - ColPerms itself handles a built-in key: it opens (it used to look the key
     up among the custom columns, find nothing, and return in silence), shows
     the person's current override, and sends a change to the same endpoint,
     keeping the answer's builtin_perms for the next time it opens.

   No DOM: the functions are pulled out of index.html as text and run against
   stubs. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

const grab = name => {
  const m = new RegExp(`\\n(?:async )?function ${name}\\(([^)]*)\\)\\{[\\s\\S]*?\\n\\}`).exec(src);
  if (!m) throw new Error('not found: ' + name);
  return m[0];
};
const grabObj = name => {
  const m = new RegExp(`\\nconst ${name}\\s*=\\s*\\{[\\s\\S]*?\\n\\};`).exec(src);
  if (!m) throw new Error('not found: const ' + name);
  return m[0];
};

const BUILTIN_PERM_KEYS = ['assignees', 'status', 'priority', 'due'];
const ME = 1, BLIND = 42, OTHER = 43;

/* One sandbox: every global the two pieces of code might reach for, as a
   stub that records what it was asked. */
function sandbox({admin = true, view = 7} = {}) {
  const env = {
    popHtml: null, modalHtml: null, calls: [], toasts: [],
    st: {board: {id: 77, my_role: admin ? 'admin' : 'editor',
                 columns: [{id: 'c_budget', type: 'number', title: 'תקציב', perms: {[BLIND]: 'view'}}],
                 builtin_perms: {status: {[BLIND]: 'none'}},
                 col_labels: {status: 'מצב שלב'}}},
    Views: {active: view},
  };
  const stubs = {
    st: env.st, Views: env.Views,
    isBoardAdmin: () => env.st.board.my_role === 'admin',
    openCellPop: (_el, html) => { env.popHtml = html; },
    closeCellPops: () => {},
    showModal: html => { env.modalHtml = html; },
    closeModal: () => {},
    esc: s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
    permUsers: () => [{id: BLIND, name: 'עיוור', role: 'editor'}, {id: OTHER, name: 'אחר', role: 'editor'}],
    avatarInner: u => u.name[0],
    ROLE_HE: {editor: 'עורך', admin: 'מנהל', viewer: 'צופה'},
    CPERM_HE: {'': 'ברירת מחדל (לפי לוח)', view: 'צפייה בלבד', edit: 'עריכה', none: 'מוסתר'},
    customColumns: () => env.st.board.columns || [],
    BUILTIN_COLS: [{key: 'item', label: 'פריט'}, {key: 'assignees', label: 'אחראים'},
                   {key: 'status', label: 'סטטוס'}, {key: 'priority', label: 'עדיפות'},
                   {key: 'due', label: 'תאריך יעד'}],
    builtinLabel: (key, def) => (env.st.board.col_labels || {})[key] || def,
    meId: () => ME,
    withMe: o => JSON.stringify(Object.assign({actor_id: ME}, o)),
    toast: m => env.toasts.push(m),
    api: async (url, opt) => {
      env.calls.push({url, body: opt && opt.body ? JSON.parse(opt.body) : null});
      return {columns: env.st.board.columns, builtin_perms: {status: {[BLIND]: 'view'}}};
    },
    renderView: () => {}, refreshBoard: () => {}, loadBoard: async () => {},
    startColRename: () => {}, manageStatuses: () => {}, managePriorities: () => {},
    hideBuiltinCol: () => {}, findAnyTask: () => null,
    // «הוסף עמודה משמאל» — pinned by column_menu_add_column_left.mjs, not here
    addColLeftHTML: () => '',
  };
  const names = Object.keys(stubs);
  const body = grab('builtinColMenu') + '\n' + grabObj('ColPerms')
    + '\nreturn {builtinColMenu, ColPerms};';
  const fns = new Function(...names, body)(...names.map(n => stubs[n]));
  return Object.assign(env, fns);
}

const ev = () => ({stopPropagation() {}, currentTarget: {}});
const offers = (html, key) => !!html && html.includes('הרשאות עמודה')
  && new RegExp(`ColPerms\\.open\\(\\s*['"]${key}['"]\\s*\\)`).test(html);

// ── the menu ──
for (const key of BUILTIN_PERM_KEYS) {
  const s = sandbox();
  s.builtinColMenu(ev(), key);
  ck(`a board admin inside a saved view is offered «הרשאות עמודה» on ${key}`,
     offers(s.popHtml, key), s.popHtml ? s.popHtml.slice(0, 300) : 'no menu at all');
}
{
  const s = sandbox();
  s.builtinColMenu(ev(), 'item');
  ck('the item column is not offered «הרשאות עמודה» — its name cannot be withheld',
     s.popHtml != null && !s.popHtml.includes('הרשאות עמודה') && !/ColPerms\.open/.test(s.popHtml),
     s.popHtml || 'no menu at all');
}
{
  const s = sandbox({view: null});
  s.builtinColMenu(ev(), 'status');
  ck('on the main table (no saved view) a board admin is offered «הרשאות עמודה» too',
     offers(s.popHtml, 'status'), s.popHtml || 'no menu at all');
  ck('...and the rest of the menu is still there on the main table',
     s.popHtml != null && s.popHtml.includes('שנה שם'));
}
{
  const s = sandbox({view: 0});
  s.builtinColMenu(ev(), 'status');
  ck('a saved view whose id is 0 still counts as a saved view (Views.active!=null)',
     offers(s.popHtml, 'status'), s.popHtml || 'no menu at all');
}
{
  const s = sandbox({admin: false});
  s.builtinColMenu(ev(), 'status');
  ck('somebody who is not the board admin is offered no «הרשאות עמודה»',
     s.popHtml == null || !s.popHtml.includes('הרשאות עמודה'), s.popHtml);
}
{
  const s = sandbox();
  s.builtinColMenu(ev(), 'status');
  ck('the status menu still manages the statuses', !!s.popHtml && s.popHtml.includes('ניהול סטטוסים'));
}

// ── ColPerms on a built-in key ──
{
  const s = sandbox();
  let err = null;
  try { s.ColPerms.open('status'); } catch (e) { err = e; }
  ck('ColPerms opens for a built-in key instead of returning in silence',
     !err && s.modalHtml != null, err ? String(err) : 'no dialog was shown');
  const m = s.modalHtml || '';
  ck('...and names the column the way its header does',
     m.includes('מצב שלב') || m.includes('סטטוס'), m.slice(0, 200));
  ck('...and lists the people with a choice each',
     m.includes(`ColPerms.set(${BLIND}`) && m.includes(`ColPerms.set(${OTHER}`), m.slice(0, 400));
  ck('...and shows the override already set for a person (מוסתר for the restricted one)',
     /value="none"\s*selected/.test(m), m.slice(0, 600));
}
{
  const s = sandbox();
  let err = null;
  try {
    s.ColPerms.open('priority');
  } catch (e) { err = e; }
  ck('a built-in key with no overrides yet opens too', !err && s.modalHtml != null,
     err ? String(err) : 'no dialog');
}
{
  const s = sandbox();
  s.ColPerms.open('item');
  ck('ColPerms does not open a dialog for the item column', s.modalHtml == null,
     (s.modalHtml || '').slice(0, 200));
}
await (async () => {
  const s = sandbox();
  s.ColPerms.open('status');
  let err = null;
  try { await s.ColPerms.set(BLIND, 'view'); } catch (e) { err = e; }
  const c = s.calls[s.calls.length - 1];
  ck('a change is sent to the column-permission endpoint of that built-in key',
     !err && c && c.url === '/api/boards/77/columns/status/permissions',
     err ? String(err) : JSON.stringify(c));
  ck('...naming the person and the permission',
     c && c.body && c.body.user_id === BLIND && c.body.perm === 'view', JSON.stringify(c));
  ck('...and the answer\'s builtin_perms is kept, so the dialog reopens with it',
     s.st.board.builtin_perms && s.st.board.builtin_perms.status
       && s.st.board.builtin_perms.status[BLIND] === 'view',
     JSON.stringify(s.st.board.builtin_perms));
  ck('...and the custom columns are not lost on the way',
     Array.isArray(s.st.board.columns) && s.st.board.columns.length === 1);

  await s.ColPerms.set(BLIND, '');
  const c2 = s.calls[s.calls.length - 1];
  ck('choosing «ברירת מחדל» clears the override (perm null)',
     c2 && c2.body && c2.body.perm === null, JSON.stringify(c2));
})();
await (async () => {
  // the custom-column path must still work exactly as it did
  const s = sandbox();
  s.ColPerms.open('c_budget');
  ck('ColPerms still opens for a custom column', s.modalHtml != null && s.modalHtml.includes('תקציב'));
  await s.ColPerms.set(BLIND, 'none');
  const c = s.calls[s.calls.length - 1];
  ck('...and sends to that column\'s endpoint',
     c && c.url === '/api/boards/77/columns/c_budget/permissions', JSON.stringify(c));
})();

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
