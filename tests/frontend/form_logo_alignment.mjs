/* A form's logo stands where it was placed — right, centre or left.

   FormPaper is the one renderer behind the editor's canvas, the preview and
   the page a stranger fills in, so the place is decided there and nowhere
   else. Pinned:
   - a chosen place is the logo's own, whatever the text's alignment;
   - the side is PHYSICAL: a form aligned left is drawn ltr, and "ימין" must
     still mean the right-hand edge of the page, not the start of the line;
   - a form that never chose carries no style at all and inherits the
     paper's alignment, which is where its logo always stood;
   - a value outside the three draws nothing of its own.

   Driven by tests/test_form_design.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'form-paper.js'), 'utf8');
const FormPaper = new Function(src + '\nreturn FormPaper;')();

let fails = 0;
function logoWrap(design){
  const html = FormPaper.html({design: Object.assign({logo_token: 'tok1'}, design), components: []}, {});
  const m = html.match(/<div class="fv-logo-wrap"([^>]*)>/);
  return m ? m[1] : null;
}
function check(label, ok, got){
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${ok ? '' : `  (got: ${JSON.stringify(got)})`}`);
  if(!ok) fails++;
}

for(const where of ['right', 'center', 'left']){
  const w = logoWrap({logo_align: where, text_align: 'right'});
  check(`a logo placed ${where} is drawn ${where}`, w === ` style="text-align:${where}"`, w);
}
let w = logoWrap({logo_align: 'right', text_align: 'left'});
check('a logo placed right stays right on a form drawn left to right',
      w === ' style="text-align:right"', w);
w = logoWrap({logo_align: 'center', text_align: 'left'});
check('a centred logo on a left-aligned form is centred', w === ' style="text-align:center"', w);
w = logoWrap({text_align: 'center'});
check('a form that never chose leaves the logo with its text', w === '', w);
w = logoWrap({logo_align: '', text_align: 'left'});
check('an empty choice is no choice', w === '', w);
w = logoWrap({logo_align: 'top;color:red'});
check('a place outside the three draws nothing of its own', w === '', w);
const none = FormPaper.html({design: {logo_align: 'center'}, components: []}, {});
check('no logo, no wrapper', !none.includes('fv-logo-wrap'), none.slice(0, 80));

process.exit(fails ? 1 : 0);
