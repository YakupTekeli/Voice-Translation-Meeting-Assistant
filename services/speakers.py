"""Experimental, session-local grouping of single-speaker WAV turns."""
import io
import wave
import numpy as np


def profile(data):
    # Retain a small spectral fingerprint, not the recording.
    with wave.open(io.BytesIO(data), 'rb') as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
            return None
        x = np.frombuffer(w.readframes(240000), '<i2').astype(float)
    if len(x) < 8000:
        return None
    frames = np.lib.stride_tricks.sliding_window_view(x, 640)[::320]
    rms = np.sqrt(np.mean(frames**2, axis=1))
    frames = frames[rms > max(30, rms.max() * .12)]
    if len(frames) < 20:
        return None
    spec = abs(np.fft.rfft(frames * np.hanning(640), n=1024))**2
    edges = np.round(np.geomspace(5, 400, 25)).astype(int)
    bands = np.stack([spec[:, a:b].mean(1) for a,b in zip(edges,edges[1:])], axis=1)
    log = np.log(bands + 1)
    return np.median(log - log.mean(1, keepdims=True), axis=0)


def suggest(rows, features):
    centers = []
    for row in rows:
        vector = features.get(row['segment_id'])
        if vector is None:
            row['suggestion'] = ''
            continue
        distances = [np.mean((center-vector)**2)**.5 for center, _ in centers]
        if not distances or min(distances) > 1.15:
            index = len(centers)
            centers.append((vector, 1))
        else:
            index = int(np.argmin(distances))
            old, n = centers[index]
            centers[index] = ((old*n + vector)/(n+1), n+1)
        row['suggestion'] = f'Speaker {index+1}'
    features.clear()


def confirm(session, names):
    with session._lock:
        if not session.ended or session.summary is not None:
            raise ValueError('An ended meeting awaiting analysis is required.')
        if not isinstance(names, list) or len(names) != len(session.segments):
            raise ValueError('Review each transcript row.')
        if any(not isinstance(s, str) or len(s)>60 or not s.isprintable() for s in names):
            raise ValueError('Use a single line of up to 60 characters per speaker.')
        for row, name in zip(session.segments, names):
            row['speaker'] = name.strip() or 'Unknown'
