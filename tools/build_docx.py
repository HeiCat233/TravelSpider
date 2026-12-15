# -*- coding: utf-8 -*-
"""把 outputs/report/00-报告正文.md 转成符合课程格式的 docx。"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(r"D:\develop\homework\spider")
REPORT = ROOT / "outputs" / "report" / "00-报告正文.md"
FIGDIR = ROOT / "outputs" / "figures"
OUT = ROOT / "outputs" / "report" / "00-报告正文.docx"

CN_BODY = "宋体"
CN_HEAD = "黑体"
EN_FONT = "Times New Roman"


def set_run(run, *, cn=CN_BODY, en=EN_FONT, size=12, bold=False, color=None):
    run.font.name = en
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), en)
    rfonts.set(qn("w:hAnsi"), en)
    rfonts.set(qn("w:eastAsia"), cn)


def body_para(doc, text, *, indent=True, bold=False, size=12, align=None, space_after=0):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    if indent:
        pf.first_line_indent = Pt(size * 2)
    if align is not None:
        p.alignment = align
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2])
            set_run(r, size=size, bold=True)
        else:
            r = p.add_run(part)
            set_run(r, size=size, bold=bold)
    return p


def heading(doc, text, level):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(12 if level == 1 else 6)
    pf.space_after = Pt(6 if level == 1 else 3)
    pf.keep_with_next = True
    if level == 1:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(text)
        set_run(r, cn=CN_HEAD, en=CN_HEAD, size=16, bold=True)
    else:
        r = p.add_run(text)
        set_run(r, cn=CN_HEAD, en=CN_HEAD, size=14, bold=True)
    ppr = p._element.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), str(level - 1))
    ppr.append(outline)
    return p


def add_toc(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("目  录")
    set_run(r, cn=CN_HEAD, en=CN_HEAD, size=16, bold=True)
    p2 = doc.add_paragraph()
    run = p2.add_run()
    fld1 = OxmlElement("w:fldChar"); fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    fld2 = OxmlElement("w:fldChar"); fld2.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t"); t.text = "（在 Word 中右键“更新域”生成目录）"
    fld3 = OxmlElement("w:fldChar"); fld3.set(qn("w:fldCharType"), "end")
    run._r.append(fld1); run._r.append(instr); run._r.append(fld2)
    run._r.append(t); run._r.append(fld3)
    doc.add_page_break()


def add_page_number(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld1 = OxmlElement("w:fldChar"); fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = "PAGE"
    fld2 = OxmlElement("w:fldChar"); fld2.set(qn("w:fldCharType"), "end")
    run._r.append(fld1); run._r.append(instr); run._r.append(fld2)
    set_run(run, size=9)


def add_figure(doc, caption, filename):
    path = FIGDIR / filename
    if path.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run()
        run.add_picture(str(path), width=Cm(14.2))
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.paragraph_format.space_before = Pt(0)
    cp.paragraph_format.space_after = Pt(8)
    r = cp.add_run(caption)
    set_run(r, size=10.5)


def add_table_caption(doc, caption):
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.paragraph_format.space_before = Pt(6)
    cp.paragraph_format.space_after = Pt(3)
    cp.paragraph_format.keep_with_next = True
    r = cp.add_run(caption)
    set_run(r, size=10.5, bold=True)


def add_table(doc, rows):
    if not rows:
        return
    ncol = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncol)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j in range(ncol):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            text = row[j] if j < len(row) else ""
            r = p.add_run(text)
            set_run(r, size=9.5, bold=(i == 0))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_code(doc, lines):
    for line in lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.0
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.left_indent = Cm(0.5)
        r = p.add_run(line if line else " ")
        set_run(r, cn="宋体", en="Consolas", size=9)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F4F4F4")
        p._p.get_or_add_pPr().append(shd)


def append_appendix_a(doc):
    body_para(doc, "以下按数据流顺序列出核心文件与关键函数签名；完整源码见项目仓库。", indent=True)
    files = [
        ("main.py", "命令行总入口"),
        ("collector/http.py", "限速、重试、UA 池、robots 校验"),
        ("collector/scheduler.py", "小顶堆优先队列与断点续爬"),
        ("collector/importer.py", "外部数据导入与文本 POI 抽取"),
        ("processing/clean.py", "四级清洗与质量报告"),
        ("processing/dedup.py", "SimHash + Jaccard 两级去重"),
        ("processing/sentiment.py", "情感词典打分"),
        ("processing/tfidf.py", "TF-IDF 向量化"),
        ("processing/kmeans.py", "K-Means 与 PCA"),
        ("security/crypto.py", "AES-256-GCM 字段加密"),
        ("security/auth.py", "JWT 签发与校验"),
        ("web/app.py", "Flask 路由与只读 API"),
    ]
    for rel, desc in files:
        path = ROOT / rel
        if not path.exists():
            continue
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(f"{rel}  ——  {desc}")
        set_run(r, cn=CN_HEAD, en=CN_HEAD, size=10.5, bold=True)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        sigs = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args]
                sigs.append(f"def {node.name}({', '.join(args)})")
            elif isinstance(node, ast.ClassDef):
                sigs.append(f"class {node.name}")
        for sig in sigs[:12]:
            q = doc.add_paragraph()
            q.paragraph_format.left_indent = Cm(0.6)
            q.paragraph_format.space_before = Pt(0)
            q.paragraph_format.space_after = Pt(0)
            r = q.add_run(sig)
            set_run(r, en="Consolas", size=9)


def main():
    md = REPORT.read_text(encoding="utf-8")
    state = {"done": False}

    def _repl(m):
        if "TODO" in m.group(0) and not state["done"]:
            state["done"] = True
            return "[[APPENDIX_A]]"
        return ""

    md = re.sub(r"<!--.*?-->", _repl, md, flags=re.S)

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    sec.left_margin = Cm(3.17)
    sec.right_margin = Cm(3.17)
    add_page_number(sec)

    style = doc.styles["Normal"]
    style.font.name = EN_FONT
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), CN_BODY)

    for _ in range(4):
        doc.add_paragraph()
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run("大数据分析及安全")
    set_run(r, cn=CN_HEAD, en=CN_HEAD, size=22, bold=True)
    t2 = doc.add_paragraph(); t2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t2.add_run("课程期末报告（大作业）")
    set_run(r, cn=CN_HEAD, en=CN_HEAD, size=18, bold=True)
    doc.add_paragraph()
    t3 = doc.add_paragraph(); t3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t3.add_run("基于内容社区笔记的云南文旅分析与安全存储平台")
    set_run(r, cn=CN_HEAD, en=CN_HEAD, size=18, bold=True)
    for _ in range(6):
        doc.add_paragraph()
    for line in ["组    别：第 X 组", "组    员：XXX  XXX", "指导教师：XXX", "日    期：2026 年 12 月"]:
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(line)
        set_run(r, size=14)
    doc.add_page_break()

    add_toc(doc)

    lines = md.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].rstrip()
        if not line:
            i += 1
            continue

        if line.strip() == "[[APPENDIX_A]]":
            append_appendix_a(doc)
            i += 1
            continue

        if line.startswith("# ") and not line.startswith("## "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(18)
            r = p.add_run(line[2:].strip())
            set_run(r, cn=CN_HEAD, en=CN_HEAD, size=18, bold=True)
            i += 1
            continue

        if line.startswith("## "):
            heading(doc, line[3:].strip(), 1)
            i += 1
            continue
        if line.startswith("### "):
            heading(doc, line[4:].strip(), 2)
            i += 1
            continue

        m = re.match(r"^> \*\*(图\d+[^*]*)\*\*（占位：生成 docx 时插入 ([^）]+)）", line)
        if m:
            add_figure(doc, m.group(1).strip(), m.group(2).strip())
            i += 1
            continue

        m = re.match(r"^> \*\*(表\d+[^*]*)\*\*", line)
        if m:
            add_table_caption(doc, m.group(1).strip())
            i += 1
            while i < n and not lines[i].strip():
                i += 1
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if not re.match(r"^[\s\-:|]+$", raw):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue

        if line.startswith(">"):
            body_para(doc, line.lstrip("> ").strip(), indent=True)
            i += 1
            continue

        if line.strip().startswith("```"):
            i += 1
            code = []
            while i < n and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            add_code(doc, code)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
            continue

        if line.strip().startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if not re.match(r"^[\s\-:|]+$", raw):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue

        if line.strip() == "---":
            i += 1
            continue

        if line.strip() in ("**摘要**", "**关键词**：", "**关键词**"):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(line.strip().strip("*"))
            set_run(r, cn=CN_HEAD, en=CN_HEAD, size=12, bold=True)
            i += 1
            continue

        if re.match(r"^(\s*)([-*]|\d+\.)\s+", line):
            body_para(doc, re.sub(r"^(\s*)([-*]|\d+\.)\s+", "", line), indent=False)
            i += 1
            continue

        if re.match(r"^\[\d+\]", line.strip()):
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.line_spacing = 1.5
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.left_indent = Pt(24)
            pf.first_line_indent = Pt(-24)
            r = p.add_run(line.strip())
            set_run(r, size=10.5)
            i += 1
            continue

        body_para(doc, line.strip(), indent=True)
        i += 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print("saved", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
