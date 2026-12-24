"""一条命令重算全部结果。不需要大模型：大模型当时的原始回复都存着，这里重新判分、重新生成网页和说明。

    python scripts/build_all.py           重算并写文件（不到一分钟）
    python scripts/build_all.py --check   重算一遍，和仓里的文件逐个比，不一致就报错（持续集成用）

要连大模型一起重跑（需要本机 Ollama 和 qwen3.5:4b）：
    python -m eval.run second --out _scratch/again     换个地方放，正式成绩不覆盖

第一次考试用的是第一版程序（提交号见 results/test_first/about.json 的 frozen_at），现在的程序已经改过，
所以第一次考试只重新判分，不重放；加试用的就是现在这一版，从头重放，回复要和当时一字不差。
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
EXAMS = {"test": "results/test_first", "second": "results/second_exam"}


def steps():
    """每一步：说明，做什么，会写哪些文件。"""
    import build_docs
    import build_offers
    import build_site

    from eval import questions_saved, report, run, seen_again, solo_more

    def again():
        """把加试重放一遍：关键词规则直接重跑，本方案用当时大模型的原始输出。"""
        for name in ("rules", "combo"):
            bad = run.replay(name, ROOT / EXAMS["second"], run.load_items("second"))
            if bad:
                raise SystemExit(f"加试里 {name} 的这几段，现在的程序说的话和当时不一样：{bad}")

    def grade():
        for name, folder in EXAMS.items():
            report.write(name, ROOT / folder)

    yield "价目表", build_offers.main, ["data/offers.json"]
    yield "加试重放一遍", again, []
    yield "两次考试重新判分", grade, [f"{folder}/{f}" for folder in EXAMS.values() for f in ("scores.json", "verdicts.json", "scores_checked.json")]
    yield "补测重新判分", solo_more.main, ["results/solo_more_rules/scores.json"]
    yield "看过的题再做一遍", seen_again.main, ["results/later_runs.json"]
    yield "少问几句会不会选错", questions_saved.main, ["results/questions_saved.json"]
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
