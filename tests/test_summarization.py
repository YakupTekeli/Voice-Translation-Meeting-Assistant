"""Acceptance test for the meeting summary and decisions (December 13).

python -m unittest tests.test_summarization -v

The first tests need no model. The last two run the real model through Ollama
and are skipped when Ollama is not running.
"""
import json
import tempfile
import unittest
import urllib.request
from pathlib import Path

from services.session_store import SessionStore
from services.summarization import (check_owners, NO_SPEECH_SUMMARY, OLLAMA_URL, SummaryError, parse_reply,
                                    summarize_meeting)


def fake_model(reply):
    """A stand-in for the model that always returns ``reply``."""
    def chat(messages):
        chat.messages = messages
        return json.dumps(reply) if isinstance(reply, dict) else reply
    return chat


class SummaryParsingTest(unittest.TestCase):
    def test_summary_and_decisions_are_cleaned(self):
        result = summarize_meeting("We agreed to meet on Wednesday.", chat=fake_model({
            "summary": "  The team  chose a day. ",
            "decisions": ["- The meeting will be on Wednesday.", "the meeting will be on wednesday.", ""],
        }))
        self.assertEqual(result["summary"], "The team chose a day.")
        self.assertEqual(result["decisions"], ["The meeting will be on Wednesday."])

    def test_transcript_is_sent_to_the_model(self):
        chat = fake_model({"summary": "A short meeting.", "decisions": []})
        summarize_meeting("We could meet on Monday.", chat=chat)
        self.assertIn("We could meet on Monday.", chat.messages[-1]["content"])

    def test_meeting_without_speech_does_not_call_the_model(self):
        def chat(messages):
            raise AssertionError("the model must not be called")
        result = summarize_meeting("  ", chat=chat)
        self.assertEqual(result["summary"], NO_SPEECH_SUMMARY)
        self.assertEqual(result["decisions"], [])

    def test_unusable_model_output_is_an_error(self):
        for reply in ("not json", "[]", json.dumps({"summary": "", "decisions": []})):
            with self.assertRaises(SummaryError):
                parse_reply(reply)


class SummaryStorageTest(unittest.TestCase):
    def test_summary_is_kept_with_the_completed_meeting(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SessionStore(save_dir=Path(folder))
            session = store.start()
            session.add("We agreed to meet on Wednesday.", 2.0)
            with self.assertRaises(ValueError):  # not before End Meeting
                store.set_summary(session.session_id, {"summary": "x", "decisions": [], "model": "m"})
            store.end(session.session_id)
            done = store.set_summary(session.session_id, {
                "summary": "The team chose Wednesday.", "decisions": ["The meeting will be on Wednesday."],
                "model": "test", "generated_ms": 1})
            self.assertEqual(done["decisions"], ["The meeting will be on Wednesday."])
            saved = json.loads(next(Path(folder).glob("*.json")).read_text(encoding="utf-8"))
            self.assertEqual(saved["summary"], "The team chose Wednesday.")
            self.assertEqual(saved["full_english_text"], "We agreed to meet on Wednesday.")


def ollama_running():
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/version", timeout=2):
            return True
    except OSError:
        return False


@unittest.skipUnless(ollama_running(), "Ollama is not running")
class ActionOwnerTest(unittest.TestCase):
    TRANSCRIPT = ("[Yakup] We agreed that Mehmet will prepare the slides by Friday.\n"
                  "[Ahmet Serdar] Yes, we decided to run the live test on Wednesday.\n"
                  "[Buse] I will send him a report tomorrow.")

    def test_reporting_a_team_decision_does_not_make_the_speaker_its_owner(self):
        self.assertEqual(check_owners(["Ahmet Serdar | Run the live test | Wednesday"], self.TRANSCRIPT),
                         ["Team | Run the live test | Wednesday"])

    def test_first_person_commitments_and_named_owners_are_kept(self):
        actions = ["Buse | Send him a report | tomorrow", "Mehmet | Prepare the slides | Friday"]
        self.assertEqual(check_owners(actions, self.TRANSCRIPT), actions)

    def test_turkish_capital_letters_match_the_speaker(self):
        self.assertEqual(check_owners(["Ali | Check the budget report | Not specified"],
                                      "[ALİ] please check the budget report."),
                         ["Unknown | Check the budget report | Not specified"])

    def test_transcript_without_speakers_is_left_unchanged(self):
        self.assertEqual(check_owners(["Unknown | Meet | Wednesday"], "We agreed to meet on Wednesday."),
                         ["Unknown | Meet | Wednesday"])


class ModelAcceptanceTest(unittest.TestCase):
    def test_only_the_wednesday_decision_is_kept(self):
        result = summarize_meeting("We could meet on Monday. We agreed to meet on Wednesday.")
        self.assertEqual(len(result["decisions"]), 1, result)
        self.assertIn("wednesday", result["decisions"][0].lower())
        self.assertNotIn("monday", result["decisions"][0].lower())

    def test_meeting_without_a_decision(self):
        result = summarize_meeting(
            "Let's look at the user feedback. Several users said the translation panel is hard to read. "
            "Maybe we could use a larger font. Let's talk about it again next week.")
        self.assertTrue(result["summary"])
        self.assertEqual(result["decisions"], [], result)


if __name__ == "__main__":
    unittest.main()
