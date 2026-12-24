import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def D():
    from assistant.methods import load_data
    return load_data(ROOT)


@pytest.fixture(scope="session")
def engine():
    from assistant.bridge import Engine
    with Engine(ROOT) as e:
        yield e


@pytest.fixture()
def talk(engine):
    """跟助手说几句话，返回每一轮的结果。写法：talk("第一句", "第二句")；要模拟系统出错就写 ("第一句", {"quote": "timeout"})。"""
    def run(*texts, nlu=None):
        state, out = engine.call("new", customer="K01"), []
        for i, x in enumerate(texts):
            text, fail = x if isinstance(x, tuple) else (x, None)
            r = engine.call("step", state=state, text=text, fail=fail, nlu=(nlu or {}).get(i))
            state = r["state"]
            out.append(r)
        return out
    return run
