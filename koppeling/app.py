"""Follo vraag-monitor koppelservice.

Eén taak: een consultant logt in met zijn @folloagency.com Google-account en geeft de
monitor toestemming om namens hem Search Console, GA4 en zijn sheets te lezen en te
schrijven. Daarna gebeurt er meteen drie dingen:

1. De toestemming (refresh token) gaat versleuteld naar Google Secret Manager.
2. De service test of dit account de klantsheet, de Search Console-property en GA4
   echt kan openen, en zet de uitkomst in de sheet (metadata `vraagmonitor.koppeling.<id>`).
   De artifact leest die uitkomst en laat de consultant direct zien of alles klopt.
3. De set komt in het register en er start meteen een meting voor alleen deze set
   (Cloud Run Job vraag-monitor-meting). Daarna meet de nachtelijke run hem mee.

Klanten zien niets: alles loopt via het account dat zij al toegang gaven.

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
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from functools import lru_cache
from urllib.parse import quote, urlencode

import requests
from flask import Flask, redirect, request

PROJECT = os.environ.get("GCP_PROJECT", "follo-planner")
REGISTER = os.environ.get("REGISTER_ID", "")
DOMEIN = os.environ.get("DOMEIN", "folloagency.com")
DATA_SCOPES = [
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]
SCOPES = ["openid", "email", "profile", *DATA_SCOPES]
SM = f"https://secretmanager.googleapis.com/v1/projects/{PROJECT}/secrets"
SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
META_KOPPELING = "vraagmonitor.koppeling"
NL = ZoneInfo("Europe/Amsterdam")

app = Flask(__name__)


@lru_cache(maxsize=1)
def gcp():
    """Verbinding als het Follo service account (kluis en register)."""
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform",
                                           "https://www.googleapis.com/auth/spreadsheets"])
    return AuthorizedSession(creds)


@lru_cache(maxsize=1)
def client() -> dict:
    r = gcp().get(f"{SM}/vm-oauth-client/versions/latest:access", timeout=30)
    r.raise_for_status()
    return json.loads(base64.b64decode(r.json()["payload"]["data"]))


def token_secret(email: str) -> str:
    return "vm-token-" + hashlib.sha256(email.lower().encode()).hexdigest()[:24]


def heeft_token(email: str) -> bool:
    return gcp().get(f"{SM}/{token_secret(email)}/versions/latest", timeout=30).status_code == 200


def bewaar_token(email: str, refresh_token: str) -> None:
    sid = token_secret(email)
    r = gcp().post(f"{SM}?secretId={sid}", json={"replication": {"automatic": {}},
                                                   "labels": {"app": "vraag-monitor"}}, timeout=30)
    if r.status_code not in (200, 409):
        r.raise_for_status()
    data = base64.b64encode(json.dumps({"email": email, "refresh_token": refresh_token}).encode()).decode()
    gcp().post(f"{SM}/{sid}:addVersion", json={"payload": {"data": data}}, timeout=30).raise_for_status()
    # oudere versies uitschakelen: er is er altijd maar één geldig
    versies = gcp().get(f"{SM}/{sid}/versions", timeout=30).json().get("versions", [])
    for v in sorted(versies, key=lambda v: v["createTime"])[:-1]:
        if v.get("state") == "ENABLED":
            gcp().post(f"https://secretmanager.googleapis.com/v1/{v['name']}:disable", json={}, timeout=30)


# Ondertekende state ------------------------------------------------------------------------

def _sig(raw: str, sleutel: str) -> str:
    return hmac.new(sleutel.encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]


def teken(data: dict, sleutel: str) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    return f"{raw}.{_sig(raw, sleutel)}"


def lees_ondertekend(state: str, sleutel: str, max_leeftijd: int = 1800) -> dict | None:
    try:
        raw, sig = state.rsplit(".", 1)
        if not hmac.compare_digest(sig, _sig(raw, sleutel)):
            return None
        data = json.loads(base64.urlsafe_b64decode(raw.encode()))
    except Exception:
        return None
    return data if time.time() - data.get("t", 0) < max_leeftijd else None


# Set uit de artifact ------------------------------------------------------------------------

VELDEN = {"id": r"[\w-]{3,80}", "sheet_id": r"[\w-]{20,100}", "gsc_property": r"(sc-domain:|https?://)\S{3,300}",
          "ga4_property": r"\d{0,20}"}


def b64_json(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data, ensure_ascii=False).encode()).decode().rstrip("=")


def set_uit_param(p: str) -> dict | None:
    if not p:
        return None
    try:
        s = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except Exception:
        return None
    if not isinstance(s, dict):
        return None
    s = {k: str(v if v is not None else "").strip()[:300] for k, v in s.items()
         if k in ("id", "klant", "site", "gsc_property", "sheet_id", "tab", "ga4_property", "consultant", "consultant_email")}
    if not all(s.get(k) for k in ("id", "klant", "site", "gsc_property", "sheet_id")):
        return None
    if not all(re.fullmatch(rx, s.get(k, "")) for k, rx in VELDEN.items()):
        return None
    s["tab"] = s.get("tab") or "Vraag-monitor"
    return s


# Toegangstest met het account van de consultant -----------------------------------------------

def test_toegang(token: str, s: dict) -> dict:
    """Kan dit account de sheet, Search Console en GA4 echt openen? Per onderdeel 'OK' of uitleg."""
    h = {"Authorization": f"Bearer {token}"}
    uit = {}
    r = requests.get(f"{SHEETS}/{s['sheet_id']}?fields=properties.title", headers=h, timeout=30)
    uit["sheet"] = "OK" if r.ok else ("Geen bewerkrechten op deze sheet" if r.status_code in (403, 404) else f"Fout {r.status_code}")
    eind = date.today() - timedelta(days=3)
    r = requests.post(f"https://www.googleapis.com/webmasters/v3/sites/{quote(s['gsc_property'], safe='')}/searchAnalytics/query",
                      headers=h, json={"startDate": (eind - timedelta(days=6)).isoformat(), "endDate": eind.isoformat(),
                                       "rowLimit": 1}, timeout=30)
    uit["search_console"] = "OK" if r.ok else ("Geen toegang tot deze property" if r.status_code in (401, 403) else f"Fout {r.status_code}")
    if s.get("ga4_property"):
        r = requests.post(f"https://analyticsdata.googleapis.com/v1beta/properties/{s['ga4_property']}:runReport", headers=h,
                          json={"dateRanges": [{"startDate": "7daysAgo", "endDate": "yesterday"}],
                                "metrics": [{"name": "sessions"}], "limit": 1}, timeout=30)
        uit["ga4"] = "OK" if r.ok else ("Geen toegang tot deze GA4-property" if r.status_code in (401, 403) else f"Fout {r.status_code}")
    else:
        uit["ga4"] = "Niet ingesteld"
    return uit


def schrijf_koppeling(token: str, s: dict, info: dict) -> None:
    """Uitkomst in de klantsheet zetten, zodat de artifact hem direct kan tonen."""
    sleutel = f"{META_KOPPELING}.{s['id']}"
    requests.post(f"{SHEETS}/{s['sheet_id']}:batchUpdate", headers={"Authorization": f"Bearer {token}"}, json={"requests": [
        {"deleteDeveloperMetadata": {"dataFilter": {"developerMetadataLookup": {"metadataKey": sleutel}}}},
        {"createDeveloperMetadata": {"developerMetadata": {"metadataKey": sleutel, "metadataValue": json.dumps(info, ensure_ascii=False),
                                                           "location": {"spreadsheet": True}, "visibility": "DOCUMENT"}}}]},
                  timeout=30)


def registreer(s: dict, email: str, naam: str) -> None:
    rijen = gcp().get(f"{SHEETS}/{REGISTER}/values/Sets!A1:A", timeout=30).json().get("values", [])
    rij = [s["id"], s["klant"], s["site"], naam or s.get("consultant", ""), email,
           f"https://docs.google.com/spreadsheets/d/{s['sheet_id']}", s["tab"],
           s["gsc_property"], s.get("ga4_property", ""), "Ja", datetime.now(NL).strftime("%Y-%m-%d %H:%M")]
    ids = [r[0] if r else "" for r in rijen]
    if s["id"] in ids:
        nr = ids.index(s["id"]) + 1
        rng, rij = f"Sets!A{nr}:J{nr}", rij[:10]  # Aangemaakt niet overschrijven
    else:
        nr = max(len(rijen), 1) + 1
        rng = f"Sets!A{nr}:K{nr}"
    gcp().put(f"{SHEETS}/{REGISTER}/values/{rng}?valueInputOption=RAW", json={"values": [rij]}, timeout=30).raise_for_status()


def start_meting(set_id: str) -> bool:
    """Meet alleen deze set meteen (Cloud Run Job), zodat de consultant niet tot de nacht hoeft te wachten."""
    job = os.environ.get("MEETJOB")
    if not job:
        return False
    url = (f"https://run.googleapis.com/v2/projects/{PROJECT}/locations/{os.environ.get('REGIO', 'europe-west4')}"
           f"/jobs/{job}:run")
    try:
        r = gcp().post(url, json={"overrides": {"containerOverrides": [{"args": ["run", set_id]}]}}, timeout=30)
        if not r.ok:
            print(f"meting starten mislukt: {r.status_code} {r.text[:300]}", flush=True)
        return r.ok
    except Exception as e:
        print(f"meting starten mislukt: {e}", flush=True)
        return False


# Pagina's ------------------------------------------------------------------------------------

PAGINA = """<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vraag-monitor</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Serif+Text&family=Inter:wght@300;600&display=swap">
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#1E0032;color:#fff;font:300 17px/1.55 Inter,Arial,sans-serif}}
main{{max-width:560px;padding:32px}}h1{{font:400 38px/1.1 "DM Serif Text",Georgia,serif;margin:0 0 14px}}.hl{{color:#784DFF}}p{{color:#d9d0f0}}
ul{{list-style:none;padding:0;margin:18px 0}}li{{background:#2a1145;border-radius:14px;padding:12px 16px;margin:8px 0}}
li b{{font-weight:600}}.ok b{{color:#6fe3b8}}.nee b{{color:#ffb98a}}li span{{display:block;font-size:14px;color:#bfb6d6}}</style></head>
<body><main><h1>{titel}</h1>{inhoud}</main></body></html>"""

UITLEG = {
    "sheet": "Vraag de eigenaar van de sheet om {email} als Bewerker toe te voegen.",
    "search_console": "Vraag de klant om {email} toe te voegen in Search Console (Instellingen, Gebruikers), "
                      "of kies in de artifact de property waar je wel toegang toe hebt.",
    "ga4": "Vraag de klant om {email} als Lezer toe te voegen in GA4 (Beheer, Toegangsbeheer). Zonder GA4 meet de monitor alles behalve omzet.",
}
NAMEN = {"sheet": "Klantsheet", "search_console": "Search Console", "ga4": "GA4"}


def pagina(titel: str, inhoud: str, status: int = 200):
    return PAGINA.format(titel=titel, inhoud=inhoud), status


def tekst(t: str) -> str:
    return f"<p>{t}</p>"


def checklijst(toegang: dict, email: str) -> str:
    regels = []
    for k in ("sheet", "search_console", "ga4"):
        v = toegang.get(k, "")
        if v == "Niet ingesteld":
            continue
        ok = v == "OK"
        uitleg = "" if ok else f"<span>{html.escape(v)}. {html.escape(UITLEG[k].format(email=email))}</span>"
        regels.append(f'<li class="{"ok" if ok else "nee"}"><b>{"✓" if ok else "!"} {NAMEN[k]}</b>{uitleg}</li>')
    return "<ul>" + "".join(regels) + "</ul>"


def redirect_uri() -> str:
    return request.url_root.rstrip("/").replace("http://", "https://") + "/callback"


@app.get("/")
def thuis():
    return pagina("Vraag-monitor", tekst("Open de artifact <b>Vraag-monitor instellen</b> in Claude om een vragenset te starten."))


@app.get("/gezond")
def gezond():
    return {"ok": True}


@app.get("/koppel")
def koppel():
    s = set_uit_param(request.args.get("set", ""))
    if request.args.get("set") and not s:
        return pagina("Link klopt niet", tekst("Deze activatielink is onvolledig. Open de artifact opnieuw en klik daar op Activeer."), 400)
    hint = (s or {}).get("consultant_email") or request.args.get("email", "")
    state = teken({"set": s, "t": int(time.time()), "n": secrets.token_hex(4)}, client()["client_secret"])
    params = {"client_id": client()["client_id"], "redirect_uri": redirect_uri(), "response_type": "code",
              "scope": " ".join(SCOPES), "access_type": "offline", "include_granted_scopes": "true",
              "state": state, "hd": DOMEIN}
    if hint.lower().endswith("@" + DOMEIN):
        params["login_hint"] = hint
    if request.args.get("opnieuw") or not (hint and heeft_token(hint)):
        params["prompt"] = "consent"  # alleen zo geeft Google een refresh token
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@app.get("/callback")
def callback():
    if request.args.get("error"):
        return pagina("Niet geactiveerd", tekst("Je hebt geen toestemming gegeven. Sluit dit venster en klik in de artifact opnieuw op Activeer."), 400)
    data = lees_ondertekend(request.args.get("state", ""), client()["client_secret"])
    if not data:
        return pagina("Verlopen", tekst("Deze link is verlopen. Klik in de artifact opnieuw op Activeer."), 400)
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": request.args.get("code"), "client_id": client()["client_id"], "client_secret": client()["client_secret"],
        "redirect_uri": redirect_uri(), "grant_type": "authorization_code"}, timeout=30)
    if r.status_code != 200:
        try:
            fout = r.json().get("error", "")
        except Exception:
            fout = ""
        print(f"token-uitwisseling mislukt: {r.status_code} {r.text[:300]}", flush=True)
        if fout == "invalid_client":
            client.cache_clear()  # nieuw secret in de kluis direct oppikken
        uitleg = {"invalid_client": "Het Client secret in de kluis (vm-oauth-client) klopt niet. De beheerder moet het opnieuw invoeren.",
                  "redirect_uri_mismatch": "De redirect-URL in de OAuth-client klopt niet met het adres van de koppelservice.",
                  "invalid_grant": "De inlogcode was al gebruikt of verlopen."}.get(fout, "")
        return pagina("Er ging iets mis", tekst(f"Google weigerde de koppeling ({html.escape(fout or str(r.status_code))}). {uitleg} "
                                                "Klik daarna in de artifact opnieuw op Activeer."), 400)
    tok = r.json()
    info = requests.get("https://openidconnect.googleapis.com/v1/userinfo",
                        headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=30).json()
    email, naam = info.get("email", "").lower(), info.get("name", "")
    if not email.endswith("@" + DOMEIN) or not info.get("email_verified"):
        return pagina("Alleen Follo-accounts", tekst(f"Log in met je @{DOMEIN}-account. Klik in de artifact opnieuw op Activeer."), 403)
    gegeven = set(tok.get("scope", "").split())
    if any(s not in gegeven for s in DATA_SCOPES):
        return pagina("Vink alles aan", tekst("Google vroeg om drie toestemmingen; zonder alle drie kan de monitor niet meten. "
                                              "Klik in de artifact opnieuw op Activeer en vink alle vakjes aan."), 400)
    if tok.get("refresh_token"):
        bewaar_token(email, tok["refresh_token"])
    elif not heeft_token(email):
        terug = {"opnieuw": "1", "email": email}
        if data.get("set"):
            terug["set"] = b64_json(data["set"])
        return redirect("/koppel?" + urlencode(terug))

    s = data.get("set")
    if not s:
        return pagina('<span class="hl">Geactiveerd</span>', tekst(f"De monitor meet je sets nu met {html.escape(email)}. Je kunt dit venster sluiten."))
    toegang = test_toegang(tok["access_token"], s)
    registreer(s, email, naam)
    if toegang["sheet"] == "OK":
        schrijf_koppeling(tok["access_token"], s, {"email": email, "tijd": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **toegang})
    alles = toegang["sheet"] == "OK" and toegang["search_console"] == "OK"
    gestart = alles and start_meting(s["id"])
    kop = '<span class="hl">Gestart</span>' if alles else "Bijna klaar"
    slot = ("De eerste meting loopt nu; binnen een kwartier staat het tabblad Vraag-monitor gevuld in je sheet. Je kunt dit venster sluiten."
            if gestart else "Je kunt dit venster sluiten. De eerste meting volgt vannacht om 05:00." if alles else
            "Zodra de toegang geregeld is, meet de monitor vanzelf in de nachtelijke run (05:00); je hoeft niets opnieuw te doen.")
    return pagina(kop, tekst(f"<b>{html.escape(s['klant'])}</b> is geactiveerd met {html.escape(email)}.") +
                  checklijst(toegang, email) + tekst(slot))
