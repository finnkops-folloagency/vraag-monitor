"""Follo vraag-monitor koppelservice.

Eén taak: een consultant logt in met zijn @folloagency.com Google-account en geeft de
monitor toestemming om namens hem Search Console, GA4 en zijn sheets te lezen en te
schrijven. De toestemming (refresh token) gaat versleuteld naar Google Secret Manager.
Komt de consultant vanuit de artifact met een vragenset, dan zet de service die set in het
register. De nachtelijke meting in GitHub haalt daarna per set de toestemming van de
consultant op. Klanten zien niets: de meting loopt via de account die zij al toegang gaven.

Omgeving: GCP_PROJECT, REGISTER_ID, DOMEIN (folloagency.com).
Geheim in Secret Manager: vm-oauth-client = {"client_id": ..., "client_secret": ...}
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import time
from urllib.parse import urlencode

import google.auth
import requests
from flask import Flask, redirect, request
from google.auth.transport.requests import AuthorizedSession

PROJECT = os.environ["GCP_PROJECT"]
REGISTER = os.environ["REGISTER_ID"]
DOMEIN = os.environ.get("DOMEIN", "folloagency.com")
SCOPES = [
    "openid", "email",
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]
SM = f"https://secretmanager.googleapis.com/v1/projects/{PROJECT}/secrets"
REGISTER_KOP = ["Set-ID", "Klant", "Website", "Consultant", "E-mail", "Sheet", "Tabblad", "Search Console",
                "GA4", "Actief", "Aangemaakt"]

app = Flask(__name__)
_creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform",
                                        "https://www.googleapis.com/auth/spreadsheets"])
gcp = AuthorizedSession(_creds)
_client: dict = {}


def client() -> dict:
    if not _client:
        r = gcp.get(f"{SM}/vm-oauth-client/versions/latest:access", timeout=30)
        r.raise_for_status()
        _client.update(json.loads(base64.b64decode(r.json()["payload"]["data"])))
    return _client


def token_secret(email: str) -> str:
    return "vm-token-" + hashlib.sha256(email.lower().encode()).hexdigest()[:24]


def heeft_token(email: str) -> bool:
    return gcp.get(f"{SM}/{token_secret(email)}/versions/latest", timeout=30).status_code == 200


def bewaar_token(email: str, refresh_token: str) -> None:
    sid = token_secret(email)
    r = gcp.post(f"{SM}?secretId={sid}", json={"replication": {"automatic": {}},
                                                 "labels": {"app": "vraag-monitor"}}, timeout=30)
    if r.status_code not in (200, 409):
        r.raise_for_status()
    data = base64.b64encode(json.dumps({"email": email, "refresh_token": refresh_token}).encode()).decode()
    gcp.post(f"{SM}/{sid}:addVersion", json={"payload": {"data": data}}, timeout=30).raise_for_status()
    # oudere versies uitschakelen: er is er altijd maar één geldig
    versies = gcp.get(f"{SM}/{sid}/versions", timeout=30).json().get("versions", [])
    for v in sorted(versies, key=lambda v: v["createTime"])[:-1]:
        if v.get("state") == "ENABLED":
            gcp.post(f"https://secretmanager.googleapis.com/v1/{v['name']}:disable", json={}, timeout=30)


def teken(data: dict) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    sig = hmac.new(client()["client_secret"].encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{raw}.{sig}"


def lees_ondertekend(state: str) -> dict | None:
    try:
        raw, sig = state.rsplit(".", 1)
    except ValueError:
        return None
    goed = hmac.new(client()["client_secret"].encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, goed):
        return None
    data = json.loads(base64.urlsafe_b64decode(raw.encode()))
    return data if time.time() - data.get("t", 0) < 1800 else None


def set_uit_param(p: str) -> dict | None:
    if not p:
        return None
    try:
        s = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except Exception:
        return None
    verplicht = ("id", "klant", "site", "gsc_property", "sheet_id")
    return s if all(str(s.get(k) or "").strip() for k in verplicht) else None


def registreer(s: dict, email: str, naam: str) -> None:
    rijen = gcp.get(f"https://sheets.googleapis.com/v4/spreadsheets/{REGISTER}/values/Sets!A1:A", timeout=30).json().get("values", [])
    rij = [s["id"], s["klant"], s["site"], naam or s.get("consultant", ""), email,
           f"https://docs.google.com/spreadsheets/d/{s['sheet_id']}", s.get("tab") or "Vraag-monitor",
           s["gsc_property"], s.get("ga4_property", ""), "Ja", time.strftime("%Y-%m-%d %H:%M")]
    ids = [r[0] if r else "" for r in rijen]
    if s["id"] in ids:
        nr = ids.index(s["id"]) + 1
        rij[10] = ""  # Aangemaakt niet overschrijven
        rng = f"Sets!A{nr}:J{nr}"
        rij = rij[:10]
    else:
        nr = max(len(rijen), 1) + 1
        rng = f"Sets!A{nr}:K{nr}"
    gcp.put(f"https://sheets.googleapis.com/v4/spreadsheets/{REGISTER}/values/{rng}?valueInputOption=RAW",
            json={"values": [rij]}, timeout=30).raise_for_status()


PAGINA = """<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vraag-monitor</title><style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#1E0032;color:#fff;
font:17px/1.55 Inter,Arial,sans-serif}}main{{max-width:520px;padding:32px;text-align:center}}h1{{font:400 34px/1.1 Georgia,serif;margin:0 0 14px}}
.hl{{color:#784DFF}}p{{color:#d9d0f0}}</style></head><body><main><h1>{titel}</h1><p>{tekst}</p></main></body></html>"""


def pagina(titel: str, tekst: str, status: int = 200):
    return PAGINA.format(titel=titel, tekst=tekst), status


@app.get("/")
def thuis():
    return pagina("Vraag-monitor", "Open de artifact <b>Vraag-monitor instellen</b> in Claude om een vragenset te starten.")


@app.get("/koppel")
def koppel():
    s = set_uit_param(request.args.get("set", ""))
    hint = (s or {}).get("consultant_email") or request.args.get("email", "")
    state = teken({"set": s, "t": int(time.time()), "n": secrets.token_hex(4)})
    params = {"client_id": client()["client_id"], "redirect_uri": request.url_root.rstrip("/").replace("http://", "https://") + "/callback",
              "response_type": "code", "scope": " ".join(SCOPES), "access_type": "offline",
              "include_granted_scopes": "true", "state": state, "hd": DOMEIN}
    if hint:
        params["login_hint"] = hint
    if not (hint and heeft_token(hint)) or request.args.get("opnieuw"):
        params["prompt"] = "consent"  # alleen zo geeft Google een refresh token
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@app.get("/callback")
def callback():
    if request.args.get("error"):
        return pagina("Niet gekoppeld", "Je hebt geen toestemming gegeven. Sluit dit venster en probeer het opnieuw vanuit de artifact.", 400)
    data = lees_ondertekend(request.args.get("state", ""))
    if not data:
        return pagina("Verlopen", "Deze koppeling is verlopen. Start opnieuw vanuit de artifact.", 400)
    redirect_uri = request.url_root.rstrip("/").replace("http://", "https://") + "/callback"
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": request.args.get("code"), "client_id": client()["client_id"], "client_secret": client()["client_secret"],
        "redirect_uri": redirect_uri, "grant_type": "authorization_code"}, timeout=30)
    if r.status_code != 200:
        return pagina("Er ging iets mis", "Google weigerde de koppeling. Probeer het opnieuw vanuit de artifact.", 400)
    tok = r.json()
    info = requests.get("https://openidconnect.googleapis.com/v1/userinfo",
                        headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=30).json()
    email, naam = info.get("email", ""), info.get("name", "")
    if not email.lower().endswith("@" + DOMEIN) or not info.get("email_verified"):
        return pagina("Alleen Follo-accounts", f"Log in met je @{DOMEIN}-account.", 403)
    gegeven = set(tok.get("scope", "").split())
    ontbreekt = [s for s in SCOPES[2:] if s not in gegeven]
    if ontbreekt:
        return pagina("Toestemming onvolledig", "Vink alle vakjes aan op het Google-scherm, anders kan de monitor niet meten. Start opnieuw vanuit de artifact.", 400)
    if tok.get("refresh_token"):
        bewaar_token(email, tok["refresh_token"])
    elif not heeft_token(email):
        terug = {"opnieuw": "1", "email": email}
        if data.get("set"):
            terug["set"] = base64.urlsafe_b64encode(json.dumps(data["set"]).encode()).decode().rstrip("=")
        return redirect("/koppel?" + urlencode(terug))
    s = data.get("set")
    if s:
        registreer(s, email, naam)
        return pagina('<span class="hl">Gestart</span>', f"{html.escape(s['klant'])} is aangemeld met jouw account ({html.escape(email)}). "
                      "Binnen het uur (werkdagen) staat het tabblad Vraag-monitor gevuld in je sheet. Je kunt dit venster sluiten.")
    return pagina('<span class="hl">Gekoppeld</span>', f"De monitor meet je sets nu met {html.escape(email)}. Je kunt dit venster sluiten.")
