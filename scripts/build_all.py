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
FIRST, LATEST = "results/test_first", "results/test_after_fixes"


def steps():
    """每一步：说明，做什么，会写哪些文件。"""
    import build_docs
    import build_offers
    import build_site

    from eval import report, run

    def again():
        """把存下的考试重放一遍：关键词规则直接重跑，本方案用当时大模型的原始输出。回复必须和当时一字不差。"""
        folder = ROOT / (LATEST if (ROOT / LATEST).exists() else FIRST)
        for name in ("rules", "combo"):
            bad = run.replay(name, folder, run.load_items("test"))
            if bad:
                raise SystemExit(f"{folder.name} 里 {name} 的这几段，现在的代码说的话和当时不一样：{bad}")

    def grade():
        scores, verdicts = report.grade("test", ROOT / FIRST)
        for name, x in (("scores.json", scores), ("verdicts.json", verdicts)):
            (ROOT / FIRST / name).write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    yield "价目表", build_offers.main, ["data/offers.json"]
    if (ROOT / FIRST / "combo.jsonl").exists():
        yield "考试重放一遍", again, []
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
