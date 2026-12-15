# Live acceptance tests — issue #13

Record tester, date, commit, OS, microphone, browser, model and processing time here. Use consenting volunteers and fictional names. Run T01 first. Unless specified, start a fresh meeting, speak English, end, check suggested labels before editing, confirm speakers and inspect the result. Record errors before corrections. Mark Pass or Fail only after observing the result.

| ID | Steps | Expected result | Actual result | Pass/Fail |
|---|---|---|---|---|
|01|Install from README. Run docs/demo-script.md and open Word.|Both languages, summary, Friday decision and Thursday task appear.|Pending|—|
|02|Block the microphone and start. Allow and retry.|Clear warning, then recording starts.|Pending|—|
|03|Say “Maybe we could meet on Monday.”|No confirmed decision or assignment.|Pending|—|
|04|Run meetings about apples and cars consecutively.|Second screen and file contain no apples or old names.|Pending|—|
|05|Two speakers alternate A/B/A/B with one-second pauses.|Each voice gets a consistent, distinct suggestion. Record correct turns out of four.|Pending|—|
|06|Repeat A/B/C twice with three people.|Three consistent groups. Record correct turns out of six.|Pending|—|
|07|Two people simultaneously say “red folder” and “blue notebook”.|Check both phrases and distinct labels. Fail if merged or missing.|Pending|—|
|08|Repeat T07 with a third voice saying “green pen”.|Check all three phrases and labels separately. Record losses.|Pending|—|
|09|Override the owner of “I will send the slides on Tuesday” to Ece. Leave another row blank.|Ece owns the Tuesday task. Blank becomes Unknown.|Pending|—|
|10|Say “We agreed on Monday. We changed our decision to Wednesday.”|Only Wednesday remains final.|Pending|—|
|11|Use Büşra and “The meeting starts at three.” Export and reopen.|Name, Turkish characters, time, first and last rows match the screen.|Pending|—|
|12|Run with Ollama stopped. Confirm a nonempty transcript, download, then restore Ollama.|Error and readable transcript without fabricated summary. Retry works.|Pending|—|

For failures record steps, observed text, fix and retest in the PR. Update the report and slide 10 after live tests. Do not commit personal recordings or meeting logs.
