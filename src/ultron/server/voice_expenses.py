"""Read local receipts on request. Never upload images or infer missing totals."""

from __future__ import annotations

import asyncio
import io
import os
import re
import threading
import zipfile
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from ultron.server import voice_backups as folders
from ultron.server import voice_files as files
from ultron.server.ultron_safety import looks_secret

_COMMAND = re.compile(
    r"(?:create|make|build) (?:an? )?expense (?:sheet|workbook)\b", re.I
)
_FOLDER = re.compile(
    _COMMAND.pattern + r" from (?:folder )?(.+?) in (?:my )?documents", re.I
)
_MONEY = re.compile(
    r"(?:grand total|total(?: amount)?|amount paid)\s*:?\s*"
    r"(INR|USD|GBP|EUR|₹|£|€)\s*(\d{1,9}|\d{1,3}(?:,\d{3}){1,2})(?:\.(\d{2}))?",
    re.I,
)
_DATE = re.compile(r"(?:receipt )?date\s*:?\s*(\d{4}-\d\d-\d\d)", re.I)
_VENDOR = re.compile(r"(?:vendor|merchant|store)\s*:\s*(.{1,80})", re.I)


@dataclass
class Receipt:
    name: str
    vendor: str = ""
    day: str = ""
    currency: str = ""
    amount: Decimal | None = None
    status: str = "Review"


def requested(text: str) -> bool:
    return bool(_COMMAND.match(text))


def prepare(text: str) -> str | dict[str, Any]:
    match = _FOLDER.fullmatch(text)
    docs = files._folder("Documents")
    if (
        not match
        or docs is None
        or not folders._leaf(match[1])
        or match[1].casefold() == "kim backups"
    ):
        return "Try create an expense sheet from Receipts in Documents."
    try:
        tree = folders._scan(docs / match[1])
    except (OSError, ValueError):
        return (
            "Choose a visible local receipts folder without links or protected files."
        )
    allowed = {".txt", ".md", ".jpg", ".jpeg", ".png"}
    if len(tree.items) > 30 or any(
        f.path.suffix.lower() not in allowed for f in tree.items
    ):
        return "Choose up to 30 text, Markdown, PNG or JPEG receipts."
    target = docs / (match[1] + " expenses.xlsx")
    parent = files._parent_id(target)
    if not parent or os.path.lexists(target):
        return "The output is unavailable. Nothing overwritten."
    return {
        "confirm": (
            f"Read {len(tree.items)} files in Documents/{match[1]} using local "
            f"text or Windows OCR and create Documents/{target.name}? "
            "Amounts may need review. Say yes or cancel."
        ),
        "action": "local_expenses",
        "args": {"tree": tree, "target": target, "parent": parent},
    }


async def _ocr(payload: bytes) -> list[str]:
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise ValueError
    stream = InMemoryRandomAccessStream()
    try:
        writer = DataWriter(stream)
        try:
            writer.write_bytes(payload)
            await writer.store_async()
            writer.detach_stream()
        finally:
            writer.close()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        if decoder.pixel_width * decoder.pixel_height > 16000000:
            raise ValueError
        bitmap = await decoder.get_software_bitmap_async()
        try:
            result = await engine.recognize_async(bitmap)
            return [line.text for line in result.lines]
        finally:
            bitmap.close()
    finally:
        stream.close()


def _extract(entry: files.File) -> tuple[list[str], bool]:
    if entry.path.suffix.lower() in {".txt", ".md"}:
        return files._read_lines(entry), False
    if entry.version[2] > 8 * 1024**2 or files.inspect_file(entry.path) != entry:
        raise ValueError
    with entry.path.open("rb") as source:
        payload = source.read(8 * 1024**2 + 1)
    if len(payload) != entry.version[2] or files.inspect_file(entry.path) != entry:
        raise ValueError

    async def bounded() -> list[str]:
        return await asyncio.wait_for(_ocr(payload), timeout=10)

    return asyncio.run(bounded()), True


