"""Meeting sessions and the full transcript of each meeting.

Every Start Meeting opens a new session with its own ``session_id``. The
transcription and translation steps add sentence pairs to that session only,
so nothing from an earlier meeting can appear in a later one. Each pair keeps
its ``segment_id`` (1, 2, 3, ... in speaking order) and timing information.

After End Meeting, once the last sentence has been transcribed and translated,
``end()`` closes the session and assembles the two outputs the next steps use:

- ``full_english_text``: the whole English transcript as one text, for the
  summary and decision extraction step;
- ``bilingual_transcript``: the ordered English/Turkish pairs, for the Word
  document.

The summary step (services/summarization.py) then stores the English
``summary`` and confirmed ``decisions`` with the same meeting through
``set_summary()``, so the Word export reads everything from one place.

Completed meetings are also saved as JSON files in ``meetings/`` (ignored by
Git), one file per session.
"""
from __future__ import annotations

import json
import threading
from services.speakers import suggest
import uuid
from datetime import datetime
from pathlib import Path

MEETINGS_DIR = Path(__file__).resolve().parent.parent / "meetings"


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


class SessionClosedError(RuntimeError):
    """A sentence arrived for a meeting that has already ended."""


class MeetingSession:
    """One meeting: its id, status and numbered sentence pairs."""

    def __init__(self, session_id: str) -> None:
        self._lock = threading.Lock()
        self.session_id = session_id
        self.features = {}
        self.started = _now()
        self.ended: datetime | None = None
        self.segments: list[dict] = []
        self.summary: dict | None = None  # {"summary", "decisions", "model", "generated_ms"}

    @property
    def status(self) -> str:
        return "ended" if self.ended else "recording"

    # The transcription step calls add() and the translation step calls
    # set_translation(), the same methods as the earlier MeetingTranscript.
    def add(self, english_text: str, duration_s: float) -> dict:
        with self._lock:
            if self.ended:
                raise SessionClosedError(f"Meeting {self.session_id} has already ended")
            received = _now()
            segment = {
                "segment_id": len(self.segments) + 1,
                "english_text": english_text,
                "turkish_text": "",
                "received_at": received.isoformat(),
                "offset_s": round((received - self.started).total_seconds(), 1),
                "duration_s": round(duration_s, 2),
            }
            self.segments.append(segment)
            return dict(segment)

    def set_translation(self, segment_id: int, turkish_text: str) -> None:
        with self._lock:
            for segment in self.segments:
                if segment["segment_id"] == segment_id:
                    segment["turkish_text"] = turkish_text
                    return
        raise KeyError(f"Segment {segment_id} is not in meeting {self.session_id}")

    def ordered_segments(self) -> list[dict]:
        with self._lock:
            return [dict(s) for s in sorted(self.segments, key=lambda s: s["segment_id"])]

    def full_english_text(self) -> str:
        """The whole English transcript, one sentence after another."""
        return " ".join(s["english_text"].strip() for s in self.ordered_segments())

    def bilingual_transcript(self) -> list[dict]:
        """Ordered English/Turkish pairs with their time, for the Word document."""
        return [
            {
                "segment_id": s["segment_id"],
                **({"speaker": s["speaker"]} if "speaker" in s else {}),
                "time": s["received_at"][11:19],
                "english_text": s["english_text"],
                "turkish_text": s["turkish_text"],
            }
            for s in self.ordered_segments()
        ]

    def to_dict(self) -> dict:
        """The live transcript (same shape as GET /api/transcript before sessions)."""
        return {
            "session_id": self.session_id,
            "status": self.status,
            "meeting_started": self.started.isoformat(),
            "segments": self.ordered_segments(),
        }

    def completed(self) -> dict:
        """Everything the summary and Word export steps need about this meeting."""
        ended = self.ended or _now()
        return {
            **self.to_dict(),
            "meeting_ended": ended.isoformat(),
            "duration_s": round((ended - self.started).total_seconds(), 1),
            "segment_count": len(self.segments),
            "full_english_text": self.full_english_text(),
            "bilingual_transcript": self.bilingual_transcript(),
            # Filled in by the summary step; null and [] until then.
            "summary": self.summary["summary"] if self.summary else None,
            "actions": self.summary.get("actions", []) if self.summary else [],
            "decisions": list(self.summary["decisions"]) if self.summary else [],
            "summary_model": self.summary["model"] if self.summary else None,
            "summary_ms": self.summary["generated_ms"] if self.summary else None,
        }


class SessionStore:
    """All meetings of this app run; at most one is recording at a time."""

    def __init__(self, save_dir: Path | None = MEETINGS_DIR) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, MeetingSession] = {}
        self.current_id: str | None = None
        self.save_dir = save_dir

    def start(self) -> MeetingSession:
        """Open a new meeting. A meeting still recording is ended first."""
        with self._lock:
            previous = self._sessions.get(self.current_id) if self.current_id else None
        if previous and not previous.ended:
            self.end(previous.session_id)
        session = MeetingSession(uuid.uuid4().hex[:12])
        with self._lock:
            self._sessions[session.session_id] = session
            self.current_id = session.session_id
        return session

    def get(self, session_id: str | None = None) -> MeetingSession | None:
        """The meeting with this id, or the current one when no id is given."""
        with self._lock:
            return self._sessions.get(session_id or self.current_id or "")

    def end(self, session_id: str) -> dict:
        """Close the meeting and return its completed transcript."""
        session = self.get(session_id)
        if session is None:
            raise KeyError(f"Unknown meeting {session_id}")
        with session._lock:
            if session.ended is None:
                session.ended = _now()
                suggest(session.segments, session.features)
        return self._save(session)

    def set_summary(self, session_id: str, summary: dict) -> dict:
        """Keep the summary and decisions with an ended meeting and save it again."""
        session = self.get(session_id)
        if session is None:
            raise KeyError(f"Unknown meeting {session_id}")
        if session.ended is None:
            raise ValueError(f"Meeting {session_id} is still recording; end it first")
        with session._lock:
            session.summary = {**summary, "decisions": list(summary["decisions"])}
        return self._save(session)

    def _save(self, session: MeetingSession) -> dict:
        result = session.completed()
        if self.save_dir is not None:
            self.save_dir.mkdir(exist_ok=True)
            path = self.save_dir / f"{result['meeting_started'][:10]}-{session.session_id}.json"
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    def list_meetings(self) -> list[dict]:
        with self._lock:
            sessions = list(self._sessions.values())
        return [
            {"session_id": s.session_id, "status": s.status,
             "meeting_started": s.started.isoformat(), "segment_count": len(s.segments)}
            for s in sessions
        ]
