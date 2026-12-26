#!/usr/bin/env python3
"""Sonic identity workflow: brief, compose, distinct, find, rights, pack. Offline, no model calls."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from identity_synth import audio_issues, measure, render, render_loop  # noqa: E402
from scorelib import midi_number, parse_score_text, validate_score, write_midi  # noqa: E402

CONFIG = json.loads((ROOT / "docs" / "sonic-identity.json").read_text(encoding="utf-8"))
VARIANTS = ("A", "B", "C")
CUTS = ("full", "short", "bed")
PLACES = ("podcast", "video_end_card", "social", "app", "stage")
INTERNAL_USES = {"internal_review", "prototype"}
EXTERNAL_USES = set(PLACES) | {"advertising", "distribution"}
AUDIO_SUFFIXES = (".wav", ".mp3", ".flac", ".aiff", ".aif", ".m4a", ".ogg")
BED_DEFAULT, BED_RANGE = 30, (10, 60)
COMPLETE_MEANS = (
    "RECORD_COMPLETE means the tool checks that the record is complete and matches the files, "
    "not that it is true, and a person decides on release."
)
UNDECIDED = (
    "This tool does not decide whether machine-made sound can be owned or registered, or what a generator's terms allow. "
    "No source on either was opened when this workflow was built. docs/MUSIC-REGULATORS.md lists where to read; "
    "ask a qualified person before relying on ownership."
)

MODES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "major_pentatonic": (0, 2, 4, 7, 9),
}
# Scale steps above the tonic. Each template ends on a settled or deliberately open tone.
CONTOURS = {
    "rise": ((0, 1, 4), (0, 2, 4, 7), (0, 1, 2, 4, 7)),
    "arch": ((0, 4, 2), (0, 2, 4, 2, 0), (0, 4, 5, 2)),
    "question": ((0, 2, 1, 4), (2, 0, 1, 4), (4, 2, 3, 6, 4)),
    "leap_step": ((0, 4, 3, 2), (0, 5, 4), (0, 7, 6, 4)),
    "bounce": ((0, 4, 2, 7, 4), (4, 0, 4, 2), (0, 2, 0, 4)),
    "settle": ((4, 2, 0), (7, 4, 2, 0), (5, 4, 1, 2, 0)),
}
# The scale step that makes a mode audible. A signature named after the mode must use it.
COLOUR_STEP = {"lydian": 3, "mixolydian": 6, "dorian": 5}
# Note lengths in sixteenths, repeated as needed; the last note is always held.
RHYTHMS = {
    "even": ((2,), (4,)),
    "broad": ((4,), (6, 2), (4, 4, 2)),
    "dotted": ((3, 1), (6, 2), (3, 1, 4)),
    "syncopated": ((2, 4, 2), (3, 3, 2), (2, 2, 4)),
    "skip": ((1, 1, 2), (2, 1, 1), (3, 1, 2)),
}
TOKEN = {1: "s", 2: "e", 3: "e.", 4: "q", 6: "q.", 8: "h", 12: "h.", 16: "w"}
SHARPS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# Checked in every field.
ALWAYS_REJECTED = [
    (r"(?i:\b(?:clone[ds]?|cloning|deepfake|sound[- ]?alike|impersonat\w+)\b|\bvoice of\b|\bin .{1,30}'s voice\b)",
     "voice imitation", "describe the voice by register, grain and delivery, or ask for no vocals"),
    (r"(?i:\b(?:sounds?\s+like|in the style of|type beat|à la|a la)\b)",
     "comparison to a named source", "replace the comparison with attributes: tempo, instrument, register, rhythm, texture"),
]
# Checked only where a style can be requested; prose about people may say "inspired by" or "like".
STYLE_REJECTED = [
    (r"(?i:\b(?:inspired by|reminiscent of|similar to|vibes? of)\b)"
     r"|\b[Ll]ike\s+(?:the\s+)?[A-Z][\w.&'-]+|\b[A-Z][\w.&']+-(?:style|like|esque)\b|\b[A-Z][\w']+esque\b",
     "comparison to a named source", "replace the name with attributes: tempo, instrument, register, rhythm, texture"),
]
PROSE_FIELDS = {"id", "name", "owner", "who", "audience", "status"}
ALLOWED_CAPITALS = {
    "A", "B", "C", "D", "E", "F", "G", "BPM", "Hz", "I", "Dorian", "Lydian", "Mixolydian", "Ionian", "Aeolian",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_text(path: Path, text: str) -> Path:
    path.write_bytes(text.encode("utf-8"))  # same bytes on every platform
    return path


def write_json(path: Path, value: object) -> Path:
    return write_text(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def load_json(path: Path) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


# ---------- brief ----------

def _strings(value: object, path: str = ""):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(item, f"{path}.{key}" if path else key)


def brief_problems(brief: dict) -> list[str]:
    problems: list[str] = []
    if brief.get("schema_version") != 1:
        problems.append("schema_version must be 1")
    for key in ("id", "name", "status", "owner", "who", "audience"):
        if not isinstance(brief.get(key), str) or not brief[key].strip():
            problems.append(f"missing {key}")
    if brief.get("status") not in (None, "proposal", "adopted"):
        problems.append("status must be proposal or adopted")

    traits = brief.get("traits")
    if not isinstance(traits, list) or len(traits) != 3 or not all(isinstance(t, dict) for t in traits):
        problems.append("traits must be exactly three {trait, avoid} pairs")
    else:
        for item in traits:
            if item.get("trait") not in CONFIG["traits"]:
                problems.append(f"unknown trait {item.get('trait')!r}; known: {', '.join(CONFIG['traits'])}")
            if item.get("avoid") not in CONFIG["avoid"]:
                problems.append(f"unknown avoid {item.get('avoid')!r}; known: {', '.join(CONFIG['avoid'])}")
        names = [item.get("trait") for item in traits]
        if len(set(map(str, names))) != 3:
            problems.append("the three traits must differ")

    heard = brief.get("heard")
    if not isinstance(heard, list) or not heard or any(p not in PLACES for p in heard):
        problems.append(f"heard must list one or more of: {', '.join(PLACES)}")

    limits = brief.get("length_limits")
    bounds = {"full_max_seconds": (2.0, 10.0), "short_max_seconds": (0.8, 1.5)}
    if not isinstance(limits, dict):
        problems.append("missing length_limits")
    else:
        for key, (low, high) in bounds.items():
            value = limits.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                problems.append(f"length_limits.{key} must be between {low} and {high}")
        bed = limits.get("bed_seconds", BED_DEFAULT)
        if isinstance(bed, bool) or not isinstance(bed, (int, float)) or not BED_RANGE[0] <= bed <= BED_RANGE[1]:
            problems.append(f"length_limits.bed_seconds must be between {BED_RANGE[0]} and {BED_RANGE[1]}")

    instruments = brief.get("instruments")
    if not isinstance(instruments, dict):
        problems.append("missing instruments")
    else:
        for key in ("wanted", "ruled_out"):
            names = instruments.get(key)
            if not isinstance(names, list):
                problems.append(f"instruments.{key} must be a list")
            else:
                for name in names:
                    if name not in CONFIG["voices"]:
                        problems.append(f"unknown instrument {name!r}; this synthesiser has: {', '.join(CONFIG['voices'])}")
        if isinstance(instruments.get("wanted"), list) and isinstance(instruments.get("ruled_out"), list):
            both = sorted(set(map(str, instruments["wanted"])) & set(map(str, instruments["ruled_out"])))
            if both:
                problems.append(f"instruments both wanted and ruled out: {', '.join(both)}")
            if set(CONFIG["voices"]) <= set(map(str, instruments["ruled_out"])):
                problems.append("every instrument is ruled out")

    if not isinstance(brief.get("references"), list):
        problems.append("references must be a list of musical attributes (it may be empty)")
    seed = brief.get("seed", 1)
    if isinstance(seed, bool) or not isinstance(seed, int):
        problems.append("seed must be an integer")

    for path, text in _strings(brief):
        if not text.isprintable():
            problems.append(f"{path}: remove line breaks and control characters")
        rules = ALWAYS_REJECTED + ([] if path in PROSE_FIELDS else STYLE_REJECTED)
        for pattern, label, hint in rules:
            found = re.search(pattern, text)
            if found:
                problems.append(f"{path}: {label} ({found.group(0)!r}). Rewrite: {hint}")
                break
        else:
            if path.startswith(("references", "instruments")):
                words = re.findall(r"[A-Za-z][\w'-]*", text)
                names = [w for w in words[1:] if w[0].isupper() and w.rstrip("#") not in ALLOWED_CAPITALS]
                if names:
                    problems.append(
                        f"{path}: looks like a name ({', '.join(names)}). Rewrite as lower-case musical attributes"
                    )
    return problems


def load_brief(path: Path) -> dict:
    brief = load_json(path)
    problems = brief_problems(brief)
    if problems:
        raise ValueError("brief rejected:\n- " + "\n- ".join(problems))
    return brief


# ---------- compose ----------

def constraints(brief: dict) -> dict:
    merged = {
        "tempo_min": 40, "tempo_max": 160, "centre_min": 60, "centre_max": 81, "brightness_max": 1.0,
        "velocity_max": 127, "min_divisions": 1, "end_on_tonic": False,
        "modes_excluded": set(), "voices_excluded": set(brief["instruments"]["ruled_out"]),
    }
    for item in brief["traits"]:
        rule = CONFIG["avoid"][item["avoid"]]
        for key in ("tempo_min", "centre_min", "min_divisions"):
            merged[key] = max(merged[key], rule.get(key, merged[key]))
        for key in ("tempo_max", "centre_max", "brightness_max", "velocity_max"):
            merged[key] = min(merged[key], rule.get(key, merged[key]))
        merged["end_on_tonic"] = merged["end_on_tonic"] or rule.get("end_on_tonic", False)
        merged["modes_excluded"] |= set(rule.get("modes_excluded", ()))
        merged["voices_excluded"] |= set(rule.get("voices_excluded", ()))
    if merged["tempo_min"] > merged["tempo_max"] or merged["centre_min"] > merged["centre_max"]:
        raise ValueError("the words to avoid contradict each other (tempo or register range is empty)")
    return merged


def tempo_range(low: int, high: int, rules: dict) -> tuple[int, int]:
    """A trait's own tempo range inside the limits, or the nearest allowed tempo when it lies outside them."""
    inside = max(low, rules["tempo_min"]), min(high, rules["tempo_max"])
    if inside[0] <= inside[1]:
        return inside
    nearest = rules["tempo_min"] if high < rules["tempo_min"] else rules["tempo_max"]
    return nearest, nearest


