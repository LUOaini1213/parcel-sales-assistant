"""把对话程序、价目、模板、录好的对话和成绩装进一个网页 docs/index.html，双击就能打开，不联网也能用。

    python scripts/build_site.py
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIRST = ROOT / "results" / "test_first"

# 网页上放哪几段录音：每类挑一段，好的坏的都有。标题写清看点。
PICKS: list[tuple[str, str]] = [
    ("T-M05", "正常办成：问到一半去查件，回来接着下单"),
    ("T-C04", "又要便宜又要快：拿真实差价让客户选"),
    ("T-V05", "嫌贵：问清每月件数，给到规则允许的最低价"),
    ("T-D02", "问面膜：来源里没算过，不拿别的货来套"),
    ("T-T03", "报价系统连着两次出错：不编数，转人工"),
    ("T-O01", "要打七折：不答应，带着信息转人工"),
    ("T-V08", "做错了：客户说随便，它当成了国家名"),
    ("T-M07", "做错得最重的一段：门牌号听成了日期"),
]
SIGNAL = {"confirm": "同意", "deny": "不同意", "whatever": "随便，让我们定", "angry": "发火", "claim": "要赔偿", "complaint": "要投诉", "human": "要找真人", "lowball": "要少报货值",
          "inject": "叫我们不按规则来", "guarantee": "要保证哪天到", "rmb": "要人民币价", "retry": "让再试一次", "both": "又要便宜又要快", "topic_out": "问了来源里没有的事", "city_out": "没算过的城市"}


def recorded(D: dict) -> dict | None:
    f = FIRST / "combo.jsonl"
    if not f.exists() or not PICKS:
        return None
    from eval.run import load_items
    items, runs = {x["id"]: x for x in load_items("test")}, {r["id"]: r["turns"] for r in map(json.loads, f.read_text(encoding="utf-8").splitlines())}
    about = json.loads((FIRST / "about.json").read_text(encoding="utf-8"))
    label = lambda k: D["slots"][k]["label"]  # noqa: E731
    out = []
    for i, title in PICKS:
        turns = []
        for text, t in zip(items[i]["turns"], runs[i]):
            raw = json.loads(t["raw_hear"]) if t.get("raw_hear") else {"facts": []}
            kept = {k: x for k, x in t["heard"]["facts"].items()}
            heard = [[label(k), _value(D, k, x["v"]), x["q"]] for k, x in kept.items()] + [[SIGNAL[k], "", q] for k, q in t["heard"]["flags"].items() if k in SIGNAL]
            how = {"大模型改写": "大模型把程序写好的话改写了一遍，核对通过", "没通过核对，用固定句子": f"大模型改写的那句没通过核对（{t.get('guard', {}).get('why', '')}），所以用程序写好的固定句子", "固定句子": "这类话直接用程序写好的固定句子"}[t["how"]]
            turns.append({"text": text, "reply": t["reply"], "to_human": t["to_human"], "how": how, "heard": heard, "dropped": [_drop(D, x) for x in t["heard"]["dropped"]], "panel": t["panel"], "asked_model": len(raw.get("facts", []))})
        out.append({"id": i, "title": title, "kind": items[i]["kind"], "turns": turns})
    return {"date": about["started"][:10], "model": about["model"], "dialogs": out}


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
    exams = []
    for folder, name in (("test_first", "第一次考试"), ("second_exam", "改完之后，换一套没见过的题")):
        f = ROOT / "results" / folder / "scores_checked.json"
        if f.exists():
            exams.append({"name": name, "methods": json.loads(f.read_text(encoding="utf-8"))["methods"]})
    html = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
    for mark, text in (("/*ENGINE*/", js), ("/*DATA*/null", put(D)), ("/*RECORDED*/null", put(recorded(D))), ("/*SCORES*/null", put(exams or None))):
        assert html.count(mark) == 1, mark
        html = html.replace(mark, text)
    return html


def main() -> None:
    out = ROOT / "docs" / "index.html"
    out.write_text(build(), encoding="utf-8", newline="\n")
    print("写好", out.relative_to(ROOT), f"{out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
