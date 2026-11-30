/* A whole circle is tagged at once — "צוותים" in the tag menu, as monday has it.

   After the board's people the menu offers «כל מי שבלוח הזה» and «כל מי
   שמשויך לפריט הזה», and «כל האורחים בלוח הזה» on a board that has a guest.
   Each is a phrase in the text, read by the server the way it reads "@Name"
   (TEAM_TAGS in main.py) — so picking one writes the phrase and leaves
   `mentions`, which holds accounts, alone. Once everybody is tagged already a
   circle tells nobody anything new, and it is not offered.

   Driven by tests/test_a_whole_circle_is_tagged_at_once.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const at = src.indexOf('const Chat = {');
const chatSrc = src.slice(at, src.indexOf('\n};', at)) + '\n};';

const ME = 7;
const BASE = [{id:7, name:'רינה כהן'}, {id:8, name:'דנה לוי'}, {id:9, name:'יוסי מזרחי'}];

function chat(text, people){
  people = people || BASE;
  const ta = {value: text || '', selectionStart:(text||'').length,
              focus(){}, setSelectionRange(a){ this.selectionStart=a; }};
  const c = new Function('boardPeople','meId','st','document','esc','avatarInner',
                         'closeCellPops','openCellPop',
                         chatSrc + '\nreturn Chat;')(
    () => people.slice(), () => ME,
    {users: people.slice(), board:{id:1, members: people.slice()}},
    {getElementById: (id) => (id === 'comp-text' ? ta : {}), querySelector: () => null},
    x => String(x == null ? '' : x), () => '', () => {}, () => {});
  c.mentions = [];
  c._floated = '';
  c._float = (anchor, html) => { c._floated = html; };
  c.syncHL = () => {};
  return {c, ta};
}

let pass=0, fail=0;
const ck=(n,ok,x='')=>{ ok?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,300):''))); };
const names = c => c._mention.matches.map(u=>u.name);

{
  const {c} = chat('@');
  c._openMention({query:'', start:0, pos:1});
  ck('the circles follow the people',
     names(c).join() === 'דנה לוי,יוסי מזרחי,כל מי שבלוח הזה,כל מי שמשויך לפריט הזה', names(c));
  ck('...under the headings אנשים and צוותים',
     c._floated.indexOf('>אנשים<') >= 0 && c._floated.indexOf('>צוותים<') > c._floated.indexOf('>אנשים<'),
     c._floated);
  ck('...and no guests circle on a board without a guest',
     !names(c).includes('כל האורחים בלוח הזה'));
  // pinned at the foot of the menu, so a board of thirty people does not push
  // them below the fold — where on QA they looked as if they did not exist
  const pinned = c._floated.split('class="mention-teams"')[1] || '';
  ck('the circles are held in a section pinned to the foot of the list',
     pinned.includes('כל מי שבלוח הזה') && pinned.includes('כל מי שמשויך לפריט הזה')
     && !pinned.includes('דנה לוי'), c._floated);
  ck('...and the row Enter takes is still a person, never a circle',
     /mention-opt active[^>]*>[\s\S]*?דנה לוי/.test(c._floated.split('mention-teams')[0]), c._floated);
}

{
  const {c} = chat('@', [...BASE, {id:10, name:'אורחת חיצונית', role:'guest'}]);
  c._openMention({query:'', start:0, pos:1});
  ck('a board with a guest offers the guests circle', names(c).includes('כל האורחים בלוח הזה'), names(c));
}

{
  const {c} = chat('@כל');
  c._openMention({query:'כל', start:0, pos:3});
  ck('typing narrows to the circles that match',
     names(c).join() === 'כל מי שבלוח הזה,כל מי שמשויך לפריט הזה', names(c));
}

{
  const {c, ta} = chat('שימו לב @');
  c._openMention({query:'', start:8, pos:9});
  c.pickMention('team:board');
  ck('picking a circle writes its phrase', ta.value === 'שימו לב @כל מי שבלוח הזה ', ta.value);
  ck('...and adds no account to mentions', c.mentions.length === 0, JSON.stringify(c.mentions));
  c._openMention({query:'', start:ta.value.length, pos:ta.value.length+1});
  ck('...and is not offered twice', !names(c).includes('כל מי שבלוח הזה'), names(c));
}

{
  const {c} = chat('@דנה לוי @יוסי מזרחי @');
  const pos = '@דנה לוי @יוסי מזרחי @'.length;
  c._openMention({query:'', start:pos-1, pos});
  ck('with everybody tagged, no circle is offered', !c._mention.matches.some(u=>u.team), names(c));
}

{
  const {c} = chat();
  const html = c.markMentions('תודה @כל מי שבלוח הזה על העזרה');
  ck('a circle is coloured like a name in the message',
     html.includes('<span class="mention">@כל מי שבלוח הזה</span>'), html);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
