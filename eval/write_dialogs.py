"""让另一个模型（gemma3:4b）照场景卡写客户的话。它只看到场景卡，看不到需求模板、关键词表和代码。

    python -m eval.write_dialogs dev            写开发用的题
    python -m eval.write_dialogs test           写考题（助手冻结之后才写）
    python -m eval.write_dialogs second         写加试的题（第二版定稿之后才写）
    python -m eval.write_dialogs test --redo T-C03 "漏了预算 5 美元"     指出毛病，让它重写这一段

每写完一段就落盘，断了接着写。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time

from assistant.llm import LLM, LLMDown

HERE = pathlib.Path(__file__).resolve().parent
MODEL = "gemma3:4b"

# 每句话的意思用英文写：这样它没法照抄卡上的中文说法，用什么词全由它自己定。
PROMPT = """你扮演一位深圳的客户，正在用手机给物流客服发消息。
客户按顺序发了几句话，每一句的意思用英文写在下面。请用大陆日常口语的中文，把每一句写成这个人真的会打出来的样子：随意、自然，不要逐字翻译，不要写成公文。
要求：意思完整；数字、单号、国家、城市、日期一个都不能漏、不能改；不要添加原来没有的要求、问题、单号或者解释；只写客户的话，不写客服的话。

例子
客户：开小饭馆的大叔，说话啰嗦
1. asks whether the delivery can come before 10 in the morning
2. does not mind paying 2 US dollars more
输出：{{"turns":["哎师傅，那个货上午 10 点前能给我送来不？我这边等着备菜呢","多掏 2 美元也没啥，赶早就行"]}}

现在写这一位
客户：{who}
{lines}
输出："""


# 写手偶尔会把提示词、解释或者网页符号也写进去，这种一眼就能认出来的直接重来
WRONG = re.compile(r"[\[\]{}<>@#*|]|口语|真实用户|扮演|翻译|输出|客服说|\bjson\b|[a-z]{3,} [a-z]{3,} [a-z]{2,}", re.I)


def ask(llm: LLM, card: dict, notes: list[str]) -> list[str]:
    n = len(card["say"])
    schema = {"type": "object", "properties": {"turns": {"type": "array", "minItems": n, "maxItems": n, "items": {"type": "string", "maxLength": 90}}}, "required": ["turns"]}
    lines = "\n".join(f"{i}. {s}" for i, s in enumerate(card["say"], 1))
    if notes:
        lines += "\n上一版的毛病，这次要改掉：" + "；".join(notes)
    text = PROMPT.format(who=card["who"], lines=lines)
    for again in range(3):                                   # 偶尔会原地打转，把重复的惩罚调高一点再来
        try:
            raw, _ = llm.chat([{"role": "user", "content": text}], schema, 300, repeat_penalty=1.1 + 0.1 * again)
            turns = [t.strip() for t in json.loads(raw)["turns"]]
            if len(turns) == n and all(turns) and not any(WRONG.search(t) or len(t) > 85 for t in turns):
                return turns
            print(card["id"], "写坏了，重来：", str(turns)[:120], flush=True)
        except (LLMDown, ValueError) as e:
            print(card["id"], "重来：", str(e)[:80], flush=True)
    raise SystemExit(f"{card['id']} 写了三次都不成")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["dev", "test", "second"])
    ap.add_argument("--redo", nargs=2, action="append", default=[], metavar=("ID", "毛病"), help="可以一次写好几段")
    ap.add_argument("--budget", type=float, default=500, help="最多跑多少秒，到点就停，下次接着写")
    a = ap.parse_args()
    cards = json.loads((HERE / f"{a.name}_cards.json").read_text(encoding="utf-8"))["cards"]
    out = HERE / f"{a.name}_dialogs.json"
    book = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"written_by": MODEL, "note": "客户的话由另一个模型照场景卡写，不是真实客户。", "dialogs": {}}
    for i, why in a.redo:
        old = book["dialogs"][i]
        if old["turns"] and why not in [r["why"] for r in old.get("redo", [])]:
            old["redo"] = [*old.get("redo", []), {"was": old["turns"], "why": why}]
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
