/* ============ FormPaper — the one renderer ============

   The form as it is read: in the editor's middle pane, in its preview, and on
   the public page somebody fills it in on. One function, in one file loaded by
   both pages, because "the same display mechanism in the editor, in Preview
   and in the published form" is not something two renderers stay.

   It takes the shape the PUBLIC endpoint answers with — design + components,
   each component carrying its own type, options and settings — and nothing
   else. The editor normalises its working copy into that shape before calling
   (FormEditor.doc), which is what makes the editor a preview of the published
   page rather than a drawing that resembles one.

   Three modes, one renderer:
     editable   the builder's: selection, drag handles, hidden questions shown
     (neither)  a preview: exactly what a respondent sees, and not fillable
     fill       the public page: the same, with the inputs switched on

   And two switches that are about what the HOST page can do rather than
   about what the form is: `live` (the controls work, see inputHTML) and
   `upload` (there is somewhere for a file to go, see the files branch).

   Its own `esc`, because it is loaded beside a page that has one and beside a
   page that does not. */
const fpEsc = s => (s == null ? '' : String(s))
  .replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

const FormPaper = {
  /* The sizes a form may be, by name. No free sizes — "אין להוסיף … גדלים
     חופשיים" — so a form cannot hold a number the stylesheet has no rule for. */
  SIZES: {small:'13px', medium:'15px', large:'17px'},
  /* A heading's level, as a size relative to the form's own. Three, named,
     for the same reason. */
  LEVELS: {1:'1.45em', 2:'1.18em', 3:'1em'},
  /* The kinds of question the specification names. Anything else is a board
     column a form can display and not one it can collect — see inputHTML,
     which says so on the page rather than drawing a box that does nothing.

     `priority` was missing from this list and from nothing else. The server
     offers it as one of the five built-in fields the plan names, serves it
     with the board's own priority vocabulary, and checks a submitted answer
     against that vocabulary; the two places in this file that render a
     vocabulary and validate against one both already name it beside
     `status`. Only this list did not — so a priority question reached the
     page and drew "שדה מסוג זה אינו נתמך במילוי טופס" over a question the
     whole rest of the stack was ready to answer.

     `connect` — a link to items on another board — joined it once the
     server learned to send the target board's items as options, and only to
     a reader allowed to see them (the same rule אחראים lives by). Before
     that, a form bound to a connect column drew the "not supported" line
     over a question the board itself fills every day. */
  FILLABLE: ['text','long_text','number','status','priority','dropdown',
             'checkbox','date','phone','email','files','people','connect'],

  /* The product's own font stack and nothing else — Figtree for the Latin,
     Rubik for the Hebrew (CONVENTIONS.md). A form picks its size and its
     alignment; it does not pick a typeface. */
  styleAttr(d){
    d = d || {};
    const align = {right:'right',center:'center',left:'left'}[d.text_align] || 'right';
    return `--fv-accent:${fpEsc(d.theme_color||'#0073ea')};`
      + `--fv-paper:${fpEsc(d.background_color||'#ffffff')};`
      + `color:${fpEsc(d.text_color||'#323338')};`
      + `background:${fpEsc(d.background_color||'#ffffff')};`
      + `text-align:${align};`
      + `direction:${align==='left'?'ltr':'rtl'};`
      + `font-size:${this.SIZES[d.font_size]||this.SIZES.medium};`
      + `font-family:var(--font)`;
  },
  /* normal | bold | italic, and nothing a stylesheet has to be written for. */
  emphasis(st){
    const s = (st||{}).style;
    return s==='bold' ? 'font-weight:800' : s==='italic' ? 'font-style:italic' : '';
  },

  html(doc, opts){
    opts = opts || {};
    const d = (doc && doc.design) || {}, cs = (doc && doc.components) || [];
    const body = cs.length
      ? cs.map(c => this.blockHTML(c, opts)).join('')
      : `<div class="fv-empty">${opts.editable
          ? 'הוסיפו שאלה כדי לראות את הטופס.' : 'אין שאלות מוצגות בטופס.'}</div>`;
    /* The logo's address is the caller's to give: inside the app it is the
       ordinary attachment route, and on the public page it is the one the
       respondent is allowed to fetch. The renderer does not decide who is
       reading it. */
    const src = d.logo_token
      ? (opts.logoSrc || ('/api/files/' + encodeURIComponent(d.logo_token))) : '';
    /* The logo's own place, apart from the text's. Said as a physical side on
       purpose: "ימין" in the editor means the right-hand edge of the page,
       and a form aligned left is drawn ltr, where a logical "start" would
       land the logo on the opposite side from the one chosen. A form that
       never chose has no style here at all and inherits the paper's
       alignment, which is where the logo always stood. */
    const logoAlign = {right:'right',center:'center',left:'left'}[d.logo_align] || '';
    return `<div class="fv-paper" style="${this.styleAttr(d)}">
      ${src?`<div class="fv-logo-wrap"${logoAlign?` style="text-align:${logoAlign}"`:''}><img class="fv-logo" src="${fpEsc(src)}" alt=""></div>`:''}
      <div class="fv-paper-h">
        <div class="fv-paper-t">${fpEsc(d.display_title||opts.fallbackTitle||'')}</div>
        ${d.display_description?`<div class="fv-paper-d">${fpEsc(d.display_description)}</div>`:''}
      </div>
      <div id="fv-blocks" class="fv-blocks">${body}</div>
      <div class="fv-paper-f">${opts.fill
        ? `<button type="button" class="fv-submit" id="fv-send">${fpEsc(d.submit_label||'שליחה')}</button>`
        : `<span class="fv-submit">${fpEsc(d.submit_label||'שליחה')}</span>`}</div>
      ${d.show_branding===false?''
        :`<div class="fv-brand">מופעל באמצעות <b>Missions</b></div>`}
    </div>`;
  },

  blockHTML(c, opts){
    const ed = !!opts.editable, sel = ed && opts.sel === c.id;
    const grip = ed?'<i class="fa-solid fa-grip-vertical fv-bgrip" aria-hidden="true"></i>':'';
    /* The event travels with the id. The editor needs to know WHERE inside
       the block the click landed: a press on a control selects the question
       and must never unselect it, because the second press inside a text
       field is not a request to close the settings pane. See
       FormEditor.select, which is also where the far worse half of this
       used to live. */
    const pick = ed?` onclick="FormEditor.select(${c.id},event)"`:'';
    if(c.kind !== 'question'){
      const empty = !(c.content||'').trim();
      const txt = empty ? (c.kind==='heading'?'(כותרת ריקה)':'(טקסט ריק)') : fpEsc(c.content);
      const em = this.emphasis(c.settings);
      const lvl = (c.settings||{}).level || 2;
      const inner = c.kind==='heading'
        ? `<h3 style="font-size:${this.LEVELS[lvl]||this.LEVELS[2]};${em}">${txt}</h3>`
        : `<p style="${em}">${txt}</p>`;
      return `<div class="fv-blk fv-blk-${c.kind}${sel?' sel':''}${empty?' fv-blk-empty':''}"
        id="fvb-${c.id}" data-id="${c.id}"${pick}>${grip}${inner}</div>`;
    }
    const hidden = ed && c.hidden, gone = ed && c.gone;
    const id = 'fa-' + c.id;
    /* `for` only where there is something for it to point AT.

       אחראים and בחירה מרובה are a list of boxes and not one control, so
       what carries the question's id is a <div>. `for` naming a <div> is
       ignored outright — by every browser and by every screen reader — so
       pressing the word "אחראים" did nothing at all, and the question went
       unnamed to anybody listening. Those two are named through the group
       instead (see inputHTML), and the label stays a label. */
    const grp = this.isGroup(c);
    return `<div class="fv-blk fv-q${sel?' sel':''}${hidden?' hid':''}${gone?' gone':''}"
      id="fvb-${c.id}" data-id="${c.id}"${pick}>${grip}
      <label class="fv-q-l" ${(opts.fill||opts.live)&&!grp?`for="${id}"`:''}><span id="fvq-${c.id}-l">${
        fpEsc(c.label||'(ללא נוסח)')}</span>${
        c.required?'<span class="fv-req" aria-label="שדה חובה">*</span>':''}${
        hidden?'<span class="fv-hid-t">מוסתר</span>':''}${
        gone?'<span class="fv-hid-t fv-gone-t">השדה נמחק מהלוח</span>':''}</label>
      ${c.description?`<div class="fv-q-d" id="${id}-d">${fpEsc(c.description)}</div>`:''}
      ${this.inputHTML(c, opts)}
      ${opts.fill?`<div class="fv-err" id="${id}-e" role="alert" hidden></div>`:''}
    </div>`;
  },

  /* Is this question answered by a LIST of controls rather than by one?

     אחראים always is: it draws a tick per person, and when the reader may
     not be told who the people are it draws a sentence instead — neither of
     which is a thing a <label for> can address. בחירה מרובה is one whenever
     it has a vocabulary to draw; without one it falls through to a <select>,
     which is a single control and keeps its label. */
  isGroup(c){
    const t = c && c.type;
    return t === 'people' || t === 'connect'
      || (t === 'dropdown' && ((c.options||[]).length > 0));
  },

  inputHTML(c, opts){
    opts = opts || {};
    /* Two different questions, and they used to be one.

       `fill` is "this page IS a form": it has a send button, somewhere to
       put an error beside each question, and a refusal for a column type a
       form cannot collect at all.

       `live` is "these controls work". The builder's canvas sets it, and
       nothing there is sent anywhere — it is how somebody tries their own
       form where they are building it. Keying the controls off `fill` alone
       meant the canvas was a picture of a form in which nothing could be
       pressed: not a date, not a tick, not a line of text. Every one of
       those was reported as broken, which is what it looked like.

       A click still reaches the block and still selects the question — an
       input does not swallow what it does not handle, so filling and
       selecting are the same gesture rather than rivals for it. */
    const live = !!opts.fill || !!opts.live;
    const fill = !!opts.fill, type = c.type, ph = fpEsc(c.placeholder||'');
    const id = 'fa-' + c.id;
    // what every input carries in both modes, so the two cannot drift
    const A = `class="fv-in" id="${id}" data-q="${c.id}" data-type="${fpEsc(type||'')}"`
      + (c.required?' aria-required="true"':'')
      + (c.description?` aria-describedby="${id}-d"`:'')
      + (live?'':' disabled');
    if(fill && this.FILLABLE.indexOf(type) < 0)
      return `<div class="fv-in fv-unsupported">שדה מסוג זה אינו נתמך במילוי טופס.</div>`;
    /* "ערך ברירת מחדל": the answer the question opens with. It is put INTO
       the control — a value, a tick, a selected option — and not kept aside,
       so the respondent sees it, may change it or clear it, and what is sent
       is whatever stands in the control when they press send. Nothing
       server-side fills a blank in afterwards: a default somebody deleted is
       an answer of "nothing", which is theirs to give. */
    const dv = (c.settings || {}).default;
    const dlist = Array.isArray(dv) ? dv.map(String) : (dv == null || dv === '' ? [] : [String(dv)]);
    const dval = Array.isArray(dv) || typeof dv === 'boolean' || dv == null ? '' : String(dv);
    const vattr = dval ? ` value="${fpEsc(dval)}"` : '';
    if(type === 'checkbox')
      return `<input type="checkbox" ${A.replace('class="fv-in"','class="fv-in fv-in-cb"')}${dv === true ? ' checked' : ''}>`;
    if(type === 'long_text')
      return `<textarea ${A} rows="3" placeholder="${ph}">${fpEsc(dval)}</textarea>`;
    if(type === 'phone')
      return `<input ${A} type="tel" dir="ltr" placeholder="${ph}"${vattr}>`;
    /* A file question is a picker only where something is actually wired to
       take the file. Uploading belongs to the HOST page — it owns the
       address the bytes go to and the policy they are checked against — so
       the renderer is TOLD whether that wiring exists rather than inferring
       it from `fill`.

       The published page wires it and says so (public-form.html, wireFiles).
       The editor has no upload of its own: there is no `_tokens` anywhere in
       index.html, and the preview's submit is a door that writes nothing, so
       a picker on the canvas would take a file, show nothing, send nothing
       and leave an unclaimed upload behind. A control that does nothing is
       the whole complaint this screen exists to answer, so it says what it
       is instead.

       The sentence carries the question's id and not just an explanation:
       collect() finds a question by that id, so a REQUIRED file question is
       reported beside the field as one that cannot be answered here, rather
       than passing the page's own check and coming back as a refusal from
       the server. tabindex, because the page moves the focus to the first
       thing it complains about and a plain <div> cannot take it. */
    if(type === 'files')
      return `<div class="fv-files" id="${id}-wrap">${opts.upload
        ? `<input type="file" ${A} ${c.settings&&c.settings.multiple===false?'':'multiple'}>`
        : `<div class="fv-in fv-files-off" id="${id}" data-q="${c.id}" data-type="files"
             tabindex="-1"${c.description?` aria-describedby="${id}-d"`:''}>${live
             ? 'צירוף קבצים אפשרי בטופס המפורסם בלבד — כאן אין לקובץ לאן לעלות.'
             : 'צירוף קבצים'}</div>`}
        <div class="fv-files-list" id="${id}-list"></div></div>`;
    if(type === 'rating') return `<div class="fv-in fv-stars">★★★★★</div>`;
    /* אחראים. The same tick-list the multi select is, and for the same
       reason: several values out of a plain list, each a thumb-sized target,
       nothing the browser draws for us.

       The list is whoever the SERVER was willing to name to this particular
       reader (_form_people_options) — so it is empty for a stranger on a
       public link, and then the page says why rather than drawing an empty
       box. It used to always be empty and always be a box: that is the
       field that did nothing when you clicked it. */
    if(type === 'people'){
      const who = c.options || [];
      /* Nobody to tick, and the sentence carries the question's id anyway.

         It used to carry none, and collect() looks a question up by exactly
         that id: it found nothing, returned before the `required` check, and
         a required אחראים that this particular reader may not answer sailed
         through the page's own validation and came back as a refusal from
         the server — the precise opposite of what the comment on collect
         promises. The id is what lets it be reported beside the field, with
         the reason, before anything crosses the wire. tabindex because the
         page moves the focus to the first thing it complains about, and
         focus() on a plain <div> does nothing at all. */
      if(!who.length)
        return `<div class="fv-in fv-people" id="${id}" data-q="${c.id}" data-type="people"
          tabindex="-1"${c.description?` aria-describedby="${id}-d"`:''}>${live
          ? 'בחירת אחראים פתוחה למי שחבר בלוח — לא ניתן לענות על השאלה הזאת כאן.'
          : 'בחירת אחראים'}</div>`;
      return `<div class="fv-in fv-multi" id="${id}" data-q="${c.id}" data-type="people"
        role="group" aria-labelledby="fvq-${c.id}-l"${
        c.required?' aria-required="true"':''}${
        c.description?` aria-describedby="${id}-d"`:''}>${
        who.map(o=>`<label class="fv-opt${live?'':' fv-opt-off'}"><input type="checkbox" ${live?'':'disabled'}
          value="${fpEsc(o.value)}"> ${fpEsc(o.label)}</label>`).join('')}</div>`;
    }
    if(type === 'connect') return this.connectHTML(c, opts, live);
    const opt = c.options || [];
    /* Multi select is several values out of a plain list, and a <select
       multiple> is the control nobody can work on a phone. Checkboxes say
       what they are and are a thumb-sized target each.

       It carries the same three attributes the אחראים group above carries,
       and for the same reason: both are one control made of many boxes, so
       whatever is true of one list of ticks is true of the other. They
       drifted once, and בחירה מרובה quietly lost its "required" and its
       description to anybody listening rather than looking. */
    if(type === 'dropdown' && opt.length)
      return `<div class="fv-in fv-multi" id="${id}" data-q="${c.id}" data-type="dropdown"
        role="group" aria-labelledby="fvq-${c.id}-l"${
        c.required?' aria-required="true"':''}${
        c.description?` aria-describedby="${id}-d"`:''}>${
        opt.map((o,i)=>`<label class="fv-opt${live?'':' fv-opt-off'}"><input type="checkbox" ${live?'':'disabled'}
          value="${fpEsc(o.value)}"${dlist.includes(String(o.value)) ? ' checked' : ''}> ${fpEsc(o.label)}</label>`).join('')}</div>`;
    if(opt.length)
      return `<select ${A}><option value="">—</option>${
        opt.map(o=>`<option value="${fpEsc(o.value)}"${String(o.value) === dval ? ' selected' : ''}>${fpEsc(o.label)}</option>`).join('')}</select>`;
    if(type==='status'||type==='priority'||type==='dropdown')
      return `<select ${A}><option value="">—</option></select>`;
    const t = {date:'date', number:'number', email:'email'}[type] || 'text';
    /* A date question may default to "today" — the day the page is OPENED,
       in the respondent's own calendar, not the day the form was designed.
       Stored as the word so it never goes stale. */
    if(type === 'date' && dval === 'today'){
      const n = new Date(), p2 = x => String(x).padStart(2, '0');
      return `<input ${A} type="date" placeholder="${ph}" value="${n.getFullYear()}-${p2(n.getMonth()+1)}-${p2(n.getDate())}">`;
    }
    return `<input ${A} type="${t}" placeholder="${ph}"${vattr}>`;
  },

  /* A link to items on another board (a `connect` column).

     The list is the target board's items as the SERVER was willing to show
     them to this reader — so, exactly like אחראים, it is empty for a stranger
     on a public link or for a signed-in user who may not see that board, and
     then the page says so rather than drawing a list with nothing in it.

     With items: a search box over a scrolling list. A target board can hold
     a thousand items, and a thousand radio buttons with no way to narrow them
     is a list nobody finishes reading on a phone; the filtering is local,
     over what was sent, because what was sent is everything this reader may
     pick from (or the first thousand of it, and then the note says so).
     Radios where the column takes one item, ticks where it takes several —
     the column's own `multiple`, which the server answers with.

     The search box is not the answer: collect() reads #fa-<id>, which is the
     list. It is kept out of implicit submission because Enter in the only
     text field on a form submits it, and on the public page that sends the
     form half-filled from a box somebody was merely searching in.

     The list is SHUT until it is asked for — "שתפתח רשימה לבחירת ערך רק אם
     לוחצים על השדה או מתחילים להזין ערך". Open, a customer board of three
     hundred names was three hundred rows standing in the middle of the form
     before anybody had reached the question. It opens on a click or a tap in
     the box, on typing, or on ↓; it shuts on Esc, on leaving the question,
     and on a choice where only one item may be chosen. What was chosen is
     shown above the box as a chip with its ×, so a shut list still says what
     the answer is.

     Shut is collapsed to nothing rather than display:none: the page focuses
     #fa-<id> to point at a required question left blank, a display:none
     element cannot take focus, and taking it opens the list and hands the
     cursor to the search box (openConnect). */
  connectHTML(c, opts, live){
    const id = 'fa-' + c.id, items = c.options || [];
    const desc = c.description ? ` aria-describedby="${id}-d"` : '';
    if(!items.length){
      /* The builder's canvas is a board member drawing a form that has not
         been fetched for anybody yet — it holds no list of the other board's
         items, and the sentence below would tell the builder their own form
         is closed to them. The preview is drawn from the server's answer and
         shows the real list; the canvas just says what the question is. */
      /* may_see is the server saying the reader CAN open the linked board —
         the list is empty because there is nothing on it for them, not
         because they are shut out. Telling a member "open only to people
         with access" about their own board is the wrong reason. */
      const said = !(live && !opts.editable) ? 'בחירת פריט מקושר'
        : c.may_see ? 'אין בלוח המקושר פריטים שאפשר לבחור כרגע.'
        : 'בחירת פריט מקושר פתוחה למי שיש לו גישה ללוח המקושר — לא ניתן לענות על השאלה הזאת כאן.';
      return `<div class="fv-in fv-connect-off" id="${id}" data-q="${c.id}" data-type="connect"
        tabindex="-1"${desc}>${said}</div>`;
    }
    const multi = c.multiple !== false;
    const off = live ? '' : ' disabled';
    const kind = multi ? 'checkbox' : 'radio';
    /* A radio cannot be un-chosen. Where the question may be left blank, the
       first choice is "none" — otherwise one stray tap on an optional
       question is an answer nobody can take back without reloading. */
    const none = (!multi && !c.required)
      ? `<label class="fv-opt fv-cx-none${live?'':' fv-opt-off'}"><input type="radio" name="${id}-r"
          value=""${off}> ללא</label>` : '';
    /* mousedown on a row is kept from taking the focus out of the search box:
       the click still lands and still ticks the row, and the box keeping the
       focus is what lets the question tell "left" from "picked" (Safari never
       focuses a radio that is clicked, so without this a click blurred the
       box with nowhere to go and shut the list under the pointer). */
    return `<div class="fv-connect" id="${id}-wrap"${live?` onfocusout="FormPaper.leaveConnect(this,event)"`:''}>
      <div class="fv-cx-sel" id="${id}-sel" aria-live="polite"></div>
      <input type="search" class="fv-in fv-cx-q" id="${id}-q" autocomplete="off"
        placeholder="${multi?'בחירת פריטים — לחצו או הקלידו לחיפוש':'בחירת פריט — לחצו או הקלידו לחיפוש'}"
        aria-label="חיפוש פריט: ${fpEsc(c.label||'')}"
        role="combobox" aria-expanded="false" aria-autocomplete="list"
        aria-controls="${id}"${off}${live?`
        onfocus="FormPaper.openConnect(this)" onclick="FormPaper.openConnect(this)"
        oninput="FormPaper.openConnect(this);FormPaper.filterConnect(this)"
        onkeydown="FormPaper.keyConnect(this,event)"`:''}>
      <div class="fv-in fv-multi fv-cx-list fv-cx-shut" id="${id}" data-q="${c.id}" data-type="connect"
        tabindex="-1" role="${multi?'group':'radiogroup'}" aria-labelledby="fvq-${c.id}-l"${
        c.required?' aria-required="true"':''}${desc}${live?` onfocus="FormPaper.openConnect(this)"
        onmousedown="if(event.target!==this){event.preventDefault();this._ptr=true}"
        onkeydown="FormPaper.keyList(this,event)"
        onchange="FormPaper.pickedConnect(this,event)"`:''}>${none}${
        items.map(o=>`<label class="fv-opt${live?'':' fv-opt-off'}" data-l="${
          fpEsc(String(o.label==null?'':o.label).toLowerCase())}"><input type="${kind}"${
          multi?'':` name="${id}-r"`} value="${fpEsc(o.value)}"${off}> ${
          fpEsc(o.label==null||o.label===''?'#'+o.value:o.label)}</label>`).join('')}</div>
      <div class="fv-cx-empty" id="${id}-none" role="status" hidden>לא נמצאו פריטים</div>
      ${/* The search box filters what was sent, and past the cap that is not
           the whole board — so the note says how many are shown and does not
           promise that typing reaches the rest. The number is the server's. */
        c.truncated?`<div class="fv-cx-more">מוצגים ${fpEsc(c.limit||items.length)} הפריטים הראשונים בסדר אלפביתי — פריט שאינו ברשימה אינו זמין לבחירה בטופס</div>`:''}
    </div>`;
  },

  /* The pieces of one connect question, found from any of them. */
  connectParts(el){
    const wrap = el && el.closest ? el.closest('.fv-connect') : null;
    if(!wrap) return null;
    return {wrap, inp: wrap.querySelector('.fv-cx-q'), list: wrap.querySelector('.fv-cx-list'),
            sel: wrap.querySelector('.fv-cx-sel')};
  },
  /* Open the list. Reached from the box (focus, click, typing, ↓) and from
     the list itself when the page focuses it to point at a blank required
     question — then the cursor is handed to the box, where typing searches. */
  openConnect(el){
    const p = this.connectParts(el);
    if(!p || !p.inp || p.inp.disabled) return;
    // the cursor handed back to the box after a chip's × — not a request to open
    if(el === p.inp && p.inp._quiet){ p.inp._quiet = false; return; }
    p.list.classList.remove('fv-cx-shut');
    p.inp.setAttribute('aria-expanded', 'true');
    if(el === p.list) p.inp.focus();
  },
  /* Shut, and forget the search: a word typed and then walked away from
     must not leave the next opening narrowed to it. */
  shutConnect(el){
    const p = this.connectParts(el);
    if(!p) return;
    if(p.inp && p.inp.value){ p.inp.value = ''; this.filterConnect(p.inp); }
    p.list.classList.add('fv-cx-shut');
    if(p.inp) p.inp.setAttribute('aria-expanded', 'false');
  },
  /* Focus left the question altogether — not merely moved from the box to a
     row of its own list (Tab), which is still inside it. */
  leaveConnect(wrap, e){
    const to = e && e.relatedTarget;
    if(to && wrap.contains(to)) return;
    this.shutConnect(wrap);
  },
  keyConnect(inp, e){
    // Enter would submit the form from a box somebody was only searching in
    if(e.key === 'Enter'){ e.preventDefault(); return; }
    if(e.key === 'Escape'){ this.shutConnect(inp); return; }
    if(e.key === 'ArrowDown'){
      e.preventDefault();
      this.openConnect(inp);
      const p = this.connectParts(inp);
      const first = p && [...p.list.querySelectorAll('.fv-opt input')]
        .find(x=>x.closest('.fv-opt').style.display !== 'none');
      if(first) first.focus();
    }
  },
  /* A row was ticked or chosen: say what the answer now is above the box.
     Where only one item may be chosen and it was chosen by pointer — a click
     or a tap — that is the end of the question and the list shuts. Not on
     the keyboard: arrows inside a radio group choose as they move, and
     shutting on each one made the list impossible to walk through; there,
     Enter or Esc is the end (keyList). */
  pickedConnect(list, e){
    this.drawConnectChosen(list);
    const byPointer = !!list._ptr;
    list._ptr = false;
    if(byPointer && e && e.target && e.target.type === 'radio') this.closeToBox(list);
  },
  // shut the list and put the cursor back in the box, quietly
  closeToBox(el){
    const p = this.connectParts(el);
    this.shutConnect(el);
    if(p && p.inp){ p.inp._quiet = true; p.inp.focus(); }
  },
  /* Keys on a row of the list: Esc and Enter end the question (Enter never
     submits the form from here), and any key marks the next choice as the
     keyboard's, not the pointer's. */
  keyList(list, e){
    list._ptr = false;
    if(e.key === 'Escape' || e.key === 'Enter'){ e.preventDefault(); this.closeToBox(list); }
  },
  /* The chips: one per chosen item, each with its own × — built from the
     rows themselves, so a chip can only ever name something the list holds.
     Text through textContent, never markup: a label is somebody's item name. */
  drawConnectChosen(list){
    const p = this.connectParts(list);
    if(!p || !p.sel) return;
    p.sel.textContent = '';
    [...list.querySelectorAll('input:checked')].filter(x=>x.value !== '').forEach(x=>{
      const chip = document.createElement('span');
      chip.className = 'fv-cx-chip';
      const t = document.createElement('span');
      t.textContent = (x.closest('.fv-opt').textContent || '').trim();
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'fv-cx-x'; b.textContent = '×';
      b.setAttribute('aria-label', 'הסרה: ' + t.textContent);
      b.onclick = ()=>{
        x.checked = false;
        // a single choice with a "ללא" row goes back to it, as a fresh one starts
        const blank = x.type === 'radio' && list.querySelector('input[value=""]');
        if(blank) blank.checked = true;
        this.drawConnectChosen(list);
        /* the button just pressed is gone with the redraw; the cursor goes
           back to the box rather than to nowhere */
        if(p.inp){ p.inp._quiet = true; p.inp.focus(); }
      };
      chip.appendChild(t); chip.appendChild(b);
      p.sel.appendChild(chip);
    });
  },

  /* The search box under a connect question, narrowing its list as it is
     typed into. Hidden through style and not the `hidden` attribute: .fv-opt
     is display:flex, and an author rule beats the attribute's display:none,
     so `hidden` on one of these rows changes nothing at all. A chosen item
     that no longer matches stays chosen — the filter is a view of the list,
     not an edit of the answer. */
  filterConnect(inp){
    const list = inp && document.getElementById(inp.getAttribute('aria-controls'));
    if(!list) return;
    const q = String(inp.value||'').trim().toLowerCase();
    let shown = 0;
    list.querySelectorAll('.fv-opt[data-l]').forEach(row=>{
      const hit = !q || row.getAttribute('data-l').indexOf(q) >= 0;
      row.style.display = hit ? '' : 'none';
      if(hit) shown++;
    });
    const none = document.getElementById(list.id + '-none');
    if(none) none.hidden = shown > 0;
  },

  /* What the person typed, keyed by component id — the only identifier the
     respondent was ever given. Returns {answers, missing}: everything, and
     the labels of the required questions that are still empty. The server
     checks the same thing again and is the one that decides; this is so
     somebody is told before the round trip, not instead of it. */
  collect(doc, root){
    const answers = {}, missing = [], bad = [];
    (doc.components||[]).forEach(c=>{
      if(c.kind !== 'question') return;
      const el = root.querySelector('#fa-' + c.id);
      if(!el) return;
      let val = null;
      const type = c.type;
      /* A box that is not ticked is `false`, which is an ANSWER. Sending
         null instead is how "no" became "left blank": the cell ended up
         absent rather than false. Same reasoning for 0 below. */
      if(type === 'checkbox') val = !!el.checked;
      else if(type === 'dropdown' && el.classList.contains('fv-multi')){
        val = [...el.querySelectorAll('input:checked')].map(x=>x.value);
        if(!val.length) val = null;
      }
      /* People travel as ids and not as names, so they are numbers here —
         the server matches them against _can_be_assigned, which compares to
         an integer column. A people question nobody may answer draws no
         boxes at all, and falls out of this as null: if it was required the
         person is told beside the field, rather than by a refusal after the
         round trip. */
      else if(type === 'people'){
        /* querySelectorAll and not a check for the boxes first: where there
           are none the element IS the explanatory sentence, it answers with
           an empty list, and that falls out below as null — which is what
           makes it reportable as missing instead of invisible. */
        val = [...el.querySelectorAll('input:checked')].map(x=>Number(x.value));
        if(!val.length) val = null;
      }
      /* A connect answer is a list of item ids, as numbers, whichever of
         radio or tick drew it — the column holds a list either way. The
         "ללא" radio carries an empty value and is dropped here, so choosing
         it is the same as choosing nothing. Where the reader may not see the
         linked board, the element is the explanatory sentence, finds no
         boxes, and falls out as null — reportable as missing, with the
         reason, exactly like אחראים above. */
      else if(type === 'connect'){
        val = [...el.querySelectorAll('input:checked')]
          .filter(x=>x.value !== '').map(x=>Number(x.value));
        if(!val.length) val = null;
      }
      else if(type === 'files') val = (el._tokens && el._tokens.length)
        ? el._tokens.map(t=>t.token) : null;
      else if(type === 'number') val = el.value === '' ? null : Number(el.value);
      else val = el.value || null;
      /* Emptiness spelled out, never inferred from truthiness: `0` and
         `false` are values, and `if(!val)` would call both of them blank. */
      const empty = val === null || val === undefined
        || (typeof val === 'string' && !val.trim())
        || (Array.isArray(val) && !val.length);
      /* A required checkbox is a box that has to be ticked. An unticked one
         is `false` — an answer, and the wrong one — so it is refused by its
         own rule rather than by being mistaken for nothing. */
      if(c.required && (empty || (type === 'checkbox' && val === false))){
        missing.push({id:c.id, label:c.label||'', why:this.cannotAnswer(el)});
        return;
      }
      if(!empty){
        const why = this.badValue(c, val);
        if(why){ bad.push({id:c.id, label:c.label||'', why}); return; }
        answers[String(c.id)] = val;
      }
    });
    return {answers, missing, bad};
  },

  /* Why this required question could not be answered AT ALL, as against
     merely not having been — '' when it simply was not.

     Two questions are drawn as a sentence rather than as a control: אחראים
     where the reader may not be told who the people are, and a file question
     on a page with nothing wired to take an upload. "שדה חובה" beside a
     thing there is no way to fill is an instruction nobody can follow, so
     the reason is said instead. Read off the element the renderer drew,
     because the element is what knows which of the two shapes it became. */
  cannotAnswer(el){
    const cl = el && el.classList;
    if(!cl || !cl.contains) return '';
    if(cl.contains('fv-people')) return 'לא ניתן לבחור אחראים בטופס הזה';
    if(cl.contains('fv-connect-off')) return 'לא ניתן לבחור פריט מקושר בטופס הזה';
    if(cl.contains('fv-files-off')) return 'אפשר לצרף קבצים בטופס המפורסם בלבד';
    return '';
  },

  /* Why this value is not one the field can take, or '' if it is.

     A courtesy and not the rule: every one of these runs again on the
     server, against the COLUMN rather than against what the page was told,
     and that is the one that decides. This exists so somebody is told before
     the round trip and beside the field, not instead of being told. */
  badValue(c, val){
    const t = c.type;
    if(t === 'email' && !/^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/.test(String(val)))
      return 'כתובת דוא"ל לא תקינה';
    if(t === 'phone'){
      const v = String(val);
      if(!/^[0-9+()\-. ]{6,24}$/.test(v) || (v.match(/\d/g)||[]).length < 6)
        return 'מספר טלפון לא תקין';
    }
    if(t === 'number' && !isFinite(Number(val))) return 'נדרש מספר';
    if(t === 'date'){
      if(isNaN(new Date(String(val)).getTime())) return 'תאריך לא תקין';
      const s = c.settings || {};
      if(s.min && String(val) < String(s.min)) return 'התאריך מוקדם מ‎-' + s.min;
      if(s.max && String(val) > String(s.max)) return 'התאריך מאוחר מ‎-' + s.max;
    }
    /* A value that is not one of the options can only come from a page gone
       stale, or from somebody editing it. The server refuses it either way;
       saying so here is faster and lands beside the field. */
    if((t === 'status' || t === 'priority') && (c.options||[]).length
        && !(c.options||[]).some(o => String(o.value) === String(val)))
      return 'האפשרות שנבחרה כבר אינה קיימת';
    if((t === 'dropdown' || t === 'people' || t === 'connect') && (c.options||[]).length){
      const ok = (c.options||[]).map(o => String(o.value));
      if((Array.isArray(val)?val:[val]).some(v => ok.indexOf(String(v)) < 0))
        return 'אחת האפשרויות שנבחרו כבר אינה קיימת';
    }
    return '';
  },
};
