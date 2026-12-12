"""
Hand corrections of single labels: the documented exception to "a published row is never changed"
besides rebuild.py (see METHODOLOGY.md).

Each entry fixes one final post that the model labelled against the methodology. It names the
label version it corrects: once the post is labelled again with newer rules (a rebuild with a new
LLM_LABEL_VERSION), the entry no longer applies, because the new rules are meant to get it right
themselves. A corrected post keeps its label_version and gets ":qo'lda" after its label_model,
so it can always be told apart from a model label.

Applied by correct.py (workflow input `correct`), which also recomputes the index rows of the days
involved; rebuild.py and history.py apply them again whenever they rewrite the posts table.

Fields that may be set: sentiment, is_economic, primary_topic, is_ad, is_digest, is_foreign.
"""

MANUAL = ":qo'lda"
FIELDS = ("sentiment", "is_economic", "primary_topic", "is_ad", "is_digest", "is_foreign")

_ILLEGAL_WORK = ("Xorijliklarning noqonuniy mehnatiga jarima va deportatsiya: qonun buzganlarga qarshi "
                 "chora, mahalliy mehnat bozorini himoya qiladi -> ijobiy (egasining qarori, 2026-11-30). "
                 "Model 'jarima/cheklov oshsa salbiy' qoidasini qo'llagan.")

_GAMBLING_ENFORCEMENT = ("Noqonuniy qimor va bukmekerlik reklamasiga qarshi chora (saytlar bloklandi, "
                         "javobgarlikka tortish): huquqbuzarlikka qarshi chora, bozor qoidasi emas -> iqtisodiy "
                         "emas, fevraldagi bloggerlar haqidagi xabar kabi (egasining qarori, 2026-12-02). Soha "
                         "litsenziyalari va qoidalari iqtisodiy bo'lib qoladi.")
_NOT_ECONOMIC = {"is_economic": False, "primary_topic": "non_economic", "sentiment": 0.0}

# 3-7 Dec review (every post read against prompts.py, 2026-12-12)
_D_CASHBACK = ("1% keshbekni faqat naqd to'lovlarga qoldirish - imtiyoz qisqarishi -> salbiy (STEP 6B; boshqa kanallardagi nusxalar salbiy).")
_D_MIGRANT = ("Rossiyaning mehnat muhojirlariga yangi majburiy avans to'lovi: o'zbek muhojirlariga tegishli, xorijiy emas (STEP 4 misoli), yangi to'lov -> salbiy (STEP 6B).")
_D_AID = ("O'zbekiston IDA donoriga aylanadi: chet elga beriladigan yordam -> iqtisodiy emas (STEP 3).")
_D_DIPLO = ("Iqtisodiy mazmunsiz diplomatiya (G20 sammitiga taklif, tabrik, diplomatik pasportga vizasizlik) -> iqtisodiy emas (STEP 3).")
_D_FARE = ("Yo'lkira tizimi va bepul yurish qoidasi transport iqtisodiga kiradi (STEP 3: fares and fees, fare systems).")
_D_PROC = ("Soliqni qaytarish tartibini tushuntirish -> 0.0 (STEP 6C: explanations of procedures).")
_D_CHANAD = ("Boshqa kanalni obuna havolasi bilan reklama qilish -> reklama (STEP 1; faqat kanalning o'zini targ'ib qilishi istisno).")
_D_HUMAN = ("Inson qiziqishi haqidagi hikoya / maishiy yo'riqnoma -> iqtisodiy emas (STEP 3).")
_D_BTC = ("Bitcoinning jahon narxi, O'zbekiston tomoni yo'q -> xorijiy, kayfiyat 0.0 (STEP 4, 6D).")
_D_GAS = ("Metan navbatlari va gaz taqchilligi haqida hokim gapi -> energy_utility, salbiy (boshqa kanallardagi nusxalar kabi).")
_D_CURIO = ("Xitoydagi arzon kiyim haqida qiziqarli xabar: kompaniya, aloqa va xarid chaqirig'i yo'q -> reklama emas, iqtisodiy emas (STEP 1, 3; @shopirlar nusxasi kabi).")
_D_LAND = ("Qishloq xo'jaligi yerlarini xususiylashtirish boshlanmoqda -> business, ijobiy (STEP 5, 6B).")
_D_SMUG = ("Tamaki kontrabandasini to'xtatish - jinoyat -> iqtisodiy emas (STEP 3).")
_D_BUS = ("Buxoro va Andijonga yangi avtobuslar olib kelindi - tashuvchilar uchun transport xaridi -> transport, ijobiy (STEP 3, 6B).")

