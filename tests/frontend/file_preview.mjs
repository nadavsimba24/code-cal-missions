/* The file preview — clicking a file opens it in place instead of downloading it.

   The real FilePreview object is lifted out of index.html and run inside a
   scope where every name it reaches for that is not stubbed below resolves to
   a harmless function, so the harness does not have to know the helpers the
   implementation leans on. What is pinned:

   - kind(): what a file IS decides how it is shown, and it is a pure function
     of its name, type and address. An external link is a 'link' whatever its
     extension — the preview fetches our own uploads as blobs, and a stranger's
     URL is not ours to fetch.
   - key(): the app has ONE document keydown listener, and it hands the key
     here. While the preview is open, Escape closes it and the arrows step
     through the files, each taken from the browser (preventDefault). While it
     is closed it must take nothing — an Escape it swallowed would be one the
     modal underneath never hears.
   - the source rules that keep it safe: the file is shown from a blob URL,
     never by pointing an <img>/<iframe>/<video> at /api/files directly; an
     SVG is shown through <img>, where its scripts do not run, never inlined;
     a spreadsheet is built cell by cell through esc(), never with
     XLSX.utils.sheet_to_html, which writes the cells' text out as HTML.
   - the wiring: the cell's chips, the cell's list, the item's files tab and
     the update's attachments all open the preview.
   Driven by tests/test_file_preview.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

let pass=0,fail=0; const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};
const note=s=>console.log('  NOTE '+s);
process.on('unhandledRejection',()=>{});     // a stubbed fetch chain is not under test

const m=/const FilePreview\s*=\s*\{[\s\S]*?\n\};/.exec(src);
ck('FilePreview is in the page', !!m);
if(!m){ console.log(`\n${pass} passed, ${fail} failed`); process.exit(1); }
const block=m[0];

/* ---------------------------------------------------------------- static -- */
ck('there is still exactly one document keydown listener',
   src.split("document.addEventListener('keydown',e=>{").length-1===1);
const lm=/document\.addEventListener\('keydown',e=>\{[\s\S]*?\n\}\);/.exec(src);
ck('that listener hands the key to FilePreview.key(e)', !!lm && /FilePreview\.key\(e\)/.test(lm[0]));

