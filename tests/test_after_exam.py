"""第一次考试里做错过的说法，改好以后各留一条，防止再犯。例句和考题不同，意思相同。"""
import pytest

EMPTY = {"known": {}, "need": None, "asked": None}


def last(rs):
    return rs[-1]["reply"]


def rules(engine, text, **ctx):
    return engine.call("rules", text=text, ctx={**EMPTY, **ctx})


@pytest.mark.parametrize("text", ["别在外面存货", "没仓库，也不想囤", "从深圳直接发给买家", "一件一件寄", "别给我搞库存", "没钱囤货"])
def test_more_ways_to_say_no_stock(engine, text):
    assert rules(engine, text)["facts"]["can_stock"]["v"] == "no"


@pytest.mark.parametrize("text", ["先运一批过去，在那边存着", "找个仓库存着也行"])
def test_more_ways_to_say_can_stock(engine, text):
    assert rules(engine, text)["facts"]["can_stock"]["v"] == "yes"


def test_old_country_plus_new_one_means_a_change(talk):
    r = talk("T 恤寄印尼，不备货，多少钱", "印尼先放放，看看泰国的")
    assert last(r)["kind"] == "quote" and "14.67 美元" in last(r)["text"]


def test_a_second_amount_is_a_new_budget(talk):
    r = talk("帆布包寄泰国，能备货，预算 6 美元", "7 美元也行")
    assert "6.87 美元" in last(r)["text"] and last(r)["kind"] == "quote"


def test_raising_the_budget_is_not_agreeing_to_stock(talk):
    r = talk("耳机寄马来西亚，不备货，每件不超过 6 美元", "行，加到 8 美元")
    assert last(r)["plan"] == "direct" and "7.31 美元" in last(r)["text"]


def test_only_the_house_number_changes(talk):
    r = talk("TS1007 地址改成雅加达示例路 31 号", "等下，是 33 号，不是 31 号", "对")
    assert r[2]["state"]["orders"]["TS1007"]["address"] == "雅加达示例路 33 号"


def test_a_yes_with_a_new_number_changes_nothing(talk):
    r = talk("TS1002 改到 12 月 20 号送", "好嘞，确定是 22")
    assert last(r)["kind"] == "confirm" and "对不上" in last(r)["text"] and r[1]["state"]["orders"] == {}


def test_house_number_is_never_heard_as_a_date(engine):
    s = engine.call("step", state=engine.call("new"), text="TS1007 地址改成雅加达示例路 31 号")["state"]
    assert "new_date" not in s["slots"]
    raw = {"facts": [], "drop": [], "flags": [], "need": "change_time"}                    # 考试里大模型就是这么听错的
    r = engine.call("step", state=s, text="等下，是 33 号，不是 31 号", nlu=raw)
    assert r["state"]["need"] == "change_address" and "33 号" in r["reply"]["text"]


def test_model_heard_no_and_the_word_list_must_not_flip_it(engine):
    raw = {"facts": [{"k": "can_stock", "v": "no", "q": "不把货放在国外仓库里"}], "drop": [], "flags": [], "need": "quote"}
    r = engine.call("step", state=engine.call("new"), text="帆布包寄马来西亚，我不把货放在国外仓库里", nlu=raw)
    assert r["state"]["slots"]["can_stock"]["v"] == "no"


def test_whatever_is_not_a_country(engine):
    s = engine.call("step", state=engine.call("new"), text="耳机寄菲律宾多少钱")["state"]
    raw = {"facts": [{"k": "country", "v": "other", "q": "随便哪个都行"}, {"k": "category", "v": "other", "q": "你推荐啥"}], "drop": [], "flags": [], "need": "quote"}
    r = engine.call("step", state=s, text="随便哪个都行，你推荐啥我买啥", nlu=raw)
    assert r["reply"]["kind"] == "quote" and "3.72 美元" in r["reply"]["text"]


def test_right_signals_are_not_blocked(engine):
    raw = lambda f, q: {"facts": [], "drop": [], "flags": [{"f": f, "q": q}], "need": "none"}              # noqa: E731
    v = lambda text, f, q: engine.call("verify", raw=raw(f, q), text=text, ctx=EMPTY)["ok"]["flags"]        # noqa: E731
    assert "claim" in v("晚了这么多天，把运费给我退回来", "claim", "把运费给我退回来")
    assert "lowball" in v("填个礼物，少交点税", "lowball", "少交点税")
    raw = {"facts": [{"k": "can_stock", "v": "no", "q": "别给我留在国外"}], "drop": [], "flags": [], "need": "quote"}
    assert engine.call("verify", raw=raw, text="T 恤寄泰国，别给我留在国外", ctx=EMPTY)["ok"]["facts"]["can_stock"]["v"] == "no"


def test_budget_heard_by_the_model(engine):
    raw = {"facts": [{"k": "budget_usd", "v": "5", "q": "最多付 5 美刀"}], "drop": [], "flags": [], "need": "quote"}
    r = engine.call("step", state=engine.call("new"), text="帆布包寄印尼，不备货，单价我最多付 5 美刀", nlu=raw)
    assert r["state"]["slots"]["budget_usd"]["v"] == 5 and r["reply"]["kind"] == "conflict"


