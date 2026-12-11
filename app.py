import json
import os
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from services.transcription import MODEL_NAME, EnglishTranscriber, MeetingTranscript, transcribe_wav
from services.translation import translate_to_turkish

MAX_SEGMENT_BYTES = 10 * 1024 * 1024  # about 5 minutes of 16 kHz 16-bit audio
SAVE_AUDIO = os.environ.get("SAVE_AUDIO") == "1"
RECORDINGS = Path(__file__).resolve().parent / "recordings"

transcript = MeetingTranscript()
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

    def do_GET(self):
        if self.path == "/api/status":
            self.send_json({"ready": asr["model"] is not None, "model": MODEL_NAME, "error": asr["error"]})
        elif self.path == "/api/transcript":
            self.send_json(transcript.to_dict())
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == "/api/meeting/start":
            transcript.reset()
            self.send_json(transcript.to_dict())
        elif self.path == "/api/transcribe":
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
                segment = transcribe_wav(asr["model"], transcript, data)
                if segment:
                    translated_text = translate_to_turkish(segment["english_text"])
                    transcript.set_translation(segment["segment_id"], translated_text)
                    segment["turkish_text"] = translated_text
            except Exception as exc:
                print(f"HATA: {type(exc).__name__}: {exc}", flush=True)
                self.send_json({"error": f"{type(exc).__name__}: {exc}"}, 400)
                return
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
