"""Guess whether the singer is singing right now, from what the speakers play.

Singers are mixed in the middle of the stereo picture; many instruments are spread
to the sides. So when the middle of the voice band (250-3500 Hz) drops against the
sides, the singer has probably paused. It's a guess: drums, centered synths and game
sounds can fool it, and near-mono songs give no answer (None), so nothing is held.

The audio is turned into one number per 21 ms in memory; nothing is saved or sent.
Listens only while the setting is on and music is playing.
"""
from __future__ import annotations

import collections
import os
import threading
import time

# Tiny FFTs need no math threads; by default numpy's OpenBLAS reserves ~30 MB per CPU core (~480 MB on 16 cores).
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np  # noqa: E402

RATE = 48000
BLOCK = 1024  # about 21 ms
HISTORY = int(8 * RATE / BLOCK)  # the last 8 s set what "loud" and "quiet" mean for this song


class VoiceGate:
    def __init__(self, enabled=lambda: True):
        self.enabled = enabled
        self.voice: bool | None = None  # True singing, False paused, None can't tell
        self.history: collections.deque = collections.deque(maxlen=HISTORY)
        self.smooth: float | None = None
        freqs = np.fft.rfftfreq(BLOCK, 1 / RATE)
        self.band = (freqs >= 250) & (freqs <= 3500)
        self.window = np.hanning(BLOCK).astype(np.float32)

    def feed(self, block: np.ndarray) -> None:
        """One block of stereo samples, shape (BLOCK, 2)."""
        mid = (block[:, 0] + block[:, 1]) * 0.5
        side = (block[:, 0] - block[:, 1]) * 0.5
        m = float((np.abs(np.fft.rfft(mid * self.window))[self.band] ** 2).sum())
        s = float((np.abs(np.fft.rfft(side * self.window))[self.band] ** 2).sum())
        if m < 1e-6:  # silence: a break in the song, or nothing playing
            self.voice = False if self.history else None
            return
        score = 10 * np.log10(m / (s + 1e-9))  # how much the middle stands out, in dB
        # Rise fast (a word starts), fall a bit slower (one quiet blip is not a pause).
        if self.smooth is None:
            self.smooth = score
        self.smooth += (0.6 if score > self.smooth else 0.2) * (score - self.smooth)
        self.history.append(self.smooth)
        if len(self.history) < HISTORY // 4:
            return
        low, high = np.percentile(self.history, (15, 90))
        if high - low < 2.5:  # the middle never changes much: can't tell
            self.voice = None
            return
        level = (self.smooth - low) / (high - low)
        if self.voice is not True and level > 0.55:
            self.voice = True
        elif self.voice is not False and level < 0.35:
            self.voice = False

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        import soundcard as sc  # already installed; imported here so the self-check needs none

        warned = False
        while True:
            if not self.enabled():
                self.voice = None
                self.history.clear()
                time.sleep(0.5)
                continue
            try:
                speaker = sc.default_speaker()
                mic = sc.get_microphone(id=str(speaker.name), include_loopback=True)
                opened = time.monotonic()
                with mic.recorder(samplerate=RATE, channels=2, blocksize=BLOCK) as rec:
                    while self.enabled():
                        self.feed(rec.record(numframes=BLOCK))
                        # Follow a switch to other speakers or headphones.
                        if time.monotonic() - opened > 10:
                            if sc.default_speaker().id != speaker.id:
                                break
                            opened = time.monotonic()
            except Exception as error:  # device unplugged, driver hiccup: try again shortly
                if not warned:
                    print("voice gate: can't listen to the speakers:", error, flush=True)
                    warned = True
                self.voice = None
                time.sleep(2)


if __name__ == "__main__":
    # Self-check: wide noise (instruments on the sides) plus a centered voice that sings 0.6 s, pauses 0.4 s.
    rng = np.random.default_rng(1)
    gate = VoiceGate()
    t = np.arange(BLOCK) / RATE
    right = total = 0
    for i in range(int(12 * RATE / BLOCK)):
        left, rightch = rng.normal(0, 0.05, BLOCK), rng.normal(0, 0.05, BLOCK)
        singing = (i * BLOCK / RATE) % 1.0 < 0.6
        if singing:
            voice = sum(0.08 * np.sin(2 * np.pi * f * (t + i * BLOCK / RATE)) for f in (330, 660, 990, 1320))
            left, rightch = left + voice, rightch + voice
        gate.feed(np.stack([left, rightch], axis=1).astype(np.float32))
        if i * BLOCK / RATE > 3 and (i * BLOCK / RATE) % 1.0 % 0.6 > 0.12:  # skip warm-up and the edges
            total += 1
            right += gate.voice == singing
    assert total and right / total > 0.85, f"only {right}/{total} right"
    # A near-mono song (no sides at all) gives no answer, so nothing gets held.
    mono = VoiceGate()
    for i in range(HISTORY):
        x = rng.normal(0, 0.05, BLOCK).astype(np.float32)
        mono.feed(np.stack([x, x], axis=1))
    assert mono.voice is None, mono.voice
    print(f"voice gate ok ({right}/{total} blocks right)")
