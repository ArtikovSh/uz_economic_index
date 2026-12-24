// The admin's Excel file of a period: a browser saves it, in Telegram the bot sends it to the chat.
import { api, errorText, esc, haptic, icon, inTelegram, lang, openSheet, saveFile, t, toast } from './lib.js';
import { dayFull, monthName, num, periodLabel, range } from './fmt.js';
import { addDays, buildModel, dayCount, periodOf } from './stats.js';
import { openDates } from './views/dates.js';

const BASE_DAYS = 92;                                // the longest period with the full base in the file (api/_excel.py)

const years = (a, b) => (a === b ? dayFull(a) : a.slice(0, 4) === b.slice(0, 4) ? `${range(a, b)} ${b.slice(0, 4)}` : `${dayFull(a)} – ${dayFull(b)}`);

export function openExcel(stats) {
  const model = buildModel(stats), { first, last } = model;
  if (!last) return toast(t('ov.empty'));
  const from = (day) => (day < first ? first : day);
  const month = periodOf(last, 'oy'), before = periodOf(addDays(month.start, -1), 'oy');
  const year = periodOf(last, 'yil');
  const presets = () => [
    [t('excel.all'), first, last],
    ...(first < year.start ? [[periodLabel(year), year.start, last]] : []),
    ...(before.end >= first ? [[monthName(+before.start.slice(5, 7) - 1), from(before.start), before.end]] : []),
    [monthName(+month.start.slice(5, 7) - 1), from(month.start), last],
    [t('ps.last30'), from(addDays(last, -29)), last],
  ];
  const sum = (c, key) => num(model.days.reduce((n, x) => (x.d >= c.from && x.d <= c.to ? n + x[key] : n), 0));
  const label = inTelegram ? `${icon('send', 18)}${esc(t('excel.send'))}` : `${icon('download', 18, 2)}${esc(t('excel.get'))}`;

  return openDates((title, html, mount) => openSheet(document.body, title, html, mount), model, 'Excel', { mode: 'range', from: first, to: last }, {
    presets, single: false,
    foot: (c) => `
      <dl class="kv"><div><dt>${esc(t('excel.period'))}</dt><dd>${esc(years(c.from, c.to))}</dd></div>
        <div><dt>${esc(t('excel.posts'))}</dt><dd>${esc(sum(c, 'econ'))}</dd></div>
        <div><dt>${esc(t('excel.base'))}</dt><dd${dayCount(c.from, c.to) > BASE_DAYS ? ` class="off">${esc(t('excel.baseMax'))}` : `>${esc(sum(c, 'posts'))}`}</dd></div></dl>
      <button class="btn primary" data-apply>${label}</button>`,
    async apply(c, close, body) {
      const button = body.querySelector('[data-apply]');
      body.querySelector('.form-error')?.remove();
      button.innerHTML = `<span class="spinner sm"></span>${esc(t('excel.making'))}`;
      body.inert = true;                             // nothing else to press until the answer; the sheet may be closed
      let r = null;
      try { r = await api('excel', { from: c.from, to: c.to, lang: lang() }); } catch (e) { r = null; }
      body.inert = false;
      button.innerHTML = label;
      if (!r || !r.ok) {
        haptic('error');
        if (!body.isConnected) return toast(errorText(r), 5000);
        return button.insertAdjacentHTML('beforebegin', `<p class="form-error" role="alert">${esc(errorText(r))}</p>`);
      }
      if (r.file) saveFile(r.file, r.name);
      haptic('success');
      if (body.isConnected) close();
      return toast(t(r.file ? 'excel.saved' : 'excel.sent'), 3500);
    },
  });
}
