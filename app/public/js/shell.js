// The frame around the dashboard and the admin panel. The sections are at the bottom of a phone and on the left of
// a wider screen; on a computer the brand, the language and the account are there too, on every page.
import { bindViewPicker, esc, haptic, icon, initials, inTelegram, lang, LANGS, logo, openSheet, openSite, setLang, signOut, t, validity, viewPicker } from './lib.js';

const SECTIONS = [['home', 'home'], ['topics', 'layers'], ['posts', 'news'], ['method', 'book']];

/** go(section): a section was picked; redraw(): the language changed; gone(): another screen took over. */
export function openShell(root, nav, state, { go, redraw, gone }) {
  const me = (state.data && state.data.me) || {};
  const name = me.name || (me.owner ? '' : me.login) || '';       // the owner has no name here, only the role
  const el = document.createElement('div');
  el.className = 'app-shell';
  el.innerHTML = '<main></main><nav class="tabbar"></nav>';
  const bar = el.querySelector('nav');
  let main = el.querySelector('main'), drawnIn = '';
  const watch = new MutationObserver(() => { if (!el.isConnected) { watch.disconnect(); gone(); } });
  root.replaceChildren(el);
  watch.observe(root, { childList: true });

  function drawBar() {
    drawnIn = lang();
    const button = (id, ic, label, cls = '') => `<button type="button" data-nav="${id}"${cls}>${icon(ic, 22)}<span>${esc(label)}</span></button>`;
    bar.setAttribute('aria-label', t('dash.title'));
    bar.innerHTML = `
      <div class="side-brand">${logo(32)}<b>${esc(t('dash.title'))}</b></div>
      ${SECTIONS.map(([id, ic]) => button(id, ic, t('tabs.' + id))).join('')}
      ${me.is_admin ? button('admin', 'users', t('dash.users'), ' class="wide"') : ''}
      <div class="side-foot">
        <button type="button" data-menu="lang">${icon('globe', 20)}<span>${esc(LANGS.find(([id]) => id === lang())[1])}</span></button>
        <button type="button" data-menu="account"><span class="avatar">${name ? esc(initials(name)) : icon('user', 18)}</span>
          <span class="who"><b>${esc(name || t('roles.' + me.role))}</b>${name ? `<small>${esc(t('roles.' + me.role))}</small>` : ''}</span></button>
      </div>`;
    bar.querySelectorAll('[data-nav]').forEach((b) => b.addEventListener('click', () => go(b.dataset.nav)));
    bar.querySelector('[data-menu="lang"]').addEventListener('click', openLanguage);
    bar.querySelector('[data-menu="account"]').addEventListener('click', openAccount);
  }

  /** Puts a page into the frame and marks its section. */
  function page(section, cls, html) {
    const next = document.createElement('main');
    next.className = cls;
    next.innerHTML = html;
    main.replaceWith(next);
    main = next;
    if (drawnIn !== lang()) drawBar();
    bar.querySelectorAll('[data-nav]').forEach((b) => {
      if (b.dataset.nav === section) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
    main.querySelector('#lang')?.addEventListener('click', openLanguage);
    main.querySelector('#account')?.addEventListener('click', openAccount);
    return main;
  }

  function openLanguage() {
    haptic();
    openSheet(root, t('langTitle'), `<div class="menu">${LANGS.map(([id, label]) =>
      `<button data-lang="${id}"><span>${esc(label)}</span>${id === lang() ? `<span class="check">${icon('check', 20, 2.2)}</span>` : ''}</button>`).join('')}</div>`,
    (body, close) => body.querySelectorAll('[data-lang]').forEach((b) => b.addEventListener('click', () => {
      haptic(); setLang(b.dataset.lang); close(); redraw();
    })));
  }

  function openAccount() {
    haptic();
    const site = inTelegram && state.data.web;               // the address of the browser version, when it is on
    const row = (attr, ic, label, more = '') => `<button ${attr}><span class="ic">${icon(ic, 18)}</span><span>${esc(label)}${more ? `<small>${esc(more)}</small>` : ''}</span></button>`;
    openSheet(root, name || me.login || t('dash.account'), `
      <dl class="kv"><div><dt>${esc(t('admin.role'))}</dt><dd>${esc(t('roles.' + me.role))}</dd></div>
        <div><dt>${esc(t('admin.f.valid'))}</dt><dd>${esc(validity(me))}</dd></div></dl>
      ${me.can_view ? viewPicker(me.role) : ''}
      <div class="menu">
        ${me.is_admin ? row('data-users', 'users', t('dash.users')) : ''}
        ${site ? row('data-site', 'monitor', t('dash.web'), site) : ''}
        ${me.owner && inTelegram ? '' : row('class="danger" data-logout', 'logout', t('dash.logout'))}
      </div>`, (body, close) => {
      bindViewPicker(body, me.role, () => { close(); nav.reload(); });
      body.querySelector('[data-users]')?.addEventListener('click', () => { haptic(); close(); go('admin'); });
      body.querySelector('[data-site]')?.addEventListener('click', () => { haptic(); close(); openSite(site); });
      body.querySelector('[data-logout]')?.addEventListener('click', async () => {
        haptic();
        try { await signOut(); } catch (e) { /* the reload shows the state */ }
        nav.reload();
      });
    });
  }

  return { page, el };
}
