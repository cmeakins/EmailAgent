# Email Intelligence Agent (EIA) — Product Requirements Document

---

## 1. Overview

The Email Intelligence Agent (EIA) is a local, privacy-conscious system that processes a user's email inboxes, surfaces what matters, and reduces inbox clutter — without requiring ongoing manual management.

The system is built for a single user managing multiple email accounts, with one overriding priority:

> **Never miss an income or opportunity email.** Everything else is secondary.

Opportunity-class email detection is guaranteed by deterministic rules — not by an LLM. LLMs handle noise reduction, categorization, and long-tail edge cases. If all LLMs were removed tomorrow, every interview request, recruiter email, contract, and payment notification would still surface.

---

## 2. Goals

### Primary Goals
- Surface all opportunity-class and bill emails reliably, using rules as the safety guarantee
- Automatically remove marketing, social, and promotional noise from the active inbox
- Extract individual job postings from job-board digest emails into a dedicated, searchable view
- Provide a dashboard with full visibility and one-click control over agent decisions

### Secondary Goals
- Learn from user corrections so manual review burden decreases over time
- Surface bills from a shared inbox without modifying that inbox
- Provide a unified Needs Attention view across all accounts

---

## 3. Non-Goals (V1)
- Full email client replacement
- Mobile app
- Multi-user support
- Real-time push processing (hourly polling is sufficient)
- Perfect classification accuracy at launch — the system improves over time with feedback

---

## 4. Core Concepts

### 4.1 Account Modes

Each linked account operates in one of two modes:

**`managed`** — Full triage. The agent classifies, archives, trashes, labels, and learns from feedback.
Applies to: primary Gmail, two business accounts.

**`notify_only`** — The agent is invisible inside Gmail. No labels added, no archiving, no trash, no modifications of any kind. Only Tier 1 bill-detection rules run. Matching emails are surfaced in the dashboard but Gmail is never touched.
Applies to: shared inbox with partner.

### 4.2 Classification

Each email gets two independent fields:

**Category:**
| Value | Meaning |
|---|---|
| `OPPORTUNITY` | Interview requests, recruiter outreach, freelance inquiries, contract/payment notifications |
| `BILL` | Utility bills, insurance, mortgage, credit cards — primary target for notify-only accounts |
| `IMPORTANT` | Meaningful personal or professional communication, not opportunity-class |
| `LOW_PRIORITY` | Newsletters, minor notifications, non-urgent correspondence |
| `JUNK` | Marketing, promotions, social notifications, job-board digests, spam |

**Review State:**
| Value | Meaning |
|---|---|
| `auto` | Agent acted with high confidence, no user review required |
| `needs_review` | Low confidence or tier disagreement — held for batch review |
| `user_confirmed` | User explicitly confirmed the classification |

### 4.3 Action Types
- `NO_ACTION`
- `LABEL`
- `ARCHIVE`
- `MARK_READ`
- `TRASH`
- `ESCALATE_TO_USER` — forced for all notify-only accounts
- `EXTRACT_JOBS` — for job-board digests when hunting mode is on

### 4.4 System Principles
- **Rules carry the safety guarantee.** Opportunity and bill detection are deterministic. No LLM call can suppress an opportunity email.
- **LLMs handle everything else.** Noise reduction, general categorization, long-tail opportunity detection.
- **Per-account mode controls what the agent may write.** No writes to notify-only accounts, enforced at the action engine layer.
- **Feedback shrinks the review burden over time.** Expect more hand-holding in weeks 1–3; less after that.

---

## 5. System Architecture

### 5.1 Four-Tier Cascade

