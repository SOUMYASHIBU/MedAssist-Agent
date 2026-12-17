# MedAssist - Cost analysis & Governance/Security: what was added and how to test it

> Prototype on synthetic data. Regex-based PHI detection and API-key RBAC are baselines, not production controls (see "Limits").

## 1. What was missing, and what changed

| Area | Before | Now |
|---|---|---|
| Cost | `LLMUsageRecord` model existed but nothing wrote to it, no migration, tokens discarded | Every LLM attempt metered (tokens, latency, status) per case/agent/model; pricing from config; per-case and daily budgets; admin reports |
| Data egress | Size check only | Prompt redaction/blocking of PHI+secrets, "no non-synthetic data to external LLM" policy, model allow-list, kill switch |
| Indirect injection | Input regex only | Instruction-like evidence is quarantined at ingest and withheld at retrieval |
| Output | Directive-language checks | + secret / new-identifier / prompt-leak checks |
| Audit | Business events, actor mostly `system`, editable | + who-accessed-what, denied attempts, hash chain (`/governance/audit-chain/verify`) |
| Hardening | Optional API keys | Admin-only ops endpoints, per-principal `/run` limit, body-size limit, security headers, docs off outside dev, fail-closed startup checks (dup/weak keys) |

## 2. Upgrade
```powershell
# backup first (copy medassist.db or pg_dump)
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt   # no new dependencies
cd backend
..\.venv\Scripts\alembic.exe upgrade head          # applies 0002 (safe if tables already exist)
```
SQLite dev DB made earlier by `AUTO_CREATE_TABLES` and never migrated: `alembic stamp 0001` first, then `upgrade head` (or delete the file).
Add the new variables from `backend/.env.example` to your `.env`.

## 3. Test method (do in order)

### Step 1 - Automated suite (no keys, no DB server)
```powershell
.\.venv\Scripts\python.exe -m pytest .\backend\tests -q
```
Expect 114 passed. New files: `test_costing.py`, `test_scanners.py`, `test_audit_chain.py`, `test_settings_validation.py`, `test_output_guardrail_governance.py`, `test_cost_governance_api.py`.

### Step 2 - Live, offline (mock LLM, priced so cost math is visible)
Set in `.env`: `LLM_PROVIDER=mock`, `LLM_INPUT_PRICE_PER_1M=1`, `LLM_OUTPUT_PRICE_PER_1M=2`, and three different keys of 24+ chars for `API_KEY`, `ADMIN_API_KEY`, `READ_ONLY_API_KEY`. Then:
```powershell
cd backend; ..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\uvicorn.exe app.main:app_factory --factory      # terminal 1
# terminal 2 (keys in env vars):
..\.venv\Scripts\python.exe scripts\verify_cost_governance.py --base-url http://localhost:8000
```
The script prints PASS/FAIL for ~26 checks: 413 on oversize body, 401/403 RBAC, posture without secrets, evidence-injection quarantine, per-agent cost, PII redaction audit (counts only), access/denial audit, audit chain valid, reviewer identity from key. Token source shows `estimated` for the mock.

### Step 3 - One real Groq call (proves provider-reported usage)
`LLM_PROVIDER=groq`, `GROQ_API_KEY`, `LLM_MODEL`, and the prices from Groq's current price page. Run the script again. Expect: `usage_source = provider` in `GET /usage/cases/{id}`, and a real cost. If a case shows `estimated` with a real provider, the server omitted `usage` - report it.

### Step 4 - Manual probes (each should behave as stated)
| Probe | Expected |
|---|---|
| Put `additional_context: "mail jane@x.org"` in a case, run it, `GET /audit/{id}` (admin) | event `llm_prompt_redacted`, counts only, no email text |
| `PHI_REDACTION_MODE=block`, same case | outcome `escalated` (policy violation) |
| Create patient with `"is_synthetic": false`, run with Groq | escalated, "Non-synthetic patient data may not be sent..." |
| `BUDGET_MAX_CALLS_PER_CASE=1`, run a case | escalated; audit `llm_budget_blocked`; usage shows 1 call |
| `BUDGET_DAILY_TOKENS=1000`, run 2 cases | 2nd escalated with zero calls; `GET /usage/budget` shows `exceeded` |
| `AI_RUNS_ENABLED=false`, POST `/run` | 503 `ai_disabled`, case stays `created` |
| `RUN_RATE_LIMIT_PER_MINUTE=1`, run twice quickly | 2nd gets 429 |
| Clinician key on `/usage/summary`, `/governance/status`, `/audit/{id}` | 403 |
| Edit an audit row in the DB (`UPDATE audit_logs SET actor='x' WHERE seq=5`), call `/governance/audit-chain/verify` | `valid:false`, `first_error.seq=5` |
| `APP_ENV=production` with empty/short/duplicate keys | server refuses to start with the reason |
| `APP_ENV=production` | `/docs` and `/openapi.json` return 404 |

### Step 5 - Before trusting real patient data (not covered here)
Names/addresses in free text are NOT detected by the regex redactor - add NER (e.g. Presidio). Rotate any key that was ever shared in a zip/chat. Add TLS, a secrets manager, SSO/OIDC identity, periodic export of the audit `head_hash` to write-once storage, retention policy, and a security review.

## 4. Limits (be aware)
* Cost uses configured prices; mock/usage-less providers produce *estimates* (~4 chars/token) and are labelled.
* Budgets are checked before each call, so one call can overshoot a limit slightly. The in-memory rate limiters are per process.
* The hash chain detects edits and mid-log deletions, not deletion of the newest rows or a DB admin who recomputes the chain - anchor `head_hash` externally.
* `/health` and `/` remain unauthenticated and show provider name.
* Verified here: SQLite and PostgreSQL 16 (migration, chain, aggregates, live server). Not verified: pgvector mode via Docker, and a live Groq call.
