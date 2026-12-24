"""本机 Ollama 的最小客户端。温度 0、固定随机种子、不开思考。出错就抛 LLMDown，由调用方退回规则版。"""
from __future__ import annotations

import time

import httpx

BASE = "http://127.0.0.1:11434"
OPTIONS = {"temperature": 0, "seed": 7, "num_ctx": 4096, "num_gpu": 99}


class LLMDown(RuntimeError):
    pass


class LLM:
    def __init__(self, model: str, base: str = BASE, timeout: float = 120.0):
        self.model, self.base, self.timeout = model, base, timeout

    def make_room(self) -> None:
        """显卡只有 4 GB，一次只放得下一个模型：先让闲着的别的模型退出来。拿到大模型的锁之后才调用。"""
        try:
            for m in httpx.get(self.base + "/api/ps", timeout=10).json().get("models", []):
                if m["name"] != self.model:
                    httpx.post(self.base + "/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
                    time.sleep(2)
        except (httpx.HTTPError, ValueError) as e:
            raise LLMDown(f"{type(e).__name__}: {e}") from e

    def chat(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 300, **options) -> tuple[str, float]:
        body = {"model": self.model, "messages": messages, "stream": False, "think": False, "keep_alive": "3m",
                "options": {**OPTIONS, "num_predict": max_tokens, **options}}
        if schema:
            body["format"] = schema
        t = time.time()
        try:
            r = httpx.post(self.base + "/api/chat", json=body, timeout=self.timeout)
            if r.status_code == 500 and "num_gpu" in body["options"]:   # 显卡放不下整个模型，就让 Ollama 自己决定放多少
                del body["options"]["num_gpu"]
                self.partial_gpu = True
                r = httpx.post(self.base + "/api/chat", json=body, timeout=self.timeout)
            if r.status_code != 200:
                raise LLMDown(f"HTTP {r.status_code}: {r.text[:300]}")
            text = r.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise LLMDown(f"{type(e).__name__}: {e}") from e
        return text.strip(), round(time.time() - t, 2)
