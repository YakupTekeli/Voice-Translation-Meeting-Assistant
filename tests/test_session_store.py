"""Acceptance test for meeting sessions (December 12).

Runs without a microphone or models: python -m unittest tests.test_session_store
"""
import tempfile
import unittest
from pathlib import Path

from services.session_store import SessionClosedError, SessionStore


class SessionStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = SessionStore(save_dir=Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, pairs):
        session = self.store.start()
        for english, turkish in pairs:
            segment = session.add(english, 2.0)
            session.set_translation(segment["segment_id"], turkish)
        return session, self.store.end(session.session_id)

    def test_two_meetings_in_a_row_do_not_share_sentences(self):
        first, done1 = self.record([("We did not approve the budget.", "Bütçeyi onaylamadık.")])
        second, done2 = self.record([
            ("The meeting starts at three.", "Toplantı saat üçte başlıyor."),
            ("Please send the slides before noon.", "Lütfen slaytları öğleden önce gönderin."),
        ])
        self.assertNotEqual(first.session_id, second.session_id)
        self.assertEqual([s["segment_id"] for s in done2["segments"]], [1, 2])
        self.assertNotIn("budget", done2["full_english_text"])
        self.assertEqual(done1["segment_count"], 1)  # the first meeting is unchanged
        self.assertEqual(len(list(Path(self.tmp.name).glob("*.json"))), 2)

    def test_outputs_for_summary_and_word_export(self):
        _, done = self.record([
            ("We did not approve the budget.", "Bütçeyi onaylamadık."),
            ("The meeting starts at three.", "Toplantı saat üçte başlıyor."),
        ])
        self.assertEqual(done["status"], "ended")
        self.assertEqual(done["full_english_text"],
                         "We did not approve the budget. The meeting starts at three.")
        pair = done["bilingual_transcript"][1]
        self.assertEqual(pair["segment_id"], 2)
        self.assertEqual(pair["turkish_text"], "Toplantı saat üçte başlıyor.")
        self.assertRegex(pair["time"], r"^\d\d:\d\d:\d\d$")

    def test_no_sentence_is_added_after_end_meeting(self):
        session, _ = self.record([("Hello.", "Merhaba.")])
        with self.assertRaises(SessionClosedError):
            session.add("Too late.", 1.0)

    def test_starting_a_new_meeting_ends_the_previous_one(self):
        first = self.store.start()
        self.store.start()
        self.assertEqual(first.status, "ended")


if __name__ == "__main__":
    unittest.main()
