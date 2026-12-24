"""需求模板是给程序用的，不是摆设：缺一项、写错一个名字，这里就会报错。"""
import re

KEYS = {"id", "name", "stage", "first", "goal", "vague", "keywords", "required", "useful", "optional", "tool", "changes_state", "bounds", "can_answer", "done_when", "handoff_when"}


def test_ten_templates_cover_the_whole_chain(D):
    assert len(D["templates"]) == 10
    assert {t["stage"] for t in D["templates"].values()} == {"售前", "成交", "履约", "售后", "再合作"}


def test_every_template_is_complete(D):
    for t in D["templates"].values():
        assert set(t) == KEYS, t["id"]
        assert set(t["required"]) | set(t["useful"]) | set(t["optional"]) <= set(D["slots"]) | {"plan"}, t["id"]
        assert t["vague"] and t["bounds"] and t["handoff_when"] and t["done_when"] and t["goal"]


def test_questions_ask_one_thing_and_defaults_are_real_values(D):
    for t in D["templates"].values():
        for k in t["required"] + t["useful"]:
            s = D["slots"][k]
            assert s["ask"].count("？") == 1, k
        for k in t["useful"]:
            assert D["slots"][k]["default"] in D["slots"][k]["values"] and D["slots"][k]["default_text"]


def test_vague_sayings_reach_their_template(D, engine):
    """模板里写的含糊说法，关键词规则自己就要能对上；“问价”那几句例外的在这里列明。"""
    wrong = []
    for t in D["templates"].values():
        for text in t["vague"]:
            got = engine.call("rules", text=text, ctx={"known": {}, "need": None, "asked": None})["need"]
            if got != t["id"]:
                wrong.append((t["id"], text, got))
    assert wrong == []


def test_limits_shown_in_templates_have_values(D):
    names = {m for t in D["templates"].values() for s in t["bounds"] + t["handoff_when"] for m in re.findall(r"\{(\w+)\}", s)}
    assert names <= {"max_qty", "reschedule", "tiers"}
