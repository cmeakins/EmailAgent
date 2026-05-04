# Email Intelligence Agent — CLAUDE.md

Full product spec: `EmailAgent_PRD.md`

## What this project is

A personal, single-user email triage system for Gmail. It surfaces opportunity-class emails (interview requests, recruiter outreach, contracts, payments) reliably using deterministic rules, and reduces inbox noise using a local LLM + Claude cascade. Runs on a home server via Docker Compose.

**The one rule that overrides everything else:** no email classified as `OPPORTUNITY` may ever be auto-trashed. The rules engine carries this guarantee — not the LLM.

---

## Architecture: Four-Tier Cascade

```
Incoming email
  → [Tier 1] Rules engine       — deterministic, user-editable, safety guarantee
  → [Tier 2] Qwen3 via Ollama   — local LLM, handles the bulk
  → [Tier 3] Claude API         — second opinion on ambiguous/opportunity-adjacent cases
  → Action engine               — executes Gmail writes, logs every decision
```

**Per-account modes** (enforced in `app/actions/engine.py`, not policy):
- `managed` — full triage (primary Gmail, business accounts)
- `notify_only` — zero Gmail writes; only surfaces bills to dashboard (shared inbox)

---

## Build status

### Done — do not rewrite
| File | Status |
|---|---|
| `app/db/models.py` | Complete — all 8 tables, correct constraints |
| `app/db/database.py` | Complete |
| `app/config.py` | Complete |
| `app/main.py` | Complete |
| `app/scheduler.py` | Complete — APScheduler wired, hourly sync + 14-day log purge |
| `app/rules/engine.py` | Complete — all Tier 1 rules, sender policy overrides, auto-trash gate |
| `app/classification/local_llm.py` | Complete — Ollama integration |
| `app/classification/claude.py` | Complete — Anthropic integration with privacy exclusions |
| `app/actions/engine.py` | Complete — Gmail writes, opportunity override, undo, decision logging |
| `app/notifications/ntfy.py` | Complete — ntfy.sh integration with cooldown |
| `app/feedback/processor.py` | Complete — feedback recording, sender promotion at 3 confirmations |
| `app/dashboard/routes.py` | Complete — all routes stubbed and wired |
| `templates/` | Complete — all 8 dashboard views |
| `static/style.css` | Complete |

### Needs building — `NotImplementedError` stubs
| File | What to build | Best agent |
|---|---|---|
| `app/ingestion/gmail.py` | Gmail OAuth2 flow, token storage/refresh, fetch emails, label/archive/trash/mark-read/untrash, contacts fetch | `backend-engineer` |
| `app/extraction/jobs.py` | Per-sender HTML parsers (LinkedIn, Indeed, Glassdoor), LLM fallback extractor, dedupe logic | `backend-engineer` |
| `app/rules/engine.py` — `_is_reply_to_user_thread` | Check `In-Reply-To`/`References` headers against sent messages | `backend-engineer` |
| `app/rules/engine.py` — `_is_known_contact` | Load contacts from Gmail API or cached contacts table | `backend-engineer` |

### Needs building — missing routes
| What | File | Best agent |
|---|---|---|
| `DELETE /rules/{id}` | `app/dashboard/routes.py` | `backend-engineer` |
| `POST /rules` (add rule) | `app/dashboard/routes.py` | `backend-engineer` |
| `POST /accounts/{id}/job-hunting` toggle | `app/dashboard/routes.py` | `backend-engineer` |
| `POST /settings/notifications` | `app/dashboard/routes.py` | `backend-engineer` |
| `GET /accounts/add` + OAuth initiation | `app/dashboard/routes.py` | `backend-engineer` |
| Gmail OAuth callback (`/auth/callback`) | new `app/auth/` module | `backend-engineer` |

---

## Agent assignments by area

| Task | Agent |
|---|---|
| Gmail API integration, OAuth2, HTTP clients | `backend-engineer` |
| Job extraction HTML parsing | `backend-engineer` |
| New dashboard routes or API endpoints | `backend-engineer` |
| HTMX interactions, template layout, CSS | `frontend-engineer` |
| Schema changes, migrations, query optimization | `database-architect` |
| Docker, CI/CD, deployment to home server | `devops-engineer` |
| Test strategy, integration tests, E2E tests | `qa-engineer` |
| LLM prompt tuning, classification accuracy | `backend-engineer` |
| PRD updates, feature decisions | discuss with user first |

---

## Key conventions

**Models (`app/db/models.py`)**
- UUID primary keys (`uuid.UUID`, stored as VARCHAR in SQLite)
- JSON fields (e.g. `gmail_labels`, `rules_fired`) stored as `str`, deserialized via helper methods on the model class
- `DecisionLog.purge_at` is set to `created_at + 14 days` at creation — a scheduled job in `scheduler.py` cleans these up daily

**Action engine (`app/actions/engine.py`)**
- Always check `account.mode` before any Gmail write — `notify_only` accounts must never be modified
- OPPORTUNITY emails must never be trashed, regardless of rule output — this override lives in `ActionEngine.execute()`
- Every executed action is written to `decision_log` with full tier outputs and an `undo_token` for reversible actions

**Rules engine (`app/rules/engine.py`)**
- Tier 1 rules are the safety guarantee — they run before any LLM call
- User-defined `SenderPolicy` rows override all hardcoded rules (checked first)
- `CLAUDE_EXCLUDED_DOMAINS` in `classification/claude.py` lists domains never sent to the Claude API (banks, healthcare) — update this list when adding financial/healthcare senders

**Scheduler (`app/scheduler.py`)**
- `sync_all_accounts()` is the entry point for all email processing
- `sync_account()` orchestrates the full cascade for a single account
- Both are also callable on-demand via `POST /sync` in the dashboard

**Templates**
- All use Jinja2 + HTMX
- HTMX actions target the individual card (`id="email-{id}"`) and swap `outerHTML` — the card disappears from the list after an action, no page reload needed
- `active` variable passed to every template context controls nav highlighting

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI |
| ORM | SQLModel (SQLAlchemy + Pydantic) |
| Database | SQLite (file at `data/emailagent.db`) |
| Local LLM | Ollama — Qwen3 8B/14B (`app/classification/local_llm.py`) |
| Cloud LLM | Anthropic Claude Sonnet (`app/classification/claude.py`) |
| Scheduler | APScheduler, embedded in FastAPI lifespan |
| Frontend | Jinja2 templates + HTMX |
| Notifications | Self-hosted ntfy.sh |
| Deployment | Docker Compose, Ubuntu home server |

---

## Running locally (without Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in values
uvicorn app.main:app --reload
```

App runs at `http://localhost:8000`. SQLite DB is created automatically at `data/emailagent.db` on first run.

## Deploying to the home server

```bash
# On server
git pull
docker compose up -d --build
docker compose logs -f
```

---

## What's intentionally out of scope (do not add)

- Multi-user support
- Mobile app
- Real-time Gmail Pub/Sub (polling is sufficient)
- Auto-permanent-deletion (system trashes only; Gmail handles 30-day purge)
- Auto-unsubscribe without user approval