```
Incoming email
      │
      ▼
┌─────────────────────────────────────────────┐
│ Tier 1 — Rules Engine                       │
│                                             │
│  Opportunity rules → OPPORTUNITY (surface)  │
│  Bill rules → BILL (surface, notify-only)   │
│  Noise patterns → JUNK candidate            │
│  No match → pass through                   │
└─────────────────────────────────────────────┘
      │ unmatched
      ▼
┌─────────────────────────────────────────────┐
│ Tier 2 — Local LLM (Qwen3 via Ollama)       │
│                                             │
│  Outputs: category, confidence, reasoning   │
│  Flags possible OPPORTUNITY for Tier 3      │
└─────────────────────────────────────────────┘
      │ escalate when:
      │  · confidence < 0.75
      │  · category == OPPORTUNITY
      │  · Tier 1 / Tier 2 disagree
      │  · 5% random audit sample
      ▼
┌─────────────────────────────────────────────┐
│ Tier 3 — Claude API (second opinion)        │
│                                             │
│  Confirms or overrides Tier 2               │
│  Excluded: banks, healthcare, contacts      │
└─────────────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────────────┐
│ Decision Policy + Action Engine             │
│                                             │
│  Checks account mode before any Gmail write │
│  Logs every decision to decision_log        │
└─────────────────────────────────────────────┘
```

### 5.2 Components

1. **Email Ingestion Layer** — Gmail API per account. Fetches emails since `last_synced_at` using server-side `q=` filtering. For notify-only accounts, applies a bill-detection pre-filter before any email reaches the local database.
2. **Rules Engine** — Deterministic filters for opportunity-class, bill detection, and known noise patterns. User-editable from the dashboard.
3. **Local LLM Engine** — Qwen3 8B/14B via Ollama. Classification, confidence scoring, reasoning. Also handles structured job extraction from digest HTML.
4. **Claude API Engine** — Second-opinion calls only. Excluded senders: banks/financial institutions, healthcare providers, known personal contacts.
5. **Job Extractor** — Parses job-board digest HTML using per-sender parsers. Falls back to local LLM for unknown senders. Stores individual postings to `jobs` table, deduplicates across boards, then trashes the original digest.
6. **Decision Policy Engine** — Combines tier outputs, applies per-account mode constraints, determines final action.
7. **Action Engine** — Executes Gmail API writes. Refuses any write to `notify_only` accounts. Logs every decision.
8. **Feedback System** — Batched review panel. Records corrections, promotes senders to Tier 1 rules after repeated confirmations.
9. **Notification Service** — Included, disabled by default. Fires on confirmed OPPORTUNITY emails. Delivered via self-hosted ntfy.sh. Target: SMS.
10. **Scheduler** — APScheduler embedded in the FastAPI application. Default: 60-minute sync per account. No host-level cron or daemon required. Restarts cleanly with the container.
11. **Dashboard** — Human-in-the-loop control panel.

---

## 6. User Experience

### 6.1 Dashboard Layout

**Unified across all accounts:**
- **Needs Attention** — OPPORTUNITY and BILL emails from every account in one place. Primary view.

**Per-account (with account switcher):**
- **Needs Review** — Low-confidence or disagreement cases held for batch triage
- **Processed** — Recent agent actions with reasoning chain and undo link (14-day window)
- **Newsletters** — Auto-archived newsletter feed, chronological, searchable. Unread entries auto-trash after 90 days.
- **Jobs** — Extracted job postings. Filter by title, company, board. Status: New / Interested / Applied / Dismissed.
- **Sender Rules** — User-editable rule set that feeds Tier 1. Add, remove, or override any sender/domain/pattern.

**Settings:**
- Account management (add, remove, set mode, configure polling cadence)
- Currently job-hunting toggle (gates the job extraction feature)
- Notification settings (enable SMS, configure ntfy endpoint)
- Unsubscribe queue (batch-approve pending unsubscribes)

### 6.2 Per-Email Action Buttons

Five actions, deliberately minimal:

| Button | What it does |
|---|---|
| **This is junk** | Trash + train as JUNK |
| **This is important** | Surface louder + train as IMPORTANT |
| **Move to category** | Recategorize without committing a sender-level rule |
| **Unsubscribe** | Queue sender for the batch unsubscribe review |
| **This is opportunity** | Escalate to OPPORTUNITY + offer to add sender to opportunity rules |

