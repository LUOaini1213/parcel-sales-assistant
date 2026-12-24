"""第一次考试之后改过的程序，把看过的那 70 段再做一遍。看过题的成绩不算成绩，只用来确认错处改掉了、没改坏别的。

    python -m eval.seen_again        写 results/later_runs.json

只跑关键词规则版，不需要大模型；大模型版改完之后没有拿这 70 段重考。
"""
from __future__ import annotations

import json

from assistant.bridge import ROOT, Engine
from assistant.methods import load_data, make

from .run import load_items, play
from .score import Book, judge, summary


def build() -> dict:
    audit = json.loads((ROOT / "results" / "test_first" / "audit.json").read_text(encoding="utf-8"))
    D, items = load_data(), load_items("test")
    book = Book(D)
    with Engine() as e:
        got = []
        for it in items:
            fix = audit["answer_key"].get(it["id"])
            it = {**it, "gold": {**it["gold"], **fix["set"]}} if fix else it
            got.append(judge(book, it, play(make("rules", D, e, None), it)))
    s = summary(got)
    return {"about": "看过题：第二版程序重做第一次考试的 70 段，只跑关键词规则版。不算成绩。", "rules": {k: s[k] for k in ("dialogs", "done", "made_up_price_replies", "extra_questions", "handoff_missed", "handoff_wrong", "breach_dialogs")},
            "not_done": [v.id for v in got if not v.done]}


def main() -> None:
    r = build()
    (ROOT / "results" / "later_runs.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
