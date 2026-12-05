# Outreach Wizard: Architecture and System Design

This document details the software architecture, design trade-offs, and security boundaries of Outreach Wizard.

---

## 1. System Overview

Outreach Wizard is a desktop application designed for fact-grounded candidate outreach. It operates via a strict **two-stage architecture** that separates web research from email composition.

```mermaid
flowchart TD
    Target[Target Company / Name] --> Research[Stage 1: Research Engine]
    Research -->|Web Search & Verification| Cache[(Audit Cache JSON)]
    Cache --> LinkMatcher[Two-Stage Link Matcher]
    LinkMatcher -->|Domain Recall + Precision Reranker| Spec[Spec Assembly]
    Spec --> Pipeline[Pipeline Orchestrator]
    Pipeline --> Compose[Stage 2: Compose Engine]
    Compose -->|No Web Tools Allowed| Draft[Machine Draft]
    Draft --> Critique[Honesty Floor Critique]
    Critique --> Queue[Desktop Review Queue & Pipeline View]
    Queue -->|Manual Approval| Outbox[Approved .eml / EMLX]
    Outbox --> Followup[Follow-Up Cadence & Manual Outcomes]
```

---

## 2. The Two-Stage Pipeline Architecture

### Stage 1: Fact Research (`app/research.py`)
- **Responsibility:** Web search, domain resolution, identity anchor disambiguation, contact pattern resolution, and fact extraction.
- **Contract:** Produces a schema-validated, immutable JSON research cache file (`cache_<slug>.json`).
- **Security Scoping:** All external HTTP calls and web search interactions occur strictly within Stage 1. Once a research cache is written, no subsequent step invokes external web search tools.

### Stage 2: Fact-Grounded Composition (`app/compose.py`, `app/pipeline.py`)
- **Responsibility:** Executed by `app/pipeline.py` to assemble target specs, select relevant candidate experience anchors, invoke the LLM compose prompt, and run static honesty critiques.
- **Strict Fact Isolation:** The compose prompt is handed only the facts extracted into the research cache and the user's candidate profile. It is forbidden from fetching external data or generating unsourced numerical claims.

---

## 3. Dynamic Voice System & Two-Stage Link Matcher

### Voice Data Model (`app/models.py`, `app/seed_voices/`)
- Voices are fully editable JSON documents (`CustomVoice`) stored in the user data directory.
- Each voice configures greeting, optional opening (with raise-swap opener templates), body guidance, and closing blocks, alongside formality, warmth, directness, and proof density sliders.

### Two-Stage Candidate Link Resolution (`app/link_matcher.py`)
1. **Stage 1 (Recall):** Free, deterministic domain matcher (`engine.draft_engine.target_domains`) scores and narrows candidate experiences to a top 3 shortlist based on company what-they-do and situation read.
2. **Stage 2 (Precision):** A single LLM reranker evaluates the shortlist against the company's specific situation.
3. **Invariants & Safeguards:**
   - **Recall Cap:** The precision reranker can reorder or downgrade candidate links, but can never promote a link above what Stage 1 recall discovered.
   - **Confidence Floor:** Requires `MIN_CONFIDENCE = 0.55`; lower confidence claims degrade to `weak`.
   - **Graceful Fallback:** Provider errors or stub runs fall back to deterministic keyword matches rather than failing or inventing links.

---

## 4. Triage & Pipeline State Machine (`app/store.py`, `app/pipeline_view.py`, `app/outcomes.py`)

Every target progresses through a deterministic lifecycle state machine:

```
[ queued ] ──> [ drafted ] ──> [ approved ] ──> [ sent ] ──> [ replied | bounced | no_response ]
```

- **Read-First Pipeline Projection (`app/pipeline_view.py`):** Derives a 6-column Kanban board (`Researching`, `Drafted`, `Sent`, `Replied`, `Bounced`, `No response`) directly from existing state (`State` + `reply_state` + `pipeline_flag`), avoiding duplicate state machines.
- **Outbox Isolation:** Approved drafts are saved as `.eml` files into `outbox/` for sending via the local mail client. Internal metadata files remain isolated in `outbox_helper/`.