def parse(name: str, lines: list[str], image: bool = False) -> Receipt:
    row = Receipt(name)
    totals = []
    dates = []
    vendors = []
    for line in lines:
        text = line.strip()
        if looks_secret(text):
            return Receipt(name, status="Review privately")
        if match := _MONEY.fullmatch(text):
            currency, amount, cents = match.groups()
            code = {"₹": "INR", "£": "GBP", "€": "EUR"}.get(currency, currency.upper())
            totals.append(
                (code, Decimal(amount.replace(",", "") + "." + (cents or "00")))
            )
        elif match := _DATE.fullmatch(text):
            dates.append(date.fromisoformat(match[1]).isoformat())
        elif match := _VENDOR.fullmatch(text):
            vendors.append(match[1])
    if len(totals) == 1:
        row.currency, row.amount = totals[0]
    if len(dates) == 1:
        row.day = dates[0]
    if len(vendors) == 1:
        row.vendor = vendors[0]
    if image:
        row.status = "Review OCR"
    elif row.vendor and row.day and row.amount is not None:
        row.status = "Parsed"
    return row


def _workbook(rows: list[Receipt]) -> bytes:
    import xlsxwriter

    out = io.BytesIO()
    with xlsxwriter.Workbook(
        out, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}
    ) as book:
        sheet = book.add_worksheet("Expenses")
        head = book.add_format(
            {"bg_color": "#153748", "font_color": "white", "bold": True}
        )
        money = book.add_format({"num_format": "#,##0.00"})
        review = book.add_format({"bg_color": "#FFF1D5", "font_color": "#734100"})
        for col, (title, width) in enumerate(
            zip(
                ["Source", "Merchant", "Date", "Currency", "Total", "Status"],
                [36, 32, 15, 12, 16, 24],
                strict=True,
            )
        ):
            sheet.set_column(col, col, width)
            sheet.write_string(0, col, title, head)
        for n, row in enumerate(rows, 1):
            for col, value in enumerate((row.name, row.vendor, row.day, row.currency)):
                sheet.write_string(n, col, value)
            if row.amount is not None:
                sheet.write_number(n, 4, float(row.amount), money)
            sheet.write_string(
                n, 5, row.status, review if row.status != "Parsed" else None
            )
        sheet.freeze_panes(1, 0)
        sheet.autofilter(0, 0, len(rows), 5)
    out.seek(0)
    with zipfile.ZipFile(out) as archive:
        if archive.testzip() is not None:
            raise ValueError
    return out.getvalue()


def execute(args: dict[str, Any]) -> str:
    tree, target = args["tree"], args["target"]
    stop: threading.Event = args["stop"]
    try:
        if folders._scan(tree.root) != tree:
            return "The receipts changed. Ask again."
        rows = []
        seen = {}
        for entry in tree.items:
            if stop.is_set():
                return "Stopped before export."
            name = str(entry.path.relative_to(tree.root))
            try:
                lines, image = _extract(entry)
                row = parse(name, lines, image)
            except (
                ValueError,
                OSError,
                ImportError,
                AttributeError,
                RuntimeError,
                TypeError,
            ):
                row = Receipt(name, status="Review source")
            if row.vendor and row.day and row.amount is not None:
                key = (row.vendor.casefold(), row.day, row.currency, row.amount)
                if key in seen:
                    row.status = seen[key].status = "Possible duplicate"
                seen[key] = row
            rows.append(row)
        payload = _workbook(rows)
        if (
            stop.is_set()
            or folders._scan(tree.root) != tree
            or files._parent_id(target) != args["parent"]
        ):
            return "Stopped or files changed. Nothing written."
        with target.open("xb") as output:
            output.write(payload)
        if not files.inspect_file(target) or target.read_bytes() != payload:
            return "Could not verify export. Check Documents."
        count = sum(row.status != "Parsed" for row in rows)
        return (
            f"Created Documents/{target.name}. "
            f"{len(rows)} receipts, {count} flagged for review."
        )
    except (OSError, ValueError, ImportError, zipfile.BadZipFile):
        return "Could not finish the export. Check Documents. Nothing overwritten."
