/* A question opens holding its default — in the control itself.

   FormPaper draws the editor's canvas, the preview and the page a stranger
   fills in, so a default is put into the control there: a value, a tick, a
   selected option, ticked boxes. Pinned per kind of control, plus:
   - "today" on a date is the day the page is opened, not a stored date;
   - a default the column no longer offers selects nothing;
   - a default is escaped like every other value on the page;
   - a question with no default opens empty, as it always did.

   Driven by tests/test_form_default_value.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'form-paper.js'), 'utf8');
const FormPaper = new Function(src + '\nreturn FormPaper;')();

let fails = 0;
const q = (type, def, extra) => FormPaper.inputHTML(Object.assign(
  {id: 7, kind: 'question', type, label: 'ש', settings: def === undefined ? {} : {default: def}}, extra || {}),
  {fill: true});
function check(label, ok, got){
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${ok ? '' : `\n     got: ${got}`}`);
  if(!ok) fails++;
}

let h = q('text', 'חיפה');
check('a text opens with its default', /<input[^>]*value="חיפה"/.test(h), h);
h = q('number', '42');
check('a number opens with its default', /type="number"[^>]*value="42"/.test(h), h);
h = q('email', 'a@b.co');
check('an email opens with its default', /value="a@b.co"/.test(h), h);
h = q('phone', '050-1234567');
check('a phone opens with its default', /type="tel"[^>]*value="050-1234567"/.test(h), h);
h = q('long_text', 'שורה');
check('a long text opens with its default', /<textarea[^>]*>שורה<\/textarea>/.test(h), h);
h = q('date', '2026-03-01');
check('a date opens with its default', /type="date"[^>]*value="2026-03-01"/.test(h), h);

const n = new Date(), p2 = x => String(x).padStart(2, '0');
const today = `${n.getFullYear()}-${p2(n.getMonth()+1)}-${p2(n.getDate())}`;
h = q('date', 'today');
check('"today" is the day the page is opened', h.includes(`value="${today}"`) && !h.includes('value="today"'), h);

h = q('checkbox', true);
check('a tick opens ticked', /type="checkbox"[^>]*checked/.test(h), h);
h = q('checkbox');
check('a tick with no default opens unticked', !h.includes('checked'), h);

const opts = [{value: 'todo', label: 'לביצוע'}, {value: 'doing', label: 'בטיפול'}];
h = q('status', 'doing', {options: opts});
check('a status opens on its default option', /<option value="doing" selected>/.test(h) && !/value="todo" selected/.test(h), h);
h = q('status', 'gone', {options: opts});
check('a default the column dropped selects nothing', !h.includes('selected'), h);

const tags = [{value: 'א', label: 'א'}, {value: 'ב', label: 'ב'}, {value: 'ג', label: 'ג'}];
h = q('dropdown', ['א', 'ג'], {options: tags});
check('a multi-select opens with its default boxes ticked',
  /value="א" checked/.test(h) && /value="ג" checked/.test(h) && !/value="ב" checked/.test(h), h);

h = q('text', '"><script>x</script>');
check('a default is escaped', !h.includes('<script>') && h.includes('&quot;&gt;&lt;script&gt;'), h);

h = q('text');
check('no default, no value', !h.includes('value='), h);

process.exit(fails ? 1 : 0);
