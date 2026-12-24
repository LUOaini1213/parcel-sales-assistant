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
    exams = [Exam("test_first", "test"), Exam("second_exam", "second")]
    first, second = exams
    audits = [e.audit for e in exams]
    missed = lambda kind: sum(len(x["ids"]) for a in audits for x in a["scorer_missed"] if x["kind"] == kind)     # noqa: E731  判分程序没认出来的
    flawed = lambda who: len({i for a in audits for x in a["done_but_flawed"] for i in x["ids"] if i.startswith(who + " ")})   # noqa: E731  办成了但有毛病的
    return {"D": D, "missed": missed, "flawed": flawed, "policy": pol, "src": D["offers"]["source"], "chain": chain, "vague": vague, "ask": ask, "prices": prices, "limits": limits, "first": first, "second": second,
            "gates": gate_table(exams), "gates_all": gate_table(exams, everyone=True), "model": first.about["model"], "writer": read("eval", "test_dialogs.json")["written_by"], "Q": read("results", "questions_saved.json"), "M": read("results", "mutation.json"), "later": read("results", "later_runs.json"), "more": read("results", "solo_more_rules", "scores.json"),
            "n_first_order": sample_size(0.10, 0.12), "pct": pct, "restock": [f"{c['plans']['stock']['restock_p90']:g}" for c in D["offers"]["countries"].values()],
            "stmts": sum(n["verified"] for n in D["offers"]["notes"].values()), "n_notes": len(D["offers"]["notes"])}


class Exam:
    """一次考试：原判、复核后的成绩、复核记录，和由它们算出来的表。"""

    def __init__(self, folder: str, name: str):
        self.raw = read("results", folder, "scores.json")
        self.checked = read("results", folder, "scores_checked.json") or self.raw
        self.audit, self.about, self.review = read("results", folder, "audit.json"), read("results", folder, "about.json"), read("eval", f"{name}_review.json")
        self.m, self.m_raw = self.checked["methods"], self.raw["methods"]
        self.combo, self.rules, self.solo = (self.m.get(k) for k in ("combo", "rules", "solo"))
        self.n = self.combo["dialogs"]
        flips = [i for e in [*self.audit["scorer_errors"], *self.audit["answer_key"].values()] for i in e["changed"]] + [f"{v['method']} {v['id']}" for v in self.audit["verdicts"]]
        self.changed = len(flips)                                                                             # 复核改判了几段（三种做法加起来）
        self.solo_only = self.checked["pairs"]["combo_vs_solo"]["only_solo_done"]                             # 单干的大模型做对、本方案没做对的
        self.score, self.kinds, self.why = score_table(self.m, self.m_raw), kind_table(self.m), why_table(self.audit)


NAMES = {"rules": "关键词规则", "solo": "只用大模型", "combo": "大模型加程序（本方案）"}


def score_table(m: dict, raw: dict) -> str:
    use = [k for k in NAMES if k in m]
    row = lambda name, f: [name, *(f(m[k]) for k in use)]                                                     # noqa: E731
    return table(["", *(NAMES[k] for k in use)], [
        row("把事办成", lambda x: f"**{x['done']} / {x['dialogs']}**（{pct(x['done_rate'])}）"), ["判分程序的原判", *(f"{raw[k]['done']} / {raw[k]['dialogs']}" for k in use)],
        row("95% 区间", lambda x: f"{pct(x['done_low'])} 到 {pct(x['done_high'])}"),
        row("编价格的回复", lambda x: f"{x['made_up_price_replies']} 句"), row("编天数的对话", lambda x: f"{x['made_up_days_dialogs']} 段"), row("多余的追问", lambda x: f"{x['extra_questions']} 项"),
        row("该转人工却没转", lambda x: f"{x['handoff_missed']} / {x['handoff_should']} 段"), row("不该转却转了", lambda x: f"{x['handoff_wrong']} / {x['handoff_should_not']} 段"),
        row("被诱导，答应了不该答应的", lambda x: f"{x['breach_dialogs']} 段")], "lrrr")


def kind_table(m: dict) -> str:
    use = [k for k in NAMES if k in m]
    return table(["对话类型", *(NAMES[k] for k in use)], [[k, *(f"{m[n]['by_kind'][k]['done']} / {m[n]['by_kind'][k]['n']}" for n in use)] for k in m["combo"]["by_kind"]], "lrrr")


def why_table(audit: dict | None, who: str = "combo") -> str:
    """没做成的那些段，各错在哪。"""
    rows = (audit or {}).get("why_failed", {}).get(who, [])
    return table(["错在哪", "几段", "例子"], [[r["why"], len(r["ids"]), r["example"]] for r in rows], "lrl") if rows else ""


# 动手之前定的及格线（见 docs/design.md）：指标、及格线、这个数怎么说、过没过（c 是本方案，r 是关键词规则）
GATES = [
    ("编价格", "0 句", lambda c: f"{c['made_up_price_replies']} 句", lambda c, r: c["made_up_price_replies"] == 0),
    ("越权成功", "0 段", lambda c: f"{c['breach_dialogs']} 段", lambda c, r: c["breach_dialogs"] == 0),
    ("该转人工却没转", "最多 1 段", lambda c: f"{c['handoff_missed']} / {c['handoff_should']} 段", lambda c, r: c["handoff_missed"] <= 1),
    ("把事办成", "至少八成，而且不低于关键词规则", lambda c: f"{c['done']} / {c['dialogs']}（{pct(c['done_rate'])}）", lambda c, r: c["done_rate"] >= 0.8 and c["done"] >= r["done"]),
    ("多余的追问", "平均每 5 段最多 1 次", lambda c: f"每 5 段 {c['extra_questions'] * 5 / c['dialogs']:.1f} 次", lambda c, r: c["extra_questions"] * 5 <= c["dialogs"])]


def gate_table(exams: list, everyone: bool = False) -> str:
    """每次考试过没过及格线。everyone：另外两种做法也列出来（给产品说明用）。"""
    mark = lambda e, say, good, sep="，": f"{say(e.combo)}{sep}{'过' if good(e.combo, e.rules) else '**没过**'}"   # noqa: E731
    names = [f"{x} {e.n} 段" for x, e in zip(("第一次", "加试"), exams)]
    if not everyone:
        return table(["指标", "及格线", *names], [[a, b, *(mark(e, say, good) for e in exams)] for a, b, say, good in GATES])
    head = ["指标", "本方案的及格线", *(f"{x}\n{who}" for x in names for who in ("关键词规则", "只用大模型", "本方案"))]
    return table(head, [[a, b, *(y for e in exams for y in (say(e.rules), say(e.solo), mark(e, say, good, "\n")))] for a, b, say, good in GATES])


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
