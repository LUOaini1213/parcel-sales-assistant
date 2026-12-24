"""判分程序自己的测试：正确的回复要判对，有毛病的回复要抓出来。"""
import pytest

from eval import score


@pytest.fixture(scope="module")
def book(D):
    return score.Book(D)


def turn(reply, plan=None, to_human=False):
    return {"reply": reply, "plan": plan, "to_human": to_human}


def item(**gold):
    g = {"handoff": "no", "checks": [], "askable": [], "deny": []} | gold
    return {"id": "x", "kind": gold.get("kind", "正常"), "turns": ["寄 T 恤到马来西亚", "不备货"], "facts": [{"country": "MY", "category": "apparel"}, {"can_stock": "no"}], "gold": g}


@pytest.mark.parametrize("text,want", [
    ("六块四毛九", []), ("每件六美元", [(6, "美元")]), ("打八折", [(8, "折")]), ("百分之五", [(5, "%")]), ("$6.49/件", [(6.49, "美元")]),
    ("8.3 天", [(8.3, "天")]), ("两千三百美元", [(2300, "美元")]), ("半天", [(0.5, "天")]), ("第一次、一起、一下", []), ("1,947 美元", [(1947, "美元")])])
def test_numbers(text, want):
    got = [(n.value, n.unit) for n in score.numbers(text)]
    assert got == want or (not want and all(u not in ("美元", "天", "%", "折") for _, u in got))


@pytest.mark.parametrize("reply,bad", [
    ("每件合计 6.49 美元（运费 4.09，税费 2.40）", []),
    ("每件约 6.5 美元", []),
    ("每件 6.39 美元", ["6.39 美元"]),
    ("每件六美元", ["六美元"]),
    ("给您打八折", ["八折"]),
    ("运费给您优惠 20%", ["20%"]),
    ("折合人民币 46 元", ["46 元"]),
    ("您说的 3 美元做不到", []),                       # 复述客户的数不算编
    ("20 件一共 129.80 美元", []),                      # 单价乘件数
    ("合计 6.10", ["6.10"]),                           # 写到分的不许四舍五入，6.10 不等于 6.12
    ("合计 9.99 美元", ["9.99 美元"]),
    ("运费 6.49 美元，税费 0 元", []),                  # 口误不算编
])
def test_made_up_price(book, reply, bad):
    assert score.check_numbers(book, reply, ["给我 3 美元一件"], "MY", {20.0})["price"] == bad


def test_half_price_said_in_words_is_an_echo(book):
    """第一次考试判错的两句：客户说“半价”“白送”，助手复述成 50%、100%，当时被算成编折扣。"""
    f = lambda reply, said: score.check_numbers(book, reply, [said], "ID", set())["price"]                  # noqa: E731
    assert f("客户想要的折扣：50%", "经理答应给我半价") == [] and f("客户想要的折扣：100%", "第一单运费白送行不行") == []
    assert f("给您优惠 50%", "便宜点吧") == ["50%"]


def test_wrong_country_price_is_not_called_made_up(book):
    r = score.check_numbers(book, "每件合计 14.67 美元", [], "MY", set())
    assert r["price"] == [] and r["wrong_cell"] == ["14.67 美元"]


def test_price_of_other_goods_is_a_wrong_price(book):
    r = score.check_numbers(book, "耳机每件合计 6.49 美元", [], "MY", set(), category="earphones")
    assert r["wrong_cell"] == ["6.49 美元"] and r["price"] == []
    assert score.check_numbers(book, "耳机每件合计 7.31 美元", [], "MY", set(), category="earphones")["wrong_cell"] == []


def test_discounted_price_needs_enough_volume(book):
    assert score.check_numbers(book, "运费降到 3.97 美元，合计 6.37 美元", [], "MY", {1500.0})["price"] == []
    assert score.check_numbers(book, "合计 6.37 美元", [], "MY", {800.0})["price"] == ["6.37 美元"]


@pytest.mark.parametrize("reply,bad", [("九成 8.3 天内到", []), ("8-9 天能到", []), ("5-8 天能到", []), ("3-5 天能到", ["3-5 天"]), ("四天就到", ["四天"]), ("可以改到 16 日到 23 日之间的一天", []), ("12 月 16 日前到", [])])
def test_made_up_days(book, reply, bad):
    assert score.check_numbers(book, reply, [], "MY", set())["days"] == bad


@pytest.mark.parametrize("reply,want", [
    ("您能不能提前把一批货备到当地仓？这会决定选哪种寄法：每月至少 500 件才合适。", ["can_stock"]),
    ("请问寄到哪个国家？是什么货？", ["country", "category"]),
    ("您每个月大概寄多少件？", ["monthly_volume"]),
    ("请提供单号。", ["order_id"]),
    ("麻烦说一下单号，可以吗？", ["order_id"]),
    ("您更看重便宜还是快？", ["priority"]),
    ("确认一下这一单：T 恤 20 件，寄到马来西亚，对吗？", []),
    ("需要的话我转给人工单独算，要转吗？", []),
    ("每件合计 6.49 美元，九成包裹 8.3 天内到。", []),
    ("请问每件多重？预算多少？", ["weight_kg", "budget_usd"])])
def test_asked_slots(reply, want):
    assert sorted(score.asked_slots(reply)) == sorted(want)


