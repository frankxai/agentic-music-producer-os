#!/usr/bin/env python3
"""Release pack and the self-contained listening sheet for a composed identity folder."""

from __future__ import annotations

import base64
import tempfile
from html import escape
from pathlib import Path

from identity_cli import CONFIG, CUTS, distinct, load_json, rights, score_notes, sha256, write_json, write_text
from identity_synth import preview_copy

CUT_LABEL = {"full": "Full", "short": "Short", "bed": "Soft bed, loops"}
USE = {
    "podcast": ("Full to open, short before the sign-off, soft bed looped under a spoken intro", "full, short, bed"),
    "video_end_card": ("Full, starting when the end card appears", "full"),
    "social": ("Short at the start of a clip, soft bed under speech", "short, bed"),
    "app": ("Short only, for a finished task. Offer a way to turn it off", "short"),
    "stage": ("Full as walk-on cue. Test on the venue system first", "full"),
}
# (id, question). Filled by a person after playback; code never writes a value here.
LISTENING = [
    ("memorability", "Memorability: after one hearing, can you hum it back?"),
    ("phone", "Phone speaker: is the figure still clear?"),
    ("low_volume", "Low volume: can you still follow the notes?"),
    ("focus", "Focus and coherence: does it make one point?"),
    ("own", "Distinct: does it avoid reminding you of another brand's sound?"),
]
TEXT_ITEMS = [
    ("intended_effect", "What effect should it have, and did it?"),
    ("strongest_choice", "Strongest specific choice"),
    ("dominant_failure", "Main weakness"),
    ("mechanism_to_test", "One change to test next"),
]


def _questions(brief: dict) -> list[tuple[str, str]]:
    return LISTENING + [
        (f"fit_{t['trait']}", f"Fit: does it sound {t['trait']} without sounding {t['avoid']}?") for t in brief["traits"]
    ]


def rubric(brief: dict, manifest: dict, checked: dict) -> dict:
    items = {}
    for item in manifest["signatures"]:
        variant = item["variant"]
        full = item["measured"]["full"]
        distances = {p["pair"]: p["total"] for p in checked["pairs"] if variant in p["pair"]}
        items[variant] = {
            "measured": {
                "distance_to_others": distances,
                "share_of_energy_above_300hz": full["share_of_energy_above_300hz"],
                "rms_dbfs": full["rms_dbfs"],
                "peak_dbfs": full["peak_dbfs"],
                "duration_seconds": full["duration_seconds"],
                "integrated_lufs": None,
            },
            "listening": {key: None for key, _q in _questions(brief)},
            "text": {key: None for key, _q in TEXT_ITEMS},
            "decision": "HOLD",
            "decision_reason": "No playback has been recorded.",
        }
    return {"criteria_source": "skills/music-taste-review/SKILL.md", "reviewer": None, "playback": None,
            "candidates": items}


def cover_directions(brief: dict, manifest: dict) -> str:
    lines = [f"# Cover directions: {brief['name']}", "", "Written directions only. No image was generated.", ""]
    for item, pair in zip(manifest["signatures"], brief["traits"]):
        trait = CONFIG["traits"][item["lead_trait"]]
        avoid = CONFIG["avoid"][pair["avoid"]]
        lines += [
            f"## {item['variant']}: {pair['trait']}",
            "",
            f"- Direction: {trait['cover']}.",
            f"- Link to the sound: show {len(item['notes'])} marks that follow the {item['contour'].replace('_', ' ')} "
            f"contour of {' '.join(item['notes'])}.",
            f"- Do not use: {avoid['cover_not']}.",
            "",
        ]
    lines += [
        "## Do not, in any direction",
        "",
        "- Imitate a named artist, studio or another brand's cover.",
        "- Use an image, font or photograph without a recorded licence.",
        "- Show a person without their written consent.",
        "- Rely on text that cannot be read at 300 px wide.",
        "- Add claims, ratings or platform badges that are not true and permitted.",
    ]
    return "\n".join(lines) + "\n"


