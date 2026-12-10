# Voice Translation Meeting Assistant

A SENG 481 Generative AI course project. The team is building a web app for a single computer that transcribes spoken English during meetings and displays the Turkish translation. The planned Word export will include an English summary, confirmed decisions, and the full bilingual transcript.

## First milestone

Build the meeting interface with Start Meeting and End Meeting controls, a meeting status indicator, and separate areas for the English transcript and Turkish translation. The first version will use sample text. See the local setup instructions below.

## Team workflow

Start from the latest `main` and develop each milestone on its own branch. In the pull request, describe the change, record the acceptance test results, and leave handoff notes for the next contributor.
## Run locally

Install Git and Python 3.10–3.12 (64-bit). Python 3.13 and later may not have wheels for the speech recognition packages yet.

```sh
git clone https://github.com/YakupTekeli/Voice-Translation-Meeting-Assistant.git
cd Voice-Translation-Meeting-Assistant
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:8000 in Edge or Chrome and allow the microphone when the browser asks. On Windows, use `py -3.12 -m venv .venv` if several Python versions are installed. Press Ctrl+C in the terminal to stop the server.

## Speech recognition model

English speech is transcribed locally with [Whisper](https://github.com/openai/whisper) `base.en` through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT license, free, no API key, runs on the CPU). The first start downloads the model from Hugging Face (about 145 MB, into `~/.cache/huggingface`); after that it works offline. The page enables Start Meeting when the model is loaded.

To trade speed for accuracy, set `WHISPER_MODEL` before starting the app, for example `set WHISPER_MODEL=small.en` (Windows) or `WHISPER_MODEL=tiny.en python app.py` (macOS/Linux).

## Check the interface

Click Start Meeting once and allow the microphone. Speak English; each sentence appears in the English Transcript after a short pause, numbered in speaking order. Click End Meeting right after the last sentence: the status changes to Ended after the last sentence is transcribed.

## Troubleshooting

- **Audio played by this computer is not transcribed** (for example a video or a text-to-speech test): echo cancellation removes the computer's own sound from the microphone. Open http://127.0.0.1:8000/?echo=off to turn echo cancellation and noise suppression off.
- **Wrong or invented sentences:** set `SAVE_AUDIO=1` before `python app.py` to save every received segment to `recordings/` (ignored by Git) and listen to what the model heard.

## For the translation step

Every recognized segment has `segment_id` (1, 2, 3, … in speaking order) and `english_text`.

- In the browser, listen for the `transcript-segment` event: `document.addEventListener("transcript-segment", (e) => e.detail.english_text)`. All segments of the meeting are also in `window.meeting.segments`.
- On the server, `services/transcription.py` returns the same fields, and `GET /api/transcript` returns all segments of the current meeting. `examples/transcript-en.json` is a real recorded example.
