# Sonic identity workflow

## Problem

A founder, author or creator wants a recognisable sound (a short signature and a matching soft bed that loops under speech) that they may use. This workflow goes from a written brief to files with their rights status written down. It composes and synthesises everything with code in this repository. It calls no generator or model and spends no credits.

## The path, start to finish

| Step | What you do | File |
|---|---|---|
| 1. Brief | Write who it is for, three traits and where it is heard | `brief.json` |
| 2. Compose | `compose brief.json --out my-identity` | score, MIDI and WAV files |
| 3. Composition direction | `pack my-identity`, then read what to keep and what may change | `composition-direction.md` |
| 4. Listen and judge | A person plays each candidate and scores it | `listening-sheet.html` (criteria also in `rubric.json`) |
| 5. Change | Edit one full score, then `apply my-identity` | `A-full.score.txt` |
| 6. Production | Follow the production steps in the direction file | `composition-direction.md` |
| 7. Cover | Pick a written direction | `cover-direction.md` |
| 8. Rights | Fill in what named people confirmed, then `rights my-identity/ledger.json` | `ledger.json` |
| 9. Release | Tick every box; a person decides | `release-checklist.md` |

The scoring rubric is filled in by a person after listening. They use the form in the sheet and download `listening-scores.json`. Code leaves every listening field blank.

## Changing a figure

Open one full score, for example `my-identity/A-full.score.txt`. Change the notes on the `1 P:` line, the instrument in brackets or the `@tempo`. Then:

```bash
python scripts/identity_cli.py apply my-identity
```

It works out `@time` for you, makes the short and bed cuts from your figure, renders, records the new files, clears earlier signatures and rebuilds the sheet. If it cannot, it names the file, says what is wrong and changes nothing. It rewrites the full score in its standard form, so comments are dropped.

A note is pitch, length and loudness, for example `D5ev82`; loudness is optional. Lengths are `s` `e` `q` `h` `w` for 1, 2, 4, 8 and 16 sixteenths, and a dot adds half. A rest is `rq`.

## Soft bed

`length_limits.bed_seconds` sets the length: 30 by default, 10 to 60. The bed is a loop. It states the figure, then its opening, a lifted ending and its closing notes over one held chord. Play the file on repeat for as long as you talk, and fade it in and out. Very short beds hold fewer of those phrases.

## Run

Python 3.11 or later, standard library only. From the repository root:

```bash
cp skills/sonic-identity/starter-brief.json brief.json   # then replace every field with your own answers
python scripts/identity_cli.py validate brief.json
python scripts/identity_cli.py compose brief.json --out my-identity
python scripts/identity_cli.py distinct my-identity
python scripts/identity_cli.py pack my-identity
python scripts/identity_cli.py find brief.json catalog.json
python scripts/identity_cli.py rights my-identity/ledger.json
python scripts/identity_cli.py apply my-identity
python scripts/identity_cli.py render my-identity
python scripts/identity_cli.py refresh my-identity/ledger.json
python scripts/identity_cli.py record path/to/existing.wav --method licensed --use podcast
```

Exit codes: 0 pass, 1 a finding (`rights` HOLD, `distinct` failed), 2 bad input.

`compose` writes, for candidates A, B and C and for the full, short and bed cuts: an editable score, a MIDI file and a 48 kHz 16-bit stereo WAV, plus `signatures.json` and a `ledger.json` with every confirmation pending. It keeps an existing ledger. `render` renders the score files as they are, for someone who edits all three by hand. `refresh` records new file hashes after an edit and resets every signature if a file changed. `record` starts a ledger next to an audio file you already have; use `--method tool` for a generator, `licensed` for library music, `human` for a commissioned or self-made recording. `pack` adds `listening-sheet.html`, `rubric.json`, `composition-direction.md`, `usage-sheet.md`, `cover-direction.md` and `release-checklist.md`.

## Words the brief accepts

- Traits: curious, warm, precise, bold, calm, playful, hopeful, grounded, confident, gentle
- Avoid: cold, frantic, solemn, childish, aggressive, harsh, sleepy, vague
- Instruments: mallet, felt_piano, pluck, bell, soft_lead
- Heard: podcast, video_end_card, social, app, stage

## How a trait becomes sound

