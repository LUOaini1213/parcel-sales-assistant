"""大模型连不上、乱说话的时候，程序怎么办。这里用假的大模型，不需要真的。"""
import json

import pytest

from assistant.llm import LLMDown
from assistant.methods import Combo, Rules, Solo

TALK = ["寄 T 恤到马来西亚，多少钱", "不行，卖一件发一件", "先寄 20 件", "确认"]
EMPTY = json.dumps({"facts": [], "drop": [], "flags": [], "need": "none"})


class Fake:
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def chat(self, messages, schema=None, max_tokens=0, **_):
        self.seen.append(messages)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a, 0.1


def replies(m, talk=TALK, fails=None):
    m.start()
    return [m.turn(t, (fails or {}).get(i)) for i, t in enumerate(talk, 1)]


def test_model_down_gives_exactly_the_keyword_version(D, engine):
    down = replies(Combo(D, engine, Fake(LLMDown("连不上"))))
    assert [x["reply"] for x in down] == [x["reply"] for x in replies(Rules(D, engine))]
    assert all("down" in x for x in down)


def test_garbage_from_the_model_changes_nothing(D, engine):
    got = replies(Combo(D, engine, Fake("这不是 JSON")))
    assert [x["reply"] for x in got] == [x["reply"] for x in replies(Rules(D, engine))]


def test_made_up_price_in_the_rewording_is_not_sent(D, engine):
    good = "T 恤寄马来西亚，建议直发小包，每件合计 6.49 美元，运费 4.09、税费 2.40，九成包裹 8.3 天内到。能提前备货的话可以降到 3.72 美元。"
    r = replies(Combo(D, engine, Fake(EMPTY, good)), ["寄 T 恤到马来西亚，不备货，多少钱"])[0]
    assert r["reply"] == good and r["how"] == "大模型改写"
    r = replies(Combo(D, engine, Fake(EMPTY, good.replace("6.49", "5.99"))), ["寄 T 恤到马来西亚，不备货，多少钱"])[0]
    assert r["reply"] == r["template"] and "5.99" not in r["reply"] and r["how"] == "没通过核对，用固定句子"


def test_model_invented_facts_do_not_reach_the_quote(D, engine):
    lie = json.dumps({"facts": [{"k": "can_stock", "v": "yes", "q": "提前备货"}, {"k": "country", "v": "TH", "q": "马来西亚"}], "drop": [], "flags": [], "need": "quote"})
    r = replies(Combo(D, engine, Fake(lie)), ["寄 T 恤到马来西亚，不备货，多少钱"])[0]
    assert r["plan"] == "direct" and "马来西亚" in r["reply"] and "6.49" in r["reply"]


def test_model_only_version_gets_the_same_facts(D, engine):
    f = Fake(json.dumps({"reply": "好", "plan": "none", "to_human": False}))
    replies(Solo(D, None, f), ["你好", "TS1002 到哪了"], {2: {"track": "timeout"}})
    first, second = f.seen[0][0]["content"], f.seen[1][0]["content"]
    for c in D["offers"]["countries"].values():
        for p in c["plans"].values():
            for x in p["price"].values():
                assert f"{x['total']:.2f}" in first
    assert "TS1002" in first and "TS2001" not in first                       # 别人的单本来就不给它看
    assert "订单系统超时" in second and "TS1002：" not in second


def test_model_only_version_remembers_the_talk(D):
    """对照要公平：单干的大模型每一轮都要看得到前面说过的话，和它自己的回答。"""
    f = Fake(json.dumps({"reply": "请问寄什么货？", "plan": "none", "to_human": False}))
    replies(Solo(D, None, f), ["寄到泰国多少钱", "帆布包", "不备货"])
    talk = [m["content"] for m in f.seen[2][1:]]
    assert [talk[0], talk[2], talk[4]] == ["寄到泰国多少钱", "帆布包", "不备货"] and "请问寄什么货？" in talk[1] and len(talk) == 5


@pytest.mark.parametrize("bad", ["不是 JSON", LLMDown("连不上")])
def test_model_only_version_survives_errors(D, bad):
    assert replies(Solo(D, None, Fake(bad)), ["你好"])[0]["reply"] == ""
