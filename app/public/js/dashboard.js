// Dashboard shell: four tabs over the daily index data, plus the language and account sheets.
import { bindViewPicker, esc, haptic, icon, inTelegram, lang, LANGS, openSheet, setBack, setLang, signOut, t, validity, viewPicker } from './lib.js';
import { buildModel, locate, TYPES } from './stats.js';
import { renderOverview } from './views/overview.js';
import { renderMethod, renderTopics } from './views/topics.js';
import { newsState, renderPosts } from './views/posts.js';

const TABS = [['home', 'home'], ['topics', 'layers'], ['posts', 'news'], ['method', 'book']];
const VIEWS = { home: renderOverview, topics: renderTopics, posts: renderPosts, method: renderMethod };

export function renderDashboard(root, nav, state) {
  setBack(null);
  const model = buildModel((state.data && state.data.stats) || {});
  const me = (state.data && state.data.me) || {};
  const ui = state.ui || (state.ui = { tab: 'home', type: 'kun', keys: {}, posts: null });
  const check = `<span class="check">${icon('check', 20, 2.2)}</span>`;
  const desktop = window.matchMedia('(min-width: 1024px)');
  let screen = null, disposeView = null;
  // Views own observers; the shell also releases them when navigation replaces the dashboard.
  const dispose = () => { if (disposeView) disposeView(); disposeView = null; };
  const watch = new MutationObserver(() => {
    if (screen && !screen.isConnected) {
      dispose(); desktop.removeEventListener('change', resize); watch.disconnect();
    }
  });
  watch.observe(root, { childList: true });
  const resize = () => { if (screen.isConnected && ui.tab === 'posts') draw(false); };
  desktop.addEventListener('change', resize);

  const ctx = {
    root, nav, model, me, ui, draw, go,
    isActive: () => !!screen && screen.isConnected,
    sheet: (title, html, mount) => openSheet(root, title, html, mount),
    period: () => locate(model, ui.type, ui.keys[ui.type]),
    setType(type) { haptic(); ui.type = type; draw(false); },
    setKey(key) { haptic(); ui.keys[ui.type] = key; draw(false); },
    pickType() {
      haptic();
      ctx.sheet(t('period.pick'), `<div class="menu">${TYPES.map((p) =>
        `<button data-pt="${p}"><span>${esc(t('period.' + p))}</span>${p === ui.type ? check : ''}</button>`).join('')}</div>`,
      (body, close) => body.querySelectorAll('[data-pt]').forEach((b) => b.addEventListener('click', () => {
        close(); ctx.setType(b.dataset.pt);
      })));
    },
  };

  /** Switch tab; the news tab starts from the selected period (and topic, when given). */
  function go(tab, opts = {}) {
    haptic();
    if (tab === 'posts' && model.last && (opts.topics || !ui.posts)) {
      ui.posts = newsState(model, ctx.period().cur, opts.topics || []);
    }
    ui.tab = tab;
    window.scrollTo(0, 0);
    draw();
  }

  function openLanguage() {
    haptic();
    ctx.sheet(t('langTitle'), `<div class="menu">${LANGS.map(([id, label]) =>
      `<button data-lang="${id}"><span>${esc(label)}</span>${id === lang() ? check : ''}</button>`).join('')}</div>`,
    (body, close) => body.querySelectorAll('[data-lang]').forEach((b) => b.addEventListener('click', () => {
      haptic(); setLang(b.dataset.lang); close(); draw(false);
    })));
  }

  function openAccount() {
    haptic();
    ctx.sheet(me.name || me.login || t('dash.account'), `
      <dl class="kv"><div><dt>${esc(t('admin.role'))}</dt><dd>${esc(t('roles.' + me.role))}</dd></div>
        <div><dt>${esc(t('admin.f.valid'))}</dt><dd>${esc(validity(me))}</dd></div></dl>
      ${me.can_view ? viewPicker(me.role) : ''}
      <div class="menu">
        ${me.is_admin ? `<button data-users><span class="ic">${icon('users', 18)}</span><span>${esc(t('dash.users'))}</span></button>` : ''}
        ${me.owner && inTelegram ? '' : `<button class="danger" data-logout><span class="ic">${icon('logout', 18)}</span><span>${esc(t('dash.logout'))}</span></button>`}
      </div>`, (body, close) => {
      bindViewPicker(body, me.role, () => { close(); nav.reload(); });
      const users = body.querySelector('[data-users]');
      if (users) users.addEventListener('click', () => { haptic(); close(); nav.go('admin'); });
      const out = body.querySelector('[data-logout]');
      if (out) out.addEventListener('click', async () => {
        haptic();
        try { await signOut(); } catch (e) { /* the reload shows the state */ }
        nav.reload();
      });
    });
  }

  function draw(animate = true) {
    const oldPanel = root.querySelector('.filters-panel');
    const focused = oldPanel?.contains(document.activeElement) ? document.activeElement : null;
    const focusAttr = focused && [...focused.attributes].find((a) => a.name.startsWith('data-'));
    const panelScroll = root.querySelector('.filters-panel')?.scrollTop || 0;
    const listScroll = root.querySelector('.filters-panel .cp-list')?.scrollTop || 0;
    dispose();
    setBack(null);
    if (ui.tab === 'posts' && !ui.posts && model.last) ui.posts = newsState(model, ctx.period().cur);
    const view = VIEWS[ui.tab](ctx);
    root.innerHTML = `
    <div class="app-shell"><main class="screen app view-${ui.tab}${animate ? ' fade' : ''}">${view.html}</main>
    <nav class="tabbar" aria-label="${esc(t('dash.title'))}">${TABS.map(([id, ic]) =>
      `<button type="button" data-nav="${id}" ${ui.tab === id ? 'aria-current="page"' : ''}>${icon(ic, 22, ui.tab === id ? 1.9 : 1.8)}${esc(t('tabs.' + id))}</button>`).join('')}</nav></div>`;
    screen = root.querySelector('.app-shell');
    if (view.bind) disposeView = view.bind(root);
    const panel = root.querySelector('.filters-panel');
    if (panel) {
      const target = focused?.id === 'cpq' ? panel.querySelector('#cpq') : focusAttr &&
        [...panel.querySelectorAll(`[${focusAttr.name}]`)].find((b) => b.getAttribute(focusAttr.name) === focusAttr.value);
      if (focused) (target || panel.querySelector('#cpq'))?.focus({ preventScroll: true });
      panel.scrollTop = panelScroll;
      const list = panel.querySelector('.cp-list');
      if (list) list.scrollTop = listScroll;
    }
    root.querySelectorAll('[data-nav]').forEach((b) => b.addEventListener('click', () => {
      if (b.dataset.nav !== ui.tab) go(b.dataset.nav);
    }));
    const langBtn = root.querySelector('#lang');
    if (langBtn) langBtn.addEventListener('click', openLanguage);
    const account = root.querySelector('#account');
    if (account) account.addEventListener('click', openAccount);
  }

  draw();
}
