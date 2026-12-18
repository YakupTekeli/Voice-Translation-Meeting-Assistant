import json
from services.speakers import profile, confirm
import os
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from services.session_store import SessionClosedError, SessionStore
from services.summarization import MODEL_NAME as SUMMARY_MODEL
from services.summarization import SummaryError, summarize_meeting
from services.transcription import MODEL_NAME, EnglishTranscriber, transcribe_wav
from services.translation import translate_to_turkish
from services.word_export import CONTENT_TYPE as WORD_CONTENT_TYPE
from services.word_export import build_document, file_name

MAX_SEGMENT_BYTES = 10 * 1024 * 1024  # about 5 minutes of 16 kHz 16-bit audio
SAVE_AUDIO = os.environ.get("SAVE_AUDIO") == "1"
RECORDINGS = Path(__file__).resolve().parent / "recordings"

sessions = SessionStore()  # one session per meeting, see services/session_store.py
asr = {"model": None, "error": None}


def load_model():
    try:
        asr["model"] = EnglishTranscriber()
        print(f"Speech recognition ready ({MODEL_NAME})", flush=True)
    except Exception as exc:  # shown in the browser instead of crashing the server
        asr["error"] = f"{type(exc).__name__}: {exc}"
        print(f"Speech recognition failed to load: {asr['error']}", flush=True)


class MeetingHandler(SimpleHTTPRequestHandler):
    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_word_document(self, session_id):
        session = sessions.get(session_id)
        if session is None:
            self.send_json({"error": "Unknown meeting"}, 404)
            return
        if session.ended is None:
            self.send_json({"error": "End the meeting before downloading its document"}, 409)
            return
        meeting = session.completed()
        try:
            body = build_document(meeting)
        except Exception as exc:
            print(f"Word export failed: {type(exc).__name__}: {exc}", flush=True)
            self.send_json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        self.send_response(200)
        self.send_header("Content-Type", WORD_CONTENT_TYPE)
        self.send_header("Content-Disposition", f'attachment; filename="{file_name(meeting)}"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/status":
            self.send_json({"ready": asr["model"] is not None, "model": MODEL_NAME, "error": asr["error"],
                            "summary_model": SUMMARY_MODEL})
        elif self.path == "/api/transcript":  # live transcript of the current meeting
            session = sessions.get()
            self.send_json(session.to_dict() if session else {"session_id": None, "segments": []})
        elif self.path == "/api/meetings":
            self.send_json({"meetings": sessions.list_meetings()})
        elif self.path.startswith("/api/meetings/") and self.path.endswith("/word"):  # Word document
            self.send_word_document(self.path.split("/")[-2])
        elif self.path.startswith("/api/meetings/"):  # completed transcript of one meeting
            session = sessions.get(self.path.rsplit("/", 1)[-1])
            if session is None:
                self.send_json({"error": "Unknown meeting"}, 404)
            else:
                self.send_json(session.completed())
        else:
            super().do_GET()

    def read_json(self):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 1048576:
            return {}
        try:
            return json.loads(self.rfile.read(size))
        except ValueError:
            return {}

    def do_POST(self):
        if self.path == "/api/meeting/start":
            self.send_json(sessions.start().to_dict())
        elif self.path == "/api/meeting/end":
            # Called after the last sentence has been transcribed and translated.
            session_id = self.read_json().get("session_id")
            try:
                self.send_json(sessions.end(session_id))
            except KeyError:
                self.send_json({"error": "Unknown meeting"}, 404)
        elif self.path == "/api/meeting/summary":
            # Called after /api/meeting/end: summary and confirmed decisions of the meeting.
            payload = self.read_json()
            session = sessions.get(payload.get("session_id")) if payload.get("session_id") else None
            if session is None:
                self.send_json({"error": "Unknown meeting"}, 404)
            elif session.ended is None:
                self.send_json({"error": "End the meeting before creating its summary"}, 409)
            elif session.summary is not None:  # already created: return it again
                self.send_json(session.completed())
            else:
                try:
                    if "names" in payload:
                        try:
                            confirm(session, payload["names"])
                        except ValueError as exc:
                            return self.send_json({"error": str(exc)}, 400)
                        sessions._save(session)
                    transcript = "\n".join(f"[{s.get('speaker','Unknown')}] {s['english_text']}" for s in session.ordered_segments())
                    summary = summarize_meeting(transcript)
                except SummaryError as exc:
                    print(f"Summary failed: {exc}", flush=True)
                    self.send_json({"error": str(exc)}, 503)
                    return
                self.send_json(sessions.set_summary(session.session_id, summary))
        elif self.path == "/api/transcribe":
            session = sessions.get(self.headers.get("X-Session-Id"))
            if session is None:
                self.send_json({"error": "Click Start Meeting first"}, 409)
                return
            if asr["model"] is None:
                self.send_json({"error": asr["error"] or "Speech recognition is still loading"}, 503)
                return
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_SEGMENT_BYTES:
                self.send_json({"error": "Send one WAV segment up to 10 MB"}, 400)
                return
            data = self.rfile.read(size)
            if SAVE_AUDIO:  # keep the received audio to debug recognition problems
                RECORDINGS.mkdir(exist_ok=True)
                (RECORDINGS / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.perf_counter_ns()}.wav").write_bytes(data)
            try:
                segment = transcribe_wav(asr["model"], session, data)
            except SessionClosedError as exc:  # audio that arrived after End Meeting
                self.send_json({"error": str(exc)}, 409)
                return
            except Exception as exc:
                print(f"HATA: {type(exc).__name__}: {exc}", flush=True)
                self.send_json({"error": f"{type(exc).__name__}: {exc}"}, 400)
                return
            try:
                if segment:
                    try:
                        feature = profile(data)
                        with session._lock:
                            if not session.ended:
                                session.features[segment["segment_id"]] = feature
                    except Exception as exc:
                        print(f"Manual speaker review needed: {exc}")
                    translated_text = translate_to_turkish(segment["english_text"])
                    session.set_translation(segment["segment_id"], translated_text)
                    segment["turkish_text"] = translated_text
            except Exception as exc:  # keep the English sentence even if translation fails
                print(f"Translation failed: {type(exc).__name__}: {exc}", flush=True)
                segment["translation_error"] = f"{type(exc).__name__}: {exc}"
            self.send_json({"segment": segment})
        else:
            self.send_json({"error": "Not found"}, 404)


if __name__ == "__main__":
    frontend = Path(__file__).resolve().parent / "frontend"
    handler = partial(MeetingHandler, directory=str(frontend))
    threading.Thread(target=load_model, daemon=True).start()
    with ThreadingHTTPServer(("127.0.0.1", 8000), handler) as server:
        print("Open http://127.0.0.1:8000", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
