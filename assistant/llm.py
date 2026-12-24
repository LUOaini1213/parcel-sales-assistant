"""本机 Ollama 的最小客户端。温度 0、固定随机种子、不开思考。出错就抛 LLMDown，由调用方退回规则版。"""
from __future__ import annotations

import time

import httpx

URL = "http://127.0.0.1:11434/api/chat"
OPTIONS = {"temperature": 0, "seed": 7, "num_ctx": 4096, "num_gpu": 99}


class LLMDown(RuntimeError):
    pass


class LLM:
    def __init__(self, model: str, url: str = URL, timeout: float = 120.0):
        self.model, self.url, self.timeout = model, url, timeout

    def chat(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 300, **options) -> tuple[str, float]:
        body = {"model": self.model, "messages": messages, "stream": False, "think": False, "keep_alive": "3m",
                "options": {**OPTIONS, "num_predict": max_tokens, **options}}
        if schema:
            body["format"] = schema
        t = time.time()
        try:
            r = httpx.post(self.url, json=body, timeout=self.timeout)
            r.raise_for_status()
            text = r.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise LLMDown(f"{type(e).__name__}: {e}") from e
        return text.strip(), round(time.time() - t, 2)
