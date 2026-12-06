/* Choosing a profile photo opens a frame editor, and the editor opens on the
   WHOLE picture.

   Until this the photo was cut to its largest centred square without asking:
   a portrait lost the top of the head and a wide photo lost its sides, with
   nothing to do about it. Pinned here, each a way it fails quietly:

     - by default nothing is cut — the picture is scaled to fit inside the
       square, centred, and its whole width and height are drawn;
     - "מילוי העיגול" fills the square (the old centred crop, now a choice);
     - zoom stays between "the whole picture" and MAX_ZOOM past filling;
     - the picture can be dragged, but not out past the frame's centre;
     - the upload is the SAME drawing as the preview, at 512px — whatever
       the frame shows is what is saved;
     - saving uploads the framed square marked as framed, so it is not
       cropped a second time by normalizeAvatar;
     - a file the browser cannot decode is not lost: open() says so and the
       old upload path takes it;
     - the arrows and +/− do what the pointer does, and are kept from the
       board's own shortcuts.

   Driven by tests/test_avatar_frame_editor.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

function grabObj(name){
  const m = new RegExp(`^const ${name}\\s*=\\s*\\{`, 'm').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i = src.indexOf('{', m.index), d = 0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index, j+1)+';';} }
  throw new Error('unbalanced: '+name);
}

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+JSON.stringify(x):''))); };
const near=(a,b)=>Math.abs(a-b)<1e-6;

// a 2d context that records what is drawn
function fakeCtx(){ const c={draws:[], fills:[]};
  return Object.assign(c,{fillRect(...a){c.fills.push(a);}, drawImage(img,x,y,w,h){c.draws.push({x,y,w,h});}}); }

function sandbox({decodable=true, iw=800, ih=400, innerWidth=1200} = {}){
  const env = {modal:null, uploads:[], reopened:null, toasts:[]};
  const els = {};
  const mkCanvas = () => { const ctx=fakeCtx(); return {width:0,height:0,ctx,getContext:()=>ctx,
    toBlob(cb){ cb({size:1234, type:'image/jpeg'}); }, classList:{add(){},remove(){}},
    addEventListener(){}, focus(){}, setPointerCapture(){}}; };
  const sb = {
    window:{innerWidth},
    createImageBitmap: async () => { if(!decodable) throw new Error('no'); return {width:iw, height:ih, close(){}}; },
    Image: class { set src(_){ setTimeout(()=>this.onerror&&this.onerror(new Error('no')),0); } },
    URL:{createObjectURL:()=>'blob:x'},
    showModal: html => {
      env.modal = html;
      const V = +/width="(\d+)"/.exec(html)[1];
      els['ave-cv'] = Object.assign(mkCanvas(), {width:V, height:V});
      els['ave-z'] = {value:'1'};
    },
    document:{ getElementById:id=>els[id]||null, createElement:()=>mkCanvas() },
    Profile:{ uploadAvatar:(uid,file,framed)=>env.uploads.push({uid,file,framed}), open:uid=>{ env.reopened=uid; } },
    toast:m=>env.toasts.push(m),
  };
  const AE = new Function('sb', `with(sb){ ${grabObj('AvatarEditor')}\n return AvatarEditor; }`)(sb);
  return Object.assign(env, {AE, els});
}
const lastDraw = s => s.els['ave-cv'].ctx.draws.at(-1);

const run = async () => {
  // ── it opens on the whole picture ──
  {
    const s = sandbox({iw:800, ih:400});
    const ok = await s.AE.open(7, {size:10});
    ck('a decodable photo opens the editor', ok === true && /עריכת תמונת פרופיל/.test(s.modal), s.modal && s.modal.slice(0,80));
    const cv = s.els['ave-cv'], d = lastDraw(s);
    ck('the preview is drawn as soon as it opens', !!d);
    ck('by default the whole width is drawn — nothing cut at the sides', near(d.w, cv.width) && near(d.x, 0), d);
    ck('...and the whole height, centred, with room around it', near(d.h, cv.width/2) && near(d.y, cv.width/4), d);
    ck('...over white, never black', cv.ctx.fills.length > 0);
    ck('the zoom starts at "the whole picture"', s.AE.zoom === 1 && s.els['ave-z'].value === '1');
  }
  {
    const s = sandbox({iw:300, ih:900});
    await s.AE.open(7, {size:10});
    const cv = s.els['ave-cv'], d = lastDraw(s);
    ck('a portrait keeps the top of the head and the feet too', near(d.h, cv.width) && near(d.y, 0) && near(d.w, cv.width/3), d);
  }

  // ── filling, zoom bounds, dragging ──
  {
    const s = sandbox({iw:800, ih:400});
    await s.AE.open(7, {size:10});
    const cv = s.els['ave-cv'];
    s.AE.fill();
    let d = lastDraw(s);
    ck('"מילוי העיגול" fills the square — the old centred crop, now chosen', near(d.h, cv.width) && near(d.x + d.w/2, cv.width/2), d);
    s.AE.setZoom(0.2);
    ck('zoom never goes below the whole picture', s.AE.zoom === 1, s.AE.zoom);
    s.AE.setZoom(1e6);
    ck('zoom stops at MAX_ZOOM past filling', near(s.AE.zoom, s.AE.maxZoom()) && near(s.AE.maxZoom(), 2*s.AE.MAX_ZOOM), s.AE.zoom);
    s.AE.fit();
    ck('"כל התמונה" goes back to the start', s.AE.zoom === 1 && s.AE.ox === 0 && s.AE.oy === 0);

    s.AE.setZoom(2);
    s.AE.down({clientX:100, clientY:100, currentTarget:cv, pointerId:1});
    s.AE.move({clientX:130, clientY:90});
    ck('dragging moves the picture with the pointer', s.AE.ox === 30 && s.AE.oy === -10, [s.AE.ox, s.AE.oy]);
    s.AE.move({clientX:100000, clientY:100});
    const half = s.AE.iw*s.AE.fitScale()*s.AE.zoom/2;
    ck('...but not out past the frame\'s centre', near(s.AE.ox, half), [s.AE.ox, half]);
    s.AE.up({currentTarget:cv});
    s.AE.move({clientX:0, clientY:0});
    ck('letting go ends the drag', near(s.AE.ox, half));
  }

  // ── the keyboard ──
  {
    const s = sandbox();
    await s.AE.open(7, {size:10});
    s.AE.setZoom(2);
    const k = key => { const e={key, shiftKey:false, prevented:false, stopped:false,
      preventDefault(){this.prevented=true;}, stopPropagation(){this.stopped=true;}}; s.AE.key(e); return e; };
    const e1 = k('ArrowLeft');
    ck('an arrow moves the picture', s.AE.ox === -10, s.AE.ox);
    ck('...and is kept from the board\'s shortcuts', e1.prevented && e1.stopped);
    const z = s.AE.zoom; k('+');
    ck('+ zooms in', s.AE.zoom > z);
    k('-');
    ck('− zooms out', near(s.AE.zoom, z));
    const e2 = k('Tab');
    ck('Tab is left alone, so focus can leave the frame', !e2.prevented && !e2.stopped);
  }

  // ── what is saved is what the frame shows ──
  {
    const s = sandbox({iw:800, ih:400});
    await s.AE.open(7, {size:10});
    s.AE.setZoom(2.5); s.AE.ox = 40; s.AE.oy = -20; s.AE.clamp(); s.AE.draw();
    const pv = lastDraw(s), V = s.els['ave-cv'].width;
    // the drawing at the upload size, compared with the preview scaled to it
    const out = fakeCtx(); s.AE.paint(out, s.AE.OUT);
    const up = out.draws[0], k = s.AE.OUT/V;
    ck('the upload is the preview\'s drawing at 512px',
       near(up.x, pv.x*k) && near(up.y, pv.y*k) && near(up.w, pv.w*k) && near(up.h, pv.h*k), {up, pv, k});
    await s.AE.save();
    ck('saving uploads the framed square, for the right person', s.uploads.length === 1 && s.uploads[0].uid === 7, s.uploads);
    ck('...marked as framed, so it is not cropped again on the way up', s.uploads[0].framed === true && s.uploads[0].file.type === 'image/jpeg', s.uploads[0]);
  }
  {
    const s = sandbox();
    await s.AE.open(9, {size:10});
    s.AE.cancel();
    ck('ביטול uploads nothing and goes back to the profile card', s.uploads.length === 0 && s.reopened === 9);
  }

  // ── a file nothing can decode ──
  {
    const s = sandbox({decodable:false});
    const ok = await s.AE.open(7, {size:10});
    ck('an undecodable file is reported, so the old upload path takes it', ok === false && s.modal === null);
  }
  {
    const pick = /pickAvatar\(userId\)\{[\s\S]*?\n  \},/.exec(src);
    ck('the photo picker sends the file to the editor first, and uploads it as-is only if the editor cannot open it',
       !!pick && /if\(!\(await AvatarEditor\.open\(userId,file\)\)\) this\.uploadAvatar\(userId,file\)/.test(pick[0]), pick && pick[0]);
    const upl = /async uploadAvatar\(userId,file,framed\)\{[\s\S]*?finally\{ busyCoverDone\(\); \}/.exec(src);
    ck('a framed upload skips normalizeAvatar\'s centre crop',
       !!upl && /if\(!framed\)\{\s*try\{ blob=await normalizeAvatar/.test(upl[0]), upl && upl[0].slice(0,300));
  }

  console.log(`\n${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
};
run();
