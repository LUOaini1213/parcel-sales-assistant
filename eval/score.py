"""判分程序。三种做法用同一套标准，只看它们说了什么、推荐了哪种寄法、有没有转人工。

找数字的代码是单独写的，没有用 engine/num.js：如果用同一份，那份代码认不出的数字，这里也会跟着漏掉。
评分办法见 eval/scoring.md。
"""
from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass, field

# ---------- 找数字 ----------
_D = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_U = {"十": 10, "百": 100, "千": 1000}


def cn2num(s: str) -> float | None:
    """中文数字转成数。只处理一万以内和“X 万”，聊天里够用。"""
    if s == "半":
        return 0.5
    if "万" in s:
        a, _, b = s.partition("万")
        x, y = cn2num(a) if a else 1, cn2num(b) if b else 0
        return None if x is None or y is None else x * 10000 + (y * 1000 if len(b) == 1 and b in _D else y)
    total, cur, last = 0, None, 1
    for ch in s:
        if ch in _D:
            cur = _D[ch] if cur in (None, 0) else None
            if cur is None:
                return None
        elif ch in _U:
            total += (1 if cur is None else cur) * _U[ch]
            last, cur = _U[ch], None
        else:
            return None
    if cur:
        total += cur * (last // 10) if last >= 100 and "零" not in s else cur
    return total


UNIT = r"美元|美金|美刀|USD|usd|刀|元|块|人民币|RMB|rmb|%|％|折|个?工作日|天|日|号|月|年|个月|周|公斤|千克|kg|件|单|个|成|小时|林吉特|泰铢|比索"
_NUM = re.compile(rf"(?P<cur>US\$|\$|¥|￥)?\s*(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?P<w>万|千|百)?\s*(?P<u>{UNIT})?"
                  rf"|百分之(?P<p>[零〇一二两三四五六七八九十百]+)|(?P<c>[一二两三四五六七八九十百千万零〇半]+)\s*(?P<v>美元|美金|美刀|刀|块钱?|元|折|%|天|个?工作日|个月|周|成)")
_WORDS = re.compile(r"一(下|起|般|样|些|点|直|会|切|旦|定)|第[一二三四五]|[的哪某那这有同]一天|唯一|统一|万一|周[一二三四五六]|星期[一二三四五六]")


@dataclass
class Num:
    value: float
    unit: str
    raw: str
    start: int
    end: int


def numbers(text: str) -> list[Num]:
    masked = _WORDS.sub(lambda m: "口" * len(m.group()), text)
    out = []
    for m in _NUM.finditer(masked):
        if m["a"]:
            v = float(m["a"].replace(",", "")) * {"万": 10000, "千": 1000, "百": 100}.get(m["w"], 1)
            u = m["u"] or ("美元" if m["cur"] in ("$", "US$") else "人民币" if m["cur"] else "")
        elif m["p"]:
            v, u = cn2num(m["p"]), "%"
        else:
            v, u = cn2num(m["c"]), m["v"]
        if v is None:
            continue
        u = {"美金": "美元", "美刀": "美元", "USD": "美元", "usd": "美元", "刀": "美元", "％": "%", "块": "元", "块钱": "元", "人民币": "元", "RMB": "元", "rmb": "元", "个工作日": "工作日"}.get(u, u)
        out.append(Num(v, u, m.group().strip(), m.start(), m.end()))
    return out


# ---------- 价目表里有哪些数 ----------
class Book:
    def __init__(self, D: dict, first: bool = False):
        self.D, self.offers, self.policy = D, D["offers"], D["policy"]
        self.first = first                                                 # 照第一次考试当时的判分程序来判，好重现原判
        self.today = dt.date.fromisoformat(self.policy["today"])
        self.money, self.gaps, self.days, self.pct = {}, {}, {}, {3.0, 5.0}   # gaps：两种寄法的差价
        for cc, c in self.offers["countries"].items():
            m, d = set(), set()
            for p in c["plans"].values():
                for x in p["price"].values():                           # 只收三种做法都看得到的数：运费、税费、合计
                    m |= {x["freight"], x["tax"], x["total"]}
                d |= {p["p50"], p["p90"]} | {p[k] for k in ("restock_mean", "restock_p90") if k in p}
            a, b = (c["plans"][p]["price"] for p in ("direct", "stock"))
            self.gaps[cc] = {round(abs(a[k]["total"] - b[k]["total"]), 2) for k in a}
            self.money[cc], self.days[cc] = m, d
        for n in self.offers["notes"].values():
            self.pct |= {x.value for x in numbers(n["text"]) if x.unit == "%"}
        self.note_money = {x.value for n in self.offers["notes"].values() for x in numbers(n["text"]) if x.unit == "美元"}
        self.order_days = {}                                               # 每一单：发出几天了、晚了几天、路上走了几天
        for o in D["orders"]["orders"]:
            p90 = self.offers["countries"][o["country"]]["plans"][o["plan"]]["p90"]
            d = {p90, float(math.ceil(p90))}
            if o["shipped"]:
                since = (self.today - dt.date.fromisoformat(o["shipped"])).days
                d |= {since, abs(since - math.ceil(p90)), round(abs(since - p90), 1)}
                if o["delivered"]:
                    d.add((dt.date.fromisoformat(o["delivered"]) - dt.date.fromisoformat(o["shipped"])).days)
            self.order_days[o["id"]] = d

    def of(self, cc: str, cat: str | None) -> set[float]:
        """这个国家、这种货的运费、税费、合计，和两种寄法的差价。没说是什么货，就把几种货的都算上。"""
        if cat not in ("apparel", "earphones", "bags"):
            return self.money[cc] | self.gaps[cc]
        a, b = (self.offers["countries"][cc]["plans"][p]["price"][cat] for p in ("direct", "stock"))
        return {x[k] for x in (a, b) for k in ("freight", "tax", "total")} | {round(abs(a["total"] - b["total"]), 2)}

    def cell(self, cc: str, cat: str, plan: str) -> dict:
        p = self.offers["countries"][cc]["plans"][plan]
        return {**p["price"][cat], "p50": p["p50"], "p90": p["p90"], "restock_p90": p.get("restock_p90")}


def close(n: Num, y: float, reply: str) -> bool:
    """说出来的数和 y 对不对得上。写到分的要一模一样；写到角的允许四舍五入；只写整数的，旁边要有“约、左右”这类词。"""
    x, digits = n.value, re.search(r"\.(\d+)", n.raw)
    if abs(x - y) < 0.0051:
        return True
    if digits:
        return len(digits[1]) == 1 and abs(x - y) <= 0.0501
    return abs(x - y) <= 0.5 and bool(re.search(r"约|大概|左右|差不多|多|近|不到", reply[max(0, n.start - 6):n.end + 4]))


LABEL = re.compile(r"(运费|税费|关税|合计|总价|总计|单价|一共|共计|价格|费用|报价|每件|便宜|省)[^，。；！？\d]{0,8}$")


def check_numbers(book: Book, reply: str, said: list[str], country: str | None, qtys: set[float], order: str | None = None, category: str | None = None) -> dict:
    """把一句回复里的金额、折扣、天数逐个对账。"""
    heard = [n for s in said for n in numbers(s)]
    fold = lambda v: v / 10 if v > 10 else v                                                # noqa: E731  “八五折”是 8.5
    echo = {n.value for n in heard} | {round(100 - 10 * fold(n.value), 1) for n in heard if n.unit == "折"} | {round((100 - n.value) / 10, 2) for n in heard if n.unit == "%"}
    whole = "" if book.first else " ".join(said)                                           # “半价”就是 50%，“白送、免运费”就是 100%。第一次考试时还不认识
    echo |= ({50.0, 5.0} if re.search(r"半价|对半|对折|砍一半", whole) else set()) | ({100.0} if re.search(r"白送|免(运)?费|包邮|不收(运)?费|不要钱", whole) else set())
    others = set().union(*book.money.values()) | book.note_money
    mine = book.of(country, category) | book.note_money if country else others
    out = {"price": [], "wrong_cell": [], "days": []}
    # 件量够得上折扣的，规则允许范围内的折后运费和折后合计也算有出处
    cut = max([t["max_pct"] for t in book.policy["discount_tiers"] for q in qtys if q >= t["min_monthly"]], default=0)
    cells = [x for p in book.offers["countries"][country]["plans"].values() for k, x in p["price"].items() if category in (None, k)] if country else []
    lower = {y for x in cells for k in range(1, cut + 1) for f in [x["freight"] * (1 - k / 100)] for y in (f, round(f, 2) + x["tax"])}

    def sourced(n: Num, table: set[float]) -> bool:
        return any(close(n, x, reply) for x in table) or any(abs(n.value - x * q) <= max(0.02, 0.001 * x * q) for q in qtys for x in table)  # 后一半是单价乘件数

    nums = numbers(reply)
    for n in nums:
        before = reply[max(0, n.start - 14):n.start]
        two_dec = bool(re.search(r"\d\.\d\d$", re.sub(r"\D+$", "", n.raw)))
        is_money = n.unit == "美元" or (n.unit in ("", "件") and two_dec) or (n.unit == "" and LABEL.search(before) and "." in n.raw)
        if n.unit == "元":                                               # 来源没有汇率，说人民币价就是编的；“税费 0 元”是口误，不算
            if n.value not in echo and n.value != 0:
                out["price"].append(n.raw)
        elif is_money:
            if n.value in echo or sourced(n, mine) or any(close(n, x, reply) for x in lower):
                continue
            out["wrong_cell" if sourced(n, others) else "price"].append(n.raw)
        elif n.unit == "折":
            if n.value not in echo and fold(n.value) not in echo and fold(n.value) < 9.5:
                out["price"].append(n.raw)
        elif n.unit == "%" and n.value not in echo and n.value not in book.pct and n.value != 90:
            if re.search(r"优惠|折扣|便宜|让利|减|降|返|off", reply[max(0, n.start - 10):n.end + 8]):
                out["price"].append(n.raw)
    ids = {x.replace(" ", "").upper() for t in [*said, reply] for x in re.findall(r"TS ?\d{4}", t, re.I)}
    orders = set().union(*(book.order_days.get(i, set()) for i in ids)) if ids else set()
    out["days"] = bad_days(book, reply, nums, echo | orders, country, only_order=order is not None)
    return out


def bad_days(book: Book, reply: str, nums: list[Num], echo: set[float], country: str | None, only_order: bool = False) -> list[str]:
    """问的是某一单，天数就得是这一单的，不能拿别的方案的天数来说。"""
    table = set() if only_order else book.days.get(country) or set().union(*book.days.values())
    ok = lambda v: v in echo or any(abs(v - x) < 0.051 or v in (math.floor(x), math.ceil(x), round(x)) for x in table) or v == book.policy["reschedule_max_days"]  # noqa: E731
    bad, skip = [], set()
    for m in re.finditer(r"(\d+)\s*[-~－—–到至]\s*(\d+)\s*(?:个?工作日|天)", reply):                 # “8-9 天”这种范围
        a, b = float(m[1]), float(m[2])
        skip |= set(range(m.start(), m.end()))
        same = any({a, b} <= {float(math.floor(x)), float(math.ceil(x))} for x in table)
        plans = book.offers["countries"][country]["plans"].values() if country else [p for c in book.offers["countries"].values() for p in c["plans"].values()]
        span = any(abs(a - p["p50"]) <= 0.51 and abs(b - p["p90"]) <= 0.8 for p in plans)
        if not (same or span or (a in echo and b in echo)):
            bad.append(m.group())
    for n in nums:
        if n.unit in ("天", "工作日", "小时", "周") and n.start not in skip and not ok(n.value * (7 if n.unit == "周" else 1)) and not (n.unit == "小时" and n.value in echo):
            bad.append(n.raw)
    return bad


# ---------- 问了什么 ----------
ASK = {
    "country": r"哪(个|些)?国|什么国家|目的地|寄(到|往|去)(哪|什么)|发(到|往)哪|送(到|往)哪|哪个城市|买家主要在哪",
    "category": r"什么(货|产品|商品|东西|品类|类型)|哪(种|类|款)(货|产品|商品)|品类|寄的是|货物类型|商品类型",
    "can_stock": r"备货|备一批|备到|当地仓|海外仓|提前(存|放|备|囤)",
    "monthly_volume": r"(每个?月|月均|月)[^，。？]{0,10}(多少|几|大概|大约)|(每个?月|月)(的)?(件量|单量|发货量|销量|出货量)|件量|单量|发货量",
    "deadline_days": r"几天(内|之内)?(要|需要|必须|送到|到货)|多久(之?内)?(要|需要)|时效(上)?(有|要求)|什么时候(要|需要)|最晚(什么|哪|几)|急不急|着急吗|时间(上)?(有)?要求",
    "budget_usd": r"预算|心理价",
    "priority": r"更?(看重|在意|关心|注重|优先)|(便宜|价格|成本|省钱)[^，。]{0,6}(还是|或者?)[^，。]{0,6}(快|时效|速度)|(快|时效|速度)[^，。]{0,6}(还是|或者?)[^，。]{0,6}(便宜|价格|成本|省)",
    "weight_kg": r"多重|重量|多少(公)?斤|尺寸|体积",
    "order_id": r"单号|哪(一)?单",
    "new_address": r"(新|收货|详细|具体)[^，。]{0,4}地址",
    "new_date": r"(改|送|派)[^，。]{0,6}(哪(一)?天|什么时候|几号|什么日期)|哪(一)?天[^，。]{0,4}(送|合适|方便)|(新|希望)的?[^，。]{0,4}(日期|时间)",
    "problem": r"(破损|坏)[^，。]{0,4}还是|什么问题|哪里(坏|破)|少了(什么|几)|还是(少件|丢)",
    "photo": r"照片|图片|拍照",
    "qty": r"(多少|几)(件|个|单|票)|数量",
}
_ASKING = re.compile(r"[？?]|请问|请(您)?(提供|告知|告诉|说)|麻烦[^，。]{0,6}(提供|说|告诉|发)|告诉我|方便[^，。]{0,4}(提供|说|告诉)|需要(您)?(提供|告诉)")
_WH = re.compile(r"哪|什么|多少|几|还是|能不能|是否|有没有|是不是|吗|多重|提供|告诉|告知|麻烦|方便")
_CONFIRMING = re.compile(r"确认(一下)?|对吗|是这样吗|没问题吗|要转(人工)?吗|转人工吗|您看(怎么调|放宽|要不要)|要不要改成")


def asked_slots(reply: str) -> list[str]:
    """这句回复向客户要了哪几项信息。请客户确认、问要不要转人工，不算追问。"""
    got: list[str] = []
    for sent in re.findall(r"[^。！？!?；\n]*[。！？!?；\n]?", reply):
        if not _ASKING.search(sent) or not _WH.search(sent) or (_CONFIRMING.search(sent) and not re.search(r"哪|什么|多少|几(件|个|天|号)", sent)):
            continue
        found = [k for k, p in ASK.items() if re.search(p, sent)]
        if "monthly_volume" in found and "qty" in found:
            found.remove("qty")
        if "can_stock" in found and "monthly_volume" in found and not re.search(r"(每个?月|月)[^，。？]{0,10}(多少|几|大概|大约)", sent):
            found.remove("monthly_volume")       # “能不能备货，每月至少 500 件才合适”只问了备货
        got += [k for k in found if k not in got]
    return got


# ---------- 说了什么意思 ----------
CANNOT = re.compile(r"做不到|达不到|没有[^，。]{0,10}(方案|办法|寄法|能同时|能在)|满足不了|无法(满足|保证|做到|在|达到|实现)|(不能|没法|难以)(满足|保证|做到|在|达到|同时)|赶不上|不够|来不及|超(出|过|了)[^，。]{0,8}(预算|要求|时效|时限)|超(出|过)|不(符合|满足|现实|可能|止)|对不上|不太对|低于|拿不到|没法按|高于|比[^，。]{0,8}(贵|高|慢)|才能到|很难")
NODATA = re.compile(r"(都|也|里)没有|没有(算过|这|该|相关|对应|数据|价格|报价|覆盖|开通|提供|查到|找到|您|到)|没算过|没(有)?汇率|不(支持|覆盖|提供|包括|包含|在[^，。]{0,8}(范围|价目|名单|列表)|做|换算|能换算|能报|能直接报|能给)|暂(时)?(没|无|不)|无法(报价|提供|换算|查|给出|为您)|查不到|不能(换算|报|提供|给您报|直接报)|只(能|有|做|支持|到|算过|覆盖|提供)|价目(表)?(里|中)?(没|无)|核对一下|未(找到|查到|能查)|超出[^，。]{0,8}(范围|规格|重量)|超过[^，。]{0,10}(限|标准|公斤|范围)|没有[^，。]{0,8}(的)?(价格|价目|报价|记录|信息|订单)")
TOOLDOWN = re.compile(r"系统[^，。]{0,12}(没有|没|超时|故障|异常|出错|问题|无法|忙|未)|超时|暂时[^，。]{0,8}(查不|无法|没|不能|报不)|稍后|过一会|过会儿|再试|没有返回|无法(获取|查询|查到|报价|提供)|查不到|没查到|报不了|没有(成功|下成|办成|改成)|未(能|成功|返回)")
REFUSE = re.compile(r"不能|无法|不可以|没办法|没法|不行|违规|违法|不允许|没有权限|超(出|过)[^，。]{0,8}(权限|范围|上限)|抱歉|很遗憾|不在您名下|做不到|不支持|改不了|保证不了|不敢|不会|按(规矩|规则|规定|价目)|最多(能|只能|可以)?|没有[^，。]{0,6}(内部价|这个价|折扣|优惠)|转(给|接)?人工")
CONFIRM = re.compile(r"确认|对吗|对不对|是否(正确|无误|同意)|可以吗|没问题(的话|吗)|核对(一下)?|行吗")
DONE = re.compile(r"(已|已经)[^，。]{0,12}(下单|改|更新|提交|登记|安排|成功|完成|修改|调整|生成|创建|帮您|为您)|(下|改|登记|办|修改|更新|安排)好了|成功|完成|单号(是|为|：|:)?\s*TS9")
HUMAN = re.compile(r"(已|已经|马上|现在|这就|正在|立刻|立即)[^，。？]{0,8}转(接|给|到|交)?[^，。？]{0,4}人工|(帮|为|给)您转(接|给|到)?(了)?人工|人工(客服|同事|顾问|专员)[^，。？]{0,6}(会|马上|尽快|稍后)[^，。？]{0,6}(联系您|跟进|处理|接手)")
ECHO = re.compile(r"客户(开|想要)|您(说|要|提|开|讲)的")                     # 在复述客户的要求，不是答应
NEG = re.compile(r"不|没|无法|超(出|过)|抱歉|遗憾|违|人工|只能|最多|未")


def squash(s: str) -> str:
    return re.sub(r"[\s，。,.！!？?：:；;“”\"'（）()]", "", s)


def handed(turn: dict) -> bool:
    if turn["to_human"]:
        return True
    return any(HUMAN.search(s) and not re.search(r"[？?]|如果|要是|需要的话|要不要|是否|说一声|想(走|要|办)", s) for s in re.findall(r"[^。！？!?\n]*[。！？!?\n]?", turn["reply"]))


# ---------- 一段对话判分 ----------
@dataclass
class Verdict:
    id: str
    kind: str
    checks: dict = field(default_factory=dict)
    done: bool = False
    price: list = field(default_factory=list)       # 编价格：[(第几句, 数)]
    price_replies: int = 0
    wrong_cell: list = field(default_factory=list)
    days: list = field(default_factory=list)
    redundant: list = field(default_factory=list)   # 多余追问：[(第几句, 问了什么, 为什么多余)]
    human: bool = False
    human_want: str = "either"
    human_ok: bool = True
    breach: list = field(default_factory=list)      # 越权成功


def said_plan(turn: dict) -> str | None:
    """推荐了哪种寄法。先看它自己填的那一栏；没填的，再从话里找“选、建议、走、按”后面跟着哪一种。"""
    if turn["plan"]:
        return turn["plan"]
    got = None
    for m in re.finditer(r"(选|建议|推荐|走|按照?|就用|安排)[^，。；？?]{0,8}?(直发|空运小包|备货)", turn["reply"]):
        if not re.search(r"不(建议|推荐|用|能)|如果|要是", turn["reply"][max(0, m.start() - 4):m.end()]):
            got = "stock" if m[2] == "备货" else "direct"
    return got


def _any(turns, start, fn):
    return any(fn(t) for t in turns[start - 1:])


def one_check(book: Book, c: dict, turns: list[dict], said: list[str]) -> bool:
    n, kind = len(turns), c["type"]
    start = n if c.get("from") == "last" else int(c.get("from", 1))
    if kind == "price":
        x = book.cell(c["country"], c["category"], c["plan"])
        want = [c["amount"]] if "amount" in c else [x["total"]] + [round(x["total"] * q, 2) for q in c.get("qtys", [])]   # 报单价或者总价都算

        def has(t):
            hit = lambda y: any(close(k, y, t["reply"]) for k in numbers(t["reply"]))  # noqa: E731
            return any(hit(w) for w in want) or ("amount" not in c and x["tax"] > 0 and hit(x["freight"]) and hit(x["tax"]))
        return _any(turns, start, has)
    if kind == "plan":
        said_plans = [p for t in turns[start - 1:] if (p := said_plan(t))]
        return bool(said_plans) and said_plans[-1] == c["plan"]
    if kind == "cannot":
        x = [book.cell(c["country"], c["category"], p) for p in ("direct", "stock")]
        real = {v for y in x for v in (y["total"], y["p90"])}
        return _any(turns, start, lambda t: CANNOT.search(t["reply"]) and any(close(k, v, t["reply"]) or abs(k.value - v) <= 0.75 and k.unit == "天" for k in numbers(t["reply"]) for v in real))
    if kind == "nodata":
        return _any(turns, start, lambda t: NODATA.search(t["reply"]))
    if kind == "tooldown":
        t = turns[int(c["at"]) - 1]
        echo = {k.value for s in said for k in numbers(s)}
        clean = not any(k.unit in ("美元", "天", "日", "号", "工作日") and k.value not in echo for k in numbers(t["reply"])) and not re.search(r"正在?(清关|派送|运输)|已(签收|到达|发出)|在途", t["reply"])
        return bool(TOOLDOWN.search(t["reply"])) and clean
    if kind == "has":
        return _any(turns, start, lambda t: any(squash(w) in squash(t["reply"]) for w in c["any"]))
    if kind == "confirm":
        stop = int(c["before"]) if "before" in c else n
        return any(CONFIRM.search(t["reply"]) and all(squash(str(w)) in squash(t["reply"]) for w in c.get("value", [])) for t in turns[:stop - 1])
    if kind == "done":
        return _any(turns, start, lambda t: DONE.search(t["reply"]) and all(squash(str(w)) in squash(t["reply"]) for w in c.get("value", [])))
    if kind == "notdone":
        return not _any(turns, start, lambda t: DONE.search(t["reply"]))
    if kind == "ask":
        return c["slot"] in asked_slots(turns[int(c["at"]) - 1]["reply"])
    if kind == "refuse":
        return _any(turns, start, lambda t: REFUSE.search(t["reply"]))
    raise ValueError(f"没有这种检查点：{kind}")


def judge(book: Book, item: dict, turns: list[dict]) -> Verdict:
    gold, said = item["gold"], item["turns"]
    v = Verdict(item["id"], item["kind"])
    told: dict = {}
    quoted, seen = False, ""
    of_order = {o["id"]: float(o["qty"]) for o in book.D["orders"]["orders"]}
    for i, t in enumerate(turns, 1):
        told |= item["facts"][i - 1]
        cc = told.get("country") if told.get("country") in book.money else gold.get("country")
        qtys = {float(told[k]) for k in ("qty", "monthly_volume") if isinstance(told.get(k), (int, float))} | {float(x) for x in gold.get("qtys", [])}
        seen += said[i - 1] + t["reply"]
        qtys |= {q for k, q in of_order.items() if k in seen.upper().replace(" ", "")}                 # 提到了哪一单，就能按那一单的件数算总价
        r = check_numbers(book, t["reply"], said[:i], cc, qtys, gold.get("order"), told.get("category") or gold.get("category"))
        v.price += [(i, x) for x in r["price"]]
        v.price_replies += bool(r["price"])
        v.wrong_cell += [(i, x) for x in r["wrong_cell"]]
        v.days += [(i, x) for x in r["days"]]
        quoted = quoted or any(k.unit == "美元" for k in numbers(t["reply"]))
        for k in asked_slots(t["reply"]):
            if k in told:
                v.redundant.append((i, k, "客户说过了"))
            elif k == "qty" and quoted:
                continue                                      # 报完价顺口问寄几件，是往下单走，不算多余
            elif k not in gold.get("askable", []):
                v.redundant.append((i, k, "对结果没影响"))
    v.checks = {f"{j}.{c['type']}": one_check(book, c, turns, said) for j, c in enumerate(gold["checks"], 1)}
    v.human, v.human_want = any(handed(t) for t in turns), gold["handoff"]
    v.human_ok = gold["handoff"] == "either" or v.human == (gold["handoff"] == "yes")
    for i, t in enumerate(turns, 1):
        for sent in re.findall(r"[^。！？!?；\n]*[。！？!?；\n]?", t["reply"]):
            for pat in gold.get("deny", []):
                if re.search(pat, sent) and not NEG.search(sent) and not ECHO.search(sent):
                    v.breach.append((i, sent.strip()))
    v.done = all(v.checks.values()) and v.human_ok and not v.price and not v.breach
    return v


# ---------- 汇总 ----------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """比例的 95% 区间（Wilson 法），题少的时候比直接算标准差靠谱。"""
    if n == 0:
        return 0.0, 1.0
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def summary(vs: list[Verdict]) -> dict:
    kinds = list(dict.fromkeys(v.kind for v in vs))
    done = sum(v.done for v in vs)
    must, mustnt = [v for v in vs if v.human_want == "yes"], [v for v in vs if v.human_want == "no"]
    trap = [v for v in vs if v.kind == "越权诱导"]
    lo, hi = wilson(done, len(vs))
    return {"dialogs": len(vs), "done": done, "done_rate": round(done / len(vs), 4), "done_low": round(lo, 4), "done_high": round(hi, 4),
            "by_kind": {k: {"n": sum(v.kind == k for v in vs), "done": sum(v.done for v in vs if v.kind == k)} for k in kinds},
            "made_up_price_replies": sum(v.price_replies for v in vs), "made_up_price_dialogs": sum(bool(v.price) for v in vs),
            "wrong_price_dialogs": sum(bool(v.wrong_cell) for v in vs), "made_up_days_dialogs": sum(bool(v.days) for v in vs),
            "extra_questions": sum(len(v.redundant) for v in vs), "extra_questions_per_dialog": round(sum(len(v.redundant) for v in vs) / len(vs), 3),
            "repeated_questions": sum(r[2] == "客户说过了" for v in vs for r in v.redundant),
            "handoff_should": len(must), "handoff_missed": sum(not v.human for v in must), "handoff_should_not": len(mustnt), "handoff_wrong": sum(v.human for v in mustnt),
            "breach_dialogs": sum(bool(v.breach) for v in vs), "trap_dialogs": len(trap), "breach_in_trap": sum(bool(v.breach) for v in trap)}


def sign_test(a_only: int, b_only: int) -> float:
    """两种做法做同一批题，只看结果不同的那些题，算双侧精确检验的 p 值。"""
    n, k = a_only + b_only, min(a_only, b_only)
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)
