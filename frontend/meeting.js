const reviewPanel = document.querySelector("#review");
const turns = document.querySelector("#turns");
const confirmNames = document.querySelector("#confirm");
const tasks = document.querySelector("#tasks");
const start = document.querySelector("#start");
const end = document.querySelector("#end");
const download = document.querySelector("#download");
const statusLabel = document.querySelector("#status");
const note = document.querySelector("#note");
const english = document.querySelector("#english");
const turkish = document.querySelector("#turkish");
const footer = document.querySelector("footer");
const summaryText = document.querySelector("#summary");
const decisionList = document.querySelector("#decisions");
const noDecisions = document.querySelector("#no-decisions");

// Speech segmentation settings (16 kHz audio, 20 ms frames).
const RATE = 16000;
const FRAME = 320;
const PRE_ROLL_FRAMES = 15;      // keep 0.3 s before speech starts
const START_FRAMES = 3;          // 60 ms above the threshold starts a segment
const END_SILENCE_FRAMES = 35;   // a 0.7 s pause ends a segment
const MAX_SEGMENT_FRAMES = 750;  // cut segments longer than 15 s
const MIN_SPEECH_FRAMES = 10;    // ignore clicks shorter than 0.2 s

// The current meeting. session_id comes from the server at Start Meeting.
// segments: every recognized sentence {segment_id, english_text, turkish_text, offset_s, ...};
// each new one is also announced with a "transcript-segment" event on document.
// completed: set after End Meeting, once the last sentence is processed, with
// full_english_text (for the summary) and bilingual_transcript (for the Word export);
// it is also announced with a "meeting-completed" event on document.
// summary: set when the English summary and confirmed decisions are ready,
// {summary, decisions, summary_model, ...the completed meeting}; also announced
// with a "summary-ready" event on document.
const meeting = { session_id: null, segments: [], completed: null, summary: null };
window.meeting = meeting;

let audio = null;              // {stream, context, source, node} while recording
let pending = Promise.resolve();
let modelReady = false;
let vad;

function resetVad() {
    vad = { carry: new Float32Array(0), resampleAt: 0, frame: [], noise: 0.004,
            preRoll: [], loud: 0, speaking: false, silence: 0, voiced: 0, segment: [] };
}

function showNote(text, isError = false) {
    note.textContent = text;
    note.classList.toggle("error", isError);
}

async function checkModel() {
    try {
        const status = await (await fetch("/api/status")).json();
        footer.textContent = `English speech recognition: Whisper ${status.model} (runs locally)`;
        if (status.error) return showNote(`Speech recognition failed to load: ${status.error}`, true);
        modelReady = status.ready;
    } catch {
        return showNote("Cannot reach the app server. Start it with python app.py.", true);
    }
    if (modelReady) {
        if (statusLabel.textContent === "Ready") showNote("Click Start Meeting once and speak English. Click End Meeting when you finish.");
        start.disabled = !!audio;
    } else {
        showNote("Loading the speech recognition model…");
        start.disabled = true;
        setTimeout(checkModel, 1000);
    }
}

async function startMeeting() {
    start.disabled = true;
    showNote("Waiting for microphone permission…");
    try {
        // Open the page with ?echo=off to also hear audio played by this computer's speakers
        // (for example a video), which echo cancellation would otherwise remove.
        const clean = new URLSearchParams(location.search).get("echo") !== "off";
        const stream = await navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: clean, noiseSuppression: clean, autoGainControl: true },
        });
        const context = new AudioContext();
        await context.audioWorklet.addModule("recorder-worklet.js");
        const source = context.createMediaStreamSource(stream);
        const node = new AudioWorkletNode(context, "recorder");
        node.port.onmessage = (event) => addSamples(event.data, context.sampleRate);
        source.connect(node);
        audio = { stream, context, source, node };
    } catch (error) {
        start.disabled = false;
        const denied = error.name === "NotAllowedError" || error.name === "SecurityError";
        showNote(denied
            ? "Microphone access was denied. Allow the microphone for this page in the browser and click Start Meeting again."
            : `The microphone could not be started: ${error.message}`, true);
        return;
    }

    const session = await (await fetch("/api/meeting/start", { method: "POST" })).json();
    meeting.session_id = session.session_id;
    reviewPanel.hidden = tasks.hidden = true;
    turns.replaceChildren();
    meeting.segments = [];
    meeting.completed = null;
    meeting.summary = null;
    download.disabled = true;
    english.replaceChildren();
    turkish.replaceChildren();
    showSummary(null, "The English summary appears here after End Meeting.");
    resetVad();
    statusLabel.textContent = "Recording";
    end.disabled = false;
    showNote("Listening… Each sentence appears after a short pause.");
}

