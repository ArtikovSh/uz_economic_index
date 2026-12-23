"""
The bot's words and messages in three languages (uz / ru / en), its own tables, and the data
behind the daily and weekly summaries. Telegram calls stay in index.py; functions here only read
the database (through `q`, as in _auth.py) and build text and keyboards.

Icons: after /setup has created the bot's custom emoji sets (_botsetup.py) and checked that the
bot may use them (its owner has Telegram Premium), `em` maps icon names to custom emoji ids.
Without them messages carry no icons at all, never plain emoji.
"""
import re
from datetime import date, timedelta
from html import escape, unescape

BRAND = "Sentiment Monitor"                        # bot name and message header in every language
LANGS = ("uz", "ru", "en")
LANG_NAMES = {"uz": "O‘zbekcha", "ru": "Русский", "en": "English"}

SCHEMA = """
create table if not exists bot_users (
    telegram_id   bigint primary key,
    lang          text check (lang in ('uz','ru','en')),
    digest        boolean not null default true,
    digest_day    date,                 -- last daily summary sent
    digest_week   date,                 -- start of the last weekly summary sent
    blocked_bot   boolean not null default false,
    started_at    timestamptz not null default now()
);
create table if not exists bot_settings (
    key        text primary key,
    value      jsonb not null,
    changed_at timestamptz not null default now()
);
create table if not exists bot_cards (     -- Telegram file id of each rendered card, uploaded once
    kind       text not null,
    period     text not null,
    lang       text not null,
    file_id    text not null,
    created_at timestamptz not null default now(),
    primary key (kind, period, lang)
);
alter table bot_users add column if not exists board_mid bigint;   -- the board widget's message
alter table bot_users add column if not exists board_key text;     -- its role and language ('analyst:uz')
alter table bot_users    enable row level security;
alter table bot_settings enable row level security;
alter table bot_cards    enable row level security;
"""

