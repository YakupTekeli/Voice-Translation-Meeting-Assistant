## Review build — issue #13

After End Meeting, review each suggested speaker, type names in the rows and click Confirm Speakers before downloading. Empty labels become Unknown. This replaces the automatic summary step in the earlier milestones below. The summary now receives labeled turns and returns actions as well as decisions. Local NumPy grouping needs no extra model or account. It compares spectral profiles, cannot separate mixed voices and needs validation with people. Use one-second pauses. Speaker features are discarded after grouping. Leave SAVE_AUDIO unset. Local meetings may contain names.

Run python -m unittest discover -v. See tests/test-results.md and docs/demo-script.md.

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

Before the first start, also install the English-to-Turkish package (see *Translation setup*) and the summary model (see *Summary setup*).

Open http://127.0.0.1:8000 in Edge or Chrome and allow the microphone when the browser asks. On Windows, use `py -3.12 -m venv .venv` if several Python versions are installed. Press Ctrl+C in the terminal to stop the server.

## Speech recognition model

English speech is transcribed locally with [Whisper](https://github.com/openai/whisper) `base.en` through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT license, free, no API key, runs on the CPU). The first start downloads the model from Hugging Face (about 145 MB, into `~/.cache/huggingface`); after that it works offline. The page enables Start Meeting when the model is loaded.

To trade speed for accuracy, set `WHISPER_MODEL` before starting the app, for example `set WHISPER_MODEL=small.en` (Windows) or `WHISPER_MODEL=tiny.en python app.py` (macOS/Linux).

## Check the interface

Click Start Meeting once and allow the microphone. Speak English; each sentence appears in the English Transcript after a short pause, numbered in speaking order. Click End Meeting right after the last sentence: the status changes to Ended after the last sentence is transcribed.

## Troubleshooting

- **Audio played by this computer is not transcribed** (for example a video): echo cancellation removes the computer's own sound from the microphone. Open http://127.0.0.1:8000/?echo=off to turn echo cancellation and noise suppression off.
- **Wrong or invented sentences:** set `SAVE_AUDIO=1` before `python app.py` to save every received segment to `recordings/` (ignored by Git) and listen to what the model heard.

## For the translation step

Every recognized segment has `segment_id` (1, 2, 3, … in speaking order) and `english_text`.

- In the browser, listen for the `transcript-segment` event: `document.addEventListener("transcript-segment", (e) => e.detail.english_text)`. All segments of the meeting are also in `window.meeting.segments`.
- On the server, `services/transcription.py` returns the same fields, and `GET /api/transcript` returns all segments of the current meeting. `examples/transcript-en.json` is a real recorded example.

## English-to-Turkish Translation

Recognized English transcript segments are translated into Turkish locally using [Argos Translate](https://github.com/argosopentech/argos-translate). The translation runs offline after the English-to-Turkish language package has been installed. No API key is required.

Each transcript segment contains:
- `segment_id`: Sequence number shared by the English and Turkish sentences.
- `english_text`: Recognized English sentence.
- `turkish_text`: Turkish translation of the sentence.

### Translation setup

Install the Python dependencies:

```sh
pip install -r requirements.txt
```

Download and install the English-to-Turkish language package once:

```sh
python -c "import argostranslate.package as p; packages=p.get_available_packages(); package=next(x for x in packages if x.from_code=='en' and x.to_code=='tr'); path=package.download(); p.install_from_path(path); print('English-Turkish package installed')"
```

Start the application:

```sh
python app.py
```

The frontend displays each English sentence alongside its Turkish translation.

### Acceptance tests

| English sentence | Expected Turkish translation |
|---|---|
| We did not approve the budget. | Bütçeyi onaylamadık. |
| The meeting starts at three. | Toplantı saat üçte başlıyor. |

The tests verify that negation and time expressions are translated correctly.

## Meeting sessions and the full transcript

Every Start Meeting opens a new session with its own `session_id` (`services/session_store.py`). Sentences are stored only in the session that recorded them, with `segment_id`, `english_text`, `turkish_text`, `received_at` (clock time), `offset_s` (seconds since the meeting started) and `duration_s`, so a new meeting never shows sentences from the previous one. Audio that arrives after End Meeting is rejected.

After End Meeting, once the last sentence has been transcribed and translated, the page calls `POST /api/meeting/end`. The server closes the session, saves it to `meetings/` (ignored by Git) and returns the completed meeting with two outputs:

- `full_english_text`: the whole English transcript as one text, for the summary and decision step.
- `bilingual_transcript`: the ordered English/Turkish pairs with their time, for the Word export.

`examples/completed-meeting.json` shows a real completed meeting.

### For the summary step

- In the browser, listen for the `meeting-completed` event: `document.addEventListener("meeting-completed", (e) => e.detail.full_english_text)`. The same object is in `window.meeting.completed`.
- On the server, `GET /api/meetings/<session_id>` returns the completed meeting and `GET /api/meetings` lists all meetings of this run. In Python, `sessions.get(session_id).full_english_text()` in `app.py`.

### Troubleshooting

- **Turkish translations stay empty and the terminal shows `Translation failed ... sentencepiece.model: No such file or directory`:** the Windows user folder contains a non-ASCII character (for example `ü`), which the translation model cannot open. The English sentence is still stored. Point Argos to the short (8.3) form of the same folder before starting the app, for example `set ARGOS_PACKAGES_DIR=C:\Users\YOURNA~1\LOCAL~1\share\ARGOS-~1\packages`; `dir /x` shows the short names.

### Test

```sh
python -m unittest tests.test_session_store -v
```

The test records two meetings in a row and checks that the second transcript contains none of the first meeting's sentences, and that both outputs are complete and in order.

## Meeting summary and decisions

After End Meeting, once the full transcript is complete, the page calls `POST /api/meeting/summary`. `services/summarization.py` gives the meeting's `full_english_text` to a free generative model, **Qwen3.5 4B** (`qwen3.5:4b`, Apache 2.0), which runs locally through [Ollama](https://ollama.com). The model returns an English summary and the list of confirmed decisions, which appear under **Meeting Summary** and **Decisions**. Suggestions ("we could…"), questions and requests are not decisions, and when the meeting changes its mind only the final decision is kept. No API key is needed and the transcript never leaves the computer.

### Summary setup

1. Install Ollama from https://ollama.com/download (on Windows: `winget install Ollama.Ollama`). It keeps running in the background after installation.
2. Download the model once (about 3.3 GB):

   ```sh
   ollama pull qwen3.5:4b
   ```

3. Start the app with `python app.py`. A summary takes about 10–30 seconds on a laptop CPU.

To use another Ollama model, set `SUMMARY_MODEL` before starting the app, for example `set SUMMARY_MODEL=qwen3.5:9b` (Windows). Set `OLLAMA_HOST` if Ollama runs on another address.

### For the Word export

The summary and decisions are stored with the completed meeting, keyed by its `session_id`, next to `meeting_started` and `bilingual_transcript`:

- In the browser, listen for the `summary-ready` event: `document.addEventListener("summary-ready", (e) => e.detail.decisions)`. The same object is in `window.meeting.summary`.
- On the server, `GET /api/meetings/<session_id>` returns the meeting with `summary` (text), `decisions` (list of sentences, empty when nothing was decided) and `summary_model`. The file in `meetings/` is updated as well.
- `examples/meeting-with-summary.json` is a real meeting with its transcript, summary and decisions.

### Troubleshooting the summary

- **"Cannot reach Ollama"**: start Ollama from the Start menu, then end a new meeting, or call `POST /api/meeting/summary` again with the meeting's `session_id`.
- **"Model qwen3.5:4b is not installed"**: run `ollama pull qwen3.5:4b`.

### Summary test

```sh
python -m unittest tests.test_summarization -v
```

The test checks that only the Wednesday decision is kept when "We could meet on Monday" is followed by "We agreed to meet on Wednesday", and that a meeting without a decision gets a summary and an empty decision list. The two model tests run only when Ollama is running.

## Word document

After End Meeting, click **Download Word Document**. The button is enabled once the summary step has finished. `services/word_export.py` builds a `.docx` with [python-docx](https://github.com/python-openxml/python-docx) (MIT license, free) containing, in this order, the meeting date, **Meeting Summary**, **Decisions** and **Bilingual Transcript** (number, time, English, Turkish). If the summary could not be created, the document says so and still contains the full transcript. `examples/sample-meeting.docx` is the document of the meeting in `examples/meeting-with-summary.json`.

If you installed the app before this step, run `pip install -r requirements.txt` again.

- On the server, `GET /api/meetings/<session_id>/word` returns the document of an ended meeting of the current run.
- To create it from a saved meeting file: `python -m services.word_export examples/meeting-with-summary.json examples/sample-meeting.docx`

### Path to test (microphone to Word)

Start the app, click **Start Meeting**, speak a few English sentences, click **End Meeting**, wait for the summary, click **Download Word Document** and open the file in Word. Check the Turkish characters, the first and last sentence, the summary and the decisions.

### Word export test

```sh
python -m unittest tests.test_word_export -v
```
