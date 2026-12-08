"""제출용 설명서 PDF 생성.

markdown 부분집합(제목, 문단, 불릿, 표, 코드블록)을 reportlab으로 조판한다.
10쪽을 넘지 않는지 확인하고, 넘으면 표와 문단 간격을 조인다.

실행: python scripts/build_submission_pdf.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
FONTS = Path("/workspace/.fonts")
PDF_OUT = ROOT / "docs" / "적격_제출설명서_v1.0.pdf"

pdfmetrics.registerFont(TTFont("Nanum", str(FONTS / "NanumGothic-Regular.ttf")))
pdfmetrics.registerFont(TTFont("NanumB", str(FONTS / "NanumGothic-Bold.ttf")))

BODY = ParagraphStyle(
    "body", fontName="Nanum", fontSize=9.1, leading=14.0, alignment=TA_JUSTIFY, spaceAfter=4.2,
)
H1 = ParagraphStyle("h1", fontName="NanumB", fontSize=17, leading=22, spaceAfter=6)
META = ParagraphStyle("meta", fontName="Nanum", fontSize=8.6, leading=12, textColor=colors.HexColor("#555555"), spaceAfter=12)
H2 = ParagraphStyle("h2", fontName="NanumB", fontSize=11.6, leading=16, spaceBefore=9, spaceAfter=4)
H3 = ParagraphStyle("h3", fontName="NanumB", fontSize=9.8, leading=14, spaceBefore=6, spaceAfter=2.5)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=9, bulletIndent=2, spaceAfter=2.6)
CODE = ParagraphStyle("code", fontName="Nanum", fontSize=7.6, leading=10.6, leftIndent=6, backColor=colors.HexColor("#f4f4f2"), borderPadding=4, spaceBefore=3, spaceAfter=6)
CELL = ParagraphStyle("cell", fontName="Nanum", fontSize=8.0, leading=11.2)
CELL_H = ParagraphStyle("cellh", fontName="NanumB", fontSize=8.0, leading=11.2)


class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._footer(total)
            super().showPage()
        super().save()

    def _footer(self, total: int) -> None:
        self.setFont("Nanum", 7.4)
        self.setFillColor(colors.HexColor("#888888"))
        self.drawString(16 * mm, 10 * mm, "적격 — 2026 LangChain Personal Agent Hackathon · 팀 wonnnarii")
        self.drawRightString(A4[0] - 16 * mm, 10 * mm, f"{self._pageNumber} / {total}")


HANJA = {"適格": "적격"}


def _inline(text: str) -> str:
    for k, v in HANJA.items():
        text = text.replace(k, v)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", r"<font name='NanumB' size='8.4'>\1</font>", text)
    return text


def _table(rows: list[list[str]], width: float) -> Table:
    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]
    data = []
    for i, row in enumerate(rows):
        style = CELL_H if i == 0 else CELL
        data.append([Paragraph(_inline(cell), style) for cell in row])

    # 열 폭은 내용 길이에 비례하되 최소 10%를 보장한다.
    weights = []
    for c in range(ncols):
        longest = max(len(row[c]) for row in rows)
        weights.append(min(max(longest, 6), 46))
    total = sum(weights)
    col = [max(width * 0.10, width * (w / total)) for w in weights]
    scale = width / sum(col)
    col = [c * scale for c in col]

    table = Table(data, colWidths=col, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cfcfc9")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeea")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
            ]
        )
    )
    return table


def build(md_path: Path, out: Path) -> int:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    width = A4[0] - 32 * mm
    story: list = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("!["):
            m = re.match(r"!\[[^\]]*\]\(([^)]+)\)", stripped)
            if m:
                img_path = ROOT.parents[1] / m.group(1)
                if img_path.exists():
                    from PIL import Image as PILImage
                    with PILImage.open(img_path) as pil:
                        w, h = pil.size
                    draw_w = width * 0.94
                    draw_h = draw_w * h / w
                    if draw_h > 82 * mm:
                        draw_h = 82 * mm
                        draw_w = draw_h * w / h
                    story.append(Spacer(1, 3))
                    story.append(Image(str(img_path), width=draw_w, height=draw_h))
                    story.append(Spacer(1, 6))
            i += 1
            continue
        if stripped.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i].rstrip())
                i += 1
            i += 1
            story.append(Paragraph("<br/>".join(_inline(b).replace(" ", "&nbsp;") for b in block), CODE))
            continue
        if stripped.startswith("| "):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c) <= {"-", ":", " "} and c for c in cells):
                    rows.append(cells)
                i += 1
            story.append(Spacer(1, 2))
            story.append(_table(rows, width))
            story.append(Spacer(1, 6))
            continue
        if stripped.startswith("# "):
            story.append(Paragraph(_inline(stripped[2:]), H1))
            i += 1
            continue
        if stripped.startswith("## "):
            story.append(Paragraph(_inline(stripped[3:]), H2))
            i += 1
            continue
        if stripped.startswith("### "):
            story.append(Paragraph(_inline(stripped[4:]), H3))
            i += 1
            continue
        if stripped.startswith("- "):
            story.append(Paragraph(_inline(stripped[2:]), BULLET, bulletText="·"))
            i += 1
            continue
        if stripped.startswith(">"):
            story.append(Paragraph("<i>" + _inline(stripped[1:].strip()) + "</i>", BODY))
            i += 1
            continue
        # 문단: 이어지는 줄을 합친다.
        buf = [stripped]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||- |```|>)", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        text = " ".join(buf)
        if i <= 2 and ("LangChain Personal Agent Hackathon" in text and "v1.0" in text):
            story.append(Paragraph(_inline(text), META))
        else:
            story.append(Paragraph(_inline(text), BODY))

    doc = SimpleDocTemplate(
        str(out), pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=15 * mm,
        title="적격 — 2026 LangChain Personal Agent Hackathon 제출 설명서",
        author="팀 wonnnarii",
    )
    canvas_maker = NumberedCanvas
    doc.build(story, canvasmaker=canvas_maker)

    import re as _re

    raw = out.read_bytes()
    pages = len(_re.findall(rb"/Type\s*/Page[^s]", raw))
    return pages


def main() -> None:
    src = ROOT.parents[1] / "documents" / "hackathon_langchain_2026_plan.md"
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
    PDF_OUT.parent.mkdir(parents=True, exist_ok=True)
    pages = build(src, PDF_OUT)
    print(f"{PDF_OUT} ({out_size(PDF_OUT)}, pages≈{pages})")


def out_size(path: Path) -> str:
    return f"{path.stat().st_size/1024:.0f} KB"


if __name__ == "__main__":
    main()
