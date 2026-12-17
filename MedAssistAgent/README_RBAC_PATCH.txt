MedAssist RBAC Step 1 Patch

Apply this patch to a BACKUP/COPY of your MedAssistAgent project. Extract the ZIP at the project root, preserving the backend/... paths, and allow files to be overwritten.

Changes:
- Adds API-key roles: clinician (API_KEY), admin (ADMIN_API_KEY), viewer (READ_ONLY_API_KEY).
- Enforces method-based role permissions. Only admin can POST /evidence/ingest.
- Rejects missing API authentication outside local/development/dev/test when no API keys are configured.
- Keeps the anonymous-dev bypass only for local/development/test environments.
- Derives the reviewer's stored identity from the authenticated principal instead of trusting the request body.
- Adds RBAC and identity tests.

Environment variables (set in backend runtime environment / .env):
APP_ENV=local
API_KEY=<clinician key>
ADMIN_API_KEY=<admin key>
READ_ONLY_API_KEY=<viewer key>

Do not commit real keys. For a deployed environment, set APP_ENV=production and configure strong unique keys. This API-key role mapping is a prototype baseline, not production-grade healthcare identity management. Use TLS, secret management, key rotation, persistent/distributed rate limiting, and stronger identity/access controls before any real deployment.

Validation: modified Python files passed py_compile. Full pytest could not be executed in this review runtime because the langgraph package is not installed here. Run the full test suite in your project's .venv before continuing:
.\.venv\Scripts\python.exe -m pytest .\backend\tests -q
