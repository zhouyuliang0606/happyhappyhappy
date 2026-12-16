#!/usr/bin/env python3
"""Markdown -> DOCX for submission materials (headings, tables, lists, code blocks)."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


def clean(text: str) -> str:
    return text.replace("**", "").replace("`", "").strip()


def set_run_font(run, name: str = "宋体", size: float = 10.5, bold: bool | None = None, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), name)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def add_para(doc, text, *, size=10.5, font="宋体", bold=False, color=None,
             align=None, space_after=4):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    run = p.add_run(text)
    set_run_font(run, font, size, bold, color)
    return p


def shade(paragraph, fill="F2F2F2"):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)


def convert(src: Path, out: Path) -> None:
    lines = src.read_text(encoding="utf-8").splitlines()
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.2)
        sec.bottom_margin = Cm(2.2)
        sec.left_margin = Cm(2.4)
        sec.right_margin = Cm(2.4)
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    i = 0
    in_code = False
    code_lines: list[str] = []
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        if line.startswith("```"):
            if not in_code:
                in_code = True
                code_lines = []
            else:
                in_code = False
                for cl in code_lines:
                    p = doc.add_paragraph()
                    p.paragraph_format.space_after = Pt(0)
                    shade(p)
                    r = p.add_run(cl if cl else " ")
                    set_run_font(r, "Consolas", 9)
                doc.add_paragraph().paragraph_format.space_after = Pt(2)
            i += 1
            continue
        if in_code:
            code_lines.append(raw.rstrip("\n"))
            i += 1
            continue
        if not line or line == "---":
            i += 1
            continue
        if line.startswith("# "):
            add_para(doc, clean(line[2:]), size=18, font="微软雅黑", bold=True,
                     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
            i += 1
            continue
        if line.startswith("### "):
            p = add_para(doc, clean(line[4:]), size=12, font="微软雅黑", bold=True,
                         color=(0, 0, 0), space_after=4)
            p.paragraph_format.space_before = Pt(6)
            i += 1
            continue
        if line.startswith("## "):
            p = add_para(doc, clean(line[3:]), size=14, font="微软雅黑", bold=True,
                         color=(0, 0, 0), space_after=6)
            p.paragraph_format.space_before = Pt(10)
            i += 1
            continue
        if line.startswith("> "):
            buf = [clean(line[2:])]
            i += 1
            while i < len(lines) and lines[i].strip().startswith(">"):
                nxt = lines[i].strip()[1:].strip()
                if nxt:
                    buf.append(clean(nxt))
                i += 1
            add_para(doc, "  ".join(buf), size=9.5, color=(80, 80, 80), space_after=3)
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [clean(c) for c in lines[i].strip().strip("|").split("|")]
                rows.append(cells)
                i += 1
            header, data = rows[0], rows[2:]
            ncols = len(header)
            table = doc.add_table(rows=1, cols=ncols)
            table.style = "Table Grid"
            for j, h in enumerate(header[:ncols]):
                cell = table.rows[0].cells[j]
                cell.text = ""
                r = cell.paragraphs[0].add_run(h)
                set_run_font(r, "微软雅黑", 8.5, bold=True)
            for row in data:
                cells = table.add_row().cells
                for j in range(ncols):
                    val = row[j] if j < len(row) else ""
                    cells[j].text = ""
                    r = cells[j].paragraphs[0].add_run(val)
                    set_run_font(r, "宋体", 8.5)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
            continue
        if line.startswith("- [ ] "):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run("☐ " + clean(line[6:]))
            set_run_font(r, "宋体", 10.5)
            i += 1
            continue
        if line.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(clean(line[2:]))
            set_run_font(r, "宋体", 10.5)
            i += 1
            continue
        m = re.match(r"^(\d+)\.\s+(.*)$", line)
        if m:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.first_line_indent = Cm(-0.4)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(f"{m.group(1)}. {clean(m.group(2))}")
            set_run_font(r, "宋体", 10.5)
            i += 1
            continue
        add_para(doc, clean(line), size=10.5, space_after=4)
        i += 1

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src")
    parser.add_argument("out")
    args = parser.parse_args()
    convert(Path(args.src), Path(args.out))
    print(f"[md2docx] {args.src} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
