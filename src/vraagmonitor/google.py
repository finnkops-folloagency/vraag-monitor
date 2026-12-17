"""Dunne laag over de gratis Google-API's: Search Console en Sheets.

Eén Follo service account. De klant voegt dat adres één keer toe in Search Console en
deelt de werksheet ermee. In GitHub Actions logt de monitor sleutelloos in
(Workload Identity Federation); lokaal kan een JSON-sleutel in GOOGLE_SERVICE_ACCOUNT_JSON.
"""

from __future__ import annotations

import json
import os
import time
from urllib.parse import quote

SCOPES = [
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]


class GoogleError(RuntimeError):
    pass


class GoogleClient:
    def __init__(self, session):
        self.s = session

    @classmethod
    def from_env(cls) -> "GoogleClient | None":
        from google.auth.transport.requests import AuthorizedSession

        raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        if raw:
            from google.oauth2 import service_account

            creds = service_account.Credentials.from_service_account_info(json.loads(raw), scopes=SCOPES)
            return cls(AuthorizedSession(creds))
        if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
            import google.auth

            creds, _ = google.auth.default(scopes=SCOPES)
            return cls(AuthorizedSession(creds))
        return None

    def _call(self, method: str, url: str, **kw) -> dict:
        for poging in range(4):
            r = self.s.request(method, url, timeout=120, **kw)
            if r.status_code in (429, 500, 503) and poging < 3:
                time.sleep(2 ** poging * 5)
                continue
            if r.status_code >= 400:
                raise GoogleError(f"{r.status_code} {url.split('?')[0]}: {r.text[:300]}")
            return r.json() if r.content else {}
        raise GoogleError("onbereikbaar")

    # Search Console
    def search_analytics(self, site: str, body: dict) -> list[dict]:
        url = f"https://www.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query"
        return self._call("POST", url, json=body).get("rows", [])

    # Sheets
    def sheets_meta(self, sheet_id: str) -> dict:
        return self._call("GET", f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}?fields=sheets.properties")

    def sheets_get(self, sheet_id: str, rng: str) -> list[list[str]]:
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values/{quote(rng, safe='')}"
        return self._call("GET", url).get("values", [])

    def sheets_put(self, sheet_id: str, rng: str, values: list[list]) -> dict:
        url = (f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values/"
               f"{quote(rng, safe='')}?valueInputOption=RAW")
        return self._call("PUT", url, json={"range": rng, "majorDimension": "ROWS", "values": values})

    def sheets_put_many(self, sheet_id: str, data: list[tuple[str, list[list]]]) -> dict:
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values:batchUpdate"
        body = {"valueInputOption": "RAW", "data": [{"range": r, "values": v} for r, v in data]}
        return self._call("POST", url, json=body)

    def sheets_clear(self, sheet_id: str, rng: str) -> dict:
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values/{quote(rng, safe='')}:clear"
        return self._call("POST", url, json={})

    def sheets_batch_update(self, sheet_id: str, requests_: list[dict]) -> dict:
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}:batchUpdate"
        return self._call("POST", url, json={"requests": requests_})
