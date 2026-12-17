# MedAssist — Multi-Agent Clinical Decision Support (Backend Prototype)

> "From fragmented data → to evidence → to intelligent recommendations → with human oversight."

## 21. Healthcare safety disclaimer (read first)
MedAssist is a **decision-support prototype**, **not a medical device**, and **not an autonomous diagnosis/treatment system**. It uses **synthetic / demonstration data only**. Its "evidence" corpus is **DEMONSTRATION DOCUMENTs** written for software testing, **not real publications or guidelines**. Risk rules are **DEMONSTRATION RULES**; **no VALIDATED CLINICAL RULES** exist in this code base. Never use it with real patient data or for patient care. The clinician is always the final decision-maker.

## 1. Overview
FastAPI backend that runs a structured clinical case through a LangGraph multi-agent workflow with guardrails, validation, audit trail and human-in-the-loop review. The whole workflow runs **offline** with a deterministic `MockLLMProvider` and a local document index. The frontend (Streamlit in the target diagram) is out of scope for now.

## 2–3. Architecture and data flow
Modular monolith: `FastAPI → services → LangGraph → agents → tools/services → repositories → PostgreSQL`.

```
POST /clinical-cases/{id}/run
 input_guardrail ──reject──▶ reject ─▶ END
   ▼
 gateway (AI gateway preflight) ▶ supervisor (plan) ▶ data_agent ▶ research_agent ▶ domain_agent
   ▼
 reasoning_agent ▶ risk_agent ▶ validation_agent
   ├─ valid ─▶ communication_agent ▶ output_guardrail ─pass─▶ human_review_gate ▶ END (awaiting_review)
   ├─ invalid, attempts left ─▶ regenerate ─▶ reasoning_agent
   └─ invalid / agent failure / output guardrail fail ─▶ escalate ▶ END (escalated)
POST /reviews/{case_id}  approve | modify | reject  (clinician decision, stored + audited)
```
Design choices worth knowing:
* **Order differs slightly from the diagram**: the Output Guardrail runs *after* the Communication Agent because it must check the clinician-facing text.
* **Research failure is non-fatal**: retrieval errors degrade to empty evidence + warning; Validation then flags it. Data/Reasoning/Communication failures escalate.
* **Prototype policy**: *every* output requires human review (`requires_human_review=true`), regardless of validation result.
* **Supervisor** only orchestrates (plan, failure/validation routing). Clinical logic stays in agents/tools.
* **Mock LLM**: reads the same structured JSON payload a real model would receive and restates patient data + retrieved excerpts. It performs **no clinical reasoning**; outputs are tagged `generated_by: mock`.

## 4. Folder structure
```
backend/app/{api,core,schemas,database/{models,repositories},services,agents,workflows,guardrails,retrieval,tools,integrations,llm,prompts}
backend/{tests/{unit,integration,api},alembic,requirements.txt,.env.example}
data/{synthetic_patients,medical_documents,sample_cases}   scripts/   docker/   docker-compose.yml
```
`app/dependencies.py` is the composition root (builds services/workflow per request around one DB session).

## 5–7. Installation, venv, environment
```bash
python3.11 -m venv .venv && source .venv/bin/activate      # Python 3.11+
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env                        # edit if needed; no secrets are required for mock mode
```
Key variables: `DATABASE_URL`, `LLM_PROVIDER` (`mock|groq|openai_compatible`), `LLM_MODEL`, `GROQ_API_KEY`, `VECTOR_STORE` (`database|pgvector`), `EMBEDDING_MODEL`, `LOG_LEVEL`, `API_KEY` (empty = auth off), `RATE_LIMIT_PER_MINUTE`.

