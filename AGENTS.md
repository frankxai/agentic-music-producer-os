# Agent Instructions

Read `CLAUDE.md`, then `SOUL.md`, `docs/ARCHITECTURE.md`, and the relevant skill before changing this repository.

## Role

This repository is both:
1. a shareable Hermes profile distribution; and
2. the machine-local source of truth for the default Telegram gateway's music skills.

## Rules

- Keep `distribution.yaml` at the repository root.
- Never add `.env`, auth, browser cookies, memories, sessions, logs, generated runs, or other user state.
- Every `skills/<name>/SKILL.md` frontmatter `name` must exactly match its directory.
- Suno prompts must describe musical attributes rather than named artists or cloned voices.
- Browser generation must use capture ÔåÆ element index ÔåÆ verify; never store coordinates or credentials.
- One explicit generation request authorizes one Suno Create action by default; publishing and additional credit spend are separate decisions.
- Keep the default Telegram gateway as the only running gateway for the shared bot.
- Do not commit or push unless the operator explicitly asks.

## Verification

```bash
python -m unittest discover -s tests -v
python scripts/install_machine.py --dry-run --install-profile
hermes computer-use doctor
```

After machine install:

```bash
hermes profile show music-producer
hermes -p music-producer skills list
```

## Rights and commercial release

Read product.manifest.yaml and docs/RIGHTS-RELEASE-MONETIZATION.md before packaging or release work. Generation, download, listening, technical QA, rights clearance, distribution and publication are separate gates. Follow docs/media/media-policy.md. Never infer composition/master ownership, voice consent, sample clearance, splits, distributor acceptance, release status, plays or revenue. Public submission, license terms, price, spend and wallet/platform actions require explicit authorization.

## Skill spine

Four owned skills are canonical. Read on demand, never inlined.

- `ambition` - sizes the work before any work starts.
- `spec-spine` - the only spec entry point; acceptance criteria a stranger can check.
- `outside-judge` - the only authority on done; rung 1 (reading the diff) is not evidence.
- `agent-loop` - PLAN -> BUILD -> VERIFY -> RECORD with a state file at `.loop/<slug>.md`.

Ambition raises the standard, not the permissions. Money, credentials, publish, merge and delete stay with Frank.
