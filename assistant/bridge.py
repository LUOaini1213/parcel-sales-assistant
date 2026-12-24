"""调用 engine/ 里的对话程序。网页和评测跑的是同一份代码，这里只负责传话。"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Engine:
    def __init__(self, root: pathlib.Path = ROOT):
        node = shutil.which("node")
        if not node:
            raise RuntimeError("需要先装 Node.js（18 以上），对话程序是用 JavaScript 写的，网页和评测共用")
        self.p = subprocess.Popen([node, str(root / "engine" / "cli.js")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  encoding="utf-8", bufsize=1)

    def call(self, op: str, **args):
        self.p.stdin.write(json.dumps({"op": op, **args}, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("对话程序退出了")
        r = json.loads(line)
        if not r["ok"]:
            raise RuntimeError(r["error"])
        return r["out"]

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.close()
            self.p.wait(timeout=10)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
