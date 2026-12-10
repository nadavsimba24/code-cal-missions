/* Somebody who is not signed in sees nothing of the app before Entra.

   A user reported it: opening a link while signed out, the site appeared for a
   second — sidebar, header, the board frame — and was then replaced by the
   sign-in page. It reads as "the system let me in and then threw me out".

   The cause was order. The font gate in <head> reveals the page after at most
   1.2s, and boot() only asks /api/auth/me after that; the 401 and the redirect
   to sign-in came once the shell was already painted. Now a second gate,
   `auth-pending`, keeps the body hidden until identity is settled, and only
   Auth.reveal() lifts it — never on the way to the sign-in redirect.

   Driven by tests/test_signed_out_sees_no_app.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };

const head = src.slice(0, src.indexOf('</head>'));
const bootSrc = (()=>{ const i=src.indexOf('async function boot(){'); return src.slice(i, src.indexOf('\n}\n', i)); })();

// ── the gate is up before anything paints ─────────────────────────────────
ck('the head hides the body while identity is pending',
   /html\.auth-pending body\{visibility:hidden\}/.test(head));
ck('…and raises the gate from script, so a script-less browser is not left blank',
   /documentElement\.classList\.add\('auth-pending'\)/.test(head)
   && !/<html[^>]*auth-pending/.test(src));
ck('the safety timer never unhides the page during a sign-in redirect',
   /setTimeout\(function\(\)\{if\(!window\.__authBouncing\)document\.documentElement\.classList\.remove\('auth-pending'\)/.test(head));

// ── only a settled identity lifts it ──────────────────────────────────────
ck('Auth.reveal is what lifts the gate',
   /reveal\(\)\{\s*document\.documentElement\.classList\.remove\('auth-pending'\);/.test(src));
ck('a 401 marks the redirect so nothing unhides the page on the way out',
   /Auth\._bouncing=true;\s*window\.__authBouncing=true;/.test(src));
ck('signed out and redirecting: boot returns before drawing or revealing anything',
   /if\(!me\)\{[\s\S]*?if\(Auth\._bouncing\) return;[\s\S]*?Auth\.showSignedOut\(\);\s*Auth\.reveal\(\);/.test(bootSrc));
ck('signed in: the shell is revealed only after the account and the guest mark are drawn',
   /st\.me=me;[\s\S]*?renderMe\(\);\s*Screen\.sync\(\);[^\n]*\n\s*Auth\.reveal\(\);/.test(bootSrc));
ck('the server-unavailable message is still shown, unless a redirect is under way',
   /השרת לא זמין[\s\S]*?if\(!Auth\._bouncing\) Auth\.reveal\(\);/.test(bootSrc));
ck('reveal is not called before /api/auth/me has answered',
   bootSrc.indexOf('Auth.reveal()') > bootSrc.indexOf("api('/api/auth/me')"));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
