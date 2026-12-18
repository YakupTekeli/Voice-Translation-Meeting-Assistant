"""Word document of a completed meeting.

Turns the completed meeting of services/session_store.py (with the summary and
decisions of services/summarization.py) into a .docx with, in this order: the
meeting date, Meeting Summary, Decisions and Bilingual Transcript.

The document is built in memory with python-docx (MIT license, free). Nothing
leaves the computer and Microsoft Word is not needed to create it.

    python -m services.word_export examples/meeting-with-summary.json examples/sample-meeting.docx
"""
from __future__ import annotations

import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

NO_SUMMARY = "The summary was not available when this document was created."
NO_DECISIONS_AVAILABLE = "Decisions were not available when this document was created."
NO_DECISIONS = "No decisions were confirmed in this meeting."
NO_SENTENCES = "No speech was recognized in this meeting."
NO_TRANSLATION = "(translation not available)"

_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")
# Characters that are not allowed in the XML inside a .docx file.
_INVALID_XML = re.compile("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]")
_GREEN = RGBColor(0x19, 0x3E, 0x35)
_WIDTHS = (Cm(1.0), Cm(2.0), Cm(7.0), Cm(7.0))  # number, time, English, Turkish


def _clean(text) -> str:
    return _INVALID_XML.sub("", str(text or "")).strip()


def meeting_date(meeting: dict) -> str:
    """The start of the meeting, for example "13 December 2026, 14:05"."""
    started = datetime.fromisoformat(meeting["meeting_started"])
    return f"{started.day} {_MONTHS[started.month - 1]} {started.year}, {started:%H:%M}"


def file_name(meeting: dict) -> str:
    started = datetime.fromisoformat(meeting["meeting_started"])
    session_id = re.sub(r"[^A-Za-z0-9]", "", str(meeting.get("session_id") or ""))
    return "-".join(filter(None, ["meeting", f"{started:%Y-%m-%d-%H%M}", session_id])) + ".docx"


def _set_language(run, language: str) -> None:
    """Tell Word which spelling dictionary the text needs."""
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), language)
    run._r.get_or_add_rPr().append(lang)


def _set_cell(cell, text: str, language: str = "en-US", bold: bool = False) -> None:
    run = cell.paragraphs[0].add_run(text)
    run.bold = bold
    run.font.size = Pt(10)
    _set_language(run, language)


def _shade(cell, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def _repeat_on_each_page(row) -> None:
    header = OxmlElement("w:tblHeader")
    row._tr.get_or_add_trPr().append(header)


def _add_transcript(document, pairs: list[dict]) -> None:
    table = document.add_table(rows=1, cols=4, style="Table Grid")
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for cell, title in zip(table.rows[0].cells, ("#", "Time", "English", "Turkish")):
        _set_cell(cell, title, bold=True)
        _shade(cell, "E4ECE7")
    _repeat_on_each_page(table.rows[0])
    for pair in pairs:
        cells = table.add_row().cells
        _set_cell(cells[0], str(pair["segment_id"]))
        _set_cell(cells[1], _clean(pair.get("time")))
        _set_cell(cells[2], (_clean(pair.get("speaker")) + ": " if pair.get("speaker") else "") + _clean(pair.get("english_text")))
        turkish = _clean(pair.get("turkish_text"))
        _set_cell(cells[3], ((_clean(pair.get("speaker")) + ": ") if pair.get("speaker") else "") + (turkish or NO_TRANSLATION), "tr-TR" if turkish else "en-US")
    for column, width in zip(table.columns, _WIDTHS):
        column.width = width
        for cell in column.cells:
            cell.width = width


def build_document(meeting: dict) -> bytes:
    """Return the .docx file of a completed meeting (see MeetingSession.completed())."""
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)  # A4
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(2)

    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for name in ("Title", "Heading 1"):
        style = document.styles[name]
        style.font.name = "Calibri"
        style.font.color.rgb = _GREEN
        # The theme fonts of the default template would override the name above.
        fonts = style.element.rPr.rFonts
        for theme in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            fonts.attrib.pop(qn(theme), None)

    date = meeting_date(meeting)
    document.core_properties.title = f"Meeting Minutes - {date}"
    document.core_properties.author = "Meeting Assistant"
    document.core_properties.comments = ""
    document.core_properties.created = datetime.fromisoformat(meeting["meeting_started"])

    document.add_heading("Meeting Minutes", level=0)
    line = document.add_paragraph()
    line.add_run("Meeting date: ").bold = True
    line.add_run(date)

    summary = _clean(meeting.get("summary"))
    document.add_heading("Meeting Summary", level=1)
    document.add_paragraph(summary or NO_SUMMARY)

    document.add_heading("Decisions", level=1)
    decisions = [text for text in map(_clean, meeting.get("decisions") or []) if text]
    if decisions:
        for decision in decisions:
            document.add_paragraph(decision, style="List Number")
    else:
        # An empty list means "nothing was decided" only if a summary was made.
        document.add_paragraph(NO_DECISIONS if summary else NO_DECISIONS_AVAILABLE)

    if meeting.get("actions"):
        document.add_heading("Action Items", level=1)
        for action in meeting["actions"]:
            document.add_paragraph(_clean(action), style="List Bullet")
    document.add_heading("Bilingual Transcript", level=1)
    pairs = meeting.get("bilingual_transcript") or []
    if pairs:
        _add_transcript(document, pairs)
    else:
        document.add_paragraph(NO_SENTENCES)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def main(arguments: list[str]) -> None:
    if len(arguments) != 2:
        raise SystemExit("Usage: python -m services.word_export <meeting.json> <output.docx>")
    meeting = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
    Path(arguments[1]).write_bytes(build_document(meeting))


if __name__ == "__main__":
    main(sys.argv[1:])
