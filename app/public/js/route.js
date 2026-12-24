// The browser version's address says what is on screen (#/posts?tone=neg), so Back, Forward, refresh and
// bookmarks work there as on any site. In Telegram nothing here runs: the app has Telegram's own back button,
// and the address is Telegram's.
import { closeOpenSheet, inTelegram } from './lib.js';

const BRAND = 'Sentiment Monitor';
let inCharge = null;            // the screen on show: opens an address, or returns false when it is not one of its own
let openOther = () => {};       // app.js: opens the screen that an address belongs to
let at = 0;                     // where in the history we are
let arriving = true;            // the next screen takes the address as it is: a first visit, Back, a new sign-in
let goingUp = false;            // the next screen is the one that this page was opened from
let own = 0;                    // moves made by this module, already on screen
const depth = {};               // place in the history -> how far down the page was scrolled

const scroller = () => document.querySelector('.leader-scroll') || document.scrollingElement;
const scrollBack = () => { scroller().scrollTop = depth[at] || 0; };
const pageOf = (hash) => hash.split('?')[0] || '#/home';
const write = (how, hash, state) => history[how](state, '', location.pathname + location.search + hash);

/** What the address asks for: {path: ['admin', 'users', '12'], q: URLSearchParams}. */
export function route() {
  const [path, query] = inTelegram ? [''] : location.hash.replace(/^#\/?/, '').split('?');
  let parts = [];
  try { parts = path.split('/').filter(Boolean).map(decodeURIComponent); } catch (e) { /* mistyped */ }
  return { path: parts, q: new URLSearchParams(query || '') };
}

/** The screen that opens addresses from now on; null while signing in. */
export function follow(open) {
  if (inTelegram) return;
  inCharge = open;
  if (!open) document.title = BRAND;
}
export const onOther = (open) => { openOther = open; };
export const arrive = () => { arriving = true; };
export const goUp = () => { goingUp = true; };

/** A screen was drawn: its address and title. Another page is a new step in the history; another period or filter of
 *  the same page is not. */
export function showing(path, params = {}, title = '') {
  if (inTelegram) return;
  document.title = title ? `${title} · ${BRAND}` : BRAND;
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString().replace(/%2C/g, ',').replace(/%40/g, '@');
  const page = '#/' + path.map(encodeURIComponent).join('/');
  const hash = page === '#/home' && !query ? '' : page + (query ? '?' + query : '');
  const was = location.hash, state = history.state || {}, first = arriving, up = goingUp;
  arriving = goingUp = false;
  if (hash !== was) {
    if (up && state.from === hash) { own += 1; history.back(); }       // the page they came from is one step behind
    else if (up || first || pageOf(hash) === pageOf(was)) write('replaceState', hash, { ...state, n: at });
    else { at += 1; depth[at] = 0; write('pushState', hash, { n: at, from: was }); }
  }
  if (first && depth[at]) scrollBack();
}

if (!inTelegram) {
  history.scrollRestoration = 'manual';                 // the pages are drawn here, later than a browser would scroll
  if (history.state && history.state.n >= 0) {          // a refresh: the pages before it keep their places too
    at = history.state.n;
    try { Object.assign(depth, JSON.parse(sessionStorage.getItem('uzei.scroll'))); } catch (e) { /* storage blocked */ }
  }
  write('replaceState', location.hash, { ...history.state, n: at });
  addEventListener('scroll', (e) => {
    const el = e.target === document ? document.scrollingElement : e.target;
    if (el === scroller()) depth[at] = el.scrollTop;
  }, { capture: true, passive: true });
  const keep = () => {
    try { sessionStorage.setItem('uzei.scroll', JSON.stringify(depth)); } catch (e) { /* storage blocked */ }
  };
  addEventListener('pagehide', keep);
  document.addEventListener('visibilitychange', keep);  // a phone may drop a hidden tab without a pagehide
  addEventListener('popstate', (e) => {
    const to = e.state && e.state.n >= 0 ? e.state.n : at + 1;     // an address typed by hand has no place yet
    if (own) { own -= 1; at = to; return scrollBack(); }
    if (closeOpenSheet()) { own += 1; return history.go(at - to); }    // Back closes a sheet and stays on the page
    at = to;
    if (!e.state) { depth[at] = 0; write('replaceState', location.hash, { n: at }); }
    if (!inCharge) return;                               // still signing in: the address waits
    arriving = true;
    if (inCharge(route()) === false) openOther();
    scrollBack();
  });
}
