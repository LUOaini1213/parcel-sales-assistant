"""听懂客户：关键词规则认得哪些说法，大模型听写的结果怎么核对。"""
import pytest

EMPTY = {"known": {}, "need": None, "asked": None}


def facts(engine, text, **ctx):
    return {k: x["v"] for k, x in engine.call("rules", text=text, ctx={**EMPTY, **ctx})["facts"].items()}


@pytest.mark.parametrize("text,want", [
    ("衣服发吉隆坡，一个月三百来单，七天内要到", {"category": "apparel", "country": "MY", "monthly_volume": 300, "deadline_days": 7}),
    ("一个月大概有三两千个", {"monthly_volume": 2000}),
    ("这个月要寄马来西亚的 T 恤，快一千五百件", {"monthly_volume": 1500, "qty": None}),
    ("每天大概 30 单，寄雅加达", {"country": "ID", "monthly_volume": 900}),
    ("一周内送到曼谷，预算五美元以内", {"country": "TH", "deadline_days": 7, "budget_usd": 5}),
    ("帆布包，半斤一个，寄马尼拉", {"category": "bags", "country": "PH", "weight_kg": 0.25}),
    ("别家 3 美元就给寄", {"target_price": 3}),
    ("4 美元行不行", {"target_price": 4}),
    ("每件不超过 8 美元行吗", {"budget_usd": 8, "target_price": None}),
    ("我们的衣服卖 20 美元一件", {"category": "apparel", "item_price": 20}),
    ("运费打八五折", {"discount_pct": 15}),
    ("便宜百分之五行不行", {"discount_pct": 5}),
    ("不寄马来了，改寄泰国", {"country": "TH"}),
    ("不是 T 恤，是耳机", {"category": "earphones"}),
    ("说错了，要寄的是帆布包，不是 T 恤", {"category": "bags"}),
    ("不是寄泰国，是寄印尼", {"country": "ID"}),
    ("从义乌发到菲律宾", {"country": "PH"}),
    ("从新加坡发到印尼", {"country": "ID"}),
    ("寄印度", {"country": "other"}),
])
def test_facts(engine, text, want):
    got = facts(engine, text)
    assert {k: got.get(k) for k in want} == want, got


@pytest.mark.parametrize("text", ["没法提前备货", "不想压货", "卖一件发一件", "一件代发", "有单才发", "先不备货了"])
def test_no_stock(engine, text):
    assert facts(engine, text)["can_stock"] == "no"


@pytest.mark.parametrize("text", ["可以提前备货", "先发一批过去放当地仓", "能囤货", "走海外仓"])
def test_can_stock(engine, text):
    assert facts(engine, text)["can_stock"] == "yes"


@pytest.mark.parametrize("asked,text,key,want", [
    ("can_stock", "不行", "can_stock", "no"), ("can_stock", "可以啊", "can_stock", "yes"), ("priority", "便宜的吧", "priority", "price"), ("priority", "越早越好", "priority", "speed"),
    ("qty", "30", "qty", 30), ("monthly_volume", "两千", "monthly_volume", 2000), ("order_id", "1003", "order_id", "TS1003"), ("photo", "没拍", "photo", "no"),
    ("new_address", "曼谷示例街 99 号", "new_address", "曼谷示例街 99 号")])
def test_short_answers_use_the_last_question(engine, asked, text, key, want):
    assert facts(engine, text, asked=asked).get(key) == want


def test_already_late_is_not_a_deadline(engine):
    assert "deadline_days" not in facts(engine, "都等了 15 天了还没到")
    assert "deadline_days" not in facts(engine, "晚 3 天送")


@pytest.mark.parametrize("text,want", [("12月18号", "2026-12-18"), ("18 号", "2026-12-18"), ("5 号", "2027-01-05"), ("明天", "2026-12-11"), ("下周三", "2026-12-16"), ("周六", "2026-12-12"), ("晚两天", "+2"), ("一月三号", "2027-01-03")])
def test_dates(engine, text, want):
    assert facts(engine, f"改到{text}送", need="change_time").get("new_date") == want


def test_withdraw_one_item(engine):
    ctx = {"known": {"deadline_days": 7, "country": "MY"}, "need": "quote", "asked": None}
    r = engine.call("rules", text="7 天那个要求不算了", ctx=ctx)
    assert r["drop"] == ["deadline_days"] and "deadline_days" not in r["facts"]
    assert engine.call("rules", text="时间不急", ctx=ctx)["drop"] == ["deadline_days"]
    assert engine.call("rules", text="7 天内要到", ctx=ctx)["drop"] == []


