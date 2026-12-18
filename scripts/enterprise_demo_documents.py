"""Render the detailed company evidence packs from the versioned Markdown sources."""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from enterprise_demo_data import DEPARTMENTS, artifact_name

CORPUS_DIR = Path(__file__).with_name("enterprise_demo_corpus")
HEADER = re.compile(r"\A<!-- fixture (\{[^\n]+\}) -->\n")
PAGE = "<!-- page -->"
BRAND = "澄川工业服务  /  虚构验收资料"


@dataclass(frozen=True)
class Edition:
    number: int
    source: str


@dataclass(frozen=True)
class Evidence:
    team: str
    title: str
    format: str
    level: int
    shared: bool
    editions: tuple[Edition, ...]

    @property
    def filename(self):
        return artifact_name(self.title + "." + self.format)

    def render(self, edition):
        if self.format == "pdf":
            return render_pdf(self.title, edition.source)
        if self.format == "docx":
            return render_word(self.title, edition.source)
        return edition.source.encode("utf-8")


def evidence_library():
    editions = defaultdict(list)
    specs = {}
    for path in sorted(CORPUS_DIR.glob("*.md")):
        content = path.read_text(encoding="utf-8")
        matched = HEADER.match(content)
        if not matched:
            raise ValueError(f"资料头缺失：{path.name}")
        data = json.loads(matched[1])
        title, kind = data["title"], data["format"]
        team, level, shared = (
            data["team"],
            data.get("level", 1),
            data.get("shared", False),
        )
        edition = data.get("edition", 1)
        if team not in DEPARTMENTS or kind not in ("md", "pdf", "docx"):
            raise ValueError(f"资料归属或格式无效：{path.name}")
        if level not in (1, 2, 3) or (shared and level != 1):
            raise ValueError(f"资料密级与共享规则不兼容：{path.name}")
        if any(char in title for char in "/\\:*?<>|"):
            raise ValueError(f"资料标题含有文件名特殊字符：{path.name}")
        source = content[matched.end() :].strip() + "\n"
        if len(source) < 330 or not source.startswith("# " + title + "\n"):
            raise ValueError(f"资料正文或标题无效：{path.name}")
        key = (title, kind)
        spec = (team, level, shared)
        if specs.setdefault(key, spec) != spec:
            raise ValueError(f"同名制度的版本归属不一致：{path.name}")
        editions[key].append(Edition(edition, source))
    for (title, kind), items in editions.items():
        items = sorted(items, key=lambda item: item.number)
        if [item.number for item in items] != list(range(1, len(items) + 1)):
            raise ValueError(f"资料版本编号不连续：{title}")
        team, level, shared = specs[(title, kind)]
        yield Evidence(team, title, kind, level, shared, tuple(items))


def blocks(source):
    table = []
    for line in source.splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            cells = [cell.strip() for cell in line[1:-1].split("|")]
            if not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                table.append(cells)
            continue
        if table:
            yield "table", table
            table = []
        if line == PAGE:
            yield "page", None
        elif line.startswith("# "):
            yield "title", line[2:]
        elif line.startswith("## "):
            yield "heading", line[3:]
        elif line:
            yield "text", line
    if table:
        yield "table", table


def render_pdf(title, source):
    from fpdf import FPDF

    candidates = (
        os.getenv("EB_DEMO_CJK_FONT", ""),
        "C:/Windows/Fonts/msyh.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    )
    font = next((path for path in candidates if path and Path(path).is_file()), None)
    if font is None:
        raise ValueError("找不到可供 PDF 导出的中文字体，请设置 EB_DEMO_CJK_FONT")

    class EvidencePdf(FPDF):
        def header(self):
            self.set_font("Body", size=9)
            self.set_text_color(70, 88, 113)
            self.cell(0, 7, BRAND, new_x="LMARGIN", new_y="NEXT")
            self.ln(3)

        def footer(self):
            self.set_y(-14)
            self.set_font("Body", size=9)
            self.set_text_color(70, 88, 113)
            self.cell(0, 6, f"内部验收资料  •  {self.page_no()}", align="R")

    pdf = EvidencePdf()
    pdf.set_margins(17, 15, 17)
    pdf.set_auto_page_break(True, 20)
    pdf.add_font("Body", fname=font)
    pdf.add_font("Body", "B", font)
    pdf.set_title(title)
    pdf.set_author(BRAND)
    pdf.add_page()
    for kind, content in blocks(source):
        if kind == "page":
            pdf.add_page()
            continue
        if kind == "table":
            pdf.set_font("Body", size=9)
            with pdf.table(
                borders_layout="HORIZONTAL_LINES",
                line_height=4.7,
                padding=1.2,
                text_align="LEFT",
            ) as table:
                for cells in content:
                    row = table.row()
                    for cell in cells:
                        row.cell(cell)
            pdf.ln(3)
            continue
        pdf.set_font(
            "Body",
            "B" if kind != "text" else "",
            size={"title": 20, "heading": 13, "text": 10.5}[kind],
        )
        pdf.set_text_color(*(31, 66, 112) if kind != "text" else (27, 40, 58))
        pdf.multi_cell(
            0, 6.4 if kind == "title" else 5.3, content, new_x="LMARGIN", new_y="NEXT"
        )
        pdf.ln(2.5)
    return bytes(pdf.output())


def render_word(title, source):
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    document = Document()
    document.core_properties.title = title
    document.core_properties.author = BRAND
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.05)
    section.header.paragraphs[0].text = BRAND
    section.footer.paragraphs[
        0
    ].text = "内部演示资料  ·  档案与审批以隔离验收站记录为准"
    for name in ("Normal", "Title", "Heading 1"):
        style = document.styles[name]
        style.font.name = "Microsoft YaHei"
        style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt({"Normal": 10.5, "Title": 22, "Heading 1": 14}[name])
        style.font.color.rgb = (
            RGBColor(31, 66, 112) if name != "Normal" else RGBColor(27, 40, 58)
        )
    for kind, content in blocks(source):
        if kind == "title":
            document.add_heading(content, 0)
        elif kind == "heading":
            document.add_heading(content, 1)
        elif kind == "table":
            table = document.add_table(rows=0, cols=len(content[0]))
            table.style = "Light Shading Accent 1"
            for row in content:
                cells = table.add_row().cells
                for cell, value in zip(cells, row, strict=True):
                    cell.text = value
        elif kind == "page":
            document.add_page_break()
        else:
            document.add_paragraph(content)
    output = BytesIO()
    document.save(output)
    return output.getvalue()