def short_head(brief: dict, lengths: list[int], tempo: int) -> int:
    """Length in sixteenths of each of the two notes before the short cut's landing note, cut down to fit the limit."""
    latest = brief["length_limits"]["short_max_seconds"] - 0.25  # the landing note needs room to sound
    for head in range(min(2, lengths[0]), 0, -1):
        if head * 2 * 15 / tempo <= latest:
            return head
    raise ValueError("the tempo is too slow for the short cut")


def pitch_name(midi: int) -> str:
    return f"{SHARPS[midi % 12]}{midi // 12 - 1}"


def _degree(tonic: int, mode: str, step: int) -> int:
    scale = MODES[mode]
    return tonic + 12 * (step // len(scale)) + scale[step % len(scale)]


def variations(template: tuple[int, ...]) -> list[tuple[int, ...]]:
    """The template with any note but the last moved up to one scale step, keeping every up and down."""
    def ups(steps):
        return [b > a for a, b in zip(steps, steps[1:])]

    moved = itertools.product(*[(s - 1, s, s + 1) for s in template[:-1]], (template[-1],))
    return [m for m in moved if ups(m) == ups(template) and all(a != b for a, b in zip(m, m[1:]))]


def draft(brief: dict, variant: int, attempt: int) -> dict:
    """One candidate led by trait number `variant`. Same inputs give the same output."""
    rules = constraints(brief)
    lead = brief["traits"][variant]["trait"]
    spec = CONFIG["traits"][lead]
    rng = random.Random(f"{brief['id']}:{brief.get('seed', 1)}:{variant}:{attempt}")

    mode = spec["mode"] if spec["mode"] not in rules["modes_excluded"] else "major"
    low, high = tempo_range(*spec["tempo"], rules)
    tempo = rng.randrange(int(low), int(high) + 1, 2)
    centre = min(max(spec["centre"], rules["centre_min"]), rules["centre_max"])
    tonic = centre - rng.randrange(0, 6)

    allowed = [v for v in CONFIG["voices"] if v not in rules["voices_excluded"]]
    if not allowed:
        raise ValueError("no instrument is left after the ruled-out list and the words to avoid")
    wanted = [v for v in brief["instruments"]["wanted"] if v in allowed]
    preferred = [v for v in spec["voices"] if v in (wanted or allowed)] or wanted or allowed
    voice = preferred[0] if attempt < 20 else rng.choice(preferred)

    contour = rng.choice(spec["contours"])
    steps = list(rng.choice(variations(rng.choice(CONTOURS[contour]))))
    if rules["end_on_tonic"] and steps[-1] % len(MODES[mode]):
        steps.append(0)
    cell = rng.choice(RHYTHMS[spec["rhythm"]])
    turn = rng.randrange(len(cell))
    cell = cell[turn:] + cell[:turn]
    lengths = [max(rules["min_divisions"], cell[i % len(cell)]) for i in range(len(steps) - 1)] + [8]
    midi = [_degree(tonic, mode, step) for step in steps]
    return {
        "variant": VARIANTS[variant], "lead_trait": lead, "mode": mode, "tonic": pitch_name(tonic),
        "tempo": tempo, "voice": voice, "contour": contour, "rhythm": spec["rhythm"],
        "notes": [pitch_name(m) for m in midi], "lengths": lengths,
        "velocity": min(spec["velocity"], rules["velocity_max"]),
        "brightness": min(spec["brightness"], rules["brightness_max"]),
        "mode_audible": mode not in COLOUR_STEP or any(s % 7 == COLOUR_STEP[mode] for s in steps),
    }


def _edit_distance(a: list, b: list, cost) -> float:
    row = [float(i) for i in range(len(b) + 1)]
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], float(i)
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + cost(x, y))
    return row[-1] / max(len(a), len(b), 1)