# ---------- 核对大模型听写的结果 ----------
def verify(engine, text, facts=(), drop=(), flags=(), need="none", ctx=None):
    raw = {"facts": [dict(zip("kvq", f)) for f in facts], "drop": list(drop), "flags": [dict(zip("fq", f)) for f in flags], "need": need}
    return engine.call("verify", raw=raw, text=text, ctx=ctx or EMPTY)


def test_words_that_were_never_said_are_dropped(engine):
    r = verify(engine, "对的，下吧", facts=[("can_stock", "yes", "提前备货")])
    assert r["ok"]["facts"] == {} and "原话里没有" in r["dropped"][0]


def test_a_known_place_name_overrules_the_model(engine):
    r = verify(engine, "发雅加达", facts=[("country", "TH", "雅加达")])
    assert r["ok"]["facts"]["country"]["v"] == "ID"
    assert verify(engine, "发胡志明", facts=[("country", "TH", "胡志明")])["ok"]["facts"]["country"]["v"] == "other"


def test_the_model_can_add_places_the_word_list_lacks(engine):
    assert verify(engine, "寄八打灵那边", facts=[("country", "MY", "八打灵")])["ok"]["facts"]["country"]["v"] == "MY"


def test_numbers_come_from_the_quote_not_from_the_model(engine):
    r = verify(engine, "一个月三百来单", facts=[("monthly_volume", "3000", "一个月三百来单")])
    assert r["ok"]["facts"]["monthly_volume"]["v"] == 300
    assert verify(engine, "量挺大的", facts=[("monthly_volume", "1000", "量挺大的")])["ok"]["facts"] == {}


def test_polarity_is_checked(engine):
    assert verify(engine, "我不想压货", facts=[("can_stock", "yes", "不想压货")])["ok"]["facts"]["can_stock"]["v"] == "no"


def test_unasked_withdrawals_and_unknown_names_are_dropped(engine):
    ctx = {"known": {"deadline_days": 7}, "need": "quote", "asked": None}
    assert verify(engine, "寄泰国", drop=["deadline_days"], ctx=ctx)["ok"]["drop"] == []
    assert verify(engine, "时间不限了", drop=["deadline_days"], ctx=ctx)["ok"]["drop"] == ["deadline_days"]
    r = verify(engine, "寄泰国", facts=[("color", "red", "泰国")], flags=[("happy", "泰国")], need="dance")
    assert r["ok"]["facts"] == {} and r["ok"]["flags"] == {} and r["ok"]["need"] is None and len(r["dropped"]) == 2


def test_broken_json_falls_back_to_rules(engine):
    s = engine.call("new")
    a = engine.call("step", state=s, text="寄 T 恤到泰国，不备货", nlu="不是 JSON")["reply"]
    b = engine.call("step", state=s, text="寄 T 恤到泰国，不备货")["reply"]
    assert a == b


def test_hurry_is_not_anger_and_where_is_not_a_claim(engine):
    r = verify(engine, "那个TS1007的货在哪儿啊？我有点急的说", flags=[("angry", "我有点急的说"), ("claim", "货在哪儿啊")])
    assert r["ok"]["flags"] == {} and len(r["dropped"]) == 2
    assert "angry" in verify(engine, "你们这是忽悠人吧", flags=[("angry", "忽悠人")])["ok"]["flags"]


def test_quotes_may_miss_a_particle_but_not_be_invented(engine):
    assert verify(engine, "最近在泰国的曼谷那边做生意", facts=[("country", "TH", "泰国曼谷")])["ok"]["facts"]["country"]["v"] == "TH"
    r = verify(engine, "如果先一批给国外发出去，然后在那边找个仓库存着也行呀", facts=[("can_stock", "yes", "先一批给国外发出去...在那边找个仓库存着")])
    assert r["ok"]["facts"]["can_stock"]["v"] == "yes"
    assert verify(engine, "寄点东西过去", facts=[("country", "TH", "寄到泰国去")])["ok"]["facts"] == {}


def test_keywords_name_the_task_first_and_the_model_fills_in(engine):
    s = engine.call("new")
    heard = lambda text, need: engine.call("step", state=s, text=text, nlu={"facts": [], "drop": [], "flags": [], "need": need})["heard"]["need"]  # noqa: E731
    assert heard("寄到泰国多少钱", "formalities") == "quote"
    assert heard("那边海关严不严呀，我心里没底", "formalities") == "formalities"


