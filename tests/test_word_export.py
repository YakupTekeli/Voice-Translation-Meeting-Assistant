"""Acceptance test for the Word export (December 14).

python -m unittest tests.test_word_export -v

Runs without a microphone or models: it uses the real meeting saved in
examples/meeting-with-summary.json and reads the generated document back.
"""
import io
import json
import unittest
from pathlib import Path

from docx import Document

from services.session_store import SessionStore
from services.word_export import (NO_DECISIONS, NO_DECISIONS_AVAILABLE, NO_SENTENCES, NO_SUMMARY,
                                  NO_TRANSLATION, build_document, file_name)

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "meeting-with-summary.json"


def read(data):
    """Return the paragraphs, headings and transcript rows of a .docx file."""
    document = Document(io.BytesIO(data))
    paragraphs = [p.text for p in document.paragraphs]
    headings = [p.text for p in document.paragraphs if p.style.name == "Heading 1"]
    rows = [[c.text for c in row.cells] for table in document.tables for row in table.rows]
    return paragraphs, headings, rows


class WordExportTest(unittest.TestCase):
    def setUp(self):
        self.meeting = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_date_and_sections_are_in_order(self):
        paragraphs, headings, _ = read(build_document(self.meeting))
        self.assertEqual(headings, ["Meeting Summary", "Decisions", "Bilingual Transcript"])
        date = paragraphs.index("Meeting date: 12 December 2026, 18:39")
        self.assertLess(date, paragraphs.index("Meeting Summary"))

    def test_summary_decisions_and_every_sentence(self):
        paragraphs, _, rows = read(build_document(self.meeting))
        self.assertIn(self.meeting["summary"], paragraphs)
        for decision in self.meeting["decisions"]:
            self.assertIn(decision, paragraphs)
        pairs = self.meeting["bilingual_transcript"]
        self.assertEqual(len(rows), len(pairs) + 1)  # header row
        for row, pair in zip(rows[1:], pairs):
            self.assertEqual(row, [str(pair["segment_id"]), pair["time"],
                                   pair["english_text"], pair["turkish_text"]])

    def test_turkish_characters_are_kept(self):
        text = "ÇĞİÖŞÜ çğıöşü: Bütçeyi onaylamadık."
        self.meeting["bilingual_transcript"][0]["turkish_text"] = text
        self.assertEqual(read(build_document(self.meeting))[2][1][3], text)

    def test_meeting_without_a_decision(self):
        self.meeting["decisions"] = []
        self.assertIn(NO_DECISIONS, read(build_document(self.meeting))[0])

    def test_missing_summary_is_not_reported_as_no_decisions(self):
        self.meeting.update(summary=None, decisions=[])
        paragraphs, _, rows = read(build_document(self.meeting))
        self.assertIn(NO_SUMMARY, paragraphs)
        self.assertIn(NO_DECISIONS_AVAILABLE, paragraphs)
        self.assertNotIn(NO_DECISIONS, paragraphs)
        self.assertEqual(len(rows), 5)  # the transcript is still complete

    def test_missing_translation_and_control_characters(self):
        self.meeting["bilingual_transcript"][0].update(english_text="Hello\x00 there\x0b.", turkish_text="")
        row = read(build_document(self.meeting))[2][1]
        self.assertEqual(row[2:], ["Hello there.", NO_TRANSLATION])

    def test_meeting_without_speech(self):
        store = SessionStore(save_dir=None)
        session = store.start()
        paragraphs, _, rows = read(build_document(store.end(session.session_id)))
        self.assertIn(NO_SENTENCES, paragraphs)
        self.assertEqual(rows, [])

    def test_file_name(self):
        self.assertEqual(file_name(self.meeting), "meeting-2026-12-12-1839-c4594909ec31.docx")


if __name__ == "__main__":
    unittest.main()
