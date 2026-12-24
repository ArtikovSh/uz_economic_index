// Entry of the Mini App and of the browser version: asks the server who this is and opens the right screen.
import { api, applyTheme, errorText, inTelegram, sheetIsOpen, syncLang, tg, watchSession } from './lib.js';
import { renderContact, renderDenied, renderError, renderLogin, renderOutside, renderPassword, renderSent } from './screens.js';
import { renderWeb } from './web.js';
import { renderAdmin } from './admin.js';
import { renderDashboard } from './dashboard.js';
import { renderLeader } from './leader/app.js';
import { arrive, follow, onOther, route } from './route.js';
import { startSmooth } from './smooth.js';

const STALE_MS = 30 * 60000;           // a browser tab opened again after this long looks for a new day

let root = null;
const state = { auth: null, data: null, requestOpen: false, quick: null };
let loadedAt = 0;
let deepLink = new URLSearchParams(location.search).get('screen');   // bot buttons open ?screen=admin or =requests
const SCREENS = {
  login: renderLogin, password: renderPassword, contact: renderContact, sent: renderSent, denied: renderDenied, web: renderWeb,
  outside: renderOutside, error: renderError, admin: renderAdmin, dashboard: renderDashboard, leader: renderLeader,
};

const nav = {
  go(screen, opts) {
    window.scrollTo(0, 0);
    SCREENS[screen](root, nav, state, opts || {});
  },
  /** Asks the server again; home: then to the dashboard (its section `tab`), whatever page this is. */
  reload(opts) { return boot(opts); },
};

/** The dashboard, or in a browser the page its address asks for. */
function open({ home = false, tab } = {}) {
  const me = state.data.me || {}, asked = inTelegram || home ? null : route();
  if (!home) arrive();
  if (asked && asked.path[0] === 'admin' && me.is_admin) return nav.go('admin', { asked });
  return nav.go(me.role === 'leader' ? 'leader' : 'dashboard', { asked, tab });
}

async function boot(opts = {}) {
  applyTheme();
  watchSession(null);
  follow(null);
  root.innerHTML = '<div class="boot"><span class="spinner"></span></div>';
  let r = null;
  try { r = await api(); } catch (e) { r = null; }
  loadedAt = Date.now();
  // initData refused, or a plain browser where signing in from one is switched off
  if (r && (r.status === 401 || (r.status === 404 && !inTelegram))) return nav.go('outside');
  if (!r || !r.auth) return nav.go('error', { text: errorText(r) });
  state.auth = r.auth;
  state.requestOpen = !!r.request_open;
  state.quick = r.quick || null;
  state.data = r.auth === 'ok' ? r : null;
  if (r.auth === 'web_login') return nav.go('web');
  watchSession(() => boot());
  syncLang(r.lang);
  if (r.auth === 'login') return nav.go('login');
  if (r.auth !== 'ok') return nav.go('denied');
  const want = deepLink;
  deepLink = null;                                   // only the first screen after sign-in
  if ((want === 'admin' || want === 'requests') && r.me && r.me.can_view && !r.me.is_admin) {
    // the owner or an admin looking through another role opened a request from the bot: back to the admin view
    deepLink = want;
    try { const v = await api('view', { role: 'admin' }); if (v.ok) return boot(); } catch (e) { /* stays */ }
    deepLink = null;
  }
  if ((want === 'admin' || want === 'requests') && r.me && r.me.is_admin) {
    return nav.go('admin', { view: want === 'requests' ? 'requests' : 'users' });
  }
  return open(opts);
}

/** A browser tab can stay open for days: when the person comes back to it, the new day is there. */
async function refresh() {
  const busy = () => sheetIsOpen() || !!root.querySelector('.leader-onboarding');
  if (document.hidden || state.auth !== 'ok' || busy() || Date.now() - loadedAt < STALE_MS) return;
  loadedAt = Date.now();
  let r = null;
  try { r = await api(); } catch (e) { return; }
  if (!r.auth || !state.data || busy()) { loadedAt = 0; return; }              // not now: the next time
  if (r.auth !== 'ok') return boot();                                         // the session is over
  const news = (x) => JSON.stringify([x.me, x.stats, x.leader]);
  if (news(r) === news(state.data)) return;
  state.data = r;
  if (route().path[0] !== 'admin') open();                                    // the admin panel loads its own data
}

function start() {
  root = document.getElementById('root');
  startSmooth(root);
  if (tg) {
    try { tg.ready(); tg.expand(); } catch (e) { /* older clients */ }
    try { tg.onEvent('themeChanged', applyTheme); } catch (e) { /* older clients */ }
  }
  onOther(() => open());
  if (!inTelegram) document.addEventListener('visibilitychange', refresh);
  boot();
}
// index.html loads this from its head: the page itself may not be read to the end yet
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