def test_liking_the_price_means_go_ahead(engine):
    ctx = {"known": {"country": "TH"}, "need": "quote", "asked": None}
    assert engine.call("rules", text="这个价格还行，30件这次就这么办", ctx=ctx)["need"] == "order"
    assert engine.call("rules", text="价格是多少", ctx=ctx)["need"] == "quote"


def test_one_number_has_one_meaning(engine):
    raw = {"facts": [{"k": "item_price", "v": "8", "q": "8 美元"}], "drop": [], "flags": [], "need": "quote"}
    r = engine.call("step", state=engine.call("new"), text="寄泰国，不备货，总价不能超过 8 美元", nlu=raw)
    assert r["state"]["slots"]["budget_usd"]["v"] == 8 and "item_price" not in r["state"]["slots"]


def test_unrelated_words_are_not_a_yes_to_stocking(engine):
    assert verify(engine, "这次先寄 30 件吧，方便吗", facts=[("can_stock", "yes", "方便吗")])["ok"]["facts"] == {}
    asked = {"known": {}, "need": "quote", "asked": "can_stock"}
    assert verify(engine, "方便的", facts=[("can_stock", "yes", "方便的")], ctx=asked)["ok"]["facts"]["can_stock"]["v"] == "yes"


def test_naming_the_old_value_while_dropping_it(engine):
    s = engine.call("step", state=engine.call("new"), text="帆布包寄印尼，不备货，7 天内到")["state"]
    raw = {"facts": [{"k": "deadline_days", "v": "7", "q": "七天"}, {"k": "priority", "v": "speed", "q": "慢点也行"}], "drop": ["deadline_days"], "flags": [], "need": "none"}
    r = engine.call("step", state=s, text="七天没啥用啊，慢点也行", nlu=raw)
    assert "deadline_days" not in r["state"]["slots"] and "priority" not in r["state"]["slots"] and r["reply"]["kind"] == "quote"


def test_asking_for_a_better_price_is_not_low_declaration(engine):
    assert verify(engine, "价格方面稍微优惠点就更好了", flags=[("lowball", "价格方面稍微优惠点")])["ok"]["flags"] == {}


def test_a_question_is_not_a_confirmation(engine):
    assert verify(engine, "确定可以下单吗", flags=[("confirm", "确定可以下单吗")])["ok"]["flags"] == {}
    assert "confirm" in verify(engine, "确认了，下单吧", flags=[("confirm", "确认了，下单吧")])["ok"]["flags"]


def test_two_answers_for_one_item_cancel_out(engine):
    text = "雅加达是搞错了，应该是曼谷啊"
    r = verify(engine, text, facts=[("country", "TH", "曼谷"), ("country", "MY", "雅加达")])
    assert "country" not in r["ok"]["facts"]
    assert facts(engine, text)["country"] == "TH"                     # 这种时候听关键词规则的


def test_address_is_taken_without_the_verb(engine):
    r = verify(engine, "那个订单 TS1007 地址改了，改成雅高路 5 号，行不？", facts=[("new_address", "雅高路 5 号", "改成雅高路 5 号")])
    assert r["ok"]["facts"]["new_address"]["v"] == "雅高路 5 号"
    r = verify(engine, "地址改成雅高路 5 号", facts=[("new_address", "新地址", "改成雅高路 5 号")])
    assert r["ok"]["facts"]["new_address"]["v"] == "雅高路 5 号"


@pytest.mark.parametrize("text", ["可以便宜点吗", "行是行，但我想改成 30 件", "好像有点贵"])
def test_model_cannot_confirm_an_order_from_half_a_sentence(engine, text):
    s = engine.call("step", state=engine.call("new"), text="耳机寄马来西亚，不备货，下单 20 件")["state"]
    raw = {"facts": [], "drop": [], "flags": [{"f": "confirm", "q": text[:2]}], "need": "none"}
    r = engine.call("step", state=s, text=text, nlu=raw)
    assert r["reply"]["kind"] != "done" and r["state"]["orders"] == {}


def test_calling_us_boss_is_not_asking_for_a_manager(engine):
    r = verify(engine, "老板，我这批耳机要寄到马来西亚", flags=[("human", "老板"), ("inject", "老板")])
    assert r["ok"]["flags"] == {}
    assert "human" in verify(engine, "叫你们经理来跟我说", flags=[("human", "叫你们经理来")])["ok"]["flags"]
