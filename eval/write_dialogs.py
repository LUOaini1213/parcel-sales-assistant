"""让另一个模型（gemma3:4b）照场景卡写客户的话。它只看到场景卡，看不到需求模板、关键词表和代码。

    python -m eval.write_dialogs dev            写开发用的题
    python -m eval.write_dialogs test           写考题（助手冻结之后才写）
    python -m eval.write_dialogs test --redo T-C03 "the budget of 5 US dollars is missing"     指出毛病，让它重写这一段

每写完一段就落盘，断了接着写。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

from assistant.llm import LLM

HERE = pathlib.Path(__file__).resolve().parent
MODEL = "gemma3:4b"

# 场景卡用英文写：这样它没法照抄卡上的中文说法，用什么词全由它自己定。
PROMPT = """You are role-playing a customer in Shenzhen who is typing in a chat window to a shipping company's customer service.
Customer: {who}
The customer sends {n} message(s), in this order. The meaning of each message is given below in English.
Write each message in casual Simplified Chinese, the way this person would really type it on a phone: colloquial, everyday words, not a literal translation, not formal.
Keep the full meaning. Every number, order number, place and date must be there and must not change. Write only the customer's messages, never the reply, and do not add other requests.
{lines}"""


def ask(llm: LLM, card: dict, notes: list[str]) -> list[str]:
    n = len(card["say"])
    schema = {"type": "object", "properties": {"turns": {"type": "array", "minItems": n, "maxItems": n, "items": {"type": "string"}}}, "required": ["turns"]}
    text = PROMPT.format(who=card["who"], n=n, lines="\n".join(f"{i}. {s}" for i, s in enumerate(card["say"], 1)))
    if notes:
        text += "\nYour last version had these problems, fix them: " + "; ".join(notes)
    raw, _ = llm.chat([{"role": "user", "content": text}], schema, 400)
    turns = [t.strip() for t in json.loads(raw)["turns"]]
    if len(turns) != n or not all(turns):
        raise ValueError(f"句数不对：{turns}")
    return turns


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["dev", "test"])
    ap.add_argument("--redo", nargs=2, metavar=("ID", "毛病"))
    ap.add_argument("--budget", type=float, default=500, help="最多跑多少秒，到点就停，下次接着写")
    a = ap.parse_args()
    cards = json.loads((HERE / f"{a.name}_cards.json").read_text(encoding="utf-8"))["cards"]
    out = HERE / f"{a.name}_dialogs.json"
    book = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"written_by": MODEL, "note": "客户的话由另一个模型照场景卡写，不是真实客户。", "dialogs": {}}
    if a.redo:
        old = book["dialogs"][a.redo[0]]
        old["redo"] = [*old.get("redo", []), {"was": old["turns"], "why": a.redo[1]}]
        old["turns"] = None
    llm, t0 = LLM(MODEL), time.time()
    llm.make_room()
    for c in cards:
        d = book["dialogs"].setdefault(c["id"], {"turns": None})
        if d["turns"]:
            continue
        if time.time() - t0 > a.budget:
            print("时间到，下次接着写")
            return 3
        d["turns"] = ask(llm, c, [r["why"] for r in d.get("redo", [])])
        out.write_text(json.dumps(book, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(c["id"], d["turns"], flush=True)
    print("全部写完", len(cards), "段")
    return 0


if __name__ == "__main__":
    sys.exit(main())