# ------------------------------------------------------------------ texts ---
T = {
    "uz": {
        "brand_tag": "O‘zbekiston iqtisodiy yangiliklar indeksi",
        "f_name": "Ism-familiya", "f_org": "Departament", "f_tg": "Telegram", "f_reason": "Sabab",
        "f_time": "Vaqt", "f_device": "Qurilma",
        "about": "Har kuni E’tibor (EAI) va Kayfiyat (ESI) ko‘rsatkichlari, mavzular va asosiy xabarlar.",
        "pick": "Tilni tanlang\nВыберите язык\nChoose a language",
        "login_title": "Kirish",
        "login_text": "Bot va dashboard faqat ruxsat berilgan foydalanuvchilar uchun. "
                      "Ruxsat so‘rang: administrator tasdiqlagach, shu yerga xabar keladi.",
        "login_note": "Login va parol kerak emas.",
        "login_btn": "Ruxsat so‘rash",
        "back_title": "Hisobdan chiqqansiz",
        "back_text": "Qaytish uchun tugmani bosing. Login va parol kerak emas.", "back_btn": "Qayta kirish",
        "wait_title": "So‘rovingiz ko‘rib chiqilmoqda",
        "wait_text": "Administrator ruxsat bergach, shu yerga xabar keladi.",
        "blocked_title": "Hisob bloklangan",
        "blocked_text": "Kirish uchun administratorga murojaat qiling.",
        "expired_title": "Kirish muddati tugagan",
        "expired_text": "Muddatni uzaytirish uchun administratorga murojaat qiling.",
        "contact_btn": "Administratorga murojaat",
        "activated": "Hisob faollashtirildi", "access_given": "Ruxsat berildi",
        "lang_ask": "Til / Язык / Language",
        "invite_have": "Siz allaqachon kirgansiz. Havola ishlatilmadi: u yangi foydalanuvchi uchun.",
        "invite_bad_title": "Havola ishlamaydi",
        "invite_bad_text": "Havola ishlatilgan yoki muddati o‘tgan. Administratordan yangi havola oling "
                           "yoki ruxsat so‘rang.",
        "invite_used": "Taklif qabul qilindi", "f_role": "Rol",
        "morning": "Kunlik xulosa har kuni ertalab shu yerga keladi.",
        "login_role": "Login: {login}\nRol: {role}",
        "today": "Kunlik xulosa", "week": "Haftalik xulosa", "topics": "Mavzular", "top": "Asosiy xabarlar",
        "today_s": "Kunlik", "week_s": "Haftalik", "top_s": "Xabarlar",
        "app": "Dashboard", "open_app": "Dashboardni ochish", "admin_btn": "Admin paneli",
        "requests_btn": "Murojaatlarni ochish",
        "daily_title": "Kunlik xulosa · {d}", "weekly_title": "Haftalik xulosa · {d}",
        "eai": "E’tibor (EAI)", "esi": "Kayfiyat (ESI)", "pp": "f.b.",
        "econ_day": "Iqtisodiy xabarlar: {e} / {n}\nKanallar: {c} / {t}",
        "econ_week": "Iqtisodiy xabarlar: {e} / {n}\nKunlar: {d} / {t}",
        "topics_day": "Kun mavzulari: {x}", "topics_week": "Hafta mavzulari: {x}",
        "lifted": "ESI ni ko‘targan: {x}", "pulled": "ESI ni tushirgan: {x}",
        "topics_title": "Mavzular · {d}", "topics_sub": "{n} ta iqtisodiy xabar",
        "top_title": "Asosiy xabarlar · {d}",
        "tone": {"pos": "ijobiy", "neu": "neytral", "neg": "salbiy"},
        "no_data": "Hozircha ma’lumot yo‘q.", "no_posts": "Bu kun uchun iqtisodiy xabar yo‘q.",
        "me_title": "Hisobim", "me_owner": "Admin (bot egasi)", "me_login": "Login: {x}", "me_role": "Rol: {x}",
        "me_until": "Amal qiladi: {x} gacha", "me_forever": "Amal qiladi: muddatsiz",
        "digest_on": "Kunlik xulosa: yoqilgan", "digest_off": "Kunlik xulosa: o‘chirilgan",
        "digest_turn_off": "Kunlik xulosani o‘chirish", "digest_turn_on": "Kunlik xulosani yoqish",
        "digest_done_on": "Kunlik xulosa yoqildi", "digest_done_off": "Kunlik xulosa o‘chirildi",
        "lang_btn": "Tilni o‘zgartirish", "lang_title": "Til", "logout_btn": "Hisobdan chiqish",
        "logout_ask": "Hisobdan chiqasizmi? Keyin bitta tugma bilan qayta kirasiz.",
        "logout_yes": "Chiqish", "cancel": "Bekor qilish",
        "owner_stays": "Bot egasi hisobdan chiqmaydi.",
        "help": "<b>Buyruqlar</b>\n/today — kunlik xulosa\n/week — haftalik xulosa\n/topics — kun mavzulari\n"
                "/top — asosiy xabarlar\n/app — dashboard\n/me — hisobim\n/lang — til\n/help — yordam",
        "unknown": "Buyruq tushunilmadi. Buyruqlar ro‘yxati: /help",
        "admin_moved": "Foydalanuvchilar va murojaatlar admin panelida boshqariladi.",
        "new_request": "Yangi murojaat",
        "web_title": "Brauzerdan kirish",
        "web_pick": "Saytda ko‘rinib turgan raqamni bosing.",
        "web_pick_note": "Saytni hozir o‘zingiz ochmagan bo‘lsangiz, «Bu men emasman» tugmasini bosing.",
        "web_not_me": "Bu men emasman",
        "web_signed_in": "Brauzerdan kirdingiz", "web_back": "Saytga qayting, u o‘zi ochiladi.",
        "web_wrong": "Raqam mos kelmadi, kirish bekor qilindi. Saytda yangi kod oling va qayta urinib ko‘ring.",
        "web_refused": "Kirish rad etildi. Hisobingizga hech kim kirmadi.",
        "web_gone": "Bu havola endi ishlamaydi. Saytda yangi kod oling.",
        "web_off_btn": "Brauzerdan chiqish",
        "web_ended": "Barcha brauzer seanslari yopildi.",
        "rejected": "Kirish so‘rovingiz rad etildi.",
        "no_app": "Mini App hali ulanmagan.",
        "roles": {"admin": "Admin", "analyst": "Analitik", "economist": "Iqtisodchi", "leader": "Rahbariyat"},
        "view_btn": "Ko‘rinish: {x}", "view_title": "Qaysi rol ko‘zi bilan ko‘rasiz?",
        "view_note": "Bot va Mini App o‘sha rol foydalanuvchisiga qanday ko‘rinsa, shunday ko‘rinadi. Huquqlaringiz o‘zgarmaydi, qaytish: /me.",
        "view_done": "Ko‘rinish: {x}",
        "reasons": {"access": "Kirish olish", "reset": "Parolni tiklash", "other": "Boshqa"},
        "months": ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr",
                   "oktabr", "noyabr", "dekabr"],
        "topic_names": {
            "prices_inflation": "Narx va inflatsiya", "currency_fx": "Valyuta kursi", "fiscal": "Byudjet va soliq",
            "trade": "Tashqi savdo", "macro": "Makroiqtisodiyot", "central_bank": "Markaziy bank",
            "banking_finance": "Bank va moliya", "labour_income": "Mehnat va daromad", "energy_utility": "Energetika",
            "business": "Biznes", "transport": "Transport", "construction_realty": "Qurilish"},
        "cmd": {"today": "Kunlik xulosa", "week": "Haftalik xulosa", "topics": "Kun mavzulari",
                "top": "Asosiy xabarlar", "app": "Dashboard", "me": "Hisobim", "lang": "Til", "help": "Yordam",
                "setup": "Bot sozlamalari"},
        "description": "📊 O‘zbekiston iqtisodiy yangiliklarining kundalik monitoringi.\n\n"
                       "🔍 Yetakchi Telegram kanallaridagi har bir xabar tahlil qilinadi va ikki ko‘rsatkichga "
                       "jamlanadi:\n"
                       "🎯 E’tibor (EAI): yangiliklar oqimida iqtisodiyot ulushi\n"
                       "📈 Kayfiyat (ESI): ijobiy va salbiy xabarlar balansi\n\n"
                       "☀️ Har kuni ertalab qisqa xulosa, mavzular va eng ko‘p ko‘rilgan xabarlar.\n"
                       "📱 Batafsil tahlil ilovada.",
        "short": "📊 O‘zbekiston iqtisodiy yangiliklari: kundalik E’tibor (EAI) va Kayfiyat (ESI) indekslari",
    },
    "ru": {
        "brand_tag": "Индекс экономических новостей Узбекистана",
        "f_name": "Имя и фамилия", "f_org": "Департамент", "f_tg": "Telegram", "f_reason": "Причина",
        "f_time": "Время", "f_device": "Устройство",
        "about": "Каждый день — показатели Внимание (EAI) и Настроение (ESI), темы и главные новости.",
        "pick": "Tilni tanlang\nВыберите язык\nChoose a language",
        "login_title": "Вход",
        "login_text": "Бот и дашборд доступны только тем, кому дан доступ. "
                      "Запросите его: когда администратор подтвердит, сообщение придёт сюда.",
        "login_note": "Логин и пароль не нужны.",
        "login_btn": "Запросить доступ",
        "back_title": "Вы вышли из аккаунта",
        "back_text": "Чтобы вернуться, нажмите кнопку. Логин и пароль не нужны.", "back_btn": "Войти снова",
        "wait_title": "Запрос на рассмотрении",
        "wait_text": "Когда администратор даст доступ, сообщение придёт сюда.",
        "blocked_title": "Аккаунт заблокирован",
        "blocked_text": "Чтобы получить доступ, обратитесь к администратору.",
        "expired_title": "Срок доступа истёк",
        "expired_text": "Чтобы продлить доступ, обратитесь к администратору.",
        "contact_btn": "Написать администратору",
        "activated": "Аккаунт активирован", "access_given": "Доступ открыт",
        "lang_ask": "Til / Язык / Language",
        "invite_have": "Вы уже вошли. Ссылка не использована: она для нового пользователя.",
        "invite_bad_title": "Ссылка не работает",
        "invite_bad_text": "Ссылка уже использована или устарела. Попросите у администратора новую "
                           "или запросите доступ.",
        "invite_used": "Приглашение принято", "f_role": "Роль",
        "morning": "Итоги дня будут приходить сюда каждое утро.",
        "login_role": "Логин: {login}\nРоль: {role}",
        "today": "Итоги дня", "week": "Итоги недели", "topics": "Темы", "top": "Главные новости",
        "today_s": "За день", "week_s": "За неделю", "top_s": "Новости",
        "app": "Дашборд", "open_app": "Открыть дашборд", "admin_btn": "Админ-панель",
        "requests_btn": "Открыть обращения",
        "daily_title": "Итоги дня · {d}", "weekly_title": "Итоги недели · {d}",
        "eai": "Внимание (EAI)", "esi": "Настроение (ESI)", "pp": "п.п.",
        "econ_day": "Экономических новостей: {e} из {n}\nКаналов: {c} из {t}",
        "econ_week": "Экономических новостей: {e} из {n}\nДней: {d} из {t}",
        "topics_day": "Темы дня: {x}", "topics_week": "Темы недели: {x}",
        "lifted": "Подняли ESI: {x}", "pulled": "Снизили ESI: {x}",
        "topics_title": "Темы · {d}", "topics_sub": "Экономических новостей: {n}",
        "top_title": "Главные новости · {d}",
        "tone": {"pos": "позитив", "neu": "нейтрально", "neg": "негатив"},
        "no_data": "Данных пока нет.", "no_posts": "За этот день экономических новостей нет.",
        "me_title": "Мой аккаунт", "me_owner": "Админ (владелец бота)", "me_login": "Логин: {x}",
        "me_role": "Роль: {x}", "me_until": "Действует до {x}", "me_forever": "Действует бессрочно",
        "digest_on": "Итоги дня: включены", "digest_off": "Итоги дня: выключены",
        "digest_turn_off": "Выключить итоги дня", "digest_turn_on": "Включить итоги дня",
        "digest_done_on": "Итоги дня включены", "digest_done_off": "Итоги дня выключены",
        "lang_btn": "Сменить язык", "lang_title": "Язык", "logout_btn": "Выйти из аккаунта",
        "logout_ask": "Выйти из аккаунта? Вернуться можно будет одной кнопкой.",
        "logout_yes": "Выйти", "cancel": "Отмена",
        "owner_stays": "Владелец бота не выходит из аккаунта.",
        "help": "<b>Команды</b>\n/today — итоги дня\n/week — итоги недели\n/topics — темы дня\n"
                "/top — главные новости\n/app — дашборд\n/me — мой аккаунт\n/lang — язык\n/help — помощь",
        "unknown": "Команда не распознана. Список команд: /help",
        "admin_moved": "Пользователи и обращения управляются в админ-панели.",
        "new_request": "Новое обращение",
        "web_title": "Вход через браузер",
        "web_pick": "Нажмите число, которое показано на сайте.",
        "web_pick_note": "Если вы сейчас не открывали сайт, нажмите «Это не я».",
        "web_not_me": "Это не я",
        "web_signed_in": "Вы вошли через браузер", "web_back": "Вернитесь на сайт, он откроется сам.",
        "web_wrong": "Число не совпало, вход отменён. Получите на сайте новый код и попробуйте снова.",
        "web_refused": "Вход отклонён. В ваш аккаунт никто не вошёл.",
        "web_gone": "Эта ссылка больше не работает. Получите на сайте новый код.",
        "web_off_btn": "Выйти в браузере",
        "web_ended": "Все сеансы в браузере завершены.",
        "rejected": "Ваш запрос на доступ отклонён.",
        "no_app": "Mini App ещё не подключено.",
        "roles": {"admin": "Админ", "analyst": "Аналитик", "economist": "Экономист", "leader": "Руководство"},
        "view_btn": "Вид: {x}", "view_title": "Глазами какой роли смотреть?",
        "view_note": "Бот и Mini App выглядят так, как их видит пользователь этой роли. Ваши права не меняются, вернуться: /me.",
        "view_done": "Вид: {x}",
        "reasons": {"access": "Получить доступ", "reset": "Сбросить пароль", "other": "Другое"},
        "months": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
                   "октября", "ноября", "декабря"],
        "topic_names": {
            "prices_inflation": "Цены и инфляция", "currency_fx": "Валютный курс", "fiscal": "Бюджет и налоги",
            "trade": "Внешняя торговля", "macro": "Макроэкономика", "central_bank": "Центральный банк",
            "banking_finance": "Банки и финансы", "labour_income": "Труд и доходы", "energy_utility": "Энергетика",
            "business": "Бизнес", "transport": "Транспорт", "construction_realty": "Строительство"},
        "cmd": {"today": "Итоги дня", "week": "Итоги недели", "topics": "Темы дня", "top": "Главные новости",
                "app": "Дашборд", "me": "Мой аккаунт", "lang": "Язык", "help": "Помощь",
                "setup": "Настройка бота"},
        "description": "📊 Ежедневный мониторинг экономических новостей Узбекистана.\n\n"
                       "🔍 Каждое сообщение ведущих Telegram-каналов анализируется и сводится к двум "
                       "показателям:\n"
                       "🎯 Внимание (EAI): доля экономики в новостном потоке\n"
                       "📈 Настроение (ESI): баланс позитивных и негативных новостей\n\n"
                       "☀️ Каждое утро краткие итоги, темы и самые просматриваемые новости.\n"
                       "📱 Подробный анализ в приложении.",
        "short": "📊 Экономические новости Узбекистана: ежедневные индексы Внимание (EAI) и Настроение (ESI)",
    },
    "en": {
        "brand_tag": "Uzbekistan economic news index",
        "f_name": "Full name", "f_org": "Department", "f_tg": "Telegram", "f_reason": "Reason",
        "f_time": "Time", "f_device": "Device",
        "about": "Every day: the Attention (EAI) and Sentiment (ESI) indicators, topics and top posts.",
        "pick": "Tilni tanlang\nВыберите язык\nChoose a language",
        "login_title": "Sign in",
        "login_text": "The bot and dashboard are only for people who have been given access. "
                      "Ask for it: once the administrator approves, a message will arrive here.",
        "login_note": "No login or password is needed.",
        "login_btn": "Ask for access",
        "back_title": "You are signed out",
        "back_text": "Tap the button to come back. No login or password is needed.", "back_btn": "Sign in again",
        "wait_title": "Your request is being reviewed",
        "wait_text": "Once the administrator gives you access, a message will arrive here.",
        "blocked_title": "Account blocked",
        "blocked_text": "Contact the administrator to get access.",
        "expired_title": "Access expired",
        "expired_text": "Contact the administrator to extend your access.",
        "contact_btn": "Contact the administrator",
        "activated": "Account activated", "access_given": "Access granted",
        "lang_ask": "Til / Язык / Language",
        "invite_have": "You are already signed in. The link was not used: it is for a new user.",
        "invite_bad_title": "This link does not work",
        "invite_bad_text": "The link has been used or is too old. Get a new one from the administrator, "
                           "or ask for access.",
        "invite_used": "Invitation accepted", "f_role": "Role",
        "morning": "The daily summary will arrive here every morning.",
        "login_role": "Login: {login}\nRole: {role}",
        "today": "Daily summary", "week": "Weekly summary", "topics": "Topics", "top": "Top posts",
        "today_s": "Daily", "week_s": "Weekly", "top_s": "Top posts",
        "app": "Dashboard", "open_app": "Open dashboard", "admin_btn": "Admin panel",
        "requests_btn": "Open requests",
        "daily_title": "Daily summary · {d}", "weekly_title": "Weekly summary · {d}",
        "eai": "Attention (EAI)", "esi": "Sentiment (ESI)", "pp": "pp",
        "econ_day": "Economic posts: {e} of {n}\nChannels: {c} of {t}",
        "econ_week": "Economic posts: {e} of {n}\nDays: {d} of {t}",
        "topics_day": "Topics of the day: {x}", "topics_week": "Topics of the week: {x}",
        "lifted": "Lifted ESI: {x}", "pulled": "Pulled ESI down: {x}",
        "topics_title": "Topics · {d}", "topics_sub": "Economic posts: {n}",
        "top_title": "Top posts · {d}",
        "tone": {"pos": "positive", "neu": "neutral", "neg": "negative"},
        "no_data": "No data yet.", "no_posts": "No economic posts on this day.",
        "me_title": "My account", "me_owner": "Admin (bot owner)", "me_login": "Login: {x}", "me_role": "Role: {x}",
        "me_until": "Valid until {x}", "me_forever": "Valid with no end date",
        "digest_on": "Daily summary: on", "digest_off": "Daily summary: off",
        "digest_turn_off": "Turn off daily summary", "digest_turn_on": "Turn on daily summary",
        "digest_done_on": "Daily summary turned on", "digest_done_off": "Daily summary turned off",
        "lang_btn": "Change language", "lang_title": "Language", "logout_btn": "Sign out",
        "logout_ask": "Sign out? You can come back with one tap.",
        "logout_yes": "Sign out", "cancel": "Cancel",
        "owner_stays": "The bot owner does not sign out.",
        "help": "<b>Commands</b>\n/today — daily summary\n/week — weekly summary\n/topics — topics of the day\n"
                "/top — top posts\n/app — dashboard\n/me — my account\n/lang — language\n/help — help",
        "unknown": "Command not recognised. List of commands: /help",
        "admin_moved": "Users and requests are managed in the admin panel.",
        "new_request": "New request",
        "web_title": "Browser sign-in",
        "web_pick": "Tap the number shown on the website.",
        "web_pick_note": "If you have not just opened the website yourself, tap “This isn't me”.",
        "web_not_me": "This isn't me",
        "web_signed_in": "You are signed in from a browser", "web_back": "Go back to the website, it opens by itself.",
        "web_wrong": "The number did not match, so the sign-in was cancelled. Get a new code on the website and try again.",
        "web_refused": "Sign-in refused. Nobody got into your account.",
        "web_gone": "This link no longer works. Get a new code on the website.",
        "web_off_btn": "Sign out of the browser",
        "web_ended": "All browser sessions are closed.",
        "rejected": "Your access request was declined.",
        "no_app": "The Mini App is not connected yet.",
        "roles": {"admin": "Admin", "analyst": "Analyst", "economist": "Economist", "leader": "Leadership"},
        "view_btn": "View as: {x}", "view_title": "Which role do you want to see the bot as?",
        "view_note": "The bot and the Mini App look the way a user with that role sees them. Your rights do not change; to come back: /me.",
        "view_done": "View as: {x}",
        "reasons": {"access": "Get access", "reset": "Reset password", "other": "Other"},
        "months": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                   "October", "November", "December"],
        "topic_names": {
            "prices_inflation": "Prices & inflation", "currency_fx": "Exchange rate", "fiscal": "Budget & taxes",
            "trade": "Foreign trade", "macro": "Macroeconomy", "central_bank": "Central bank",
            "banking_finance": "Banking & finance", "labour_income": "Labour & income", "energy_utility": "Energy",
            "business": "Business", "transport": "Transport", "construction_realty": "Construction"},
        "cmd": {"today": "Daily summary", "week": "Weekly summary", "topics": "Topics of the day",
                "top": "Top posts", "app": "Dashboard", "me": "My account", "lang": "Language", "help": "Help",
                "setup": "Bot setup"},
        "description": "📊 Daily monitoring of Uzbekistan's economic news.\n\n"
                       "🔍 Every post from leading Telegram channels is analysed and summed up in two "
                       "indicators:\n"
                       "🎯 Attention (EAI): the economy's share of the news flow\n"
                       "📈 Sentiment (ESI): the balance of positive and negative news\n\n"
                       "☀️ Every morning: a short summary, topics and the most viewed news.\n"
                       "📱 Full analysis in the app.",
        "short": "📊 Uzbekistan's economic news: daily Attention (EAI) and Sentiment (ESI) indices",
    },
}
COMMANDS = ("today", "week", "topics", "top", "app", "me", "lang", "help")

