# Outreach Wizard

[![ci](https://github.com/henryhorton19-web/outreach-wizard/actions/workflows/ci.yml/badge.svg)](https://github.com/henryhorton19-web/outreach-wizard/actions/workflows/ci.yml)

A desktop app I built for cold email. Give it a company and it researches it, finds the part of my background most relevant to that company, and drafts a short email built on what the research found. Each draft waits for me to approve it, and the app can't send email itself.

## What it did for me

I first built it during a growth equity internship to reach founders. That version turned up more than 10 live investment opportunities for the fund and doubled the number of founders I contacted each week. This repository is the rebuild, which I made to find a part-time job during my exchange year in Paris. An email it drafted got me my current role at an AI startup.

![Review queue with three drafts waiting for approval](docs/images/review-queue.png)
*The review queue, here running offline on made-up data.*

![Voice editor with a live preview](docs/images/voice-editor.png)
*The voice editor. A voice is a saved writing style: sentences I wrote, plus slots the model fills in for each company.*

## How it works

```mermaid
flowchart LR
    Targets[Companies: pasted, CSV or Excel tracker] --> Research[Research, with web search]
    Research --> Cache[(Research notes)]
    Cache --> Match[Pick the relevant experience]
    Match --> Compose[Draft, no web access]
    Compose --> Checks[Checks]
    Checks --> Review[Review queue]
    Review -->|I approve| Eml[Unsent email in my mail client]
    Eml --> Follow[Follow-ups and outcomes]
```

1. Research looks the company up on the web and saves structured notes: what it does, recent news, figures worth citing and likely contacts (`app/research.py`).
2. The app then picks which of my experiences fits best. A keyword match between the research notes and the subjects of my past work makes a shortlist of three, and one model call ranks them and explains the link. It can only choose from the shortlist (`app/link_matcher.py`).
3. A second model call writes the email from the notes and my profile, in the chosen voice (`app/compose.py`).
4. Checks flag any figure that isn't in the notes, phrases I've banned, openers that guess at the company's situation instead of citing a researched fact, and emails that run long. They add warnings, and I decide what to change (`engine/draft_engine.py`, `app/opener_check.py`).
5. When I approve, the app can check the address with Apollo, a contact-data service, if I've given it a key. It then saves an unsent email that opens in my mail client, and sets a due date for a follow-up, three days later by default. When it falls due, the app drafts it and it goes through the same approval (`app/followups.py`).
6. I mark replies and bounces myself. A reply stops the follow-ups. A bounce blocks that address, and the app prepares the same email for a new address: first another likely format of the same person's address, then the next person at the company. Each retry waits for my approval (`app/outcomes.py`).

More detail on each part: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Decisions and what went wrong: [docs/ENGINEERING.md](docs/ENGINEERING.md).

## Three decisions

Only the research step can search the web. The drafting step gets the research notes and my profile and nothing else, so facts about the company should come from the notes. The model can still make things up, so the checks compare every figure in the draft with the notes and flag any they can't find. Anything else it claims, I check when I review.

The app has no code for sending email. Approving a draft opens it in my own mail client, and I press send there. A do-not-contact list and a record of past emails stop me writing twice to the same person or to an address that bounced.

Voices learn from my edits. Each approval stores the app's draft next to what I sent (`app/edit_ledger.py`). From those pairs the app proposes changes to a voice's example sentences and rules, and scores each proposal on past edits it didn't learn from. The best one becomes a second version of the voice. New drafts are split between the two versions, and the new one replaces the original only if its reply rate is clearly higher (`app/voice_learning.py`, `app/voice_optimize.py`). The app shows every reply rate with a 95% confidence interval, so a voice that got 2 replies from 5 emails doesn't look better than it is (`app/voice_stats.py`).

## Its limits

It's a desktop app for one person, and it keeps its data in files on my machine. That made it simple and private, but it can't be shared, and it only works while the app is open. I also mark replies by hand, so the reply rates are only as good as my record-keeping, and one person's outreach takes a long time to produce enough replies to tell two voices apart. Its successor, [Panopticon](https://github.com/henryhorton19-web/panopticon-demo), is a job-search system with a database and scheduled runs.

## Run it

You need Python 3.11, 3.12 or 3.13.

```bash
git clone https://github.com/henryhorton19-web/outreach-wizard.git
cd outreach-wizard
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

To try it offline with no API keys and a made-up profile (the settings start with `WIZZARD_`, the app's working name):

```bash
WIZZARD_PROVIDER=stub WIZZARD_PROFILE_SOURCE=fixture WIZZARD_DATA_DIR=./demo-data python main.py
```

For real use, copy `engine/config_local.example.py` to `engine/config_local.py`, fill in your profile, start it with `python main.py`, and add an Anthropic or Gemini key in Settings. The app stores keys in your operating system's keychain. Full setup: [docs/design/FIRST_TIME_SETUP.md](docs/design/FIRST_TIME_SETUP.md).

To run the tests as CI does:

```bash
WIZZARD_PROVIDER=stub WIZZARD_NO_KEYRING=1 PYTHONPATH=. python -m pytest tests/ -q
```

Your profile, voices, contact lists and drafts stay on your machine and out of git. The tests use made-up people and `example.com` addresses.

## Licence

MIT. See [LICENSE](LICENSE).
