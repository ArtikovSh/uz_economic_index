// Screens before the app opens. Telegram already says who the person is, so there is nothing to type: they ask
// for access and wait (the app opens by itself), or come back with one tap after signing out. An older login and
// password still work; the administrator can be written to; blocked and expired accounts are told so.
import { api, errorText, esc, haptic, icon, initials, inTelegram, lang, LANGS, logo, segHTML, setBack, setLang, signOut, t, tg } from './lib.js';

const LOOK_MS = 10000;        // while an answer is awaited, how often the app looks for it

const tgUser = () => (tg && tg.initDataUnsafe && tg.initDataUnsafe.user) || {};
const fullName = (u) => [u.first_name, u.last_name].filter(Boolean).join(' ');
const contactHTML = () => `${esc(t('auth.question'))}<a href="#contact" id="contact" class="link">${esc(t('auth.contactLink'))}</a>${esc(t('auth.contactTail'))}`;
const passwordHTML = () => `${esc(t('auth.havePw'))}<a href="#password" id="password-link" class="link">${esc(t('auth.pwLink'))}</a>.`;

/** Language choice, the brand, a card and a line under it: the frame of every sign-in screen. */
export function frame(card, foot, { fade = false, cls = '' } = {}) {
  return `
    <main class="screen login${cls}${fade ? ' fade' : ''}">
      <div class="lang-row"><div class="seg compact" role="group" aria-label="${esc(t('langTitle'))}">${segHTML(LANGS, lang(), 'lang')}</div></div>
      <div class="login-center">
        <div class="brand">${logo(60)}<div><h1>Sentiment Monitor</h1><p>${esc(t('auth.tag'))}</p></div></div>
        ${card}
      </div>
      ${foot ? `<p class="foot">${foot}</p>` : ''}
    </main>`;
}
export function onLanguage(root, change) {
  root.querySelectorAll('[data-lang]').forEach((b) => b.addEventListener('click', () => {
    haptic(); change(() => setLang(b.dataset.lang));
  }));
}
function onLink(root, id, go) {
  const a = root.querySelector('#' + id);
  if (a) a.addEventListener('click', (e) => { e.preventDefault(); haptic(); go(); });
}
const busyOr = (busy, html) => (busy ? '<span class="spinner sm"></span>' : html);

/** Not signed in: one tap back, or the wait for an answer, or the request for access. */
export function renderLogin(root, nav, state, opts = {}) {
  setBack(null);
  if (state.quick) return renderReturn(root, nav, state);
  if (state.requestOpen) return renderWaiting(root, nav, state);
  return renderAsk(root, nav, state, opts);
}

function renderReturn(root, nav, state) {
  const { name, role } = state.quick;
  let error = '', busy = false, shown = false;
  const draw = () => {
    root.innerHTML = frame(`
      <section class="card form">
        <div class="person"><span class="avatar">${esc(initials(name))}</span>
          <div><b>${esc(name)}</b><small>${esc(t('roles.' + role))}</small></div></div>
        ${error ? `<p class="form-error" role="alert">${esc(error)}</p>` : ''}
        <button class="btn primary" id="enter" ${busy ? 'disabled' : ''}>${busyOr(busy, `${esc(t('auth.signIn'))}${icon('arrowRight', 18, 2)}`)}</button>
      </section>`, passwordHTML(), { fade: !shown });
    shown = true;
    onLanguage(root, (set) => { set(); draw(); });
    onLink(root, 'password-link', () => nav.go('password'));
    root.querySelector('#enter').addEventListener('click', async () => {
      haptic();
      busy = true; error = ''; draw();
      let r = null;
      try { r = await api('quick'); } catch (e) { r = null; }
      busy = false;
      if (r && (r.ok || r.error === 'no_access')) { haptic(r.ok ? 'success' : 'error'); return nav.reload(); }   // closed meanwhile: ask again
      error = errorText(r); haptic('error'); draw();
    });
  };
  draw();
}