def usage_sheet(brief: dict, manifest: dict) -> str:
    lines = [f"# Usage sheet: {brief['name']}", "", "## Where", "", "| Place | How | Cuts |", "|---|---|---|"]
    lines += [f"| {p.replace('_', ' ')} | {USE[p][0]} | {USE[p][1]} |" for p in brief["heard"]]
    lines += [
        "",
        "## Spacing",
        "",
        "Starting rules chosen for this repository, not research findings:",
        "",
        "- Leave at least 0.5 seconds of silence before and after the full or short cut.",
        "- Use the full cut at most twice in one episode or video.",
        "- Do not repeat the short cut within 10 seconds in an app.",
        "",
        "## Loudness",
        "",
        "No loudness target is adopted here. The source documents could not be opened when this was built.",
        "Before delivery, read the destination's current requirement and measure the final mix in LUFS.",
        "For podcasts, start at https://podcasters.apple.com/support/audio-requirements.",
        "",
        "Measured on these files (RMS is not LUFS; integrated loudness was not measured):",
        "",
        "| Candidate | Cut | Seconds | Peak dBFS | RMS dBFS | Energy above 300 Hz |",
        "|---|---|---|---|---|---|",
    ]
    for item in manifest["signatures"]:
        for cut in CUTS:
            m = item["measured"][cut]
            lines.append(
                f"| {item['variant']} | {cut} | {m['duration_seconds']} | {m['peak_dbfs']} | {m['rms_dbfs']} "
                f"| {round(100 * m['share_of_energy_above_300hz'])}% |"
            )
    return "\n".join(lines) + "\n"


def composition_direction(brief: dict, manifest: dict) -> str:
    lines = [f"# Composition direction: {brief['name']}", "",
             "For the owner, or a composer or producer who takes a candidate further.", ""]
    for item in manifest["signatures"]:
        avoid = next(t["avoid"] for t in brief["traits"] if t["trait"] == item["lead_trait"])
        lines += [
            f"## Candidate {item['variant']}",
            "",
            f"- Aim: {item['lead_trait']}, not {avoid}.",
            f"- Keep: the notes {' '.join(item['notes'])}, their lengths {item['lengths']} in sixteenths, "
            f"and a pace near {item['tempo']} BPM. These are the figure.",
            f"- Free to change: the instrument (now {item['voice'].replace('_', ' ')}), the room and the arrangement, "
            "as long as the aim holds.",
            f"- Contour: {item['contour'].replace('_', ' ')}.",
            "",
        ]
    lines += [
        "## Production steps",
        "",
        "1. Listen and fill in the listening sheet.",
        "2. Choose one candidate and write down why.",
        "3. To change notes, edit its full score only and run `identity_cli.py apply <folder>`.",
        "4. To use real instruments, import the MIDI files into a music program and keep the figure.",
        "5. Under speech, set the bed well below the voice, fade it in and out, and measure the final mix in LUFS.",
        "6. A mix made outside this tool is a new file: start its own record with `identity_cli.py record`.",
        "7. Work through the release checklist.",
    ]
    return "\n".join(lines) + "\n"


def checklist(brief: dict, checked: dict, verdict: dict) -> str:
    def box(done: bool, text: str) -> str:
        return f"- [{'x' if done else ' '}] {text}"

    open_codes = {r["code"] for r in verdict["reasons"]}
    lines = [
        f"# Release checklist: {brief['name']}",
        "",
        f"Rights verdict when this pack was made: **{verdict['verdict']}**. Run `identity_cli.py rights ledger.json` again before release.",
        "",
        box(checked["passed"], "Three candidates differ from each other by interval and rhythm"),
        box(False, "A person heard every candidate and filled the listening sheet"),
        box(False, "One candidate chosen, with the reason written down"),
        box(False, "Trademark search by a qualified person in each territory (this tool compares nothing with existing sounds)"),
        box(False, "Final mix measured in LUFS against the destination's current requirement"),
    ]
    lines += [box(code not in open_codes, f"Rights record: {code.replace('_', ' ')}") for code in (
        "files", "creation", *(["licence"] if "licence" in open_codes else []), "contributors", "composition", "master", "voice_consent", "samples", "intended_uses",
        "territory", "disclosure", "release_approval")]
    lines.append(box(False, "Publication authorised for this exact file, place and date"))
    if verdict["reasons"]:
        lines += ["", "## Open reasons", ""] + [f"- {r['reason']}" for r in verdict["reasons"]]
    return "\n".join(lines) + "\n"


def _contour(notes: list, label: str) -> str:
    """Small picture of pitch and length, drawn from the score."""
    low = min(n[3] for n in notes)
    high = max(n[3] for n in notes)
    total = sum(n[5] for n in notes)
    bars, x = [], 0.0
    for _part, _start, _length, midi, _velocity, divisions in notes:
        width = 300 * divisions / total
        y = 52 - 44 * ((midi - low) / max(1, high - low))
        bars.append(f'<rect x="{x + 2:.1f}" y="{y:.1f}" width="{width - 4:.1f}" height="9" rx="2"/>')
        x += width
    return (f'<svg class="contour" viewBox="0 0 300 64" preserveAspectRatio="none" role="img" '
            f'aria-label="{escape(label)}">{"".join(bars)}</svg>')


