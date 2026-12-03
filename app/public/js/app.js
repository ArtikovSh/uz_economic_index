// Mini App entry: asks the server who the Telegram user is and opens the right screen.
import { api, applyTheme, errorText, syncLang, tg } from './lib.js';
import { renderContact, renderDenied, renderError, renderLogin, renderOutside, renderSent } from './screens.js';
import { renderAdmin } from './admin.js';
import { renderDashboard } from './dashboard.js';
import { renderLeader } from './leader/app.js';
import { startSmooth } from './smooth.js';

const root = document.getElementById('root');
startSmooth(root);
const state = { auth: null, data: null, requestOpen: false };
let deepLink = new URLSearchParams(location.search).get('screen');   // bot buttons open ?screen=admin or =requests
const SCREENS = {
  login: renderLogin, contact: renderContact, sent: renderSent, denied: renderDenied,
  outside: renderOutside, error: renderError, admin: renderAdmin, dashboard: renderDashboard, leader: renderLeader,
};

const nav = {
  go(screen, opts) {
    window.scrollTo(0, 0);
    SCREENS[screen](root, nav, state, opts || {});
  },
  reload() { return boot(); },
};

async function boot() {
  applyTheme();
  if (!tg || !tg.initData) return nav.go('outside');
  root.innerHTML = '<div class="boot"><span class="spinner"></span></div>';
  let r = null;
  try { r = await api(); } catch (e) { r = null; }
  if (r && r.status === 401) return nav.go('outside');
  if (!r || !r.auth) return nav.go('error', { text: errorText(r) });
  syncLang(r.lang);
  state.auth = r.auth;
  state.requestOpen = !!r.request_open;
  state.data = r.auth === 'ok' ? r : null;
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
  return nav.go(r.me?.role === 'leader' ? 'leader' : 'dashboard');
}

if (tg) {
  try { tg.ready(); tg.expand(); } catch (e) { /* older clients */ }
  try { tg.onEvent('themeChanged', applyTheme); } catch (e) { /* older clients */ }
}
boot();