## 8–10. Database, migration, seeding
```bash
# PostgreSQL (docker one-liner; includes pgvector)
docker run -d --name medassist-db -e POSTGRES_USER=medassist -e POSTGRES_PASSWORD=medassist -e POSTGRES_DB=medassist -p 5432:5432 pgvector/pgvector:pg16
cd backend && alembic upgrade head          # creates all tables
cd .. && python scripts/seed_database.py    # synthetic patients P001-P003 (via the MockEHR adapter)
python scripts/ingest_documents.py          # demonstration corpus -> vector store
```
No Postgres? For a quick try only: `DATABASE_URL=sqlite:///./medassist.db AUTO_CREATE_TABLES=true`. (pgvector needs PostgreSQL.)

## 11–12. Run FastAPI + Swagger
```bash
cd backend && uvicorn app.main:app_factory --factory --reload     # http://localhost:8000/docs
```

## 13. Tests (no API keys, no Postgres needed — SQLite in-memory + MockLLM)
```bash
cd backend && python -m pytest -q
```

## 14. RAG ingestion
`documents → load → clean → chunk → embed → vector store → retrieve → rerank → Evidence`.
* **Default (`VECTOR_STORE=database`)**: embeddings stored as JSON in `evidence_chunks`, **brute-force cosine in Python**. Works on any DB. It is a *fallback*, **not equivalent to indexed vector search** (O(N) scan).
* **`VECTOR_STORE=pgvector`**: PostgreSQL + `vector` extension, cosine via `<=>`. Table `evidence_chunk_vectors` is created automatically.
* **Embeddings are lexical, not semantic**: `HashingEmbedder` = hashed bag-of-words with crude prefix stemming. It matches shared words, not meaning. Implement `Embedder` with a real model for semantic retrieval.
* **Switching stores requires re-ingestion** (ingestion skips already-seen documents, so vectors are not back-filled into the new store): `TRUNCATE evidence_documents CASCADE;` then re-run `ingest_documents.py`.
* Document format: optional header (`Title:`, `Source:`, `URL:`, `Label:`, `Type:`) then a blank line. Source metadata is preserved, never invented. If you add real documents, record their real source/URL.

## 15. Full demo
```bash
python scripts/run_demo.py     # runs all 3 sample cases in-process
```
Via HTTP:
```bash
curl -X POST localhost:8000/clinical-cases -H 'Content-Type: application/json' -d @data/sample_cases/case_p002_anticoag.json
curl -X POST localhost:8000/clinical-cases/<case_id>/run
curl -X POST localhost:8000/reviews/<case_id> -H 'Content-Type: application/json' -d '{"reviewer":"dr_demo","action":"approve","comments":"ok"}'
curl localhost:8000/clinical-cases/<case_id>/result
```
Endpoints: `GET /`, `GET /health`, `POST /patients`, `GET /patients/{id}`, `POST /clinical-cases`, `GET /clinical-cases/{id}`, `POST /clinical-cases/{id}/run`, `GET /clinical-cases/{id}/result`, `POST|GET /reviews/{case_id}`, `GET /evidence/search?q=&k=`, `POST /evidence/ingest`. Errors share one shape: `{"error": {"code","message","details","request_id"}}`.

## 16. Docker
```bash
docker compose up --build                     # db (pgvector image) + backend; applies migrations on start
docker compose exec backend python /app/scripts/seed_database.py
docker compose exec backend python /app/scripts/ingest_documents.py
```
Compose defaults to `VECTOR_STORE=pgvector`. Docker is optional; local execution works without it.

## 17. Mock mode
`LLM_PROVIDER=mock` (default). No key, no network.

## 18. Real LLM
```
LLM_PROVIDER=groq
GROQ_API_KEY=...
LLM_MODEL=<a model currently offered by your provider>   # never hard-coded
```
`openai_compatible` + `LLM_BASE_URL` works with any server exposing `POST {base}/chat/completions`. **Verify base URL, model names and JSON-mode support in your provider's docs.** Structured output is validated against the Pydantic schema (one retry); failures raise `LLMError` → escalation. The real providers were **not exercised against a live API** in this build.