def shape(notes: list[int], lengths: list[int]) -> tuple[list[int], list[float]]:
    intervals = [b - a for a, b in zip(notes, notes[1:])]
    unit = min(lengths)
    return intervals, [round(value / unit, 3) for value in lengths]


def distance(first: tuple, second: tuple) -> dict:
    """Transposition- and tempo-independent difference, 0 (same) to 1."""
    intervals = _edit_distance(first[0], second[0], lambda x, y: 0.0 if x == y else 1.0)
    rhythm = _edit_distance(first[1], second[1], lambda x, y: 0.0 if x == y else 1.0)
    weights = CONFIG["distinct"]
    total = weights["interval_weight"] * intervals + weights["rhythm_weight"] * rhythm
    return {"interval": round(intervals, 3), "rhythm": round(rhythm, 3), "total": round(total, 3)}


def candidates(brief: dict) -> list[dict]:
    chosen: list[dict] = []
    for variant in range(3):
        for attempt in range(400):
            item = draft(brief, variant, attempt)
            midi = [midi_number(n) for n in item["notes"]]
            mine = shape(midi, item["lengths"])
            if not item.pop("mode_audible"):
                continue
            enough = all(
                distance(mine, shape([midi_number(n) for n in o["notes"]], o["lengths"]))["total"]
                >= CONFIG["distinct"]["threshold"]
                for o in chosen
            )
            # Prefer three different instruments; give that up only if the brief leaves no room.
            if enough and (attempt >= 200 or item["voice"] not in {o["voice"] for o in chosen}):
                chosen.append(item)
                break
        else:
            raise ValueError("could not compose three distinct signatures; loosen the ruled-out list or change traits")
    return chosen


def _score_text(title: str, item: dict, cut: str, tempo: int, parts: list[tuple[str, list[str]]], total: int) -> str:
    lines = [
        f"@title {title}",
        "@composer composed by code from an identity brief",
        f"@kind sonic-signature-{cut}",
        f"@key {item['tonic'][:-1]} {'minor' if 3 in MODES[item['mode']] else 'major'}",
        f"@time {total}/16",
        f"@tempo {tempo}",
        f"@thesis {item['lead_trait']} lead; {item['mode']} mode from {item['tonic']}; {item['contour']} contour",
        f"@motif {' '.join(item['notes'])}",
        "@form one gesture",
    ]
    for name, tokens in parts:
        lines += ["", f"[{name}]", f"1 P: {' '.join(tokens)}"]
    return "\n".join(lines) + "\n"


def _tokens(notes: list[str], lengths: list[int], velocity: int) -> list[str]:
    return [f"{n}{TOKEN[d]}v{velocity}" for n, d in zip(notes, lengths)]


def cut_scores(brief: dict, item: dict) -> dict[str, str]:
    notes, lengths, velocity = item["notes"], item["lengths"], item["velocity"]
    title = f"{brief['name']} signature {item['variant']}"
    voice = item["voice"]
    texts = {"full": _score_text(title, item, "full", item["tempo"], [(voice, _tokens(notes, lengths, velocity))], sum(lengths))}

    # Short cut: first two notes and the landing note.
    short_notes = [notes[0], notes[1], notes[-1]]
    head = short_head(brief, lengths, item["tempo"])
    texts["short"] = _score_text(
        title, item, "short", item["tempo"], [(voice, _tokens(short_notes, [head, head, 4], velocity))], head * 2 + 4
    )

    texts["bed"] = _bed_score(brief, item, title)
    return texts


def _lengths_to_tokens(prefix: str, total: int, suffix: str = "") -> list[str]:
    tokens = []
    while total:
        step = max(t for t in TOKEN if t <= total)
        tokens.append(f"{prefix}{TOKEN[step]}{suffix}")
        total -= step
    return tokens


def bed_seconds(brief: dict) -> float:
    return brief["length_limits"].get("bed_seconds", BED_DEFAULT)


