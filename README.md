# Voice Translation Meeting Assistant

A SENG 481 Generative AI course project. The team is building a web app for a single computer that transcribes spoken English during meetings and displays the Turkish translation. The planned Word export will include an English summary, confirmed decisions, and the full bilingual transcript.

## First milestone

Build the meeting interface with Start Meeting and End Meeting controls, a meeting status indicator, and separate areas for the English transcript and Turkish translation. The first version will use sample text. See the local setup instructions below.

## Team workflow

Start from the latest `main` and develop each milestone on its own branch. In the pull request, describe the change, record the acceptance test results, and leave handoff notes for the next contributor.
## Run locally

Install Git and Python 3.8 or later. This milestone uses the Python standard library and requires no additional packages.

```sh
git clone https://github.com/YakupTekeli/Voice-Translation-Meeting-Assistant.git
cd Voice-Translation-Meeting-Assistant
python app.py
```

Open http://127.0.0.1:8000 in a browser. On Windows, use `py app.py` if the Python launcher is installed instead. Press Ctrl+C in the terminal to stop the server.

## Check the interface

Click Start Meeting to move from Ready to Recording and display the sample sentence in both languages. Click End Meeting to move to Ended. The text stays visible for review.

For microphone integration, connect audio capture and cleanup to `startMeeting` and `endMeeting` in `frontend/meeting.js`. Replace the sample text assignment with incoming transcript segments.
