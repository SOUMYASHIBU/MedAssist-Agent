# MedAssist Agent
## AI-Powered Clinical Decision Support Agent

**An evidence-grounded, multi-component AI system for clinical information analysis, medical knowledge retrieval, and structured decision support.**

---

## 1. Project Overview

MedAssist Agent is an AI-powered clinical decision support prototype designed to demonstrate how Large Language Models (LLMs), Retrieval-Augmented Generation (RAG), agent-based orchestration, structured patient information, and governance controls can work together in a healthcare-oriented software system.

The project addresses a key challenge in healthcare information systems: clinical information is distributed across patient records, medical documents, laboratory results, medication lists, allergies, and medical knowledge sources.

Instead of relying exclusively on an LLM to generate answers, MedAssist combines structured patient data, retrieved evidence, application-level workflows, and validation mechanisms to produce traceable decision-support outputs.

The system is designed to support a clinician's review process, not replace clinical expertise or make autonomous medical decisions.

### Core objectives

- Organize patient information into structured clinical cases.
- Retrieve relevant information from a medical knowledge corpus.
- Use an LLM to generate context-aware explanations.
- Coordinate multiple specialized processing responsibilities.
- Provide evidence references alongside generated outputs.
- Apply role-based access and governance controls.
- Track LLM usage and estimated operational costs.
- Maintain audit records for important application activities.
- Expose the system through a backend API and interactive frontend.

---

## 2. Problem Statement

Healthcare-related information can be fragmented across different sources.

For example, reviewing a clinical case may require considering:

- Patient demographics.
- Existing conditions.
- Current medications.
- Known allergies.
- Laboratory observations.
- Relevant medical documentation.
- Supporting evidence.

A conventional information retrieval system may return documents without connecting them to the current case context.

An LLM-based system without appropriate controls may generate unsupported information or produce answers that cannot be traced to their sources.

MedAssist addresses these challenges through a structured workflow:

**Patient Information → Context Preparation → Evidence Retrieval → AI Processing → Validation → Structured Output**

The objective is to demonstrate an evidence-grounded and governed AI workflow.

---

## 3. High-Level Architecture

```text
                 USER / CLINICIAN
                        |
                        v
              STREAMLIT FRONTEND
                        |
                        v
                 FASTAPI BACKEND
                        |
                        v
                API / SECURITY LAYER
             Authentication and RBAC
             Request Validation
             Rate Limiting
             Policy Enforcement
                        |
                        v
                SUPERVISOR LAYER
                        |
                        v
                WORKFLOW ENGINE
                        |
          +-------------+-------------+
          |             |             |
          v             v             v
     DATA CONTEXT   RESEARCH /    REASONING
      PROCESSING     RETRIEVAL     PROCESSING
          |             |             |
          +-------------+-------------+
                        |
                        v
                EVIDENCE VALIDATION
                        |
                        v
               COMMUNICATION LAYER
                        |
                        v
                STRUCTURED OUTPUT
                        |
          +-------------+-------------+
          |             |             |
          v             v             v
      PostgreSQL     pgvector       LLM
       Database      Retrieval    Provider
          |
          v
       AUDIT / USAGE / COST TRACKING
```

The architecture separates user interaction, API security, application orchestration, retrieval, LLM processing, persistence, and governance.

This separation makes individual components easier to test, maintain, and improve.

---

## 4. Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Streamlit | Interactive application interface |
| Backend | FastAPI | API endpoints and application services |
| Programming language | Python 3.11 | Application implementation |
| Database | PostgreSQL | Structured data persistence |
| Vector storage | pgvector | Vector-based evidence retrieval |
| Database migration | Alembic | Schema version management |
| AI integration | Groq-compatible LLM provider | Language-model inference |
| Embeddings | Hashing-based embedding configuration | Demonstration retrieval representation |
| Testing | Pytest | Automated quality assurance |
| API documentation | FastAPI / Swagger UI | API exploration and testing |
| Containerization | Docker | Database and supporting service setup |

### Important configuration

The tested development configuration included:

```env
VECTOR_STORE=database
EMBEDDING_MODEL=hashing
AUTO_CREATE_TABLES=false
```

The project also used a Groq-compatible LLM provider.

Actual API credentials must be supplied through local environment configuration and must never be committed to Git.

---

## 5. Main Application Modules

### 5.1 Patient Context Management

This module provides the structured clinical context used by downstream processing.

The demonstration includes patient information such as:

- Patient identifier.
- Age and demographic information.
- Existing conditions.
- Allergy information.
- Current medication list.
- Laboratory observations.

A structured case helps the application distinguish patient-provided information from general medical knowledge.

### 5.2 AI Orchestration

The orchestration layer coordinates the processing workflow.

