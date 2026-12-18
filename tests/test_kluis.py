import base64
import json

from vraagmonitor.google import GoogleClient, GoogleError
from vraagmonitor.kluis import Kluis, token_secret


class SA:
    def __init__(self, geheimen):
        self.geheimen = geheimen

    def _call(self, method, url):
        naam = url.split("/secrets/")[1].split("/")[0]
        if naam not in self.geheimen:
            raise GoogleError(404, "niet gevonden")
        return {"payload": {"data": base64.b64encode(json.dumps(self.geheimen[naam]).encode()).decode()}}


def test_consultant_met_en_zonder_koppeling():
    sa = SA({"vm-oauth-client": {"client_id": "c", "client_secret": "s"},
             token_secret("Finn.Kops@folloagency.com"): {"email": "finn.kops@folloagency.com", "refresh_token": "rt"}})
    k = Kluis(sa, "p")
    assert isinstance(k.consultant("finn.kops@folloagency.com"), GoogleClient)   # hoofdletters maken niet uit
    assert k.consultant("iemand@folloagency.com") is None
    assert k.consultant("") is None


def test_zelfde_sleutel_als_koppelservice():
    import importlib.util
    import pathlib
    bron = pathlib.Path(__file__).parents[1] / "koppeling" / "app.py"
    tekst = bron.read_text()
    assert 'return "vm-token-" + hashlib.sha256(email.lower().encode()).hexdigest()[:24]' in tekst
    assert token_secret("A@b.nl") == token_secret("a@b.nl")