function renderAsk(root, nav, state, opts) {
  const form = { full_name: fullName(tgUser()), organization: '', reason: 'access', message: '' };
  let error = '', busy = false, shown = false;
  const read = () => {
    form.full_name = root.querySelector('#fullname').value;
    form.organization = root.querySelector('#org').value;
  };
  const draw = () => {
    root.innerHTML = frame(`
      <form class="card form" id="form" novalidate>
        ${opts.closed ? `<p class="context wrap" role="status">${icon('info', 16)}<span>${esc(t('auth.closed'))}</span></p>` : ''}
        <div><h2>${esc(t('auth.ask'))}</h2><p class="sub">${esc(t('auth.askText'))}</p></div>
        <div class="field"><label for="fullname">${esc(t('contact.fullName'))}</label>
          <input id="fullname" class="input" autocomplete="name" maxlength="80" placeholder="${esc(t('contact.fullNamePh'))}" value="${esc(form.full_name)}"></div>
        <div class="field"><label for="org">${esc(t('contact.org'))}</label>
          <input id="org" class="input" autocomplete="organization" maxlength="120" placeholder="${esc(t('contact.orgPh'))}" value="${esc(form.organization)}"></div>
        ${error ? `<p class="form-error" role="alert">${esc(error)}</p>` : ''}
        <button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>${busyOr(busy, `${esc(t('auth.askBtn'))}${icon('arrowRight', 18, 2)}`)}</button>
      </form>`, passwordHTML(), { fade: !shown });
    shown = true;
    onLanguage(root, (set) => { read(); set(); draw(); });
    onLink(root, 'password-link', () => nav.go('password'));
    root.querySelector('#form').addEventListener('submit', async (e) => {
      e.preventDefault(); read();
      if (form.full_name.trim().length < 3) { error = t('err.name'); haptic('error'); return draw(); }
      busy = true; error = ''; draw();
      let r = null;
      try { r = await api('request', form); } catch (err) { r = null; }
      busy = false;
      if (r && r.ok) { haptic('success'); state.requestOpen = true; return nav.go('login'); }
      error = errorText(r); haptic('error'); draw();
    });
  };
  draw();
}

function renderWaiting(root, nav, state) {
  root.innerHTML = frame(`
      <section class="card waiting" role="status">
        <span class="ring info">${icon('clock', 30, 2)}</span>
        <h2>${esc(t('auth.waitTitle'))}</h2>
        <p>${esc(t('auth.waitText'))}</p>
      </section>`, contactHTML(), { fade: true });
  onLanguage(root, (set) => { set(); renderWaiting(root, nav, state); });
  onLink(root, 'contact', () => nav.go('contact', { from: 'login', reason: 'other' }));
  watchAccess(root, nav, state);
}

/** While an answer is awaited: look every few seconds, and at once when the app comes back to the front. */
function watchAccess(root, nav, state) {
  const screen = root.firstElementChild;
  const look = async () => {
    if (!screen.isConnected) return stop();
    if (document.hidden) return;
    let r = null;
    try { r = await api(); } catch (e) { return; }                       // the next look may get through
    if (!screen.isConnected || !r.auth || (r.auth === state.auth && r.request_open)) return;
    stop();
    if (r.auth !== state.auth) { haptic('success'); return nav.reload(); }
    state.requestOpen = false;                                            // answered, but not with access
    nav.go(state.auth === 'login' ? 'login' : 'denied', { closed: true });
  };
  const timer = setInterval(look, LOOK_MS);
  const stop = () => { clearInterval(timer); document.removeEventListener('visibilitychange', look); };
  document.addEventListener('visibilitychange', look);
}