CORRECTIONS = [
    {"channel": "@uzdaily", "message_id": 89019, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 153647, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@qoraxabar", "message_id": 178228, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@davletovuz", "message_id": 27241, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@spotuz", "message_id": 41379, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    # the same law, 29-30 Nov ("4,4 mln so'm jarima"): the fiscal ones are labour_income like the rest
    {"channel": "@oper_uz", "message_id": 133736, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 153714, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@qoraxabar", "message_id": 178298, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@uzbekistanofficial", "message_id": 123709, "version": "v10",
     "set": {"sentiment": 0.4, "primary_topic": "labour_income"}, "reason": _ILLEGAL_WORK},
    {"channel": "@gazetauz", "message_id": 66036, "version": "v10",
     "set": {"sentiment": 0.4}, "reason": _ILLEGAL_WORK},
    {"channel": "@uzbekistanofficial", "message_id": 123742, "version": "v10",
     "set": {"sentiment": 0.4, "primary_topic": "labour_income"}, "reason": _ILLEGAL_WORK},
    # illegal gambling ads: enforcement, not the sector's rules (5 Nov, 1 Dec)
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 152130, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _GAMBLING_ENFORCEMENT},
    {"channel": "@oper_uz", "message_id": 132456, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _GAMBLING_ENFORCEMENT},
    {"channel": "@qoraxabar", "message_id": 176761, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _GAMBLING_ENFORCEMENT},
    {"channel": "@xushnudbek", "message_id": 35318, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _GAMBLING_ENFORCEMENT},
    {"channel": "@daryo", "message_id": 139738, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _GAMBLING_ENFORCEMENT},
    # 3-7 Dec: labels against the written rules of prompts.py (full review of the 2,347 posts)
    {"channel": "@uzdaily", "message_id": 89343, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_SMUG},
    {"channel": "@uzdaily", "message_id": 89349, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_DIPLO},
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 154024, "version": "v10",
     "set": {"is_economic": True, "primary_topic": "transport", "sentiment": 0.3}, "reason": _D_FARE},
    {"channel": "@xushnudbek", "message_id": 35384, "version": "v10",
     "set": {"is_economic": True, "primary_topic": "transport", "sentiment": 0.4}, "reason": _D_BUS},
    {"channel": "@daryo", "message_id": 139875, "version": "v10",
     "set": {"sentiment": -0.4}, "reason": _D_CASHBACK},
    {"channel": "@qoraxabar", "message_id": 178663, "version": "v10",
     "set": {"is_ad": False, "is_economic": False, "primary_topic": "non_economic", "sentiment": 0.0}, "reason": _D_CURIO},
    {"channel": "@oper_uz", "message_id": 134087, "version": "v10",
     "set": {"is_foreign": True, "sentiment": 0.0}, "reason": _D_BTC},
    {"channel": "@qoraxabar", "message_id": 178688, "version": "v10",
     "set": {"is_foreign": True, "sentiment": 0.0}, "reason": _D_BTC},
    {"channel": "@shopirlar", "message_id": 127455, "version": "v10",
     "set": {"is_foreign": True, "sentiment": 0.0}, "reason": _D_BTC},
    {"channel": "@daryo", "message_id": 139927, "version": "v10",
     "set": {"is_foreign": False, "sentiment": -0.4}, "reason": _D_MIGRANT},
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 154186, "version": "v10",
     "set": {"is_foreign": False, "sentiment": -0.4}, "reason": _D_MIGRANT},
    {"channel": "@qalampir", "message_id": 169371, "version": "v10",
     "set": {"is_foreign": False, "sentiment": -0.4}, "reason": _D_MIGRANT},
    {"channel": "@oper_uz", "message_id": 134129, "version": "v10",
     "set": {"is_foreign": False, "sentiment": -0.4}, "reason": _D_MIGRANT},
    {"channel": "@daryo", "message_id": 139951, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_AID},
    {"channel": "@gazetauz", "message_id": 66199, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_AID},
    {"channel": "@uzdaily", "message_id": 89436, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_DIPLO},
    {"channel": "@kunuzofficial", "message_id": 176415, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_HUMAN},
    {"channel": "@oblakouz", "message_id": 32513, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_HUMAN},
    {"channel": "@daryo", "message_id": 139985, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_DIPLO},
    {"channel": "@gazetauz", "message_id": 66205, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_DIPLO},
    {"channel": "@oblakouz", "message_id": 32528, "version": "v10",
     "set": _NOT_ECONOMIC, "reason": _D_DIPLO},
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 154314, "version": "v10",
     "set": {"sentiment": 0.0}, "reason": _D_PROC},
    {"channel": "@qoraxabar", "message_id": 178823, "version": "v10",
     "set": {"sentiment": 0.0}, "reason": _D_PROC},
    {"channel": "@uzbekistanofficial", "message_id": 124026, "version": "v10",
     "set": {"sentiment": 0.0}, "reason": _D_PROC},
    {"channel": "@daryouz_dunyo_yangilillar_uz", "message_id": 154331, "version": "v10",
     "set": {"is_ad": True}, "reason": _D_CHANAD},
    {"channel": "@oper_uz", "message_id": 134218, "version": "v10",
     "set": {"is_economic": True, "primary_topic": "transport"}, "reason": _D_FARE},
    {"channel": "@platformauzb", "message_id": 19238, "version": "v10",
     "set": {"is_economic": True, "primary_topic": "energy_utility", "sentiment": -0.3}, "reason": _D_GAS},
    {"channel": "@shopirlar", "message_id": 127596, "version": "v10",
     "set": {"is_economic": True, "primary_topic": "business", "sentiment": 0.4}, "reason": _D_LAND},
]
