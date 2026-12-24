# uz_economic_index

O'zbekiston Telegram yangilik kanallaridan **ikkita iqtisodiy indeks** quruvchi Python
quvuri. To'liq metodologiya: [METHODOLOGY.md](METHODOLOGY.md).

| Indeks | Formula | Shkala |
|--------|---------|--------|
| **EAI** — Economic Attention Index | 100 · iqtisodiy / reklama emas | 0–100% |
| **ESI** — Economic Sentiment Index | 100 · (ijobiy − salbiy) / iqtisodiy | −100…+100, 0 = neytral |

Ikkalasi ham barcha kanallar bo'yicha birga, oddiy sanoq bilan hisoblanadi. Kun, hafta,
oy, chorak va yil uchun formula bir xil.

## Jarayon

1. **Yig'ish** — har kuni Toshkent vaqti bilan 05:00 da kechagi to'liq kun yig'iladi
   (2-dekabr 05:00 → 1-dekabr postlari). Shu run undan oldingi kun postlarining ko'rishlari va
   forward'larini yangilaydi; topilmagan post eski sonini saqlaydi. 07:00 dagi zaxira run faqat
   birinchi run yig'a olmagan kanallarni yig'adi. Tushib qolgan kunlar (ko'pi bilan 31 kun)
   keyingi run'da avtomatik to'ldiriladi; qo'lda yig'ish uchun workflow'da `backfill_days`
   (masalan `2026-09-28..2026-10-03`). Ko'rishlar va forward'lar indeksda ishlatilmaydi.
2. **Tasniflash** — har post **OpenAI** bilan bir marta belgilanadi: reklamami, dayjestmi,
   iqtisodiymi, xorijiymi, mavzu va sentiment. Prompt qoidalari `METHODOLOGY.md` ning
   3-bo'limida yozilgan. Zaxira klassifikator yo'q: belgilanmay qolgan post keyingi run'da
   qayta yuboriladi.
3. **Filtrlar** — kanal o'zi reklama deb belgilagan post (`(реклама)`, oxirida `Reklama`)
   model javobidan qat'i nazar reklama hisoblanadi.
4. **Ikki jadval** — kun yakunlangach (barcha postlari belgilangach) uning postlari
   **Xabarlar** jadvaliga, kun qatori **Indekslar** jadvaliga qo'shiladi. Hafta, oy,
   chorak va yil qatori davrning oxirgi kuni yakunlanganda qo'shiladi. Qo'shilgan qator
   keyin hech qachon o'zgartirilmaydi.

## Modullar

| Fayl | Vazifasi |
|------|----------|
| `main.py` | Kunlik quvur: yig'ish → LLM belgilari → kunni yakunlash → indekslar → Excel |
| `config.py` | Sozlamalar: kanallar, yig'ish oynasi, OpenAI, proxy |
| `scraper.py` | Telethon orqali kunni yig'ish; sessiyani oldindan tekshiradi |
| `store.py` | Ikki jadval va kutish fayli (faqat qo'shish) |
| `llm_classifier.py` | OpenAI klassifikatori: partiyalar, qayta urinish, kvota nazorati |
| `prompts.py` | Prompt va JSON sxema |
| `gold_set.py` | Nazorat to'plami: javobi ma'lum 27 ta haqiqiy post (`check` ishlatadi) |
| `indicator.py` | Reklama filtri, kunni yakunlash, EAI/ESI sanog'i |
| `excel_exporter.py` | Excel hisobot ("Indekslar", "Xabarlar", "Metodika") |
| `sync_to_db.py` | Supabase'ga sinxronlash (bot va Mini App uchun) |
| `sheets_sync.py` | Jadvallarni Google Sheets'ga qo'shish |
| `history.py` | Arxivni oyma-oy qurish: yig'ish, belgilash, indekslarni qayta hisoblash |
| `rebuild.py` | Butun tarixni joriy belgilash qoidalari bilan qayta qurish (metodika o'zgarganda) |
| `check.py` | Oldindan tekshiruv: Telegram sessiyasi va kanallar, ishlatilayotgan LLM (nazorat to'plami bilan), Sheets, bot ogohlantirishi |
| `evaluate.py` | LLM belgilarini 200 ta haqiqiy postda baholash; natija `eval/` papkasiga yoziladi |
| `export_session.py` | CI uchun Telegram sessiya satrini yaratish |
| `app/` | Telegram bot, Mini App va uning veb versiyasi: parolsiz kirish (admin ruxsati bilan), admin paneli, 3 tilli bot va ertalabki xulosa — `docs/DEPLOYMENT.md` |

## Natijalar

- `data/messages/YYYY-MM.csv` — **Xabarlar**: har bir yakunlangan post, model belgilari
  (mavzular, AI sarlavhasi) va indeks bayroqlari (`nonad`, `econ`, `tone`) bilan, har oy alohida
  faylda (GitHub 100 MB dan katta faylni qabul qilmaydi)
- `data/indices.csv` — **Indekslar**: har bir yopilgan kun, hafta, oy, chorak va yil
  (sanoqlar, EAI, ESI, izoh)
- `data/pending.csv` — kuni hali yakunlanmagan postlar (odatda bo'sh)
- Excel hisobot — kunlik, haftalik, oylik, choraklik, yillik indekslar, mavzular hissasi va xabarlar;
  xabarlarda to'liq matn va model ham bor. Har run'ning **Actions artifact**'ida (90 kun saqlanadi);
  repo'ga yozilmaydi
- Tanlangan davrning Excel fayli — ilovadagi admin panelidan, *Excel* tugmasi bilan (indekslar, mavzular va
  o'sha davrning iqtisodiy xabarlari; davr 3 oygacha bo'lsa, alohida varaqda butun baza ham)

## GitHub sozlamalari

**Secrets** (Settings → Secrets and variables → Actions):

| Nomi | Nima uchun |
|------|-----------|
| `TG_API_ID`, `TG_API_HASH` | my.telegram.org dagi API juftligi |
| `TG_SESSION_STRING` | Telegram sessiyasi (pastga qarang) |
| `OPENAI_API_KEY` | https://platform.openai.com/api-keys — postlarni OpenAI belgilaydi |
| `TELEGRAM_BOT_TOKEN`, `BOT_ADMIN_ID` | run yiqilsa botdan ogohlantirish (ixtiyoriy) |
| `SUPABASE_DB_URL` | bot/Mini App bazasi (ixtiyoriy) |
| `GOOGLE_SERVICE_ACCOUNT_JSON`, `GSHEET_ID` | Google Sheets oynasi (ixtiyoriy, pastga qarang) |

**Variables** (ixtiyoriy):
- `OPENAI_MODEL` — OpenAI modelini qat'iy belgilash (bo'sh bo'lsa `gpt-6-luna`).

Model bo'sh qoldirilsa, avtomatik tanlanadi va keyin o'sha model saqlanib qoladi. Bitta so'rovda 25 ta
post yuboriladi (`LLM_BATCH_SIZE`).

**Workflow'lar:**
- `uz-economic-index` — kunlik (05:00 va 07:00 Toshkent, serverdagi taymer) + qo'lda. Hamma ish o'z serverda bajariladi
  (`deploy/job.py`, docs/DEPLOYMENT.md). Barcha davrlar
  (kun, hafta, oy, chorak, yil) shu run'da yopiladi. Qo'lda ishga tushirishda `rebuild`
  belgilansa, yig'ish o'rniga eski versiya bilan belgilangan postlar joriy qoidalar bilan qayta
  belgilanadi va baza hamda Sheets qaytadan yoziladi (`rebuild.py`; metodika o'zgarganda).
- `health` — har 6 soatda bot va bazani tekshiradi; muammo bo'lsa botga xabar yuboradi.
- `history` — arxivni oyma-oy quradi (`history.py`): oy(lar)ni kiriting, masalan `2026-01` yoki
  `2026-01..2026-03`. Barcha faol kanallar o'sha oylar uchun yig'iladi, belgilanadi, indekslar,
  baza va Sheets yangilanadi, bot qisqa hisobot yuboradi. `fresh` — arxivni boshidan boshlash.
  Oylarni istalgan tartibda (keyinroq oldingi yillarni ham) qo'shish mumkin; allaqachon bor kunlar
  qayta yig'ilmaydi. Belgilash bir run'da tugamasa, xuddi shu oy bilan yana ishga tushiring.
- `data-mirror` — har 3 soatda serverdagi arxivni repoga (`data/`) ko'chiradi va Excel'ni saqlaydi.

**Kunlik yig'im** faqat repo o'zgaruvchisi `DAILY_COLLECTION` = `on` bo'lganda ishlaydi
(Settings → Secrets and variables → Actions → Variables; o'zgartirgach `server` workflow'ini bir marta yurgizing). Arxiv qurilayotganda u o'chiq turadi;
yoqishdan oldin joriy oyni `history` bilan oxirgi kunlarigacha yig'ib oling.
- `check` — post yig'masdan hamma narsani tekshiradi (Telegram, ishlatilayotgan LLM, Sheets) va
  natijani botga yuboradi. LLM nazorat to'plamidagi 27 ta postni belgilaydi; bot nechtasi
  to'g'ri ekanini va xatolarni ko'rsatadi. LLM tekshiruvi ko'pi bilan 4 daqiqa davom etadi.
- `eval` — 27 ta nazorat posti va 174 ta tasodifiy postni belgilaydi (OpenAI'da `low` va
  `medium` rejimlarida) va natijani `eval/` papkasiga commit qiladi: aniqlik, tezlik, token
  va narx. Jadvallarga tegmaydi. Kunlik run bilan bir vaqtda ishlamaydi
  (navbatga turadi).

## Google Sheets oynasi

Hisob-kitob backend'da (GitHub Actions) bajariladi, jadvalga faqat natija yoziladi
(formulalar yo'q). Har run'dan keyin yangi qatorlar pastdan qo'shiladi:

| Varaq | Mazmuni |
|-------|---------|
| Kunlik | sana, hafta kuni, sanoqlar, EAI, ESI va kanallar soni |
| Haftalik / Oylik / Choraklik / Yillik | har davr alohida varaqda; sanoqlar, indekslar va bevosita oldingi davrdan farq |
| Mavzular | kun va mavzu bo'yicha xabarlar, mavzu ESI va kunlik ESI'ga hissa |
| Xabarlar | sana-vaqt, sarlavha, qisqa matn, o'zbekcha mavzu va ohang, indeksga kirishi, chiqarilish sababi va havola |
| Info | oxirgi yangilanish vaqti, qatorlar soni, kutayotgan postlar va label versiyasi |

Jadvalga qo'lda yozmang. Tahlil uchun alohida varaq yoki nusxa oching.

**Bir martalik sozlash (~20 daqiqa):**
1. Google Sheets'da yangi jadval yarating. Uning manzilidagi ID'ni nusxalang:
   `docs.google.com/spreadsheets/d/`**`<ID>`**`/edit`.
2. https://console.cloud.google.com → yangi loyiha (masalan, `uz-economic-index`).
3. *APIs & Services → Library* → **Google Sheets API** → *Enable*.
4. *IAM & Admin → Service Accounts → Create service account* → nom (masalan,
   `sheets-writer`) → *Create and continue* → *Done*. Rol berish shart emas.
5. Yaratilgan akkauntni oching → *Keys → Add key → Create new key → JSON*.
   Kompyuteringizga JSON fayl yuklanadi.
6. Jadvalga qayting → *Share* → JSON ichidagi `client_email` manzilini kiriting
   (`...@...iam.gserviceaccount.com`) → **Editor** → *Notify* belgisini olib tashlang → *Share*.
7. GitHub → *Settings → Secrets and variables → Actions*:
   - `GOOGLE_SERVICE_ACCOUNT_JSON` = JSON faylning **butun** matni;
   - `GSHEET_ID` = 1-qadamdagi ID.

   Shundan keyin JSON faylni kompyuterdan o'chiring.
8. *Actions → uz-economic-index → Run workflow* — jadval darhol to'ladi.

Xizmat akkaunti faqat o'ziga ulashilgan shu bitta jadvalni ko'radi. Google
hisobingizdagi boshqa fayllarga kira olmaydi.

## Telegram sessiyasini yangilash

Run "Telegram session is not authorized" deb yiqilsa, yangi sessiya kerak:

```powershell
$env:TG_API_ID="..."; $env:TG_API_HASH="..."
$env:USE_PROXY=1; $env:PROXY_PORT=10808     # Telegram bloklangan tarmoqda
.\venv\Scripts\python.exe export_session.py --fresh
```

Hosil bo'lgan `session_string.txt` ichidagini `TG_SESSION_STRING` secret'iga qo'ying va
faylni o'chiring. Bu sessiyani **faqat CI'da** ishlating va Telegram → Sozlamalar →
Qurilmalar ro'yxatidagi "Telethon" seansini o'chirmang.

Kanallar admin panelidan boshqariladi; quvur bazadagi `channels` jadvalidan faol kanallarni oladi.
Baza sozlanmagan, jadval yo'q, o'qishda xato yoki faol kanallar ro'yxati bo'sh bo'lsa,
`config.CHANNELS` zaxira ro'yxati ishlatiladi.

## Testlar

`tests/api` kirish tizimi, admin amallari va Mini App API'ni lokal Postgres bilan tekshiradi.
Testlar uchun alohida, bo'sh Postgres bazasidan foydalaning: jadvallar qayta yaratiladi.
`pip install -r requirements-dev.txt` bilan test paketlarini o'rnating.
`TEST_DATABASE_URL` ni shu bazaning ulanish manziliga o'rnating.
Keyin `python -m pytest -q tests/api` buyrug'ini ishga tushiring.
`TEST_DATABASE_URL` berilmasa, test moduli o'tkazib yuboriladi.
GitHub Actions `app/`, `tests/`, ildizdagi `.py` fayllar, `requirements.txt`, `requirements-dev.txt`
yoki `.github/workflows/tests.yml` o'zgargan push va pull request'larda testlarni ishga tushiradi.
`tests/pipeline` indeks formulalari va kun hamda davrlarni yakunlash qoidalarini tekshiradi.
Ularni lokal ishga tushirish: `python -m pytest -q tests/pipeline`.
