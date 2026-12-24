// Admin panel: users (an account page per user; a new one by hand gets a login and a password), requests (letting a
// person in takes a role and a term, nothing to type for them), channels.
import { api, copy, errorText, esc, fmtDate, fmtWhen, haptic, icon, initials, openSheet, openTelegram, segHTML, setBack, t, toast, validity } from './lib.js';
import { openExcel } from './excel.js';
import { follow, goUp, showing } from './route.js';
import { openShell } from './shell.js';

const ROLES = ['economist', 'admin', 'leader'];
const TERMS = ['30', '90', '0'];
const STATES = ['active', 'pending', 'expired', 'blocked'];
const TERM_DAYS = { 30: 30, 90: 90, 0: null };
// the server (_auth.py) enforces the same rules; these only explain them while the admin types
const LOGIN_RE = /^[a-z][a-z0-9._-]{2,31}$/;
const RESERVED = ['admin'];
const PW_RULES = ['length', 'mix', 'space', 'login'];

export function passwordProblems(pw, login) {
  const out = [];
  if (pw.length < 8 || pw.length > 64) out.push('length');
  if (!(/\p{L}/u.test(pw) && /\d/.test(pw))) out.push('mix');
  if (/\s/.test(pw)) out.push('space');
  if (login && pw.toLowerCase().includes(login.toLowerCase())) out.push('login');
  return out;
}

