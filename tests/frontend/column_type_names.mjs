/* What the column types are called, and that no two of them collide.

   History: "חשבונות" was first renamed to "קישור". The word was already
   spoken for — the cross-board type's default title was "קישור" too — so the
   cross-board type became "קישור בין לוחות".

   Then a real "קישור" type arrived: a web address and the text shown for it
   (type `link`). That is what monday calls a link, and what a person looking
   for "קישור" in the picker expects, so it took the name, and the accounts
   type was deliberately renamed again, to "חשבון מקושר" — in the picker, in
   a new column's title, in the form builder and in its own cell editor's
   heading. The expectations below changed with that requirement; the checks
   that matter most did not: no two types share a name, and no two share a
   default title.
   Driven by tests/test_column_type_names.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grabConst(name, open, close){
  const m = new RegExp(`^const ${name}=\\${open}`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf(open,m.index), d=0;
  for(let j=i;j<src.length;j++){
    if(src[j]===open)d++; else if(src[j]===close){d--; if(!d) return src.slice(m.index,j+1)+';'; }
  }
}
const TYPES    = grabConst('COLUMN_TYPES','[',']');
const DEFAULTS = grabConst('COL_DEFAULTS','{','}');
const FIELDS   = /^const FORM_FIELD_TYPE_HE=.*$/m.exec(src)[0];

const {COLUMN_TYPES, COL_DEFAULTS, FORM_FIELD_TYPE_HE} =
  new Function([TYPES, DEFAULTS, FIELDS,
                'return {COLUMN_TYPES, COL_DEFAULTS, FORM_FIELD_TYPE_HE};'].join('\n'))();

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };

const accounts = COLUMN_TYPES.find(c=>c.type==='accounts');
const connect  = COLUMN_TYPES.find(c=>c.type==='connect');
const link     = COLUMN_TYPES.find(c=>c.type==='link');

ck('the accounts type is called חשבון מקושר', accounts && accounts.he==='חשבון מקושר', accounts&&accounts.he);
ck('a new one is titled that too', COL_DEFAULTS.accounts==='חשבון מקושר', COL_DEFAULTS.accounts);
ck('the form builder calls it the same thing', FORM_FIELD_TYPE_HE.accounts==='חשבון מקושר', FORM_FIELD_TYPE_HE.accounts);
ck('and its own cell editor is headed חשבון מקושר', /<h2>חשבון מקושר<\/h2>/.test(src));

// the web-address type is the one called קישור now
ck('the link type is called קישור', link && link.he==='קישור', link&&link.he);
ck('a new link column is titled קישור', COL_DEFAULTS.link==='קישור', COL_DEFAULTS.link);
ck('the form builder calls it קישור', FORM_FIELD_TYPE_HE.link==='קישור', FORM_FIELD_TYPE_HE.link);

// the word was already taken
ck('the cross-board type keeps its own name', connect && connect.he==='קישור בין לוחות', connect&&connect.he);
ck('and no longer defaults to the same title as this one',
   COL_DEFAULTS.connect!==COL_DEFAULTS.accounts && COL_DEFAULTS.connect!==COL_DEFAULTS.link,
   `${COL_DEFAULTS.connect} / ${COL_DEFAULTS.accounts} / ${COL_DEFAULTS.link}`);
ck('the form builder names the cross-board field קישור בין לוחות', FORM_FIELD_TYPE_HE.connect==='קישור בין לוחות', FORM_FIELD_TYPE_HE.connect);

// nothing else collides either
const fieldNames = Object.values(FORM_FIELD_TYPE_HE);
ck('no two form field types share a name',
   new Set(fieldNames).size===fieldNames.length,
   fieldNames.filter((l,i)=>fieldNames.indexOf(l)!==i).join(', '));
const labels = COLUMN_TYPES.map(c=>c.he);
ck('every type in the picker has a distinct name',
   new Set(labels).size===labels.length,
   labels.filter((l,i)=>labels.indexOf(l)!==i).join(', '));
const titles = Object.values(COL_DEFAULTS);
ck('and every default column title is distinct',
   new Set(titles).size===titles.length,
   titles.filter((t,i)=>titles.indexOf(t)!==i).join(', '));

/* A type the picker offers but COL_DEFAULTS never named was born under its own
   key: a long-text column on a Hebrew board came out headed "long_text", and
   "phone" was one entry short of the same. The title a new column starts with
   now falls back to the Hebrew name of its type. */
ck('a new column falls back to the Hebrew name of its type, not to the key',
   /const heName=\(COLUMN_TYPES\.find\(c=>c\.type===type\)\|\|\{\}\)\.he/.test(src) &&
   /const col=\{type,title:COL_DEFAULTS\[type\]\|\|heName\|\|type\}/.test(src));
const nameOf = t => COL_DEFAULTS[t] || (COLUMN_TYPES.find(c=>c.type===t)||{}).he;
ck('so a long-text column is headed טקסט ארוך', nameOf('long_text')==='טקסט ארוך', nameOf('long_text'));
ck('and a phone column טלפון', nameOf('phone')==='טלפון', nameOf('phone'));
const naked = COLUMN_TYPES.filter(c=>!nameOf(c.type));
ck('and no type in the picker is left to be born under its English key',
   naked.length===0, naked.map(c=>c.type).join(', '));

// the old word is still findable, because the type picker searches the blurb
ck('searching חשבון still finds it, through its description',
   (accounts.he+' '+accounts.desc+' '+accounts.type).includes('חשבון'),
   accounts.desc);

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
