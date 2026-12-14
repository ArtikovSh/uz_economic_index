# Metodologiya — O'zbekiston Iqtisodiy Yangiliklar Indeksi (v4)

Bu hujjat indeks qanday hisoblanishini, ma'lumot qanday saqlanishini va cheklovlarni
bayon qiladi. v4 da indeks **oddiy sanoq** bilan hisoblanadi: vazn yo'q,
normallashtirish yo'q. Ma'lumot ikki jadvalda saqlanadi va ularga yangi qatorlar
faqat qo'shiladi.

---

## 1. Ikki indeks

Har qanday davr (kun, hafta, oy, chorak, yil) uchun **barcha kanallar birga**:

| Belgi | Ma'nosi |
|-------|---------|
| `reklama emas` | reklama bo'lmagan xabarlar soni |
| `iqtisodiy` | reklama emas **va** O'zbekiston iqtisodiyotiga oid xabarlar (dayjest va xorijiy-makro emas) |
| `ijobiy`, `salbiy` | iqtisodiy xabarlar ichida ohangi ijobiy yoki salbiy bo'lganlari |

$$EAI = 100\cdot\frac{\text{iqtisodiy}}{\text{reklama emas}}\qquad
ESI = 100\cdot\frac{\text{ijobiy}-\text{salbiy}}{\text{iqtisodiy}}$$

- **EAI** (Economic Attention Index) — reklama bo'lmagan yangiliklarning necha foizi
  O'zbekiston iqtisodiyotiga oid. Shkala 0–100%.
- **ESI** (Economic Sentiment Index) — balans: ijobiy xabarlar salbiylardan necha foiz
  punkt ko'p. Shkala −100…+100, 0 = neytral. Biznes va iste'molchi so'rovnomalaridagi
  balans ko'rsatkichi ham shunday hisoblanadi (Yevrokomissiya; Pesaran va Weale, 2006).

**Misol:** kunda 140 ta reklama bo'lmagan xabar, ulardan 73 tasi iqtisodiy (40 ijobiy,
21 neytral, 12 salbiy). EAI = 73/140 = **52.1%**, ESI = 100·(40−12)/73 = **+38**.

Hafta, oy, chorak va yil indekslari shu formulalar bilan butun davrdagi xabarlar
soni bo'yicha hisoblanadi, kunlik qiymatlarning o'rtachasi emas.

---

## 2. Xabarlarni yig'ish

- **Kanallar:** umumiy va biznes/iqtisod media. Ro'yxatni admin Mini App'da boshqaradi
  (`channels` jadvali); qo'shilgan yoki to'xtatilgan kanal keyingi kunlik yig'imdan
  kuchga kiradi, yakunlangan kunlar o'zgarmaydi. Baza ishlamasa `config.CHANNELS`
  zaxira ro'yxati ishlatiladi.
