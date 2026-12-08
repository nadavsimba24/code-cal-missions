/* The mapping dialog offers a connect column only against one linking to the
   same board. Driven by tests/test_a_mapping_carries_the_customer_link_dialog.py.

   Runs the real Automations._mapFits out of index.html — the rule the server
   holds a mapping to (_map_problems), said as the shape of the list. */
import fs from 'fs';
import path from 'path';
import vm from 'vm';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const m = /\n  _mapFits\(s,t\)\{[\s\S]*?\n  \},/.exec(src);
if(!m){ console.log('FAIL: _mapFits not found'); process.exit(1); }
const env={};
vm.createContext(env);
vm.runInContext('var A={'+m[0].trim().replace(/,$/,'')+'};', env);
const fits=(s,t)=>env.A._mapFits(s,t);

let fails=0;
const check=(ok,what)=>{ if(!ok){ fails++; console.log('FAIL: '+what); } };
const cust={kind:'link',type:'connect',boards:[250]};
check(fits(cust,{kind:'link',type:'connect',boards:[250]}), 'two columns linking to לקוחות pair');
check(!fits(cust,{kind:'link',type:'connect',boards:[99]}), 'a column linking elsewhere is not offered');
check(!fits(cust,{kind:'link',type:'connect',boards:null}), 'a column whose boards are unknown is not offered');
check(fits({kind:'status',type:'status'},{kind:'status',type:'status'}), 'two statuses still pair');
check(!fits({kind:'text',type:'text'},{kind:'status',type:'status'}), 'kinds that differ still do not');

if(fails) process.exit(1);
console.log('ok');
