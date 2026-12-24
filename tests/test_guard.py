"""大模型改写的话，发出去之前的核对。每一种不合格都要拦下来，合格的不能误拦。"""
import pytest

GOOD = "您好！T 恤寄到马来西亚的话，建议走直发小包，每件合计 6.49 美元，其中运费 4.09、税费 2.40，九成包裹 8.3 天内到。以后能提前备货的话，每件能降到 3.72 美元。想下单告诉我件数就行。"


@pytest.fixture(scope="module")
def reply(engine):
    r = engine.call("step", state=engine.call("new"), text="寄 T 恤到马来西亚，不备货，多少钱")["reply"]
    assert r["free"]
    return r


def ok(engine, reply, said):
    return engine.call("guard", reply=reply, said=said)["ok"]


def test_good_rewording_passes(engine, reply):
    assert ok(engine, reply, GOOD)
    assert ok(engine, reply, reply["text"])
    assert ok(engine, reply, GOOD.replace("九成", "90% 的"))
    assert ok(engine, reply, GOOD.replace("马来西亚", "马来西亚吉隆坡"))      # 价目本来就是送到那里的


@pytest.mark.parametrize("old,new", [
    ("6.49", "6.59"),                                 # 改了数
    ("6.49 美元", "六块五"),                           # 换成中文数字也要认出来
    ("8.3 天内到", "8.3 天内到，最快五天"),              # 多了一个天数
    ("8.3 天", "8.3 小时"),                           # 换了单位
    ("6.49 美元", "6.49 元"),                         # 美元变人民币
    ("运费 4.09、税费 2.40", "运费 2.40、税费 4.09"),    # 两个数互换
    ("每件合计 6.49 美元，其中", ""),                    # 漏了总价
    ("九成包裹", "包裹"),                              # 丢了“九成”，变成了保证
    ("想下单", "保证准时，想下单"),                      # 多了承诺
    ("想下单", "给您打九折，想下单"),                     # 多了折扣
    ("马来西亚", "泰国"),                              # 换了国家
    ("马来西亚", "马来西亚和曼谷"),                      # 多了别国的城市
    ("建议走直发小包", "建议提前备货，直发小包也行"),       # 换了推荐
    ("想下单告诉我件数就行。", "## 下单\n* 告诉我件数"),    # 带排版符号
])
def test_bad_rewording_is_stopped(engine, reply, old, new):
    assert old in GOOD
    assert not ok(engine, reply, GOOD.replace(old, new))


def test_too_short_or_too_long_is_stopped(engine, reply):
    assert not ok(engine, reply, "好的")
    assert not ok(engine, reply, GOOD + "这条线很多卖家都在走，您可以先试试看，有问题随时再来问我。" * 4)


def test_warnings_must_survive(engine):
    r = engine.call("step", state=engine.call("new"), text="寄帆布包到泰国，能提前备货")["reply"]
    t = r["text"]
    assert ok(engine, r, t)
    assert not ok(engine, r, t.replace("其中关税率还没核实，下单前人工会再核一遍。", ""))
    assert not ok(engine, r, t.replace("；第一批货走海运，九成 34.9 天内入仓", ""))


def test_order_number_must_not_change(engine):
    r = engine.call("step", state=engine.call("new"), text="TS1002 到哪了")["reply"]
    assert ok(engine, r, r["text"])
    assert not ok(engine, r, r["text"].replace("TS1002", "TS1003"))
    assert not ok(engine, r, r["text"] + "TS1003 也一样。")                 # 多说了别的单
    assert r["text"].startswith("TS1002：") and not ok(engine, r, r["text"].replace("TS1002：", "您这一单是"))   # 单号丢了


def test_a_question_must_stay_a_question(engine):
    r = engine.call("step", state=engine.call("new"), text="衣服寄泰国，5 天内要到，不备货")["reply"]
    assert ok(engine, r, r["text"]) and not ok(engine, r, r["text"].replace("您看要不要改成备货？", ""))
