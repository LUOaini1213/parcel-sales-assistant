"""从 data/source/ 里已经算好的方案，整理出助手用的价目表 data/offers.json。

这里不重新算价：来源给的是每条线路一整年的费用明细，这个脚本只把每一行按“这笔钱随什么变”
拆到每一件货上。拆完再加回去，必须和来源的年合计一致（tests/test_offers.py 会核对）。

    python scripts/build_offers.py
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
from decimal import ROUND_HALF_UP, Decimal

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "source"

LANES = {"MY": "C1", "ID": "C2", "TH": "C3", "PH": "C4"}          # 只做深圳出发的四条线
COUNTRY = {"MY": "马来西亚", "ID": "印尼", "TH": "泰国", "PH": "菲律宾"}
PLANS = {"direct": ("air_parcel", "直发小包", "从深圳空运，一件一件直接寄到买家手里"),
         "stock": ("ocean_bulk_local", "提前备货", "先走海运把一批货放到当地仓，有人下单再从当地仓发出")}
PRODUCT = {"apparel": "T 恤", "earphones": "无线耳机", "bags": "帆布包"}

# 每一行费用随什么变：n 件数，kg 实际重量，chg 计费重量，cbm 体积
DRIVER = {
    "direct": {"FIRST_MILE": "kg", "EXPORT_CLR": "n", "HANDLING_O": "chg", "MAIN": "chg", "HANDLING_D": "chg",
               "IMPORT_CLR": "n", "LAST_MILE": "n", "VAS_RELABEL": "n", "VAS_PARCEL_PACK": "n"},
    "stock": {"PICKUP": "n", "CFS_O": "cbm", "MAIN": "cbm", "CFS_D": "cbm", "DELIVERY_DC": "n", "EXPORT_DECL": "n",
              "IMPORT_DECL": "n", "STORAGE": "cbm", "PICK_PACK": "n", "LAST_MILE": "n", "VAS_RELABEL": "n"},
}
PER_SHIPMENT = ("PICKUP", "DELIVERY_DC", "EXPORT_DECL", "IMPORT_DECL")   # 每补一次货都要付的固定费用
SMALL_VOLUME = 500                                                      # 与 data/synthetic/policy.json 的起订量一致


def code(line: dict) -> str:
    return line["code"].split(".")[-1]


def money(x: float) -> float:
    """四舍五入到分。先去掉浮点误差，免得 14.625 被取成 14.62。"""
    return float(Decimal(str(round(x, 8))).quantize(Decimal("0.01"), ROUND_HALF_UP))


def split_cents(parts: list[tuple[str, float]], total: float) -> list[list]:
    """把几笔小数金额取到分，并保证加起来正好等于 total（差的分补给零头最大的那几笔）。"""
    cents = [int(v * 100 + 1e-9) for _, v in parts]
    gap = round(total * 100) - sum(cents)
    order = sorted(range(len(parts)), key=lambda i: (parts[i][1] * 100 - cents[i], -i), reverse=True)
    for i in order[:gap]:
        cents[i] += 1
    assert sum(cents) == round(total * 100), (parts, total)
    return [[name, c / 100] for (name, _), c in zip(parts, cents)]


def unit_costs(option: dict, plan: str, basket: list[dict], vol_kg: float) -> dict:
    """每种货每件的运费、税费明细（没有取整）。"""
    lines = {code(c): c for c in option["costs"]}
    quoted = {k for k, c in lines.items() if c["in_quote"]}
    if quoted != set(DRIVER[plan]):
        raise ValueError(f"来源的费用行变了：{sorted(quoted ^ set(DRIVER[plan]))}")
    parcels = option["quantities"]["parcels_per_year"]

    def weight(b: dict, kind: str) -> float:
        return {"n": 1.0, "kg": b["kg"], "chg": max(b["kg"], b["cbm"] * vol_kg), "cbm": b["cbm"]}[kind]

    out = {}
    for b in basket:
        cat, n = b["category"], parcels * b["share"]
        freight = []
        for key, kind in DRIVER[plan].items():
            base = sum(parcels * x["share"] * weight(x, kind) for x in basket)
            freight.append((lines[key]["label_zh"], lines[key]["value"] * weight(b, kind) / base))
        tax = [(name, lines[k]["value"] / n) for k, name in
               ((f"DUTY_{cat}", "关税"), (f"CTAX_{cat}", "消费类税"), (f"PPH_{cat}", "所得税"))
               if k in lines and lines[k]["value"] > 0]
        out[cat] = {"freight": freight, "tax": tax}
    mix_f = [(name, sum(b["share"] * out[b["category"]]["freight"][i][1] for b in basket))
             for i, (name, _) in enumerate(out[basket[0]["category"]]["freight"])]
    names = ["关税", "消费类税", "所得税"]
    mix_t = [(nm, sum(b["share"] * dict(out[b["category"]]["tax"]).get(nm, 0.0) for b in basket)) for nm in names]
    out["mix"] = {"freight": mix_f, "tax": [(a, v) for a, v in mix_t if v > 0]}
    return out


def cell(raw: dict, tax_name: str) -> dict:
    f = money(sum(v for _, v in raw["freight"]))
    t = money(sum(v for _, v in raw["tax"]))
    names = [(tax_name if n == "消费类税" else n, v) for n, v in raw["tax"]]
    return {"freight": f, "tax": t, "total": round(f + t, 2),
            "freight_lines": split_cents(raw["freight"], f), "tax_lines": split_cents(names, t) if t else []}


def formalities(flags: dict, regimes: dict) -> dict:
    """手续说明。文字是把来源的说明改短，里面的数字全部从来源的参数里取。"""
    my, idn, th, ph = (regimes[k] for k in ("MY", "ID", "TH", "PH"))
    pct = lambda x: f"{x * 100:g}%"                                                       # noqa: E731
    vat_id = idn["vat_nominal"]["value"] * idn["vat_base_fraction"]["value"]
    bags_id = next(r["rate"] for r in idn["band_specific_rates"]["rates"] if r["group"].startswith("bags"))
    text = {
        "MY-LVG-REGISTRATION": f"售价不超过 {my['lvg_price_threshold_myr']['value']:g} 林吉特的货，按售价收 {pct(my['lvg_rate']['value'])} 销售税；"
                               f"12 个月内卖进马来西亚超过 {my['lvg_registration_threshold_myr']['value']:,.0f} 林吉特，卖家要先注册，并把注册号写在包裹和运单上。",
        "ID-CONSIGNMENT-RATES": f"超过 {idn['deminimis_fob_usd']['value']:g} 美元的包裹就要交税：一般货物关税 {pct(idn['band_duty_rate']['value'])}，"
                                f"衣服和箱包关税 {pct(bags_id)}、另交 {pct(idn['pph_specific_rate']['value'])} 所得税，再加实际 {pct(round(vat_id, 4))} 的增值税。",
        "TH-NO-DEMINIMIS": f"2026 年起，超过 {th['duty_exemption_customs_value_thb']['value']:g} 泰铢的货都要交关税和 {pct(th['vat_rate']['value'])} 增值税；"
                           "这里用的关税率是占位值，下单前要请当地报关行确认。",
        "PH-DEMINIMIS": f"货值不超过 {ph['deminimis_fob_php']['value']:,.0f} 比索的包裹不收关税和税费，这个门槛后来可能调整过。",
        "LI-BATTERY-DG": "无线耳机带锂电池，空运按危险品的规定办，要向供应商要电池测试摘要和包装说明。",
        "RADIO-TYPE-APPROVAL": "无线耳机在当地可能要先办无线电型号核准，上架前要向当地主管部门问清楚。",
        "ID-BULK-LICENSING": "印尼批量进口衣服、箱包和电子产品，可能要贸易部的进口许可，第一批货出运前要确认。",
        "BULK-IOR": "批量进口要有当地的进口登记人（自己的公司或者指定的进口商）和税务登记。",
    }
    only = {"LI-BATTERY-DG": ["earphones", "mix"], "RADIO-TYPE-APPROVAL": ["earphones", "mix"]}
    return {k: {"id": k, "text": v, "verified": flags[k]["verified"] is True, "only": only.get(k)} for k, v in text.items()}


def build() -> dict:
    res = json.loads((SRC / "results.json").read_text(encoding="utf-8"))
    rfq = yaml.safe_load((SRC / "rfq.yaml").read_text(encoding="utf-8"))
    rates = yaml.safe_load((SRC / "rates.yaml").read_text(encoding="utf-8"))
    regimes = yaml.safe_load((SRC / "regimes.yaml").read_text(encoding="utf-8"))
    src = json.loads((SRC / "SOURCE.json").read_text(encoding="utf-8"))
    vol_kg = rates["air"]["volumetric_kg_per_cbm"]["value"]
    basket = rfq["basket"]
    lanes = {ln["id"]: ln for ln in res["lanes"]}
    flags = {f["id"]: f for ln in res["lanes"] for o in ln["options"] for f in o["flags"]}
    notes = formalities(flags, regimes)
    issue = dt.date.fromisoformat(res["rfq"]["issue_date"])
    valid = issue + dt.timedelta(days=res["rfq"]["quote_validity_days"])

    countries = {}
    for cc, lid in LANES.items():
        ln = lanes[lid]
        opts = {o["mode"]: o for o in ln["options"]}
        plans = {}
        for plan, (mode, name, how) in PLANS.items():
            o = opts[mode]
            raw = unit_costs(o, plan, basket, vol_kg)
            tax_name = "销售税" if cc == "MY" else "增值税"
            m, q = o["metrics"], o["quantities"]
            entry = {"name": name, "how": how, "source": o["id"], "p50": round(m["p50"], 1), "p90": round(m["p90"], 1),
                     "price": {cat: cell(raw[cat], tax_name) for cat in (*PRODUCT, "mix")},
                     "carrying": money(o["totals"]["economic"] / q["parcels_per_year"]),
                     # 来源在税费行的备注里写了 placeholder 的，说明关税率是占位值、没有核实
                     "tax_unverified": any("placeholder" in c["note"] for c in o["costs"] if c["group"] in ("duty", "tax")),
                     "notes": [n for n in notes if n in {f["id"] for f in o["flags"]}]}
            if plan == "stock":
                lines = {code(c): c["value"] for c in o["costs"]}
                fixed_year = sum(lines[k] for k in PER_SHIPMENT)
                per_shipment = fixed_year / lines["SHIPMENTS"]
                entry |= {"restock_mean": round(q["replenishment_mean_days"], 1), "restock_p90": round(q["replenishment_p90_days"], 1),
                          "small_volume_extra": money(per_shipment / SMALL_VOLUME - fixed_year / q["parcels_per_year"])}
            plans[plan] = entry
        others = [{"name": o["label_zh"], "source": o["id"], "cost": money(o["metrics"]["cost_per_unit"]), "p90": round(o["metrics"]["p90"], 1)}
                  for o in ln["options"] if o["mode"] not in {p[0] for p in PLANS.values()}]
        countries[cc] = {"name": COUNTRY[cc], "area": ln["destination"]["city_zh"], "lane": lid,
                         "monthly": round(opts["air_parcel"]["quantities"]["parcels_per_year"] / 12), "plans": plans, "others": others,
                         "source_choice": next(k for k, v in PLANS.items() if ln["recommendation"]["chosen"].endswith(v[0]))}
    products = {b["category"]: {"name": PRODUCT[b["category"]], "kg": b["kg"], "retail": b["retail_usd"], "share": b["share"]} for b in basket}
    products["mix"] = {"name": "三种货混着寄", "kg": round(sum(b["share"] * b["kg"] for b in basket), 3), "retail": None, "share": 1.0}
    return {"about": "由 scripts/build_offers.py 从 data/source/ 生成，不要手改。运费是示意值，天数是模拟结果。",
            "source": {"repo": src["repo"], "commit": src["commit"][:7], "folder": "results/consumer_ecom_sea", "issued": issue.isoformat(),
                       "valid_until": valid.isoformat(), "valid_days": res["rfq"]["quote_validity_days"], "currency": "美元", "origin": "深圳",
                       "draws": res["monte_carlo_draws"]},
            "products": products, "notes": notes, "countries": countries}


def main() -> None:
    out = ROOT / "data" / "offers.json"
    out.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("写好", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
