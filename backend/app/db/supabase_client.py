from __future__ import annotations

import json
import math
import os
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _load_dotenv() -> None:
    env_path = Path(__file__).parents[3] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


class SupabaseRestClient:
    def __init__(self, url: str, key: str):
        self.url = url.rstrip("/")
        self.key = key

    @property
    def configured(self) -> bool:
        return bool(self.url and self.key)

    def _headers(self, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        prefer: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        data = None
        if body is not None:
            data = json.dumps(_json_safe(body)).encode("utf-8")
        headers = self._headers(prefer=prefer)
        headers.update(extra_headers or {})
        req = urllib.request.Request(
            f"{self.url}/rest/v1/{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                payload = response.read().decode("utf-8")
                return json.loads(payload) if payload else None
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Supabase REST {method} {path} failed: HTTP {exc.code} {body}") from exc

    def select(self, table: str, params: dict[str, Any] | None = None) -> list[dict]:
        query = urllib.parse.urlencode(params or {}, doseq=True)
        path = f"{table}?{query}" if query else table
        result = self._request("GET", path)
        return result if isinstance(result, list) else []

    def select_all(self, table: str, params: dict[str, Any] | None = None, page_size: int = 1000) -> list[dict]:
        rows: list[dict] = []
        start = 0
        while True:
            query = urllib.parse.urlencode(params or {}, doseq=True)
            path = f"{table}?{query}" if query else table
            result = self._request(
                "GET",
                path,
                extra_headers={"Range": f"{start}-{start + page_size - 1}"},
            )
            batch = result if isinstance(result, list) else []
            rows.extend(batch)
            if len(batch) < page_size:
                break
            start += page_size
        return rows

    def insert(self, table: str, rows: list[dict] | dict, returning: bool = False) -> Any:
        prefer = "return=representation" if returning else "return=minimal"
        return self._request("POST", table, rows, prefer=prefer)

    def upsert(self, table: str, rows: list[dict], on_conflict: str | None = None) -> Any:
        if not rows:
            return None
        query = f"?on_conflict={urllib.parse.quote(on_conflict)}" if on_conflict else ""
        return self._request(
            "POST",
            f"{table}{query}",
            rows,
            prefer="resolution=merge-duplicates,return=minimal",
        )

    def delete_where_not_null(self, table: str, column: str) -> Any:
        path = f"{table}?{urllib.parse.quote(column)}=not.is.null"
        return self._request("DELETE", path, prefer="return=minimal")


def service_client() -> SupabaseRestClient | None:
    url = os.getenv("SUPABASE_URL", "")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        return None
    return SupabaseRestClient(url, key)


def anon_client() -> SupabaseRestClient | None:
    url = os.getenv("SUPABASE_URL", "")
    key = os.getenv("SUPABASE_ANON_KEY", "")
    if not url or not key:
        return None
    return SupabaseRestClient(url, key)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if hasattr(value, "item"):
        return _json_safe(value.item())
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if str(type(value)).startswith("<class 'pandas."):
        if getattr(value, "isna", lambda: False)():
            return None
    return value
