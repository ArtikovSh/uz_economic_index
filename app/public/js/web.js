// Signing in from a plain browser, without a login or a password: a QR code or a button opens the bot, the bot
// asks which number this page shows, and the page, which has been asking the server all along, opens the app.
import { errorText, esc, icon, setBack, t, web } from './lib.js';
import { frame, onLanguage } from './screens.js';

const POLL_MS = 2000;
const RENEW_MAX = 5;                 // new codes by itself while nobody has scanned one: about 18 minutes in all
const KEY = 'esm.web', KEEP_MS = 600000;   // a phone may drop the page while Telegram is open: it then goes on from here

function keep(ask) {
  try { if (ask) sessionStorage.setItem(KEY, JSON.stringify(ask)); else sessionStorage.removeItem(KEY); } catch (e) { /* storage blocked */ }
}
function kept() {
  try { const ask = JSON.parse(sessionStorage.getItem(KEY)); return ask && Date.now() - ask.at < KEEP_MS ? ask : null; } catch (e) { return null; }
}

/** The code with the white margin scanners need; dark on white in every theme. */
const qrSVG = (qr) => `<svg viewBox="-4 -4 ${qr.size + 8} ${qr.size + 8}" shape-rendering="crispEdges" role="img" aria-label="QR">
  <rect x="-4" y="-4" width="${qr.size + 8}" height="${qr.size + 8}" fill="#FFFFFF"/><path d="${esc(qr.path)}" fill="#0F1B2D"/></svg>`;

/** On a computer straight into its Telegram app; on a phone t.me, which opens the app or offers it. */
function appLink(link) {
  if (window.matchMedia('(pointer: coarse)').matches) return link;
  const [, bot, start] = /t\.me\/(\w+)\?start=([\w-]+)/.exec(link) || [];
  return bot ? `tg://resolve?domain=${bot}&start=${start}` : link;
}

export function renderWeb(root, nav) {
  setBack(null);
  let ask = kept();                  // {request, number, link, qr, at, opened}
  let stopped = null;                // instead of a code: {title, text}
  let renewed = 0, timer = null, polling = false, screen = null;

  function draw() {
    const phone = window.matchMedia('(pointer: coarse)').matches;
    root.innerHTML = frame(stopped ? `
      <section class="card waiting" role="alert">
        <span class="ring warn">${icon('refresh', 28, 2)}</span>
        <h2>${esc(stopped.title)}</h2>${stopped.text ? `<p>${esc(stopped.text)}</p>` : ''}
        <button class="btn primary" id="again">${esc(t('web.again'))}</button>
      </section>` : !ask ? '<section class="card web-card"><div class="boot"><span class="spinner"></span></div></section>' : `
      <section class="card web-card${ask.opened ? ' opened' : ''}">
        ${ask.qr ? `<div class="web-qr">${qrSVG(ask.qr)}</div>` : ''}
        <div class="web-side">
          <div><h2>${esc(t('web.title'))}</h2><p class="sub">${esc(t('web.note'))}</p></div>
          ${ask.opened ? '' : `<ol class="web-steps">
            ${ask.qr ? `<li class="wide">${esc(t('web.scan'))}</li><li class="narrow">${esc(t('web.tap'))}</li>` : `<li>${esc(t('web.tap'))}</li>`}
            <li>${esc(t('web.start'))}</li>
            <li>${esc(t('web.pick'))}</li>
          </ol>`}
          <div class="web-pick" role="status">${ask.opened ? `<span>${esc(t('web.opened'))}</span>` : ''}<b>${esc(ask.number)}</b></div>
          ${ask.opened ? '' : `<a class="btn ${phone ? 'primary' : 'secondary'}" id="open" href="${esc(appLink(ask.link))}">${icon('send', 18)}${
            esc(t(phone ? 'web.open' : 'web.here'))}</a>`}
        </div>
      </section>`, stopped || !ask ? '' : esc(t('web.foot')), { fade: !screen, cls: ' web-login' });
    screen = root.firstElementChild;
    onLanguage(root, (set) => { set(); draw(); });
    const again = root.querySelector('#again');
    if (again) again.addEventListener('click', () => { renewed = 0; begin(); });
  }

  function stop(title, text) {
    ask = null; keep(null);
    stopped = { title, text };
    draw();
  }

  async function begin() {
    ask = null; stopped = null;
    keep(null);
    draw();
    let r = null;
    try { r = await web('begin'); } catch (e) { r = null; }
    if (!screen.isConnected) return;
    if (r && r.status === 404) return nav.reload();                       // switched off meanwhile
    if (!r || !r.ok) return stop(errorText(r));
    ask = { request: r.request, number: r.number, link: r.link, qr: r.qr, at: Date.now(), opened: false };
    keep(ask);
    draw();
  }

  async function poll() {
    if (!ask || polling || document.hidden) return;
    const mine = ask;
    let r = null;
    polling = true;
    try { r = await web('poll', { request: mine.request }); } catch (e) { r = null; }
    polling = false;
    if (ask !== mine || !screen.isConnected || !r) return;                 // no network: the next one may get through
    if (r.ok && r.state === 'in') { end(); keep(null); return nav.reload(); }
    if (r.ok && r.state === 'opened' && !ask.opened) { ask.opened = true; keep(ask); return draw(); }
    if (r.error === 'web_denied') return stop(t('web.denied'), t('web.deniedText'));
    if (r.error === 'web_expired') {
      if (!mine.opened && renewed < RENEW_MAX) { renewed += 1; return begin(); }
      return stop(t('web.expired'), t('web.expiredText'));
    }
  }

  const tick = () => { if (screen.isConnected) poll(); else end(); };
  const end = () => { clearInterval(timer); document.removeEventListener('visibilitychange', tick); };
  if (ask) draw(); else begin();
  timer = setInterval(tick, POLL_MS);
  document.addEventListener('visibilitychange', tick);                     // back from Telegram: look at once
  if (ask) poll();
}