Sender-level rules ("always treat this sender as X") are managed in the Sender Rules view — not per-email. This keeps the email view uncluttered.

### 6.3 Batch Review Panel

Triggered once daily or weekly (user-configurable). Shows N agent decisions, each with:
- Sender, subject, snippet
- What each tier classified
- Action taken
- **Correct / Incorrect** toggle
- **Undo** button (within 14-day window)

Corrections feed directly into sender policies and threshold calibration.

### 6.4 Jobs View

A feed of extracted postings — not email threads. Each entry shows:
- Job title, company, location, salary (if parsed)
- Source board (LinkedIn, Indeed, Glassdoor, etc.)
- Date first seen
- Link to original posting
- Status buttons: Interested / Dismissed / Applied

Duplicate postings (same role across multiple boards) are merged into one entry.

---

## 7. Functional Requirements

### 7.1 Email Ingestion
- Fetch emails per account using Gmail API with `q=after:{last_synced_at}` parameter
- `message_id` uniqueness constraint enforces idempotency — double-processing is impossible
- Notify-only accounts: `q=` pre-filter restricts fetched emails to bill-matching criteria before anything reaches the local database
- APScheduler fires every 60 minutes per account by default; interval is configurable per account
- Dashboard "Sync now" button triggers the same code path on-demand
- OAuth2 token refresh is transparent; auth errors are surfaced in the dashboard

### 7.2 Tier 1 — Rules Engine

**Opportunity rules** (hardcoded starting set, user-editable from dashboard):

| Signal | Detection |
|---|---|
| Calendar invites | `Content-Type: text/calendar` or `.ics` attachment |
| Contract / signing | `docusign.net`, `hellosign.com`, `pandadoc.com`, `dropboxsign.com` |
| Payments | `stripe.com`, `paypal.com`, `wise.com`, `square.com`, `mercury.com` |
| ATS / recruiting platforms | `lever.co`, `greenhouse.io`, `myworkdayjobs.com`, `breezy.hr`, `ashbyhq.com`, `rippling.com`, `icims.com` |
| LinkedIn real outreach | Sender `@linkedin.com` + subject matches `InMail\|sent you a message\|wants to connect` (not job-digest pattern) |
| Active reply threads | `In-Reply-To` or `References` header matches a message the user sent |
| Known contacts | Sender email found in Gmail contacts |
| Opportunity keywords | Subject matches `\b(interview\|availability\|schedule\|next steps\|offer letter\|contract\|rate\|proposal\|freelance\|project\|role\|position)\b` AND sender domain not in known-noise list |

**Bill rules** (notify-only accounts):
- Known biller sender domains — user configures initial list (utilities, mortgage servicer, insurance, credit cards)
- Subject keywords: `bill|payment due|invoice|statement|amount due|auto.?pay|minimum payment`
- PDF attachment with filename matching `statement|invoice|bill`

**Noise rules** (hardcoded starting set, user-editable):
- Job-board digest patterns: LinkedIn `job-alert|jobs-you-may-like`, Indeed `jobalert`, Glassdoor `jobalert`
- `List-Unsubscribe` header present + sender in known marketing domain list
- Known social notification domains: `facebookmail.com`, `notifications.instagram.com`, `mail.x.com`, etc.

### 7.3 Tier 2 — Local LLM (Qwen3 via Ollama)

**Input per email:**
- `from`, `subject`, `body_snippet` (500 chars max), `has_attachment` (bool)

**Output:**
- `category` — OPPORTUNITY / IMPORTANT / LOW_PRIORITY / JUNK
- `confidence` — float 0–1
- `reasoning` — one sentence
- `suggested_action`

