# Sonic identity examples

Real output of `scripts/identity_cli.py`. See `docs/SONIC-IDENTITY.md`.

## Starlight (a proposal, not an adopted brand sound)

Open `starlight/listening-sheet.html`. Rights verdict: HOLD (`starlight/rights-verdict.json`). Nobody has listened yet. The WAV files are not committed; `render` rebuilds them, and `rights` reports them missing until then.

```bash
python scripts/identity_cli.py render examples/sonic-identity/starlight
python scripts/identity_cli.py compose examples/sonic-identity/starlight/brief.json --out examples/sonic-identity/starlight
python scripts/identity_cli.py pack examples/sonic-identity/starlight
python scripts/identity_cli.py find examples/sonic-identity/starlight/brief.json examples/sonic-identity/starlight/catalog.json
```

`catalog.json` was written by hand: Oh Chama fields from the Starlight release packet, bed fields from `signatures.json`. `compose` keeps the existing ledger; if the code changes the files, delete `ledger.json` only while it holds no signatures.

## Oh Chama (an existing track)

`oh-chama/ledger.json` copies field values from the release packet in Starlight-Intelligence-System and points to it. No audio is copied.

Verdict: **HOLD**. Missing: the generator's licence terms for the plan used, the account plan confirmation, contributor split and confirmation, composition owner, master owner, voice and sample statements, territory, disclosure confirmation, release approval. The audio file is not in this repository, so its hash is not verified by the command (it matched the packet's recorded SHA-256 when read on 2026-12-22).

The packet recorded **REVISE** on 2026-06-22. The two agree that the track is not ready for distribution. Two of the packet's four gates (rights confirmation, artist name lock) are also open here. The other two (a WAV or master export, a human listen of the hook cut) are technical and listening gates that a rights check does not cover, so clearing this ledger alone would not clear the packet.
