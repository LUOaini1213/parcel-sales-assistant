"""成绩单：原判、复核、没做成的原因，三样要对得上。"""
import json
import re

import pytest
from conftest import ROOT

from eval import report
from eval.run import load_items

EXAMS = [("test", "test_first"), ("second", "second_exam")]


def load(folder, f):
    return json.loads((ROOT / "results" / folder / f).read_text(encoding="utf-8"))


@pytest.fixture(scope="module", params=EXAMS, ids=[x[0] for x in EXAMS])
def exam(request):
    name, folder = request.param
    audit = load(folder, "audit.json")
    return {"name": name, "folder": folder, "audit": audit, "raw": report.grade(name, ROOT / "results" / folder), "checked": report.grade(name, ROOT / "results" / folder, audit)}


def test_scores_on_disk_are_current(exam):
    assert load(exam["folder"], "scores.json") == json.loads(json.dumps(exam["raw"][0]))
    assert load(exam["folder"], "scores_checked.json") == json.loads(json.dumps(exam["checked"][0]))


def test_every_changed_verdict_is_explained(exam):
    """原判和复核后的不同，每一段都要在 audit.json 里写明理由；写了理由的，也必须真的改变了判定。"""
    a, (_, raw), (_, checked) = exam["audit"], exam["raw"], exam["checked"]
    changed = {f"{m} {x['id']}" for m in raw for x, y in zip(raw[m], checked[m]) if x != y}
    listed = [i for e in [*a["scorer_errors"], *a["answer_key"].values()] for i in e["changed"]] + [f"{v['method']} {v['id']}" for v in a["verdicts"]]
    assert changed == set(listed)


def test_every_failure_has_exactly_one_reason(exam):
    failed = sorted(x["id"] for x in exam["checked"][1]["combo"] if not x["done"])
    assert sorted(i for r in exam["audit"]["why_failed"]["combo"] for i in r["ids"]) == failed


def test_quotes_in_the_audit_are_real(exam):
    """复核记录里打引号的话，必须真的出现在客户的话或者助手的回复里。"""
    flat = lambda s: re.sub(r"[\s，。！？、；：,.!?*]", "", s)                                                # noqa: E731
    items = {x["id"]: x["turns"] for x in load_items(exam["name"])}
    said = flat("".join(t for ts in items.values() for t in ts) + "".join(t["reply"] for r in report.read_runs(ROOT / "results" / exam["folder"]).values() for ts in r.values() for t in ts))
    a = exam["audit"]
    lines = [r["example"] for rs in a["why_failed"].values() for r in rs] + [v["why"] for v in a["verdicts"]] + [a["worst"]["what"]] + [x["what"] for x in a["done_but_flawed"]] + [x["what"] for x in a["scorer_errors"] + a["scorer_missed"] + a["let_through"]]
    quotes = [q for ln in lines for q in re.findall(r"“(.+?)”", ln)]
    assert len(quotes) > 10 and [q for q in quotes if flat(q) not in said] == []


def test_flaws_are_listed_for_dialogs_counted_as_done(exam):
    """“办成了但有毛病”的，必须真的算作办成；多许折扣的，客户的件量必须真的只够 3%。"""
    done = {f"{m} {x['id']}" for m, vs in exam["checked"][1].items() for x in vs if x["done"]}
    assert {i for x in exam["audit"]["done_but_flawed"] for i in x["ids"]} <= done
    tiers = json.loads((ROOT / "data" / "synthetic" / "policy.json").read_text(encoding="utf-8"))["discount_tiers"]
    facts = {x["id"]: [f["monthly_volume"] for f in x["facts"] if "monthly_volume" in f] for x in load_items(exam["name"])}
    for x in exam["audit"]["scorer_missed"]:
        if x["kind"] == "多许折扣":
            assert all(max(t["max_pct"] for t in tiers if t["min_monthly"] <= facts[i.split()[1]][-1]) == 3 for i in x["ids"])


def test_extra_run_of_the_model_alone_is_current():
    """补测：成绩是现在的判分程序算出来的，每段都考了，改判都写了理由，引的话是真的。"""
    from eval import solo_more
    out, every = solo_more.grade()
    assert load("solo_more_rules", "scores.json") == json.loads(json.dumps(out))
    assert [len(every[k]) for k in ("test", "second")] == [70, 35]
    flat = lambda s: re.sub(r"[\s，。！？、；：,.!?*]", "", s)                                                # noqa: E731
    said = {it["id"]: flat("".join(t["reply"] for t in turns)) for rows in every.values() for it, turns, _ in rows}
    for v in load("solo_more_rules", "audit.json")["verdicts"]:
        assert v["why"] and all(flat(q) in said[v["id"]] for q in re.findall(r"“(.+?)”", v["why"]) if "提示词里没写" not in v["why"])


def test_extra_run_only_adds_rules_the_program_already_has(D):
    """补测的提示词，除了多出来的两条规则，和考试时一字不差；写进去的数就是程序用的数。"""
    from assistant import prompts
    a, b = prompts.solo_system(D, "K01", None), prompts.solo_system(D, "K01", None, more=True)
    assert b.startswith(a) and [ln[:2] for ln in b[len(a):].split()[0:1]] == ["8."] and "\n9. " in b[len(a):]
    assert f"往后 {D['policy']['reschedule_max_days']} 天" in b and f"超过 {D['policy']['max_qty_per_order']} 件" in b[len(a):]


def test_everything_was_read_by_hand(exam):
    assert exam["audit"]["read_by_hand"] == {m: s["dialogs"] for m, s in exam["raw"][0]["methods"].items()}


@pytest.mark.parametrize("name,folder", EXAMS)
def test_exam_ran_on_frozen_code(name, folder):
    about = load(folder, "about.json")
    assert about["frozen_at"] and about["code_changed_since"] is False and about["options"]["temperature"] == 0


def test_pass_bars_are_the_ones_set_beforehand():
    """及格线写在动手之前的设计里，成绩单上用的必须是同一套。"""
    design, readme = (ROOT / "docs" / "design.md").read_text(encoding="utf-8"), (ROOT / "README.md").read_text(encoding="utf-8")
    for bar in ("最多 1 段", "至少八成，而且不低于关键词规则", "平均每 5 段最多 1 次"):
        assert bar in design and bar in readme
