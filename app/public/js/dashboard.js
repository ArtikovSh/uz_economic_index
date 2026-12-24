// Dashboard: four sections over the daily index data.
import { esc, haptic, icon, openSheet, setBack, sheetIsOpen, t } from './lib.js';
import { buildModel, locate, TYPES } from './stats.js';
import { openShell } from './shell.js';
import { follow, showing } from './route.js';
import { renderOverview } from './views/overview.js';
import { renderMethod, renderTopics } from './views/topics.js';
import { newsFrom, newsQuery, newsState, renderPosts } from './views/posts.js';

const VIEWS = { home: renderOverview, topics: renderTopics, posts: renderPosts, method: renderMethod };

/** opts.tab: the section to open; opts.asked: what the address asks for (browser); otherwise the one left last. */
export function renderDashboard(root, nav, state, opts = {}) {
  setBack(null);
  const model = buildModel((state.data && state.data.stats) || {});
  const me = (state.data && state.data.me) || {};
  const ui = state.ui || (state.ui = { tab: 'home', type: 'kun', keys: {}, posts: null });
  const desktop = window.matchMedia('(min-width: 1024px)');
  let main = null, disposeView = null;
  // Views own observers; they are released when the page or the whole screen changes.
  const dispose = () => { if (disposeView) disposeView(); disposeView = null; };
  const resize = () => { if (ui.tab === 'posts') draw(false); };
  const shell = openShell(root, nav, state, {
    go(section) {
      if (section === 'admin') { haptic(); nav.go('admin'); } else if (section !== ui.tab) go(section);
    },
    redraw: () => draw(false),
    gone() { dispose(); desktop.removeEventListener('change', resize); },
  });
  desktop.addEventListener('change', resize);

  const ctx = {
    root, nav, model, me, ui, draw, go,
    isActive: () => !!main && main.isConnected,
    sheet: (title, html, mount) => openSheet(root, title, html, mount),
    period: () => locate(model, ui.type, ui.keys[ui.type]),
    setType(type) { haptic(); ui.type = type; draw(false); },
    setKey(key) { haptic(); ui.keys[ui.type] = key; draw(false); },
    pickType() {
      haptic();
      ctx.sheet(t('period.pick'), `<div class="menu">${TYPES.map((p) =>
        `<button data-pt="${p}"><span>${esc(t('period.' + p))}</span>${p === ui.type ? `<span class="check">${icon('check', 20, 2.2)}</span>` : ''}</button>`).join('')}</div>`,
      (body, close) => body.querySelectorAll('[data-pt]').forEach((b) => b.addEventListener('click', () => {
        close(); ctx.setType(b.dataset.pt);
      })));
    },
  };

  /** Switch section; the news start from the selected period (and topic, when given). */
  function go(tab, { topics } = {}) {
    haptic();
    if (tab === 'posts' && model.last && (topics || !ui.posts)) {
      ui.posts = newsState(model, ctx.period().cur, topics || []);
    }
    ui.tab = tab;
    window.scrollTo(0, 0);
    draw();
  }

  /** The address of what is on screen, and the way back from an address. The latest period is left out of it,
   *  so a saved address keeps showing the newest day. */
  function address() {
    if (ui.tab === 'posts') return ui.posts ? newsQuery(model, ui.posts) : {};
    if (ui.tab === 'method' || !model.last) return {};
    const { cur, nextKey } = ctx.period();
    return { period: ui.type === 'kun' ? '' : ui.type, at: nextKey ? cur.key : '' };
  }
  function take({ path, q }) {
    ui.tab = Object.hasOwn(VIEWS, path[0]) ? path[0] : 'home';
    if (ui.tab === 'posts') { if (model.last) ui.posts = newsFrom(model, q, ui.posts); return; }
    if (ui.tab === 'method') return;
    ui.type = TYPES.includes(q.get('period')) ? q.get('period') : 'kun';
    ui.keys[ui.type] = q.get('at');
  }

  function draw(animate = true) {
    const oldPanel = root.querySelector('.filters-panel');
    const focused = oldPanel?.contains(document.activeElement) ? document.activeElement : null;
    const focusAttr = focused && [...focused.attributes].find((a) => a.name.startsWith('data-'));
    const panelScroll = oldPanel?.scrollTop || 0;
    const listScroll = oldPanel?.querySelector('.cp-list')?.scrollTop || 0;
    dispose();
    if (!sheetIsOpen()) setBack(null);
    if (ui.tab === 'posts' && !ui.posts && model.last) ui.posts = newsState(model, ctx.period().cur);
    const view = VIEWS[ui.tab](ctx);
    main = shell.page(ui.tab, `screen app view-${ui.tab}${animate ? ' fade' : ''}`, view.html);
    if (view.bind) disposeView = view.bind(main);
    const panel = main.querySelector('.filters-panel');
    if (panel) {
      const target = focused?.id === 'cpq' ? panel.querySelector('#cpq') : focusAttr &&
        [...panel.querySelectorAll(`[${focusAttr.name}]`)].find((b) => b.getAttribute(focusAttr.name) === focusAttr.value);
      if (focused) (target || panel.querySelector('#cpq'))?.focus({ preventScroll: true });
      panel.scrollTop = panelScroll;
      const list = panel.querySelector('.cp-list');
      if (list) list.scrollTop = listScroll;
    }
    showing([ui.tab], address(), ui.tab === 'home' ? '' : t('tabs.' + ui.tab));
  }

  follow((asked) => {                                  // Back, Forward or an address typed by hand
    if (asked.path[0] === 'admin' && me.is_admin) return false;
    take(asked);
    draw();
    return true;
  });
  if (opts.asked) take(opts.asked);
  if (opts.tab) ui.tab = opts.tab;
  draw();
}
