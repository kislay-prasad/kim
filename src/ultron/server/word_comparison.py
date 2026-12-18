"""Read only simple Word body paragraphs, without opening Word or following links."""

from __future__ import annotations

import io
import zipfile
import zlib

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


def paragraphs(data: bytes) -> list[str]:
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
    # Do not silently drop revisions, numbering, tables or embedded material.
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
        )
    }
    if any(node.tag in unsupported for node in root.iter()):
        raise ValueError
    lines = []
    for block in root[0]:
        if block.tag == _W + "sectPr":
            continue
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
        lines.append(line)
    if not any(line.strip() for line in lines):
        raise ValueError
    return lines