**Escalate to Tier 3 when:**
- `confidence < 0.75`
- `category == OPPORTUNITY` (always get a second opinion on opportunity calls)
- Tier 1 and Tier 2 disagree on category
- 5% random audit sample (for calibration)

### 7.4 Tier 3 — Claude API

Same input format as Tier 2. Called only when Tier 2 escalates.

**Never called for:**
- Senders matching known bank / financial institution domains
- Senders matching known healthcare domains (providers, insurance, pharmacy)
- Senders found in the user's Gmail contacts

Output: confirmed or overridden category, confidence, reasoning, and suggested action.

### 7.5 Decision Policy

| Condition | Action |
|---|---|
| Account is `notify_only` | Always `ESCALATE_TO_USER`; no Gmail writes |
| Any tier classifies as OPPORTUNITY | Surface to Needs Attention; auto-trash is explicitly prohibited |
| Tier 1 + Tier 2 both classify as JUNK | `TRASH` immediately |
| Tier 2 alone classifies as JUNK (no Tier 1 match) | Log to `needs_review` for batch confirmation |
| Any tier disagreement | `needs_review` state; hold for batch triage |

### 7.6 Action Engine

Supported Gmail actions: label, archive, mark as read, trash.

The action engine checks `account.mode` before every Gmail write. Any write to a `notify_only` account is blocked at this layer — not by policy, by code.

Every executed action is written to `decision_log` with the full reasoning chain.

### 7.7 Job Extraction

**Triggered when:** sender matches a known job-board digest pattern AND `account.job_hunting == true`.

**Process:**
1. Fetch full HTML body of the digest email
2. Run per-sender deterministic HTML parser to extract job postings
3. Fall back to local LLM structured extraction for unknown senders
4. For each posting: check `jobs` table for duplicate by normalized `(title, company)` or posting URL — skip if exists
5. Insert new postings with `status = new`
6. Trash the original digest email

**When `job_hunting == false`:** digest emails are auto-trashed without parsing.

### 7.8 Noise Handling by Category

| Category | Default action |
|---|---|
| Marketing / promotions | Auto-trash |
| Newsletters | Auto-archive on arrival (skip inbox + `Newsletters` label). Browsable in dashboard. Auto-trash unread after 90 days. |
| Job-board digests | Extract postings → trash digest (when job_hunting=true); otherwise auto-trash |
| Social media notifications | Auto-trash |
| Receipts / order confirmations | Mark as read + archive after 30 days |
| Account / security notifications | Archive after 7 days |

### 7.9 Feedback System

- Batch review panel fires once daily or weekly (user-configured)
- User marks decisions as correct or incorrect
- Incorrect decisions update the relevant sender policy
- After 3+ user corrections pointing the same direction for a sender: system auto-promotes the sender to a Tier 1 rule (whitelist or blacklist) — user is notified
- Confidence threshold calibration: tracked per-category over a 30-day rolling window

### 7.10 Notifications

Feature is **included but disabled by default.**

When enabled:
- Fires when an OPPORTUNITY-class email is confirmed by the cascade
- Delivery: self-hosted ntfy.sh instance (same homelab server)
- Target: SMS push to user's phone via ntfy
- Cooldown: maximum 1 notification per 15 minutes to prevent alert fatigue
- Enable/configure from dashboard settings

### 7.11 Unsubscribe Queue

- User clicks "Unsubscribe" on an email → sender queued for review
- Dashboard surfaces a weekly "Unsubscribe from these N senders" batch approval
- On approval: system uses `List-Unsubscribe` header to request removal (POST method preferred over mailto)
- **Auto-unsubscription without user approval is explicitly prohibited**

---

## 8. Data Model

### `accounts`
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `email_address` | text | unique |
| `display_name` | text | |
| `provider` | text | `gmail` |
| `mode` | text | `managed` \| `notify_only` |
| `job_hunting` | bool | gates job extraction |
| `polling_interval_minutes` | int | default 60 |
| `last_synced_at` | timestamp | updated per sync |
| `oauth_token` | text | encrypted at rest |

