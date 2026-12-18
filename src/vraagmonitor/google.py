"""Dunne laag over de gratis Google-API's: Search Console, Sheets, Drive (alleen lijst) en GA4.

Eén Follo service account. De klant voegt dat adres één keer toe in Search Console (en
GA4), de artifact deelt de sheet ermee. In GitHub Actions logt de monitor sleutelloos in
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
    "https://www.googleapis.com/auth/drive.metadata.readonly",
    "https://www.googleapis.com/auth/analytics.readonly",
]
SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"


class GoogleError(RuntimeError):
    def __init__(self, status: int, text: str):
        super().__init__(f"{status}: {text}")
        self.status = status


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
                raise GoogleError(r.status_code, r.text[:300])
            return r.json() if r.content else {}
        raise GoogleError(0, "onbereikbaar")

    # Drive: welke sheets zijn met het service account gedeeld?
    def gedeelde_sheets(self) -> list[dict]:
        out, token = [], None
        while True:
            params = {"q": "mimeType='application/vnd.google-apps.spreadsheet' and trashed=false",
                      "fields": "nextPageToken,files(id,name)", "pageSize": 1000,
                      "includeItemsFromAllDrives": "true", "supportsAllDrives": "true"}
            if token:
                params["pageToken"] = token
            r = self._call("GET", "https://www.googleapis.com/drive/v3/files", params=params)
            out += r.get("files", [])
            token = r.get("nextPageToken")
            if not token:
                return out

    # Search Console
    def search_analytics(self, site: str, body: dict) -> list[dict]:
        url = f"https://www.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query"
        return self._call("POST", url, json=body).get("rows", [])

    # GA4
    def ga4_report(self, property_id: str, body: dict) -> dict:
        pid = str(property_id).replace("properties/", "")
        return self._call("POST", f"https://analyticsdata.googleapis.com/v1beta/properties/{pid}:runReport", json=body)

    # Sheets
    def sheets_meta(self, sheet_id: str) -> dict:
        return self._call("GET", f"{SHEETS}/{sheet_id}?fields=properties(title,locale),sheets(properties,basicFilter)")

    def metadata(self, sheet_id: str, sleutel: str) -> list[dict]:
        body = {"dataFilters": [{"developerMetadataLookup": {"metadataKey": sleutel}}]}
        r = self._call("POST", f"{SHEETS}/{sheet_id}/developerMetadata:search", json=body)
        return [m["developerMetadata"] for m in r.get("matchedDeveloperMetadata", [])]

    def sheets_get(self, sheet_id: str, rng: str) -> list[list[str]]:
        return self._call("GET", f"{SHEETS}/{sheet_id}/values/{quote(rng, safe='')}").get("values", [])

    def sheets_put(self, sheet_id: str, rng: str, values: list[list]) -> dict:
        url = f"{SHEETS}/{sheet_id}/values/{quote(rng, safe='')}?valueInputOption=RAW"
        return self._call("PUT", url, json={"range": rng, "majorDimension": "ROWS", "values": values})

    def sheets_put_many(self, sheet_id: str, data: list[tuple[str, list[list]]]) -> dict:
        body = {"valueInputOption": "RAW", "data": [{"range": r, "values": v} for r, v in data]}
        return self._call("POST", f"{SHEETS}/{sheet_id}/values:batchUpdate", json=body)

    def sheets_clear(self, sheet_id: str, rng: str) -> dict:
        return self._call("POST", f"{SHEETS}/{sheet_id}/values/{quote(rng, safe='')}:clear", json={})

    def sheets_batch_update(self, sheet_id: str, requests_: list[dict]) -> dict:
        return self._call("POST", f"{SHEETS}/{sheet_id}:batchUpdate", json={"requests": requests_})