- **Bir kun — bir run:** run har kuni Toshkent vaqti bilan **05:00** da boshlanadi va
  **kechagi** to'liq kunni yig'adi. Masalan, 2-dekabr 05:00 dagi run 1-dekabr
  postlarini (00:00:00–23:59:59) yig'adi. Ertalab 09:00 dagi xulosa shu kun bo'yicha keladi.
  (2026-12-02 gacha run 00:05 da 2 kun oldingi kunni yig'ardi.)
- **Ko'rishlar ikki marta o'lchanadi:** post yig'ilganda va ertasi kungi run'da yana bir
  marta. 2-dekabr 05:00 dagi run 30-noyabr postlarini qayta o'qiydi va ularning ko'rishlari
  va forward'larini yangilaydi: kecha joylangan post 05:00 da hali bir necha soatlik
  bo'ladi, bir kundan keyin esa uning ko'rishlari yakuniy darajaga ancha yaqin. Post topilmasa
  (o'chirilgan bo'lsa), eski son qoladi; son hech qachon kamaymaydi. Postning matni va
  belgilari o'zgarmaydi. Ko'rishlar indeks hisobida ishlatilmaydi, shuning uchun indeks ham
  o'zgarmaydi; ular faqat "eng ko'p ko'rilgan" tartibi va Xabarlar jadvali uchun kerak.
  `scraped_at` birinchi o'lchov vaqti bo'lib qoladi.
- **Zaxira run (07:00)** faqat birinchi run yig'a olmagan kanallarni yig'adi.
- **Tushib qolgan kunlar avtomatik to'ldiriladi.** Server ishlamay qolsa yoki run
  muvaffaqiyatsiz bo'lsa, keyingi run kechagi kundan oldin oxirgi yakunlangan kundan keyingi
  kunlarni tekshiradi va yig'ilmagan kanal-kunlarni yig'adi, ko'pi bilan 31 kun orqaga.
  Kunlar sana tartibida yakunlanadi, shuning uchun bo'shliq qolmaydi. Undan eski kunlar
  `history` workflow'i bilan yig'iladi. Indeks postlar sonidan hisoblanadi, shuning uchun
  kech yig'ish uni o'zgartirmaydi. Qo'lda yig'ish ham mumkin (workflow'da `backfill_days`).
- Telegram sessiyasi yig'ishdan oldin tekshiriladi. Biror muammo bo'lsa, bot
  administratorga xabar yuboradi.

---

## 3. Tasniflash — OpenAI (`llm_classifier.py`, `prompts.py`)

Har bir post bir marta belgilanadi (belgi versiyasi `v10`: transportning kundalik ishi,
xavfsizligi va qulayligi — ish vaqti va bayram jadvallari, bayram uchun qo'shimcha reyslar,
shahar ichidagi avtobus yo'nalishlari, texnik ko'rik, to'siqlar, konditsioner, chiptasiz
yo'lovchilar — iqtisodiy emas; chegara postlari ish tartibi tashqi savdo; `v9`: yangi "transport" mavzusi —
poyezd, avia, avtobus, metro, yo'nalishlar, aeroport va vokzallar, yuk tashish va tranzit;
`v8`: ob-havo sabab transport
o'zgarishlari, mudofaa va davlat organlari kadrlari iqtisodiy emas, kompaniya va davlat
korxonalari rahbariyatiga tayinlov iqtisodiy; oltin va mis narxi eksport sifatida; soliq
tushumining o'sishi soliq oshishi emas; salomatlik va uy-ro'zg'or mahsulotlari reklama;
`v7`: reklama va iqtisodiy filtr aniqlashtirildi, heshteg va yorliq sarlavha bo'lmaydi;
`v6`: reja va kelishuvlar ohangi hisoblanadi). Qoida o'zgarganda tarix bitta versiyaga keltiriladi (`rebuild.py`, workflow'da
`rebuild`): eski versiyadagi postlar qayta belgilanadi (joriy versiyadagilariga tegilmaydi,
ular uchun qayta pul to'lanmaydi), Xabarlar va Indekslar jadvallari, baza va Sheets qaytadan
yoziladi. Run to'xtab qolsa, olingan belgilar `data/relabel.csv` da qoladi va keyingi run
ulardan davom etadi. Bu jadvallar o'zgarmasligi qoidasidan birinchi istisno.

Ikkinchi istisno — **qo'lda tuzatish** (`corrections.py`, workflow'da `correct`). Model metodologiyaga
zid belgi qo'ygan yakunlangan post egasining qarori bilan tuzatiladi. Har bir yozuvda post,
o'zgaradigan maydon, sabab va tuzatilayotgan belgi versiyasi ko'rsatiladi. `correct.py` belgini
o'zgartiradi va faqat shu kunni o'z ichiga olgan e'lon qilingan indeks qatorlarini (kun, hafta, oy,
chorak, yil) qayta hisoblaydi; boshqa qatorlar va izohlar o'zgarmaydi, baza va Sheets yangilanadi.
Tuzatilgan post o'z versiyasini saqlaydi, modeli esa `:qo'lda` belgisini oladi (masalan,
`gpt-6-luna:qo'lda`). Post yangi versiyadagi qoidalar bilan qayta belgilansa, tuzatish endi
qo'llanmaydi — yangi qoida uni o'zi to'g'ri belgilashi kerak; `rebuild.py` va `history.py` jadvalni
qayta yozganda joriy versiyadagi tuzatishlarni yana qo'llaydi. Birinchi tuzatish (2026-11-30):
28-noyabrdagi besh post — "noqonuniy ishlagan xorijliklarga jarima va deportatsiya" −0.4 dan +0.4
ga (qonun buzganlarga qarshi chora, mahalliy mehnat bozorini himoya qiladi).

