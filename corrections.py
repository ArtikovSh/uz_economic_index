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
]
