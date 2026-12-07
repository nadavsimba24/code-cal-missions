/* A status cell holding the bare word is drawn as that word.
   Driven by tests/test_a_copied_status_shows_on_the_other_board.py.

   Runs the real statusCellView / statusCellPill out of index.html. An
   automation copying a status to another board wrote "פרק א" instead of
   {id,label,color}; the pill read that as nothing and showed "טרם הוגדר"
   while the item's data held the value (B3, 2026-12-07). */
import fs from 'fs';
import path from 'path';
import vm from 'vm';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const grab = name => {
  const m = new RegExp(`\\nfunction ${name}\\(([^)]*)\\)\\{[\\s\\S]*?\\n\\}`).exec(src);
  if(!m) throw new Error('not found: '+name);
  return m[0];
};

const COL={id:'c1',type:'status',options:[{id:'o_a',label:'פרק א',color:'#216edf'},
                                          {id:'o_b',label:'פרק ב',color:'#e484bd'}]};
const env={
  STATUS_UNSET:{label:'טרם הוגדר',color:'#c4c4c4'},
  STATUS_OPTS:[],
  esc:x=>String(x==null?'':x),
  customColumns:()=>[COL],
};
vm.createContext(env);
vm.runInContext(['statusColOpts','statusCellView','statusCellPill'].map(grab).join('\n'), env);

let fails=0;
const check=(ok,what)=>{ if(!ok){ fails++; console.log('FAIL: '+what); } };

const word=env.statusCellView('פרק א','c1');
check(word && word.label==='פרק א' && word.color==='#216edf',
      'the bare word is drawn as its option, colour included: '+JSON.stringify(word));
const whole=env.statusCellView({id:'o_b',label:'פרק ב',color:'#e484bd'},'c1');
check(whole && whole.label==='פרק ב', 'the whole option still draws');
check(env.statusCellView('','c1')===null, 'an empty string is still unset');
check(env.statusCellView(null,'c1')===null, 'null is still unset');
check(env.statusCellPill('פרק א','c1').includes('פרק א'), 'the pill shows the word, not "טרם הוגדר"');
check(env.statusCellPill('','c1').includes('טרם הוגדר'), 'an empty cell still reads "טרם הוגדר"');

if(fails){ process.exit(1); }
console.log('ok');
