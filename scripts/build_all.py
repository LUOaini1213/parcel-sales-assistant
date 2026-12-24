"""一条命令重算全部结果。不需要大模型：大模型当时的原始回复都存着，这里重新判分、重新生成网页和说明。

    python scripts/build_all.py           重算并写文件（约一分钟）
    python scripts/build_all.py --check   重算一遍，和仓里的文件逐个比，不一致就报错（持续集成用）

要连大模型一起重跑（需要本机 Ollama 和 qwen3.5:4b）：
    python -m eval.run test --out _scratch/again     换个地方放，正式成绩不覆盖
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
FIRST = "results/test_first"


def steps():
    """每一步：说明，做什么，会写哪些文件。"""
    import build_docs
    import build_offers
    import build_site

    from eval import report, run

    def rules_again():
        """关键词规则不用大模型，直接重跑，和当时存下的逐字比对。"""
        from assistant.bridge import Engine
        from assistant.methods import load_data, make
        D = load_data(ROOT)
        old = {r["id"]: r["turns"] for r in map(json.loads, (ROOT / FIRST / "rules.jsonl").read_text(encoding="utf-8").splitlines())}
        with Engine() as e:
            m = make("rules", D, e, None)
            for it in run.load_items("test"):
                new = [t["reply"] for t in run.play(m, it)]
                was = [t["reply"] for t in old[it["id"]]]
                if new != was:
                    raise SystemExit(f"关键词规则版这一段和当时的回复不一样：{it['id']}")

    def grade():
        scores, verdicts = report.grade("test", ROOT / FIRST)
        for name, x in (("scores.json", scores), ("verdicts.json", verdicts)):
            (ROOT / FIRST / name).write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    yield "价目表", build_offers.main, ["data/offers.json"]
    if (ROOT / FIRST / "combo.jsonl").exists():
        yield "关键词规则重跑一遍", rules_again, []
        yield "三种做法重新判分", grade, [f"{FIRST}/scores.json", f"{FIRST}/verdicts.json"]
    yield "网页", build_site.main, ["docs/index.html"]
    yield "说明", lambda: build_docs.main(), list(build_docs.OUT.values())


def main() -> int:
    check, bad = "--check" in sys.argv, []
    sys.argv = sys.argv[:1]
    for name, fn, files in steps():
        before = {f: (ROOT / f).read_bytes() if (ROOT / f).exists() else None for f in files}
        fn()
        print("完成", name, flush=True)
        bad += [f for f in files if check and (ROOT / f).read_bytes() != before[f]]
    if bad:
        print("重算出来的和仓里的不一样：", bad)
        subprocess.run(["git", "diff", "--stat"], cwd=ROOT)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