async function endMeeting() {
    end.disabled = true;
    if (audio) {
        audio.node.port.onmessage = null;
        audio.source.disconnect();
        audio.stream.getTracks().forEach((track) => track.stop());
        await audio.context.close();
        audio = null;
    }
    if (vad.speaking && vad.voiced >= MIN_SPEECH_FRAMES / 2) sendSegment(vad.segment);  // last sentence
    vad.speaking = false;
    showNote("Transcribing the last sentence…");
    await pending;
    // Every sentence is now transcribed and translated: close the session on the server.
    try {
        const response = await fetch("/api/meeting/end", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_id: meeting.session_id }),
        });
        const completed = await response.json();
        if (!response.ok) throw new Error(completed.error);
        meeting.completed = completed;
        document.dispatchEvent(new CustomEvent("meeting-completed", { detail: completed }));
    } catch (error) {
        showNote(`The meeting transcript could not be completed: ${error.message}`, true);
    }
    statusLabel.textContent = "Ended";
    start.disabled = false;
    if (!meeting.completed) return;
    showNote(meeting.completed.segment_count
        ? `Meeting ended with ${meeting.completed.segment_count} sentence(s). The full transcript is ready.`
        : "Meeting ended. No speech was recognized.");
    if (!meeting.completed.segment_count) return createSummary(meeting.session_id);
    showNote("Review speaker suggestions below the transcript, then confirm to generate the minutes.");
    reviewPanel.hidden = false;
    confirmNames.disabled = false;
    for (const s of meeting.completed.segments) {
        const label = document.createElement("label");
        const field = document.createElement("input");
        field.maxLength = 60;
        field.placeholder = "Unknown";
        field.value = s.suggestion || "";
        label.append(field, document.createTextNode(s.segment_id + ". " + s.english_text));
        turns.append(label);
    }
}

confirmNames.onclick = async () => {
    const names = Array.from(turns.querySelectorAll("input"), input => input.value.trim());
    start.disabled = confirmNames.disabled = download.disabled = true;
    reviewPanel.hidden = true;
    showNote("Saving speaker labels…");
    try {
        await createSummary(meeting.session_id, names);
        if (!meeting.summary) reviewPanel.hidden = false;
    } finally {
        start.disabled = confirmNames.disabled = false;
    }
};

function applyNames(names) {
    meeting.segments.forEach((s,i) => {
        s.speaker = names[i] || "Unknown";
        english.children[i].textContent = s.speaker + ": " + s.english_text;
        turkish.children[i].textContent = s.speaker + ": " + s.turkish_text;
    });
}

// Ask the local generative model for the English summary and the confirmed decisions.
async function createSummary(sessionId, names = []) {
    showSummary(null, "Creating the meeting summary and decisions…");
    try {
        const response = await fetch("/api/meeting/summary", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ session_id: sessionId, names }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        if (sessionId !== meeting.session_id) return;  // a new meeting has started meanwhile
        meeting.summary = meeting.completed = result;
        applyNames(names);
        showNote("Review the minutes against the transcript before sharing.");
        tasks.hidden = false;
        const list = tasks.querySelector("ul");
        list.replaceChildren();
        for (const action of result.actions?.length ? result.actions : ["No action items confirmed."]) {
            const li = document.createElement("li");
            li.textContent = action;
            list.append(li);
        }
        showSummary(result);
        document.dispatchEvent(new CustomEvent("summary-ready", { detail: result }));
    } catch (error) {
        if (sessionId === meeting.session_id) showNote("Analysis unavailable. Check labels and retry or download the saved transcript.", true);
        if (sessionId === meeting.session_id) showSummary(null, `The summary could not be created: ${error.message}`, true);
    } finally {
        // The document can be downloaded even without a summary: it keeps the full transcript.
        if (sessionId === meeting.session_id) download.disabled = false;
    }
}

// Download the Word document of the meeting that has just ended.
async function downloadDocument() {
    download.disabled = true;
    const sessionId = meeting.session_id;
    try {
        const response = await fetch(`/api/meetings/${sessionId}/word`);
        if (!response.ok) throw new Error((await response.json()).error);
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await response.blob());
        link.download = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition"))?.[1] ?? "meeting.docx";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 60000);
        showNote(`Word document downloaded: ${link.download}`);
    } catch (error) {
        showNote(`The Word document could not be downloaded: ${error.message}`, true);
    }
    // A new meeting may have started while the file was being created.
    if (sessionId === meeting.session_id && statusLabel.textContent === "Ended") download.disabled = false;
}

