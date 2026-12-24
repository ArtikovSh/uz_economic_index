// The calendar sheet: a range of days or a single one, among the days that have data (the news, the Excel file).
import { esc, haptic, icon, segHTML, t } from '../lib.js';
import { dayFull, monthName, weekdayShort } from '../fmt.js';

/** Opens it in `sheet` with { mode: 'range' | 'day', from, to } chosen. `presets()`: [label, from, to] of the ready
 *  ranges; `single`: a single day may be asked for; `foot(chosen)`: what stands under the calendar, with a [data-apply]
 *  button; `apply(chosen, close, body)`: that button was pressed. */
export function openDates(sheet, model, title, start, { presets, single = true, foot, apply }) {
  const d = { ...start, picking: false, month: start.to.slice(0, 7) };
  const lastMonth = model.last.slice(0, 7), firstMonth = model.first.slice(0, 7);
  const chosen = () => ({ mode: d.mode, from: d.from, to: d.picking ? d.from : d.to });
  const html = () => {
    const [y, m] = d.month.split('-').map(Number);
    const offset = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7, n = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const cells = [];
    for (let i = 0; i < offset; i += 1) cells.push('<span></span>');
    for (let k = 1; k <= n; k += 1) {
      const s = `${d.month}-${String(k).padStart(2, '0')}`, ok = model.has.has(s);
      const edge = s === d.from || (d.mode === 'range' && !d.picking && s === d.to);
      const inside = d.mode === 'range' && !d.picking && s > d.from && s < d.to;
      cells.push(`<button type="button" data-day="${s}" ${ok ? '' : 'disabled'} class="${edge ? 'edge' : inside ? 'in' : ''}"
          aria-pressed="${edge}" aria-label="${esc(dayFull(s))}">${k}</button>`);
    }
    return `
      ${single ? `<div class="seg">${segHTML([['range', t('ps.range')], ['day', t('ps.day')]], d.mode, 'mode')}</div>` : ''}
      ${d.mode === 'range' ? `<div class="chips">${presets().map(([label, a, b], i, all) => `<button type="button" data-preset="${i}"
        aria-pressed="${!d.picking && i === all.findIndex(([, x, z]) => x === d.from && z === d.to)}">${esc(label)}</button>`).join('')}</div>` : ''}
      <div class="cal-nav">
        <button class="icon-btn" data-month="-1" ${d.month <= firstMonth ? 'disabled' : ''} aria-label="${esc(t('ps.prevMonth'))}">${icon('back', 16, 2)}</button>
        <b>${esc(monthName(m - 1))} ${y}</b>
        <button class="icon-btn" data-month="1" ${d.month >= lastMonth ? 'disabled' : ''} aria-label="${esc(t('ps.nextMonth'))}">${icon('chevronRight', 16, 2)}</button>
      </div>
      <div class="cal">${weekdayShort().map((w) => `<span class="wd">${esc(w)}</span>`).join('')}${cells.join('')}</div>
      ${foot(chosen())}`;
  };
  sheet(title, html(), (body, close, fill) => {
    const redraw = () => fill(html());
    body.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => {
      haptic(); d.mode = b.dataset.mode; d.picking = false; if (d.mode === 'day') d.to = d.from; redraw();
    }));
    body.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => {
      haptic(); const [, a, z] = presets()[+b.dataset.preset];
      Object.assign(d, { from: a, to: z, picking: false, month: z.slice(0, 7) }); redraw();
    }));
    body.querySelectorAll('[data-month]').forEach((b) => b.addEventListener('click', () => {
      haptic(); const [y, m] = d.month.split('-').map(Number), x = new Date(Date.UTC(y, m - 1 + Number(b.dataset.month), 1));
      d.month = `${x.getUTCFullYear()}-${String(x.getUTCMonth() + 1).padStart(2, '0')}`; redraw();
    }));
    body.querySelectorAll('[data-day]').forEach((b) => b.addEventListener('click', () => {
      haptic(); const s = b.dataset.day;
      if (d.mode === 'day') { d.from = s; d.to = s; } else if (!d.picking) { d.from = s; d.to = s; d.picking = true; } else {
        if (s < d.from) { d.to = d.from; d.from = s; } else d.to = s;
        d.picking = false;
      }
      redraw();
    }));
    body.querySelector('[data-apply]').addEventListener('click', () => { haptic(); apply(chosen(), close, body); });
  });
}
