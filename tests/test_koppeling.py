"""Koppelservice zonder echte Google: login, toegangstest, register en status in de sheet."""

import importlib.util
import pathlib
from urllib.parse import parse_qs, urlparse

import pytest

spec = importlib.util.spec_from_file_location("koppeling_app", pathlib.Path(__file__).parents[1] / "koppeling" / "app.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)

SET = {"id": "fishstorexl-paa", "klant": "FishStoreXL", "site": "https://www.fishstorexl.nl",
       "gsc_property": "https://www.fishstorexl.nl/", "sheet_id": "1t6HwjTt0IrIIMgl5VQhl0Af8b13hRmNPE6jHu6fb9ZI",
       "ga4_property": "479837621", "consultant_email": "finn.kops@folloagency.com"}


class Antwoord:
    def __init__(self, status=200, data=None):
        self.status_code, self._d = status, data or {}
        self.ok = status < 400

    def json(self):
        return self._d


@pytest.fixture
def omgeving(monkeypatch):
    log = {"register": [], "meta": [], "tokens": {}}
    monkeypatch.setattr(app, "client", lambda: {"client_id": "cid", "client_secret": "geheim"})
    monkeypatch.setattr(app, "heeft_token", lambda e: e in log["tokens"])
    monkeypatch.setattr(app, "bewaar_token", lambda e, t: log["tokens"].__setitem__(e, t))
    monkeypatch.setattr(app, "registreer", lambda s, e, n: log["register"].append((s["id"], e)))
    gsc_status = {"code": 200}

    def post(url, **kw):
        if "oauth2.googleapis.com/token" in url:
            return Antwoord(200, {"access_token": "at", "refresh_token": "rt", "scope": " ".join(app.SCOPES)})
        if "searchAnalytics" in url:
            return Antwoord(gsc_status["code"])
        if ":batchUpdate" in url:
            log["meta"].append(kw["json"])
            return Antwoord()
        return Antwoord()

    def get(url, **kw):
        if "userinfo" in url:
            return Antwoord(200, {"email": "Finn.Kops@folloagency.com", "email_verified": True, "name": "Finn"})
        return Antwoord()

    monkeypatch.setattr(app.requests, "post", post)
    monkeypatch.setattr(app.requests, "get", get)
    log["gsc"] = gsc_status
    return log


def doorloop(c, s=SET):
    r = c.get("/koppel?set=" + app.b64_json(s))
    assert r.status_code == 302
    q = parse_qs(urlparse(r.location).query)
    assert q["hd"] == ["folloagency.com"] and q["login_hint"] == [s["consultant_email"]] and q["prompt"] == ["consent"]
    return c.get(f"/callback?code=x&state={q['state'][0]}")


def test_activeren_test_toegang_en_registreert(omgeving):
    c = app.app.test_client()
    r = doorloop(c)
    body = r.get_data(as_text=True)
    assert r.status_code == 200 and "Gestart" in body and "✓ Search Console" in body
    assert omgeving["tokens"] == {"finn.kops@folloagency.com": "rt"}
    assert omgeving["register"] == [("fishstorexl-paa", "finn.kops@folloagency.com")]
    meta = omgeving["meta"][0]["requests"][1]["createDeveloperMetadata"]["developerMetadata"]
    assert meta["metadataKey"] == "vraagmonitor.koppeling.fishstorexl-paa" and '"search_console": "OK"' in meta["metadataValue"]


def test_geen_toegang_search_console_geeft_uitleg(omgeving):
    omgeving["gsc"]["code"] = 403
    body = doorloop(app.app.test_client()).get_data(as_text=True)
    assert "Bijna klaar" in body and "toe te voegen in Search Console" in body
    assert omgeving["register"]  # toch geregistreerd: meet vanzelf zodra de toegang er is


def test_rommel_en_verlopen_links():
    c = app.app.test_client()
    assert c.get("/koppel?set=abc").status_code == 400
    assert app.set_uit_param(app.b64_json({**SET, "sheet_id": "../x"})) is None
    oud = app.teken({"t": 0}, "geheim")
    assert app.lees_ondertekend(oud, "geheim") is None
    assert app.lees_ondertekend(app.teken({"t": 9e12}, "geheim"), "ander") is None