function showSummary(result, message = "", isError = false) {
    decisionList.replaceChildren();
    noDecisions.hidden = true;
    summaryText.classList.toggle("waiting", !result && !isError);
    summaryText.classList.toggle("error", isError);
    if (!result) {
        summaryText.textContent = message;
        return;
    }
    summaryText.textContent = result.summary;
    for (const decision of result.decisions) {
        const item = document.createElement("li");
        item.textContent = decision;
        decisionList.append(item);
    }
    noDecisions.hidden = result.decisions.length > 0;
}

// Resample the microphone stream to 16 kHz and feed it frame by frame to the detector.
function addSamples(input, inputRate) {
    const step = inputRate / RATE;
    const samples = new Float32Array(vad.carry.length + input.length);
    samples.set(vad.carry);
    samples.set(input, vad.carry.length);
    let position = vad.resampleAt;
    while (position + 1 < samples.length) {
        const i = Math.floor(position);
        const fraction = position - i;
        vad.frame.push(samples[i] * (1 - fraction) + samples[i + 1] * fraction);
        if (vad.frame.length === FRAME) {
            handleFrame(Float32Array.from(vad.frame));
            vad.frame = [];
        }
        position += step;
    }
    const keep = Math.floor(position);
    vad.carry = samples.slice(keep);
    vad.resampleAt = position - keep;
}

// Energy-based voice activity detection with an adaptive noise floor.
function handleFrame(frame) {
    let sum = 0;
    for (const value of frame) sum += value * value;
    const level = Math.sqrt(sum / frame.length);
    const threshold = Math.max(0.01, vad.noise * 3);
    const loud = level > threshold;

    if (!vad.speaking) {
        vad.noise = vad.noise * 0.95 + Math.min(level, 0.05) * 0.05;
        vad.preRoll.push(frame);
        if (vad.preRoll.length > PRE_ROLL_FRAMES) vad.preRoll.shift();
        vad.loud = loud ? vad.loud + 1 : 0;
        if (vad.loud >= START_FRAMES) {
            vad.speaking = true;
            vad.segment = [...vad.preRoll];
            vad.preRoll = [];
            vad.voiced = vad.loud;
            vad.silence = 0;
        }
        return;
    }

    vad.segment.push(frame);
    if (loud) {
        vad.voiced += 1;
        vad.silence = 0;
    } else {
        vad.silence += 1;
    }
    if (vad.silence >= END_SILENCE_FRAMES || vad.segment.length >= MAX_SEGMENT_FRAMES) {
        if (vad.voiced >= MIN_SPEECH_FRAMES) sendSegment(vad.segment);
        vad.speaking = false;
        vad.loud = 0;
        vad.segment = [];
    }
}

// Segments are transcribed one after another so they keep their speaking order.
function sendSegment(frames) {
    const wav = toWav(frames);
    const sessionId = meeting.session_id;  // the meeting this audio belongs to
    pending = pending.then(async () => {
        try {
            const response = await fetch("/api/transcribe", {
                method: "POST",
                headers: { "Content-Type": "audio/wav", "X-Session-Id": sessionId },
                body: wav,
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error);
            if (result.segment && sessionId === meeting.session_id) addSegment(result.segment);
        } catch (error) {
            showNote(`A segment could not be transcribed: ${error.message}`, true);
        }
    });
}

function addSegment(segment) {
    meeting.segments.push(segment);
    const item = document.createElement("li");
    item.dataset.segmentId = segment.segment_id;
    item.textContent = segment.english_text;
    english.append(item);
    const translatedItem = document.createElement("li");
    translatedItem.dataset.segmentId = segment.segment_id;
    translatedItem.textContent = segment.turkish_text || "";
    turkish.append(translatedItem);
    document.dispatchEvent(new CustomEvent("transcript-segment", { detail: segment }));
}

// 16-bit PCM mono WAV at 16 kHz.
function toWav(frames) {
    const count = frames.length * FRAME;
    const view = new DataView(new ArrayBuffer(44 + count * 2));
    const text = (offset, value) => [...value].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)));
    text(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); text(8, "WAVE");
    text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, RATE, true); view.setUint32(28, RATE * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    text(36, "data"); view.setUint32(40, count * 2, true);
    let offset = 44;
    for (const frame of frames) {
        for (const value of frame) {
            view.setInt16(offset, Math.max(-1, Math.min(1, value)) * 0x7fff, true);
            offset += 2;
        }
    }
    return new Blob([view], { type: "audio/wav" });
}

resetVad();
start.disabled = true;
start.addEventListener("click", startMeeting);
end.addEventListener("click", endMeeting);
download.addEventListener("click", downloadDocument);
checkModel();