_LEADER_TEXT = {
    "uz": {
        "home_on": "Har kuni 09:00 da kechagi kun xulosasi shu yerga keladi.",
        "home_off": "Ertalabki xabar o'chirilgan; uni ilovadagi Sozlamalarda yoqish mumkin.",
        "home_intro": "Tanlangan kanallardagi iqtisodiy xabarlar kayfiyati — ilovada.",
        "open": "Ilovani ochish", "menu": "Ilova", "more": "Batafsil — ilovada",
        "channels": "{n} ta kanal", "weekly": "O'tgan hafta, {period}",
        "econ": "Iqtisodiy xabarlar: <b>{econ} ta</b> (jami {posts} ta)",
        "tones": "Ohang: ijobiy <b>{pos}%</b>, neytral <b>{neu}%</b>, salbiy <b>{neg}%</b>",
        "title_kun": "Kunlik xulosa", "title_hafta": "Haftalik xulosa",
        "prev_kun": "Oldingi kun", "prev_hafta": "Oldingi hafta", "mood_l": "Kayfiyat", "change_l": "O'zgarish",
        "points": "{x} ball", "none": "xabar yo'q", "channels_l": "Kanallar: {n} ta",
        "mood": "Kayfiyat: <b>{mood}</b>", "no_prior": " ({period}: xabar yo'q)",
        "compare_kun": ", oldingi kunga ({period}, {prior}) nisbatan <b>{change} ball</b>",
        "compare_hafta": ", oldingi haftaga ({period}, {prior}) nisbatan <b>{change} ball</b>",
        "level_kun": ", oldingi kun darajasida", "level_hafta": ", oldingi hafta darajasida",
        "top": "Ko'p yozilgan mavzular: {items}",
        "zero": "Tanlangan mavzular bo'yicha iqtisodiy xabar bo'lmadi.",
        "card_daily": "Kunlik xulosa", "card_tones": "Xabarlar ohangi, ulush, foizda",
        "card_topics": "Mavzular bo'yicha xabarlar, soni", "card_econ": "iqtisodiy xabar",
        "card_total": "(jami {n})", "card_source": "Manba: tanlangan {n} ta Telegram kanalidagi xabarlar asosida hisob-kitoblar.",
    },
    "ru": {
        "home_on": "Каждый день в 09:00 сюда приходит сводка за вчерашний день.",
        "home_off": "Утренняя сводка выключена; её можно включить в Настройках приложения.",
        "home_intro": "Настроение экономических новостей выбранных каналов — в приложении.",
        "open": "Открыть приложение", "menu": "Приложение", "more": "Подробнее — в приложении",
        "channels": "каналов: {n}", "weekly": "Прошлая неделя, {period}",
        "econ": "Экономических новостей: <b>{econ}</b> (всего {posts})",
        "tones": "Тональность: позитивные <b>{pos}%</b>, нейтральные <b>{neu}%</b>, негативные <b>{neg}%</b>",
        "title_kun": "Итоги дня", "title_hafta": "Итоги недели",
        "prev_kun": "Предыдущий день", "prev_hafta": "Предыдущая неделя", "mood_l": "Настроение", "change_l": "Изменение",
        "points": "{x} п.", "none": "новостей нет", "channels_l": "Каналов: {n}",
        "mood": "Настроение: <b>{mood}</b>", "no_prior": " ({period}: новостей нет)",
        "compare_kun": ", к предыдущему дню ({period}, {prior}) <b>{change} п.</b>",
        "compare_hafta": ", к предыдущей неделе ({period}, {prior}) <b>{change} п.</b>",
        "level_kun": ", на уровне предыдущего дня", "level_hafta": ", на уровне предыдущей недели",
        "top": "Популярные темы: {items}",
        "zero": "По выбранным темам экономических новостей не было.",
        "card_daily": "Итоги дня", "card_tones": "Тональность новостей, доля, %",
        "card_topics": "Новости по темам, количество", "card_econ": "экономических новостей",
        "card_total": "(всего {n})", "card_source": "Источник: расчёты по сообщениям {n} выбранных Telegram-каналов.",
    },
    "en": {
        "home_on": "Every day at 09:00 the summary of the previous day arrives here.",
        "home_off": "The morning summary is off; you can turn it on in the app's Settings.",
        "home_intro": "The mood of economic news in your chosen channels — in the app.",
        "open": "Open the app", "menu": "App", "more": "More in the app",
        "channels": "{n} channels", "weekly": "Last week, {period}",
        "econ": "Economic posts: <b>{econ}</b> (total {posts})",
        "tones": "Tone: positive <b>{pos}%</b>, neutral <b>{neu}%</b>, negative <b>{neg}%</b>",
        "title_kun": "Daily summary", "title_hafta": "Weekly summary",
        "prev_kun": "Previous day", "prev_hafta": "Previous week", "mood_l": "Mood", "change_l": "Change",
        "points": "{x} pts", "none": "no posts", "channels_l": "Channels: {n}",
        "mood": "Mood: <b>{mood}</b>", "no_prior": " ({period}: no posts)",
        "compare_kun": ", versus the previous day ({period}, {prior}) <b>{change} pts</b>",
        "compare_hafta": ", versus the previous week ({period}, {prior}) <b>{change} pts</b>",
        "level_kun": ", unchanged from the previous day", "level_hafta": ", unchanged from the previous week",
        "top": "Top topics: {items}",
        "zero": "There were no economic posts in the selected topics.",
        "card_daily": "Daily summary", "card_tones": "Post sentiment, share, %",
        "card_topics": "Posts by topic, number", "card_econ": "economic posts",
        "card_total": "(total {n})", "card_source": "Source: calculations based on posts from {n} selected Telegram channels.",
    },
}
for _lang, _words in _LEADER_TEXT.items():
    T[_lang].update({"leader_" + _key: _value for _key, _value in _words.items()})