Its responsibilities include:

- Receiving a clinical case.
- Preparing the relevant context.
- Coordinating retrieval and reasoning tasks.
- Passing information between processing components.
- Collecting intermediate results.
- Preparing a structured response.

The supervisor and workflow responsibilities provide a central coordination mechanism rather than allowing each component to operate independently.

### 5.3 Retrieval-Augmented Generation (RAG)

RAG connects the LLM to an external evidence corpus.

The general workflow is:

```text
Medical Documents
       |
       v
Document Processing
       |
       v
Text Chunking
       |
       v
Embedding Generation
       |
       v
Vector Storage
       |
       v
Clinical Query
       |
       v
Similarity Retrieval
       |
       v
Relevant Evidence
       |
       v
LLM Context
       |
       v
Grounded Response
```

The purpose of retrieval is to provide relevant supporting information to the language model.

The system's demonstration corpus contains:

- 4 documents.
- 5 indexed chunks.
- 5 evidence-search results in the tested workflow.

The current development configuration uses database-backed retrieval with hashing-based embeddings.

**Technical limitation:** Hashing-based embeddings are a demonstration configuration, not a substitute for a validated semantic embedding model in a production clinical retrieval system.

### 5.4 Evidence and Validation

The system is designed to associate generated outputs with retrieved supporting evidence.

The validation responsibilities include:

- Checking whether supporting evidence is available.
- Maintaining evidence references.
- Producing structured decision-support information.
- Separating evidence from model-generated interpretation.

Evidence availability does not establish clinical correctness. All outputs require appropriate human review.

---

## 6. Security and Governance Implementation

A major development milestone was extending the application beyond its core AI workflow to include application-level security and governance.

### 6.1 Role-Based Access Control (RBAC)

Three application roles were implemented:

| Role | Purpose |
|---|---|
| Admin | Administrative operations |
| Clinician | Authorized clinical workflow operations |
| Viewer | Read-only access |

Authorization is enforced at the backend rather than depending only on frontend visibility.

A viewer attempting a restricted modification operation receives an HTTP 403 Forbidden response.

### 6.2 API Authentication

The backend includes API-key header authentication through the configured security dependency.

Swagger documentation also exposes the API key header security scheme for API testing.

Development-mode behavior and production authentication requirements must be distinguished. Anonymous development access must not be treated as production authentication.

### 6.3 Rate Limiting

Rate limiting was included as an application protection mechanism.

Its purpose is to restrict excessive request activity and reduce the risk of uncontrolled API consumption.

### 6.4 Audit Logging

Audit-related functionality was added to record relevant application activities.

An audit endpoint and event recording mechanism provide a way to inspect application activity.

Audit records improve traceability and support governance reviews.

### 6.5 PHI Redaction

The configuration includes:

```env
PHI_REDACTION_MODE=redact
```

PHI means Protected Health Information.

Redaction is intended to reduce the exposure of sensitive patient information in applicable processing and logging paths.

A production privacy program would additionally require verified coverage, access controls, encryption, retention policies, and appropriate operational procedures.

---

## 7. Cost Analysis and Usage Monitoring

Another important development milestone was the addition of LLM usage and cost-analysis functionality.

LLM calls can introduce variable operational costs based on:

- Input tokens.
- Output tokens.
- Model pricing.
- Number of requests.
- Workflow execution frequency.

The usage and cost-analysis layer is intended to associate model usage with application operations and provide administrative visibility.

### Cost calculation concept

```text
LLM Request
    |
    v
Usage Observation
    |
    v
Input Token Tracking
    |
    v
Output Token Tracking
    |
    v
Model Pricing Configuration
    |
    v
Cost Calculation
    |
    v
Usage Persistence
    |
    v
Budget Monitoring
```

### Pricing configuration

The development configuration used illustrative pricing values:

```env
# Example values only
INPUT_TOKEN_PRICE=1
OUTPUT_TOKEN_PRICE=2
```

These values are configuration examples, not verified current provider prices.

### Main responsibilities

- Observe LLM usage.
- Track input and output token consumption.
- Estimate model invocation costs.
- Associate usage with relevant application context.
- Persist usage information.
- Provide usage summaries and case-level reporting.
- Support budget monitoring and enforcement.

Cost estimation should not be interpreted as a provider invoice. Actual billing depends on the selected provider's pricing rules and billing records.

---

## 8. Database and Migration Management

The application uses PostgreSQL with pgvector support.

The database is used for structured application information and vector-based retrieval.

Alembic manages database schema evolution.

### Migration history

| Migration | Purpose |
|---|---|
| `0001` | Initial database schema |
| `0002_cost_and_governance.py` | Cost-analysis and governance-related schema changes |

The latest verified migration status was:

```text
0002 (head)
```