### `emails`
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `account_id` | uuid | FK → accounts |
| `message_id` | text | unique per account |
| `thread_id` | text | |
| `sender_email` | text | |
| `sender_name` | text | |
| `subject` | text | |
| `body_snippet` | text | 500 chars max |
| `has_attachment` | bool | |
| `received_at` | timestamp | |
| `gmail_labels` | json | |
| `category` | text | |
| `review_state` | text | `auto` \| `needs_review` \| `user_confirmed` |

### `classifications`
| Field | Type | Notes |
|---|---|---|
| `email_id` | uuid | FK → emails |
| `tier1_match` | text | rule name or null |
| `tier2_category` | text | |
| `tier2_confidence` | float | |
| `tier2_reasoning` | text | |
| `tier3_category` | text | null if not called |
| `tier3_confidence` | float | null if not called |
| `final_category` | text | |

### `actions`
| Field | Type | Notes |
|---|---|---|
| `email_id` | uuid | FK → emails |
| `suggested_action` | text | |
| `actual_action` | text | |
| `executed_by` | text | `system` \| `user` |
| `executed_at` | timestamp | |

### `decision_log`
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `email_id` | uuid | FK → emails |
| `account_id` | uuid | FK → accounts |
| `rules_fired` | json | array of rule names |
| `tier2_output` | json | full Tier 2 response |
| `tier3_output` | json | full Tier 3 response, or null |
| `final_action` | text | |
| `undo_token` | text | null if action is irreversible |
| `created_at` | timestamp | |
| `purge_at` | timestamp | `created_at + 14 days` — enforced by scheduled purge job |

### `sender_policies`
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `account_id` | uuid | FK → accounts |
| `sender_pattern` | text | email address or domain glob |
| `category_override` | text | null = no override |
| `never_trash` | bool | |
| `always_archive` | bool | |
| `is_tier1_rule` | bool | promoted from user feedback |
| `confirmed_count` | int | user confirmations supporting this policy |

### `jobs`
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `account_id` | uuid | FK → accounts |
| `source_email_id` | uuid | FK → emails |
| `title` | text | |
| `title_normalized` | text | lowercased, stripped for dedup |
| `company` | text | |
| `company_normalized` | text | |
| `location` | text | |
| `salary` | text | raw string if parseable |
| `posting_url` | text | |
| `source_board` | text | `linkedin` \| `indeed` \| `glassdoor` \| etc. |
| `status` | text | `new` \| `interested` \| `applied` \| `dismissed` |
| `first_seen_at` | timestamp | |

### `feedback`
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `email_id` | uuid | FK → emails |
| `decision_log_id` | uuid | FK → decision_log |
| `user_decision` | text | `correct` \| `incorrect` |
| `correction_category` | text | null if correct |
| `created_at` | timestamp | |

---

## 9. Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI |
| Local LLM | Ollama — Qwen3 8B or 14B |
| Cloud LLM | Anthropic Claude API (Sonnet) |
| Database | SQLite (MVP) → PostgreSQL (future) |
| Frontend | Jinja2 templates + HTMX |
| Scheduler | APScheduler (embedded in FastAPI) |
| Notifications | Self-hosted ntfy.sh |
| Infrastructure | Docker Compose, local homelab |

---

## 10. Safety & Trust

### Opportunity class is inviolable
Any email classified as OPPORTUNITY by any tier must surface to Needs Attention. Auto-archive and auto-trash are prohibited for OPPORTUNITY emails regardless of any other rule.

### Per-account mode enforcement
The action engine checks `account.mode` before every Gmail write. `notify_only` accounts receive zero writes — no labels, no archiving, no trash. This is enforced in code, not configuration.

