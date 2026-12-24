// Smooth changes for every filter and switch, in the economist, admin and leader apps alike.
// The screens re-render their HTML on each change, so the old element is gone by the time the
// new one appears; this module remembers what each control looked like and moves the new one
// from there:
//  * segmented groups get one sliding "thumb" under the pressed button (no background jump);
//  * switches, chips, tiles and checkboxes that come back in a new state start from the old one,
//    so their CSS transitions run;
//  * the dashboard's EAI/ESI figures count from the old value to the new one;
// Nothing here changes what a screen shows or does; with reduced motion everything lands at once.

const GROUPS = '.seg, .leader-seg, .leader-tones';
const STATEFUL = '[role="switch"][aria-checked], .chips [aria-pressed], .leader-tiles [aria-pressed], .cp-row[aria-pressed]';
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const dataKey = (el) => [...el.attributes].filter((a) => a.name.startsWith('data-')).map((a) => `${a.name}=${a.value}`).join('&');

// a group is the same control across re-renders when its buttons carry the same data attributes
const groupKey = (g) => [...g.querySelectorAll(':scope > button')].map((b) => {
  const a = [...b.attributes].find((x) => x.name.startsWith('data-'));
  return a ? `${a.name}=${a.value}` : b.textContent.trim();
}).join('|');

const thumbs = new Map();          // group key -> last rectangle of its thumb
const states = new Map();          // control key -> last state
const figures = new Map();         // figure key -> last text

function rectOf(g) {
  const on = g.querySelector(':scope > button[aria-pressed="true"]');
  if (!on || !g.offsetWidth) return null;
  return { x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight };
}

function place(thumb, r) {
  thumb.style.width = `${r.w}px`;
  thumb.style.height = `${r.h}px`;
  thumb.style.transform = `translate(${r.x}px, ${r.y}px)`;
}

// a label that changes width later (a web font, a count badge) moves the pressed button: follow it
function follow(g) {
  const t = g && g.isConnected && g.querySelector(':scope > .seg-thumb'), r = t && rectOf(g);
  if (r) { place(t, r); thumbs.set(groupKey(g), r); }
}
const sizes = new ResizeObserver((entries) => new Set(entries.map((e) => e.target.closest(GROUPS))).forEach(follow));

function syncGroup(g) {
  const key = groupKey(g), r = rectOf(g);
  let thumb = g.querySelector(':scope > .seg-thumb');
  if (!r) { if (thumb) thumb.hidden = true; return; }
  const before = thumbs.get(key);
  thumbs.set(key, r);
  if (!thumb) {
    thumb = document.createElement('span');
    thumb.className = 'seg-thumb';
    thumb.setAttribute('aria-hidden', 'true');
    g.prepend(thumb);
    g.classList.add('has-thumb');
    g.querySelectorAll(':scope > button').forEach((btn) => sizes.observe(btn));
    setTimeout(() => follow(g), 150);        // also when no frame comes to deliver the observer
    const moved = before && (before.x !== r.x || before.y !== r.y || before.w !== r.w);
    thumb.style.transition = 'none';
    place(thumb, moved && !still() ? before : r);
    thumb.getBoundingClientRect();           // the old place is now the computed style ...
    thumb.style.transition = '';
    if (moved && !still()) place(thumb, r);  // ... so moving it here runs the transition, frames or not
    return;
  }
  thumb.hidden = false;
  place(thumb, r);
}

const known = new WeakSet();       // controls already on screen: a change in place animates by itself

function syncStates(root) {
  root.querySelectorAll(STATEFUL).forEach((el) => {
    const attr = el.hasAttribute('aria-checked') ? 'aria-checked' : 'aria-pressed';
    const key = `${attr}:${el.className}:${dataKey(el)}:${el.textContent.trim().slice(0, 40)}`;
    const now = el.getAttribute(attr), before = states.get(key), fresh = !known.has(el);
    known.add(el);
    states.set(key, now);
    if (!fresh || before == null || before === now || still()) return;
    applying = true;                         // a re-rendered control: drawn in the old state, then flipped,
    el.setAttribute(attr, before);           // so its CSS transition runs
    el.getBoundingClientRect();
    el.setAttribute(attr, now);
    applying = false;
  });
}

// "26,0" / "+31,5" / "−10,3" -> number, decimals; back with the new value's own sign rule
const parse = (s) => {
  const m = String(s).match(/^([+−-]?)(\d[\d\s]*)(?:,(\d+))?$/);
  if (!m) return null;
  const v = Number(m[2].replace(/\s/g, '') + '.' + (m[3] || '0')) * (m[1] === '−' || m[1] === '-' ? -1 : 1);
  return { v, d: (m[3] || '').length, plus: m[1] === '+' };
};
const format = (v, d, plus) => (v < 0 ? '−' : plus && v > 0 ? '+' : '') + Math.abs(v).toFixed(d).replace('.', ',');

function syncFigures(root) {
  root.querySelectorAll('.k-val').forEach((el, i) => {
    const node = el.firstChild;
    if (!node || node.nodeType !== 3) return;
    const key = `k${i}`, text = node.textContent.trim(), before = figures.get(key);
    figures.set(key, text);
    if (el.dataset.smoothSeen || before == null || before === text || still()) return;
    el.dataset.smoothSeen = '1';
    const a = parse(before), b = parse(text);
    if (!a || !b) return;
    const t0 = performance.now(), dur = 420;
    const step = (now) => {
      if (!node.isConnected) return;
      const q = Math.min(1, (now - t0) / dur), e = 1 - (1 - q) ** 3;
      node.textContent = q < 1 ? format(a.v + (b.v - a.v) * e, b.d, b.plus || a.plus) : text;
      if (q < 1) requestAnimationFrame(step);
    };
    node.textContent = before;
    requestAnimationFrame(step);
    setTimeout(() => { if (node.isConnected) node.textContent = text; }, dur + 120);   // frames may pause in a hidden tab
  });
}

let pending = false, applying = false;
function sync() {
  pending = false;
  document.querySelectorAll(GROUPS).forEach(syncGroup);
  syncStates(document);
  syncFigures(document);
}

export function startSmooth(root = document.body) {
  sync();
  new MutationObserver((list) => {
    // only structural changes and pressed-state flips matter; the thumb's own style changes do not
    if (applying || !list.some((m) => m.type === 'childList' || m.attributeName === 'aria-pressed' || m.attributeName === 'aria-checked')) return;
    if (!pending) { pending = true; queueMicrotask(sync); }
  }).observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-pressed', 'aria-checked'] });
  let resize = 0;
  addEventListener('resize', () => {
    cancelAnimationFrame(resize);
    resize = requestAnimationFrame(() => document.querySelectorAll(`${GROUPS}`).forEach((g) => {
      const t = g.querySelector(':scope > .seg-thumb'), r = rectOf(g);
      if (!t || !r) return;
      t.style.transition = 'none'; place(t, r); t.getBoundingClientRect(); t.style.transition = '';
      thumbs.set(groupKey(g), r);
    }));
  });
}
