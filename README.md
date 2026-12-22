# Agentic Music Producer OS

> Current skill/workflow contract (2026-10-09): [workflow registry](docs/WORKFLOW-CONTRACTS.json)
> Read the mode-specific [session contracts](docs/SESSION-MODES.md) and [regulators](docs/MUSIC-REGULATORS.md). Simple prompts are the default; retained Custom scoring is adapter compatibility, not universal musical or release truth. Historical examples below do not override these contracts.


A shareable Hermes profile and machine workflow for **original songs, score-first piano/orchestra works, guided meditations, Suno/Lyria packets, taste review, and verified generation**.

This repository upgrades the original scaffold into a working profile-first system. It uses Frank's existing creator/music intelligence, but keeps runtime state local and the operating surface small:

```text
Brief → relevant craft → mode-specific review → one authorized action → observed receipts
```

## What ships

| Surface | Purpose |
|---|---|
| `music-producer` Hermes profile | Grok-first creative persona with authenticated OpenAI Codex fallback |
| Nine portable music skills | Orchestration, score-first composition, lyrics, meditation, Suno craft/prompting, taste, browser execution, sonic identity |
| Default-gateway mirroring | Natural Telegram prompts can execute on this machine without a second bot |
| Background Chrome control | Uses the operator's logged-in Suno session; never stores credentials |
| Session CLI | Reviewable brief, lyrics, style, score, and verified generation URLs |
| One-Create policy | One explicit generation command authorizes one Create action; record actual results |

## Architecture

The existing default Hermes gateway remains the **single Telegram front door**. The installation design uses a dedicated music profile for focused local sessions, with its gateway stopped. This source change does not verify a machine install. This avoids duplicate polling, shared-channel echo loops, and token waste.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Install on this machine

Prerequisites: Hermes ≥0.18, Python 3.11+, Git, Chrome, a configured model provider, and a Suno account that Frank signs into manually.

```bash
git clone https://github.com/frankxai/agentic-music-producer-os.git
cd agentic-music-producer-os

# Background desktop control
hermes computer-use install
hermes computer-use doctor

# Preview the exact local changes
python scripts/install_machine.py --dry-run --install-profile

# Install focused profile + mirror every skill in `skills/` into the default Telegram profile
python scripts/install_machine.py --install-profile --profile-name music-producer

# Make the Telegram dependencies explicit instead of relying on platform defaults
hermes tools enable skills computer_use --platform telegram
hermes -p music-producer tools enable computer_use

# From a separate shell outside the running gateway, reload it after skill changes
hermes gateway restart
```

The installer mirrors only `skills/<name>/...` into the default profile and stages only manifest-owned files for the dedicated profile, so repository `.git` metadata and runtime caches never enter Hermes. It never copies credentials, auth, sessions, memory, logs, or browser data. If the new profile has no `.env`, it may create one containing only the detected non-secret `HERMES_CUA_DRIVER_CMD` path; an existing `.env` is never modified.

The wrapper is the only supported install/update path for a local checkout. It keeps a persistent sanitized source under `HERMES_HOME/local/profile-sources/music-producer`; direct `hermes profile install` from the repository root is intentionally unsupported because Hermes v0.18.2 copies unowned top-level files. For an existing profile, preview and explicitly authorize only the profile refresh:

```bash
python scripts/install_machine.py --dry-run --install-profile --force-profile
python scripts/install_machine.py --install-profile --force-profile
```

Mirrored skills use a local hash ledger. An unowned or user-modified collision stops without changing anything. Use `--force-skills` only after reviewing and intentionally accepting replacement of those named skill directories. `hermes profile update` reads the sanitized source but does not refresh it from Git; rerun this wrapper for repository upgrades.

If the new profile needs the same provider login as the default profile, configure it through Hermes auth/model setup; do not put credentials in this repo:

```bash
hermes -p music-producer model
```

## Verify

```bash
python -m unittest discover -s tests -v
hermes profile show music-producer
hermes -p music-producer skills list
hermes -p music-producer fallback list
hermes -p music-producer computer-use doctor
hermes tools list --platform telegram
hermes gateway status
hermes -p music-producer chat -Q -q \
  'Load the music-producer-os skill, then reply exactly MUSIC_PROFILE_SKILL_OK'
```

The dedicated profile should be present with its gateway **stopped**. The default gateway should remain the only running Telegram gateway. The profile prefers Grok and automatically falls back to `openai-codex/gpt-5.6-sol` when Grok OAuth is unavailable, rate-limited, or out of credits.

## Use from Telegram

Draft without credits:

> Write the strongest original song from this idea. Give me the complete Suno packet and taste review, but don't generate yet: ...

Full execution:

> Compose this like the best human team would, review it hard, then generate it in my logged-in Suno here: ...

Guided meditation:

> Write a twelve-minute grounded guided meditation for winding down after a high-pressure day. Use a separate spoken script and instrumental Suno bed, then generate the bed.