/** The older way: a login and a password an administrator handed over. */
export function renderPassword(root, nav) {
  setBack(() => nav.go('login'));
  let values = { login: '' }, error = '', busy = false, showPw = false, shown = false;

  const draw = () => {
    root.innerHTML = `
    <main class="screen${shown ? '' : ' fade'}">
      <header class="topbar">
        <button class="icon-btn" id="back" aria-label="${esc(t('back'))}">${icon('back', 18, 2)}</button>
        <h1>${esc(t('auth.pwTitle'))}</h1>
      </header>
      <form class="card form" id="form" novalidate style="margin-top:8px">
        <div class="field">
          <label for="login">${esc(t('auth.login'))}</label>
          <div class="input-wrap">${icon('user', 18)}
            <input id="login" class="mono" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false"
                   placeholder="${esc(t('auth.loginPh'))}" value="${esc(values.login)}"></div>
        </div>
        <div class="field">
          <label for="password">${esc(t('auth.password'))}</label>
          <div class="input-wrap">${icon('lock', 18)}
            <input id="password" class="mono" type="${showPw ? 'text' : 'password'}" autocomplete="current-password"
                   placeholder="${esc(t('auth.passwordPh'))}">
            <button type="button" class="icon-btn ghost" id="eye" aria-label="${esc(t(showPw ? 'auth.hidePw' : 'auth.showPw'))}">${icon(showPw ? 'eyeOff' : 'eye', 18)}</button>
          </div>
        </div>
        ${error ? `<p class="form-error" role="alert">${esc(error)}</p>` : ''}
        <button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>${busyOr(busy, `${esc(t('auth.signIn'))}${icon('arrowRight', 18, 2)}`)}</button>
      </form>
    </main>`;
    shown = true;

    root.querySelector('#back').addEventListener('click', () => { haptic(); nav.go('login'); });
    root.querySelector('#eye').addEventListener('click', (e) => {
      showPw = !showPw;                                       // in place: a re-render would clear the password
      const pw = root.querySelector('#password'), eye = e.currentTarget;
      pw.type = showPw ? 'text' : 'password';
      eye.innerHTML = icon(showPw ? 'eyeOff' : 'eye', 18);
      eye.setAttribute('aria-label', t(showPw ? 'auth.hidePw' : 'auth.showPw'));
      pw.focus();
    });
    root.querySelector('#form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const login = root.querySelector('#login').value.trim();
      const password = root.querySelector('#password').value;
      values.login = login;
      if (!login || !password) { error = t('err.fill'); haptic('error'); return draw(); }
      busy = true; error = ''; draw();
      let r = null;
      try { r = await api('login', { login, password }); } catch (err) { r = null; }
      busy = false;
      if (r && r.ok) { haptic('success'); return nav.reload(); }
      error = errorText(r); haptic('error'); draw();
    });
  };
  draw();
}

export function renderContact(root, nav, state, opts = {}) {
  setBack(() => nav.go(opts.from || 'login'));
  const u = tgUser();
  const form = { full_name: fullName(u), organization: '', reason: opts.reason || 'access', message: '' };
  let error = '', busy = false, shown = false;
  const tgName = u.username ? '@' + u.username : fullName(u);

  const read = () => {
    form.full_name = root.querySelector('#fullname').value;
    form.organization = root.querySelector('#org').value;
    form.message = root.querySelector('#note').value;
  };
  const draw = () => {
    const reasons = ['access', 'other'].map((k) => [k, t('contact.reasons.' + k)]);
    root.innerHTML = `
    <main class="screen${shown ? '' : ' fade'}">
      <header class="topbar">
        <button class="icon-btn" id="back" aria-label="${esc(t('back'))}">${icon('back', 18, 2)}</button>
        <h1>${esc(t('contact.title'))}</h1>
      </header>
      ${state.requestOpen ? `<p class="context" role="status">${icon('info', 16)}<span>${esc(t('contact.pending'))}</span></p>` : ''}
      <form class="card form" id="form" novalidate style="margin-top:8px">
        <div class="field"><label for="fullname">${esc(t('contact.fullName'))}</label>
          <input id="fullname" class="input" autocomplete="name" maxlength="80" placeholder="${esc(t('contact.fullNamePh'))}" value="${esc(form.full_name)}"></div>
        <div class="field"><label for="org">${esc(t('contact.org'))}</label>
          <input id="org" class="input" autocomplete="organization" maxlength="120" placeholder="${esc(t('contact.orgPh'))}" value="${esc(form.organization)}"></div>
        <div class="field"><span class="label" id="reasonLabel">${esc(t('contact.reason'))}</span>
          <div class="chips" role="group" aria-labelledby="reasonLabel">${segHTML(reasons, form.reason, 'reason')}</div></div>
        <div class="field"><label for="note">${esc(t('contact.message'))}</label>
          <textarea id="note" class="input" rows="3" maxlength="500" placeholder="${esc(t('contact.messagePh'))}">${esc(form.message)}</textarea></div>
        <div class="field"><span class="label">${esc(t('contact.telegram'))}</span>
          <div class="readonly">${icon('send', 18)}<span>${esc(tgName || '—')}</span><span class="hint">${esc(t('contact.auto'))}</span></div></div>
        ${error ? `<p class="form-error" role="alert">${esc(error)}</p>` : ''}
        <button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>
          ${busyOr(busy, `${esc(t('contact.send'))}${icon('arrowRight', 18, 2)}`)}
        </button>
      </form>
    </main>`;
    shown = true;
    root.querySelector('#back').addEventListener('click', () => { haptic(); nav.go(opts.from || 'login'); });
    root.querySelectorAll('[data-reason]').forEach((b) => b.addEventListener('click', () => {
      haptic(); read(); form.reason = b.dataset.reason; draw();
    }));
    root.querySelector('#form').addEventListener('submit', async (e) => {
      e.preventDefault(); read();
      if (form.full_name.trim().length < 3) { error = t('err.name'); haptic('error'); return draw(); }
      busy = true; error = ''; draw();
      let r = null;
      try { r = await api('request', form); } catch (err) { r = null; }
      busy = false;
      if (r && r.ok) {
        haptic('success');
        if (form.reason === 'access') state.requestOpen = true;
        return nav.go('sent', { from: opts.from });
      }
      error = errorText(r); haptic('error'); draw();
    });
  };
  draw();
}

