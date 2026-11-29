/* A web address in a text cell can be opened and copied.

   monday's "link" column has no column of its own here, so the importer
   brings it in as text — "label — https://…", or the bare address. A text
   cell is an <input>, so on board 262 the address could be neither clicked
   (a click put the caret in the box) nor copied on its own (that meant
   selecting exactly the address out of the label). The cell now carries an
   "open" link and a "copy" button when its value holds an address, and is the
   bare input, as before, when it does not.

   Runs the real cellUrl, cellLinks, copyCellUrl and customCellHTML out of
   index.html. Driven by tests/test_a_link_in_a_text_cell_opens_and_copies.py. */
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
const esc = s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
const copied=[], toasts=[];
const api = new Function('esc','cellValue','copyToClipboard','toast',
  [grab('cellUrl'), grab('cellLinks'), grab('copyCellUrl'), grab('customCellHTML'),
   'return {cellUrl, cellLinks, copyCellUrl, customCellHTML};'].join('\n'))
  (esc, (t,id)=>(t.custom_fields||{})[id], (txt,done)=>{copied.push(txt);done();}, m=>toasts.push(m));

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };

// ── which values hold an address ──
ck('the importer\'s "label — address" gives the address',
   api.cellUrl('אתר העירייה — https://www.example.gov.il/a?b=1') === 'https://www.example.gov.il/a?b=1');
ck('monday\'s own "label - address" gives the address',
   api.cellUrl('מסמך - https://example.com/doc') === 'https://example.com/doc');
ck('a bare address is itself', api.cellUrl('http://example.com') === 'http://example.com');
ck('a bare www. is opened over https', api.cellUrl('www.example.com/x') === 'https://www.example.com/x');
ck('a full stop ending the sentence is not part of the address',
   api.cellUrl('ראו https://example.com/x.') === 'https://example.com/x');
ck('plain text holds no address', api.cellUrl('סתם טקסט') === '');
ck('an empty cell holds no address', api.cellUrl('') === '' && api.cellUrl(null) === '');
ck('javascript: is never an address', api.cellUrl('javascript:alert(1)') === '');
ck('nor is data:', api.cellUrl('data:text/html,<b>x</b>') === '');

// ── the cell ──
const col={id:'c1',type:'text'};
const cell = api.customCellHTML(col,{id:7,custom_fields:{c1:'אתר — https://example.com/p'}});
ck('a cell with an address opens it, in a new tab',
   cell.includes('href="https://example.com/p"') && cell.includes('target="_blank"'), cell);
ck('without handing the opened page this one', cell.includes('rel="noopener noreferrer"'), cell);
ck('and offers to copy it', cell.includes('copyCellUrl(event,this)') && cell.includes('data-url="https://example.com/p"'), cell);
ck('the label is still there to edit', /<input class="cc-inp" value="אתר — https:\/\/example.com\/p"/.test(cell), cell);
ck('the open and copy controls say what they do',
   cell.includes('aria-label="פתח קישור"') && cell.includes('aria-label="העתק קישור"'), cell);

const plain = api.customCellHTML(col,{id:7,custom_fields:{c1:'סתם'}});
ck('a cell with no address is the bare input, as before',
   !plain.includes('cc-links') && plain.includes('<input class="cc-inp" value="סתם"'), plain);

const evil = api.customCellHTML(col,{id:7,custom_fields:{c1:'https://x.com/"><img src=x onerror=alert(1)>'}});
ck('an address cannot break out of its attribute', !evil.includes('<img'), evil);

const lt = api.customCellHTML({id:'c2',type:'long_text'},{id:7,custom_fields:{c2:'שורה\nhttps://example.com/l'}});
ck('a paragraph cell with an address opens it too', lt.includes('href="https://example.com/l"'), lt);

// ── copying ──
api.copyCellUrl({stopPropagation(){}}, {getAttribute:k=>k==='data-url'?'https://example.com/p':null});
ck('copy puts only the address on the clipboard', copied[0] === 'https://example.com/p', JSON.stringify(copied));
ck('and says so', toasts[0] === 'הקישור הועתק', JSON.stringify(toasts));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