---

## 5. Security & Safety Model

1. **Host Header Allowlist:** The embedded FastAPI server enforces a strict host allowlist rejecting non-loopback IPv4/IPv6 headers.
2. **Keyring Integration:** Provider API keys are stored securely using the OS native keyring service (`keyring` library), avoiding plaintext key storage in config files.
3. **Plain Mail Files:** `.eml` drafts are built from the plain-text body. The HTML part is that same text, HTML-escaped (`app/apollo.py`), so a draft carries no scripts and no tracking pixels.
4. **Advisory Honesty Floor:** Static checks in `engine/draft_engine.py` flag unsourced figures, dashes, forbidden phrases, sign-offs and presumptuous openers. `app/validate.py` turns each into a reviewer note. Nothing blocks approval and nothing is rewritten silently.
5. **Job Persistence:** Batch draft jobs are persisted and can be resumed (`/api/draft/job/{job_id}/resume`). Each company is retried up to 3 times with exponential backoff.

---

## 6. Sourcing & Enrichment (`app/apollo.py`, `app/ingest.py`, `app/tracker.py`)

- **Bulk Apollo Enrichment (`app/apollo.py`):** Verifies contact email addresses in bulk via the Apollo API (`/api/apollo/verify`). Requires `reveal_personal_emails` passed strictly as a query parameter (not in the request body). Stages drafts as `.eml` files with `X-Unsent: 1` headers opened in compose mode via OS default handlers (`os.startfile` on Windows, `open` on macOS, `xdg-open` on Linux).
- **Ingestion Normalization (`app/ingest.py`):** Normalizes pasted target lists, CSV uploads, and Excel workbooks into a single internal target shape.
- **Tracker Integration (`app/tracker.py`):** Two-way synchronization with Excel `Outreach_Tracker.xlsx` workbooks. Reads target lists on ingest and writes sent rows back defensibly to the `Reach Out To` worksheet.

---

## 7. Self-Learning Voice System (`app/voice_learning.py`, `app/voice_optimize.py`, `app/voice_stats.py`, `app/edit_ledger.py`)

The self-learning voice framework implements a 4-layer preference learning architecture:

1. **Evidence Layer (`app/voice_stats.py`):** Computes Wilson score confidence intervals for reply and bounce rates per voice. Bounces are excluded from the reply-rate denominator (bounces represent dead addresses, not non-replies). Bare percentages are hidden below minimum sample size thresholds.
2. **Adaptive Few-Shot Layer (`app/edit_ledger.py`):** Captures raw before/after edit pairs at approve time as `(draft, approved)` JSONL records under `S.VOICE_EDITS_DIR`, calculating edit-distance effort scores and injecting rolling windows into compose prompts.
3. **Continuous Learning Loop (`app/voice_learning.py`):** Executes a `gather -> reflect -> clamp -> apply` cycle requiring at least 2 independent edits to trigger. Proposes bounded voice patches (style-slider deltas, notes, examples), clamping proposals through the honesty floor. Operates in 3 modes (`off`, `suggest`, `auto`). Modeled on PRELUDE/CIPHER interpretable preference learning.
4. **Batch Optimization (`app/voice_optimize.py`):** A GEPA-style batch optimizer running over a voice's entire accumulated edit corpus. Evaluates candidate patches against a held-out split of past edits via phrasing overlap metrics, promoting the winner as an A/B `challenger` voice rather than overwriting blind.

---

## 8. Follow-Up & Compliance (`app/followups.py`, `app/outcomes.py`, `app/suppression.py`)

