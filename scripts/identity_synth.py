#!/usr/bin/env python3
"""Small additive synthesiser and audio measurements for sonic identity files.

Pure Python. Every sound is computed from sine partials; no samples and no models.
"""

from __future__ import annotations

import array
import math
import struct
import sys
import wave
from pathlib import Path

RATE = 48000

# (frequency ratio, level, decay per second). "attack" and "sustain" in seconds / flag.
VOICES = {
    "mallet": {"attack": 0.004, "sustain": False, "partials": [(1, 1.0, 3.2), (3.93, 0.28, 11.0), (9.2, 0.07, 24.0)]},
    "felt_piano": {"attack": 0.008, "sustain": False, "partials": [(1, 1.0, 1.9), (2.001, 0.42, 2.8), (3.004, 0.18, 4.2), (4.01, 0.08, 6.0)]},
    "pluck": {"attack": 0.003, "sustain": False, "partials": [(1, 1.0, 3.0), (2, 0.5, 4.6), (3, 0.3, 6.5), (4, 0.18, 8.5), (5, 0.1, 11.0), (6, 0.06, 14.0)]},
    "bell": {"attack": 0.003, "sustain": False, "partials": [(1, 1.0, 1.6), (2.0, 0.22, 2.4), (2.76, 0.26, 4.5), (5.4, 0.09, 9.0)]},
    "soft_lead": {"attack": 0.035, "sustain": True, "partials": [(1, 1.0, 0.35), (2, 0.2, 0.6), (3, 0.08, 0.9)]},
    "pad": {"attack": 0.6, "sustain": True, "partials": [(1, 1.0, 0.05), (2, 0.3, 0.1), (3, 0.1, 0.2)]},
}