_LEADER_WEEKDAYS = {
    "uz": "dushanba seshanba chorshanba payshanba juma shanba yakshanba".split(),
    "ru": "понедельник вторник среда четверг пятница суббота воскресенье".split(),
    "en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
}

# icon name -> fallback emoji Telegram requires next to a custom emoji (never shown when it works)
TILES = {"logo": "📈", "eai": "🎯", "esi": "💬", "news": "📰", "topics": "🗂", "up": "📈", "down": "📉",
         "week": "📅", "user": "👤", "bell": "🔔", "lock": "🔒", "globe": "🌐", "check": "✅",
         "rise": "\u2197\ufe0f", "fall": "\u2198\ufe0f"}
GLYPHS = {"dashboard": "📊", "topics": "🗂", "news": "📰", "week": "📅", "eai": "🎯", "esi": "💬",
          "user": "👤", "globe": "🌐", "bell": "🔔", "login": "🔑", "back": "◀️", "up": "⬆️",
          "down": "⬇️"}


def tr(lang, key, **kw):
    s = T.get(lang, T["uz"]).get(key, T["uz"].get(key, key))
    return s.format(**kw) if kw else s


def ic(em, name):
    """A tile icon before a line, or nothing when the bot has no usable custom emoji."""
    eid = (em or {}).get("t", {}).get(name) if name else None
    return f'<tg-emoji emoji-id="{eid}">{TILES[name]}</tg-emoji> ' if eid else ""