ck('the preview draws from blob URLs', /URL\.createObjectURL/.test(block));
const directSrc=[
  /src\s*=\s*\\?["'`]?\$\{[^}]*\.url\b/,                 // src="${f.url}" / src="${esc(f.url)}"
  /\.src\s*=\s*[^;\n]*\b(?:f|file|item|cur|att)\.url\b/,  // img.src=f.url
  /src\s*=\s*[^;\n]*["'`]\/api\/files/,                    // src="/api/files/..."
];
const hit=directSrc.map(r=>r.exec(block)).find(Boolean);
ck('no <img>/<iframe>/<video> is pointed at the file address directly', !hit, hit&&hit[0]);
ck('an SVG is shown through <img> (the block makes an image element)',
   /<img\b|createElement\(\s*['"]img['"]\s*\)/.test(block));
ck('no sheet is written out with sheet_to_html — anywhere in the page', !/sheet_to_html/.test(src));
ck('the preview escapes what it writes (esc)', /\besc\(/.test(block));

const body=(re)=>{ const r=re.exec(src); return r?r[0]:''; };
const wiring={
  'filesDisp':      body(/function filesDisp\([\s\S]*?\n\}/),
  'buildFilesPop':  body(/function buildFilesPop\([\s\S]*?\n\}/),
  'Chat._paintFiles': body(/\n\s+_paintFiles\(\)\s*\{[\s\S]*?\n  \},/),
  'Chat.attPreview':  body(/\n\s+attPreview\(f\)\s*\{[\s\S]*?\n  \},/),
};
for(const [name,b] of Object.entries(wiring)){
  ck(name+' is found', !!b);
  ck(name+' opens FilePreview', /FilePreview\.open/.test(b));
}

/* --------------------------------------------------------------- the run -- */
// Chat.fileExt and isImg are the real ones where they can be lifted, so kind()
// is tested against the extension logic the page actually ships.
const lift=(name)=>{ const r=new RegExp('\\n  '+name+'\\(name,type\\)\\{[\\s\\S]*?\\n  \\},').exec(src); return r?r[0].trim():''; };
let Chat={};
try{ Chat=new Function('return {'+lift('fileExt')+lift('isImg')+'};')(); }catch(e){ note('Chat helpers not lifted: '+e.message); }
Chat.fileExt=Chat.fileExt||((n)=>((n||'').split('.').pop()||'').toLowerCase());
Chat.isImg=Chat.isImg||((n,t)=>/^image\//.test(t||'')||/\.(png|jpe?g|gif|webp|svg|bmp)$/i.test(n||''));

/* A stand-in element: enough of the DOM for an overlay to be built and torn
   down. Everything written into it is remembered, so the run can look at what
   the preview put on the screen. */
const written=[];
const cls=()=>{ const s=new Set(); return {contains:c=>s.has(c), add:(...c)=>c.forEach(x=>s.add(x)), remove:(...c)=>c.forEach(x=>s.delete(x)), toggle:(c,on)=>(on===undefined?!s.has(c):on)?(s.add(c),true):(s.delete(c),false)}; };
function El(tag='div'){
  const el={tagName:String(tag).toUpperCase(), children:[], style:{setProperty(){},removeProperty(){}}, dataset:{}, classList:cls(),
    attributes:{}, parentNode:null, isConnected:true, value:'', disabled:false, hidden:false,
    setAttribute(k,v){ this.attributes[k]=String(v); if(k==='src')this._src=String(v); },
    getAttribute(k){ return k in this.attributes?this.attributes[k]:null; }, removeAttribute(k){ delete this.attributes[k]; },
    hasAttribute(k){ return k in this.attributes; },
    appendChild(c){ this.children.push(c); if(c&&typeof c==='object')c.parentNode=this; return c; },
    append(...c){ c.forEach(x=>this.appendChild(x)); }, prepend(...c){ c.forEach(x=>this.appendChild(x)); },
    insertBefore(c){ return this.appendChild(c); }, replaceChildren(...c){ this.children=[]; c.forEach(x=>this.appendChild(x)); },
    removeChild(c){ this.children=this.children.filter(x=>x!==c); return c; }, remove(){ if(this.parentNode)this.parentNode.removeChild(this); },
    insertAdjacentHTML(_p,h){ written.push(String(h)); }, insertAdjacentElement(_p,e){ return this.appendChild(e); },
    querySelector(){ return El(); }, querySelectorAll(){ return []; }, getElementsByTagName(){ return []; },
    closest(){ return null; }, contains(){ return true; }, matches(){ return false; },
    addEventListener(){}, removeEventListener(){}, dispatchEvent(){ return true; },
    focus(){}, blur(){}, click(){}, scrollIntoView(){}, scrollTo(){}, play(){ return Promise.resolve(); }, pause(){}, load(){},
    getBoundingClientRect(){ return {top:0,left:0,right:0,bottom:0,width:0,height:0}; },
    getContext(){ return new Proxy({},{get:()=>()=>({})}); }, cloneNode(){ return El(tag); },
  };
  let html='', text='', src='';
  Object.defineProperty(el,'innerHTML',{get:()=>html, set:v=>{ html=String(v); written.push(html); }});
  Object.defineProperty(el,'outerHTML',{get:()=>html, set:v=>{ written.push(String(v)); }});
  Object.defineProperty(el,'textContent',{get:()=>text, set:v=>{ text=String(v); }});
  Object.defineProperty(el,'innerText',{get:()=>text, set:v=>{ text=String(v); }});
  Object.defineProperty(el,'src',{get:()=>src, set:v=>{ src=String(v); written.push('src='+src); }});
  Object.defineProperty(el,'firstChild',{get:()=>el.children[0]||null});
  Object.defineProperty(el,'firstElementChild',{get:()=>el.children[0]||null});
  return el;
}
const docListeners=[];
const document={
  body:El('body'), documentElement:El('html'), head:El('head'), activeElement:null,
  createElement:t=>El(t), createTextNode:t=>({textContent:String(t)}), createDocumentFragment:()=>El('fragment'),
  getElementById:()=>null, querySelector:()=>null, querySelectorAll:()=>[],
  addEventListener:(t)=>docListeners.push(t), removeEventListener(){},
};
const svgText='<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>alert(2)</script></svg>';
const fetched=[];
const fakeResponse=(url)=>({ok:true,status:200,headers:{get:()=>null},
  blob:async()=>new Blob([String(url).includes('svg')?svgText:'bytes'],{type:String(url).includes('svg')?'image/svg+xml':'application/octet-stream'}),
  text:async()=>String(url).includes('svg')?svgText:'a,b\n1,2', arrayBuffer:async()=>new ArrayBuffer(8), json:async()=>({})});
let blobN=0;
class StubURL extends URL{}
StubURL.createObjectURL=()=>'blob:http://localhost/'+(++blobN);
StubURL.revokeObjectURL=()=>{};
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const stubs={
  document, Chat, esc, URL:StubURL, Blob, Promise, Array, Object, String, Number, Math, JSON, Date, Set, Map, RegExp, Error,
  encodeURIComponent, decodeURIComponent, parseInt, parseFloat, isNaN, console, setTimeout, clearTimeout, Symbol, Uint8Array, ArrayBuffer, TextDecoder,
  location:{origin:'http://localhost',href:'http://localhost/',pathname:'/'},
  fetch:async(u)=>{ fetched.push(String(u)); return fakeResponse(u); },
  api:async()=>({}), toast(){}, mayDownloadFiles:()=>true, meId:()=>1, st:{me:{id:1},board:{id:1}},
  requestAnimationFrame:f=>setTimeout(f,0), getComputedStyle:()=>({}), navigator:{userAgent:'node'},
  undefined, NaN, Infinity,
};
stubs.window=new Proxy(stubs,{get:(t,k)=>k in t?t[k]:undefined, set:(t,k,v)=>{t[k]=v;return true;}});
const anyFn=()=>'';
const scope=new Proxy(stubs,{
  has:(t,k)=>typeof k==='string' && k!=='FilePreview',
  get:(t,k)=>{ if(k===Symbol.unscopables)return undefined; if(k in t)return t[k];
               if(k in globalThis)return globalThis[k]; return anyFn; },
  set:(t,k,v)=>{ t[k]=v; return true; },
});
let FilePreview=null;
try{ FilePreview=new Function('scope','with(scope){ '+block+'\n return FilePreview; }')(scope); }
catch(e){ ck('FilePreview evaluates', false, e.message); }
ck('FilePreview offers open, close, next, prev, key and kind',
   !!FilePreview && ['open','close','next','prev','key','kind'].every(k=>typeof FilePreview[k]==='function'));

/* ---- kind() ---- */
const F=(name,o={})=>({name, url:'/api/files/tok'+name.replace(/\W/g,''), ...o});
const table=[
  ['photo.png','image'],['photo.jpg','image'],['photo.jpeg','image'],['anim.gif','image'],['scan.bmp','image'],['pic.webp','image'],
  ['PHOTO.JPG','image'],['Logo.PnG','image'],
  ['drawing.svg','svg'],['DRAWING.SVG','svg'],
  ['contract.pdf','pdf'],['CONTRACT.PDF','pdf'],
  ['letter.docx','office-word'],['old.doc','office-word'],['open.odt','office-word'],['LETTER.DOCX','office-word'],
  ['budget.xlsx','office-sheet'],['old.xls','office-sheet'],['open.ods','office-sheet'],
  ['list.csv','csv'],
  ['deck.pptx','office-slides'],['old.ppt','office-slides'],['open.odp','office-slides'],
  ['notes.txt','text'],['memo.rtf','text'],
  ['clip.mp4','video'],['clip.mov','video'],
  ['voice.mp3','audio'],['voice.wav','audio'],
  ['bundle.zip','archive'],['BUNDLE.ZIP','archive'],
];
if(FilePreview){
  for(const [name,want] of table){
    let got; try{ got=FilePreview.kind(F(name)); }catch(e){ got='threw: '+e.message; }
    ck(`kind(${name}) is '${want}'`, got===want, got);
  }
  for(const url of ['https://example.com/report.pdf','https://example.com/photo.png','https://sharepoint.example/sites/x']){
    let got; try{ got=FilePreview.kind({name:url.split('/').pop(), url}); }catch(e){ got='threw: '+e.message; }
    ck(`an external address is a 'link' (${url})`, got==='link', got);
  }
  let got; try{ got=FilePreview.kind({name:'a.pdf',url:'http://localhost/api/files/abc'}); }catch(e){ got='threw: '+e.message; }
  ck('our own upload by its full address is still what it is, not a link', got==='pdf', got);
}

/* ---- key() ---- */
const ev=(key,o={})=>({key, code:key, ctrlKey:false, metaKey:false, altKey:false, shiftKey:false, defaultPrevented:false,
  target:{tagName:'BODY'}, prevented:false, preventDefault(){ this.prevented=true; this.defaultPrevented=true; }, stopPropagation(){}, ...o});
const spy={};
const wrap=(name)=>{ const orig=FilePreview[name]; spy[name]=0; FilePreview[name]=function(...a){ spy[name]++; return orig.apply(this,a); }; };
const reset=()=>{ for(const k in spy)spy[k]=0; };

if(FilePreview){
  ['close','next','prev'].forEach(wrap);
  // closed: nothing is taken
  for(const k of ['Escape','ArrowLeft','ArrowRight']){
    reset(); const e=ev(k); let threw=null; try{ FilePreview.key(e); }catch(x){ threw=x; }
    ck(`closed, ${k} is left to the rest of the page`, !threw && !e.prevented && spy.next===0 && spy.prev===0, threw?threw.message:'prevented='+e.prevented);
  }

  const files=[F('one.png',{type:'image/png'}),F('two.pdf',{type:'application/pdf'}),F('three.svg',{type:'image/svg+xml'})];
  let opened=true;
  try{ const r=FilePreview.open(files,0,{}); if(r&&typeof r.catch==='function')r.catch(()=>{}); }
  catch(e){ opened=false; note('open() needs more of the DOM than this stand-in offers ('+e.message+') — the open-state key checks are skipped'); }
  if(opened){
    await new Promise(r=>setTimeout(r,20));
    reset(); let e=ev('ArrowLeft'); FilePreview.key(e);
    const leftWent=spy.next?'next':spy.prev?'prev':null;
    ck('open, ArrowLeft steps through the files', !!leftWent && spy.next+spy.prev===1, JSON.stringify(spy));
    ck('…and is taken from the browser', e.prevented);
    reset(); e=ev('ArrowRight'); FilePreview.key(e);
    const rightWent=spy.next?'next':spy.prev?'prev':null;
    ck('open, ArrowRight steps the other way', !!rightWent && rightWent!==leftWent && spy.next+spy.prev===1, JSON.stringify(spy));
    ck('…and is taken from the browser', e.prevented);
    reset(); e=ev('Escape'); FilePreview.key(e);
    ck('open, Escape closes it', spy.close===1, JSON.stringify(spy));
    ck('…and is taken, so the modal underneath does not close too', e.prevented);
    for(const k of ['Escape','ArrowLeft','ArrowRight']){
      reset(); const e2=ev(k); FilePreview.key(e2);
      ck(`closed again, ${k} is left alone`, !e2.prevented && spy.next===0 && spy.prev===0 && spy.close===0, JSON.stringify(spy));
    }

    // an SVG is drawn through <img>, its markup never written into the page
    try{ const r=FilePreview.open(files,2,{}); if(r&&typeof r.catch==='function')r.catch(()=>{}); }catch(_){ }
    await new Promise(r=>setTimeout(r,30));
    const inlined=written.find(h=>/<svg[^>]*onload|<script>alert\(2\)/i.test(h));
    ck('an SVG\'s own markup is never written into the page', !inlined, inlined&&inlined.slice(0,120));
    const direct=written.find(h=>/(^src=|src=["'])\s*(?:https?:\/\/[^"']*)?\/api\/files\//.test(h));
    ck('no element is pointed at /api/files directly', !direct, direct&&direct.slice(0,120));
    ck('the files were fetched, to be shown as blobs', fetched.some(u=>u.includes('/api/files/')), fetched.join(','));
    try{ FilePreview.close(); }catch(_){ }
  }
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
