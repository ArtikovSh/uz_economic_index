# Deploy — Supabase + Vercel (bepul)

Bot va Mini App uchun infratuzilma. Hammasi **bepul**, kredit karta shart emas.
Stek: **Supabase** (Postgres + auth) + **Vercel** (bot webhook + Mini App) +
mavjud **GitHub Actions** quvuri (Supabase'ga yozadi).

```
GitHub Actions (quvur)  --sync-->  Supabase Postgres  <--o'qiydi--  Vercel (bot + app)
```

Bosqichma-bosqich. **1-qism (Supabase) hozir bajariladi**; bot/app kodi tayyor bo'lgach 2-qism.

---

## 1-qism — Supabase (ma'lumotlar bazasi)  ← HOZIR

1. **Loyiha yarating:** https://supabase.com → *New project* (bepul reja).
   Region: yaqinroq (Frankfurt/EU). *Database password*ni saqlang.
2. **Sxemani ishga tushiring:** Supabase → *SQL Editor* → *New query* → `db/schema.sql`
   ichidagini butunlay ko'chirib qo'ying → **Run**. (Jadvallar + RLS yaratiladi; kirish
   jadvallarini backend birinchi so'rovda o'zi ham yaratadi.)
3. **Ulanish satrini oling:** Supabase → *Project Settings* → *Database* →
   **Connection string** → **Connection pooler** (Transaction mode, port **6543**) →
   URI'ni nusxalang. Ko'rinishi:
   ```
   postgresql://postgres.<ref>:<PAROL>@aws-0-<region>.pooler.supabase.com:6543/postgres
   ```
   (`<PAROL>` o'rniga 1-qadamdagi parolni qo'ying.)
4. **GitHub secret qo'shing:** repo → *Settings → Secrets and variables → Actions* →
   *New repository secret* → nomi **`SUPABASE_DB_URL`** → qiymati yuqoridagi URI.
5. **Sinang:** *Actions → uz-economic-index → Run workflow*. Log'da
   `Sync to Supabase ... synced N rows` chiqadi. Supabase → *Table Editor* da
   `indices`, `messages`, `labels` to'lganini ko'rasiz (`indices` jadvalini sinxronlash o'zi yaratadi).

> `SUPABASE_DB_URL` qo'yilmasa — sync bosqichi **no-op** (hech narsa buzilmaydi).
> Sxema xavfsiz: RLS yoqilgan, anon kalit hech narsa o'qiy olmaydi — faqat backend
> (service_role) kiradi.

**Sizga kerak bo'ladigan boshqa Supabase qiymatlari (bot/app uchun, 2-qismda):**
- *Project URL* (Settings → API → Project URL)
- *service_role* kalit (Settings → API → service_role — **maxfiy**, faqat backend)

---

## 2-qism — Vercel (bot)  ← bot kodi TAYYOR (`app/api/index.py`)

1. **Bot yarating:** Telegram'da **@BotFather** → `/newbot` → nomi bering → **tokenni** saqlang.
2. **O'z Telegram ID'ingizni oling:** **@userinfobot** ga yozing → raqamli `id` (bu sizni
   admin qiladi).
3. **Vercel loyihasi:** https://vercel.com (GitHub bilan kiring) → *Add New → Project* →
   `uz_economic_index` repo'ni import qiling. **MUHIM:** *Root Directory* ni **`app`** qilib
   belgilang (Edit → app). Framework: **Other**.
4. **Env Variables** (Vercel loyiha sozlamalarida) qo'shing:
   | Nomi | Qiymati |
   |------|---------|
   | `TELEGRAM_BOT_TOKEN` | BotFather tokeni |
   | `BOT_ADMIN_ID` | sizning Telegram ID'ingiz |
   | `SUPABASE_DB_URL` | 1-qismdagi pooler URI (parol bilan) |
   | `WEBHOOK_SECRET` | ixtiyoriy — istalgan tasodifiy satr |
   | `WEBAPP_URL` | deploy'dan keyingi manzil, masalan `https://<app>.vercel.app` (Mini App tugmasi uchun) |
   | `CRON_SECRET` | istalgan uzun tasodifiy satr — ertalabki xulosani faqat Vercel cron ishga tushira oladi |
5. **Deploy** bosing → app manzilini oling: `https://<app>.vercel.app`.
   Tekshirish: brauzerda `https://<app>.vercel.app/api/index` → "bot is running" chiqadi.
6. **Webhook o'rnating** (brauzerda bir marta oching, `<TOKEN>` va `<app>` ni almashtiring;
   `WEBHOOK_SECRET` qo'ygan bo'lsangiz `&secret_token=...` qo'shing):
   ```
   https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://<app>.vercel.app/api/index&secret_token=<WEBHOOK_SECRET>
   ```
   `{"ok":true,...}` chiqishi kerak.
7. **Botga `/start`** yozing → bot egasi (admin) sifatida tan olinasiz. Boshqalarga ruxsatni siz
   berasiz (pastdagi *Kirish va foydalanuvchilar* bo'limi).
8. **Botga `/setup`** yozing (faqat bot egasi). Bot o'zini sozlaydi va natijani yozib beradi:
   nomi, tavsifi (bo'sh chatda ko'rinadigan matn) va qisqa tavsifi 3 tilda, buyruqlar menyusi
   3 tilda, *Dashboard* menyu tugmasi, avatar (`app/public/bot/avatar.png`) va Premium ikonkalar.
   Avatar yoki ikonka fayllari o'zgarsa, `/setup` ni qayta yuboring. Tavsif rasmi faqat
   @BotFather orqali qo'yiladi: `/setdescriptionpic`.

**Bot buyruqlari:** `/today` (kunlik xulosa) `/week` (haftalik xulosa) `/topics` `/top` `/app` `/me`
`/lang` `/help`; bot egasi uchun `/setup`. Statistikalar 1-qismdagi Supabase ma'lumotidan olinadi
(avval workflow sync qilgan bo'lsin).

**Bot qanday ishlaydi:**
- Birinchi `/start`: bot haqida qisqa matn va til tanlash (o'zbek, rus, ingliz). Keyin kirmagan
  foydalanuvchiga *Ruxsat so'rash* tugmasi chiqadi.
- Admin ruxsat berishi bilan bot "Ruxsat berildi" xabarini yuboradi.
- **Ertalabki xulosa:** har kuni Toshkent vaqti bilan 09:00–10:00 orasida (Vercel cron,
  `app/vercel.json`) har bir faol foydalanuvchiga oxirgi yakunlangan kunning kartasi va qisqa
  xulosasi boradi; yangi hafta yopilgan kuni haftalik xulosa ham boradi. Rahbarlarga esa o'z kanal va
  mavzulari bo'yicha kunlik karta 09:00 da, haftalik xulosa alohida matn bilan 10:00–11:00 orasida
  (ikkinchi cron) boradi. Quvur kechiksa, 13:00 dagi cron yetkazadi. Har bir xulosa bir marta yuboriladi. Foydalanuvchi uni `/me` da o'chira oladi.
  `CRON_SECRET` qo'yilmasa, ertalabki xulosa yuborilmaydi.
- Mini App'da tanlangan til bot uchun ham saqlanadi va aksincha.
- **Premium ikonkalar:** bot egasida Telegram Premium bo'lsa, xabar va tugmalarda botning o'z
  ikonkalari ko'rinadi. Premium bo'lmasa, xabarlar ikonkasiz chiqadi (emoji ishlatilmaydi).

## 3-qism — Mini App (TAYYOR: `app/public/` — `index.html`, `css/`, `js/` + `app/api/index.py`)

Mini App bir xil Vercel deploy'da keladi — **build shart emas** (statik HTML/CSS/JS + Chart.js).
Vercel uni ildizda beradi: `https://<app>.vercel.app/`.

1. **Bot'ga `WEBAPP_URL` qo'shing** (2-qism env jadvaliga): `https://<app>.vercel.app`
   (deploy manzili). Endi bot `/app` va `/today` da "Dashboard" tugmasini ko'rsatadi.
2. **Menu tugmasi:** `/setup` uni o'zi qo'yadi — bot chatida doim *Dashboard* tugmasi turadi.
3. **Xavfsizlik:** Mini App har so'rovda Telegram `initData` yuboradi; backend uni bot-token
   bilan **HMAC** tekshiradi (soxta yoki 24 soatdan eski bo'lsa rad etiladi), so'ng shu Telegram
   hisobiga ruxsat bor-yo'qligini aniqlaydi. Ma'lumot faqat ruxsat berilganlarga boradi. Baza faqat backend
   orqali (RLS).

**Mini App nima ko'rsatadi** (o'zbek, rus, ingliz tillarida):
- kirish ekrani, administratorga murojaat, admin paneli;
- **Asosiy:** kun / hafta / oy / chorak / yil uchun EAI va ESI, oldingi davr bilan farq,
  dinamika grafigi, ohang taqsimoti, qamrov, asosiy mavzular;
- **Mavzular:** har mavzu bo'yicha ohang va ESI, mavzularning ESI'ga hissasi;
- **Xabarlar:** iqtisodiy postlar — sana yoki oraliq, mavzu, ohang, kanal bo'yicha filtr va saralash;
- **Metodika.**

Davr raqamlari `indices` jadvalidagi kunlik qatorlardan `indicator.py` dagi kabi yig'iladi —
Indekslar jadvali bilan bir xil chiqadi; hali yopilmagan davr "Yakunlanmagan" deb belgilanadi.

## Qanday tekshirish (hammasi ulangach)
1. `SUPABASE_DB_URL` secret → workflow'ni ishga tushiring → DB to'ladi.
2. Botga `/start` → admin → `/today` ishlayapti.
3. `/app` yoki Menu tugmasi → Mini App ochiladi, dashboard ko'rinadi.
4. Boshqa Telegram hisobidan botni ochib ruxsat so'rang, admin panelida *Murojaatlar* → *Ruxsat
   berish* ni bosing: o'sha hisobda ilova o'zi ochilishi kerak.

---

## Kirish va foydalanuvchilar
Bot va Mini App faqat admin ruxsat bergan odamlar uchun: odamning kimligini Telegram tasdiqlaydi,
admin esa uning Telegram hisobiga ruxsat beradi. `BOT_ADMIN_ID` (bot egasi) doim kiradi va hisobdan
chiqmaydi.

**Yangi odam qanday kiradi:**

1. Odam botni ochadi, tilni tanlaydi va *Ruxsat so'rash* ni bosadi.
2. Ismini tekshirib, departamentini yozadi (ixtiyoriy), *So'rov yuborish* ni bosadi va kutadi.
3. Bot egasiga xabar keladi, uning tugmasi admin panelidagi *Murojaatlar*ni ochadi.
4. *Ruxsat berish* → rol va muddat → *Ruxsat berish*.
5. Odam darhol kiradi: ochiq turgan ilova o'zi ochiladi, botga ham xabar boradi.

**Boshqa holatlar:**

- **Hisobdan chiqqan odam** (Mini App → *Hisob* → *Hisobdan chiqish* yoki botda `/logout`) o'sha
  Telegram hisobidan bitta *Kirish* tugmasi bilan qaytadi.
- **Telegram hisobini almashtirgan odam** yangisidan qayta so'rov yuboradi. Unga ruxsat bering va
  ro'yxatdagi eski hisobini o'chiring.
- **Login va parol bilan** (avvalgi usul): kirish ekranining pastidagi *Login va parol bilan kirish*.
  Yangi login ham yaratish mumkin: *Foydalanuvchilar* → *Yangi foydalanuvchi*, avtomatik yoki qo'lda.
  Login: 3–32 belgi, kichik lotin harflari, raqamlar va `. _ -`, harf bilan boshlanadi. Parol:
  8–64 belgi, harf va raqam bor, bo'sh joy yo'q, loginni o'z ichiga olmaydi; **bir marta**
  ko'rsatiladi, bazada faqat xeshi (scrypt) turadi. Birinchi kirishda login Telegram hisobiga
  bog'lanadi va boshqasidan ishlamaydi.

**Admin paneli** uch bo'limdan iborat: *Foydalanuvchilar*, *Murojaatlar*, *Kanallar*.

- **Foydalanuvchi sahifasi** (ro'yxatdagi qatorni bosing): ma'lumotlar, *Muddatni uzaytirish*
  (joriy muddat tugamagan bo'lsa, o'shandan boshlab), *Rolni o'zgartirish*, *Bloklash*,
  *Foydalanuvchini o'chirish*; paroli borlarda *Parolni o'zgartirish* ham. Har bir amal
  tasdiqlash tugmasi bilan bajariladi.
- **Murojaatlar:** so'rovni xabarsiz yopish yoki rad etish (odamga xabar boradi) ham mumkin. Muddati
  tugagan yoki bloklangan odamga ruxsat berilsa, o'zining avvalgi hisobi qayta ochiladi. Ko'rib
  chiqilganlar bo'limning pastida qoladi.
- **Kanallar:** admin paneli → *Kanallar*. Ochiq kanal `@nom` yoki `t.me/nom` ko'rinishida
  qo'shiladi (bot Telegram'dan tekshiradi) yoki to'xtatiladi. O'zgarish keyingi kunlik
  yig'imdan kuchga kiradi; yakunlangan kunlar o'zgarmaydi. Kamida bitta kanal faol qoladi.
  Kanalning rasmini bot Telegram'dan oladi: kanal qo'shilganda, server ishga tushganda va keyin har kuni
  bir marta (`keep_pictures`, `app/api/index.py`); rasm `channels` jadvalida saqlanadi. Rasmi yo'q kanal
  o'rnida nomining bosh harfi turadi. Natijasi server log'ida (`CHANNEL PICTURES ...` qatori).
- **Excel** (admin panelining yuqorisidagi *Excel* tugmasi, `app/api/_excel.py`): davr tanlanadi va bitta
  fayl olinadi. Brauzerda fayl kompyuterga yuklanadi, Telegram ichida uni bot yuboradi. Faylda kunlik,
  haftalik, oylik, choraklik va yillik indekslar, mavzular va o'sha davrning iqtisodiy xabarlari bor;
  sanoq qoidalari quvurning o'z hisobotlaridagidek (`report_tables.py`), faqat yakunlangan kunlar kiradi.
  Davr 3 oygacha (92 kun) bo'lsa, *Butun baza* varag'i ham qo'shiladi: yig'ilgan hamma xabar, reklama va
  iqtisodiy bo'lmaganlari ham, har birida indeksga kirgani yoki kirmaganining sababi bilan (Google Sheets'dagi
  "Xabarlar" kabi). Bir yillik butun baza 55 MB chiqadi, bot esa 50 MB dan katta fayl yubora olmaydi.
  Bir vaqtda bitta fayl tuziladi; qancha vaqt olgani server log'ida (`EXCEL ...` qatori).
- **Himoya:** bitta Telegram hisobidan 5 ta xato parol — 15 daqiqa blok; bitta loginga
  10 ta xato — 30 daqiqa blok. Parol log'ga yozilmaydi.

**Veb versiya** — xuddi shu ilova oddiy brauzerda, o'z serverimiz manzilida (`https://esm.pul-kredit.uz`).
Yoqish yoki o'chirish: GitHub → *Actions → server → Run workflow* → `web_login` = `on` yoki `off`. Server
buni eslab qoladi, keyingi o'rnatishlarda (`keep`) o'zgarmaydi. O'chiq paytda sayt faqat «Ilovani Telegram
ichida oching» deydi, Mini App esa har ikki holatda bir xil ishlayveradi.

- **Kirish** (`app/api/_web.py`): sahifa QR kod, tugma va ikki xonali raqam ko'rsatadi. Odam kodni
  telefonida ochib *START* ni bosadi, bot uchta raqamdan qaysi biri saytda turganini so'raydi, to'g'risi
  bosilsa sahifa o'zi ochiladi. Kod 3 daqiqa ishlaydi. Raqam shuning uchun kerakki, begona yuborgan
  havolani bosgan odam uni o'z hisobiga kiritib yubormasin. Seans 30 kungacha, 7 kun ishlatilmasa yopiladi;
  botdagi *Brauzerdan chiqish* hammasini birdan yopadi. Bloklash, muddat va rol Mini App'dagidek har
  so'rovda tekshiriladi.
- **Manzillar** (`app/public/js/route.js`): har bir sahifa, davr va filtrning o'z manzili bor, masalan
  `#/home?period=oy&at=2026-11`, `#/posts?day=2026-12-10&tone=neg`, `#/admin/requests`. Uni saqlab qo'yish
  yoki hamkasbga yuborish mumkin; «Orqaga», «Oldinga» va yangilash odatdagi saytdagidek ishlaydi. Eng
  yangi davr manzilga yozilmaydi: saqlangan manzil doim oxirgi kunni ochadi.
- **Ko'rinish** (`app/public/css/app.css`): 600 pikseldan tor oynada telefondagidek, undan kengida
  bo'limlar chapda, 1200 pikseldan boshlab to'liq yon menyu. Qorong'i yoki yorug' rejim kompyuter
  sozlamasiga ergashadi.
- **Tashqi saytlar yo'q:** shriftlar ham o'z serverimizda (`app/public/fonts`), `telegram.org` faqat
  Telegram ichida so'raladi. Yangi JS fayl qo'shilsa, `index.html` dagi `modulepreload` ro'yxatiga ham
  yoziladi (`tests/api/test_public.py` tekshiradi).

| Rol | Imkoniyat |
|-----|-----------|
| `economist` (Iqtisodchi) | to'liq dashboard va bot |
| `admin` (Admin) | yuqoridagilar + foydalanuvchilar va kanallarni boshqarish, Excel fayl |
| `leader` (Rahbariyat) | alohida, soddaroq ilova va bot: spidometr, o'zi tanlagan mavzu va kanallar |

Avvalgi `analyst` (Analitik) roli olib tashlangan: imkoniyati `economist` bilan bir xil edi. Unda
bo'lganlar yangi versiya ishga tushganda o'zi `economist` bo'ladi, loginlari o'zgarmaydi.

Muddat: 30 kun, 90 kun yoki muddatsiz; muddati tugagan yoki bloklangan odam kira olmaydi.
Jadvallar (`accounts`, `access_requests`, `auth_failures`) birinchi so'rovda avtomatik
yaratiladi. Eski `app_users` jadvali endi ishlatilmaydi.

## Botni almashtirish (yangi bot, yangi token)

Ma'lumotlar, foydalanuvchilar va sozlamalar o'zgarmaydi: ruxsat Telegram hisobiga bog'langan, bot
tokeniga emas. Tartib:

1. Yangi botda bot egasi `/start` bosadi (bot egaga yoza olishi uchun).
2. **Vercel** → *Settings → Environment Variables* → `TELEGRAM_BOT_TOKEN` = yangi token →
   *Redeploy*.
3. **GitHub** → *Settings → Secrets and variables → Actions* → `TELEGRAM_BOT_TOKEN` = yangi
   token (quvur hisobotlari va `health` ogohlantirishlari shu bot orqali keladi).
4. Yangi bot uchun webhook (yuqoridagi 2-qism, 6-qadam) — yangi token bilan.
5. Eski botning webhook'ini o'chiring, aks holda uning xabarlari ham serverga kelaveradi:
   `https://api.telegram.org/bot<ESKI_TOKEN>/deleteWebhook`
6. Yangi botda `/setup`: nom, tavsif, buyruqlar, menyu tugmasi, avatar va Premium ikonkalar
   yangi bot uchun qaytadan o'rnatiladi. Tavsif rasmi — @BotFather `/setdescriptionpic`.
7. Foydalanuvchilar yangi botni ochib `/start` bosadi; ruxsat qayta so'ralmaydi.

Karta rasmlari bir marta yuklanib, Telegram bergan raqam (`bot_cards`) bilan qayta yuboriladi.
Bu raqamlar faqat yuklagan botda ishlaydi: yangi bot eski raqamni yuborganda Telegram rad etadi,
shunda bot o'sha kartani o'zi qayta yuklaydi (`_cached_photo`). Qo'lda tozalash shart emas.

## O'z server (InterServer VPS)

Server: Ubuntu 24.04, 1 yadro, 4 GB, 80 GB. Unga hech kim qo'lda ulanmaydi: o'rnatish va
yangilashni GitHub'ning `server` workflow'i SSH orqali bajaradi (`deploy/setup.sh`):
PostgreSQL 17 (faqat ichki: ilova parolsiz, GitHub tunnel orqali parol bilan), bot va Mini App API (`deploy/serve.py`, systemd
`uzei-app`), HTTPS (Caddy), firewall (22, 80, 443), faqat kalit bilan SSH, fail2ban,
avtomatik xavfsizlik yangilanishlari va har kecha 03:30 da baza nusxasi
(`/var/backups/uzei`, 14 kun). Manzil: `SERVER_DOMAIN` o'zgaruvchisi (o'z domen, pastga qarang) yoki
`https://<IP chiziqcha bilan>.sslip.io`.

Birinchi marta (bir martalik):

1. InterServer → VPS → *View Desktop* (konsol): `root` va parol bilan kiring, so'ng:
   `mkdir -p ~/.ssh; curl -fsSL https://raw.githubusercontent.com/ArtikovSh/uz_economic_index/main/deploy/authorized_keys >> ~/.ssh/authorized_keys`
2. GitHub → *Settings → Secrets and variables → Actions* → yangi secret'lar:
   `SERVER_HOST` = server IP manzili, `SERVER_SSH_KEY` = yopiq kalit (`deploy/authorized_keys`
   dagi ochiq kalitning jufti).
3. *Actions → server → Run workflow*, `copy_data` belgilangan holda: o'rnatadi va bazani
   Supabase'dan ko'chiradi. Natija run sahifasidagi izohlarda.

Bot server'ga o'tkazilgunicha Vercel'da ishlayveradi: bu workflow Telegram'ga tegmaydi.
Yangilash: o'sha workflow'ni qayta ishga tushirish (`copy_data` siz — server bazasi saqlanadi).

### Botni serverga o'tkazish (bir martalik)

*Actions → server → Run workflow*, `cutover` belgilangan holda. Ketma-ketlik:

1. Supabase'dan oxirgi nusxa (`deploy/copy_db.sh`; har jadvalning qatorlar soni tekshiriladi).
2. `deploy/cutover.sh`: avval `https://<domen>` serverning o'zida sertifikat bilan javob
   berishini tekshiradi, so'ng Telegram webhook'ini serverga qo'yadi (server yaratgan
   `WEBHOOK_SECRET` bilan, oldingi xabar turlari saqlanadi) va menyu tugmasini serverdagi
   Mini App'ga ulaydi. Oldingi webhook manzili `/etc/uzei/previous_webhook` da saqlanadi.
3. Shu paytdan boshlab:
   - yig'ish server bazasiga yozadi (avval GitHub'dan SSH tunnel orqali — `deploy/db_route.sh`,
     endi serverning o'zidan, pastga qarang). Supabase eski nusxa bo'lib qoladi;
   - `copy_db.sh` boshqa hech narsa ko'chirmaydi, chunki server ma'lumoti yangiroq;
   - ertalabki xulosa serverdan 09:00, 10:00, 13:00 da (Toshkent) yuboriladi
     (`deploy/uzei-digest.timer`). Vercel cron'i ham ishlayveradi, lekin xulosa faqat webhook
     ko'rsatgan joydan ketadi (`webhook_here`), shuning uchun hech kim uni ikki marta olmaydi.

`health` workflow'i webhook manzilini Telegram'dan oladi, shuning uchun o'zi serverni tekshira boshlaydi.

### O'z domen (masalan `esm.pul-kredit.uz`)

1. Domen DNS'ida A yozuvi: nom `esm`, qiymat — server IP (`SERVER_HOST`), TTL 3600.
   Domen hech qayerga qayta yo'naltirilmasin (CNAME/proksi yo'q); CAA yozuvi bo'lsa, `letsencrypt.org` ga ruxsat bo'lsin.
2. GitHub → *Settings → Secrets and variables → Actions → Variables*: `SERVER_DOMAIN` = `esm.pul-kredit.uz`.
3. *Actions → server → Run workflow* (belgisiz). Workflow avval domen shu serverga qarashini
   tekshiradi (aks holda hech narsani o'zgartirmaydi), so'ng Caddy yangi domenga sertifikat oladi,
   ilova manzili (`WEBAPP_URL`) yangilanadi, Telegram webhook'i va menyu tugmasi yangi domenga o'tadi.
   Eski `sslip.io` manzili ham ishlayveradi: chatdagi eski xabarlarning tugmalari ochiladi.

### Yig'ish serverda (`deploy/job.py`)

Yig'ishning o'zi ham serverda bajariladi: vaqt chegarasi yo'q, belgilash har 125 postda diskka
yoziladi, to'xtab qolgan ish qayta ishga tushirilganda davom etadi.

- Arxiv `/var/lib/uzei/work/data` da turadi. `server` workflow'i uni faqat serverda arxiv
  bo'lmaganda bir marta repodan yuboradi, keyin hech qachon ustidan yozmaydi.
- `history`, `uz-economic-index` (qo'lda, `rebuild` / o'tkazib yuborilgan kunlar) va `check`
  workflow'lari faqat serverga buyruq beradi (`deploy/job_start.sh`) va bir daqiqada tugaydi.
  Bot boshlanish va yakun haqida xabar beradi. Bir vaqtda bitta ish: band bo'lsa server shuni aytadi.
- Kundalik yig'ish — serverdagi taymer (`deploy/uzei-daily.timer`, 05:00 va 07:00 Toshkent).
  `DAILY_COLLECTION` = `on` bo'lsa yoqiladi; o'zgaruvchini o'zgartirgach `server` workflow'ini bir marta yurgizing.
- Kalitlar (Telegram sessiyasi, OpenAI, Google) GitHub secrets'dan `server` workflow'i orqali
  `/etc/uzei/pipeline` ga yuboriladi; ularni GitHub'da o'zgartiring.
- Repo nusxa oladi: `data-mirror` har 3 soatda (yoki qo'lda) arxivni `data/` ga yozadi va Excel'ni
  saqlaydi. Ish bajarilayotganda nusxa olmaydi; serverdagi arxiv repodagidan kichik bo'lsa rad etadi.
- Jarayonni ko'rish: `server` workflow'i `show_log` bilan — oxirgi ish holati va logi.
- Zaxira yo'li: `history` da `on_github` belgisi — GitHub arxivni serverdan oladi, o'zi yig'adi
  va qaytaradi (eski usul, 5,5 soat chegarasi bilan).
