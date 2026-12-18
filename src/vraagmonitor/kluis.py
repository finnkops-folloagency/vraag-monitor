"""Toestemming van consultants ophalen uit Google Secret Manager.

De koppelservice (map koppeling/) bewaart per consultant een refresh token. Hiermee meet
de monitor met het Google-account dat de klant al toegang gaf; er komt geen extra
account bij de klant. Het Follo service account kan alleen de kluis lezen.
"""

from __future__ import annotations

import base64
import hashlib
import json

from google.auth.exceptions import RefreshError

from vraagmonitor.google import GoogleClient, GoogleError

# Google weigert de opgeslagen toestemming (ingetrokken, account weg): opnieuw activeren.
VERLOPEN = RefreshError

CONSULTANT_SCOPES = [
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]


def token_secret(email: str) -> str:
    return "vm-token-" + hashlib.sha256(email.lower().encode()).hexdigest()[:24]


class Kluis:
    def __init__(self, sa: GoogleClient, project: str):
        self.sa, self.project = sa, project
        self._client: dict | None = None

    def _geheim(self, naam: str) -> dict | None:
        url = f"https://secretmanager.googleapis.com/v1/projects/{self.project}/secrets/{naam}/versions/latest:access"
        try:
            r = self.sa._call("GET", url)
        except GoogleError as e:
            if e.status in (403, 404):
                return None
            raise
        return json.loads(base64.b64decode(r["payload"]["data"]))

    def consultant(self, email: str) -> GoogleClient | None:
        """Google-client die handelt als deze consultant, of None als hij nog niet gekoppeld is."""
        if not email:
            return None
        if self._client is None:
            self._client = self._geheim("vm-oauth-client") or {}
        tok = self._geheim(token_secret(email))
        if not tok or not self._client:
            return None
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials

        creds = Credentials(None, refresh_token=tok["refresh_token"], token_uri="https://oauth2.googleapis.com/token",
                            client_id=self._client["client_id"], client_secret=self._client["client_secret"],
                            scopes=CONSULTANT_SCOPES)
        return GoogleClient(AuthorizedSession(creds))
