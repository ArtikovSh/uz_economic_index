import { api, errorText, haptic, icon, logo, setBack, t, toast } from '../lib.js';
import { num } from '../fmt.js';
import { follow, goUp, showing } from '../route.js';
import { home, mountHome } from './home.js';
import { topics, mountTopics } from './topics.js';
import { posts, mountPosts } from './posts.js';
import { settings, mountSettings } from './settings.js';
import { onboarding } from './onboarding.js';
import { countUp, periodPanel, text } from './components.js';
import { periods, selectedChannels, TONES, TOPICS } from './model.js';
import { appear, reduced } from './motion.js';

const TABS = [['home', 'home'], ['topics', 'layers'], ['settings', 'settings']];
const VIEWS = { home, topics, posts, settings }, MOUNTS = { home: mountHome, topics: mountTopics, posts: mountPosts, settings: mountSettings };
/** opts.asked: the page an address asks for (browser). */
export function renderLeader(root, nav, state, opts = {}) {
  const shell = document.createElement('div'); shell.className = 'leader-shell'; root.replaceChildren(shell);
  let cleanups = [], numberStop = () => {}, pending = {}, saveTimer, queue = Promise.resolve();
  let confirmed = structuredClone(state.data.prefs);
  const ctx = {
    root, nav, shell, main: null, data: state.data.leader, prefs: state.data.prefs, me: state.data.me, site: state.data.web,
    ui: { tab: 'home', type: 'kun', keys: {}, origin: 'home', scroll: 0, posts: null },
    track: (fn) => cleanups.push(fn), back: null, draw, launch, updatePrefs, flushPrefs, dispose, mark,
    period() {
      const list = periods(ctx.data, ctx.ui.type);
      let index = list.findIndex((p) => p.key === ctx.ui.keys[ctx.ui.type]);
      if (index < 0) index = list.length - 1;
      return { p: list[index] || null, list, index };
    },
    openNews(opts) {
      ctx.ui.origin = ctx.ui.tab; ctx.ui.scroll = ctx.main.scrollTop;
      ctx.ui.posts = { tone: opts.tone || 'all', topics: opts.topics || null, sort: 'new', items: [], total: null, more: false };
      ctx.ui.tab = 'posts'; draw('static');
    },
    animateNumbers(mode, old) { numberStop(); numberStop = countUp(ctx.main, mode, old); },
  };
  function dispose() { cleanups.forEach((fn) => fn()); cleanups = []; numberStop(); clearTimeout(saveTimer); setBack(null); }
  function back() {
    if (ctx.ui.tab !== 'posts') return;
    goUp(); ctx.ui.tab = ctx.ui.origin; draw('static'); ctx.main.scrollTop = ctx.ui.scroll;
  }
  /** The address of what is on screen, and the way back from an address. The latest period is left out of it. */
  function mark() {
    const { tab, type, posts: P } = ctx.ui, { list, index } = ctx.period();
    const period = tab === 'settings' ? {} : { period: type === 'kun' ? '' : type, at: index < list.length - 1 ? list[index].key : '' };
    const news = tab === 'posts' ? { topic: P.topics ? P.topics[0] : '', tone: P.tone === 'all' ? '' : P.tone, sort: P.sort === 'new' ? '' : P.sort } : {};
    showing([tab], { ...period, ...news }, tab === 'home' ? '' : t(tab === 'settings' ? 'leader.settings' : 'tabs.' + tab));
  }
  function take({ path, q }) {
    const one = (key, known, other) => (known.includes(q.get(key)) ? q.get(key) : other);
    ctx.ui.tab = Object.hasOwn(VIEWS, path[0]) ? path[0] : 'home';
    if (ctx.ui.tab === 'settings') return;
    ctx.ui.type = one('period', ['kun', 'hafta', 'oy'], 'kun'); ctx.ui.keys[ctx.ui.type] = q.get('at');
    if (ctx.ui.tab !== 'posts') return;
    const topic = one('topic', TOPICS, null);
    ctx.ui.origin = topic ? 'topics' : 'home'; ctx.ui.scroll = 0;
    ctx.ui.posts = { tone: one('tone', TONES, 'all'), topics: topic && [topic], sort: one('sort', ['old', 'views'], 'new'), items: [], total: null, more: false };
  }
  function updatePrefs(patch) {
    Object.assign(ctx.prefs, patch); Object.assign(pending, patch);
    clearTimeout(saveTimer); saveTimer = setTimeout(flushPrefs, 400);
  }
  function flushPrefs() {
    clearTimeout(saveTimer);
    const patch = pending; pending = {};
    if (!Object.keys(patch).length) return queue;
    queue = queue.then(async () => {
      try {
        // Fetch before persisting so a failed refresh cannot leave saved channels with stale figures.
        const data = patch.channels ? await api('leader_stats', { channels: patch.channels }) : null;
        if (data && !data.ok) throw data;
        const r = await api('prefs_set', patch); if (!r.ok) throw r;
        confirmed = r.prefs;
        if (data && JSON.stringify(ctx.prefs.channels) === JSON.stringify(patch.channels)) ctx.data = data;
        if (shell.isConnected && ctx.ui.tab !== 'settings') draw('update', true);
      } catch (r) {
        for (const key of Object.keys(patch)) {
          if (JSON.stringify(ctx.prefs[key]) === JSON.stringify(patch[key])) ctx.prefs[key] = confirmed[key];
        }
        if (shell.isConnected) draw('update', true);
        toast(errorText(r));
      }
    });
    return queue;
  }
  function launch() {
    confirmed = structuredClone(ctx.prefs);
    shell.innerHTML = '<div class="leader-content"><header class="leader-header"></header><main class="leader-scroll"></main></div><nav class="leader-nav"></nav>';
    ctx.main = shell.querySelector('main'); draw('entry');
  }
  function draw(mode = 'entry', preserve = false) {
    const scroll = preserve ? ctx.main.scrollTop : 0;
    const newsHeight = preserve && ctx.ui.tab === 'posts' && ctx.main.querySelector('.leader-news')?.offsetHeight;
    const old = Object.fromEntries([...ctx.main.querySelectorAll('[data-number]')].map((el) => [el.dataset.number, +el.dataset.display || 0]));
    const oldGauge = +(ctx.main.querySelector('.leader-gauge')?.dataset.value || 0);
    const oldBars = Object.fromEntries([...ctx.main.querySelectorAll('[data-bar]')].map((el) => [el.dataset.bar, el.style.width || el.style.flexGrow]));
    cleanups.forEach((fn) => fn()); cleanups = []; numberStop();
    const tab = ctx.ui.tab;
    shell.dataset.tab = tab;
    shell.querySelector('.leader-header').innerHTML = tab === 'home' ? `${logo(34)}<div><h1>${text('leader.title')}</h1><p>${text('leader.subtitle', { n: num(selectedChannels(ctx).length) })}</p></div>`
      : `${tab === 'posts' ? `<button class="icon-btn" data-back aria-label="${text('back')}">${icon('back')}</button>` : ''}<h1>${text(tab === 'settings' ? 'leader.settings' : 'tabs.' + tab)}</h1>`;
    shell.querySelector('[data-back]')?.addEventListener('click', back);
    ctx.back = tab === 'posts' ? back : null;
    if (!ctx.closeSheet) setBack(ctx.back);
    ctx.main.innerHTML = (tab === 'home' || tab === 'topics' ? periodPanel(ctx) : '') + VIEWS[tab](ctx);
    if (newsHeight) ctx.main.querySelector('.leader-news').style.minHeight = newsHeight + 'px';
    ctx.main.scrollTop = scroll;
    const active = tab === 'posts' ? ctx.ui.origin : tab;
    shell.querySelector('.leader-nav').setAttribute('aria-label', t('leader.navigation'));
    shell.querySelector('.leader-nav').innerHTML = `<div class="side-brand">${logo(32)}<b>${text('leader.title')}</b></div>` + TABS.map(([key, ic]) => `<button data-tab="${key}" ${active === key ? 'aria-current="page"' : ''}>${icon(ic, 22)}<span>${text(key === 'settings' ? 'leader.settings' : 'tabs.' + key)}</span></button>`).join('');
    shell.querySelectorAll('[data-tab]').forEach((b) => { b.onclick = () => {
      if (ctx.ui.tab === b.dataset.tab) return;
      haptic(); ctx.ui.tab = b.dataset.tab; draw('entry');
    }; });
    ctx.main.querySelectorAll('[data-period]').forEach((b) => { b.onclick = () => { ctx.ui.type = b.dataset.period; draw('update', true); }; });
    ctx.main.querySelectorAll('[data-step]').forEach((b) => { b.onclick = () => {
      const { list, index } = ctx.period(), p = list[index + +b.dataset.step];
      if (p) { ctx.ui.keys[ctx.ui.type] = p.key; draw('update', true); }
    }; });
    MOUNTS[tab](ctx, mode, oldGauge);
    ctx.animateNumbers(tab === 'home' && mode === 'entry' && !reduced() && ctx.main.querySelector('.leader-gauge').dataset.target !== '' ? 'waiting' : mode, old);
    if (!reduced() && mode !== 'static') ctx.main.querySelectorAll('[data-bar]').forEach((el) => {
      const prop = el.style.width ? 'width' : 'flexGrow', target = el.style[prop];
      el.style[prop] = mode === 'entry' ? '0' : oldBars[el.dataset.bar] || '0';
      el.getBoundingClientRect();
      const frame = requestAnimationFrame(() => { el.style[prop] = target; });
      ctx.track(() => cancelAnimationFrame(frame));
    });
    if (mode === 'entry') {
      const content = ctx.main.querySelector('.leader-home,.leader-topics,.leader-settings');
      if (content) ctx.track(appear(content));
    }
    mark();
  }
  follow((asked) => {                                  // Back, Forward or an address typed by hand
    if (ctx.main) { take(asked); draw('static'); }     // not while the first questions are asked
    return true;
  });
  if (opts.asked) take(opts.asked);
  setBack(null);
  if (ctx.prefs.onboarded) launch(); else onboarding(ctx);
}