### Privacy exclusions from Claude API
The following are never sent to Claude:
- Emails from bank / financial institution sender domains
- Emails from healthcare sender domains (providers, insurance, pharmacy)
- Emails from senders in the user's Gmail contacts

### Auto-trash gate
Automatic trash requires **both** Tier 1 (rules) and Tier 2 (local LLM) to independently classify an email as JUNK. A single-tier JUNK classification routes to `needs_review` for batch confirmation.

### Decision transparency and recovery
- Every agent action is written to `decision_log` with the full reasoning chain (rules fired, tier outputs, final action, undo token)
- Entries are auto-purged after 14 days
- Within the 14-day window, any action can be undone from the dashboard in one click
- Gmail's 30-day trash retention serves as the backstop beyond 14 days

### Shared inbox ethics
The notify-only account uses Gmail server-side `q=` filtering to pre-restrict what is fetched. Non-bill emails from that account never enter the local database. The agent's presence in that inbox is invisible.

### No auto-unsubscribe
The system queues unsubscribe candidates and surfaces them for user batch-approval. It never clicks a `List-Unsubscribe` link without explicit user instruction.

---

## 11. MVP Scope

### Included
- Primary Gmail account (managed mode)
- Four-tier cascade: rule engine + Qwen3 + Claude API
- Dashboard-editable Tier 1 rule set
- Job extraction feature with job-hunting toggle
- Dashboard: Needs Attention, Needs Review, Processed, Newsletters, Jobs, Sender Rules
- Actions: label, archive, mark-as-read, trash
- Batch review panel (active training)
- Decision log with 14-day TTL and one-click undo
- Unsubscribe queue (batch-approval only)
- APScheduler hourly polling + "Sync now" button
- Notification service via self-hosted ntfy.sh (disabled by default)
- SQLite database

### Not Included in MVP
- Additional accounts (schema is multi-account ready; UI deferred)
- Permanent deletion (system trashes only; Gmail auto-deletes after 30 days)
- Multi-user support
- Mobile app
- Real-time push via Gmail Pub/Sub

---

## 12. Future Enhancements
- Activate additional accounts (notify-only shared inbox, two business accounts)
- Multi-model routing: lightweight model for obvious cases, full model for edge cases
- Vector memory for semantic sender/topic learning
- Calendar integration: detect interview scheduling, surface conflicts
- Task integration: convert action-required emails into tasks
- Real-time Gmail Pub/Sub processing (replace polling)
- Financial tracking from receipt and bill data
- Analytics dashboard: classification accuracy over time, time-saved estimates
- n8n integration for downstream automation (e.g., bill detected → log to spreadsheet, job marked Interested → create task)

---

## 13. Success Metrics
- **Opportunity recall** — target: zero user-reported missed interviews or inquiries after 30 days
- **Classification correction rate** — how often the user marks a decision as incorrect; should decrease week-over-week
- **Inbox size reduction** — measurable reduction in primary inbox unread count within the first week
- **Needs Attention signal quality** — ratio of OPPORTUNITY/BILL to noise; target >80% signal within 30 days
- **Active review engagement** — user engages with the batch review panel at least weekly in the first month; sustained engagement indicates trust

---

## 14. Open Questions
- **SMS notification provider** — ntfy.sh is chosen; SMS delivery method (ntfy → phone push vs. actual SMS gateway) TBD at implementation
- **Newsletter TTL basis** — purge after 90 days from `received_at`, or 90 days from last time the Newsletters view was opened? Age-based is simpler for MVP.
- **Job listing staleness** — when should Jobs entries auto-dismiss? Candidates: 30 days after first seen, or when the posting URL returns 404
- **Batch review cadence** — daily or weekly; expose as a user setting from day one
- **Claude model tier** — Sonnet is the default second-opinion model; Haiku is faster/cheaper, Opus is more capable. Revisit after seeing real escalation volume.
- **Receipts retention** — mark-as-read + archive after 30 days; confirm whether subscription renewals and shipping notifications follow the same policy