See [`docs/TELEGRAM-RUNBOOK.md`](docs/TELEGRAM-RUNBOOK.md).

## Production record

Initialize:

```bash
python scripts/session_cli.py init \
  --title "Light Between the Waves" \
  --kind song \
  --brief "Intimate art-pop that moves from vigilance to grounded hope."
```

After writing `style-prompt.md`, `review.md`, and either `lyrics.md` for a song or `script.md` for a meditation:

```bash
python scripts/session_cli.py validate <session-dir>
```

After a real Suno take exists:

```bash
python scripts/session_cli.py record <session-dir> \
  --url "https://suno.com/song/<verified-id>" \
  --id "<verified-id>" --take 1 \
  --action-id "create-001" --model-label "<visible-model-label>" \
  --take-title "<visible-take-title>" \
  --note "Verified first take; chorus landed, Verse 2 needs less density."
```

The CLI enforces readiness and review thresholds, accepts only Suno `/song/<id>` or `/s/<id>` evidence, requires each ID to match its URL, and rejects duplicate IDs, URLs, or take numbers. It groups up to two observed takes under an auditable one-click Create action. A second action requires a distinct single-use authorization bound to a new explicit operator instruction; no Boolean or CLI switch can substitute. Download, declared actual-playback, tool-derived QA, and private DAM/rights retention receipts are separate gates. It never invents a generation receipt.

## Skills

| Skill | Loads when |
|---|---|
| `music-producer-os` | Compound song/score/meditation/production request |
| `score-composer` | Piano/orchestra works, MusicXML, MIDI, sheets, tabs, Lyria |
| `lyric-composer` | Lyrics, hooks, prosody, rewrites |
| `guided-meditation-composer` | Guided practice or spoken wellness audio |
| `suno-ai-mastery` | Arrangement, vocal persona, production, iteration |
| `suno-prompt-architect` | Exact Custom Mode fields |
| `music-taste-review` | Pre-credit gate and first-listen A&R |
| `sonic-identity` | Audio signature, intro sting or rights check for an owned track |
| `suno-browser-operator` | Explicit logged-in Suno generation |

The built-in Hermes `songwriting-and-ai-music` skill remains useful; this pack adds Frank's full orchestration, safety, taste, session receipts, and browser execution.

## Sonic identity

From a written brief to three short sound signatures, a looping soft bed, a rights verdict and a listening sheet, composed by code with no generation credits. See [the workflow](docs/SONIC-IDENTITY.md) and [the examples](examples/sonic-identity/README.md).

```bash
python scripts/identity_cli.py compose brief.json --out my-identity
python scripts/identity_cli.py pack my-identity
```

## Principles

- Original musical attributes, never named-artist imitation or cloned voices.
- One strong direction over twenty generic options.
- One Create action by default; additional credits require another instruction.
- Guided meditation is creative wellness content, not treatment.
- No publishing, sharing, or release inferred from generation.
- No fabricated UI actions, links, audio measurements, or success claims.
- Local-first, BYOK, git-backed, profile-first.

## Ecosystem

- [`agentic-music-os`](https://github.com/frankxai/agentic-music-os) — general music operation layer.
- [`music-intelligence-systems`](https://github.com/frankxai/music-intelligence-systems) — composition/production/catalog substrate.
- [`agentic-creator-os`](https://github.com/frankxai/agentic-creator-os) — reusable creator skills and agents.
- [`suno-mcp-server`](https://github.com/frankxai/suno-mcp-server) — future MCP generation backend; currently a scaffold, not claimed as production runtime.

## Status

**v0.1 machine-ready distribution.** Unit-tested local installer and session receipt tooling; browser readiness is verified separately against each machine's interactive Chrome/Suno session.

## October production fundamentals

Read [Music fundamentals](docs/MUSIC-FUNDAMENTALS.md), [Provider capabilities](docs/PROVIDER-CAPABILITIES.md) and [Music factory contract](docs/MUSIC-FACTORY-CONTRACT.md). These extend the existing portable music skills and keep the machine-local Hermes/Suno receipts intact. Shared methods stay independent of artist canon and private taste. Suno uses the authorized supervised account; documented API alternatives include Lyria, Eleven Music and fal MiniMax Music 3. Native apps/MCP must be inventoried before claiming an integration. No paid API/account smoke test or machine installation is implied by this source update.

## Production and customer-pack edition

[Production & Business Edition](docs/business-os/README.md) connects the existing studio workflow to album strategy, research, covers/video, distribution, marketing, costs and template improvements. Includes a six-database Notion schema, five campaign playbooks, a fictional campaign, an offline allowance/credit/download report and a fixed-allowlist draft ZIP exporter. The EUR 99 price is a hypothesis; commercial license, customer duplication/mobile/scale, actual activation and checkout/delivery remain open. No private artist catalog is distributed and no hosted worker or paid campaign is activated.