- **Event-Driven Follow-Up Cadences (`app/followups.py`):** Approving an initial outreach email auto-enrolls the target in a follow-up sequence. Chains `due_at` timestamps from the original approval time using configurable per-step delay cadences (default `3-7-7`), capped.
- **Manual Outcomes & Escalation (`app/outcomes.py`):** The user marks each send replied, bounced, no response or awaiting (`POST /api/sent/{sent_id}/outcome`). A reply pauses the follow-up cadence. A bounce suppresses the dead address in `app/suppression.py` and stages (never sends) a redraft to the next contact rung, moving to a different person once the current person's address formats are spent. Marks are reversible.
- **Automated inbox reading was removed.** Commit 7e09a85 deleted `app/inbox.py`, `app/sweep.py`, the IMAP settings and the Triage tab. `app/detect.py`, a pure RFC 822 reply and bounce classifier with no I/O, remains and is covered by tests, but nothing in the app calls it today.
- **Suppression & Dedup (`app/suppression.py`):** Maintains a persistent do-not-contact list and archive-aware dedup to prevent re-queuing contacted or bounced addresses.

---

## 9. Cost Accounting (`app/cost.py`)

- **Real-Time Cost Meter (`app/cost.py`):** Accumulates session-level and per-draft token usage and dollar costs against a per-model price table in settings. Updates the in-app header cost meter in real time.

---

## 10. Self-Learning Voice: Edit-Grounded Template Induction (`app/exemplars.py`, `app/edit_align.py`, `app/template_induct.py`, `app/exemplar_voice.py`, `app/exemplar_guards.py`, `app/exemplar_replay.py`)

- **Authored vs. Tolerated Exemplar Corpus (`app/exemplars.py`):** Stores every approved email under `learning="exemplar"` voices in JSONL format, keeping company retrieval features and block maps. Authored emails (written from scratch in Turn 0) carry a permanent weight of 3.0, while tolerated machine drafts carry a weight of 1.0. Eviction is performed by value score rather than age. Deliberately outcome-free (no reply/bounce signal).
- **Blank-Box Authoring (`app/pipeline.py:author_blank`):** Turn 0 presents an empty draft (`machine_email = ""`) allowing the user to author the email from scratch without model involvement.
- **Edit Alignment & Classification (`app/edit_align.py`):** Uses `SequenceMatcher` to decompose diffs into `slot`, `structural`, or `register` edits and align text spans within block boundaries.
- **Template Induction Engine (`app/template_induct.py`):** Performs weighted progressive multi-sequence alignment over stored exemplars to induce `fixed` skeleton blocks and `ai` holes with inferred `fact_scope`.
- **Exemplar Prompt Injection (`app/compose.py`):** Dynamically retrieves `k` nearest exemplars by feature similarity and injects them into the system prompt as Few-Shot examples during generation.
- **Safety Guardrails (`app/exemplar_guards.py`):**
  - **Leak Guard:** Detects foreign company proper nouns in generated text.
  - **Novelty Guard:** Enforces n-gram overlap cap (default `0.72`) against recent sent emails.
  - **Effort Freeze Detector:** Triggers `frozen = True` if user edit effort rises continuously over 4 consecutive turns.
- **Replay Evaluation Harness (`app/exemplar_replay.py`):** Evaluates template-assisted effort reduction over baseline. Exposed via `GET /api/voices/{voice_id}/exemplar/replay`.


---

## 11. Target Sourcing (`app/sourcing/`)

- **Find new targets** runs a sourcing job (`app/sourcing/research_job.py`) that harvests candidate companies, screens them against gates and an exclusion list (`app/sourcing/gates.py`, `app/sourcing/exclude.py`), and queues the survivors.
- Only the grounded web search harvester (`app/sourcing/harvest/grounded_search.py`) is registered. The tech.eu and France Invest adapters are kept but unregistered, because they return hardcoded rows rather than live results.

---

## 12. Integrations

| Service | Used for |
|---|---|
| Google Gemini (`google-genai`) | default provider: research with Google Search grounding, and drafting |
| Anthropic API | optional provider: research with the web search tool, and drafting |
| Apollo | bulk contact verification at approval, when a key is set |
| OS keyring | API key storage, never a file |

No email is sent by the app. Approved drafts are `.eml` files opened in the user's own mail client.

---

## 13. What Is Not in This Repo

The personal profile (`engine/config_local.py`), the tuned voices, contact lists, staged email bodies and the contacted-exclusion set are git-ignored local state under the per-user data directory. Test fixtures use invented people and reserved `example.com` and `.test` domains. No credentials are committed.