export function renderSent(root, nav, state, opts = {}) {
  const back = () => nav.go(opts.from || 'login');
  setBack(back);
  root.innerHTML = `
  <main class="screen fade">
    <div class="center-msg">
      <span class="ring ok">${icon('check', 32, 2.2)}</span>
      <h2>${esc(t('sent.title'))}</h2>
      <p>${esc(t('sent.text'))}</p>
      <button class="btn secondary" id="back">${esc(t('back'))}</button>
    </div>
  </main>`;
  root.querySelector('#back').addEventListener('click', () => { haptic(); back(); });
}

export function renderDenied(root, nav, state) {
  setBack(null);
  const blocked = state.auth === 'blocked';
  const waiting = inTelegram && state.requestOpen;
  root.innerHTML = `
  <main class="screen fade">
    <div class="center-msg">
      <span class="ring warn">${icon(blocked ? 'ban' : 'calendar', 30, 2)}</span>
      <h2>${esc(t(blocked ? 'denied.blocked' : 'denied.expired'))}</h2>
      ${waiting ? `<p role="status">${esc(t('auth.waitTitle'))}. ${esc(t('auth.waitText'))}</p>`
        : inTelegram ? `<button class="btn primary" id="contact">${esc(t('contact.title'))}</button>`
          : `<p>${esc(t('denied.web'))}</p>`}
      <button class="${waiting || !inTelegram ? 'btn secondary' : 'link'}" id="other">${esc(t(inTelegram ? 'denied.other' : 'dash.logout'))}</button>
    </div>
  </main>`;
  onLink(root, 'contact', () => nav.go('contact', { from: 'denied' }));
  root.querySelector('#other').addEventListener('click', async () => {
    haptic();
    try { await signOut(); } catch (e) { /* the reload shows the state anyway */ }
    nav.reload();
  });
  if (waiting) watchAccess(root, nav, state);
}

export function renderOutside(root) {
  setBack(null);
  root.innerHTML = `
  <main class="screen fade">
    <div class="center-msg">${logo(60)}<h2>Sentiment Monitor</h2><p>${esc(t('outside.text'))}</p></div>
  </main>`;
}

export function renderError(root, nav, state, opts = {}) {
  setBack(null);
  root.innerHTML = `
  <main class="screen fade">
    <div class="center-msg">
      <span class="ring warn">${icon('alert', 30, 2)}</span>
      <p>${esc(opts.text || t('err.network'))}</p>
      <button class="btn primary" id="retry">${icon('refresh', 18, 2)}${esc(t('retry'))}</button>
    </div>
  </main>`;
  root.querySelector('#retry').addEventListener('click', () => { haptic(); nav.reload(); });
}
