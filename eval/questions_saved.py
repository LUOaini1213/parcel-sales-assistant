"""少问几句，会不会选错寄法？把每一种客户都试一遍，不抽样。

客户有四项情况：寄到哪国（4 种）、寄什么（3 种）、能不能备货（2 种）、更看重便宜还是快（2 种），一共 48 种。
每位客户开口只说“想寄东西出去，多少钱”，助手问什么就如实答什么。比的是“四项全问一遍”。

    python -m eval.questions_saved        写 results/questions_saved.json
"""
from __future__ import annotations

import itertools
import json

from assistant.bridge import ROOT, Engine

SAY = {"country": {"MY": "马来西亚", "ID": "印尼", "TH": "泰国", "PH": "菲律宾"}, "category": {"apparel": "T 恤", "earphones": "无线耳机", "bags": "帆布包"},
       "can_stock": {"yes": "能提前备货", "no": "不备货"}, "priority": {"price": "便宜优先", "speed": "要快"}}


def ask_until_quote(e: Engine, who: dict, opening: str) -> dict:
    state, text, asked = e.call("new"), opening, []
    while True:
        r = e.call("step", state=state, text=text)
        state, reply = r["state"], r["reply"]
        if reply["kind"] == "quote":
            slots = {k: x["v"] for k, x in state["slots"].items()}
            return {"asked": asked, "plan": reply["plan"], "guessed": sorted(k for k, x in state["slots"].items() if x["from"] == "default"), "category": slots.get("category", "mix")}
        assert reply["kind"] == "ask" and len(asked) < 4, (who, reply)
        asked.append(reply["asked"])
        text = SAY[reply["asked"]][who[reply["asked"]]]


def build() -> dict:
    out = {}
    with Engine() as e:
        for name, told in (("开口什么都没说", ()), ("开口就说了国家和货物", ("country", "category"))):
            asked, same, exact, n = 0, 0, 0, 0
            for vals in itertools.product(*SAY.values()):
                who = dict(zip(SAY, vals))
                opening = "想寄东西出去，多少钱" if not told else f"{SAY['category'][who['category']]}寄{SAY['country'][who['country']]}多少钱"
                r = ask_until_quote(e, who, opening)
                full = e.call("choose", slots=who)["plan"]                       # 四项全知道时选哪种
                n, asked, same = n + 1, asked + len(r["asked"]), same + (r["plan"] == full)
                exact += r["category"] == who["category"]
            out[name] = {"customers": n, "full_checklist": 4 - len(told), "asked_average": round(asked / n, 2), "same_plan": same, "exact_goods_price": exact}
    return out


def main() -> None:
    r = build()
    (ROOT / "results" / "questions_saved.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
