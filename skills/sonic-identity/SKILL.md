---
name: sonic-identity
description: "Give a founder, author or creator a short sound signature and matching soft bed composed by code from a written brief, with distinctness checks, a rights record and a listening sheet; use for audio logos, sonic identity, intro stings or checking whether an owned track is cleared for use. No generation credits."
---

# Sonic identity

Read `docs/SONIC-IDENTITY.md` and `docs/MUSIC-REGULATORS.md` from repository root. Everything here runs offline with `scripts/identity_cli.py`. Never call a generator for this workflow.

The path: brief, composition direction, production, a rubric a person fills, cover direction, rights check, release checklist.

1. Brief. Write `brief.json` with the owner: who, audience, three traits each with a word to avoid, where it will be heard, length limits (including `bed_seconds`), instruments wanted and ruled out, references as musical attributes only. Copy `skills/sonic-identity/starter-brief.json`, replace every field with the owner's answers and give it a new `id`. The accepted words are listed in the doc. Say `proposal` unless the owner has adopted the sound.
2. `validate brief.json`. If it rejects a name, voice request or comparison, rewrite as attributes. Do not work around the rule.
3. `compose brief.json --out <dir>`, then `distinct <dir>`, then `pack <dir>`.
4. Composition direction and production: `composition-direction.md` says what to keep, what may change and the production steps.
5. Rubric: give the owner `listening-sheet.html`. A person listens and scores; the criteria are also in `rubric.json`. Never fill a listening score or decision yourself; use `music-taste-review` for scoped text or score critique only.
6. To change a figure, edit one `-full.score.txt`, then `apply <dir>`. Pass its plain-language error back to the owner as it is.
7. Cover direction: `cover-direction.md`.
8. Rights check: `rights <dir>/ledger.json`. For audio that already exists, start with `record <file> --method tool|licensed|human --use <place>`. Fill evidence only with what a named person actually confirmed, with date and reference. HOLD stays HOLD until then.
9. Release checklist: `release-checklist.md`.

`find brief.json catalog.json` ranks owned tracks. Missing fields stay unknown.

RECORD_COMPLETE means the tool checks that the record is complete and matches the files, not that it is true, and a person decides on release.

Stop at a HOLD or RECORD_COMPLETE verdict. Publishing, trademark search and distribution need their own decisions and authorisation.