def button(text, em=None, glyph=None, style=None, **action):
    """Inline button; `action` is callback_data=..., web_app={...} or url=... ."""
    b = {"text": text, **action}
    eid = (em or {}).get("g", {}).get(glyph) if glyph else None
    if eid:
        b["icon_custom_emoji_id"] = eid
    if style:
        b["style"] = style
    return b


# --------------------------------------------------------- language --------
def detect(tg_user):
    code = str((tg_user or {}).get("language_code") or "")[:2]
    return code if code in ("ru", "en") else "uz"


def user_row(q, tg_id):
    return q("select * from bot_users where telegram_id=%s", (tg_id,), one=True)


def lang_of(q, tg_user):
    row = user_row(q, tg_user["id"])
    return (row or {}).get("lang") or detect(tg_user)


def set_lang(q, tg_id, lang):
    if lang not in LANGS:
        return False
    q("""insert into bot_users (telegram_id, lang) values (%s, %s)
         on conflict (telegram_id) do update set lang = excluded.lang, blocked_bot = false""", (tg_id, lang))
    return True


def set_digest(q, tg_id, on):
    q("""insert into bot_users (telegram_id, digest) values (%s, %s)
         on conflict (telegram_id) do update set digest=excluded.digest""", (tg_id, on))
    return {"ok": True, "digest": on}


