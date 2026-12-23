// Shared helpers: Telegram bridge, escaping, icons, translations, API calls.
export const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
/** Opened inside Telegram, whose signed initData says who this is. In a plain browser a session cookie does. */
export const inTelegram = !!(tg && tg.initData);

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ---------------------------------------------------------------- icons ----
const PATHS = {
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5.5 6.5-5.5s5.5 2 6.5 5.5"/><path d="M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.8c1.8.7 3 2.4 3.5 5.2"/>',
  lock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M3 3l18 18"/><path d="M10.6 5.6A9.7 9.7 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-3.2 3.9M6.3 6.9A17 17 0 0 0 2.5 12S6 18.5 12 18.5c1.6 0 3-.4 4.3-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
  arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  back: '<path d="m15 5-7 7 7 7"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  send: '<path d="M21 3 10.5 13.5"/><path d="M21 3 14.5 21l-4-7.5L3 9.5 21 3Z"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3M14 9l2 2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  link: '<path d="M10 13.5a4.5 4.5 0 0 0 6.6.4l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.5 1.5"/><path d="M14 10.5a4.5 4.5 0 0 0-6.6-.4l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.5-1.5"/>',
  copy: '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2"/><path d="M15.5 8.5V5.5a1.5 1.5 0 0 0-1.5-1.5H5.5A1.5 1.5 0 0 0 4 5.5V14a1.5 1.5 0 0 0 1.5 1.5h3"/>',
  shield: '<path d="M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6l-7-3Z"/>',
  more: '<circle cx="5" cy="12" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><circle cx="19" cy="12" r="1.4" fill="currentColor"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.3V12l3.2 2"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  ban: '<circle cx="12" cy="12" r="8.5"/><path d="m6 6 12 12"/>',
  unlock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 7.7-1.5"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 8l-4 4 4 4M6 12h10"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.4"/>',
  alert: '<path d="M12 4 2.5 20h19L12 4Z"/><path d="M12 10v4.5M12 17.4v.3"/>',
  settings: '<path d="m9 3-.6 2.2-2 .9L4.3 5.5 2 9.5l1.5 1.6v1.8L2 14.5l2.3 4 2.1-.6 2 .9L9 21h6l.6-2.2 2-.9 2.1.6 2.3-4-1.5-1.6v-1.8L22 9.5l-2.3-4-2.1.6-2-.9L15 3Z"/><circle cx="12" cy="12" r="3"/>',
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h5v-6h4v6h5V9.5"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/>',
  news: '<path d="M4 5h12v14H6a2 2 0 0 1-2-2V5Z"/><path d="M16 9h4v8a2 2 0 0 1-2 2h-2"/><path d="M7 9h6M7 13h6M7 16h4"/>',
  up: '<path d="M7 17 17 7M9 7h8v8"/>',
  down: '<path d="M7 7l10 10M17 9v8H9"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3Z"/>',
  sort: '<path d="M7 4v16M3.5 16.5 7 20l3.5-3.5"/><path d="M17 20V4M13.5 7.5 17 4l3.5 3.5"/>',
  sliders: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  chevronRight: '<path d="m9 5 7 7-7 7"/>',
  target: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="0.8"/>',
  pulse: '<path d="M3 12h4l2.5-6 5 12 2.5-6H21"/>',
  trendUp: '<path d="M3 17 9.5 10.5l4 4L21 7"/><path d="M15 7h6v6"/>',
  trendDown: '<path d="M3 7l6.5 6.5 4-4L21 17"/><path d="M15 17h6v-6"/>',
  minus: '<path d="M5 12h14"/>',
  pause: '<path d="M9 5v14M15 5v14"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16v4Z"/><path d="m13.5 6.5 4 4"/>',
  trash: '<path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13M10 11v6M14 11v6"/>',
  play: '<path d="M7 5l12 7-12 7V5Z"/>',
  book: '<path d="M5 4h13v14H7a2 2 0 0 0-2 2V4Z"/><path d="M5 20a2 2 0 0 1 2-2h11v3H7a2 2 0 0 1-2-1Z"/>',
};
export const icon = (name, size = 20, width = 1.8) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[name] || ''}</svg>`;
export const logo = (size = 36) =>
  `<svg class="logo" width="${size}" height="${size}" viewBox="0 0 36 36" aria-hidden="true"><rect width="36" height="36" rx="10"/><path d="M8 23l6-6 5 4 9-10"/><circle cx="28" cy="11" r="2.6"/></svg>`;

// --------------------------------------------------------- translations ----
const D = {
  uz: {
    auth: {
      tag: 'O‘zbekiston iqtisodiy yangiliklar indeksi', login: 'Login', loginPh: 'Masalan, analyst.07',
      password: 'Parol', passwordPh: 'Parolni kiriting', showPw: 'Parolni ko‘rsatish', hidePw: 'Parolni yashirish',
      signIn: 'Kirish',
      ask: 'Ruxsat so‘rash', askText: 'Login va parol kerak emas: administrator tasdiqlasa, ilova o‘zi ochiladi.', askBtn: 'So‘rov yuborish',
      closed: 'Avvalgi so‘rovingiz yopilgan. Kerak bo‘lsa, qayta yuboring.',
      waitTitle: 'So‘rovingiz ko‘rib chiqilmoqda', waitText: 'Administrator ruxsat berishi bilan ilova o‘zi ochiladi. Botga ham xabar keladi.',
      question: 'Savolingiz bormi? ', contactLink: 'Administratorga', contactTail: ' murojaat qiling.',
      havePw: 'Login va parolingiz bormi? ', pwLink: 'Shular bilan kiring', pwTitle: 'Login va parol bilan kirish',
    },
    web: {
      title: 'Telegram orqali kirish', note: 'Login va parol kerak emas.',
      scan: 'Telefoningiz kamerasini QR kodga tuting.', tap: 'Quyidagi tugma bilan Telegram’ni oching.',
      start: 'Telegram’da pastdagi START (Boshlash) tugmasini bosing.', pick: 'Bot so‘raganda shu raqamni bosing:',
      here: 'Shu kompyuterdagi Telegram’da ochish', open: 'Telegram’ni ochish',
      opened: 'Telegram’da ochildi. Botda shu raqamni bosing:',
      expired: 'Kod eskirdi', expiredText: 'Kod 3 daqiqa ishlaydi. Yangisini oling.',
      denied: 'Kirish bekor qilindi', deniedText: 'Botda boshqa raqam yoki «Bu men emasman» bosildi.', again: 'Yangi kod olish',
      foot: 'Ruxsatingiz bo‘lmasa, uni botning o‘zida so‘rash mumkin.',
    },
    err: {
      invalid: 'Login yoki parol noto‘g‘ri.', locked: 'Urinishlar ko‘p bo‘ldi. 15 daqiqadan so‘ng qayta urinib ko‘ring.',
      blocked: 'Hisob bloklangan.', expired: 'Kirish muddati tugagan.',
      other_account: 'Bu login boshqa Telegram hisobiga bog‘langan.', fill: 'Login va parolni kiriting.',
      network: 'Tarmoq xatosi. Qayta urinib ko‘ring.', server: 'Server xatosi. Birozdan so‘ng urinib ko‘ring.',
      name: 'Ism va familiyani kiriting.', too_many: 'So‘rovingiz allaqachon yuborilgan. Administrator javobini kuting.',
      forbidden: 'Bu amal uchun ruxsat yo‘q.',
      bad_handle: 'Kanal manzili noto‘g‘ri.', exists: 'Bu kanal ro‘yxatda bor.',
      not_channel: 'Bunday ochiq Telegram kanal topilmadi.',
      tg_unavailable: 'Telegram bilan bog‘lanib bo‘lmadi. Keyinroq urinib ko‘ring.',
      last_channel: 'Kamida bitta kanal faol qolishi kerak.', no_access: 'Bu hisob endi ochiq emas. Ruxsat so‘rang.',
      web_busy: 'Juda ko‘p urinish bo‘ldi. 10 daqiqadan so‘ng qayta urinib ko‘ring.',
      login_taken: 'Bu login band.', bad_login: 'Login talablarga mos emas.', weak_password: 'Parol talablarga mos emas.',
      no_request: 'Murojaat allaqachon ko‘rib chiqilgan.', self: 'O‘z hisobingizni o‘chira olmaysiz.', self_role: 'O‘z rolingizni o‘zgartira olmaysiz.',
      self_link: 'O‘z hisobingizga havola yarata olmaysiz.', not_found: 'Topilmadi. Ro‘yxat yangilandi.',
    },
    contact: {
      title: 'Administratorga murojaat', fullName: 'Ism va familiya', fullNamePh: 'Ism Familiya',
      org: 'Tashkilot va lavozim', orgPh: 'Bo‘lim, lavozim', reason: 'Murojaat sababi',
      reasons: { access: 'Kirish olish', reset: 'Parolni tiklash', other: 'Boshqa' },
      message: 'Xabar', messagePh: 'Ixtiyoriy', telegram: 'Telegram hisobi', auto: 'avtomatik', send: 'Yuborish',
      pending: 'Avvalgi so‘rovingiz ko‘rib chiqilmoqda.',
    },
    sent: { title: 'So‘rov yuborildi', text: 'Administrator javobini shu bot orqali olasiz.' },
    denied: { blocked: 'Hisob bloklangan', expired: 'Kirish muddati tugagan', other: 'Boshqa hisob bilan kirish',
      web: 'Administratorga bot orqali murojaat qiling.' },
    outside: { text: 'Ilovani Telegram ichida oching.' },
    retry: 'Qayta urinish', back: 'Orqaga', close: 'Yopish', cancel: 'Bekor qilish',
    admin: {
      title: 'Admin paneli',
      tabUsers: 'Foydalanuvchilar', tabChannels: 'Kanallar', chanAdd: 'Kanal qo‘shish',
      chanSub: 'Keyingi kunlik yig‘imdan boshlab indeksga kiradi', chanPh: '@kanal yoki t.me/kanal',
      chanAddBtn: 'Qo‘shish', chanAdded: 'Kanal qo‘shildi', chanActive: 'Faol', chanPaused: 'To‘xtatilgan',
      chanSince: '{d} dan', pause: 'To‘xtatish', resume: 'Qayta yoqish',
      pauseNote: 'Keyingi kunlik yig‘imdan boshlab kanal indeksga kirmaydi. Yakunlangan kunlar o‘zgarmaydi.',
      stats: { active: 'Faol', pending: 'Kutilmoqda', expired: 'Muddati tugagan', blocked: 'Bloklangan' },
      reject: 'Rad etish', approve: 'Ruxsat berish', approveNote: 'Foydalanuvchi darhol kiradi, unga bot xabar beradi. Login va parol kerak emas.',
      granted: 'Ruxsat berildi, bot xabar yubordi', grantedQuiet: 'Ruxsat berildi, ammo bot xabar yubora olmadi. O‘zingiz ayting.',
      how: 'Kirish usuli', byLink: 'Havola', byPw: 'Login va parol', nameLabel: 'Ism va familiya', namePh: 'Ixtiyoriy',
      linkNote: 'Havolani odamga yuborasiz. U Telegram’da ochishi bilan kiradi, login va parol kerak emas.',
      linkBtn: 'Havola yaratish', linkReady: 'Havola tayyor', copyLink: 'Havolani nusxalash', share: 'Telegram’da yuborish',
      shareText: 'Sentiment Monitor’ga kirish havolangiz',
      linkOnce: 'Bir marta ishlaydi, {d} gacha amal qiladi. Birinchi ochgan odam kiradi va bot sizga kim kirganini yozadi.',
      relink: 'Yangi kirish havolasi', relinkNote: 'Telegram hisobi almashganda yoki havola yo‘qolganda kerak. Hozirgi Telegram hisobi uziladi, eski havola va parol ishlamaydi.',
      linkUntil: 'Havola {d} gacha', linkOver: 'Havola eskirgan',
      role: 'Rol',
      term: 'Amal qilish muddati', terms: { 30: '30 kun', 90: '90 kun', 0: 'Muddatsiz' },
      ready: 'Kirish ma’lumoti tayyor',
      newPassword: 'Yangi parol', copyLogin: 'Loginni nusxalash', copyPassword: 'Parolni nusxalash', copied: 'Nusxalandi',
      once: 'Parol faqat hozir ko‘rsatiladi. Birinchi kirishda login Telegram hisobiga bog‘lanadi.',
      resetNote: 'Eski parol endi ishlamaydi; foydalanuvchi qaytadan kiradi.',
      list: 'Ro‘yxat', empty: 'Hali foydalanuvchi yo‘q.', notSignedIn: 'Hali kirilmagan',
      until: '{d} gacha', noExpiry: 'muddatsiz',
      extend: 'Muddatni uzaytirish', changeRole: 'Rolni o‘zgartirish', roleNote: 'Foydalanuvchi qaytadan kirmaydi, faqat ko‘radigan bo‘limlari o‘zgaradi.', block: 'Bloklash', unblock: 'Blokdan chiqarish',
      done: 'Saqlandi', rejectNote: 'Foydalanuvchiga rad javobi bot orqali yuboriladi.',
      markDone: 'Bajarildi deb yopish', markDoneNote: 'Foydalanuvchiga xabar yuborilmaydi.',
      tabRequests: 'Murojaatlar', newUser: 'Yangi foydalanuvchi', createBtn: 'Yaratish', auto: 'Avtomatik', manual: 'Qo‘lda',
      pwAuto: '12 belgili tasodifiy parol', loginPh: 'masalan, a.karimov', pwPh: 'Parolni kiriting',
      loginFree: 'Login bo‘sh', loginTaken: 'Bu login band', checking: 'Tekshirilmoqda…',
      loginBad: '3–32 belgi: kichik lotin harflari, raqamlar va . _ -; harf bilan boshlanadi',
      rules: { length: '8–64 belgi', mix: 'Harf va raqam bor', space: 'Bo‘sh joy yo‘q', login: 'Loginni o‘z ichiga olmaydi' },
      pwValid: 'Parol yaroqli', pwInvalid: 'Parol yaroqsiz', confirm: 'Tasdiqlash', doneBtn: 'Tayyor',
      changePw: 'Parolni o‘zgartirish', newUntil: 'Yangi muddat: {d} gacha', newForever: 'Yangi muddat: muddatsiz',
      nowUntil: 'Hozir: {d} gacha', nowForever: 'Hozir: muddatsiz',
      blockNote: 'Foydalanuvchi bot va dashboardga kira olmaydi. Keyin blokdan chiqarish mumkin.',
      unblockNote: 'Foydalanuvchi yana kira oladi.',
      f: { name: 'Ism', org: 'Tashkilot', valid: 'Amal qiladi', seen: 'Oxirgi faollik', created: 'Yaratilgan' },
      requestsEmpty: 'Yangi murojaat yo‘q', handled: 'Ko‘rib chiqilganlar', statusDone: 'Bajarildi', statusRejected: 'Rad etildi',
      write: 'Telegram’da yozish', openAccount: 'Hisobni ochish',
      remove: 'O‘chirish', removeUser: 'Foydalanuvchini o‘chirish',
      removeUserNote: 'Hisob butunlay o‘chiriladi, foydalanuvchi kira olmaydi. Bu amalni qaytarib bo‘lmaydi.',
      removeChannel: 'Kanalni o‘chirish', removeChannelNote: 'Kanal ro‘yxatdan o‘chiriladi va boshqa yig‘ilmaydi. Yig‘ilgan xabarlari arxivda qoladi.',
      removed: 'O‘chirildi', rename: 'Nomini o‘zgartirish', renameNote: 'Ilovada ko‘rinadigan qisqa nom. Bo‘sh qoldirsangiz, Telegram’dagi nomdan avtomatik olinadi.', save: 'Saqlash',
    },
    roles: { analyst: 'Analitik', economist: 'Iqtisodchi', admin: 'Admin', leader: 'Rahbariyat' },
    time: { today: 'bugun, {hm}', yesterday: 'kecha, {hm}' },
    dash: { title: 'Sentiment Monitor', users: 'Admin paneli', account: 'Hisob', logout: 'Hisobdan chiqish', view: 'Ko‘rinish' },
    tabs: { home: 'Asosiy', topics: 'Mavzular', posts: 'Xabarlar', method: 'Metodika' },
    period: { kun: 'Kun', hafta: 'Hafta', oy: 'Oy', chorak: 'Chorak', yil: 'Yil', open: 'Yakunlanmagan',
      prev: 'Oldingi davr', next: 'Keyingi davr', pick: 'Davrni tanlash' },
    ov: {
      eai: 'E’tibor · EAI', eaiHint: 'iqtisodiy xabarlar ulushi', esi: 'Kayfiyat · ESI', esiHint: 'ijobiy − salbiy, 0 = neytral',
      pp: 'f.b.', noPrev: 'Oldingi davr kuzatilmagan', dynamics: 'Dinamika',
      by: { oy: 'Kunlar bo‘yicha', chorak: 'Haftalar bo‘yicha', yil: 'Oylar bo‘yicha' },
      lastN: { kun: 'So‘nggi {n} kun', hafta: 'So‘nggi {n} hafta', oy: 'So‘nggi {n} oy', chorak: 'So‘nggi {n} chorak', yil: 'So‘nggi {n} yil' },
      legEai: 'E’tibor, %', legEsi: 'Kayfiyat', legGap: 'Ma’lumot yo‘q', chartEai: 'E’tibor indeksi', chartEsi: 'Kayfiyat indeksi',
      tone: 'Ohang taqsimoti', econN: '{n} iqtisodiy xabar', pos: 'Ijobiy', neu: 'Neytral', neg: 'Salbiy',
      coverage: 'Qamrov', posts: 'Xabarlar', ads: 'Reklama chiqarildi', channels: '{a}/{b} kanal', days: '{a}/{b} kun', daysOpen: '{a} kun',
      top: 'Asosiy mavzular', all: 'Barchasi', empty: 'Hozircha ma’lumot yo‘q',
    },
    tp: {
      sub: '{period} · {n} iqtisodiy xabar', byTone: 'Mavzular bo‘yicha kayfiyat', head: 'Mavzu · ijobiy | neytral | salbiy',
      how: 'ESI qanday shakllandi', total: 'Jami = ESI',
      howText: 'Mavzu ulushi = (ijobiy − salbiy) ÷ {n} iqtisodiy xabar × 100. Barcha ulushlar yig‘indisi ESI ga teng.',
    },
    ps: {
      count: '{n} ta iqtisodiy xabar', sort: 'Saralash', filters: 'Filtrlar', topic: 'Mavzu', tone: 'Ohang', channel: 'Kanal',
      all: 'Hammasi', clear: 'Tozalash', show: 'Ko‘rsatish ({n})', source: 'Manba', more: 'Yana yuklash', views: 'Ko‘rishlar',
      empty: 'Tanlangan davr va filtr bo‘yicha xabar yo‘q.', remove: '{x} filtrini olib tashlash',
      sortNew: 'Avval yangilari', sortNewSub: 'Sana bo‘yicha: yangi → eski', sortOld: 'Avval eskilari',
      sortOldSub: 'Sana bo‘yicha: eski → yangi', sortViews: 'Ko‘p ko‘rilganlar', sortViewsSub: 'Ko‘rishlar soni bo‘yicha',
      date: 'Sana', range: 'Oraliq', day: 'Bir kun', last7: 'So‘nggi 7 kun', last30: 'So‘nggi 30 kun',
      grey: 'Kulrang', greyTail: ' kunlarda ma’lumot yo‘q', apply: 'Qo‘llash', nDays: '{n} kun',
      prevMonth: 'Oldingi oy', nextMonth: 'Keyingi oy',
      allChannels: 'Barcha kanallar', nChannels: '{n} ta kanal', ofN: '{n} tadan', channels: 'Kanallar',
      searchChannel: 'Kanal qidirish', byPosts: 'Xabarlar soni bo‘yicha', moreChannels: 'Yana {n} ta kanal', choose: 'Tanlash ({n})',
    },
    md: {
      sub: 'Indekslar qanday hisoblanadi', eai: 'E’tibor indeksi · EAI', eaiF: 'EAI = 100 × iqtisodiy ÷ reklama emas',
      eaiText: 'Reklama bo‘lmagan xabarlarning necha foizi O‘zbekiston iqtisodiyotiga oid. Shkala 0–100%.',
      esi: 'Kayfiyat indeksi · ESI', esiF: 'ESI = 100 × (ijobiy − salbiy) ÷ iqtisodiy',
      esiText: 'Iqtisodiy xabarlardagi yaxshi va yomon yangiliklar balansi. Shkala −100 dan +100 gacha, 0 — neytral.',
    },
    topics: {
      prices_inflation: 'Narx va inflatsiya', currency_fx: 'Valyuta kursi', fiscal: 'Byudjet va soliq', trade: 'Tashqi savdo',
      macro: 'Makroiqtisodiyot', central_bank: 'Markaziy bank', banking_finance: 'Bank va moliya',
      labour_income: 'Mehnat va daromad', energy_utility: 'Energetika', business: 'Biznes', transport: 'Transport', construction_realty: 'Qurilish',
    },
    langTitle: 'Til',
  },
  ru: {
    auth: {
      tag: 'Индекс экономических новостей Узбекистана', login: 'Логин', loginPh: 'Например, analyst.07',
      password: 'Пароль', passwordPh: 'Введите пароль', showPw: 'Показать пароль', hidePw: 'Скрыть пароль',
      signIn: 'Войти',
      ask: 'Запросить доступ', askText: 'Логин и пароль не нужны: когда администратор подтвердит, приложение откроется само.', askBtn: 'Отправить запрос',
      closed: 'Ваш предыдущий запрос закрыт. При необходимости отправьте новый.',
      waitTitle: 'Запрос на рассмотрении', waitText: 'Как только администратор даст доступ, приложение откроется само. Сообщение придёт и в бот.',
      question: 'Есть вопрос? Обратитесь к ', contactLink: 'администратору', contactTail: '.',
      havePw: 'Есть логин и пароль? ', pwLink: 'Войти с ними', pwTitle: 'Вход с логином и паролем',
    },
    web: {
      title: 'Вход через Telegram', note: 'Логин и пароль не нужны.',
      scan: 'Наведите камеру телефона на QR-код.', tap: 'Откройте Telegram кнопкой ниже.',
      start: 'В Telegram нажмите кнопку внизу: «Старт» или «Запустить».', pick: 'Когда бот спросит, нажмите это число:',
      here: 'Открыть в Telegram на этом компьютере', open: 'Открыть Telegram',
      opened: 'Открыто в Telegram. Нажмите это число в боте:',
      expired: 'Код устарел', expiredText: 'Код действует 3 минуты. Получите новый.',
      denied: 'Вход отменён', deniedText: 'В боте нажали другое число или «Это не я».', again: 'Получить новый код',
      foot: 'Если доступа ещё нет, его можно запросить в самом боте.',
    },
    err: {
      invalid: 'Неверный логин или пароль.', locked: 'Слишком много попыток. Повторите через 15 минут.',
      blocked: 'Аккаунт заблокирован.', expired: 'Срок доступа истёк.',
      other_account: 'Этот логин привязан к другому аккаунту Telegram.', fill: 'Введите логин и пароль.',
      network: 'Ошибка сети. Повторите попытку.', server: 'Ошибка сервера. Повторите позже.',
      name: 'Укажите имя и фамилию.', too_many: 'Запрос уже отправлен. Дождитесь ответа администратора.',
      forbidden: 'Нет прав на это действие.',
      bad_handle: 'Неверный адрес канала.', exists: 'Этот канал уже в списке.',
      not_channel: 'Такой открытый канал Telegram не найден.',
      tg_unavailable: 'Не удалось связаться с Telegram. Попробуйте позже.',
      last_channel: 'Хотя бы один канал должен остаться активным.', no_access: 'Этот аккаунт больше не открыт. Запросите доступ.',
      web_busy: 'Слишком много попыток. Повторите через 10 минут.',
      login_taken: 'Этот логин занят.', bad_login: 'Логин не соответствует требованиям.', weak_password: 'Пароль не соответствует требованиям.',
      no_request: 'Обращение уже рассмотрено.', self: 'Нельзя удалить свой аккаунт.', self_role: 'Нельзя изменить свою роль.',
      self_link: 'Нельзя создать ссылку для своего аккаунта.', not_found: 'Не найдено. Список обновлён.',
    },
    contact: {
      title: 'Обращение к администратору', fullName: 'Имя и фамилия', fullNamePh: 'Имя Фамилия',
      org: 'Организация и должность', orgPh: 'Отдел, должность', reason: 'Причина обращения',
      reasons: { access: 'Получить доступ', reset: 'Сбросить пароль', other: 'Другое' },
      message: 'Сообщение', messagePh: 'Необязательно', telegram: 'Аккаунт Telegram', auto: 'автоматически', send: 'Отправить',
      pending: 'Ваш предыдущий запрос рассматривается.',
    },
    sent: { title: 'Запрос отправлен', text: 'Ответ администратора придёт в этом боте.' },
    denied: { blocked: 'Аккаунт заблокирован', expired: 'Срок доступа истёк', other: 'Войти с другим аккаунтом',
      web: 'Напишите администратору через бот.' },
    outside: { text: 'Откройте приложение в Telegram.' },
    retry: 'Повторить', back: 'Назад', close: 'Закрыть', cancel: 'Отмена',
    admin: {
      title: 'Админ-панель',
      tabUsers: 'Пользователи', tabChannels: 'Каналы', chanAdd: 'Добавить канал',
      chanSub: 'Войдёт в индекс со следующего ежедневного сбора', chanPh: '@канал или t.me/канал',
      chanAddBtn: 'Добавить', chanAdded: 'Канал добавлен', chanActive: 'Активен', chanPaused: 'Приостановлен',
      chanSince: 'с {d}', pause: 'Приостановить', resume: 'Возобновить',
      pauseNote: 'Со следующего ежедневного сбора канал не входит в индекс. Завершённые дни не меняются.',
      stats: { active: 'Активные', pending: 'Ожидают', expired: 'Срок истёк', blocked: 'Заблокированы' },
      reject: 'Отклонить', approve: 'Открыть доступ', approveNote: 'Пользователь войдёт сразу, бот ему напишет. Логин и пароль не нужны.',
      granted: 'Доступ открыт, бот сообщил об этом', grantedQuiet: 'Доступ открыт, но бот не смог написать. Сообщите сами.',
      how: 'Способ входа', byLink: 'Ссылка', byPw: 'Логин и пароль', nameLabel: 'Имя и фамилия', namePh: 'Необязательно',
      linkNote: 'Отправьте ссылку человеку. Он войдёт, как только откроет её в Telegram, без логина и пароля.',
      linkBtn: 'Создать ссылку', linkReady: 'Ссылка готова', copyLink: 'Копировать ссылку', share: 'Отправить в Telegram',
      shareText: 'Ваша ссылка для входа в Sentiment Monitor',
      linkOnce: 'Работает один раз, до {d}. Войдёт первый, кто её откроет, и бот напишет вам, кто это был.',
      relink: 'Новая ссылка для входа', relinkNote: 'Нужна, если сменился аккаунт Telegram или ссылка потеряна. Текущий аккаунт Telegram будет отвязан, старая ссылка и пароль перестанут работать.',
      linkUntil: 'Ссылка до {d}', linkOver: 'Ссылка устарела',
      role: 'Роль',
      term: 'Срок действия', terms: { 30: '30 дней', 90: '90 дней', 0: 'Бессрочно' },
      ready: 'Данные для входа готовы',
      newPassword: 'Новый пароль', copyLogin: 'Копировать логин', copyPassword: 'Копировать пароль', copied: 'Скопировано',
      once: 'Пароль показывается только сейчас. При первом входе логин привяжется к аккаунту Telegram.',
      resetNote: 'Старый пароль больше не работает; пользователь войдёт заново.',
      list: 'Список', empty: 'Пользователей пока нет.', notSignedIn: 'Ещё не входил',
      until: 'до {d}', noExpiry: 'бессрочно',
      extend: 'Продлить срок', changeRole: 'Изменить роль', roleNote: 'Заново входить не нужно, меняются только доступные разделы.', block: 'Заблокировать', unblock: 'Разблокировать',
      done: 'Сохранено', rejectNote: 'Пользователь получит отказ через бот.',
      markDone: 'Закрыть как выполненный', markDoneNote: 'Пользователь не получит сообщения.',
      tabRequests: 'Обращения', newUser: 'Новый пользователь', createBtn: 'Создать', auto: 'Автоматически', manual: 'Вручную',
      pwAuto: 'Случайный пароль из 12 символов', loginPh: 'например, a.karimov', pwPh: 'Введите пароль',
      loginFree: 'Логин свободен', loginTaken: 'Этот логин занят', checking: 'Проверяем…',
      loginBad: '3–32 символа: строчная латиница, цифры и . _ -; начинается с буквы',
      rules: { length: '8–64 символа', mix: 'Есть буквы и цифры', space: 'Без пробелов', login: 'Не содержит логин' },
      pwValid: 'Пароль подходит', pwInvalid: 'Пароль не подходит', confirm: 'Подтвердить', doneBtn: 'Готово',
      changePw: 'Сменить пароль', newUntil: 'Новый срок: до {d}', newForever: 'Новый срок: бессрочно',
      nowUntil: 'Сейчас: до {d}', nowForever: 'Сейчас: бессрочно',
      blockNote: 'Пользователь не сможет войти в бот и дашборд. Блокировку можно снять позже.',
      unblockNote: 'Пользователь снова сможет войти.',
      f: { name: 'Имя', org: 'Организация', valid: 'Действует', seen: 'Активность', created: 'Создан' },
      requestsEmpty: 'Новых обращений нет', handled: 'Рассмотренные', statusDone: 'Выполнено', statusRejected: 'Отклонено',
      write: 'Написать в Telegram', openAccount: 'Открыть аккаунт',
      remove: 'Удалить', removeUser: 'Удалить пользователя',
      removeUserNote: 'Аккаунт будет удалён навсегда, пользователь не сможет войти. Действие необратимо.',
      removeChannel: 'Удалить канал', removeChannelNote: 'Канал исчезнет из списка и больше не будет собираться. Собранные новости останутся в архиве.',
      removed: 'Удалено', rename: 'Изменить название', renameNote: 'Короткое название в приложении. Если оставить пустым, оно берётся из названия в Telegram.', save: 'Сохранить',
    },
    roles: { analyst: 'Аналитик', economist: 'Экономист', admin: 'Админ', leader: 'Руководство' },
    time: { today: 'сегодня, {hm}', yesterday: 'вчера, {hm}' },
    dash: { title: 'Sentiment Monitor', users: 'Админ-панель', account: 'Аккаунт', logout: 'Выйти из аккаунта', view: 'Вид' },
    tabs: { home: 'Главная', topics: 'Темы', posts: 'Новости', method: 'Методика' },
    period: { kun: 'День', hafta: 'Неделя', oy: 'Месяц', chorak: 'Квартал', yil: 'Год', open: 'Не завершён',
      prev: 'Предыдущий период', next: 'Следующий период', pick: 'Выбрать период' },
    ov: {
      eai: 'Внимание · EAI', eaiHint: 'доля экономических новостей', esi: 'Настроение · ESI', esiHint: 'позитив − негатив, 0 = нейтрально',
      pp: 'п.п.', noPrev: 'Нет данных за прошлый период', dynamics: 'Динамика',
      by: { oy: 'По дням', chorak: 'По неделям', yil: 'По месяцам' },
      lastN: { kun: 'Последние {n} дн.', hafta: 'Последние {n} нед.', oy: 'Последние {n} мес.', chorak: 'Последние {n} кв.', yil: 'Последние {n} г.' },
      legEai: 'Внимание, %', legEsi: 'Настроение', legGap: 'Нет данных', chartEai: 'Индекс внимания', chartEsi: 'Индекс настроения',
      tone: 'Тональность', econN: 'экономических новостей: {n}', pos: 'Позитив', neu: 'Нейтрально', neg: 'Негатив',
      coverage: 'Охват', posts: 'Новости', ads: 'Реклама исключена', channels: '{a}/{b} каналов', days: '{a}/{b} дн.', daysOpen: '{a} дн.',
      top: 'Главные темы', all: 'Все', empty: 'Данных пока нет',
    },
    tp: {
      sub: '{period} · экономических новостей: {n}', byTone: 'Настроение по темам', head: 'Тема · позитив | нейтрально | негатив',
      how: 'Как сложился ESI', total: 'Итого = ESI',
      howText: 'Вклад темы = (позитив − негатив) ÷ {n} экономических новостей × 100. Сумма вкладов равна ESI.',
    },
    ps: {
      count: 'экономических новостей: {n}', sort: 'Сортировка', filters: 'Фильтры', topic: 'Тема', tone: 'Тональность', channel: 'Канал',
      all: 'Все', clear: 'Сбросить', show: 'Показать ({n})', source: 'Источник', more: 'Показать ещё', views: 'Просмотры',
      empty: 'За выбранный период и по фильтрам новостей нет.', remove: 'Убрать фильтр «{x}»',
      sortNew: 'Сначала новые', sortNewSub: 'По дате: новые → старые', sortOld: 'Сначала старые',
      sortOldSub: 'По дате: старые → новые', sortViews: 'Самые просматриваемые', sortViewsSub: 'По числу просмотров',
      date: 'Дата', range: 'Период', day: 'Один день', last7: 'Последние 7 дней', last30: 'Последние 30 дней',
      grey: 'Серые', greyTail: ' дни — без данных', apply: 'Применить', nDays: '{n} дн.',
      prevMonth: 'Предыдущий месяц', nextMonth: 'Следующий месяц',
      allChannels: 'Все каналы', nChannels: 'Каналов: {n}', ofN: 'из {n}', channels: 'Каналы',
      searchChannel: 'Поиск канала', byPosts: 'По числу новостей', moreChannels: 'Ещё каналов: {n}', choose: 'Выбрать ({n})',
    },
    md: {
      sub: 'Как рассчитываются индексы', eai: 'Индекс внимания · EAI', eaiF: 'EAI = 100 × экономические ÷ нерекламные',
      eaiText: 'Какой процент нерекламных новостей посвящён экономике Узбекистана. Шкала 0–100%.',
      esi: 'Индекс настроения · ESI', esiF: 'ESI = 100 × (позитив − негатив) ÷ экономические',
      esiText: 'Баланс хороших и плохих новостей среди экономических. Шкала от −100 до +100, 0 — нейтрально.',
    },
    topics: {
      prices_inflation: 'Цены и инфляция', currency_fx: 'Валютный курс', fiscal: 'Бюджет и налоги', trade: 'Внешняя торговля',
      macro: 'Макроэкономика', central_bank: 'Центральный банк', banking_finance: 'Банки и финансы',
      labour_income: 'Труд и доходы', energy_utility: 'Энергетика', business: 'Бизнес', transport: 'Транспорт', construction_realty: 'Строительство',
    },
    langTitle: 'Язык',
  },
  en: {
    auth: {
      tag: 'Uzbekistan economic news index', login: 'Login', loginPh: 'e.g. analyst.07',
      password: 'Password', passwordPh: 'Enter your password', showPw: 'Show password', hidePw: 'Hide password',
      signIn: 'Sign in',
      ask: 'Ask for access', askText: 'No login or password needed: once the administrator approves, the app opens by itself.', askBtn: 'Send the request',
      closed: 'Your previous request was closed. Send a new one if you still need access.',
      waitTitle: 'Your request is being reviewed', waitText: 'As soon as the administrator gives you access, the app opens by itself. A message will arrive in the bot too.',
      question: 'Have a question? Contact the ', contactLink: 'administrator', contactTail: '.',
      havePw: 'Have a login and password? ', pwLink: 'Sign in with them', pwTitle: 'Sign in with a login and password',
    },
    web: {
      title: 'Sign in with Telegram', note: 'No login or password needed.',
      scan: 'Point your phone camera at the QR code.', tap: 'Open Telegram with the button below.',
      start: 'In Telegram, tap START at the bottom.', pick: 'When the bot asks, tap this number:',
      here: 'Open in Telegram on this computer', open: 'Open Telegram',
      opened: 'Opened in Telegram. Tap this number in the bot:',
      expired: 'The code is too old', expiredText: 'A code works for 3 minutes. Get a new one.',
      denied: 'Sign-in cancelled', deniedText: 'Another number or “This isn’t me” was tapped in the bot.', again: 'Get a new code',
      foot: 'No access yet? You can ask for it in the bot itself.',
    },
    err: {
      invalid: 'Wrong login or password.', locked: 'Too many attempts. Try again in 15 minutes.',
      blocked: 'This account is blocked.', expired: 'Access has expired.',
      other_account: 'This login is linked to another Telegram account.', fill: 'Enter your login and password.',
      network: 'Network error. Please try again.', server: 'Server error. Please try again later.',
      name: 'Enter your full name.', too_many: 'Your request has already been sent. Please wait for the administrator.',
      forbidden: 'You are not allowed to do this.',
      bad_handle: 'Invalid channel address.', exists: 'This channel is already in the list.',
      not_channel: 'No such public Telegram channel.',
      tg_unavailable: 'Could not reach Telegram. Try again later.',
      last_channel: 'At least one channel must stay active.', no_access: 'This account is no longer open to you. Ask for access.',
      web_busy: 'Too many attempts. Try again in 10 minutes.',
      login_taken: 'This login is taken.', bad_login: 'The login does not meet the rules.', weak_password: 'The password does not meet the rules.',
      no_request: 'The request has already been handled.', self: 'You cannot delete your own account.', self_role: 'You cannot change your own role.',
      self_link: 'You cannot make a link for your own account.', not_found: 'Not found. The list was refreshed.',
    },
    contact: {
      title: 'Contact the administrator', fullName: 'Full name', fullNamePh: 'First Last',
      org: 'Organization and position', orgPh: 'Department, position', reason: 'Reason',
      reasons: { access: 'Get access', reset: 'Reset password', other: 'Other' },
      message: 'Message', messagePh: 'Optional', telegram: 'Telegram account', auto: 'automatic', send: 'Send',
      pending: 'Your previous request is being reviewed.',
    },
    sent: { title: 'Request sent', text: 'You will get the administrator’s reply in this bot.' },
    denied: { blocked: 'Account blocked', expired: 'Access expired', other: 'Sign in with another account',
      web: 'Write to the administrator through the bot.' },
    outside: { text: 'Open the app in Telegram.' },
    retry: 'Try again', back: 'Back', close: 'Close', cancel: 'Cancel',
    admin: {
      title: 'Admin panel',
      tabUsers: 'Users', tabChannels: 'Channels', chanAdd: 'Add a channel',
      chanSub: 'It joins the index from the next daily collection', chanPh: '@channel or t.me/channel',
      chanAddBtn: 'Add', chanAdded: 'Channel added', chanActive: 'Active', chanPaused: 'Paused',
      chanSince: 'since {d}', pause: 'Pause', resume: 'Resume',
      pauseNote: 'From the next daily collection the channel is left out of the index. Finished days do not change.',
      stats: { active: 'Active', pending: 'Pending', expired: 'Expired', blocked: 'Blocked' },
      reject: 'Reject', approve: 'Give access', approveNote: 'They are in at once and the bot tells them. No login or password needed.',
      granted: 'Access given, the bot has told them', grantedQuiet: 'Access given, but the bot could not write to them. Tell them yourself.',
      how: 'Way in', byLink: 'Link', byPw: 'Login and password', nameLabel: 'Full name', namePh: 'Optional',
      linkNote: 'Send the link to the person. They are in as soon as they open it in Telegram, without a login or password.',
      linkBtn: 'Create link', linkReady: 'The link is ready', copyLink: 'Copy link', share: 'Send in Telegram',
      shareText: 'Your link to Sentiment Monitor',
      linkOnce: 'Works once, until {d}. The first person to open it gets in, and the bot tells you who it was.',
      relink: 'New sign-in link', relinkNote: 'For a changed Telegram account or a lost link. The current Telegram account is signed out; the old link and password stop working.',
      linkUntil: 'Link until {d}', linkOver: 'Link too old',
      role: 'Role',
      term: 'Valid for', terms: { 30: '30 days', 90: '90 days', 0: 'No expiry' },
      ready: 'Credentials ready',
      newPassword: 'New password', copyLogin: 'Copy login', copyPassword: 'Copy password', copied: 'Copied',
      once: 'The password is shown only now. On first sign-in the login is linked to the Telegram account.',
      resetNote: 'The old password no longer works; the user signs in again.',
      list: 'List', empty: 'No users yet.', notSignedIn: 'Not signed in yet',
      until: 'until {d}', noExpiry: 'no expiry',
      extend: 'Extend access', changeRole: 'Change role', roleNote: 'They stay signed in; only the sections they see change.', block: 'Block', unblock: 'Unblock',
      done: 'Saved', rejectNote: 'The user will be told via the bot.',
      markDone: 'Mark as done', markDoneNote: 'The user is not notified.',
      tabRequests: 'Requests', newUser: 'New user', createBtn: 'Create', auto: 'Automatic', manual: 'Manual',
      pwAuto: 'Random 12-character password', loginPh: 'e.g. a.karimov', pwPh: 'Enter a password',
      loginFree: 'Login is available', loginTaken: 'This login is taken', checking: 'Checking…',
      loginBad: '3–32 characters: lowercase Latin letters, digits and . _ -; starts with a letter',
      rules: { length: '8–64 characters', mix: 'Letters and digits', space: 'No spaces', login: 'Does not contain the login' },
      pwValid: 'Password is valid', pwInvalid: 'Password is not valid', confirm: 'Confirm', doneBtn: 'Done',
      changePw: 'Change password', newUntil: 'New end date: {d}', newForever: 'New end date: none',
      nowUntil: 'Now: until {d}', nowForever: 'Now: no end date',
      blockNote: 'The user will not be able to use the bot and dashboard. You can unblock later.',
      unblockNote: 'The user will be able to sign in again.',
      f: { name: 'Name', org: 'Organisation', valid: 'Valid', seen: 'Last active', created: 'Created' },
      requestsEmpty: 'No new requests', handled: 'Handled', statusDone: 'Done', statusRejected: 'Declined',
      write: 'Message on Telegram', openAccount: 'Open account',
      remove: 'Delete', removeUser: 'Delete user',
      removeUserNote: 'The account is deleted for good; the user can no longer sign in. This cannot be undone.',
      removeChannel: 'Delete channel', removeChannelNote: 'The channel leaves the list and is no longer collected. Its collected posts stay in the archive.',
      removed: 'Deleted', rename: 'Rename', renameNote: 'The short name shown in the app. Leave it empty to take it from the Telegram title.', save: 'Save',
    },
    roles: { analyst: 'Analyst', economist: 'Economist', admin: 'Admin', leader: 'Leadership' },
    time: { today: 'today, {hm}', yesterday: 'yesterday, {hm}' },
    dash: { title: 'Sentiment Monitor', users: 'Admin panel', account: 'Account', logout: 'Sign out', view: 'View as' },
    tabs: { home: 'Overview', topics: 'Topics', posts: 'News', method: 'Method' },
    period: { kun: 'Day', hafta: 'Week', oy: 'Month', chorak: 'Quarter', yil: 'Year', open: 'In progress',
      prev: 'Previous period', next: 'Next period', pick: 'Choose period' },
    ov: {
      eai: 'Attention · EAI', eaiHint: 'share of economic news', esi: 'Sentiment · ESI', esiHint: 'positive − negative, 0 = neutral',
      pp: 'pp', noPrev: 'No data for the previous period', dynamics: 'Trend',
      by: { oy: 'By day', chorak: 'By week', yil: 'By month' },
      lastN: { kun: 'Last {n} days', hafta: 'Last {n} weeks', oy: 'Last {n} months', chorak: 'Last {n} quarters', yil: 'Last {n} years' },
      legEai: 'Attention, %', legEsi: 'Sentiment', legGap: 'No data', chartEai: 'Attention index', chartEsi: 'Sentiment index',
      tone: 'Tone', econN: '{n} economic news', pos: 'Positive', neu: 'Neutral', neg: 'Negative',
      coverage: 'Coverage', posts: 'Posts', ads: 'Ads excluded', channels: '{a}/{b} channels', days: '{a}/{b} days', daysOpen: '{a} days',
      top: 'Main topics', all: 'All', empty: 'No data yet',
    },
    tp: {
      sub: '{period} · {n} economic news', byTone: 'Sentiment by topic', head: 'Topic · positive | neutral | negative',
      how: 'How ESI is made up', total: 'Total = ESI',
      howText: 'Topic share = (positive − negative) ÷ {n} economic news × 100. The shares add up to ESI.',
    },
    ps: {
      count: '{n} economic news', sort: 'Sort', filters: 'Filters', topic: 'Topic', tone: 'Tone', channel: 'Channel',
      all: 'All', clear: 'Clear', show: 'Show ({n})', source: 'Source', more: 'Load more', views: 'Views',
      empty: 'No news for the selected period and filters.', remove: 'Remove the {x} filter',
      sortNew: 'Newest first', sortNewSub: 'By date: new → old', sortOld: 'Oldest first',
      sortOldSub: 'By date: old → new', sortViews: 'Most viewed', sortViewsSub: 'By number of views',
      date: 'Date', range: 'Range', day: 'Single day', last7: 'Last 7 days', last30: 'Last 30 days',
      grey: 'Grey', greyTail: ' days have no data', apply: 'Apply', nDays: '{n} days',
      prevMonth: 'Previous month', nextMonth: 'Next month',
      allChannels: 'All channels', nChannels: '{n} channels', ofN: 'of {n}', channels: 'Channels',
      searchChannel: 'Search channels', byPosts: 'By number of posts', moreChannels: '{n} more channels', choose: 'Choose ({n})',
    },
    md: {
      sub: 'How the indices are calculated', eai: 'Attention index · EAI', eaiF: 'EAI = 100 × economic ÷ non-ad',
      eaiText: 'The share of non-advertising news that is about Uzbekistan’s economy. Scale 0–100%.',
      esi: 'Sentiment index · ESI', esiF: 'ESI = 100 × (positive − negative) ÷ economic',
      esiText: 'The balance of good and bad economic news. Scale −100 to +100, 0 is neutral.',
    },
    topics: {
      prices_inflation: 'Prices & inflation', currency_fx: 'Exchange rate', fiscal: 'Budget & taxes', trade: 'Foreign trade',
      macro: 'Macroeconomy', central_bank: 'Central bank', banking_finance: 'Banking & finance',
      labour_income: 'Labour & income', energy_utility: 'Energy', business: 'Business', transport: 'Transport', construction_realty: 'Construction',
    },
    langTitle: 'Language',
  },
};
D.uz.leader = {
  "title": "Sentiment Monitor",
  "settings": "Sozlamalar",
  "navigation": "Bo‘limlar",
  "subtitle": "{n} ta kanal · kechagi kungacha",
  "mood": "Xabarlar kayfiyati",
  "hint": "Ko‘rsatkich ijobiy va salbiy xabarlar ulushlari o‘rtasidagi farqni bildiradi va −100 dan +100 gacha o‘zgaradi. Hisob tanlangan kanallar va mavzular bo‘yicha amalga oshiriladi.",
  "change": "O‘zgarish",
  "points": "{n} ball",
  "unchanged": "o‘zgarmadi",
  "noNews": "Xabar yo‘q",
  "economic": "{n} ta iqtisodiy xabar",
  "count": "{n} ta",
  "posts": "{n} ta xabar",
  "total": "Umumiy xabarlar",
  "days": "{n} kun",
  "countShare": "soni · ulushi",
  "empty": "Bu tanlov bo‘yicha xabar yo‘q.",
  "more": "Yana {n} ta xabar",
  "channelsTitle": "Qaysi kanallarni kuzatasiz?",
  "channelsNote": "Ko‘rsatkichlar tanlangan kanallar bo‘yicha hisoblanadi. Keyin Sozlamalarda o‘zgartirish mumkin.",
  "topicsTitle": "Qaysi mavzular siz uchun muhim?",
  "topicsNote": "Ko‘rsatkichlar tanlangan mavzular bo‘yicha hisoblanadi. Keyin Sozlamalarda o‘zgartirish mumkin.",
  "search": "Kanal nomi",
  "selected": "{a} / {b} tanlandi",
  "selectedTopics": "{n} ta tanlandi",
  "allSelected": "hammasi tanlangan",
  "selectAll": "Hammasini tanlash",
  "clearAll": "Hammasini olib tashlash",
  "continueLabel": "Davom etish · {n} ta kanal",
  "needChannel": "Kamida bitta kanal tanlang",
  "start": "Boshlash",
  "digest": "Ertalabki xabar",
  "digestNote": "Har kuni 09:00 da kechagi kun xulosasi botga keladi",
  "off": "O‘chirilgan",
  "replay": "Kayfiyat animatsiyasini qayta ko‘rsatish"
};
D.ru.leader = {
  "title": "Sentiment Monitor",
  "settings": "Настройки",
  "navigation": "Разделы",
  "subtitle": "{n} каналов · по вчерашний день",
  "mood": "Настроение новостей",
  "hint": "Показатель — разница между долями позитивных и негативных новостей, от −100 до +100. Рассчитывается по выбранным каналам и темам.",
  "change": "Изменение",
  "points": "{n} балл.",
  "unchanged": "без изменений",
  "noNews": "Нет новостей",
  "economic": "{n} экономических новостей",
  "count": "{n}",
  "posts": "{n} новостей",
  "total": "Всего новостей",
  "days": "{n} дн.",
  "countShare": "число · доля",
  "empty": "По этому выбору новостей нет.",
  "more": "Ещё {n} новостей",
  "channelsTitle": "Какие каналы вы отслеживаете?",
  "channelsNote": "Показатели рассчитываются по выбранным каналам. Выбор можно изменить в Настройках.",
  "topicsTitle": "Какие темы для вас важны?",
  "topicsNote": "Показатели рассчитываются по выбранным темам. Выбор можно изменить в Настройках.",
  "search": "Название канала",
  "selected": "Выбрано {a} / {b}",
  "selectedTopics": "Выбрано: {n}",
  "allSelected": "выбраны все",
  "selectAll": "Выбрать все",
  "clearAll": "Снять все",
  "continueLabel": "Продолжить · {n} каналов",
  "needChannel": "Выберите хотя бы один канал",
  "start": "Начать",
  "digest": "Утренняя сводка",
  "digestNote": "Каждый день в 09:00 бот присылает итоги вчерашнего дня",
  "off": "Выключена",
  "replay": "Повторить анимацию настроения"
};
D.en.leader = {
  "title": "Sentiment Monitor",
  "settings": "Settings",
  "navigation": "Sections",
  "subtitle": "{n} channels · through yesterday",
  "mood": "News sentiment",
  "hint": "The gauge is the share of positive minus the share of negative news, from −100 to +100. It is calculated for the chosen channels and topics.",
  "change": "Change",
  "points": "{n} points",
  "unchanged": "unchanged",
  "noNews": "No news",
  "economic": "{n} economic posts",
  "count": "{n}",
  "posts": "{n} posts",
  "total": "Total posts",
  "days": "{n} days",
  "countShare": "count · share",
  "empty": "No news for this selection.",
  "more": "Load {n} more posts",
  "channelsTitle": "Which channels do you follow?",
  "channelsNote": "Figures are calculated for your chosen channels. You can change them later in Settings.",
  "topicsTitle": "Which topics matter to you?",
  "topicsNote": "Figures are calculated for your chosen topics. You can change them later in Settings.",
  "search": "Channel name",
  "selected": "{a} / {b} selected",
  "selectedTopics": "{n} selected",
  "allSelected": "all selected",
  "selectAll": "Select all",
  "clearAll": "Clear all",
  "continueLabel": "Continue · {n} channels",
  "needChannel": "Select at least one channel",
  "start": "Start",
  "digest": "Morning digest",
  "digestNote": "The bot sends yesterday’s summary every day at 09:00",
  "off": "Off",
  "replay": "Replay the sentiment animation"
};

export const LANGS = [['uz', 'O‘zbekcha'], ['ru', 'Русский'], ['en', 'English']];

function pickLang() {
  try {
    const saved = localStorage.getItem('uzei.lang');
    if (D[saved]) return saved;
  } catch (e) { /* storage blocked */ }
  const lc = ((tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.language_code) || '').slice(0, 2);
  return lc === 'ru' ? 'ru' : lc === 'en' ? 'en' : 'uz';
}
let LANG = pickLang();
document.documentElement.lang = LANG;
export const lang = () => LANG;
export function setLang(l, { save = true } = {}) {
  if (!D[l]) return;
  LANG = l;
  document.documentElement.lang = l;
  if (!save) return;
  try { localStorage.setItem('uzei.lang', l); } catch (e) { /* storage blocked */ }
  if (inTelegram || onSessionEnd) api('lang', { lang: l }).catch(() => {});   // the bot answers in the same language
}
/** The language picked here wins; without one the bot's choice is used. */
export function syncLang(serverLang) {
  let saved = null;
  try { saved = localStorage.getItem('uzei.lang'); } catch (e) { /* storage blocked */ }
  if (D[saved]) { if (saved !== serverLang) api('lang', { lang: saved }).catch(() => {}); }
  else if (D[serverLang] && serverLang !== LANG) setLang(serverLang, { save: false });
}
const lookup = (dict, key) => key.split('.').reduce((o, k) => (o == null ? o : o[k]), dict);
export function t(key, vars) {
  let s = lookup(D[LANG], key);
  if (s == null) s = lookup(D.uz, key);
  if (s == null) return key;
  return vars ? String(s).replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? '')) : s;
}

// ------------------------------------------------------------ telegram ----
export function haptic(kind = 'light') {
  try {
    if (['success', 'error', 'warning'].includes(kind)) tg.HapticFeedback.notificationOccurred(kind);
    else tg.HapticFeedback.impactOccurred(kind);
  } catch (e) { /* not in Telegram */ }
}
export function applyTheme() {
  document.documentElement.dataset.theme = tg && tg.colorScheme === 'dark' ? 'dark' : 'light';
  const bg = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  try { tg.setHeaderColor(bg); tg.setBackgroundColor(bg); } catch (e) { /* older clients */ }
}
let backFn = null;
export function setBack(fn) {
  if (!tg || !tg.BackButton) return;
  if (backFn) tg.BackButton.offClick(backFn);
  backFn = fn || null;
  if (fn) { tg.BackButton.onClick(fn); tg.BackButton.show(); } else tg.BackButton.hide();
}

// ----------------------------------------------------------------- API ----
let onSessionEnd = null;    // in a browser, while signed in: what to do when the session turns out to be over
export const watchSession = (fn) => { onSessionEnd = inTelegram ? null : fn; };

async function request(query, body) {
  const headers = inTelegram ? { 'X-Telegram-Init-Data': tg.initData } : { 'X-ESM-Web': '1' };
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch('/api/index' + query, { method: body ? 'POST' : 'GET', headers, body: body ? JSON.stringify(body) : undefined });
  let data = {};
  try { data = await res.json(); } catch (e) { /* empty body */ }
  if (res.status === 401 && onSessionEnd) { const ended = onSessionEnd; onSessionEnd = null; ended(); }
  return { ...data, status: res.status };
}
export const api = (action, body) => (action ? request('?action=' + encodeURIComponent(action), body || {}) : request(''));
/** Signing in from a plain browser: begin | poll | logout (web.js). */
export const web = (step, body) => request('?web=' + step, body || {});
/** Leave: in Telegram the account waits for one tap, in a browser only this session ends. */
export const signOut = () => (inTelegram ? api('logout') : web('logout'));
export function errorText(r) {
  if (!r) return t('err.network');
  if (r.error && t('err.' + r.error) !== 'err.' + r.error) return t('err.' + r.error);
  return r.status >= 500 ? t('err.server') : t('err.network');
}

// ------------------------------------------------------------ ui bits -----
const pad = (n) => String(n).padStart(2, '0');
export const fmtDate = (iso) => { const d = new Date(iso); return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`; };
export function fmtWhen(iso) {
  if (!iso) return '';
  const d = new Date(iso), now = new Date();
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 864e5);
  if (diff === 0) return t('time.today', { hm });
  if (diff === 1) return t('time.yesterday', { hm });
  return fmtDate(iso);
}
export function toast(text, ms = 1800) {
  document.querySelectorAll('.toast').forEach((n) => n.remove());
  const el = document.createElement('div');
  el.className = 'toast';
  el.setAttribute('role', 'status');
  el.textContent = text;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), ms);
}
/** Two letters for an avatar: "Dilnoza Karimova" -> DK, "analyst.07" -> A7. */
export function initials(name) {
  const [, prefix, num] = /^([a-z]+)\.(\d+)$/.exec(name) || [];
  if (prefix) return (prefix === 'admin' ? 'AD' : prefix.charAt(0).toUpperCase()) + parseInt(num, 10);
  return String(name).split(/\s+/).slice(0, 2).map((w) => w.charAt(0).toUpperCase()).join('');
}
/** A t.me link: inside Telegram it opens in place, in a browser in a new tab. */
export function openTelegram(url) {
  if (!inTelegram) return window.open(url, '_blank', 'noopener');
  try { tg.openTelegramLink(url); } catch (e) { window.open(url, '_blank'); }
}
export async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) {
    const ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (err) { /* nothing more to try */ }
    ta.remove();
  }
  haptic('success');
  toast(t('admin.copied'));
}
export function segHTML(items, current, attr) {
  return items.map(([id, label]) =>
    `<button type="button" data-${attr}="${esc(id)}" aria-pressed="${String(id) === String(current)}">${esc(label)}</button>`).join('');
}