Postlarni OpenAI belgilaydi: `gpt-6-luna`, u ishlamasa `gpt-5-mini`. Javob qat'iy JSON sxema
bo'yicha olinadi, OpenAI postlarni saqlamaydi (`store: false`). Reasoning rejimi `high`
(2026-12-14 dan; avval `low`): 3–7 dekabrning to'liq qo'lda tekshiruvida u indeksni o'zgartiradigan
28 ta xatodan 21 tasini to'g'ri belgiladi, `low` 16 tasini, to'g'ri belgilarni esa ko'proq buzmadi
(`eval/REVIEW.md`). Qoidalar o'zgarmagan, shuning uchun belgi versiyasi o'sha-o'sha qoladi.

Prompt modelni indeks belgilarni ishlatadigan tartibda yuritadi: reklama → dayjest →
iqtisodiy → xorijiy → mavzu → sentiment → sarlavha.

| Maydon | Ma'nosi |
|--------|---------|
| `is_ad` | mahsulot yoki brend reklamasi, advertorial ("biz", "мы"), kanal "Reklama" deb belgilagan post. Salomatlik, kuch-quvvat, vazn, og'riq, go'zallik vositalari va uy yoki avtomobil uchun tovarlar narx, buyurtma, havola yoki telefon bilan taklif qilinsa — qanday yozilganidan qat'i nazar reklama. Reklama emas: kompaniya haqidagi tahririyat yangiligi, loyiha narxi yoki sotuvi tilga olingan oddiy yangilik, kanalning o'z posti yoki obunasini targ'ib qilishi, hech narsa sotmaydigan "yaqinlarga ulashing" degan foydali ma'lumot |
| `is_digest` | bitta postda bir-biriga bog'liq bo'lmagan bir nechta yangilik |
| `economic` | postning asosiy mavzusi iqtisodiy (qaysi mamlakat haqida bo'lishidan qat'i nazar). Iqtisodiy emas: vazirlik, hokimlik, soliq va bojxona organlari va boshqa davlat organlarining tuzilmasi, kadrlari va tayinlovlari; O'zbekistonning chet eldagi qurilishi, yordami va diplomatiya; mudofaa va armiya; maishiy maslahatlar (sog'liq, avtomobil, qurilish materiallari, uy-ro'zg'or); ob-havo, avariya yoki ta'mirlash sabab yo'l, dovon, aeroport yopilishi, reyslar kechikishi yoki burilishi, tirbandlik, yo'l qoidalari va jarimalari (gaz, elektr, suv ta'minoti uzilishi iqtisodiy bo'lib qoladi). Kompaniya, bank va davlat korxonalari rahbariyatiga tayinlov — iqtisodiy (business), ohangi 0 |
| `is_foreign` | voqea O'zbekistondan tashqarida va unda O'zbekiston tomoni yo'q |
| `topic` | 11 kategoriyadan biri yoki `non_economic` (pastda) |
| `sentiment` | O'zbekiston iqtisodiyoti, aholisi va biznesi uchun yaxshi yoki yomon yangilikmi (−1…+1) |
| `headline` | postning o'z sarlavhasi; yo'q bo'lsa model yozadi. Heshteg, kanal shiori va yorliq ("#Тезкор", "Диққат") sarlavha emas |

Indeksdagi iqtisodiy post = reklama emas **va** `economic` **va** dayjest emas **va**
xorijiy emas.

