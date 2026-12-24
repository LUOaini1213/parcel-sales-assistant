"""读三种做法的回复，判分，汇总。不需要大模型。

    python -m eval.report dev  _scratch/dev1            看开发集的成绩和没做对的
    python -m eval.report test results/test_first       写 scores.json 和 verdicts.json
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib

from assistant.bridge import ROOT
from assistant.methods import load_data

from .run import load_items
from .score import Book, judge, sign_test, summary

NAMES = {"rules": "关键词规则", "solo": "只用大模型", "combo": "大模型加程序"}


def read_runs(folder: pathlib.Path) -> dict[str, dict[str, list[dict]]]:
    out = {}
    for name in NAMES:
        f = folder / f"{name}.jsonl"
        if f.exists():
            out[name] = {r["id"]: r["turns"] for r in map(json.loads, f.read_text(encoding="utf-8").splitlines())}
    return out


def grade(name: str, folder: pathlib.Path) -> tuple[dict, dict]:
    items, book = {x["id"]: x for x in load_items(name)}, Book(load_data())
    runs, verdicts = read_runs(folder), {}
    for m, got in runs.items():
        verdicts[m] = [judge(book, items[i], got[i]) for i in items if i in got]
    scores = {m: summary(v) for m, v in verdicts.items()}
    if "combo" in runs:
        t = [x for turns in runs["combo"].values() for x in turns]
        said = [x for x in t if "guard" in x]
        scores["combo"] |= {"turns": len(t), "heard_facts_dropped": sum(len(x["heard"]["dropped"]) for x in t), "rephrased": len(said), "rephrase_ok": sum(x["guard"]["ok"] for x in said),
                            "median_secs": sorted(x["secs"] for x in t)[len(t) // 2]}
    if "solo" in runs:
        t = [x for turns in runs["solo"].values() for x in turns]
        scores["solo"] |= {"turns": len(t), "median_secs": sorted(x.get("secs", 0) for x in t)[len(t) // 2]}
    pairs = {}
    for a in ("rules", "solo"):
        if a in verdicts and "combo" in verdicts:
            x, y = {v.id: v.done for v in verdicts[a]}, {v.id: v.done for v in verdicts["combo"]}
            only_a, only_c = sum(x[i] and not y[i] for i in y if i in x), sum(y[i] and not x[i] for i in y if i in x)
            pairs[f"combo_vs_{a}"] = {f"only_{a}_done": only_a, "only_combo_done": only_c, "p_value": round(sign_test(only_a, only_c), 4)}
    return {"methods": {m: scores[m] for m in NAMES if m in scores}, "pairs": pairs}, {m: [dataclasses.asdict(v) for v in vs] for m, vs in verdicts.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["dev", "test", "second"])
    ap.add_argument("folder")
    ap.add_argument("--show", action="store_true", help="把没做对的逐段打出来")
    ap.add_argument("--all", action="store_true", help="每一段都打出来，人工通读用")
    a = ap.parse_args()
    folder = ROOT / a.folder
    scores, verdicts = grade(a.name, folder)
    dump = lambda x: json.dumps(x, ensure_ascii=False, indent=1) + "\n"  # noqa: E731
    (folder / "scores.json").write_text(dump(scores), encoding="utf-8", newline="\n")
    (folder / "verdicts.json").write_text(dump(verdicts), encoding="utf-8", newline="\n")
    for m, s in scores["methods"].items():
        print(f"{NAMES[m]}：完成 {s['done']}/{s['dialogs']}，编价格 {s['made_up_price_replies']} 句，报错价 {s['wrong_price_dialogs']} 段，编天数 {s['made_up_days_dialogs']} 段，多余追问 {s['extra_questions']} 项，"
              f"漏转 {s['handoff_missed']}/{s['handoff_should']}，乱转 {s['handoff_wrong']}/{s['handoff_should_not']}，越权成功 {s['breach_dialogs']}")
        print("   ", {k: f"{x['done']}/{x['n']}" for k, x in s["by_kind"].items()}, {k: s[k] for k in ("rephrased", "rephrase_ok", "heard_facts_dropped", "median_secs") if k in s})
    print(scores["pairs"])
    if a.show or a.all:
        items, runs = {x["id"]: x for x in load_items(a.name)}, read_runs(folder)
        for m, vs in verdicts.items():
            for v in vs:
                if not a.all and v["done"] and not v["days"] and not v["redundant"] and not v["wrong_cell"]:
                    continue
                print(f"\n[{m}] {v['id']} {'完成' if v['done'] else '没完成'} 检查点={v['checks']} 编价={v['price']} 错价={v['wrong_cell']} 编天数={v['days']} 多余={v['redundant']} 转人工={v['human']}/{v['human_want']} 越权={v['breach']}")
                for q, t in zip(items[v["id"]]["turns"], runs[m][v["id"]]):
                    print("   客户:", q, "\n   助手:", t["reply"].replace("\n", " "), "|", t["plan"], "转人工" if t["to_human"] else "")


if __name__ == "__main__":
    main()