This indicates that the development database had been migrated to the latest recorded revision at the time of verification.

### Database configuration

The development database was run using a pgvector-enabled PostgreSQL 16 container.

The application used port `5432` for PostgreSQL connectivity.

---

## 9. API and Backend

The backend is implemented using FastAPI.

It provides the application API boundary, security dependencies, service orchestration, and database integration.

### Backend capabilities

- Health monitoring.
- API authentication.
- Role-based authorization.
- Clinical case processing.
- Evidence retrieval.
- Usage reporting.
- Cost analysis.
- Audit-related operations.
- Structured API responses.

### Health endpoint

```http
GET /health
```

A successful development health check returned:

```json
{
  "status": "ok",
  "database": "ok",
  "llm_provider": "groq",
  "llm_is_mock": false,
  "vector_store": "database"
}
```

This confirms that the tested development instance reported a healthy database connection and configured LLM provider.

### API documentation

When the backend is running, interactive API documentation is available at:

```text
http://127.0.0.1:8001/docs
```

---

## 10. Frontend

The project includes a Streamlit frontend.

The frontend provides an interface for interacting with the application and its clinical case workflows.

The frontend communicates with the backend rather than directly owning the authoritative business logic.

The backend remains responsible for validating requests, enforcing permissions, processing workflows, and returning application results.

---

## 11. Demonstration Workflow

The project includes a synthetic demonstration case:

**Case:** `case_p001_glycemic`

The test context included:

| Field | Demonstration information |
|---|---|
| Patient ID | P001 |
| Age | 58 |
| Gender | Male |
| Conditions | Type 2 diabetes and hypertension |
| Allergy | Penicillin |
| Medications | Metformin and lisinopril |
| HbA1c | 8.2 |

The recorded demonstration output included:

| Result | Recorded value |
|---|---|
| Decision-support status | MODERATE |
| Confidence | 0.85 |
| Evidence items | 2 |
| Citation coverage | 100% |

These are project demonstration outputs, not validated medical recommendations or evidence of clinical accuracy.

The demonstration illustrates how structured patient context, retrieval, LLM processing, and evidence references can be connected.

---

## 12. Testing and Quality Assurance

Automated testing was performed using Pytest.

The latest recorded backend test result was:

```text
114 passed in 6.02s
```

This indicates that 114 backend tests passed in that recorded test run.

The project also underwent manual development verification.

### Verified development checks

| Area | Recorded result |
|---|---|
| Backend health endpoint | Passed |
| Database connectivity | Passed |
| LLM provider configuration | Reported active |
| Database migration | `0002 (head)` |
| Backend automated tests | 114 passed |
| Viewer restricted modification | HTTP 403 |
| Evidence retrieval demonstration | 5 results |
| Clinical case demonstration | Completed |

These results represent the recorded development checks. They do not establish production security, clinical validity, or operational readiness.

---

## 13. Project Development Milestones

The following summarizes the major implementation stages and modifications.

### Milestone 1 — Core application foundation

- Established the Python application structure.
- Configured the backend using FastAPI.
- Added the Streamlit frontend.
- Integrated PostgreSQL.
- Configured the pgvector-enabled database.
- Established the application configuration and environment templates.

### Milestone 2 — AI and retrieval capabilities

- Integrated a Groq-compatible LLM provider.
- Added database-backed vector retrieval.
- Configured the hashing-based embedding option.
- Established document and chunk retrieval.
- Connected evidence retrieval with clinical case processing.
- Implemented structured case demonstration workflows.

### Milestone 3 — Application governance

- Introduced Admin, Clinician, and Viewer roles.
- Added backend authorization checks.
- Configured API key header authentication.
- Added audit-related endpoints and event recording.
- Added rate-limiting functionality.
- Added PHI redaction configuration.
- Added governance-related database migration changes.

### Milestone 4 — Cost analysis

- Added usage observation functionality.
- Added token consumption tracking.
- Added cost calculation services.
- Added usage persistence.
- Added usage reporting endpoints.
- Added budget-monitoring functionality.
- Added cost and governance database migration `0002`.

### Milestone 5 — Verification and repository preparation

- Ran backend automated tests.
- Verified the backend health endpoint.
- Verified database connectivity.
- Verified the Alembic migration head.
- Checked restricted role behavior.
- Reviewed staged Git files.
- Kept actual `.env`, database, and ZIP files out of the staged project.
- Included environment example templates.
- Created the GitHub repository and pushed the project to its `main` branch.

---

## 14. Repository Structure

The committed application is organized under the nested `MedAssistAgent` project directory.

The important architectural areas include:

```text
MedAssistAgent/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── services/
│   │   ├── schemas/
│   │   └── ...
│   │
│   ├── alembic/
│   ├── tests/
│   └── .env.example
│
├── frontend/
│   └── medassist_ui.py
│
├── documentation/
│
├── scripts/
│
├── .env.example
│
└── README.md
```

The tree above is an architectural overview, not a complete file-by-file inventory. Refer to the repository for the exact committed paths and filenames.

---

## 15. Running the Project Locally

### Prerequisites

- Python 3.11
- PostgreSQL 16 with pgvector support
- Docker Desktop
- Git
- Valid LLM provider credentials for live model inference

### Step 1 — Clone the repository

```powershell
git clone https://github.com/SOUMYASHIBU/MedAssist-Agent.git
cd MedAssist-Agent
cd MedAssistAgent
```

### Step 2 — Create a virtual environment

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
```

### Step 3 — Install dependencies

Use the dependency file committed in the backend project.

```powershell
pip install -r backend\requirements.txt
```

If the dependency file is located elsewhere in the committed repository, use its actual path.

### Step 4 — Configure environment variables

Create local environment files using the corresponding `.env.example` templates.

Set the database connection, LLM provider, API authentication, and other required application settings.

Never commit real API keys, passwords, or patient information.

### Step 5 — Start PostgreSQL

Start the database using the project's Docker configuration.

The database must support pgvector.

### Step 6 — Apply database migrations

From the backend directory:

```powershell
cd backend
alembic upgrade head
```

### Step 7 — Start FastAPI

```powershell
python -m uvicorn app.main:app_factory --factory --reload --host 127.0.0.1 --port 8001
```

### Step 8 — Start the frontend

Open a separate terminal and run the Streamlit frontend using the project's configured entry point.

For example:

```powershell
streamlit run frontend\medassist_ui.py
```

The actual command should be executed from the repository root, with the correct Python environment activated.

### Step 9 — Verify the backend

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health
```

Open API documentation:

```text
http://127.0.0.1:8001/docs
```

---

## 16. Current Limitations and Production Considerations

MedAssist is a development and demonstration prototype. It must not be presented as a validated clinical product.

Before any real-world healthcare deployment, the following would require independent engineering, clinical, security, and regulatory review:

1. Clinical validation using appropriately governed and representative data.
2. Medical evidence quality assessment and source verification.
3. Validated semantic embedding and retrieval evaluation.
4. Medication and drug-interaction knowledge integration.
5. Comprehensive PHI protection and privacy controls.
6. Production identity management and access reviews.
7. Encryption, secrets management, backup, and recovery.
8. Independent security and penetration testing.
9. Model evaluation, monitoring, and failure analysis.
10. Human clinical oversight and documented approval workflows.
11. Deployment hardening, infrastructure monitoring, and operational support.
12. Applicable healthcare regulatory and compliance assessment.

### Important safety statement

MedAssist Agent is a synthetic/demo clinical decision support prototype.

- It is not a medical device.
- It is not approved for clinical use.
- It does not replace a qualified healthcare professional.
- Its outputs must not be used as standalone medical advice.
- Its demonstration data must not be interpreted as real patient records.
- Drug-interaction screening is not configured as a validated clinical service.

---

## 17. Future Enhancement Roadmap

Potential future improvements include:

| Area | Enhancement |
|---|---|
| Retrieval | Validated semantic embeddings and hybrid search |
| RAG evaluation | Retrieval precision, recall, and groundedness evaluation |
| Knowledge representation | Medical knowledge graph integration |
| Agent orchestration | More comprehensive workflow state and failure handling |
| Clinical validation | Expert-reviewed evaluation datasets |
| Security | Production identity provider and stronger access controls |
| Privacy | Verified PHI redaction and retention policies |
| Observability | Distributed tracing and operational dashboards |
| Cost optimization | Model-specific pricing and usage analytics |
| Deployment | Containerized application deployment and CI/CD |
| Testing | Expanded integration, security, and evaluation suites |

These are proposed enhancements and should not be confused with already completed functionality.

---

## 18. Project Summary

MedAssist Agent demonstrates how a healthcare-oriented AI application can combine:

- Structured patient context.
- Retrieval-Augmented Generation.
- LLM-based information processing.
- Coordinated application workflows.
- Evidence references.
- PostgreSQL and pgvector.
- FastAPI backend services.
- Streamlit user interface.
- Role-based access control.
- API security and rate limiting.
- Audit-related functionality.
- LLM usage and cost analysis.
- Database migrations.
- Automated backend testing.

The most important engineering principle behind the project is that an AI application should not consist of an LLM alone.

It needs application architecture, reliable data handling, evidence retrieval, authorization, governance, cost visibility, validation, and human oversight.

**MedAssist Agent is a demonstration of these engineering principles in a clinical decision-support context.**