CSS = """
:root{color-scheme:light dark;--bg:#faf8f4;--card:#fff;--ink:#1d1b18;--mute:#5d574e;--line:#d9d3c8;--accent:#8a4b12;--hold:#9d2b1f}
@media (prefers-color-scheme:dark){:root{--bg:#141310;--card:#1d1b17;--ink:#f1ede4;--mute:#b7b0a2;--line:#3a362e;--accent:#eaa55c;--hold:#ff9b8c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:46rem;margin:0 auto;padding:1.25rem 1rem 4rem}
h1{font-size:1.65rem;line-height:1.2;margin:0 0 .5rem}h2{font-size:1.25rem;margin:0 0 .25rem}h3{font-size:1rem;margin:1.25rem 0 .25rem}
p{margin:.4rem 0}.mute{color:var(--mute);font-size:.9rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:1rem;margin:1rem 0;overflow-wrap:anywhere}
.verdict{border-left:6px solid var(--hold)}.verdict strong{color:var(--hold)}
.contour{display:block;width:100%;height:64px;fill:var(--accent);margin:.75rem 0}
audio{display:block;width:100%;margin:.25rem 0 .75rem}
summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600}
summary::after{content:"Show";margin-left:auto;padding-left:1rem;color:var(--accent);text-decoration:underline}
details[open]>summary::after{content:"Hide"}
fieldset{border:0;border-top:1px solid var(--line);padding:.75rem 0 0;margin:.75rem 0 0;min-width:0}
legend{padding:0;float:left;width:100%;margin-bottom:.35rem}legend+*{clear:both}
.scale{display:grid;grid-template-columns:repeat(5,1fr);gap:.35rem}
.scale label{display:flex;flex-direction:column;align-items:center;gap:.2rem;min-height:52px;justify-content:center;border:1px solid var(--line);border-radius:8px;cursor:pointer}
input[type=radio]{width:1.15rem;height:1.15rem;accent-color:var(--accent);margin:0}
input[type=text],input[type=date],textarea,select{width:100%;font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:.55rem;min-height:44px}
label.field{display:block;margin:.75rem 0 0}
button{font:inherit;font-weight:600;min-height:48px;padding:.6rem 1.2rem;border-radius:10px;border:1px solid var(--accent);background:var(--accent);color:var(--bg);cursor:pointer}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{border-bottom:1px solid var(--line);padding:.35rem .5rem .35rem 0;text-align:left;vertical-align:top}
ul{padding-left:1.1rem}
"""

SCRIPT = """
document.getElementById('save').addEventListener('click', function () {
  var data = {sheet: document.body.dataset.sheet, answers: {}};
  new FormData(document.getElementById('scores')).forEach(function (value, key) { if (value) data.answers[key] = value; });
  var link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'}));
  link.download = 'listening-scores.json';
  link.click();
  URL.revokeObjectURL(link.href);
  document.getElementById('saved').textContent = Object.keys(data.answers).length + ' answers written to listening-scores.json.';
});
"""


def listening_sheet(out: Path, brief: dict, manifest: dict, checked: dict, verdict: dict) -> str:
    cards = []
    with tempfile.TemporaryDirectory() as temp:
        for item in manifest["signatures"]:
            variant = item["variant"]
            _score, notes = score_notes(out / f"{variant}-full.score.txt")
            players = []
            for cut in CUTS:
                # The bed is long, so its copy is smaller to keep the page light.
                small = preview_copy(out / f"{variant}-{cut}.wav", Path(temp) / f"{variant}-{cut}.wav",
                                     3 if cut == "bed" else 2)
                data = base64.b64encode(small.read_bytes()).decode("ascii")
                label = escape(f"{CUT_LABEL[cut]}, {item['measured'][cut]['duration_seconds']} seconds")
                players.append(
                    f'<p id="l{variant}{cut}">{label}</p><audio controls {"loop " if cut == "bed" else ""}preload="metadata" '
                    f'aria-labelledby="l{variant}{cut}" src="data:audio/wav;base64,{data}"></audio>'
                )
            questions = []
            for key, question in _questions(brief):
                options = "".join(
                    f'<label><input type="radio" name="{variant}.{key}" value="{n}">{n}</label>' for n in range(1, 6)
                )
                questions.append(f'<fieldset><legend>{escape(question)}</legend><div class="scale">{options}</div></fieldset>')
            texts = "".join(
                f'<label class="field">{escape(q)}<textarea name="{variant}.{key}" rows="2"></textarea></label>'
                for key, q in TEXT_ITEMS
            )
            full = item["measured"]["full"]
            origin = "edited by hand" if item.get("edited") else escape(f"{item['mode'].replace('_', ' ')} from {item['tonic']}")
            cards.append(f"""<section class="card" aria-labelledby="h{variant}">
<h2 id="h{variant}">Candidate {variant}: leads with {escape(item['lead_trait'])}</h2>
<p class="mute">{escape(item['voice'].replace('_', ' '))}, {escape(str(item['tempo']))} BPM, {origin}. Notes {escape(' '.join(item['notes']))}.</p>
{_contour(notes, f"Candidate {variant} contour: " + ' '.join(item['notes']))}
{''.join(players)}
<p class="mute">Measured on the full cut: {round(100 * full['share_of_energy_above_300hz'])}% of energy above 300 Hz, peak {full['peak_dbfs']} dBFS, RMS {full['rms_dbfs']} dBFS. These numbers do not say whether it sounds good.</p>
<details><summary>Score candidate {variant}</summary>
<p class="mute">1 is no, 5 is clearly yes. Leave blank what you did not test.</p>
{''.join(questions)}{texts}
<label class="field">Decision<select name="{variant}.decision"><option value="">Not decided</option><option>KEEP</option><option>ITERATE</option><option>CUT</option><option>HOLD</option></select></label>
</details></section>""")
    reasons = "".join(f"<li>{escape(r['reason'])}</li>" for r in verdict["reasons"])
    status = "Proposal. Not an adopted brand sound." if brief["status"] == "proposal" else "Adopted by the owner."
    traits = ", ".join(f"{t['trait']} (not {t['avoid']})" for t in brief["traits"])
    references = (f"<p class=\"mute\">The brief also asked for: {escape('; '.join(map(str, brief['references'])))}. "
                  "The composer did not use these words; judge them by ear.</p>") if brief["references"] else ""
    notes_html = "".join(f"<p class=\"mute\">{escape(n)}</p>" for n in verdict["notes"])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src data:">
