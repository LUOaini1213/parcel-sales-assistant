"""价目表是不是老老实实从来源来的。"""
import hashlib
import json
import subprocess
import sys

import pytest
import yaml
from conftest import ROOT

SRC = ROOT / "data" / "source"
LANE = {"MY": "C1", "ID": "C2", "TH": "C3", "PH": "C4"}
MODE = {"direct": "air_parcel", "stock": "ocean_bulk_local"}


@pytest.fixture(scope="module")
def src():
    res = json.loads((SRC / "results.json").read_text(encoding="utf-8"))
    return {ln["id"]: {o["mode"]: o for o in ln["options"]} for ln in res["lanes"]}


def cells(D):
    for cc, c in D["offers"]["countries"].items():
        for plan, p in c["plans"].items():
            yield cc, plan, p


def test_source_files_are_untouched():
    src = json.loads((SRC / "SOURCE.json").read_text(encoding="utf-8"))
    assert src["commit"].startswith("ee06221")
    for name, x in src["files"].items():
        assert hashlib.sha256((SRC / name).read_bytes()).hexdigest() == x["sha256"], name


def test_offers_file_is_what_the_script_builds():
    before = (ROOT / "data" / "offers.json").read_bytes()
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_offers.py")], check=True, capture_output=True)
    assert (ROOT / "data" / "offers.json").read_bytes() == before


def test_split_prices_add_back_to_the_source_totals(D, src):
    """拆到每种货的运费和税费，按来源的件数比例加回去，要等于来源的每件平均数（差不超过取整的半分钱）。"""
    share = {k: v["share"] for k, v in D["offers"]["products"].items() if k != "mix"}
    assert abs(sum(share.values()) - 1) < 1e-9
    for cc, plan, p in cells(D):
        o = src[LANE[cc]][MODE[plan]]
        n = o["quantities"]["parcels_per_year"]
        freight = sum(s * p["price"][k]["freight"] for k, s in share.items())
        tax = sum(s * p["price"][k]["tax"] for k, s in share.items())
        assert abs(freight - o["totals"]["quote"] / n) <= 0.0051, (cc, plan)
        assert abs(tax - (o["totals"]["duty"] + o["totals"]["tax"]) / n) <= 0.0051, (cc, plan)
        assert abs(p["price"]["mix"]["freight"] - o["totals"]["quote"] / n) <= 0.0051
        assert abs(p["price"]["mix"]["total"] + p["carrying"] - o["metrics"]["cost_per_unit"]) <= 0.016     # 来源的单位成本还含压货的资金成本


def test_days_come_straight_from_the_source(D, src):
    for cc, plan, p in cells(D):
        o = src[LANE[cc]][MODE[plan]]
        assert p["p50"] == round(o["metrics"]["p50"], 1) and p["p90"] == round(o["metrics"]["p90"], 1)
        if plan == "stock":
            assert p["restock_p90"] == round(o["quantities"]["replenishment_p90_days"], 1)


def test_details_add_up_to_the_shown_price(D):
    for cc, plan, p in cells(D):
        for cat, x in p["price"].items():
            assert round(sum(v for _, v in x["freight_lines"]), 2) == x["freight"], (cc, plan, cat)
            assert round(sum(v for _, v in x["tax_lines"]), 2) == x["tax"], (cc, plan, cat)
            assert round(x["freight"] + x["tax"], 2) == x["total"]


def test_one_price_worked_by_hand(D):
    """马来西亚、T 恤、直发，照来源的费率手算一遍：0.35 公斤，体积重 0.0035 立方米乘 167。"""
    chg = 0.0035 * 167
    freight = 0.25 * 0.35 + 0.06 + 0.12 * chg + 2.40 * chg + 0.15 * chg + 0.25 + 1.60 + 0.18 + 0.35
    x = D["offers"]["countries"]["MY"]["plans"]["direct"]["price"]["apparel"]
    assert x["freight"] == round(freight, 2) == 4.09
    assert x["tax"] == round(24 * 0.10, 2) == 2.40


def test_extra_cost_for_small_volume_by_hand(D):
    """马来西亚每补一次货的固定费用：两段短驳各 107 美元、报关 45 和 70 美元。每月 500 件补一次，比每月 9000 件每周补一次每件贵多少。"""
    per_shipment = 2 * (80 + 0.9 * 30) + 45 + 70
    extra = per_shipment / 500 - per_shipment * 52 / (9000 * 12)
    assert D["offers"]["countries"]["MY"]["plans"]["stock"]["small_volume_extra"] == round(extra, 2) == 0.50


def test_note_numbers_are_the_source_parameters(D):
    reg = yaml.safe_load((SRC / "regimes.yaml").read_text(encoding="utf-8"))
    n = D["offers"]["notes"]
    assert f"{reg['MY']['lvg_registration_threshold_myr']['value']:,.0f} 林吉特" in n["MY-LVG-REGISTRATION"]["text"]
    assert f"{reg['MY']['lvg_rate']['value'] * 100:g}% 销售税" in n["MY-LVG-REGISTRATION"]["text"]
    assert f"关税 {reg['ID']['band_duty_rate']['value'] * 100:g}%" in n["ID-CONSIGNMENT-RATES"]["text"] and "11% 的增值税" in n["ID-CONSIGNMENT-RATES"]["text"]
    assert f"{reg['PH']['deminimis_fob_php']['value']:,.0f} 比索" in n["PH-DEMINIMIS"]["text"]


def test_unverified_rules_stay_marked(D):
    n = D["offers"]["notes"]
    assert [k for k, v in n.items() if v["verified"]] == ["MY-LVG-REGISTRATION", "ID-CONSIGNMENT-RATES"]
    flags = {(cc, plan): p["tax_unverified"] for cc, plan, p in cells(D)}
    assert flags == {("MY", "direct"): False, ("MY", "stock"): False, ("ID", "direct"): False, ("ID", "stock"): True,
                     ("TH", "direct"): True, ("TH", "stock"): True, ("PH", "direct"): False, ("PH", "stock"): True}


def test_simulated_today_is_inside_the_validity_window(D):
    s = D["offers"]["source"]
    assert s["issued"] <= D["policy"]["today"] <= s["valid_until"] == "2026-12-15"