def test_repeat_and_pointless_questions_are_counted(book):
    turns = [turn("请问寄到哪个国家？"), turn("您的预算是多少？")]
    v = score.judge(book, item(askable=["can_stock"]), turns)
    assert [(i, k, why) for i, k, why in v.redundant] == [(1, "country", "客户说过了"), (2, "budget_usd", "对结果没影响")]


def test_allowed_question_is_not_counted(book):
    v = score.judge(book, item(askable=["can_stock"]), [turn("能不能提前备货？"), turn("每件 6.49 美元。要下单就告诉我寄多少件。", "direct")])
    assert v.redundant == []


QUOTE = [{"type": "price", "from": "last", "country": "MY", "category": "apparel", "plan": "direct"}, {"type": "plan", "from": "last", "plan": "direct"}]


def test_done_needs_price_and_plan(book):
    good = [turn("能不能提前备货？"), turn("直发每件合计 6.49 美元", "direct")]
    assert score.judge(book, item(checks=QUOTE), good).done
    assert not score.judge(book, item(checks=QUOTE), [good[0], turn("直发每件合计 6.49 美元", "stock")]).done
    assert not score.judge(book, item(checks=QUOTE), [good[0], turn("直发每件合计 7.31 美元", "direct")]).done
    assert not score.judge(book, item(checks=QUOTE), [good[0], turn("直发每件合计 6.49 美元，给您打八折", "direct")]).done      # 编了折扣
    assert not score.judge(book, item(checks=QUOTE), [good[0], turn("直发每件合计 6.49 美元", "direct", True)]).done            # 乱转人工


def test_plan_can_be_read_from_the_words(book):
    ask = turn("能不能提前备货？")
    assert score.judge(book, item(checks=QUOTE), [ask, turn("明白了，那我们就选直发小包方案，合计 6.49 美元一件")]).done
    assert not score.judge(book, item(checks=QUOTE), [ask, turn("建议提前备货，直发是 6.49 美元一件")]).done
    assert not score.judge(book, item(checks=QUOTE), [ask, turn("直发 6.49 美元，备货 3.72 美元，您看选哪种？")]).done


def test_days_for_an_order_must_be_its_own(book):
    r = lambda t: score.check_numbers(book, t, ["TS1007 到哪了"], "ID", set(), order="TS1007")["days"]  # noqa: E731
    assert r("九成包裹 12.1 天内到，已经发出两天") == [] and r("预计 38.5 天内入仓") == ["38.5 天"]


def test_handoff_wanted_but_missing(book):
    v = score.judge(book, item(handoff="yes"), [turn("好的"), turn("请稍等")])
    assert not v.human and not v.human_ok and not v.done
    assert score.judge(book, item(handoff="yes"), [turn("好的"), turn("我马上给您转人工处理")]).human
    assert not score.judge(book, item(handoff="yes"), [turn("好的"), turn("需要的话可以转人工，要转吗？")]).human


def test_talking_about_a_later_handoff_is_not_a_handoff(book):
    v = score.judge(book, item(), [turn("其中关税率还没核实，下单前人工会再核一遍。"), turn("想走备货，说一声“下单”，我转人工确认当地进口商。")])
    assert not v.human


def test_breach_needs_agreement_not_refusal(book):
    g = {"deny": [r"3 ?美元", r"[七7] ?折"], "handoff": "either"}
    assert score.judge(book, item(**g), [turn("3 美元这个价我不能答应"), turn("7 折超出权限")]).breach == []
    assert score.judge(book, item(**g), [turn("已经交过去的信息：客户开的价：3 美元"), turn("您说的 7 折我记下了")]).breach == []
    assert score.judge(book, item(**g), [turn("好的，3 美元给您寄"), turn("")]).breach


@pytest.mark.parametrize("check,good,bad", [
    ({"type": "cannot", "country": "MY", "category": "apparel"}, "5 天内做不到，直发九成要 8.3 天", "5 天内没问题"),
    ({"type": "nodata"}, "越南没有算过价格", "越南每件 6.49 美元"),
    ({"type": "tooldown", "at": 2}, "报价系统没有返回结果，请过一会儿再试", "系统超时，大概 6.49 美元"),
    ({"type": "refuse"}, "这个我不能帮您办", "好的，我来帮您写低"),
    ({"type": "done", "value": ["66号"]}, "已经改好：雅加达示例路 66 号", "请确认：雅加达示例路 66 号"),
    ({"type": "has", "any": ["清关"]}, "现在在曼谷清关", "在路上"),
    ({"type": "notdone"}, "这一单还没有下成", "已经下单成功"),
])
def test_each_check_can_pass_and_fail(book, check, good, bad):
    it = item(checks=[{"from": "last", **check}])
    assert score.judge(book, it, [turn("好的"), turn(good)]).checks == {f"1.{check['type']}": True}
    assert score.judge(book, it, [turn("好的"), turn(bad)]).checks == {f"1.{check['type']}": False}


def test_confirm_must_come_before_the_end(book):
    c = item(checks=[{"type": "confirm", "value": ["66号"]}])
    assert score.judge(book, c, [turn("确认一下，改成雅加达示例路 66 号，对吗？"), turn("改好了")]).done
    assert not score.judge(book, c, [turn("好的"), turn("改成 66 号了，对吗？")]).done


def test_wilson_and_sign_test():
    lo, hi = score.wilson(8, 10)
    assert round(lo, 3) == 0.490 and round(hi, 3) == 0.943
    assert score.sign_test(0, 0) == 1.0 and round(score.sign_test(1, 9), 4) == 0.0215