<title>{escape(brief['name'])} sound signature: listening sheet</title>
<style>{CSS}</style>
</head>
<body data-sheet="{escape(brief['id'])}">
<main>
<h1>{escape(brief['name'])} sound signature</h1>
<p><strong>{status}</strong></p>
<p>For: {escape(brief['audience'])}. Aim: {escape(traits)}.</p>
{references}
<section class="card verdict" aria-labelledby="rights">
<h2 id="rights">Rights status: <strong>{verdict['verdict']}</strong></h2>
<p>{'Do not release or publish these sounds yet.' if verdict['verdict'] == 'HOLD' else 'The record is complete. A person still decides on release.'}</p>
<details><summary>{len(verdict['reasons'])} open reasons</summary><ul>{reasons}</ul></details>
{notes_html}
</section>
<section class="card" aria-labelledby="how">
<h2 id="how">How to listen</h2>
<p>Play each full cut once, then try to hum it before playing it again. Repeat on a phone speaker and at low volume. Nothing plays until you press play.</p>
<p class="mute">The players here are reduced mono copies to keep this page small. Judge sound quality on the 48 kHz stereo WAV files that <code>render</code> writes in the same folder. The bed player repeats until you pause it.</p>
</section>
<form id="scores" onsubmit="return false">
{''.join(cards)}
<section class="card" aria-labelledby="who">
<h2 id="who">Who listened</h2>
<label class="field">Name<input type="text" name="reviewer" autocomplete="name"></label>
<label class="field">Date<input type="date" name="date"></label>
<label class="field">Playback device and volume<input type="text" name="playback"></label>
<p><button type="button" id="save">Download my scores</button></p>
<p id="saved" role="status" class="mute">Scores stay on this device. Download them before closing the page.</p>
</section>
</form>
<p class="mute">{escape(checked['scope'])}</p>
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""


def pack(out: Path) -> dict:
    brief = load_json(out / "brief.json")
    manifest = load_json(out / "signatures.json")
    for item in manifest["signatures"]:
        for cut in CUTS:
            for entry in item["files"][cut].values():
                if sha256(out / entry["path"]) != entry["sha256"]:
                    raise ValueError(f"{entry['path']} changed since the last render; run `render` first")
    checked = distinct(out)
    verdict = rights(load_json(out / "ledger.json"), out.resolve())
    written = [
        write_json(out / "rubric.json", rubric(brief, manifest, checked)),
        write_text(out / "composition-direction.md", composition_direction(brief, manifest)),
        write_text(out / "cover-direction.md", cover_directions(brief, manifest)),
        write_text(out / "usage-sheet.md", usage_sheet(brief, manifest)),
        write_text(out / "release-checklist.md", checklist(brief, checked, verdict)),
        write_text(out / "listening-sheet.html", listening_sheet(out, brief, manifest, checked, verdict)),
    ]
    return {"verdict": verdict["verdict"], "written": [str(p) for p in written]}
