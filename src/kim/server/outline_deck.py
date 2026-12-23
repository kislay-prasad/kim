"""Create an editable PowerPoint in memory from a local, user-provided outline."""

from __future__ import annotations

import io
import re
from typing import Any

Slide = tuple[str, list[str]]
HELP = (
    "Use one # heading per slide, up to 60 characters, followed by up to four "
    "short lines of 90 characters each. Use 1 to 30 slides."
)


def parse(lines: list[str]) -> list[Slide]:
    slides: list[Slide] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if heading := re.fullmatch(r"#{1,3}\s+(.+)", line):
            title = heading[1].strip()
            if len(title) > 60 or len(slides) >= 30:
                raise ValueError
            slides.append((title, []))
        else:
            body = re.sub(r"^[-*•]\s+", "", line)
            if (
                not slides
                or line.startswith("#")
                or len(body) > 90
                or len(slides[-1][1]) >= 4
            ):
                raise ValueError
            slides[-1][1].append(body)
    if not slides:
        raise ValueError
    return slides


def render(slides: list[Slide]) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.util import Inches, Pt

    deck = Presentation()
    # The stock template includes an unused binary printer configuration.
    for rel in list(deck.part.rels.values()):
        if rel.reltype == RT.PRINTER_SETTINGS:
            deck.part.drop_rel(rel.rId)
    deck.slide_width = Inches(13.333)
    deck.slide_height = Inches(7.5)
    deck.core_properties.title = slides[0][0]
    deck.core_properties.author = "KIM"
    deck.core_properties.last_modified_by = "KIM"
    deck.core_properties.comments = ""

    def label(
        page: Any,
        text: str,
        box: tuple[float, float, float, float],
        size: int,
        color: str,
        bold: bool = False,
    ) -> None:
        frame = page.shapes.add_textbox(*(Inches(n) for n in box)).text_frame
        frame.margin_top = frame.margin_bottom = frame.margin_left = (
            frame.margin_right
        ) = 0
        frame.auto_size = None
        frame.word_wrap = True
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        paragraph = frame.paragraphs[0]
        paragraph.text = text
        paragraph.font.name = "Aptos"
        paragraph.font.size = Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = RGBColor.from_string(color)

    for index, (title, points) in enumerate(slides, 1):
        page = deck.slides.add_slide(deck.slide_layouts[6])
        dark = index == 1 or not points
        ink = "FFFFFF" if dark else "123142"
        accent = "72E3CB" if dark else "006F62"
        fill = page.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string("102E40" if dark else "F6F9F8")
        label(
            page,
            f"{index:02d}  /  {len(slides):02d}",
            (11.55, 0.35, 1.4, 0.4),
            14,
            accent,
            True,
        )
        title_top = 0.7 if points else 2.35
        label(
            page,
            title,
            (0.85, title_top, 11.5, 1.7 if points else 2.8),
            34 if len(title) > 35 else 42,
            ink,
            True,
        )
        for n, body in enumerate(points):
            top = 2.55 + 1.08 * n
            label(page, f"{n + 1:02d}", (0.85, top, 0.7, 0.97), 15, accent, True)
            label(
                page, body, (1.65, top, 10.8, 0.97), 19 if len(body) > 60 else 22, ink
            )
    output = io.BytesIO()
    deck.save(output)
    output.seek(0)
    check = Presentation(output)
    if len(check.slides) != len(slides):
        raise ValueError
    for page, (title, points) in zip(check.slides, slides, strict=True):
        body_text = [shape.text for shape in page.shapes if shape.has_text_frame]
        if body_text[1] != title or body_text[3::2] != points:
            raise ValueError
    return output.getvalue()
