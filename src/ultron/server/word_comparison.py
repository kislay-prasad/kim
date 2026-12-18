"""Read Word paragraphs and simple tables without opening Word or links."""

from __future__ import annotations

import io
import zipfile
import zlib
from typing import NamedTuple
from xml.etree.ElementTree import Element

from defusedxml import DefusedXmlException, ElementTree

MAX_ARCHIVE = 2 * 1024**2
_MAX_BODY = 512 * 1024
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_BODY = "word/document.xml"


def _body(data: bytes) -> bytes:
    if len(data) > MAX_ARCHIVE:
        raise ValueError
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [name.casefold() for name in archive.namelist()]
        if len(names) > 256 or names.count(_BODY) != 1:
            raise ValueError
        info = archive.getinfo(_BODY)
        if info.file_size > _MAX_BODY or info.compress_type not in (
            zipfile.ZIP_STORED,
            zipfile.ZIP_DEFLATED,
        ):
            raise ValueError
        with archive.open(info) as stream:
            xml = stream.read(_MAX_BODY + 1)
        if len(xml) > _MAX_BODY:
            raise ValueError
        return xml


class Cell(NamedTuple):
    table: int
    row: int
    column: int
    text: str


def _paragraph(block: Element) -> str:
    if block.tag != _W + "p":
        raise ValueError
    pieces = []
    for run in block:
        if run.tag == _W + "pPr":
            continue
        if run.tag != _W + "r":
            raise ValueError
        for part in run:
            if part.tag == _W + "rPr":
                continue
            if part.tag != _W + "t" or len(part):
                raise ValueError
            pieces.append(part.text or "")
    line = "".join(pieces)
    if "\n" in line or "\r" in line:
        raise ValueError
    return line


def _children(node: Element, properties: str) -> list[Element]:
    if len(node) and node[0].tag == _W + properties:
        if any(text.strip() for text in node[0].itertext()):
            raise ValueError
        return node[1:]
    return node[:]


def _cells(table: Element, number: int) -> list[Cell]:
    # Coordinates refer to the logical grid, never inferred visual positions.
    items = _children(table, "tblPr")
    if len(items) < 2 or items[0].tag != _W + "tblGrid":
        raise ValueError
    grid = items[0]
    if not len(grid) or any(c.tag != _W + "gridCol" or len(c) for c in grid):
        raise ValueError
    result = []
    for row, tr in enumerate(items[1:], 1):
        cells = _children(tr, "trPr")
        if tr.tag != _W + "tr" or len(cells) != len(grid):
            raise ValueError
        for column, tc in enumerate(cells, 1):
            content = _children(tc, "tcPr")
            if tc.tag != _W + "tc" or len(content) != 1:
                raise ValueError
            result.append(Cell(number, row, column, _paragraph(content[0])))
    return result


def body_lines(data: bytes) -> list[str | Cell]:
    try:
        root = ElementTree.fromstring(_body(data), forbid_dtd=True)
    except (
        zipfile.BadZipFile,
        RuntimeError,
        LookupError,
        EOFError,
        zlib.error,
        DefusedXmlException,
        ElementTree.ParseError,
    ) as exc:
        raise ValueError from exc
    if root.tag != _W + "document" or len(root) != 1 or root[0].tag != _W + "body":
        raise ValueError
    # Do not silently drop revisions, numbering, merged cells or embedded material.
    unsupported = {
        _W + key
        for key in (
            "ins",
            "del",
            "moveFrom",
            "moveTo",
            "numPr",
            "vanish",
            "webHidden",
            "specVanish",
            "rPrChange",
            "pPrChange",
            "sectPrChange",
            "tblPrChange",
            "tblGridChange",
            "trPrChange",
            "tcPrChange",
            "cellIns",
            "cellDel",
            "cellMerge",
            "gridSpan",
            "gridBefore",
            "gridAfter",
            "hMerge",
            "vMerge",
            "bidiVisual",
            "hidden",
        )
    }
    for node in root.iter():
        if node.tag in unsupported or (node.tail or "").strip():
            raise ValueError
        if node.tag != _W + "t" and (node.text or "").strip():
            raise ValueError
    lines: list[str | Cell] = []
    table = 0
    for block in root[0]:
        if block.tag == _W + "sectPr":
            continue
        if block.tag == _W + "tbl":
            table += 1
            lines.extend(_cells(block, table))
        else:
            lines.append(_paragraph(block))
    if not any(
        (line.text if isinstance(line, Cell) else line).strip() for line in lines
    ):
        raise ValueError
    return lines
