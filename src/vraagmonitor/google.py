"""Dunne laag over de gratis Google-API's: Search Console, Sheets, GA4 en Secret Manager.

Twee soorten verbindingen:
- het Follo service account, alleen voor het register en de kluis (in GitHub Actions
  sleutelloos via Workload Identity Federation; lokaal een JSON-sleutel in
  GOOGLE_SERVICE_ACCOUNT_JSON);
- per set het eigen Google-account van de consultant (zie kluis.py), voor Search
  Console, GA4 en de klantsheet. Klanten zien dus alleen accounts die ze al kennen.
"""

from __future__ import annotations

import json
import os
import time
from urllib.parse import quote

SCOPES = [
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/cloud-platform",  # alleen voor de kluis (Secret Manager)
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
        import google.auth
        from google.auth.exceptions import DefaultCredentialsError

        try:  # GitHub (via installatie) of Cloud Run (eigen service account)
            creds, _ = google.auth.default(scopes=SCOPES)
        except DefaultCredentialsError:
            return None
        return cls(AuthorizedSession(creds))

    def _call(self, method: str, url: str, **kw) -> dict:
        for poging in range(4):
            r = self.s.request(method, url, timeout=120, **kw)
            if r.status_code in (429, 500, 502, 503, 504) and poging < 3:
                time.sleep(2 ** poging * 5)
                continue
            if r.status_code >= 400:
                raise GoogleError(r.status_code, r.text[:300])
            return r.json() if r.content else {}
        raise GoogleError(0, "onbereikbaar")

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

    def sheets_opmaak(self, sheet_id: str) -> dict:
        return self._call("GET", f"{SHEETS}/{sheet_id}?fields=sheets(properties(title),conditionalFormats(ranges),columnGroups,charts(chartId))")

    def sheets_formules(self, sheet_id: str, data: list[tuple[str, list[list]]]) -> dict:
        body = {"valueInputOption": "USER_ENTERED", "data": [{"range": r, "values": v} for r, v in data]}
        return self._call("POST", f"{SHEETS}/{sheet_id}/values:batchUpdate", json=body)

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