export function renderAdmin(root, nav, state, opts = {}) {
  let data = null, error = '', busy = false;
  let view = opts.view || 'users';    // tab: users | requests | channels
  let page = null;                    // {type: 'create' | 'grant' | 'account' | 'result', ...} over the tabs
  let lastKey = '';                   // the page animates in when it changes, not on every refresh
  let chanInput = '';
  let changed = false;                // something was saved: the dashboard's data is stale
  // the open form: kept outside the markup so a re-render does not lose what was typed
  let form = null;
  let loginCheck = { value: '', status: '' }, checkSeq = 0, checkTimer = null;
  let want = opts.asked || null;      // the page an address asks for (browser): it waits for the data

  const leave = (tab) => {
    if (changed) nav.reload({ home: true, tab });      // the dashboard loads the new channels and users
    else nav.go('dashboard', { tab });
  };
  const back = () => {
    haptic(); goUp();
    if (page) { page = null; form = null; draw(); window.scrollTo(0, 0); } else leave();
  };
  let main = null;
  const shell = openShell(root, nav, state, {
    go(section) {
      if (section !== 'admin') { haptic(); leave(section); }
      else if (page) back();
    },
    redraw: () => draw(),
    gone: () => clearTimeout(checkTimer),
  });
  setBack(back);

  async function load() {
    let r = null;
    try { r = await api('admin'); } catch (e) { r = null; }
    if (r && r.ok) { data = r; error = ''; } else { error = errorText(r); }
    if (data && want) { take(want); want = null; }
    if (page && page.type === 'account' && data && !account(page.id)) { page = null; goUp(); }
    draw();
  }
  async function act(action, body) {
    haptic();
    let r = null;
    try { r = await api(action, body); } catch (e) { r = null; }
    if (!r || !r.ok) { haptic('error'); toast(errorText(r)); return null; }
    changed = true;
    return r;
  }
  const account = (id) => ((data && data.accounts) || []).find((a) => String(a.id) === String(id));
  /** What an account is called: without a password its login is only a number, so it goes by the person's name. */
  const nameOf = (a) => (a.has_password ? '' : a.full_name || a.tg_name || '');
  /** The address of what is on screen, and the way back from an address. */
  function address() {
    if (page && page.type === 'account') return ['admin', 'users', String(page.id)];
    if (page && page.type === 'grant') return ['admin', 'requests', String(page.request.id)];
    return page ? ['admin', 'new'] : view === 'users' ? ['admin'] : ['admin', view];
  }
  function take({ path: [, section, id] }) {
    view = ['requests', 'channels'].includes(section) ? section : 'users';
    page = null; form = null;
    if (section === 'new') startCreate();
    else if (section === 'users' && account(id)) startAccount(id);
    else if (section === 'requests' && findReq(id)) startGrant(findReq(id));
  }
  const findReq = (id) => ((data && data.requests) || []).find((r) => String(r.id) === String(id));

  // ------------------------------------------------------------ pieces ----
  const credsHTML = (c) => `
    <div class="creds" role="status">
      <div class="ok">${icon('check', 16, 2.2)}${esc(c.title)}</div>
      <div class="secret"><div><small>Login</small><span class="mono">${esc(c.login)}</span></div>
        <button class="icon-btn" data-copy="${esc(c.login)}" aria-label="${esc(t('admin.copyLogin'))}">${icon('copy', 16)}</button></div>
      <div class="secret"><div><small>${esc(t('auth.password'))}</small><span class="mono">${esc(c.password)}</span></div>
        <button class="icon-btn" data-copy="${esc(c.password)}" aria-label="${esc(t('admin.copyPassword'))}">${icon('copy', 16)}</button></div>
      <p class="note">${esc(c.note || t('admin.once'))}</p>
    </div>`;
  const topbar = (title, mono = false, extra = '') => `
    <header class="topbar">
      <button class="icon-btn" id="back" aria-label="${esc(t('back'))}">${icon('back', 18, 2)}</button>
      <h1${mono ? ' class="mono"' : ''}>${esc(title)}</h1>${extra}
    </header>`;
  /** Labelled facts, one a line (never "a · b"); an empty one is left out. */
  const factsHTML = (rows) => {
    const known = rows.filter(([, v]) => v);
    return known.length ? `<dl class="kv">${known.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : '';
  };
  const requester = (r) => [[t('contact.org'), r.organization],
    ['Telegram', r.tg_username ? '@' + r.tg_username : r.tg_name === r.full_name ? '' : r.tg_name]];
  const statePill = (s) => `<span class="pill ${s}"><span class="dot"></span>${esc(t('admin.stats.' + s))}</span>`;

  // a login and a password the admin may type, with live checks
  const pwField = (label) => `
    <div class="field">
      <div class="label-row"><span class="label">${esc(label)}</span>
        <div class="seg compact" role="group">${segHTML([['auto', t('admin.auto')], ['manual', t('admin.manual')]], form.pwMode, 'pwmode')}</div></div>
      ${form.pwMode === 'auto' ? `<div class="readonly">${icon('lock', 18)}<span>${esc(t('admin.pwAuto'))}</span></div>` : `
      <div class="input-wrap">${icon('lock', 18)}
        <input id="pw" class="mono" type="${form.showPw ? 'text' : 'password'}" autocomplete="new-password" autocapitalize="none"
               autocorrect="off" spellcheck="false" maxlength="64" placeholder="${esc(t('admin.pwPh'))}">
        <button type="button" class="icon-btn ghost" id="eye" aria-label="${esc(t(form.showPw ? 'auth.hidePw' : 'auth.showPw'))}">${icon(form.showPw ? 'eyeOff' : 'eye', 18)}</button></div>
      <p class="hint" id="pwHint" aria-live="polite"></p>
      <ul class="rules" id="pwRules">${PW_RULES.map((k) => `<li data-rule="${k}">${icon('check', 14, 2.2)}<span>${esc(t('admin.rules.' + k))}</span></li>`).join('')}</ul>`}
    </div>`;
  const loginField = () => `
    <div class="field">
      <div class="label-row"><span class="label">Login</span>
        <div class="seg compact" role="group">${segHTML([['auto', t('admin.auto')], ['manual', t('admin.manual')]], form.loginMode, 'loginmode')}</div></div>
      ${form.loginMode === 'auto'
        ? `<div class="readonly">${icon('user', 18)}<span class="mono">${esc((data.next_login || {})[form.role] || '')}</span></div>`
        : `<div class="input-wrap">${icon('user', 18)}
            <input id="login" class="mono" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false"
                   maxlength="32" placeholder="${esc(t('admin.loginPh'))}" value="${esc(form.login)}"></div>
          <p class="hint" id="loginHint" aria-live="polite"></p>`}
    </div>`;

  // ------------------------------------------------------------- views ----
  function draw() {
    const key = page ? `${page.type}:${page.id || ''}:${page.action || ''}` : view;
    const fx = data && key !== lastKey ? ' fade' : '';
    if (data) lastKey = key;
    if (!data) {
      main = shell.page('admin', 'screen admin top', `${topbar(t('admin.title'))}
        ${error ? `<p class="form-error" role="alert">${esc(error)}</p><button class="btn primary" id="reload">${esc(t('retry'))}</button>`
                : '<div class="boot"><span class="spinner"></span></div>'}`);
      return bind();
    }
    const pw = main.querySelector('#pw');
    if (pw && form) form.pw = pw.value;                   // the password lives only in the DOM and here
    let body;
    if (page && page.type === 'create') body = createHTML();
    else if (page && page.type === 'grant') body = grantHTML();
    else if (page && page.type === 'account') body = accountHTML();
    else if (page && page.type === 'result') body = `${topbar(t('admin.newUser'))}${credsHTML(page.result)}
      <button class="btn secondary" id="doneBtn" style="margin-top:12px">${esc(t('admin.doneBtn'))}</button>`;
    else body = tabsHTML();
    main = shell.page('admin', `screen admin ${page ? 'pg-' + page.type : 'top'}${fx}`, body);
    bind();
    if (fx) window.scrollTo(0, 0);
    showing(address(), {}, t('admin.title'));
  }

  function tabsHTML() {
    const reqs = data.requests || [];
    const tabs = [['users', t('admin.tabUsers')], ['requests', t('admin.tabRequests')], ['channels', t('admin.tabChannels')]];
    return `${topbar(t('admin.title'), false, `<button class="icon-btn wide" id="excel">${icon('download', 17, 2)}Excel</button>`)}
      ${error ? `<p class="form-error" role="alert">${esc(error)}</p>` : ''}
      <div class="seg admin-tabs" role="group">${tabs.map(([id, label]) => `
        <button type="button" data-view="${id}" aria-pressed="${id === view}">${esc(label)}${
          id === 'requests' && reqs.length ? `<span class="count">${reqs.length}</span>` : ''}</button>`).join('')}</div>
      ${view === 'users' ? usersHTML() : view === 'requests' ? requestsHTML() : channelsHTML()}`;
  }

  function usersHTML() {
    const c = data.count || {}, accounts = data.accounts || [];
    return `
      <div class="stats">${STATES.map((s) => `<div class="stat"><span>${esc(t('admin.stats.' + s))}</span><b>${c[s] || 0}</b></div>`).join('')}</div>
      <button class="btn primary" id="newUser">${icon('plus', 18, 2)}${esc(t('admin.newUser'))}</button>
      <section class="card users table" aria-label="${esc(t('admin.list'))}">
        ${accounts.length ? accounts.map((a) => {
          const name = nameOf(a), more = (name ? a.organization : a.full_name) || (a.tg_username ? '@' + a.tg_username : '');
          return `
          <button type="button" class="user" data-acc="${a.id}">
            <span class="avatar">${esc(initials(name || a.login))}</span>
            <span class="who">
              <span class="line1">${name ? `<b>${esc(name)}</b>` : `<span class="mono">${esc(a.login)}</span>`}${statePill(a.state)}</span>
              ${more ? `<span class="line2 c2">${esc(more)}</span>` : ''}
              <span class="line2 c3">${esc(t('roles.' + a.role))}</span>
              <span class="line2 c4">${esc(validity(a))}</span>
            </span>
            <span class="chev">${icon('chevronRight', 18)}</span>
          </button>`;
        }).join('') : `<p class="empty">${esc(t('admin.empty'))}</p>`}
      </section>`;
  }

  function requestsHTML() {
    const reqs = data.requests || [], handled = data.handled || [];
    const main = (r) => (r.account && r.reason === 'other'
      ? `<button class="btn primary small" data-open-acc="${r.account.id}">${esc(t('admin.openAccount'))}</button>`
      : `<button class="btn primary small" data-grant="${r.id}">${esc(t('admin.approve'))}</button>`);
    return `
      <section class="card stack" aria-label="${esc(t('admin.tabRequests'))}">
        ${reqs.length ? `<div class="reqs">${reqs.map((r) => `
          <div class="req">
            <b class="who">${esc(r.full_name)}</b>
            ${factsHTML([...requester(r),
              ...(r.account ? [[t('auth.login'), r.account.has_password ? r.account.login : ''], [t('admin.role'), t('roles.' + r.account.role)],
                [t('admin.f.state'), t('admin.stats.' + r.account.state)]] : []),
              [t('admin.f.reason'), t('contact.reasons.' + r.reason)], [t('admin.f.when'), fmtWhen(r.created_at)]])}
            ${r.message ? `<p class="msg">${esc(r.message)}</p>` : ''}
            <div class="actions">
              <button class="btn secondary small" data-close-req="${r.id}">${esc(t('close'))}</button>${main(r)}
            </div>
            ${r.tg_username ? `<button type="button" class="link write" data-write="${esc(r.tg_username)}">${icon('send', 15)}${esc(t('admin.write'))}</button>` : ''}
          </div>`).join('')}</div>` : `<p class="empty">${esc(t('admin.requestsEmpty'))}</p>`}
      </section>
      ${handled.length ? `
      <section class="card" aria-label="${esc(t('admin.handled'))}">
        <h2>${esc(t('admin.handled'))}</h2>
        <div class="hist">${handled.map((r) => `
          <div class="hrow">
            <span class="who"><b>${esc(r.full_name)}</b><small>${esc(t('contact.reasons.' + r.reason))}</small>
              <small>${esc(fmtWhen(r.handled_at || r.created_at))}</small></span>
            <span class="pill ${r.status === 'rejected' ? 'blocked' : 'active'}">${esc(t(r.status === 'rejected' ? 'admin.statusRejected' : 'admin.statusDone'))}</span>
          </div>`).join('')}</div>
      </section>` : ''}`;
  }

  function channelsHTML() {
    const list = data.channels || [];
    return `
      <section class="card stack" aria-label="${esc(t('admin.chanAdd'))}">
        <div class="card-head"><span class="tile">${icon('send', 18)}</span>
          <div><h2>${esc(t('admin.chanAdd'))}</h2><p class="sub">${esc(t('admin.chanSub'))}</p></div></div>
        <form class="chan-add" id="chanForm" novalidate>
          <input id="chanInput" class="input mono" autocomplete="off" autocapitalize="none" spellcheck="false"
                 placeholder="${esc(t('admin.chanPh'))}" value="${esc(chanInput)}">
          <button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>
            ${busy ? '<span class="spinner sm"></span>' : esc(t('admin.chanAddBtn'))}</button>
        </form>
      </section>
      <section class="card users table" aria-label="${esc(t('admin.tabChannels'))}">
        ${list.map((c) => `
          <div class="user">
            <span class="avatar">${esc((c.display || c.handle.slice(1)).charAt(0).toUpperCase())}</span>
            <span class="who">
              <span class="line1"><b>${esc(c.display || c.title || c.handle)}</b>
                <span class="pill ${c.active ? 'active' : 'expired'}"><span class="dot"></span>${esc(t(c.active ? 'admin.chanActive' : 'admin.chanPaused'))}</span></span>
              <span class="line2 mono c2">${esc(c.handle)}</span>
              <span class="line2 c4">${esc(t('admin.chanSince', { d: fmtDate(c.changed_at || c.added_at) }))}</span>
            </span>
            <button class="icon-btn ghost" data-chan="${esc(c.handle)}" aria-label="${esc(c.title || c.handle)}">${icon('more', 18)}</button>
          </div>`).join('')}
      </section>`;
  }

  const roleTermHTML = () => `
        <div class="field"><span class="label" id="roleLabel">${esc(t('admin.role'))}</span>
          <div class="seg" role="group" aria-labelledby="roleLabel">${segHTML(ROLES.map((r) => [r, t('roles.' + r)]), form.role, 'role')}</div></div>
        <div class="field"><span class="label" id="termLabel">${esc(t('admin.term'))}</span>
          <div class="seg" role="group" aria-labelledby="termLabel">${segHTML(TERMS.map((x) => [x, t('admin.terms.' + x)]), form.term, 'term')}</div></div>`;

  /** The older way: a login and a password for the admin to hand over. */
  function createHTML() {
    return `${topbar(t('admin.newUser'))}
      <section class="card stack">${roleTermHTML()}</section>
      <section class="card stack">${loginField()}${pwField(t('auth.password'))}</section>
      <button class="btn primary" id="submit" style="margin-top:12px" disabled>${busy ? '<span class="spinner sm"></span>' : esc(t('admin.createBtn'))}</button>`;
  }

  /** A person who asked is let in: only what they may see and for how long. */
  function grantHTML() {
    const rq = page.request;
    return `${topbar(t('admin.approve'))}
      <section class="card stack">
        <div><div class="person"><span class="avatar">${esc(initials(rq.full_name))}</span><b>${esc(rq.full_name)}</b></div>
          ${factsHTML(requester(rq))}</div>
        ${roleTermHTML()}
      </section>
      <button class="btn primary" id="grant" style="margin-top:12px" ${busy ? 'disabled' : ''}>${busy ? '<span class="spinner sm"></span>'
        : `${icon('check', 18, 2.2)}${esc(t('admin.approve'))}`}</button>`;
  }

  function accountHTML() {
    const a = account(page.id), name = nameOf(a);
    const own = a.login === ((state.data && state.data.me) || {}).login;   // the server refuses it too
    const rows = [
      [t('contact.fullName'), name === a.full_name ? '' : a.full_name], [t('contact.org'), a.organization],
      ['Telegram', a.tg_username ? '@' + a.tg_username : name === a.tg_name ? '' : a.tg_name],
      [t('admin.role'), t('roles.' + a.role)],
      [t('admin.f.valid'), validity(a)],
      [t('admin.f.seen'), a.last_seen_at ? fmtWhen(a.last_seen_at) : t('admin.notSignedIn')],
      [t('admin.f.created'), fmtDate(a.created_at)],
    ];
    return `${topbar(name || a.login, !name, statePill(a.state))}
      <section class="card">${factsHTML(rows)}</section>
      ${page.result ? `<section class="card stack">${credsHTML(page.result)}
          <button class="btn secondary" id="resultDone">${esc(t('admin.doneBtn'))}</button></section>`
        : page.action ? actionHTML(a) : `
      <section class="card menu-card"><div class="menu">
        ${a.has_password ? `<button data-do="password"><span class="ic">${icon('key', 18)}</span>${esc(t('admin.changePw'))}</button>` : ''}
        <button data-do="extend"><span class="ic">${icon('calendar', 18)}</span>${esc(t('admin.extend'))}</button>
        ${own ? '' : `<button data-do="role"><span class="ic">${icon('user', 18)}</span>${esc(t('admin.changeRole'))}</button>`}
        ${a.status === 'blocked'
          ? `<button data-do="unblock"><span class="ic">${icon('unlock', 18)}</span>${esc(t('admin.unblock'))}</button>`
          : `<button data-do="block" class="danger"><span class="ic">${icon('ban', 18)}</span>${esc(t('admin.block'))}</button>`}
        <button data-do="delete" class="danger"><span class="ic">${icon('trash', 18)}</span>${esc(t('admin.removeUser'))}</button>
      </div></section>`}`;
  }

  function actionHTML(a) {
    const buttons = (label, danger) => `
      <div class="pair">
        <button class="btn secondary" data-cancel>${esc(t('cancel'))}</button>
        <button class="btn primary${danger ? ' danger' : ''}" id="confirm" ${busy ? 'disabled' : ''}>
          ${busy ? '<span class="spinner sm"></span>' : esc(label)}</button>
      </div>`;
    if (page.action === 'password') {
      return `<section class="card stack">
        <h2>${esc(t('admin.changePw'))}</h2>
        ${pwField(t('admin.newPassword'))}
        <p class="note">${esc(t('admin.resetNote'))}</p>
        ${buttons(t('admin.confirm'))}</section>`;
    }
    if (page.action === 'extend') {
      const days = TERM_DAYS[form.term];
      const base = Math.max(Date.now(), a.expires_at ? new Date(a.expires_at).getTime() : 0);
      const result = days == null ? t('admin.newForever') : t('admin.newUntil', { d: fmtDate(new Date(base + days * 864e5).toISOString()) });
      return `<section class="card stack">
        <h2>${esc(t('admin.extend'))}</h2>
        <div class="seg" role="group">${segHTML(TERMS.map((x) => [x, t('admin.terms.' + x)]), form.term, 'term')}</div>
        <p class="note">${esc(a.expires_at ? t('admin.nowUntil', { d: fmtDate(a.expires_at) }) : t('admin.nowForever'))}<br><b>${esc(result)}</b></p>
        ${buttons(t('admin.confirm'))}</section>`;
    }
    if (page.action === 'role') {
      return `<section class="card stack">
        <h2>${esc(t('admin.changeRole'))}</h2>
        <div class="seg" role="group">${segHTML(ROLES.map((r) => [r, t('roles.' + r)]), form.role, 'role')}</div>
        ${buttons(t('admin.confirm'))}</section>`;
    }
    if (page.action === 'delete') {
      return `<section class="card stack">
        <h2>${esc(t('admin.removeUser'))}</h2>
        <p class="note">${esc(t('admin.removeUserNote'))}</p>
        ${buttons(t('admin.remove'), true)}</section>`;
    }
    const blocking = page.action === 'block';
    return `<section class="card stack">
      <h2>${esc(t(blocking ? 'admin.block' : 'admin.unblock'))}</h2>
      ${blocking ? `<p class="note">${esc(t('admin.blockNote'))}</p>` : ''}
      ${buttons(t(blocking ? 'admin.block' : 'admin.unblock'), blocking)}</section>`;
  }

  // ------------------------------------------------------- live checks ----
  const formLogin = () => (form.loginMode === 'manual' ? form.login : ((data.next_login || {})[form.role] || ''));

  function checkPassword() {
    const rules = main.querySelector('#pwRules');
    if (!rules) return true;
    const pw = main.querySelector('#pw').value;
    const login = page.type === 'account' ? account(page.id).login : formLogin();
    const bad = passwordProblems(pw, login);
    rules.querySelectorAll('li').forEach((li) => {
      const ok = pw && !bad.includes(li.dataset.rule);
      li.className = pw ? (ok ? 'ok' : 'bad') : '';
      li.querySelector('svg').outerHTML = icon(pw && !ok ? 'close' : 'check', 14, 2.2);
    });
    const hint = main.querySelector('#pwHint');
    hint.className = 'hint' + (pw ? (bad.length ? ' bad' : ' ok') : '');
    hint.textContent = pw ? t(bad.length ? 'admin.pwInvalid' : 'admin.pwValid') : '';
    return !!pw && !bad.length;
  }

  function showLogin() {
    const hint = main.querySelector('#loginHint');
    if (!hint) return true;
    const v = form.login;
    let cls = '', text = '';
    if (!v) { /* nothing typed yet */ }
    else if (!LOGIN_RE.test(v)) { cls = 'bad'; text = t('admin.loginBad'); }
    else if (RESERVED.includes(v)) { cls = 'bad'; text = t('admin.loginTaken'); }
    else if (loginCheck.value !== v || !loginCheck.status) { text = t('admin.checking'); }
    else if (loginCheck.status === 'free') { cls = 'ok'; text = t('admin.loginFree'); }
    else { cls = 'bad'; text = t(loginCheck.status === 'taken' ? 'admin.loginTaken' : 'admin.loginBad'); }
    hint.className = 'hint' + (cls ? ' ' + cls : '');
    hint.innerHTML = text ? `${cls ? icon(cls === 'ok' ? 'check' : 'close', 14, 2.2) : '<span class="spinner xs"></span>'}<span>${esc(text)}</span>` : '';
    return cls === 'ok';
  }

  function checkLogin() {
    const v = form.login;
    clearTimeout(checkTimer);
    if (!v || !LOGIN_RE.test(v) || RESERVED.includes(v) || loginCheck.value === v) return;
    loginCheck = { value: v, status: '' };
    const seq = ++checkSeq;
    checkTimer = setTimeout(async () => {
      let r = null;
      try { r = await api('check_login', { login: v }); } catch (e) { r = null; }
      if (seq !== checkSeq) return;                       // a newer value is being checked
      loginCheck = { value: v, status: r && r.ok ? r.state : '' };
      if (!loginCheck.status) loginCheck.value = '';      // network trouble: check again on the next key
      showLogin(); refreshSubmit();
    }, 350);
  }

  function refreshSubmit() {
    const btn = main.querySelector('#submit');
    if (btn) {
      const loginOk = form.loginMode === 'auto' || showLogin();
      const pwOk = form.pwMode === 'auto' || checkPassword();
      btn.disabled = busy || !loginOk || !pwOk;
    }
    const conf = main.querySelector('#confirm');
    if (conf && page && page.action === 'password') conf.disabled = busy || (form.pwMode === 'manual' && !checkPassword());
    if (conf && page && page.action === 'role') conf.disabled = busy || form.role === account(page.id).role;
  }

  // -------------------------------------------------------------- open ----
  function startCreate() {
    form = { role: 'economist', term: '30', loginMode: 'auto', pwMode: 'auto', login: '', pw: '', showPw: false };
    page = { type: 'create' };
  }
  function startGrant(request) {
    form = { role: (request.account || {}).role || 'economist', term: '30' };
    page = { type: 'grant', request };
  }
  function startAccount(id) {
    page = { type: 'account', id, action: null };
    form = { term: '30', pwMode: 'auto', pw: '', showPw: false };
  }
  function closeRequest(rq) {
    const close = openSheet(document.body, rq.full_name, `
      <div class="menu">
        <button data-finish="close"><span class="ic">${icon('check', 18)}</span>
          <span>${esc(t('admin.markDone'))}<small>${esc(t('admin.markDoneNote'))}</small></span></button>
        <button data-finish="reject" class="danger"><span class="ic">${icon('ban', 18)}</span>
          <span>${esc(t('admin.reject'))}<small>${esc(t('admin.rejectNote'))}</small></span></button>
      </div>`, (body) => {
      body.querySelectorAll('[data-finish]').forEach((b) => b.addEventListener('click', async () => {
        if (b.disabled) return;
        body.querySelectorAll('button').forEach((x) => { x.disabled = true; });
        if (await act(b.dataset.finish, { request_id: rq.id })) { close(); setBack(back); toast(t('admin.done')); load(); }
        else body.querySelectorAll('button').forEach((x) => { x.disabled = false; });
      }));
    });
  }
  /** A channel's actions: pause or switch back on, delete; pausing and deleting ask first. */
  function channelSheet(c) {
    const menu = `<div class="menu">
        ${c.active
          ? `<button data-step="pause"><span class="ic">${icon('pause', 18)}</span>${esc(t('admin.pause'))}</button>`
          : `<button data-step="resume"><span class="ic">${icon('play', 18)}</span>${esc(t('admin.resume'))}</button>`}
        <button data-step="rename"><span class="ic">${icon('edit', 18)}</span>${esc(t('admin.rename'))}</button>
        <button data-step="delete" class="danger"><span class="ic">${icon('trash', 18)}</span>${esc(t('admin.removeChannel'))}</button>
      </div>`;
    const renameHTML = () => `
      <div class="input-wrap"><input id="chanName" maxlength="28" autocomplete="off" value="${esc(c.name || '')}"
        placeholder="${esc(c.display || c.handle)}"></div>
      <p class="note">${esc(t('admin.renameNote'))}</p>
      <div class="pair">
        <button class="btn secondary" data-step="menu">${esc(t('cancel'))}</button>
        <button class="btn primary" data-save>${esc(t('admin.save'))}</button>
      </div>`;
    const confirm = (note, label) => `
      <p class="note">${esc(note)}</p>
      <div class="pair">
        <button class="btn secondary" data-step="menu">${esc(t('cancel'))}</button>
        <button class="btn primary danger" data-ok>${esc(label)}</button>
      </div>`;
    let close = null;
    const run = async (action, button) => {
      button.disabled = true;
      if (await act(action, { handle: c.handle })) {
        close(); setBack(back); toast(t(action === 'channel_delete' ? 'admin.removed' : 'admin.done')); load();
      } else button.disabled = false;
    };
    const mount = (body, _close, fill) => {
      body.querySelectorAll('[data-step]').forEach((b) => b.addEventListener('click', () => {
        haptic();
        const step = b.dataset.step;
        if (step === 'menu') return fill(menu);
        if (step === 'resume') return run('channel_resume', b);
        if (step === 'rename') {
          fill(renameHTML());
          const save = body.querySelector('[data-save]');
          save.addEventListener('click', async () => {
            save.disabled = true;
            if (await act('channel_rename', { handle: c.handle, name: body.querySelector('#chanName').value })) {
              close(); setBack(back); toast(t('admin.done')); load();
            } else save.disabled = false;
          });
          return;
        }
        fill(step === 'pause' ? confirm(t('admin.pauseNote'), t('admin.pause'))
          : confirm(t('admin.removeChannelNote'), t('admin.remove')));
        body.querySelector('[data-ok]').addEventListener('click', (e) =>
          run(step === 'pause' ? 'channel_pause' : 'channel_delete', e.currentTarget));
      }));
    };
    close = openSheet(document.body, c.title || c.handle, menu, mount);
  }

  // -------------------------------------------------------------- bind ----
  function bind() {
    const $ = (s) => main.querySelector(s);
    const on = (sel, fn) => main.querySelectorAll(sel).forEach((el) => el.addEventListener('click', (e) => fn(el, e)));
    if ($('#back')) $('#back').addEventListener('click', back);
    if ($('#reload')) $('#reload').addEventListener('click', () => { haptic(); error = ''; draw(); load(); });
    on('[data-view]', (el) => { haptic(); view = el.dataset.view; draw(); });
    on('[data-copy]', (el) => copy(el.dataset.copy));
    if ($('#excel')) $('#excel').addEventListener('click', () => { haptic(); openExcel(state.data.stats); });
    if ($('#newUser')) $('#newUser').addEventListener('click', () => { haptic(); startCreate(); draw(); });
    on('[data-acc]', (el) => { haptic(); startAccount(el.dataset.acc); draw(); });
    on('[data-open-acc]', (el) => { haptic(); startAccount(el.dataset.openAcc); draw(); });
    on('[data-grant]', (el) => { haptic(); startGrant(findReq(el.dataset.grant)); draw(); });
    on('[data-close-req]', (el) => { haptic(); closeRequest(findReq(el.dataset.closeReq)); });
    on('[data-write]', (el) => { haptic(); openTelegram('https://t.me/' + el.dataset.write); });
    if ($('#doneBtn')) $('#doneBtn').addEventListener('click', () => { haptic(); goUp(); page = null; form = null; view = 'users'; draw(); });

    // channels
    if ($('#chanForm')) $('#chanForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      chanInput = $('#chanInput').value.trim();
      if (!chanInput) return;
      busy = true; draw();
      const r = await act('channel_add', { handle: chanInput });
      busy = false;
      if (r) { haptic('success'); chanInput = ''; toast(t('admin.chanAdded')); await load(); } else draw();
    });
    on('[data-chan]', (el) => {
      haptic();
      channelSheet((data.channels || []).find((x) => x.handle === el.dataset.chan));
    });

    // the forms (new user, a request) and account actions share the segmented choices
    on('[data-role]', (el) => { haptic(); form.role = el.dataset.role; draw(); });
    on('[data-term]', (el) => { haptic(); form.term = el.dataset.term; draw(); });
    on('[data-loginmode]', (el) => { haptic(); form.loginMode = el.dataset.loginmode; draw(); });
    on('[data-pwmode]', (el) => { haptic(); form.pwMode = el.dataset.pwmode; form.pw = ''; draw(); });
    const pw = $('#pw');
    if (pw) {
      pw.value = form.pw || '';
      pw.addEventListener('input', () => { form.pw = pw.value; refreshSubmit(); });
      $('#eye').addEventListener('click', (e) => {
        form.showPw = !form.showPw;                      // in place: a re-render would clear the password
        pw.type = form.showPw ? 'text' : 'password';
        e.currentTarget.innerHTML = icon(form.showPw ? 'eyeOff' : 'eye', 18);
        e.currentTarget.setAttribute('aria-label', t(form.showPw ? 'auth.hidePw' : 'auth.showPw'));
        pw.focus();
      });
    }
    const login = $('#login');
    if (login) login.addEventListener('input', () => {
      const v = login.value.trim().toLowerCase();
      if (v !== login.value) { const at = login.selectionStart; login.value = v; login.setSelectionRange(at, at); }
      form.login = v;
      checkLogin(); refreshSubmit();
    });
    if (page && form) { if (form.loginMode === 'manual') checkLogin(); refreshSubmit(); }

    if ($('#grant')) $('#grant').addEventListener('click', async () => {
      busy = true; draw();
      const r = await act('grant', { request_id: page.request.id, role: form.role, term: form.term });
      busy = false;
      if (!r) return draw();
      haptic('success');
      if (r.delivered) toast(t('admin.granted')); else toast(t('admin.grantedQuiet'), 5000);
      goUp(); page = null; form = null; view = 'requests';
      load();
    });
    if ($('#submit')) $('#submit').addEventListener('click', async () => {
      const body = { role: form.role, term: form.term };
      if (form.loginMode === 'manual') body.login = form.login;
      if (form.pwMode === 'manual') body.password = $('#pw').value;
      busy = true; refreshSubmit();
      const r = await act('create', body);
      busy = false;
      if (!r) {
        if (form.loginMode === 'manual') { loginCheck = { value: '', status: '' }; checkLogin(); }
        return refreshSubmit();
      }
      haptic('success');
      page = { type: 'result', result: { title: t('admin.ready'), login: r.account.login, password: r.password } };
      form = null;
      draw(); load();
    });

    // account page
    on('[data-do]', (el) => {
      haptic(); page.action = el.dataset.do;
      form = { term: '30', role: account(page.id).role, pwMode: 'auto', pw: '', showPw: false }; draw();
    });
    on('[data-cancel]', () => { haptic(); page.action = null; draw(); });
    if ($('#resultDone')) $('#resultDone').addEventListener('click', () => { haptic(); page.result = null; page.action = null; draw(); });
    if ($('#confirm')) $('#confirm').addEventListener('click', async () => {
      const a = account(page.id), what = page.action;
      const body = { id: a.id };
      if (what === 'password' && form.pwMode === 'manual') body.password = $('#pw').value;
      else if (what === 'extend') body.term = form.term;
      else if (what === 'role') body.role = form.role;
      busy = true; draw();
      const r = await act(what === 'password' ? 'reset' : what, body);
      busy = false;
      if (!r) return draw();
      haptic('success');
      if (what === 'delete') { goUp(); page = null; form = null; toast(t('admin.removed')); draw(); return load(); }
      if (what === 'password') page.result = { title: t('admin.newPassword'), login: r.account.login, password: r.password, note: t('admin.resetNote') };
      else { page.action = null; toast(t('admin.done')); }
      draw(); load();
    });
  }

  follow((asked) => {                                  // Back, Forward or an address typed by hand
    if (asked.path[0] !== 'admin') {
      if (changed) nav.reload();
      return changed;
    }
    if (data) { take(asked); draw(); } else want = asked;
    return true;
  });
  draw();
  load();
}
