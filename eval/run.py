"""把考题逐段放给三种做法听，记下每一句回复。每做完一段就落盘，断了接着跑。

    python -m eval.run dev  --out _scratch/dev1                    开发时随便跑
    python -m eval.run test --out results/test_first --frozen 18fa1f4     正式考试，只跑一次
    python -m eval.run test --out results/test_first --methods rules   只跑不用大模型的那一种
    python -m eval.run second --out results/second_exam --frozen f5610d9    改完之后的加试，另一套没见过的题

大模型的原始输出都存下来，之后不用大模型也能重新判分（见 eval/report.py）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys
import time

from assistant.bridge import ROOT, Engine
from assistant.llm import OPTIONS, LLM
from assistant.methods import load_data, make

HERE = pathlib.Path(__file__).resolve().parent
MODEL = "qwen3.5:4b"
FROZEN = ["engine", "assistant", "templates", "data", "eval/score.py"]      # 出题之前就定下、考试时不许动的部分


def load_items(name: str) -> list[dict]:
    """场景卡（标准答案）加上另一个模型写的客户原话。"""
    cards = json.loads((HERE / f"{name}_cards.json").read_text(encoding="utf-8"))["cards"]
    said = json.loads((HERE / f"{name}_dialogs.json").read_text(encoding="utf-8"))["dialogs"]
    out = []
    for c in cards:
        if name == "dev" and not said.get(c["id"], {}).get("turns"):
            continue                                         # 开发题可以边写边用，没写好的先跳过
        turns = said[c["id"]]["turns"]
        if len(turns) != len(c["facts"]):
            raise ValueError(f"{c['id']} 的句数和场景卡对不上")
        out.append({**c, "turns": turns})
    return out


def play(method, item: dict) -> list[dict]:
    method.start()
    return [method.turn(text, item.get("fail", {}).get(str(i))) for i, text in enumerate(item["turns"], 1)]


class Recorded:
    """用当时存下的大模型原始输出代替真的大模型，按顺序一句一句还回去。"""

    def __init__(self, turns: list[dict]):
        self.left = [t[k] for t in turns for k in ("raw_hear", "raw_say") if k in t]

    def chat(self, *_args, **_kw) -> tuple[str, float]:
        return self.left.pop(0), 0.0


def replay(name: str, folder: pathlib.Path, items: list[dict]) -> list[str]:
    """不用大模型，把存下的考试再走一遍，返回和当时回复不一样的那些编号。只用大模型的那一版没有程序参与，不用重放。"""
    old, D, bad = {r["id"]: r["turns"] for r in map(json.loads, (folder / f"{name}.jsonl").read_text(encoding="utf-8").splitlines())}, load_data(), []
    with Engine() as e:
        for it in items:
            was = old[it["id"]]
            now = play(make(name, D, e, Recorded(was) if name == "combo" else None), it)
            if [(t["reply"], t["plan"], t["to_human"]) for t in now] != [(t["reply"], t["plan"], t["to_human"]) for t in was]:
                bad.append(it["id"])
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["dev", "test", "second"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--methods", default="rules,combo,solo")
    ap.add_argument("--budget", type=float, default=540, help="最多跑多少秒，到点就停")
    ap.add_argument("--only", help="只跑编号里带这几个字的，逗号分开")
    ap.add_argument("--frozen", help="冻结时的提交号：先核对助手和判分程序从那以后没有改过，改过就不跑")
    a = ap.parse_args()
    items, D, t0 = load_items(a.name), load_data(), time.time()
    if a.only:
        items = [x for x in items if any(k in x["id"] for k in a.only.split(","))]
    if a.frozen:
        changed = subprocess.run(["git", "diff", "--name-only", a.frozen, "--", *FROZEN], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        if changed:
            print("冻结以后改过这些文件，不能算第一次考试：", changed)
            return 5
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    meta = out / "about.json"
    if not meta.exists():
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "engine", "assistant", "templates", "data"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
        meta.write_text(json.dumps({"started": dt.datetime.now().isoformat(timespec="seconds"), "model": MODEL, "options": OPTIONS, "code": head, "code_changed_since": dirty, "frozen_at": a.frozen},
                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    with Engine() as engine:
        for name in a.methods.split(","):
            f = out / f"{name}.jsonl"
            done = {json.loads(line)["id"] for line in f.read_text(encoding="utf-8").splitlines()} if f.exists() else set()
            llm = None
            if name != "rules" and any(it["id"] not in done for it in items):
                llm = LLM(MODEL)
                llm.make_room()
            m = make(name, D, engine, llm)
            for it in items:
                if it["id"] in done:
                    continue
                if time.time() - t0 > a.budget:
                    print("时间到，下次接着跑")
                    return 3
                t = time.time()
                turns = play(m, it)
                if any("down" in x or x.get("error") == "LLMDown" for x in turns):
                    print(it["id"], "大模型没连上，这一段不记，先停下")
                    return 4
                with f.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps({"id": it["id"], "turns": turns}, ensure_ascii=False) + "\n")
                print(name, it["id"], f"{time.time() - t:.1f}s", flush=True)
    print("跑完了")
    return 0


if __name__ == "__main__":
    sys.exit(main())
