# Outreach Wizard

<!-- The repository is still named Outreach-Wizzz-Ard. Renaming it to outreach-wizard is pending Henry's call. -->

[![ci](https://github.com/henryhorton19-web/Outreach-Wizzz-Ard/actions/workflows/ci.yml/badge.svg)](https://github.com/henryhorton19-web/Outreach-Wizzz-Ard/actions/workflows/ci.yml)

A local desktop app that researches a company, drafts a cold email that uses only facts it found, and holds every draft for my review before anything is sent.

## Results

I built it to find a part-time role during my exchange year in Paris.

<!--
TODO(Henry): choose the named or the neutral version of these bullets.
Named version, if you approve naming the employer and the fund:
- It wrote the cold email that got me my current role: Forward Deployed Analyst at <EMPLOYER>, an AI startup building sourcing software for private-markets investors.
- Its first version, <FIRST VERSION NAME>, was built during my growth equity internship at <FUND>, a €600m fund. It produced 10+ live opportunities and doubled my outreach rate.
-->

- It wrote the cold email that got me my current role: Forward Deployed Analyst at an AI startup building sourcing software for private-markets investors.
- Its first version, built during a growth equity internship at a €600m fund, produced 10+ live opportunities and doubled my outreach rate.

![Review queue with three drafts awaiting approval](docs/images/review-queue.png)
*The review queue, running offline on invented data. Each draft waits for Approve.*

![Voice editor with a live preview](docs/images/voice-editor.png)
*The voice editor. Fixed blocks are written by me; AI blocks are filled per company.*

## How it works

```mermaid
flowchart LR
    Targets[Targets: paste, CSV or tracker] --> Research[Research, with web search]
    Research --> Cache[(Research cache JSON)]
    Cache --> Match[Link matcher]
    Match --> Compose[Compose, no web access]
    Compose --> Checks[Honesty checks]
    Checks --> Review[Review queue]
    Review -->|I approve| Eml[.eml draft in my mail client]
    Eml --> Follow[Follow-up cadence and outcomes]
```

1. **Research** (`app/research.py`) searches the web for one company and writes a schema-validated cache: what it does, recent news, proof points and likely contacts.
2. **The link matcher** (`app/link_matcher.py`) picks which of my experiences is relevant. A free domain match shortlists, then one model call reranks. The reranker can demote a link but never invent one.
3. **Compose** (`app/compose.py`, `app/pipeline.py`) writes the email from the cache and my profile only, in the selected voice.
4. **Honesty checks** (`engine/draft_engine.py`) flag unsourced figures, dashes, banned phrases, presumptuous openers and length problems. They warn; they never discard a draft.
5. **Approval** verifies the address with Apollo when a key is set, writes an audit record and saves an unsent `.eml` that opens in my mail client. It also enrols a follow-up cadence (`app/followups.py`).
6. **Outcomes** are marked by hand. A reply pauses the cadence. A bounce suppresses the address and stages a redraft to the next contact (`app/outcomes.py`).

Subsystem detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Engineering decisions and failures: [docs/ENGINEERING.md](docs/ENGINEERING.md).

## Decisions and why

- **Research is split from drafting, so the writer can't hallucinate a source.** Only the research call has a web search tool. The compose call gets the cache and my profile and nothing else, and every figure in the draft is checked against them, so an invented fact shows up as a flag instead of slipping through.
- **Nothing sends without my approval.** The app has no SMTP code. Approval produces a draft in my own mail client, and I press send. A do-not-contact list and dedup stop me writing to a bounced or already-contacted address twice.
- **Voices learn from my edits.** Every approval stores the machine draft beside what I actually sent (`app/edit_ledger.py`). The learning loop proposes small, bounded changes to a voice (`app/voice_learning.py`), and the optimiser scores candidates against held-out past edits and promotes the winner as an A/B challenger instead of overwriting the original (`app/voice_optimize.py`). Reply rates are shown with Wilson intervals, never a bare percentage (`app/voice_stats.py`).

## What I'd change

- **It is a local desktop app with one user.** State lives in JSON files in a per-user folder. That kept it simple and private, but it can't be shared or run on a schedule.
- **Outcomes depend on me.** Replies and bounces are marked by hand, so the stats are only as good as my discipline.
- **v2 fixes both.** Its successor, Panopticon (private for now), moves to a database and scheduled runs.

## Run it locally

Needs Python 3.11, 3.12 or 3.13.

```bash
git clone https://github.com/henryhorton19-web/Outreach-Wizzz-Ard.git outreach-wizard
cd outreach-wizard
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Try it offline, with no API keys and an invented profile:

```bash
WIZZARD_PROVIDER=stub WIZZARD_PROFILE_SOURCE=fixture WIZZARD_DATA_DIR=./demo-data python main.py
```

For real use, copy `engine/config_local.example.py` to `engine/config_local.py`, fill in your profile, start with `python main.py` and add an Anthropic or Gemini key in Settings. Keys are kept in the OS keyring, never in a file. Full setup: [docs/design/FIRST_TIME_SETUP.md](docs/design/FIRST_TIME_SETUP.md).

Run the tests the way CI does:

```bash
WIZZARD_PROVIDER=stub WIZZARD_NO_KEYRING=1 PYTHONPATH=. python -m pytest tests/ -q
```

Your profile, tuned voices, contact lists and drafts are git-ignored local state. Test fixtures use invented people and reserved `example.com` and `.test` domains.

## Licence

MIT. See [LICENSE](LICENSE).