/** Bottom sheet over the page; returns close(). The Telegram back button closes it too. */
export function openSheet(root, title, html, mount) {
  const wrap = document.createElement('div');
  wrap.className = 'sheet-wrap';
  wrap.setAttribute('role', 'dialog');
  wrap.setAttribute('aria-modal', 'true');
  wrap.setAttribute('aria-label', title);
  wrap.innerHTML = `
    <button class="backdrop" data-close aria-label="${esc(t('close'))}"></button>
    <div class="sheet">
      <span class="grip"></span>
      <div class="head"><h2>${esc(title)}</h2>
        <button class="icon-btn" data-close aria-label="${esc(t('close'))}">${icon('close', 16, 2.2)}</button></div>
      <div class="sheet-body"></div>
    </div>`;
  const prevBack = backFn;
  const opener = document.activeElement;
  let release = () => {};
  const close = () => { release(); wrap.remove(); setBack(prevBack); };
  const body = wrap.querySelector('.sheet-body');
  const fill = (markup) => { body.innerHTML = markup; if (mount) mount(body, close, fill); };
  wrap.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => { haptic(); close(); }));
  root.appendChild(wrap);
  setBack(close);
  fill(html);
  // The wide-screen presentation is a keyboard modal; phone sheet behavior stays unchanged.
  if (window.matchMedia('(min-width: 600px)').matches) {
    const background = [...root.children].filter((n) => n !== wrap).map((n) => [n, n.inert]);
    background.forEach(([n]) => { n.inert = true; });
    const overflow = document.documentElement.style.overflow;
    document.documentElement.style.overflow = 'hidden';
    wrap.querySelector('.backdrop').tabIndex = -1;
    const key = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); close(); return; }
      if (e.key !== 'Tab') return;
      const targets = [...wrap.querySelectorAll('button, input, select, textarea, a[href], [tabindex]')]
        .filter((n) => !n.disabled && n.tabIndex >= 0 && n.getClientRects().length);
      const first = targets[0], last = targets[targets.length - 1];
      if (!wrap.contains(document.activeElement) || (e.shiftKey ? document.activeElement === first : document.activeElement === last)) {
        e.preventDefault(); (e.shiftKey ? last : first)?.focus();
      }
    };
    const watch = new MutationObserver(() => { if (!wrap.isConnected) release(); });
    let released = false;
    release = () => {
      if (released) return;
      released = true; watch.disconnect(); document.removeEventListener('keydown', key);
      background.forEach(([n, inert]) => { n.inert = inert; });
      document.documentElement.style.overflow = overflow;
      if (opener?.isConnected) opener.focus({ preventScroll: true });
    };
    watch.observe(root, { childList: true });
    document.addEventListener('keydown', key);
    wrap.querySelector('.head [data-close]').focus({ preventScroll: true });
  }
  return close;
}

// ------------------------------------------------------------ the view -------
// The bot owner and admins can look at the app through any role (to check what each role sees);
// their rights stay, and the picker is there in every view (dashboard account, leader settings).
export const VIEW_ROLES = ['admin', 'analyst', 'economist', 'leader'];

export function viewPicker(current) {
  return `<div class="field"><span class="label" id="viewLabel">${esc(t('dash.view'))}</span>
    <div class="seg grid2" role="group" aria-labelledby="viewLabel">${VIEW_ROLES.map((r) =>
      `<button type="button" data-view="${r}" aria-pressed="${r === current}">${esc(t('roles.' + r))}</button>`).join('')}</div></div>`;
}

export function bindViewPicker(root, current, done) {
  const buttons = [...root.querySelectorAll('[data-view]')];
  buttons.forEach((b) => b.addEventListener('click', async () => {
    if (b.dataset.view === current) return;
    haptic();
    buttons.forEach((x) => { x.disabled = true; });
    try {
      const r = await api('view', { role: b.dataset.view });
      if (!r.ok) throw r;
      done();
    } catch (r) {
      toast(errorText(r));
      buttons.forEach((x) => { x.disabled = false; });
    }
  }));
}