def remember(q, tg_id):
    """First contact: a row with the defaults (daily summary on). Returns whether it was new."""
    row = q("""insert into bot_users (telegram_id) values (%s)
               on conflict (telegram_id) do update set blocked_bot = false
               returning (xmax = 0) as new""", (tg_id,), one=True)
    return bool(row and row["new"])


def toggle_digest(q, tg_id):
    row = q("""insert into bot_users (telegram_id, digest) values (%s, false)
               on conflict (telegram_id) do update set digest = not bot_users.digest
               returning digest""", (tg_id,), one=True)
    return row["digest"]


# ------------------------------------------------------------ formats -------
MINUS = "−"


def num(v, lang, digits=0):
    if v is None:
        return "—"
    s = f"{abs(v):,.{digits}f}"
    if lang != "en":
        s = s.replace(",", " ").replace(".", ",")
    return (MINUS if v < 0 and round(abs(v), digits) else "") + s


def signed(v, lang, digits=1):
    if v is None:
        return "—"
    body = num(abs(v), lang, digits)
    return ("+" if v > 0 and round(v, digits) else MINUS if v < 0 and round(-v, digits) else "") + body


def day_label(d, lang, year=True):
    d = date.fromisoformat(str(d)) if not isinstance(d, date) else d
    m = tr(lang, "months")[d.month - 1]
    s = f"{d.day}-{m}" if lang == "uz" else f"{d.day} {m}"
    return f"{s} {d.year}" if year else s


def range_label(a, b, lang):
    """'21–27-sentabr 2026', '29-sentabr – 5-oktabr 2026' (and the same in ru / en)."""
    a, b = (date.fromisoformat(str(x)) if not isinstance(x, date) else x for x in (a, b))
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}–{day_label(b, lang)}"
    return f"{day_label(a, lang, a.year != b.year)} – {day_label(b, lang)}"


def delta(v, lang, unit="", em=None, tone=False):
    """The change since the previous period, as HTML: '▲ 1,7 f.b.' / '▼ 3,0' / '0,0'. With the
    bot's icons the arrow is a custom emoji: in the text colour for EAI (attention is neither good
    nor bad), teal or orange for ESI (tone=True)."""
    if v is None:
        return ""
    v = round(v, 1)
    arrow = "▲ " if v > 0 else "▼ " if v < 0 else ""
    if v and em:
        key, name = ("t", "rise" if v > 0 else "fall") if tone else ("g", "up" if v > 0 else "down")
        eid = em.get(key, {}).get(name)
        if eid:
            arrow = f'<tg-emoji emoji-id="{eid}">{(TILES if tone else GLYPHS)[name]}</tg-emoji> '
    return f"  {arrow}{num(abs(v), lang, 1)}{(' ' + escape(unit)) if unit else ''}"


def topic_name(lang, key):
    return tr(lang, "topic_names").get(key, key)


def leader_home_text(lang, digest=True):
    return (f"<b>{BRAND}</b>\n" + escape(tr(lang, "leader_home_intro")) + "\n"
            + escape(tr(lang, "leader_home_on" if digest else "leader_home_off")))


def leader_caption(data, lang):
    """A leader's day or week: a title, then one labelled fact per line (never "a · b · c")."""
    start, end, kind = data["start"], data["end"], data["kind"]
    if kind == "kun":
        d = date.fromisoformat(start)
        period = f"{day_label(d, lang, False)}, {_LEADER_WEEKDAYS[lang][d.weekday()]}"
    else:
        period = range_label(start, end, lang)
    head = f"<b>{escape(tr(lang, 'leader_title_' + kind))} · {escape(period)}</b>"
    channels = escape(tr(lang, "leader_channels_l", n=len(data["channels"])))
    if not data["econ"]:
        return "\n".join([head, escape(tr(lang, "leader_zero")), channels])
    lines = [head, f"{escape(tr(lang, 'leader_mood_l'))}: <b>{signed(data['mood'], lang, 0)}</b>"]
    prev = escape(tr(lang, "leader_prev_" + kind))
    if data["previous_mood"] is None:
        lines.append(f"{prev}: {escape(tr(lang, 'leader_none'))}")
    else:
        lines.append(f"{prev}: {signed(data['previous_mood'], lang, 0)}")
        change = tr(lang, "leader_points", x=signed(data["change"], lang, 0) if data["change"] else "0")
        lines.append(f"{escape(tr(lang, 'leader_change_l'))}: <b>{escape(change)}</b>")
    lines.append(tr(lang, "leader_econ", econ=num(data["econ"], lang), posts=num(data["posts"], lang)))
    lines.append(channels)
    if kind == "hafta":                      # the week has no card: its tone split goes in the text
        pos, neu, neg = data["shares"]
        lines.append(tr(lang, "leader_tones", pos=pos, neu=neu, neg=neg))
    if data["topic_count"] > 1 and data["topics"]:
        items = ", ".join(f"{escape(topic_name(lang, row[0]))} {num(sum(row[1:]), lang)}"
                          for row in data["topics"][:3])
        lines.append(tr(lang, "leader_top", items=items))
    return "\n".join(lines)


# --------------------------------------------------------------- data -------
DAY = "((date_utc at time zone 'UTC') + interval '5 hours')::date"
COUNTED = "is_economic and not is_ad and not is_foreign and not is_digest"
POS, NEG = "sentiment > 0.15::real", "sentiment < -0.15::real"
ROW = """period, start_date, end_date, days, days_expected, posts, nonad, econ, pos, neg, eai, esi"""


