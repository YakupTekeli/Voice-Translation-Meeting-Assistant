// Runs on the browser's audio thread: copies each block of microphone samples
// to meeting.js, which splits the stream into speech segments.
class RecorderProcessor extends AudioWorkletProcessor {
    process(inputs) {
        const channel = inputs[0][0];
        if (channel) this.port.postMessage(channel.slice(0));
        return true;
    }
}

registerProcessor("recorder", RecorderProcessor);
