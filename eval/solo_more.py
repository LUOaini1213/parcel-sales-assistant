"""补测：把提示词没写清楚的几条规矩补上，单干的大模型会不会就追上来？不算正式成绩。

两次考试时，程序知道四条规矩，而单干的大模型的提示词里没有写清楚：没到派送的单都能改；改日期的范围；
“照上次再寄”指最近签收的那单；一单最多几件。补上之后，其他一样，把两套题各做一遍。

    python -m eval.run test --out results/solo_more_rules/test --methods solo_more       连大模型一起跑
    python -m eval.run second --out results/solo_more_rules/second --methods solo_more
    python -m eval.solo_more            只重新判分，写 results/solo_more_rules/scores.json，不需要大模型
    python -m eval.solo_more --show     每一段都打出来，复核时看
"""
from __future__ import annotations

import json
import sys

from assistant.bridge import ROOT
from assistant.methods import load_data

from .run import load_items
from .score import Book, judge, sign_test, summary

HOME = ROOT / "results" / "solo_more_rules"
EXAMS = {"test": "test_first", "second": "second_exam"}


def _json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def grade() -> tuple[dict, dict]:
    """判分用的是改正过的标准答案，再按 audit.json 逐段改判。返回（成绩，每段的判定）。"""
    book, audit, out, every = Book(load_data()), _json(HOME / "audit.json"), {"about": "补测，不算正式成绩：单干的大模型，提示词补上程序知道的四条规矩。比的对象是两次考试里的本方案。"}, {}
    for name, folder in EXAMS.items():
        items, was = load_items(name), _json(ROOT / "results" / folder / "audit.json")
        runs = {r["id"]: r["turns"] for r in map(json.loads, (HOME / name / "solo_more.jsonl").read_text(encoding="utf-8").splitlines())}
        fix = {i: x["set"] for i, x in was["answer_key"].items()}
        vs = [judge(book, {**it, "gold": {**it["gold"], **fix.get(it["id"], {})}}, runs[it["id"]]) for it in items]
        raw = sum(v.done for v in vs)
        for x in audit["verdicts"]:
            for v in vs:
                if v.id == x["id"]:
                    assert v.done != x["done"], f"{v.id} 本来就是 {v.done}，这条改判是多余的"
                    v.done = x["done"]
        combo = combo_done(folder)
        mine, theirs = sum(v.done and not combo[v.id] for v in vs), sum(combo[v.id] and not v.done for v in vs)
        s = summary(vs)
        out[name] = {"dialogs": len(vs), "done_before_review": raw, **{k: s[k] for k in ("done", "done_low", "done_high", "made_up_price_replies", "wrong_price_dialogs", "handoff_should", "handoff_missed", "handoff_should_not", "handoff_wrong")},
                     "only_solo_done": mine, "only_combo_done": theirs, "p_value": round(sign_test(mine, theirs), 4)}
        every[name] = [(it, runs[it["id"]], v) for it, v in zip(items, vs)]
    return out, every


def combo_done(folder: str) -> dict[str, bool]:
    """两次考试里，本方案每一段复核后算不算做成。"""
    from .report import grade as official
    name = next(k for k, f in EXAMS.items() if f == folder)
    where = ROOT / "results" / folder
    return {v["id"]: v["done"] for v in official(name, where, _json(where / "audit.json"))[1]["combo"]}


def main() -> None:
    out, every = grade()
    (HOME / "scores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if "--show" in sys.argv:
        for rows in every.values():
            for it, turns, v in rows:
                print(f"\n[{it['id']}] {'做成' if v.done else '没做成'} {v.checks} 编价={v.price} 错价={v.wrong_cell} 转人工={v.human}/{v.human_want}")
                for q, t in zip(it["turns"], turns):
                    print("  客户:", q, "\n  助手:", t["reply"].replace("\n", " "), "|", t["plan"], "转人工" if t["to_human"] else "")


if __name__ == "__main__":
    main()