def _f(v):
    return None if v is None else float(v)


def _topics(q, lo, hi):
    """Per topic: posts touching it (n, p, g) and its share of ESI (wp - wg; a post with k topics
    gives each 1/k, so the shares add up to ESI)."""
    ts = "coalesce(topics, array[primary_topic])"
    rows = q(f"""select t, count(*) n, count(*) filter (where {POS}) p, count(*) filter (where {NEG}) g,
                        sum(case when {POS} then 1.0 / k else 0 end)::float wp,
                        sum(case when {NEG} then 1.0 / k else 0 end)::float wg
                 from (select *, cardinality({ts}) k from posts
                       where {COUNTED} and {DAY} between %s and %s) x, unnest({ts}) t
                 group by 1 order by 2 desc, 1""", (lo, hi)) or []
    return [{"t": r["t"], "n": r["n"], "p": r["p"], "g": r["g"], "wp": r["wp"], "wg": r["wg"]} for r in rows]


def _series(rows, end, step, n):
    """n consecutive periods ending at `end`, None where a period has no row; leading gaps
    before the first observed period are dropped."""
    have = {str(r["start_date"]): r for r in rows}
    out = []
    for i in range(n - 1, -1, -1):
        s = (end - step * i).isoformat()
        r = have.get(s)
        out.append({"start": s, "eai": _f(r["eai"]) if r else None, "esi": _f(r["esi"]) if r else None})
    while len(out) > 1 and out[0]["eai"] is None and out[0]["esi"] is None:
        out.pop(0)
    return out


def summary(q, kind, start=None):
    """Everything a daily ('kun') or weekly ('hafta') summary shows, for the given period start
    or the latest closed one; None when there is none. The dict is also the card's input."""
    if start:
        cur = q(f"select {ROW} from indices where period_type=%s and start_date=%s", (kind, start), one=True)
    else:
        cur = q(f"select {ROW} from indices where period_type=%s order by end_date desc limit 1", (kind,), one=True)
    if not cur:
        return None
    step = timedelta(days=1 if kind == "kun" else 7)
    n = 30 if kind == "kun" else 12
    s, e = cur["start_date"], cur["end_date"]
    hist = q(f"""select {ROW} from indices where period_type=%s and start_date between %s and %s""",
             (kind, s - step * (n - 1), s)) or []
    prev = next((r for r in hist if r["start_date"] == s - step), None)
    chans = q(f"select count(distinct channel) n from posts where {DAY} between %s and %s", (s, e), one=True)["n"]
    try:
        active = q("select count(*) n from channels where active", one=True)["n"]
    except Exception:                                   # the channels table appears with the admin panel
        active = 0
    eai, esi = _f(cur["eai"]), _f(cur["esi"])
    return {
        "kind": kind, "period": cur["period"], "start": s.isoformat(), "end": e.isoformat(),
        "eai": eai, "esi": esi,
        "d_eai": round(eai - _f(prev["eai"]), 1) if prev and eai is not None and prev["eai"] is not None else None,
        "d_esi": round(esi - _f(prev["esi"]), 1) if prev and esi is not None and prev["esi"] is not None else None,
        "nonad": cur["nonad"], "econ": cur["econ"], "channels": chans, "channels_total": max(active, chans),
        "days": cur["days"], "days_expected": cur["days_expected"],
        "series": _series(hist, s, step, n), "topics": _topics(q, s, e),
    }


def contributions(topics, econ):
    """Topics that lifted and pulled down ESI most (net contribution, two of each)."""
    if not econ:
        return [], []
    share = lambda x: round(x.get("wp", x["p"]) - x.get("wg", x["g"]), 4)
    net = sorted(((share(x), x["n"], x["t"]) for x in topics if share(x)), key=lambda v: (-v[0], -v[1]))
    up = [t for v, _, t in net if v > 0][:2]
    down = [t for v, _, t in sorted(net, key=lambda v: (v[0], -v[1])) if v < 0][:2]
    return up, down


def top_posts(q, lo, hi, n=10):
    """The most viewed economic posts of the period."""
    return q(f"""select channel, message_id, views, primary_topic, raw_text, headline,
                        case when {POS} then 'pos' when {NEG} then 'neg' else 'neu' end tone
                 from posts where {DAY} between %s and %s and {COUNTED}
                 order by views desc nulls last, date_utc desc limit %s""", (lo, hi, n)) or []


# ----------------------------------------------------------- messages -------
def caption(data, lang, em=None):
    """Text under the daily or weekly card (fits Telegram's 1024-character caption)."""
    daily = data["kind"] == "kun"
    when = period_label(data, lang)
    names = lambda keys: ", ".join(topic_name(lang, k) for k in keys)
    lines = [ic(em, "logo" if daily else "week") + "<b>" + escape(tr(lang, "daily_title" if daily else "weekly_title", d=when)) + "</b>", ""]
    lines.append(f"{ic(em, 'eai')}{escape(tr(lang, 'eai'))}: <b>{num(data['eai'], lang, 1)}%</b>"
                 + delta(data["d_eai"], lang, tr(lang, "pp"), em))
    lines.append(f"{ic(em, 'esi')}{escape(tr(lang, 'esi'))}: <b>{signed(data['esi'], lang)}</b>"
                 + delta(data["d_esi"], lang, em=em, tone=True))
    if daily:
        econ = tr(lang, "econ_day", e=num(data["econ"], lang), n=num(data["nonad"], lang),
                  c=data["channels"], t=data["channels_total"])
    else:
        econ = tr(lang, "econ_week", e=num(data["econ"], lang), n=num(data["nonad"], lang),
                  d=data["days"], t=data["days_expected"])
    lines.append(ic(em, "news") + escape(econ))
    top = [x for x in data["topics"]][:3]
    up, down = contributions(data["topics"], data["econ"])
    if top or up or down:
        lines.append("")
    if top:
        lst = ", ".join(f"{topic_name(lang, x['t'])} ({x['n']})" for x in top)
        lines.append(ic(em, "topics") + escape(tr(lang, "topics_day" if daily else "topics_week", x=lst)))
    if up:
        lines.append(ic(em, "up") + escape(tr(lang, "lifted", x=names(up))))
    if down:
        lines.append(ic(em, "down") + escape(tr(lang, "pulled", x=names(down))))
    return "\n".join(lines)