## 19. External integrations (interfaces + mocks only)
`integrations/base.py` defines `EHRIntegration`, `ResearchIntegration`, `DrugInformationIntegration`, `ImagingIntegration`. Mocks: `MockEHRIntegration` (reads synthetic JSON; used by the seed script), `LocalEvidenceSource` (default research source), `MockResearchIntegration`, `MockDrugIntegration` (reports "screening NOT performed", never "no interactions"), `MockImagingIntegration`. **Not implemented** (must be built and verified against real vendor docs): FHIR, PubMed, drug database, DICOM. Plug them in via `AppResources`/`build_services`.

## Observability & evaluation hooks
`core/observability.py` defines a `Tracer` protocol; default `LoggingTracer` logs timing. To add OpenTelemetry or Langfuse, implement `Tracer.span()` with their SDK and pass it in `AppResources(tracer=...)`. `core/evaluation.py` (`EvaluationHook`) computes cheap metrics (confidence, evidence count, citation coverage) per run; extend with groundedness scorers. Logs are JSON with `request_id`, `case_id`, agent, status, latency and never include clinical content.

## Cost analysis & governance/security layers (v0.2)
Full details and the step-by-step test method: `docs/COST_GOVERNANCE_TESTING.md`.
* **Cost**: every LLM call (`InstrumentedLLMProvider`) is metered per case/agent/model into `llm_usage_records` (provider-reported tokens, or labelled estimates); prices are config (`LLM_*_PRICE_PER_1M`); budgets per case and per UTC day stop runs (`BUDGET_*`). Admin endpoints: `GET /usage/summary`, `/usage/budget`, `/usage/cases/{id}`.
* **Governance/security**: prompt PHI/secret redaction (`PHI_REDACTION_MODE`), data-egress policy (no non-synthetic data to external LLMs), model allow-list, kill switch (`AI_RUNS_ENABLED`), evidence prompt-injection quarantine, output leakage checks, access + denied-attempt auditing, tamper-evident audit hash chain, per-principal `/run` rate limit, request-size limit, security headers, docs off outside dev, fail-closed startup validation. Admin endpoints: `GET /governance/status`, `/governance/audit-chain/verify`; `/audit`, `/usage`, `/governance` are admin-only.
* Upgrade an existing database with `alembic upgrade head` (migration `0002`, idempotent).

## 20. Known limitations
* Mock LLM does no real reasoning; real-LLM behaviour is untested here.
* Lexical hashing embeddings; the evidence corpus is 4 tiny demonstration documents.
* All risk rules are demonstration rules; red-flag keyword list is a placeholder.
* Validation checks are heuristic (id consistency, numbers vs record, banned directive phrases, citation presence); they cannot prove clinical correctness.
* Synchronous workflow inside the request; timeout is cooperative (checked between nodes), not preemptive.
* Rate limiter is in-memory/per-process. `reviewer` is a request field, not an authenticated identity.
* Reviewing is limited to cases that produced a response; one review per case (re-run/re-review needs a new case).
* Docker files were written but **not built or run** in the authoring environment (no Docker there); the same steps were verified natively against PostgreSQL 16 + pgvector 0.6.

## Production security requirements (not implemented)
Real authN/Z (OIDC/SSO, RBAC per role, reviewer identity from token), TLS, secrets management, PHI de-identification/consent, encryption at rest, immutable/tamper-evident audit storage, distributed rate limiting, input/output filtering by clinical-safety experts, regulatory review (e.g. medical-device classification), penetration testing, backup/DR, data-retention policy.

## 22. Future improvements
Real embeddings + pgvector HNSW index; PubMed/FHIR/drug/DICOM adapters; validated clinical rule sets with clinical governance; LLM-based faithfulness checks; async/background runs with status polling; per-specialty Domain modules; Langfuse/OpenTelemetry; evaluation datasets and CI (GitHub Actions); Streamlit frontend.