def _bed_score(brief: dict, item: dict, title: str) -> str:
    """A loop: the figure as statement, opening, lifted ending and closing notes, over one held chord."""
    notes, lengths = item["notes"], item["lengths"]
    total = int(bed_seconds(brief) * item["tempo"] / 15)  # sixteenths
    slow = [max(t for t in TOKEN if t <= d * 2) for d in lengths]
    if sum(slow) + 12 > total:
        slow = list(lengths)
    if sum(slow) + 12 > total:
        raise ValueError("the figure is too long for the bed: use shorter note lengths or a longer bed_seconds")
    lifted = pitch_name(midi_number(notes[-1]) + 12)
    phrases = [
        (notes, slow),
        (notes[:2], [slow[0], slow[-1]]),
        ([*notes[:-1], lifted], slow),
        (notes[-2:], slow[-2:]),
    ]
    count = min(8, total // (sum(slow) + 12))
    slot = total // count
    lead: list[str] = []
    for index in range(count):
        pitches, durations = phrases[index % len(phrases)]
        room = total - slot * index if index == count - 1 else slot
        lead += _lengths_to_tokens("r", 4)
        lead += _tokens(pitches, durations, 48)
        lead += _lengths_to_tokens("r", room - 4 - sum(durations))
    root = midi_number(item["tonic"]) - 12
    while root < 55:  # keep the held chord audible on small speakers
        root += 12
    pad = _lengths_to_tokens(f"[{pitch_name(root)}{pitch_name(root + 7)}]", total, "v34")
    return _score_text(title, item, "bed", item["tempo"], [(item["voice"], lead), ("pad", pad)], total)


def score_notes(path: Path):
    """Read a score file back into timed notes. The score file is the source of truth."""
    score = parse_score_text(path.read_text(encoding="utf-8"))
    issues = validate_score(score)
    if issues:
        raise ValueError(f"{path.name}: " + "; ".join(issues))
    second = 60.0 / score.tempo / 4  # one sixteenth
    result = []
    for part in score.parts:
        clock = 0
        for measure_ in part.measures:
            for event in measure_.voices.get("P", []):
                if not event.rest:
                    for pitch in event.pitches:
                        result.append((part.name, clock * second, event.xml_duration * second, midi_number(pitch),
                                       event.velocity, event.xml_duration))
                clock += event.xml_duration
    return score, result


def render_cut(brief: dict, item: dict, out: Path, cut: str) -> dict:
    """Write the MIDI and WAV for one score file and return the audio measurements."""
    stem = f"{item['variant']}-{cut}"
    score, notes = score_notes(out / f"{stem}.score.txt")
    for part in score.parts:
        part.instrument = "strings" if part.name == "pad" else part.name  # MIDI program follows the voice
    write_midi(score, out / f"{stem}.mid")
    brightness = min(CONFIG["traits"][item["lead_trait"]]["brightness"], constraints(brief)["brightness_max"])
    voiced = [(start, length, midi, velocity, name, brightness)
              for name, start, length, midi, velocity, _d in notes]
    wav = out / f"{stem}.wav"
    if cut == "bed":
        seconds = bed_seconds(brief)
        whole = sum(e.xml_duration for m in score.parts[0].measures for e in m.voices.get("P", []))
        if whole * 15 / score.tempo > seconds + 0.01:
            raise ValueError(f"{stem}: the score is longer than the {seconds} second bed")
        held: dict[int, list] = {}
        for name, _start, _length, midi, velocity, divisions in notes:
            if name == "pad":
                held.setdefault(midi, [0, velocity])[0] += divisions
        drones = [(midi, velocity, brightness) for midi, (length, velocity) in held.items() if length == whole]
        moving = [n for n in voiced if not (n[4] == "pad" and held[n[2]][0] == whole)]
        render_loop(moving, drones, seconds, -14.0, wav)
    else:
        end = max(start + length for start, length, *_ in voiced)
        limits = brief["length_limits"]
        seconds = min(limits["full_max_seconds"], end + 1.6) if cut == "full" else limits["short_max_seconds"]
        if max(start for start, *_ in voiced) > seconds - 0.25:
            raise ValueError(f"{stem}: the notes do not fit the {cut} length limit")
        render(voiced, seconds, -1.5, wav)
    metrics = measure(wav)
    problems = audio_issues(metrics, loop=cut == "bed")
    if problems:
        raise ValueError(f"{stem}.wav: " + "; ".join(problems))
    return metrics


def render_dir(brief: dict, out: Path) -> dict:
    manifest = load_json(out / "signatures.json")
    for item in manifest["signatures"]:
        item["files"] = {}
        item["measured"] = {}
        for cut in CUTS:
            stem = f"{item['variant']}-{cut}"
            score_path = out / f"{stem}.score.txt"
            if cut == "full":  # the score is the source of truth; the manifest follows a hand edit
                score, notes = score_notes(score_path)
                now = {"notes": [pitch_name(n[3]) for n in notes], "lengths": [n[5] for n in notes],
                       "tempo": score.tempo, "voice": notes[0][0]}
                if any(item[key] != value for key, value in now.items()):
                    item.update(now, contour="edited", edited=True)
            item["measured"][cut] = render_cut(brief, item, out, cut)
            item["files"][cut] = {
                kind: {"path": p.name, "sha256": sha256(p)}
                for kind, p in (("score", score_path), ("midi", out / f"{stem}.mid"), ("wav", out / f"{stem}.wav"))
            }
    write_json(out / "signatures.json", manifest)
    return manifest


# ---------- edit one file, derive the rest ----------

NOTE_TOKEN = re.compile(r"(?P<pitch>r|[A-Ga-g][#b]?[0-8])(?P<length>w|h\.?|q\.?|e\.?|s)(?:v(?P<loud>\d{1,3}))?")


def read_full(path: Path, brief: dict) -> dict:
    """Read a hand-edited full score. Every complaint names the file and says what to type instead."""
    def wrong(text: str):
        raise ValueError(f"{path.name}: {text}")

    tempo, voices, tokens = None, [], []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@tempo"):
            tempo = line[len("@tempo"):].strip()
        elif line.startswith("@"):
            continue
        elif line.startswith("[") and line.endswith("]"):
            voices.append(line[1:-1].strip())
        elif re.match(r"\d+\s+P\s*:", line):
            tokens += line.split(":", 1)[1].replace("|", " ").split()
        else:
            wrong(f"cannot read the line '{line}'. Notes go on a line that starts with '1 P:'")
    allowed = [v for v in CONFIG["voices"] if v not in brief["instruments"]["ruled_out"]]
    if len(voices) != 1 or voices[0] not in allowed:
        named = ", ".join(voices) or "nothing"
        wrong(f"the instrument line says {named}. Keep one line such as [{allowed[0]}], using: {', '.join(allowed)}")
    if not (tempo or "").isdigit() or not 40 <= int(tempo) <= 220:
        wrong("the @tempo line needs a whole number from 40 to 220")

    notes, lengths, sounding, loud, clock, starts = [], [], [], None, 0, []
    for token in tokens:
        if token.startswith("["):
            wrong(f"'{token}' is a chord. A signature plays one note at a time")
        found = NOTE_TOKEN.fullmatch(token)
        if not found:
            wrong(f"'{token}' is not a note. Write a letter A to G, then # or b if wanted, an octave number, "
                  "then a length s e q h w (add a dot for half as long again), for example C5q. A rest is rq")
        divisions = {v: k for k, v in TOKEN.items()}[found["length"]]
        sounding.append(token)
        if found["pitch"] != "r":
            midi = midi_number(found["pitch"])
            if not 48 <= midi <= 96:
                wrong(f"'{token}' is too low or too high. Use octaves 3 to 6")
            notes.append(pitch_name(midi))
            lengths.append(divisions)
            starts.append(clock)
            loud = loud or (int(found["loud"]) if found["loud"] else 72)
        clock += divisions
    if not 3 <= len(notes) <= 7:
        wrong(f"a signature has 3 to 7 notes, this one has {len(notes)}")

    second = 15 / int(tempo)
    limits = brief["length_limits"]
    if starts[-1] * second > limits["full_max_seconds"] - 0.25:
        wrong(f"too long: the last note starts at {starts[-1] * second:.1f} seconds and the full cut may last "
              f"{limits['full_max_seconds']}. Use shorter lengths or a higher @tempo")
    try:
        short_head(brief, lengths, int(tempo))
    except ValueError:
        wrong("the @tempo is too slow for the short cut. Raise it")
    return {"notes": notes, "lengths": lengths, "tempo": int(tempo), "voice": voices[0],
            "velocity": max(1, min(127, loud)), "tokens": sounding, "total": clock}


def apply(out: Path) -> dict:
    """Derive the short and bed scores from every edited full score, then render, re-record and pack."""
    brief = load_brief(out / "brief.json")
    manifest = load_json(out / "signatures.json")
    writes: dict[Path, str] = {}
    changed = []
    for item in manifest["signatures"]:
        path = out / f"{item['variant']}-full.score.txt"
        if sha256(path) == item.get("derived_from"):
            continue
        found = read_full(path, brief)
        tokens, total = found.pop("tokens"), found.pop("total")
        item.update(found, tonic=found["notes"][-1], mode="major", contour="edited", edited=True)
        texts = cut_scores(brief, item)
        title = f"{brief['name']} signature {item['variant']}"
        texts["full"] = _score_text(title, item, "full", item["tempo"], [(item["voice"], tokens)], total)
        for cut, text in texts.items():
            writes[out / f"{item['variant']}-{cut}.score.txt"] = text
        item["derived_from"] = hashlib.sha256(texts["full"].encode("utf-8")).hexdigest()
        changed.append(item["variant"])
    if not changed:
        return {"changed": [], "note": "no full score differs from the last time the short and bed cuts were made"}
    for path, text in writes.items():  # nothing is written until every edited file has been read
        write_text(path, text)
    write_json(out / "signatures.json", manifest)
    render_dir(brief, out)
    reset = refresh(out / "ledger.json")["signatures_reset"]
    from identity_sheet import pack

    pack(out)
    checked = distinct(out)
    return {"changed": changed, "signatures_reset": reset, "three_candidates_differ": checked["passed"],
            "listen": str(out / "listening-sheet.html")}


def new_ledger(brief: dict, manifest: dict) -> dict:
    pending = PENDING
    files = [
        {"path": entry["path"], "sha256": entry["sha256"]}
        for item in manifest["signatures"] for cut in CUTS for entry in item["files"][cut].values()
    ]
    return {
        "schema_version": 1,
        "asset": {"id": brief["id"], "title": f"{brief['name']} signature candidates", "kind": "composed_signature",
                  "files": files},
        "creation": {
            "method": "code",
            "statement": "Composed by code (scripts/identity_cli.py) from the identity brief. No audio samples and no model.",
            "tool": "scripts/identity_cli.py", "plan": "not_applicable", "created_date": date.today().isoformat(),
            "evidence": dict(pending),
        },
        "contributors": [{"name": brief["owner"], "role": "brief author and owner", "split": "unknown",
                          "confirmation": dict(pending)}],
        "composition": {"owner": "unknown", "evidence": dict(pending)},
        "master": {"owner": "unknown", "evidence": dict(pending)},
        "voice_consent": {"required": False, "statement": "No voice is used.", "evidence": dict(pending)},
        "samples": {"used": False, "statement": "No samples; every sound is computed from sine partials.",
                    "evidence": dict(pending)},
        "intended_uses": brief["heard"],
        "territory": "unknown",
        "disclosure": {"text": "Composed and synthesised by code from a written brief.", "evidence": dict(pending)},
        "release_approval": dict(pending),
    }


def compose(brief: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    signatures = []
    for item in candidates(brief):
        for cut, text in cut_scores(brief, item).items():
            write_text(out / f"{item['variant']}-{cut}.score.txt", text)
        item["derived_from"] = sha256(out / f"{item['variant']}-full.score.txt")
        signatures.append(item)
    manifest = {
        "schema_version": 1, "brief_id": brief["id"], "name": brief["name"], "status": brief["status"],
        "seed": brief.get("seed", 1), "signatures": signatures,
    }
    write_json(out / "signatures.json", manifest)
    write_json(out / "brief.json", brief)
    manifest = render_dir(brief, out)
    ledger = out / "ledger.json"
    if ledger.exists():
        print(f"kept existing {ledger}; run `refresh` on it; if files changed, its signatures reset", file=sys.stderr)
    else:
        write_json(ledger, new_ledger(brief, manifest))
    return manifest


# ---------- distinct ----------

def distinct(out: Path) -> dict:
    """Recompute from the score files so hand edits are judged, not the old manifest."""
    shapes = {}
    for variant in VARIANTS:
        _score, notes = score_notes(out / f"{variant}-full.score.txt")
        if not 3 <= len(notes) <= 7:
            raise ValueError(f"{variant}: a signature has 3 to 7 notes, found {len(notes)}")
        shapes[variant] = shape([n[3] for n in notes], [n[5] for n in notes])
    threshold = CONFIG["distinct"]["threshold"]
    pairs = []
    for i, first in enumerate(VARIANTS):
        for second in VARIANTS[i + 1:]:
            result = distance(shapes[first], shapes[second])
            pairs.append({"pair": first + second, **result, "distinct": result["total"] >= threshold})
    return {
        "threshold": threshold, "pairs": pairs, "passed": all(p["distinct"] for p in pairs),
        "scope": "The three candidates were compared only with each other. Nothing was compared with existing tunes, "
                 "brand sounds or trademarks.",
    }


# ---------- find ----------

def wanted_profile(brief: dict) -> dict:
    rules = constraints(brief)
    lows, highs, modes = [], [], []
    for item in brief["traits"]:
        spec = CONFIG["traits"][item["trait"]]
        lows.append(spec["tempo"][0])
        highs.append(spec["tempo"][1])
        modes.append("minor" if spec["mode"] == "dorian" else "major")
    low, high = sum(lows) / 3, sum(highs) / 3
    profile = {
        "tempo_bpm": list(tempo_range(round(low), round(high), rules)),
        "key_mode": "major" if modes.count("major") >= 2 or "minor" in rules["modes_excluded"] else "minor",
        "duration_seconds": [10, 60],
        "lufs_integrated": [-24, -10],
        "vocals": False,
        "tags": [item["trait"] for item in brief["traits"]],
    }
    return profile


def _number(value: object) -> float | None:
    if isinstance(value, bool) or value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


WEIGHTS = {"tempo": 3, "key": 1, "duration": 2, "loudness": 1, "vocals": 2, "tags": 2}


def rank(brief: dict, catalog: dict) -> dict:
    want = wanted_profile(brief)
    tracks = catalog.get("tracks")
    if not isinstance(tracks, list):
        raise ValueError("catalog needs a tracks list")
    results = []
    for track in tracks:
        if not isinstance(track, dict) or not track.get("id"):
            raise ValueError("every track needs an id")
        reasons = {}

        def within(name, field, bounds, unit):
            value = _number(track.get(field))
            if value is None:
                reasons[name] = {"state": "unknown", "why": f"{field} is not recorded"}
            else:
                ok = bounds[0] <= value <= bounds[1]
                reasons[name] = {"state": "match" if ok else "miss",
                                 "why": f"{value:g} {unit}; wanted {bounds[0]:g} to {bounds[1]:g}"}

        within("tempo", "tempo_bpm", want["tempo_bpm"], "BPM")
        within("duration", "duration_seconds", want["duration_seconds"], "s")
        within("loudness", "lufs_integrated", want["lufs_integrated"], "LUFS")
        key = str(track.get("key") or "").lower()
        mode = "minor" if "minor" in key else "major" if "major" in key else None
        reasons["key"] = ({"state": "unknown", "why": "key is not recorded"} if mode is None else
                          {"state": "match" if mode == want["key_mode"] else "miss",
                           "why": f"{track['key']}; wanted {want['key_mode']}"})
        vocals = track.get("vocals")
        reasons["vocals"] = ({"state": "unknown", "why": "vocals are not recorded"} if not isinstance(vocals, bool) else
                             {"state": "match" if vocals == want["vocals"] else "miss",
                              "why": f"{'has' if vocals else 'no'} vocals; wanted {'vocals' if want['vocals'] else 'none'}"})
        tags = track.get("tags")
        if not tags:
            reasons["tags"] = {"state": "unknown", "why": "tags are not recorded"}
        else:
            shared = sorted({t.lower() for t in tags} & {t.lower() for t in want["tags"]})
            reasons["tags"] = {"state": "match" if shared else "miss",
                               "why": f"shares {', '.join(shared)}" if shared else f"no shared tag among: {', '.join(tags)}"}
        total = sum(WEIGHTS.values())
        results.append({
            "id": track["id"], "title": track.get("title", track["id"]),
            "score": round(sum(WEIGHTS[k] for k, v in reasons.items() if v["state"] == "match") / total, 3),
            "known_share": round(sum(WEIGHTS[k] for k, v in reasons.items() if v["state"] != "unknown") / total, 3),
            "reasons": reasons, "basis": track.get("basis", "declared"),
        })
    results.sort(key=lambda r: (-r["score"], -r["known_share"], r["id"]))
    return {"wanted": want, "results": results,
            "note": "Score is the weighted share of criteria that match. Unknown fields earn nothing. It is not a listening judgement."}


# ---------- rights ----------

PLACEHOLDERS = {"", "?", "-", "unknown", "pending", "tbd", "todo", "n/a", "na", "none", "not sure", "unsure",
                "undecided", "disputed", "not agreed"}


def _known(value: object) -> bool:
    return isinstance(value, str) and value.strip().lower() not in PLACEHOLDERS


def _day(value: object) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _signed(value: object, signer: object = None) -> str | None:
    """Return why evidence is not acceptable, or None. `signer` is the only person who may have signed."""
    if not isinstance(value, dict):
        return "evidence is missing"
    status = value.get("status")
    if status != "confirmed":
        return f"evidence is {status or 'missing'}"
    missing = [k for k in ("by", "date", "ref") if not _known(value.get(k))]
    if missing:
        return "evidence is unsigned (no " + ", ".join(missing) + ")"
    signed_on = _day(value["date"])
    if signed_on is None:
        return "evidence date is not YYYY-MM-DD"
    if signed_on > date.today() + timedelta(days=1):  # one day of slack for time zones
        return "evidence date is in the future"
    if signer is not None and value["by"].strip().casefold() != str(signer).strip().casefold():
        return f"signed by {value['by']}, not by {signer}"
    return None


def _licence_problems(value: object, uses: set[str]) -> list[str]:
    """A licence needs who granted it, the sentence that allows the use, the uses, an end date and a signature."""
    if not isinstance(value, dict):
        return ["licence is missing"]
    problems = []
    if not _known(value.get("licensor")):
        problems.append("who granted it is unknown")
    if not _known(value.get("clause")):
        problems.append("copy in the sentence of the terms that allows these uses")
    permits = value.get("permits")
    uncovered = sorted(uses - set(permits if isinstance(permits, list) else ()))
    if uncovered:
        problems.append("does not list " + ", ".join(uncovered) + " as permitted")
    ends = _day(value.get("expires"))
    if value.get("expires") != "never" and ends is None:
        problems.append("expiry must be a YYYY-MM-DD date or never")
    elif ends and ends < date.today():
        problems.append(f"expired on {ends.isoformat()}")
    unsigned = _signed(value)
    return problems + ([unsigned] if unsigned else [])


def _percent(value: object) -> float | None:
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", value) if isinstance(value, str) else None
    return float(found.group(1)) if found else None


def rights(ledger: dict, base: Path) -> dict:
    reasons: list[dict] = []

    def hold(code: str, text: str) -> None:
        reasons.append({"code": code, "reason": text})

    def section(name: str) -> dict:
        value = ledger.get(name)
        if not isinstance(value, dict) or not value:
            hold(name, f"{name.replace('_', ' ')} section is missing or empty")
            return {}
        return value

    def check(code: str, label: str, value: object, signer: object = None) -> None:
        problem = _signed(value, signer)
        if problem:
            hold(code, f"{label}: {problem}")

    if ledger.get("schema_version") != 1:
        hold("schema", "schema_version must be 1")
    uses = ledger.get("intended_uses")
    if not isinstance(uses, list) or not uses or any(u not in INTERNAL_USES | EXTERNAL_USES for u in uses):
        hold("intended_uses", "intended uses are missing or not recognised: " + ", ".join(sorted(INTERNAL_USES | EXTERNAL_USES)))
        uses = []
    external = bool(set(uses) & EXTERNAL_USES)

    asset = section("asset")
    files = asset.get("files")
    if asset and (not isinstance(files, list) or not files):
        hold("files", "no files are listed, so nothing is bound to this record")
        files = []
    for entry in files or []:
        name = entry.get("path") if isinstance(entry, dict) else ""
        name = name if isinstance(name, str) else ""
        path = (base / name).resolve()
        if not name or base.resolve() not in path.parents or not path.is_file():
            hold("files", f"file not available to verify: {name or '(no path)'}")
        elif sha256(path) != entry.get("sha256"):
            hold("files", f"file changed since it was recorded: {name}")
    if files and not any(isinstance(e, dict) and str(e.get("path")).lower().endswith(AUDIO_SUFFIXES) for e in files):
        hold("files", "no audio file is listed")

    creation = section("creation")
    if creation:
        method = creation.get("method")
        if method not in ("code", "tool", "human", "licensed"):
            hold("creation", "creation method must be code, tool, human or licensed")
        if method in ("tool", "licensed"):
            label = f"terms of {creation.get('tool')} on plan {creation.get('plan')}" if method == "tool" else "licence"
            for problem in _licence_problems(creation.get("licence"), set(uses) & EXTERNAL_USES):
                hold("licence", f"{label}: {problem}")
        for key, label in (("tool", "tool"), ("plan", "account plan at creation"), ("created_date", "creation date")):
            if not _known(creation.get(key)):
                hold("creation", f"{label} is unknown")
        check("creation", "creation record", creation.get("evidence"))

    # Library music: the licensor grants the rights, so its composers do not sign here.
    licensed = creation.get("method") == "licensed"
    people = [] if licensed else ledger.get("contributors")
    if not licensed and (not isinstance(people, list) or not people):
        hold("contributors", "no contributors are recorded")
        people = []
    for person in people:
        person = person if isinstance(person, dict) else {}
        name = person.get("name") or "(unnamed)"
        for key in ("name", "role"):
            if not _known(person.get(key)):
                hold("contributors", f"{name}: {key} is unknown")
        if _percent(person.get("split")) is None:
            hold("contributors", f"{name}: split is unknown (write a percentage such as 50%)")
        check("contributors", f"contributor {name}", person.get("confirmation"), name)
    shares = [_percent(p.get("split")) for p in people if isinstance(p, dict)]
    if shares and None not in shares and abs(sum(shares) - 100) > 0.05:
        hold("contributors", f"splits add up to {sum(shares):g}%, not 100%")

    for key, label in (("composition", "composition owner"), ("master", "master owner")):
        value = section(key)
        if value:
            if not _known(value.get("owner")):
                hold(key, f"{label} is unknown")
            check(key, label, value.get("evidence"))

    voice = section("voice_consent")
    if voice:
        if not isinstance(voice.get("required"), bool):
            hold("voice_consent", "state whether voice consent is required")
        if voice.get("required"):
            singer = voice.get("voice_owner")
            if not _known(singer):
                hold("voice_consent", "voice consent: whose voice it is (voice_owner) is unknown")
            check("voice_consent", "voice consent", voice.get("evidence"), singer if _known(singer) else None)
        else:
            check("voice_consent", "statement that no consent is needed", voice.get("evidence"))
    samples = section("samples")
    if samples:
        if not isinstance(samples.get("used"), bool):
            hold("samples", "state whether samples were used")
        elif samples["used"]:
            for problem in _licence_problems(samples.get("clearance"), set(uses) & EXTERNAL_USES):
                hold("samples", f"sample clearance: {problem}")
        check("samples", "sample statement", samples.get("evidence"))

    if external:
        if not _known(ledger.get("territory")):
            hold("territory", "territory is unknown")
        disclosure = section("disclosure")
        if disclosure:
            if not _known(disclosure.get("text")):
                hold("disclosure", "disclosure text is missing")
            check("disclosure", "disclosure", disclosure.get("evidence"))
        check("release_approval", "owner release approval", ledger.get("release_approval"))

    verdict = "HOLD" if reasons else "RECORD_COMPLETE" if external else "INTERNAL_USE"
    result = {
        "asset": asset.get("id"), "verdict": verdict, "reasons": reasons,
        "notes": [
            "A signature here means a typed name, date and reference. This tool does not authenticate who typed it.",
            COMPLETE_MEANS + " It is not legal advice and publishing needs its own authorisation.",
        ],
    }
    if creation.get("method") in ("code", "tool"):
        result["notes"].append(UNDECIDED)
    outside = ledger.get("recorded_decision")
    if isinstance(outside, dict):
        codes = {r["code"] for r in reasons}
        result["comparison"] = {
            "source": outside.get("source"), "recorded": outside.get("decision"), "this_verdict": verdict,
            "gates": [
                {"gate": g["id"], "this_tool": "not covered by a rights check" if not g.get("covered_by")
                 else "also open" if g["covered_by"] in codes else "no open reason"}
                for g in outside.get("gates", [])
            ],
        }
    return result


PENDING = {"status": "pending", "by": "", "date": "", "ref": ""}


def record(audio: Path, method: str, uses: list[str]) -> Path:
    """Start a ledger, with everything open, for an audio file that already exists."""
    target = audio.with_name(audio.stem + ".ledger.json")
    if target.exists():
        raise ValueError(f"{target} exists; use `refresh` or edit it")
    if audio.suffix.lower() not in AUDIO_SUFFIXES:
        raise ValueError(f"{audio.name}: expected one of {', '.join(AUDIO_SUFFIXES)}")
    licence = {"licensor": "unknown", "clause": "", "permits": [], "expires": "", **PENDING}
    ledger = {
        "schema_version": 1,
        "asset": {"id": audio.stem, "title": audio.stem, "kind": "existing_audio",
                  "files": [{"path": audio.name, "sha256": sha256(audio)}]},
        "creation": {"method": method, "tool": "unknown", "plan": "unknown" if method == "tool" else "not_applicable",
                     "created_date": "unknown", "evidence": dict(PENDING)},
        "contributors": [{"name": "unknown", "role": "unknown", "split": "unknown", "confirmation": dict(PENDING)}],
        "composition": {"owner": "unknown", "evidence": dict(PENDING)},
        "master": {"owner": "unknown", "evidence": dict(PENDING)},
        "voice_consent": {"required": None, "voice_owner": "unknown", "evidence": dict(PENDING)},
        "samples": {"used": None, "clearance": dict(licence), "evidence": dict(PENDING)},
        "intended_uses": uses,
        "territory": "unknown",
        "disclosure": {"text": "unknown", "evidence": dict(PENDING)},
        "release_approval": dict(PENDING),
    }
    if method in ("tool", "licensed"):
        ledger["creation"]["licence"] = dict(licence)
    if method == "licensed":
        del ledger["contributors"]
    return write_json(target, ledger)


def refresh(path: Path) -> dict:
    """Record the current file hashes. If any file changed, every earlier signature is void."""
    ledger = load_json(path)
    changed = []
    for entry in ledger["asset"]["files"]:
        now = sha256(path.parent / entry["path"])
        if now != entry["sha256"]:
            entry["sha256"] = now
            changed.append(entry["path"])

    def void(value: object) -> None:
        if isinstance(value, dict):
            if "status" in value and "by" in value:
                value.update(PENDING)
            for item in value.values():
                void(item)
        elif isinstance(value, list):
            for item in value:
                void(item)

    if changed:
        void(ledger)
        write_json(path, ledger)
    return {"ledger": str(path), "changed": changed, "signatures_reset": bool(changed)}


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest="command", required=True)
    sub.add_parser("validate").add_argument("brief", type=Path)
    made = sub.add_parser("compose")
    made.add_argument("brief", type=Path)
    made.add_argument("--out", type=Path, required=True)
    for name in ("apply", "render", "distinct", "pack"):
        sub.add_parser(name).add_argument("dir", type=Path)
    found = sub.add_parser("find")
    found.add_argument("brief", type=Path)
    found.add_argument("catalog", type=Path)
    sub.add_parser("rights").add_argument("ledger", type=Path)
    sub.add_parser("refresh").add_argument("ledger", type=Path)
    kept = sub.add_parser("record")
    kept.add_argument("audio", type=Path)
    kept.add_argument("--method", choices=("tool", "licensed", "human"), required=True)
    kept.add_argument("--use", action="append", choices=sorted(INTERNAL_USES | EXTERNAL_USES), required=True)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    code = 0
    try:
        if args.command == "validate":
            problems = brief_problems(load_json(args.brief))
            result, code = {"valid": not problems, "problems": problems}, 2 if problems else 0
        elif args.command == "compose":
            manifest = compose(load_brief(args.brief), args.out)
            result = {"out": str(args.out), "signatures": [
                {k: s[k] for k in ("variant", "lead_trait", "voice", "tempo", "notes", "lengths")}
                for s in manifest["signatures"]],
                "references_not_used": load_json(args.brief)["references"]}
        elif args.command == "render":
            render_dir(load_brief(args.dir / "brief.json"), args.dir)
            result = {"rendered": str(args.dir), "note": "run `refresh` on ledger.json to record changed files; that resets its signatures"}
        elif args.command == "apply":
            result = apply(args.dir)
        elif args.command == "distinct":
            result = distinct(args.dir)
            code = 0 if result["passed"] else 1
        elif args.command == "find":
            result = rank(load_brief(args.brief), load_json(args.catalog))
        elif args.command == "record":
            result = {"ledger": str(record(args.audio, args.method, args.use)), "next": "fill it in, then run rights"}
        elif args.command == "refresh":
            result = refresh(args.ledger)
        elif args.command == "rights":
            result = rights(load_json(args.ledger), args.ledger.resolve().parent)
            code = 1 if result["verdict"] == "HOLD" else 0
        else:
            from identity_sheet import pack

            result = pack(args.dir)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
