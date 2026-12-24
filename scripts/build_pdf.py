"""把 docs/product.md 排成 A4 横版 PDF（docs/product.pdf）。需要 Node 和 Playwright 的 Chromium，持续集成里不跑。
字体用思源黑体（Noto Sans SC，开源许可 OFL），因为字体会嵌进 PDF。

    npm install playwright && npx playwright install chromium     第一次用
    python scripts/build_pdf.py
"""
from __future__ import annotations

import html
import pathlib
import re
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSS = """@page{size:A4 landscape;margin:11mm 12mm}
body{font:9.6pt/1.5 "Noto Sans SC","Source Han Sans SC",sans-serif;color:#22262b;margin:0}
h1{font-size:17pt;margin:0 0 4pt}h2{font-size:12.5pt;margin:12pt 0 5pt;color:#0f5f58;break-after:avoid}p{margin:4pt 0}
table{border-collapse:collapse;width:100%;margin:5pt 0 7pt}th,td{border:.6pt solid #cfccc3;padding:3pt 5pt;vertical-align:top;text-align:left}
th{background:#e3efec;font-weight:600}tr,.small{break-inside:avoid}td.r,th.r{text-align:right;white-space:nowrap}.n{white-space:nowrap}code{font-family:inherit;font-size:9pt}"""


def inline(s: str) -> str:
    s = html.escape(s, quote=False).replace("&lt;br&gt;", "<br>")
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', s)


def to_html(md: str) -> str:
    """只认这份文档用到的几种写法：标题、段落、表格、粗体、行内代码、链接。"""
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if m := re.match(r"(#+) (.+)", ln):
            out.append(f"<h{len(m[1])}>{inline(m[2])}</h{len(m[1])}>")
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            right = [a.endswith(":") for a in rows[1]]
            css = lambda c, r: ' class="r"' if r else ' class="n"' if len(c) <= 6 else ""                       # noqa: E731  短的不折行
            cell = lambda tag, r: "".join(f"<{tag}{css(c, k)}>{inline(c)}</{tag}>" for c, k in zip(r, right))   # noqa: E731,B023
            small = ' class="small"' if len(rows) <= 8 else ""                                                 # 短表格不拆到两页
            out.append(f"<table{small}><thead><tr>{cell('th', rows[0])}</tr></thead><tbody>" + "".join(f"<tr>{cell('td', r)}</tr>" for r in rows[2:]) + "</tbody></table>")
            continue
        elif ln.strip():
            out.append(f"<p>{inline(ln)}</p>")
        i += 1
    return f'<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><title>寄件顾问：产品说明</title><style>{CSS}</style><body>{"".join(out)}</body></html>'


def main() -> None:
    page = to_html((ROOT / "docs" / "product.md").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "product.html"
        src.write_text(page, encoding="utf-8")
        subprocess.run(["node", str(ROOT / "scripts" / "print_pdf.cjs"), str(src), str(ROOT / "docs" / "product.pdf")], check=True)
    from pypdf import PdfReader
    print("写好 docs/product.pdf，", len(PdfReader(ROOT / "docs" / "product.pdf").pages), "页")


if __name__ == "__main__":
    main()