**Mavzular:** narx va inflatsiya, valyuta kursi, byudjet va soliq, tashqi savdo,
makroiqtisodiyot, **Markaziy bank**, bank va moliya, mehnat va daromad, energetika,
biznes, transport (`v9` dan), qurilish. Temir yo'l, metro, aeroport va vokzal qurilishi ham
transport; uy-joy, ko'chmas mulk, yo'l va ko'priklar — qurilish. O'zbekiston Markaziy bankining qarori, bayonoti, prognozi yoki
qoidasi haqidagi post — inflyatsiya, kurs yoki banklar haqida bo'lsa ham — `central_bank`.
Kunlik rasmiy kurs xabari va Markaziy bank ma'lumotiga shunchaki tayangan yangilik o'z
mavzusida qoladi (`currency_fx`, `banking_finance`, ...). Mavzu indeks formulasiga
kirmaydi; u mavzular kesimi uchun ishlatiladi (`v5` belgilaridan boshlab).

**Bitta mavzu (`v6`):** har post bitta mavzu oladi — sarlavha va asosiy fakt qaysi mavzu haqida
bo'lsa, o'sha. Sarlavhaning o'zi bir nechta mavzuni birlashtirsa, tartib: Markaziy bank qarori →
narx yoki tarif darajasining o'zgarishi (narx va inflatsiya) → soliq, boj, byudjet → ish haqi,
pensiya, ish vaqti va bandlik → asosiy fakt sodir bo'lgan soha. Ohang shu mavzu nuqtai nazaridan
baholanadi: postdagi boshqa choralar ishorani o'zgartirmaydi.

**Ohang:** sentiment > +0.15 bo'lsa ijobiy, < −0.15 bo'lsa salbiy, qolgani neytral.