The table is `docs/sonic-identity.json`. Each trait sets mode, contour, rhythm, tempo range, register, instrument, brightness and velocity. Each word to avoid sets a limit (for example `frantic` caps tempo at 108 and removes sixteenth notes). Candidate A is led by the first trait, B by the second, C by the third. The brief's `id` and `seed` pick within those choices, so the same brief and code give the same files. The composer does not use `who`, `audience` or `references`; the listening sheet repeats the references for the person who listens. These mappings are design choices. Nobody has tested that listeners hear the trait; the listening sheet asks.

## Distinctness

Two candidates are compared on semitone intervals (weight 0.6) and relative note lengths (0.4) by normalised edit distance, 0 to 1. The threshold is 0.35. Transposing or changing tempo does not make a copy distinct. Nothing is compared with existing tunes, brand sounds or trademarks.

The figures come from a small set of shapes. Two brands with the same three traits can receive an identical figure: this happened in 9 of 500 simulated pairs on 2026-12-22. For a figure that is yours, write or change the notes as described under Changing a figure.

## Rights verdict

RECORD_COMPLETE means the tool checks that the record is complete and matches the files, not that it is true, and a person decides on release.

`HOLD` whenever anything is missing, unknown, pending, unsigned, dated in the future or changed on disk. `INTERNAL_USE` when the record is complete and the only uses are `internal_review` or `prototype`. `RECORD_COMPLETE` when territory, disclosure and the owner's release approval are also signed.

Rules that often cause a HOLD:

- Each contributor signs for themselves, and splits are percentages that add up to 100. Library music does not need this; its licence stands in.
- A generator (`tool`), library music (`licensed`) and any sample need a licence entry: `licensor`, `clause` (the sentence of the terms that allows the use, copied in), `permits` (your uses), `expires` (a date or `never`) and a signature. For a generator, copy the sentence that applies to the plan you were on when you made the track.
- A recognisable or cloned voice needs `voice_owner`, and that person signs.

"Signed" means a typed name, date and reference. The tool does not authenticate the person, read the licence or tell whether a statement is true. It does not decide who owns machine-made sound. No legal source was opened when this was built; `docs/MUSIC-REGULATORS.md` lists where to read.

## Compared with prompting a music generator for a short audio logo

Shown by the files here: an editable score and MIDI for every cut, the same bytes when the same brief is composed again on the same machine, a stated path from brief to notes, three cuts that share one figure, a stated no-samples and no-model origin, and a rights verdict with reasons.

Where a generator is better: richer and more varied timbre, produced arrangements, voices and percussion. Where a human composer or sound designer is better: taste, a figure people remember, real instruments, mixing for the actual place, and judging whether it fits the brand. This synthesiser is small and its output can sound plain. No comparison with a generator was run or listened to.

## Limits

- No one has listened to the example candidates. Every listening field is blank.
- The bed loops as a file. A player that adds a gap between repeats will still be heard. Nobody has judged it under a voice.
- A bed begins and ends inside a held chord, so fade it when you play it.
- Integrated loudness (LUFS) is not measured and no loudness target is adopted.
- The name and voice check is a pattern list. It can miss a lower-case or unusual name and can reject an innocent phrase.
- Traits, words to avoid and instruments are limited to those in the table.
- Short signatures use few notes, so some may resemble existing tunes. A qualified search is still needed.
- Re-rendering is byte-identical on one machine; other platforms may differ in the last bit.

## Where to use it

Checked against local copies on 2026-12-22.

- GenCreator source pack. `lib/creator-pack-contract.ts` in gencreator.ai accepts a source of kind `audio`, the use `derive_audio` and a rights basis of `owned` or `licensed`. A finished signature could enter a CreatorPack that way, with its `ledger.json` kept as the rights evidence. Not connected yet: nothing turns a ledger into CreatorPack source rights.
- Academy exercise. ai-music-academy has `curriculum/lessons/starter/lesson-4.1-developing-your-unique-sound.md`. Exercise: write a brief, compose, score the sheet, change one figure with `apply`, then say what you would still confirm before release. Not connected yet: the lesson does not mention this tool.
- Starlight identity. starlight-design-intelligence `brand-packs/sis/BRAND.md` uses its Cultural mode for music. `examples/sonic-identity/starlight/` is a proposal against that. Not connected yet: the brand pack adopts no sound, and adopting one is the owner's decision.

## Maintenance owner

Frank Riemer; change here, not in copies.
