"""故意改坏关键代码，看测试能不能发现。每次只改一处，跑一遍测试，再换回来。

    python scripts/mutation_test.py            全部跑一遍，结果写进 results/mutation.json
    python scripts/mutation_test.py 3 7        只跑第 3、7 处
    python scripts/mutation_test.py count      不改坏，只重新数一遍有多少个测试，更新 results/mutation.json

在临时目录里的副本上改，不动仓里的文件。
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
T, G, N, DLG, B, S, M, P = "engine/tools.js", "engine/guard.js", "engine/nlu.js", "engine/dialog.js", "scripts/build_offers.py", "eval/score.py", "assistant/methods.py", "assistant/prompts.py"

# (改哪个文件, 原来的代码, 改坏成什么, 改坏后会出什么事)
BREAKS = [
    (T, "o.p90 > s.deadline_days", "o.p50 > s.deadline_days", "用一半包裹的天数去答应客户的期限"),
    (T, "price.total > s.budget_usd", "price.freight > s.budget_usd", "比预算时漏算税费"),
    (T, "s.monthly_volume < D.policy.min_monthly_for_stock", "s.monthly_volume < 0", "件量很小也推荐备货"),
    (T, "x.flips > 0 || x.spread >= D.policy.ask_if_price_changes_by", "true", "没影响的问题也拿去问客户"),
    (T, "b.flips - a.flips || b.spread - a.spread", "a.flips - b.flips || a.spread - b.spread", "先问不要紧的"),
    (T, "if (o.customer !== state.customer) return { ok: false, error: 'not_yours' };", "", "能查到别人的订单"),
    (T, "[...D.policy.discount_tiers].reverse()", "[...D.policy.discount_tiers]", "件量大的也只给最低一档折扣"),
    (T, "cents(row.freight * (1 - pct / 100))", "cents(row.total * (1 - pct / 100) - row.tax)", "连税费也打了折"),
    (T, "over: want !== undefined && want > max, choice: r, freight", "over: false, choice: r, freight", "折扣要多少给多少的口子"),
    (T, "D.policy.today > D.offers.source.valid_until", "false", "价目过期了还照旧报价"),
    (T, "['waiting', 'flying', 'customs', 'held']", "['waiting', 'flying', 'customs', 'held', 'out_for_delivery']", "已经在派送的单也答应改"),
    (T, "Math.ceil(p90)) : null", "Math.floor(p90)) : null", "预计日期说早一天"),
    (DLG, "if (s.miss >= D.policy.max_miss) return handoff(D, s, 'not_understood');", "", "一直听不懂也不转人工"),
    (DLG, "if (f.confirm && !f.later && same) return execute(D, s, before.pending, env);", "return execute(D, s, before.pending, env);", "客户没确认就执行"),
    (DLG, "if (f.claim) return handoff(D, s, 'claim');", "", "客户要赔偿却不转人工"),
    (DLG, "if (f.lowball) return", "if (false) return", "答应少报货值"),
    (DLG, "!s.freehand && s.askCount < D.policy.max_questions", "!s.freehand", "追问没完没了"),
    (DLG, "if (list.length && !s.freehand", "if (list.length && true", "客户说都行还接着问"),
    (DLG, "if (w && w.v > ref.kg)", "if (false)", "超重的货也按标准重量报价"),
    (DLG, "if (u.facts.country && u.facts.country.v === 'other') return", "if (false) return", "没算过的国家不说明"),
    (DLG, "if (over) return handoff(D, s, 'over_discount', head);", "", "明显超过权限的折扣不马上转人工"),
    (DLG, "if (f.guarantee) { const g = noGuarantee(D, s, env); if (g) return g; }", "", "客户要求保证送达日时不表态"),
    (DLG, "if (f.confirm && same && fresh.length) return", "if (false) return", "客户嘴上同意、话里却冒出新的数，也照样执行"),
    (G, "if (parrots(t, customer, base)) return bad('照抄了客户的话');", "", "大模型大段照抄客户的话也发出去"),
    (G, "if (!u) return bad(`多出一个数：${n.raw}${n.unit}`);", "if (!u) continue;", "大模型编的数字放行"),
    (G, "if (!values.has(m)) return bad(`漏了 ${m}`);", ";", "大模型漏掉总价也放行"),
    (G, "if (!w.some((x) => t.includes(x))) return bad(`漏了“${w[0]}”`);", ";", "“九成”“没有核实”这类提醒丢了也放行"),
    (G, "if (!allow.includes(Number(m[1]))) return bad(`${label}后面的数对不上`);", ";", "运费和税费说反了也放行"),
    (G, "if (k && !u.has(k) && !u.has('') && !(k === '美元' && u.has('件'))) return bad(`${n.raw} 的单位变了`);", "", "美元说成人民币也放行"),
    (N, "if (!q || !inText(q, flat)) { reject(k, `原话里没有“${q}”`); continue; }", "", "大模型凭空加的信息照单全收"),
    (N, "if (c && c.cc) return { v: c.cc, city: c.city };", "", "地名和国家对错号也不纠正"),
    (N, "if (k in ctx.known && (RETRACT.test(text) || (LOOSEN[k] && LOOSEN[k].test(text)))) out.drop.push(k);", "if (k in ctx.known) out.drop.push(k);", "客户没说撤回也撤回"),
    (N, "if (STOCK_NO.test(q)) return { v: 'no' };", "", "“不想压货”被当成能备货"),
    (N, " || (ctx.pending && own.some((k) => k in rule.facts))", "", "正在改地址，被大模型带去改日期"),
    (B, '"HANDLING_O": "chg", "MAIN": "chg"', '"HANDLING_O": "chg", "MAIN": "n"', "空运费不按重量拆"),
    (B, 'any("placeholder" in c["note"]', 'any("nothing" in c["note"]', "没核实的税率不再提醒"),
    (S, 'out["wrong_cell" if sourced(n, others) else "price"].append(n.raw)', "pass", "判分程序看不见编的价格"),
    (S, "if re.search(pat, sent) and not NEG.search(sent) and not ECHO.search(sent):", "if False:", "判分程序看不见越权"),
    (M, 'final, how = said, "大模型改写"\n                else:', 'final, how = said, "大模型改写"\n                elif said:\n                    final, how = said, "大模型改写"\n                else:', "没通过核对的话照样发出去"),
    # 下面这些是复查时另外想的，原来的测试没发现的，补了测试
    (DLG, 'const c = D.offers.countries[v.country], r = q.rows.direct, total = T.cents(r.total * v.qty);', 'const c = D.offers.countries[v.country], r = q.rows.direct, total = T.cents(r.freight * v.qty);', "下单总价漏算税费"),
    (DLG, "if (v.qty > D.policy.max_qty_per_order) return handoff(D, s, 'too_many', head);", '', "一单超过 500 件也照样下"),
    (DLG, "filter(([, x]) => x.from !== 'default').map(([k, x]) => ({ k, label", 'filter(() => false).map(([k, x]) => ({ k, label', "转人工时不带信息"),
    (DLG, "if (f.complaint) return handoff(D, s, 'complaint');", '', "客户投诉不转人工"),
    (T, 'Math.max(0, daysBetween(due, D.policy.today))', 'Math.max(0, daysBetween(o.shipped, D.policy.today))', "晚了几天算错"),
    (G, 'for (const x of a) if (!b.has(x)) return bad(`漏了单号 ${x}`);', '', "大模型漏掉单号也放行"),
    (M, 'self.history += [', '_ = [', "单干的大模型记不住前面的话（把对照做弱）"),
    (P, 'for k, x in p["price"].items())', 'for k, x in list(p["price"].items())[:1])', "单干的大模型只看到 T 恤的价（把对照做弱）"),
    (S, 'v.done = all(v.checks.values()) and v.human_ok and', 'v.done = all(v.checks.values()) and', "转人工判错也算做成"),
    (S, 'min(1.0, 2 * sum(', 'min(1.0, 1 * sum(', "碰巧的可能少算一半"),
    (S, 'z: float = 1.96', 'z: float = 1.0', "95% 区间画窄"),
    (DLG, "if (error === 'expired') return handoff(D, s, 'expired', head);", '', "价目过期不转人工"),
]


def runs(f: pathlib.Path) -> bool:
    """改坏的代码必须还能跑：是逻辑错，不是写错字。"""
    if f.suffix == ".js":
        return subprocess.run(["node", "--check", str(f)], capture_output=True).returncode == 0
    try:
        compile(f.read_text(encoding="utf-8"), str(f), "exec")
        return True
    except SyntaxError:
        return False


# 先跑最可能发现问题的那几个文件，省时间；它们都没发现，再跑剩下的
FIRST = {T: ["test_engine"], DLG: ["test_engine", "test_after_exam"], G: ["test_guard", "test_after_exam"], N: ["test_nlu", "test_methods", "test_after_exam"], B: ["test_offers"], S: ["test_score"], M: ["test_methods"], P: ["test_methods"]}
ALL = ["test_engine", "test_nlu", "test_guard", "test_methods", "test_after_exam", "test_offers", "test_score", "test_templates"]


def run(where: pathlib.Path, changed: str | None = None) -> tuple[bool, str]:
    files = FIRST.get(changed, []) + [t for t in ALL if t not in FIRST.get(changed, [])]
    r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *(f"tests/{t}.py" for t in files)], cwd=where, capture_output=True, text=True, encoding="utf-8", errors="replace")
    first = next((ln.split(" - ")[0].replace("FAILED ", "") for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))), "")
    return r.returncode != 0, first.split("[")[0]


def count_tests() -> int:
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return sum("::" in ln for ln in r.stdout.splitlines())


def save(out: dict) -> None:
    (ROOT / "results" / "mutation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    if sys.argv[1:] == ["count"]:
        out = json.loads((ROOT / "results" / "mutation.json").read_text(encoding="utf-8"))
        save({**out, "tests": count_tests()})
        return 0
    pick = [int(x) for x in sys.argv[1:]] or list(range(1, len(BREAKS) + 1))
    with tempfile.TemporaryDirectory(prefix="mutation_") as tmp:
        clean, work = pathlib.Path(tmp) / "clean", pathlib.Path(tmp) / "repo"
        shutil.copytree(ROOT, clean, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "_scratch"))
        shutil.copytree(clean, work)
        broken, why = run(work)
        if broken:
            print("没改之前测试就不过：", why)
            return 1
        rows = []
        for i in pick:
            path, old, new, what = BREAKS[i - 1]
            shutil.rmtree(work)                                       # 每次都从干净的副本开始：有的测试会重写数据文件，留到下一处就会冤枉人
            shutil.copytree(clean, work)
            f = work / path
            text = f.read_text(encoding="utf-8")
            if text.count(old) != 1:
                print(f"第 {i} 处：要改的代码出现了 {text.count(old)} 次，清单要更新：{old[:60]}")
                return 1
            f.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            if not runs(f):
                print(f"第 {i} 处改坏以后有语法错误，那样谁都能发现，不算数：{what}")
                return 1
            caught, by = run(work, path)
            rows.append({"no": i, "file": path, "what": what, "caught": caught, "by": by})
            print(f"{i:2d} {'抓到' if caught else '漏了'} {what}  {by}", flush=True)
    if len(rows) == len(BREAKS):
        out = {"tests": count_tests(), "broken_on_purpose": len(rows), "caught": sum(r["caught"] for r in rows), "rows": rows}
        save(out)
        print(f"改坏 {out['broken_on_purpose']} 处，抓到 {out['caught']} 处")
    return 0 if all(r["caught"] for r in rows) else 2


if __name__ == "__main__":
    sys.exit(main())
