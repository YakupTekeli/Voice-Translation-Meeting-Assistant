import io
import json
import unittest
import wave

import numpy as np
from docx import Document
from services.speakers import confirm, profile
from services.session_store import SessionStore
from services.summarization import summarize_meeting
from services.word_export import build_document


def tone(freq):
    f = io.BytesIO()
    with wave.open(f, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes((9000*np.sin(np.arange(16000)*freq*np.pi/8000)).astype("<i2").tobytes())
    return profile(f.getvalue())


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.store = SessionStore(None)
        self.s = self.store.start()
        for text in ["We agreed to meet on Friday.", "I will send the report.", "Thank you."]:
            self.s.add(text, 1)
        self.s.set_translation(2, "Raporu göndereceğim.")

    def test_synthetic_grouping(self):
        self.s.features = {1:tone(200), 2:tone(850), 3:tone(200)}
        rows = self.store.end(self.s.session_id)["segments"]
        self.assertEqual([r["suggestion"] for r in rows], ["Speaker 1","Speaker 2","Speaker 1"])
        self.assertFalse(self.s.features)

    def test_silence(self):
        self.assertIsNone(tone(0))

    def test_missing_label(self):
        self.store.end(self.s.session_id)
        confirm(self.s, ["", "Buse", ""])
        self.assertEqual(self.s.bilingual_transcript()[0]["speaker"], "Unknown")

    def test_invalid_edit(self):
        self.store.end(self.s.session_id)
        with self.assertRaises(ValueError):
            confirm(self.s, ["A"])
        self.assertNotIn("speaker", self.s.segments[0])

    def test_export(self):
        self.store.end(self.s.session_id)
        confirm(self.s, ["Ali", "Büşra", "Ali"])
        reply = {"summary":"Report", "decisions":["Team agreed on Friday."],
                 "actions":["Büşra | Send report | Not specified"]}
        summary = summarize_meeting("mock", lambda _: json.dumps(reply))
        meeting = self.store.set_summary(self.s.session_id, summary)
        doc = Document(io.BytesIO(build_document(meeting)))
        self.assertIn(reply["actions"][0], [p.text for p in doc.paragraphs])
        self.assertIn("Büşra: Raporu", doc.tables[-1].cell(2,3).text)