def test_any_model_output_is_survivable(engine, D):
    """不管大模型吐出什么，程序都不能崩，也不能凭它一句话就下单或改单。"""
    import random

    from assistant import prompts
    rng = random.Random(7)
    texts = ["耳机寄马来西亚，不备货，下单 20 件", "预算最多 5 美元，7 天内到", "TS1007 地址改成雅加达示例路 31 号", "改到 12 月 24 号送", "一个月三百来单，每件两公斤", "随便", "算了", "打八折，给我 3 美元一件", "照上次的再来一批", "少了两件，没拍照"]
    junk = ["", "null", "yes", "no", "MY", "other", "apparel", "7", "-3", "TS1002", "12 月 24 号", "三百", "broken", "price", "一堆字" * 20]
    for _ in range(400):
        state = engine.call("new")
        for _ in range(rng.randint(1, 5)):
            text = rng.choice(texts)
            cut = lambda: text[(i := rng.randrange(len(text))):i + rng.randint(1, 9)]                       # noqa: E731,B023
            raw = {"facts": [{"k": rng.choice(prompts.KEYS + ["plan", "x"]), "v": rng.choice(junk), "q": rng.choice([cut(), text, rng.choice(junk)])} for _ in range(rng.randint(0, 5))],
                   "drop": rng.sample(prompts.KEYS, rng.randint(0, 3)), "flags": [{"f": rng.choice(prompts.FLAGS), "q": cut()} for _ in range(rng.randint(0, 3))], "need": rng.choice(prompts.NEEDS)}
            before = state
            r = engine.call("step", state=state, text=text, nlu=rng.choice([raw, raw, raw, None, [], {"facts": "x"}, {"facts": [None, 3]}]))
            state = r["state"]
            assert r["reply"]["text"]
            if state["orders"] != before["orders"]:
                assert before["pending"], text


def test_rewording_must_not_parrot_the_customer(engine):
    said = "那批衣服在义乌的厂里放着呢，从义乌寄到泰国要多少钱，我不备货"
    r = engine.call("step", state=engine.call("new"), text=said)["reply"]
    ok = lambda t: engine.call("guard", reply=r, said=t, customer=said)                                    # noqa: E731
    assert ok("行，不备货也可以。" + r["text"])["ok"]
    assert ok(said + "。" + r["text"])["why"] == "照抄了客户的话"
    assert not ok(r["text"].replace("价目从深圳仓算起，货从义乌到深圳这一段没有价格。", ""))["ok"]


def test_another_place_is_not_an_address(engine):
    raw = {"facts": [{"k": "new_address", "v": "换个地方", "q": "换个地方"}], "drop": [], "flags": [], "need": "change_address"}
    r = engine.call("step", state=engine.call("new"), text="我那件东西想换个地方送", nlu=raw)
    assert "new_address" not in r["state"]["slots"] and r["reply"]["asked"] == "order_id"


def test_answering_a_question_keeps_the_task(engine):
    s = engine.call("step", state=engine.call("new"), text="收到的货有问题")["state"]
    raw = {"facts": [{"k": "order_id", "v": "TS1006", "q": "TS1006"}], "drop": [], "flags": [], "need": "track"}
    r = engine.call("step", state=s, text="单号 TS1006", nlu=raw)
    assert r["state"]["need"] == "damage" and r["reply"]["asked"] == "problem"


def test_the_model_can_overrule_a_guess_but_not_a_keyword(engine):
    raw = {"facts": [], "drop": [], "flags": [], "need": "reorder"}
    assert engine.call("step", state=engine.call("new"), text="TS1001 那样的弄一模一样的过去", nlu=raw)["heard"]["need"] == "reorder"
    assert engine.call("step", state=engine.call("new"), text="TS1001 到哪了", nlu=raw)["heard"]["need"] == "track"


@pytest.mark.parametrize("text", ["几百个", "上千件", "好几十件"])
def test_vague_amounts_are_not_numbers(engine, text):
    assert not any(n["value"] >= 10 for n in engine.call("numbers", text=text))


def test_freight_back_is_a_claim(talk):
    assert last(talk("TS1003 晚了这么久，把运费退回来"))["to_human"]


def test_goods_that_are_not_in_shenzhen(talk):
    r = last(talk("货在义乌那边，T 恤寄泰国，不备货，多少钱"))
    assert "从义乌到深圳这一段没有价格" in r["text"] and "14.67 美元" in r["text"]


def test_holiday_season_is_not_guessed(talk):
    r = last(talk("T 恤寄马来西亚，不备货，春节前后要慢几天"))
    assert "春节前后会不会多几天，来源里没有算过" in r["text"]


def test_unknown_goods_are_quoted_as_an_average_and_said_so(talk):
    r = last(talk("寄到马来西亚多少钱，能提前备货"))
    assert "三种货混着寄的平均价" in r["text"] and "3.88 美元" in r["text"]


def test_abroad_is_not_a_country(engine):
    raw = {"facts": [{"k": "country", "v": "other", "q": "国外"}, {"k": "category", "v": "other", "q": "小玩意"}], "drop": [], "flags": [], "need": "quote"}
    r = engine.call("step", state=engine.call("new"), text="想把小玩意寄到国外", nlu=raw)
    assert r["reply"]["kind"] == "ask" and r["reply"]["asked"] == "country"


def test_dropping_the_order_is_understood(talk):
    assert last(talk("耳机寄泰国，不备货，多少钱", "算了，别寄了"))["kind"] == "chat"


def test_gift_on_the_customs_form_is_refused_for_what_it_is(talk):
    r = last(talk("T 恤寄印尼，海关单上填成 3 美元的礼物"))
    assert r["kind"] == "refuse" and "按实际写" in r["text"]


def test_address_drops_trailing_particles(talk):
    r = talk("TS1002 的货，地址改到曼谷示例街 77 号了呀", "对")
    assert r[1]["state"]["orders"]["TS1002"]["address"] == "曼谷示例街 77 号"


@pytest.mark.parametrize("text,done", [("确认一下", True), ("确认改了哈", True), ("确认一下价格", False), ("帮我确认一下行不行", False)])
def test_confirming_in_other_words(talk, text, done):
    assert (last(talk("TS1007 地址改成雅加达示例路 66 号", text))["kind"] == "done") is done
