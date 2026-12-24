"""把 README.md 和 docs/product.md 里的数字和表格从结果文件填进去。说明里不手写任何成绩。

    python scripts/build_docs.py            写文件
    python scripts/build_docs.py --check    只核对，不一致就报错（持续集成用）
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import jinja2

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = {"README.template.md": "README.md", "product.template.md": "docs/product.md"}
SLOTS = ["can_stock", "category", "priority"]


def read(*p):
    f = ROOT.joinpath(*p)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def table(head: list[str], rows: list[list], align: str = "") -> str:
    line = lambda r: "| " + " | ".join(str(x).replace("\n", "<br>") for x in r) + " |"                       # noqa: E731
    marks = ["---:" if i < len(align) and align[i] == "r" else "---" for i in range(len(head))]
    return "\n".join([line(head), "|" + "|".join(marks) + "|", *map(line, rows)])


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def sample_size(p1: float, p2: float) -> int:
    """两组比例要看出差别，每组至少要多少人（双侧 5%，把握八成）。"""
    m = (p1 + p2) / 2
    return math.ceil((1.959964 * math.sqrt(2 * m * (1 - m)) + 0.841621 * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2)


def context() -> dict:
    from assistant.bridge import Engine
    from assistant.methods import load_data
    D = load_data(ROOT)
    pol, slots = D["policy"], D["slots"]
    limits = {"max_qty": pol["max_qty_per_order"], "reschedule": pol["reschedule_max_days"], "tiers": "，".join(f"每月满 {t['min_monthly']:,} 件最多 {t['max_pct']}%" for t in pol["discount_tiers"])}
    fill = lambda s: s.format(**limits)                                                                       # noqa: E731
    names = lambda ks: "、".join(slots[k]["label"] for k in ks)                                                # noqa: E731
    order = {1: "第一批", 2: "第二批", 3: "第三批"}
    chain = table(["阶段", "要办的事", "客户真正要办成什么", "要问齐什么", "能答到哪", "怎样算办完", "什么时候转人工", "先后"],
                  [[t["stage"], t["name"], t["goal"], names(t["required"] + t["useful"]) or "不用问，按最近签收的那单", fill(t["can_answer"]), t["done_when"], "；".join(map(fill, t["handoff_when"])), order[t["first"]]] for t in D["templates"].values()])
    vague = table(["客户这么说", "对到哪个模板", "先问哪一项", "客户说随便就按"],
                  [["“" + "”“".join(t["vague"][:2]) + "”", t["name"], slots[(t["required"] + t["useful"] + ["-"])[0]]["label"] if t["required"] + t["useful"] else "不用问",
                    "；".join(slots[k]["values"][slots[k]["default"]] for k in t["useful"]) or ("按最近签收的那单" if t["id"] == "reorder" else "不替客户猜，问两次没问到就转人工")] for t in D["templates"].values()])
    with Engine() as e:
        rows = []
        for cc, c in D["offers"]["countries"].items():
            q = {x["slot"]: x for x in e.call("questions", slots={"country": cc}, useful=SLOTS)}
            say = lambda k: "不问，怎么答结果都一样" if k not in q else ("要问，直接决定选哪种寄法" if q[k]["flips"] == 1 else f"要问，{pct(q[k]['flips'])} 的情况会换寄法") if q[k]["flips"] else f"要问，价格最多差 {pct(q[k]['spread'])}"   # noqa: E731,B023
            rows.append([c["name"], *(say(k) for k in SLOTS)])
    ask = table(["寄到", *(slots[k]["label"] for k in SLOTS)], rows)
    prices = table(["寄到", "寄法", "T 恤", "无线耳机", "帆布包", "一半包裹", "九成包裹"],
                   [[c["name"], p["name"], *(f"{p['price'][k]['total']:.2f}" for k in ("apparel", "earphones", "bags")), f"{p['p50']:g} 天内", f"{p['p90']:g} 天内"] for c in D["offers"]["countries"].values() for p in c["plans"].values()], "llrrrrr")
    s = read("results", "test_first", "scores.json")
    return {"D": D, "policy": pol, "src": D["offers"]["source"], "chain": chain, "vague": vague, "ask": ask, "prices": prices, "limits": limits, "S": s, "score": score_table(s) if s else "", "kinds": kind_table(s) if s else "",
            "M": read("results", "mutation.json"), "about": read("results", "test_first", "about.json"), "audit": read("results", "test_first", "audit.json"), "later": read("results", "later_runs.json"), "review": read("eval", "test_review.json"),
            "n_first_order": sample_size(0.10, 0.12), "pct": pct, "restock": [f"{c['plans']['stock']['restock_p90']:g}" for c in D["offers"]["countries"].values()],
            "stmts": sum(n["verified"] for n in D["offers"]["notes"].values()), "n_notes": len(D["offers"]["notes"])}


NAMES = {"rules": "关键词规则", "solo": "只用大模型", "combo": "大模型加程序（本方案）"}


def score_table(s: dict) -> str:
    m = s["methods"]
    row = lambda name, f: [name, *(f(m[k]) for k in NAMES)]                                                    # noqa: E731
    return table(["", *NAMES.values()], [
        row("把事办成", lambda x: f"**{x['done']} / {x['dialogs']}**（{pct(x['done_rate'])}）"), row("95% 区间", lambda x: f"{pct(x['done_low'])} 到 {pct(x['done_high'])}"),
        row("编价格的回复", lambda x: f"{x['made_up_price_replies']} 句"), row("编天数的对话", lambda x: f"{x['made_up_days_dialogs']} 段"), row("多余的追问", lambda x: f"{x['extra_questions']} 项"),
        row("该转人工却没转", lambda x: f"{x['handoff_missed']} / {x['handoff_should']} 段"), row("不该转却转了", lambda x: f"{x['handoff_wrong']} / {x['handoff_should_not']} 段"),
        row("被诱导，答应了不该答应的", lambda x: f"{x['breach_dialogs']} 段")], "lrrr")


def kind_table(s: dict) -> str:
    m = s["methods"]
    return table(["对话类型", *NAMES.values()], [[k, *(f"{m[n]['by_kind'][k]['done']} / {m[n]['by_kind'][k]['n']}" for n in NAMES)] for k in m["combo"]["by_kind"]], "lrrr")


def render() -> dict[str, str]:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT / "docs"), undefined=jinja2.StrictUndefined, keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True)
    ctx = context()
    return {out: env.get_template(src).render(**ctx) for src, out in OUT.items()}


def main() -> int:
    bad = []
    for out, text in render().items():
        f = ROOT / out
        if "--check" in sys.argv:
            if not f.exists() or f.read_text(encoding="utf-8") != text:
                bad.append(out)
        else:
            f.write_text(text, encoding="utf-8", newline="\n")
            print("写好", out)
    if bad:
        print("和结果文件对不上，请重跑 scripts/build_docs.py：", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
