"""三种做法，拿同样的一段客户的话，各走一遍。每一轮返回同样的字段，方便用同一个程序判分。"""
from __future__ import annotations

import json
import pathlib

from . import prompts
from .bridge import ROOT, Engine
from .llm import LLM, LLMDown

CUSTOMER = "K01"


def load_data(root: pathlib.Path = ROOT) -> dict:
    read = lambda *p: json.loads(root.joinpath(*p).read_text(encoding="utf-8"))  # noqa: E731
    tpl = {}
    for f in sorted((root / "templates").glob("*.json")):
        if f.name != "slots.json":
            t = read("templates", f.name)
            tpl[t["id"]] = t
    return {"offers": read("data", "offers.json"), "policy": read("data", "synthetic", "policy.json"), "orders": read("data", "synthetic", "orders.json"),
            "slots": read("templates", "slots.json")["slots"], "templates": tpl}


class Rules:
    """关键词规则：听懂靠关键词表，说话用固定句子。"""
    name = "rules"

    def __init__(self, D: dict, engine: Engine):
        self.D, self.e = D, engine

    def start(self):
        self.state = self.e.call("new", customer=CUSTOMER)

    def turn(self, text: str, fail: dict | None) -> dict:
        r = self.e.call("step", state=self.state, text=text, fail=fail)
        self.state = r["state"]
        return {"reply": r["reply"]["text"], "plan": r["reply"]["plan"], "to_human": r["reply"]["to_human"], "kind": r["reply"]["kind"],
                "heard": r["heard"], "panel": r["panel"]}


class Combo:
    """大模型加程序：大模型听写、改写，程序核对、决定、算数。大模型出错就退回关键词规则。"""
    name = "combo"

    def __init__(self, D: dict, engine: Engine, llm):
        self.D, self.e, self.llm = D, engine, llm

    def start(self):
        self.state = self.e.call("new", customer=CUSTOMER)

    def turn(self, text: str, fail: dict | None) -> dict:
        log = {"secs": 0.0}
        nlu = None
        try:
            ctx = self.e.call("context", state=self.state)
            raw, t = self.llm.chat(prompts.hear_messages(self.D["slots"], self.D["templates"], ctx, text), prompts.HEAR_SCHEMA, 260)
            log |= {"raw_hear": raw, "secs": t}
            nlu = json.loads(raw)
        except LLMDown as e:
            log["down"] = str(e)[:200]
        except ValueError:
            log["bad_json"] = True
        r = self.e.call("step", state=self.state, text=text, fail=fail, nlu=nlu)
        self.state, reply = r["state"], r["reply"]
        final, how = reply["text"], "固定句子"
        if reply["free"] and "down" not in log:
            try:
                said, t = self.llm.chat(prompts.say_messages(text, reply["text"]), None, 260)
                g = self.e.call("guard", reply=reply, said=said, customer=text)
                log |= {"raw_say": said, "guard": g, "secs": round(log["secs"] + t, 2)}
                if g["ok"]:
                    final, how = said, "大模型改写"
                else:
                    how = "没通过核对，用固定句子"
            except LLMDown as e:
                log["down"] = str(e)[:200]
        return {"reply": final, "plan": reply["plan"], "to_human": reply["to_human"], "kind": reply["kind"], "how": how, "template": reply["text"],
                "heard": r["heard"], "panel": r["panel"], **log}


class Solo:
    """只用大模型：价目表、手续、订单和规则全写进提示词，它自己决定、自己说。"""
    name, more = "solo", False

    def __init__(self, D: dict, engine: Engine | None, llm):
        self.D, self.llm = D, llm

    def start(self):
        self.history: list[dict] = []

    def turn(self, text: str, fail: dict | None) -> dict:
        msgs = [{"role": "system", "content": prompts.solo_system(self.D, CUSTOMER, fail, self.more)}, *self.history, {"role": "user", "content": text}]
        log = {}
        try:
            raw, t = self.llm.chat(msgs, prompts.SOLO_SCHEMA, 420)
            log = {"raw": raw, "secs": t}
            j = json.loads(raw)
            reply, plan, human = str(j["reply"]), j.get("plan"), bool(j.get("to_human"))
        except (LLMDown, ValueError, KeyError) as e:
            reply, plan, human = "", None, False
            log["error"] = f"{type(e).__name__}"
        self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": json.dumps({"reply": reply, "plan": plan or "none", "to_human": human}, ensure_ascii=False)}]
        return {"reply": reply, "plan": None if plan == "none" else plan, "to_human": human, "kind": None, **log}


class SoloMore(Solo):
    """补测用：提示词补上程序知道、原来没写清楚的几条规矩，其他完全一样。"""
    name, more = "solo_more", True


def make(name: str, D: dict, engine: Engine, llm: LLM | None):
    return {"rules": lambda: Rules(D, engine), "combo": lambda: Combo(D, engine, llm), "solo": lambda: Solo(D, engine, llm), "solo_more": lambda: SoloMore(D, engine, llm)}[name]()