def frequency(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _add_note(left, right, start, length, midi, gain, voice, brightness, pan):
    spec = VOICES[voice]
    attack = spec["attack"]
    release = 0.6 if voice == "pad" else 0.12
    total = len(left)
    begin = int(start * RATE)
    if spec["sustain"]:
        span = length + release
    else:
        span = length + 1.4  # struck sounds ring past the written note
    count = min(total - begin, int(span * RATE))
    if count <= 0:
        return
    attack_n = max(1, int(attack * RATE))
    release_n = min(count, max(1, int(release * RATE)))
    # Two copies detuned by 2 cents, one per side, give width without phase tricks.
    for channel, cents, share in ((left, -2.0, 1.0 - pan), (right, 2.0, 1.0 + pan)):
        base = frequency(midi) * 2 ** (cents / 1200)
        for ratio, level, decay in spec["partials"]:
            freq = base * ratio
            if freq > RATE * 0.45:
                continue
            if ratio > 1.5:
                level *= 0.4 + 1.2 * brightness
            step = 2 * math.pi * freq / RATE
            coeff = 2 * math.cos(step)
            previous, current = -math.sin(step), 0.0
            fall = math.exp(-decay / RATE)
            env = gain * share * level
            for i in range(count):
                value = current * env
                if i < attack_n:
                    value *= 0.5 - 0.5 * math.cos(math.pi * i / attack_n)
                if i >= count - release_n:
                    value *= (count - i - 1) / release_n
                channel[begin + i] += value
                env *= fall
                previous, current = current, coeff * current - previous


def _reverb(signal, combs, wet):
    out = [0.0] * len(signal)
    for delay, feedback in combs:
        line = [0.0] * delay
        low = 0.0
        index = 0
        for i, sample in enumerate(signal):
            echo = line[index]
            low = echo * 0.6 + low * 0.4
            line[index] = sample + low * feedback
            out[i] += echo
            index = (index + 1) % delay
    for delay in (241, 83):
        line = [0.0] * delay
        index = 0
        for i, sample in enumerate(out):
            held = line[index]
            value = held - 0.5 * sample
            line[index] = sample + 0.5 * held
            out[i] = value
            index = (index + 1) % delay
    scale = wet / len(combs)
    return [dry + tail * scale for dry, tail in zip(signal, out)]


REVERB = (((1557, 0.74), (1617, 0.73), (1491, 0.75), (1422, 0.76)),
          ((1580, 0.74), (1640, 0.73), (1514, 0.75), (1445, 0.76)))


def _add_notes(left, right, notes):
    for index, (start, length, midi, velocity, voice, brightness) in enumerate(notes):
        pan = 0.12 if index % 2 else -0.12
        _add_note(left, right, start, length, midi, velocity / 127 * 0.25, voice, brightness, pan)


def _to_pcm(left, right, peak_dbfs, fade_seconds):
    """Soft-limit, set the peak, and optionally fade the end."""
    total = len(left)
    top = max(1e-9, max(map(abs, left)), max(map(abs, right)))
    knee = 0.7

    def limit(value):
        value = value / top
        size = abs(value)
        if size <= knee:
            return value
        over = knee + (1 - knee) * math.tanh((size - knee) / (1 - knee))
        return math.copysign(over, value)

    ceiling = 10 ** (peak_dbfs / 20) / (knee + (1 - knee) * math.tanh(1.0))
    fade = min(total, int(fade_seconds * RATE))
    pcm = array.array("h", bytes(4 * total))
    for i in range(total):
        tail = (total - 1 - i) / fade if i >= total - fade else 1.0
        pcm[2 * i] = int(round(limit(left[i]) * ceiling * tail * 32767))
        pcm[2 * i + 1] = int(round(limit(right[i]) * ceiling * tail * 32767))
    return pcm


def render(notes, seconds, peak_dbfs, path: Path) -> Path:
    """notes: (start_s, length_s, midi, velocity, voice, brightness). Plays once and ends at zero."""
    total = int(round(seconds * RATE))
    left = [0.0] * total
    right = [0.0] * total
    _add_notes(left, right, notes)
    left = _reverb(left, REVERB[0], 0.18)
    right = _reverb(right, REVERB[1], 0.18)
    write_wav(path, _to_pcm(left, right, peak_dbfs, 0.08), RATE)
    return path


def render_loop(notes, drones, seconds, peak_dbfs, path: Path) -> Path:
    """A file that repeats without a seam. drones: (midi, velocity, brightness) held for the whole loop."""
    total = int(round(seconds * RATE))
    spill = 4 * RATE
    channels = [[0.0] * (total + spill), [0.0] * (total + spill)]
    _add_notes(channels[0], channels[1], notes)
    for samples in channels:  # whatever rings past the end belongs at the start
        for i in range(total, len(samples)):
            samples[i % total] += samples[i]
        del samples[total:]
    for index, (midi, velocity, brightness) in enumerate(drones):
        pan = 0.12 if index % 2 else -0.12
        for samples, cents, share in ((channels[0], -2.0, 1.0 - pan), (channels[1], 2.0, 1.0 + pan)):
            for ratio, level, _decay in VOICES["pad"]["partials"]:
                if ratio > 1.5:
                    level *= 0.4 + 1.2 * brightness
                # A whole number of cycles per loop, so the end meets the start exactly.
                cycles = round(frequency(midi) * 2 ** (cents / 1200) * ratio * total / RATE)
                step = 2 * math.pi * cycles / total
                gain = velocity / 127 * 0.25 * share * level
                for i in range(total):
                    samples[i] += gain * math.sin(step * i)
    warm = min(total, 8 * RATE)  # run the reverb in from the loop's own end
    left = _reverb(channels[0][-warm:] + channels[0], REVERB[0], 0.18)[warm:]
    right = _reverb(channels[1][-warm:] + channels[1], REVERB[1], 0.18)[warm:]
    # Start at the quietest sample near the top, so a single play does not begin with a step.
    start = min(range(RATE // 5), key=lambda i: max(abs(left[i]), abs(right[i])))
    left = left[start:] + left[:start]
    right = right[start:] + right[:start]
    write_wav(path, _to_pcm(left, right, peak_dbfs, 0.0), RATE)
    return path


def write_wav(path: Path, pcm: array.array, rate: int, channels: int = 2) -> None:
    data = pcm
    if sys.byteorder == "big":
        data = array.array("h", pcm)
        data.byteswap()
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(data.tobytes())


def read_wav(path: Path) -> tuple[array.array, int]:
    with wave.open(str(path), "rb") as handle:
        if handle.getnchannels() != 2 or handle.getsampwidth() != 2:
            raise ValueError(f"expected 16-bit stereo WAV: {path}")
        pcm = array.array("h", handle.readframes(handle.getnframes()))
        rate = handle.getframerate()
    if sys.byteorder == "big":
        pcm.byteswap()
    return pcm, rate


def _highpass(samples, cutoff, rate):
    """Two Butterworth sections (4th order)."""
    for q in (0.5412, 1.3066):
        w = 2 * math.pi * cutoff / rate
        alpha = math.sin(w) / (2 * q)
        cos = math.cos(w)
        a0 = 1 + alpha
        b0 = (1 + cos) / 2 / a0
        b1 = -(1 + cos) / a0
        a1 = -2 * cos / a0
        a2 = (1 - alpha) / a0
        x1 = x2 = y1 = y2 = 0.0
        out = [0.0] * len(samples)
        for i, x in enumerate(samples):
            y = b0 * x + b1 * x1 + b0 * x2 - a1 * y1 - a2 * y2
            out[i] = y
            x2, x1, y2, y1 = x1, x, y1, y
        samples = out
    return samples


def _db(value: float) -> float:
    return round(20 * math.log10(value), 2) if value > 0 else -120.0


def measure(path: Path) -> dict:
    pcm, rate = read_wav(path)
    if not pcm:
        raise ValueError(f"empty WAV: {path}")
    left = [v / 32768 for v in pcm[0::2]]
    right = [v / 32768 for v in pcm[1::2]]
    mid = [(a + b) / 2 for a, b in zip(left, right)]
    side = [(a - b) / 2 for a, b in zip(left, right)]
    energy = sum(v * v for v in mid)
    high = sum(v * v for v in _highpass(mid, 300.0, rate))
    peak = max(max(map(abs, left)), max(map(abs, right)))
    rms = math.sqrt((sum(v * v for v in left) + sum(v * v for v in right)) / (2 * len(left)))
    # What a listener gets when the file repeats: the jump and the change in level where it joins.
    around = RATE // 100
    seam_step = max(abs(left[0] - left[-1]), abs(right[0] - right[-1]))
    near_step = max(
        max((abs(c[i + 1] - c[i]) for i in [*range(min(around, len(c) - 1)), *range(max(0, len(c) - around), len(c) - 1)]),
            default=0.0)
        for c in (left, right)
    )
    width = min(len(left), rate // 5)
    before = math.sqrt(sum(v * v for v in mid[-width:]) / width)
    after = math.sqrt(sum(v * v for v in mid[:width]) / width)
    return {
        "seam_step": round(seam_step, 5),
        "seam_near_step": round(near_step, 5),
        "seam_level_db": round(_db(after) - _db(before), 2),
        "duration_seconds": round(len(left) / rate, 3),
        "sample_rate_hz": rate,
        "peak_dbfs": _db(peak),
        "rms_dbfs": _db(rms),
        "full_scale_samples": sum(1 for v in pcm if abs(v) >= 32767),
        "first_sample": round(max(abs(left[0]), abs(right[0])), 5),
        "last_sample": round(max(abs(left[-1]), abs(right[-1])), 5),
        "share_of_energy_above_300hz": round(min(1.0, high / energy), 3) if energy else 0.0,
        "side_to_mid_db": _db(math.sqrt(sum(v * v for v in side) / energy)) if energy else -120.0,
    }


def audio_issues(metrics: dict, loop: bool = False) -> list[str]:
    issues = []
    if metrics["rms_dbfs"] < -50:
        issues.append("silent or near silent")
    if metrics["peak_dbfs"] > -1.0 or metrics["full_scale_samples"]:
        issues.append("peak above -1 dBFS or clipped")
    if loop:
        if metrics["seam_step"] > metrics["seam_near_step"] * 1.2 + 0.0001:
            issues.append("jump where the loop joins (click risk)")
        if abs(metrics["seam_level_db"]) > 1.5:
            issues.append("level changes where the loop joins")
    elif metrics["first_sample"] > 0.001 or metrics["last_sample"] > 0.001:
        issues.append("file starts or ends away from zero (click risk)")
    return issues


def _mulaw(value: int) -> int:
    """G.711 mu-law."""
    sign = 0x80 if value < 0 else 0
    value = min(abs(value), 32635) + 132
    exponent = value.bit_length() - 8
    return ~(sign | (exponent << 4) | ((value >> (exponent + 3)) & 0x0F)) & 0xFF


def preview_copy(source: Path, target: Path, factor: int = 2) -> Path:
    """Small mono mu-law copy for embedding in the listening sheet (low-pass, then keep every `factor`th frame)."""
    pcm, rate = read_wav(source)
    cut = 0.92 / factor
    taps = [math.sin(math.pi * cut * n) / (math.pi * n) if n else cut for n in range(-24, 25)]
    taps = [t * (0.54 + 0.46 * math.cos(math.pi * n / 24)) for n, t in zip(range(-24, 25), taps)]
    gain = 2 * sum(taps)
    padded = [0] * 24 + [a + b for a, b in zip(pcm[0::2], pcm[1::2])] + [0] * 24
    data = bytes(
        _mulaw(max(-32767, min(32767, int(round(sum(t * padded[i + k] for k, t in enumerate(taps)) / gain)))))
        for i in range(0, len(pcm) // 2, factor)
    )
    low = rate // factor
    fmt = struct.pack("<HHIIHHH", 7, 1, low, low, 1, 8, 0)
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"fact" + struct.pack("<II", 4, len(data))
    body += b"data" + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)
    target.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    return target
