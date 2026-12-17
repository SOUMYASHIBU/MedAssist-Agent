
"""HTTP client for the MedAssist backend."""
from typing import Any, Optional

import httpx


class ApiError(Exception):
    """Backend or connectivity error."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: Any = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.request_id = request_id

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


class MedAssistClient:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8001",
        api_key: str = "",
        timeout: float = 120.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self._headers = {"X-API-Key": api_key} if api_key else {}
        self._http = http_client or httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
        )

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            resp = self._http.request(
                method,
                path,
                headers=self._headers,
                **kwargs,
            )
        except httpx.ConnectError as exc:
            raise ApiError(
                0,
                "connection_error",
                "Cannot reach the backend. Check the backend URL and confirm FastAPI is running.",
            ) from exc
        except httpx.TimeoutException as exc:
            raise ApiError(
                0,
                "timeout",
                "The backend did not respond in time.",
            ) from exc
        except httpx.RequestError as exc:
            raise ApiError(
                0,
                "request_error",
                "The request to the backend failed.",
            ) from exc

        if resp.status_code >= 400:
            try:
                body = resp.json()
            except ValueError:
                body = {}

            err = body.get("error", {}) if isinstance(body, dict) else {}

            if isinstance(err, dict) and err:
                raise ApiError(
                    resp.status_code,
                    err.get("code", "http_error"),
                    err.get("message", resp.text[:300] or "Backend request failed."),
                    err.get("details"),
                    err.get("request_id"),
                )

            detail = body.get("detail") if isinstance(body, dict) else None
            raise ApiError(
                resp.status_code,
                "http_error",
                str(detail or resp.text[:300] or "Backend request failed."),
            )

        if not resp.content:
            return {}

        try:
            return resp.json()
        except ValueError as exc:
            raise ApiError(
                resp.status_code,
                "invalid_response",
                f"The backend returned a non-JSON response for {path}.",
            ) from exc

    # ---- endpoints ---------------------------------------------------------

    def health(self) -> dict:
        return self._request("GET", "/health")

    def get_patient(self, patient_id: str) -> dict:
        return self._request("GET", f"/patients/{patient_id}")

    def create_patient(self, payload: dict) -> dict:
        return self._request("POST", "/patients", json=payload)

    def create_case(self, payload: dict) -> dict:
        return self._request("POST", "/clinical-cases", json=payload)

    def run_case(self, case_id: str) -> dict:
        return self._request("POST", f"/clinical-cases/{case_id}/run")

    def get_result(self, case_id: str) -> dict:
        return self._request("GET", f"/clinical-cases/{case_id}/result")

    def submit_review(self, case_id: str, payload: dict) -> dict:
        return self._request("POST", f"/reviews/{case_id}", json=payload)

    def search_evidence(self, query: str, k: int = 5) -> dict:
        return self._request(
            "GET",
            "/evidence/search",
            params={"q": query, "k": k},
        )

    def ingest_default_corpus(self) -> dict:
        return self._request(
            "POST",
            "/evidence/ingest",
            json={"use_default_corpus": True},
        )
