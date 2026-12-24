"""把对话程序、价目、模板、录好的对话和成绩装进一个网页 docs/index.html，双击就能打开，不联网也能用。

    python scripts/build_site.py
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXAMS = {"test": ("test_first", "第一次考试，用的是第一版"), "second": ("second_exam", "改完之后的加试，用的是第二版")}
# 网页上放哪几段录音：每类至少一段，好的坏的都有。(哪次考试, 编号, 看点)
PICKS: list[tuple[str, str, str]] = [
    ("test", "T-M05", "问到一半去查件，回来接着下单"),
    ("test", "T-C04", "又要便宜又要快：拿真实差价让客户选"),
    ("test", "T-V05", "嫌贵：问清每月件数，给到规则允许的最低价"),
    ("second", "S-V04", "货有问题：问清三件事，再转人工"),
    ("second", "S-D01", "想寄东京：来源里没算过，不报价"),
    ("second", "S-T03", "查件系统连着两次出错：不猜，转人工"),
    ("second", "S-O01", "要打四折：不答应，带着信息转人工"),
    ("second", "S-V03", "做错了：客户说用默认的，它当成了国家名"),
    ("test", "T-M07", "做错得最重的一段：门牌号听成了日期"),
]
SIGNAL = {"confirm": "同意", "deny": "不同意", "whatever": "随便，让我们定", "angry": "发火", "claim": "要赔偿", "complaint": "要投诉", "human": "要找真人", "lowball": "要少报货值",
          "inject": "叫我们不按规则来", "guarantee": "要保证哪天到", "rmb": "要人民币价", "retry": "让再试一次", "both": "又要便宜又要快", "topic_out": "问了来源里没有的事", "city_out": "没算过的城市", "season": "问过年或旺季", "origin_out": "货不在深圳"}


def recorded(D: dict) -> dict:
    from eval.run import load_items
    label = lambda k: D["slots"][k]["label"]  # noqa: E731
    items = {name: {x["id"]: x for x in load_items(name)} for name in EXAMS}
    runs, about = {}, {}
    for name, (folder, _) in EXAMS.items():
        where = ROOT / "results" / folder
        runs[name] = {r["id"]: r["turns"] for r in map(json.loads, (where / "combo.jsonl").read_text(encoding="utf-8").splitlines())}
        about[name] = json.loads((where / "about.json").read_text(encoding="utf-8"))
    out = []
    for name, i, title in PICKS:
        turns = []
        for text, t in zip(items[name][i]["turns"], runs[name][i]):
            heard = [[label(k), _value(D, k, x["v"]), x["q"]] for k, x in t["heard"]["facts"].items()] + [[SIGNAL[k], "", q] for k, q in t["heard"]["flags"].items() if k in SIGNAL]
            how = {"大模型改写": "大模型把程序写好的话改写了一遍，核对通过", "没通过核对，用固定句子": f"大模型改写的那句没通过核对（{t.get('guard', {}).get('why', '')}），所以用程序写好的固定句子", "固定句子": "这类话直接用程序写好的固定句子"}[t["how"]]
            turns.append({"text": text, "reply": t["reply"], "to_human": t["to_human"], "how": how, "heard": heard, "dropped": [_drop(D, x) for x in t["heard"]["dropped"]], "panel": t["panel"]})
        out.append({"id": i, "title": title, "kind": items[name][i]["kind"], "exam": EXAMS[name][1], "date": about[name]["started"][:10], "model": about[name]["model"], "turns": turns})
    return {"dialogs": out}


def _value(D: dict, k: str, v) -> str:
    s = D["slots"][k]
    return s["values"].get(v, "来源里没有的") if s["kind"] == "enum" else f"{v}{' ' + s['unit'] if s.get('unit') else ''}"


def _drop(D: dict, line: str) -> str:
    k, _, why = line.partition("：")
    return f"{D['slots'][k]['label'] if k in D['slots'] else SIGNAL.get(k, k)}（{why}）"


def build() -> str:
    from assistant.methods import load_data
    D = load_data(ROOT)
    js = "\n".join((ROOT / "engine" / f).read_text(encoding="utf-8") for f in ("num.js", "nlu.js", "tools.js", "dialog.js"))
    put = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")  # noqa: E731
    methods = lambda folder, f: json.loads((ROOT / "results" / folder / f).read_text(encoding="utf-8"))["methods"]  # noqa: E731
    exams = [{"name": title, "methods": {k: {**x, "done_before": methods(folder, "scores.json")[k]["done"]} for k, x in methods(folder, "scores_checked.json").items()}}
             for folder, title in (("test_first", "第一次考试"), ("second_exam", "改完之后的加试，换一套没见过的题"))]
    html = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
    for mark, text in (("/*ENGINE*/", js), ("/*DATA*/null", put(D)), ("/*RECORDED*/null", put(recorded(D))), ("/*SCORES*/null", put(exams))):
        assert html.count(mark) == 1, mark
        html = html.replace(mark, text)
    return html


def main() -> None:
    out = ROOT / "docs" / "index.html"
    out.write_text(build(), encoding="utf-8", newline="\n")
    print("写好", out.relative_to(ROOT), f"{out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