Sentiment qoidalari (indeksda faqat yo'nalish ishlatiladi; `v6` dan boshlab):
- Xabarning **ohangi** baholanadi: voqea sodir bo'lganmi, bo'layaptimi yoki faqat
  rejalashtirilgan, taklif qilingan, kutilayotgan yoki kelishilganmi — farqi yo'q.
- Uchrashuv, muzokara, tashrif, forum, memorandum, hamkorlik va investitsiya kelishuvlari,
  "X mlrd dollarlik kelishuvlar", reja, strategiya, maqsad va prognozlar ham iqtisodiy
  ohangi aniq bo'lsa belgilanadi: yangi investitsiya, loyiha, ishlab chiqarish, ish o'rni,
  eksport, savdo yoki hamkorlik kengayishi, o'sish maqsadi, yaxshi prognoz — ijobiy;
  kutilayotgan narx, tarif yoki soliq oshishi, imtiyoz qisqarishi, yomon prognoz, yopilish,
  bekor qilingan kelishuv — salbiy.
- Narx, tarif, inflyatsiya, soliq, boj, yig'im yoki jarima oshsa — salbiy, tushsa — ijobiy.
- YaIM, ishlab chiqarish, eksport, investitsiya, turistlar, ish o'rinlari, maosh yoki pensiya
  oshsa — ijobiy, kamaysa — salbiy.
- So'm mustahkamlansa (dollar kursi tushsa) — ijobiy, zaiflashsa — salbiy. Bu qoida
  Markaziy bankning kunlik kurs postlariga ham tegishli.
- Oltin va mis — O'zbekistonning asosiy eksporti, iste'mol tovari emas: narxi oshsa —
  ijobiy, tushsa — salbiy (jahon narxi ham, so'mdagi oltin quyma narxi ham; mavzusi
  "tashqi savdo"). O'zbekiston tilga olinmagan jahon narxi posti — xorijiy.
- Soliq oshishi — stavka oshishi yoki yangi soliq, boj, yig'im. Soliq yoki bojxona
  tushumining o'sishi (kompaniyalar ko'proq to'lagani, byudjet daromadi rejadan oshgani)
  soliq oshishi emas — ijobiy.
- Asosiy stavka pasaysa — ijobiy, oshsa — salbiy, o'zgarmasa — 0.
- Imtiyoz, subsidiya yoki soddalashtirish — ijobiy. Tanqislik, elektr o'chishi, taqiq,
  ishdan bo'shatish yoki bankrotlik — salbiy.
- Faqat aniq iqtisodiy ohangi yo'q xabar **0** oladi: iqtisodiy mazmuni aytilmagan
  protokol uchrashuvi, tayinlov, yubiley, mukofot, reyting, tartib tushuntirishi,
  yo'nalishi aniq bo'lmagan statistika.
- Aralash yangilikda sarlavha va asosiy fakt hal qiladi. Inkor hisobga olinadi.

**Belgi boshqa postga tushmaydi:** model har bir javobni post raqami (`id`) bilan qaytaradi.
Raqamlar so'ralganiga mos kelmasa, javob rad etiladi va partiya ikkiga bo'linib qayta
yuboriladi. Har bir post modelga kanal nomi bilan birga yuboriladi.

**Reklama filtri:** kanal o'zi reklama deb belgilagan post (`(реклама)`,
`на правах рекламы`, `#реклама` yoki oxirgi so'z sifatidagi `Reklama`/`Реклама`)
model javobidan qat'i nazar reklama hisoblanadi.

**Zaxira klassifikator yo'q:**
- Model javob bermasa yoki kvota tugasa, post kutib turadi va keyingi run'da qayta
  yuboriladi.
- Vaqtinchalik xatolarda (HTTP 429, 5xx, timeout) tizim pauza qilib qayta urinadi.
- Ketma-ket uch partiya o'tmasa, run'ning belgilash bosqichi to'xtaydi.
- Run birorta ham postni belgilay olmasa va sabab kunlik kvota bo'lmasa, bot ogohlantiradi.
- Model bitta postni ikki xil run'da ham belgilay olmasa, u iqtisodiy emas deb saqlanadi
  (`label_model` oxirida `:unlabelled` belgisi qo'yiladi). Shunday qilib bitta post keyingi
  kunlarni to'xtatib qo'ymaydi.

Har bir belgi uni bergan modelni (`label_model`) va versiyasini (`label_version`) saqlaydi.

**Kvota va narx:**
- Bitta so'rovda 25 ta post yuboriladi: javob tezroq keladi va so'rov vaqt chegarasiga tushmaydi.
- OpenAI pullik, kunlik limiti yo'q. `gpt-6-luna` narxi 1M token uchun $0.10
  (kirish) va $0.50 (chiqish). Kuniga ~150 post uchun xarajat oyiga taxminan bir dollar.
- Kunlik oqim ~150 post, ya'ni 3–4 so'rov.
- OpenAI'ga bir vaqtda 4 tagacha so'rov yuboriladi, bitta run'da 240 tagacha (6 000 post),
  shuning uchun to'liq qayta belgilash bitta tunda tugaydi.

**Nazorat to'plami:**
- `gold_set.py` da 27 ta haqiqiy post va ularning kutilgan natijasi saqlanadi: reklama,
  boshqa, iqtisodiy-ijobiy, neytral yoki salbiy.
- `check` workflow ularni ishlatilayotgan modelga yuboradi va nechtasi to'g'ri ekanini
  botga yozadi. 85% va undan ko'p to'g'ri bo'lsa, natija ✅.
- `eval` workflow kattaroq namunani (26 + 174 post) belgilaydi va natijani `eval/`
  papkasiga yozadi, shunda belgilarni qo'lda ko'rib chiqish mumkin. OpenAI'da `low` va
  `medium` reasoning rejimlari solishtiriladi. `review` kiritmasi bilan esa reasoning rejimlari
  to'liq qo'lda tekshiruvga (masalan `eval/review_2026-12-03_07.csv`) qarab solishtiriladi.

---

## 4. Saqlash — ikki jadval, faqat qo'shish

| Fayl | Jadval | Mazmuni |
|------|--------|---------|
| `data/messages.csv` | **Xabarlar** | har bir post: matn, sana, ko'rishlar, forward'lar, model belgilari va indeks bayroqlari (`nonad`, `econ`, `tone`) |
| `data/indices.csv` | **Indekslar** | har bir yopilgan davr uchun bitta qator: `period_type` (kun / hafta / oy / chorak / yil), sanoqlar, EAI, ESI, izoh |
| `data/pending.csv` | — | yig'ilgan, lekin kuni hali yakunlanmagan postlar (odatda bo'sh) |

**Qatorlar qachon qo'shiladi:**
- **Kun yakunlanadi**, qachonki uning barcha postlari belgilangan bo'lsa **va** barcha
  kanallar yig'ilgan bo'lsa (yoki quvur keyingi kunga o'tgan bo'lsa — unda kun
  "yig'ilmagan kanal" izohi bilan yopiladi). Xatosiz tekshirilgan, lekin o'sha kuni post
  bermagan kanal ham yig'ilgan hisoblanadi (`data/checked.csv`), shuning uchun kam post beradigan
  kanal kunni ushlab turmaydi; yig'ishda xato bergan kanal esa kunni kutdiradi.
- Yakunlangan kunning postlari "Xabarlar"ga, kun qatori esa "Indekslar"ga qo'shiladi.
- Kunlar faqat sana tartibida yakunlanadi: oldingi kun ochiq turgan bo'lsa, keyingisi kutadi.
- **Hafta, oy, chorak va yil qatori** davrning oxirgi kuni yakunlanganda qo'shiladi
  (yoki davrga boshqa ma'lumot kelmasligi aniq bo'lganda).

**Qo'shilgan qator hech qachon o'zgartirilmaydi.** E'lon qilingan qiymatlar qayta
ko'rib chiqilmaydi. Prompt kelajakda o'zgartirilsa, yangi qoida faqat yangi postlarga
qo'llanadi; butun tarixni qayta hisoblash alohida qaror bilan qilinadi.

Jadvallar Google Sheets'ga ("Indekslar", "Xabarlar", "Info"), Excel hisobotga va
Supabase'ga (bot va Mini App uchun) ko'chiriladi.

---

## 5. Natijalarni o'qish

- **EAI = 52.1%** — reklama bo'lmagan xabarlarning yarmidan ko'pi iqtisodiy.
- **ESI = +38** — iqtisodiy xabarlar orasida ijobiylari salbiylaridan 38 foiz punkt ko'p.
  **ESI = −10** — salbiylari ko'proq.
- **Kunlik qiymat** kuniga ~140 ta reklama bo'lmagan va ~60 ta iqtisodiy xabarga tayanadi.
  Shuning uchun uning tasodifiy tebranishi katta: 90% ishonch oralig'i EAI uchun taxminan
  ±7, ESI uchun ±15 punkt. Haftalik qatorda bu ±3 va ±6 punktga tushadi. Trendni haftalik
  va oylik qatorlardan kuzatish ishonchliroq.
- `kunlar` / `kunlar (jami)` — davrning necha kuni yig'ilgani. `izoh` — yig'ilmagan
  kanal yoki ma'lumotsiz kunlar.

---

## 6. Cheklovlar

1. **Kanal tarkibi:** indeks barcha kanallar bo'yicha birga hisoblanadi. Shuning uchun
   ko'p post yozadigan kanal (masalan, @uzdaily — postlarning ~37%) natijaga ko'proq
   ta'sir qiladi. Kanallar soni yoki faolligi o'zgarsa, indeks ham o'zgaradi.
2. **LLM aniqligi** hali inson belgilagan etalon to'plamda o'lchanmagan.
3. **Kunlik shovqin:** kichik tanlanma tufayli kundan-kunga o'zgarishlarni ehtiyotkorlik
   bilan talqin qilish kerak.
4. **Sabab-oqibat emas:** indeks yangiliklardagi aks-sadoni o'lchaydi, iqtisodiy voqelikni emas.

---

## 7. Manbalar

1. Baker, Bloom, Davis (2016). *Measuring Economic Policy Uncertainty*. QJE — maqolalar ulushi (EAI g'oyasi).
2. European Commission. *The Joint Harmonised EU Programme of Business and Consumer Surveys: User Guide* — balans ko'rsatkichi.
3. Pesaran, Weale (2006). *Survey Expectations*. Handbook of Economic Forecasting — balans statistikasi.
4. Shapiro, Sudhof, Wilson (2022). *Measuring News Sentiment*. J. of Econometrics.
