"""说明、网页和结果文件是不是一致；公开文件里有没有不该出现的东西。"""
import json
import re
import subprocess
import sys

import pytest
from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
EXAMS = {"test": ("test_first", 70), "second": ("second_exam", 35)}


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    return [ROOT / p for p in out if p and not p.endswith((".png", ".pdf"))]


def test_documents_match_the_results():
    import build_docs
    for name, text in build_docs.render().items():
        assert (ROOT / name).read_text(encoding="utf-8") == text, f"{name} 过期了，请重跑 scripts/build_docs.py"


def test_page_is_built_from_the_current_code():
    import build_site
    assert (ROOT / "docs" / "index.html").read_text(encoding="utf-8") == build_site.build(), "网页过期了，请重跑 scripts/build_site.py"


def test_page_needs_no_network():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", html) and "fetch(" not in html and "XMLHttpRequest" not in html


def test_page_talks_like_the_tested_engine(engine, tmp_path):
    """把网页里的那份代码单独拿出来跑，和评测用的逐句对比。"""
    js = tmp_path / "run.js"
    js.write_text("""const fs=require('fs');const h=fs.readFileSync(process.argv[2],'utf8');
const blocks=[...h.matchAll(/<script>([\\s\\S]*?)<\\/script>/g)].map(m=>m[1]);
const data=/const DATA = (.*);\\n/.exec(blocks[1])[1];
const D=JSON.parse(data);const run=new Function(blocks[0]+';return globalThis.PSA;');const P=run();
let s=P.dialog.newState();const out=[];for(const t of JSON.parse(process.argv[3])){const r=P.dialog.step(D,s,t);s=r.state;out.push(r.reply.text);}console.log(JSON.stringify(out));""", encoding="utf-8")
    talk = ["寄 T 恤到泰国多少钱", "不行，卖一件发一件", "改成菲律宾", "先寄 20 件", "确认", "TS1003 怎么还没到", "确认", "打五折"]
    got = json.loads(subprocess.run(["node", str(js), str(ROOT / "docs" / "index.html"), json.dumps(talk)], capture_output=True, check=True).stdout.decode("utf-8"))
    state, want = engine.call("new"), []
    for t in talk:
        r = engine.call("step", state=state, text=t)
        state = r["state"]
        want.append(r["reply"]["text"])
    assert got == want


def test_product_document_is_at_most_four_pages():
    from pypdf import PdfReader
    pdf = PdfReader(ROOT / "docs" / "product.pdf")
    assert 1 <= len(pdf.pages) <= 4
    text = re.sub(r"\s", "", "".join(p.extract_text() for p in pdf.pages))
    for folder, _ in EXAMS.values():
        m = json.loads((ROOT / "results" / folder / "scores_checked.json").read_text(encoding="utf-8"))["methods"]
        for k in ("rules", "solo", "combo"):
            assert f"{m[k]['done']}/{m[k]['dialogs']}" in text, "PDF 过期了，请重跑 scripts/build_pdf.py"


def test_text_files_are_clean():
    """换行统一；没有本机路径；没有邮箱地址。"""
    path, mail = re.compile(r"(?<![A-Za-z])[A-Z]:[\\/]+[A-Za-z一-鿿]|/c/[U]sers|/home/\w"), re.compile(r"[\w.+-]+@[\w-]+\.\w{2,}")
    for f in tracked():
        if not f.exists():
            continue
        raw = f.read_bytes()
        assert b"\r\n" not in raw, f
        text = raw.decode("utf-8")
        assert not path.search(text), (f, path.search(text))
        assert not mail.search(text), (f, mail.search(text))


@pytest.mark.parametrize("method", ["rules", "solo", "combo"])
@pytest.mark.parametrize("exam", list(EXAMS))
def test_every_question_was_answered_once(exam, method):
    folder, n = EXAMS[exam]
    ids = [json.loads(ln)["id"] for ln in (ROOT / "results" / folder / f"{method}.jsonl").read_text(encoding="utf-8").splitlines()]
    cards = [c["id"] for c in json.loads((ROOT / "eval" / f"{exam}_cards.json").read_text(encoding="utf-8"))["cards"]]
    assert sorted(ids) == sorted(cards) and len(ids) == len(set(ids)) == n


def test_readme_states_the_real_number_of_tests(request):
    n = len(request.session.items)
    if n < 200:
        pytest.skip("只跑了一部分测试，不核对总数")
    assert f"{n} 个测试" in (ROOT / "README.md").read_text(encoding="utf-8")
