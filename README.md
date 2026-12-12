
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