def topics_text(data, lang, em=None):
    if not data or not data["topics"]:
        return tr(lang, "no_data")
    when = period_label(data, lang)
    out = [ic(em, "topics") + "<b>" + escape(tr(lang, "topics_title", d=when)) + "</b>",
           escape(tr(lang, "topics_sub", n=num(data["econ"], lang))), ""]
    for x in data["topics"]:
        esi = 100 * (x["p"] - x["g"]) / x["n"] if x["n"] else None
        out.append(f"<b>{escape(topic_name(lang, x['t']))}</b> — {num(x['n'], lang)} · ESI {signed(esi, lang)}")
    return "\n".join(out)


def period_label(data, lang):
    if data["kind"] == "kun":
        return day_label(data["start"], lang)
    return range_label(data["start"], data["end"], lang)


TG_TEXT_LIMIT = 4096                   # characters in one message, counted after the HTML is parsed


def visible_len(html_text):
    """A message's length as Telegram counts it: the text without tags, in UTF-16 units."""
    return len(unescape(re.sub(r"<[^>]+>", "", html_text)).encode("utf-16-le")) // 2


def top_text(rows, data, lang, titles, parts, em=None):
    """Each post: the channel (a link to the post), topic and tone first, then the headline in
    bold and up to 100 characters of the text. `parts(raw)` splits a post into (headline, text).
    Should the message outgrow Telegram's limit, the last posts lose their text first."""
    if not rows:
        return tr(lang, "no_posts")
    title = ic(em, "news") + "<b>" + escape(tr(lang, "top_title", d=period_label(data, lang))) + "</b>"
    items = []
    for i, r in enumerate(rows, 1):
        ch = str(r["channel"])
        link = f"https://t.me/{ch.lstrip('@')}/{r['message_id']}"
        name = escape(titles.get(ch, ch.lstrip("@")))
        head, body = parts(r["raw_text"], headline=r.get("headline"))
        mark = ic(em, {"pos": "rise", "neg": "fall"}.get(r["tone"], ""))
        meta = (f'<a href="{escape(link)}">{name}</a> · {escape(topic_name(lang, r["primary_topic"]))} · '
                f'{mark}{escape(tr(lang, "tone")[r["tone"]])}')
        items.append([f"\n{i}. <i>{meta}</i>\n<b>{escape(head)}</b>", f"\n{escape(body)}" if body else ""])
    text = lambda: "\n".join([title] + [head + body for head, body in items])
    for item in reversed(items):
        if visible_len(text()) <= TG_TEXT_LIMIT:
            break
        item[1] = ""
    return text()


def welcome_text(lang, em=None, with_pick=True):
    text = (f"{ic(em, 'logo')}<b>{BRAND}</b>\n{escape(tr(lang, 'brand_tag'))}.\n"
            f"{escape(tr(lang, 'about'))}")
    return text + (f"\n\n{ic(em, 'globe')}{escape(tr(lang, 'pick'))}" if with_pick else "")


def gate_text(state, lang, em=None):
    """Not in: login (ask for access) | back (signed out, one tap away) | wait (the request is sent) |
    invite_bad | blocked | expired."""
    if state == "login":
        return (f"{ic(em, 'lock')}<b>{escape(tr(lang, 'login_title'))}</b>\n{escape(tr(lang, 'login_text'))}\n\n"
                f"<i>{escape(tr(lang, 'login_note'))}</i>")
    return (f"{ic(em, 'lock')}<b>{escape(tr(lang, state + '_title'))}</b>\n"
            f"{escape(tr(lang, state + '_text'))}")


def activated_text(acc, lang, em=None):
    role = tr(lang, "roles").get(acc["role"], acc["role"])
    if not acc.get("password_hash"):                     # let in by Telegram account: there is no login to tell
        return (f"{ic(em, 'check')}<b>{escape(tr(lang, 'access_given'))}</b>\n{escape(tr(lang, 'me_role', x=role))}\n"
                + escape(tr(lang, "morning")))
    return (f"{ic(em, 'check')}<b>{escape(tr(lang, 'activated'))}</b>\n"
            + tr(lang, "login_role", login=f"<code>{escape(acc['login'])}</code>", role=escape(role)) + "\n"
            + escape(tr(lang, "morning")))


def home_text(lang, em=None):
    return (f"{ic(em, 'logo')}<b>{BRAND}</b>\n{escape(tr(lang, 'brand_tag'))}.\n\n"
            f"{ic(em, 'bell')}{escape(tr(lang, 'morning'))}")


def me_text(acc, digest, lang, em=None):
    # short facts share a line: Telegram sizes the message by its longest line, and a narrow
    # message leaves the buttons under it wider than the message
    lines = [f"{ic(em, 'user')}<b>{escape(tr(lang, 'me_title'))}</b>"]
    if acc.get("owner"):
        lines.append(escape(tr(lang, "me_owner")))
    else:
        role = escape(tr(lang, "me_role", x=tr(lang, "roles").get(acc["role"], acc["role"])))
        lines.append(tr(lang, "me_login", x=f"<code>{escape(acc['login'])}</code>") + " · " + role
                     if acc.get("password_hash") else role)
        until = acc.get("expires_at")
        lines.append(escape(tr(lang, "me_until", x=until.strftime("%d.%m.%Y")) if until else tr(lang, "me_forever")))
    lines.append(escape(tr(lang, "lang_title")) + ": " + LANG_NAMES[lang] + " · "
                 + ic(em, "bell") + escape(tr(lang, "digest_on" if digest else "digest_off")))
    return "\n".join(lines)


def request_facts(req, lang):
    who = f"@{req['tg_username']}" if req.get("tg_username") else (req.get("tg_name") or "")
    facts = [(tr(lang, "f_name"), req["full_name"])]
    if req.get("organization"):
        facts.append((tr(lang, "f_org"), req["organization"]))
    if who:
        facts.append((tr(lang, "f_tg"), who))
    return facts + [(tr(lang, "f_reason"), tr(lang, "reasons").get(req["reason"], ""))]


def facts_text(title, facts, em=None, icon=None, note=None):
    """A title, then each (label, value) on its own line; an optional note in italics."""
    lines = [f"{ic(em, icon)}<b>{escape(title)}</b>"] + [f"{escape(k)}: {escape(str(v))}" for k, v in facts]
    return "\n".join(lines) + (f"\n\n<i>{escape(note)}</i>" if note else "")
