"""De hele run: register lezen, per consultant meten, status terug in het register."""

from google.auth.exceptions import RefreshError

from tests.fake import FakeGoogle
from tests.test_monitor import SITE, ga, gsc, sheet
from vraagmonitor import cli


class Verlopen(FakeGoogle):
    def metadata(self, sid, sleutel):
        raise RefreshError("invalid_grant")


def rij(set_id, email, sheet_id):
    return [set_id, "Klant", SITE, "X", email, f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
            "Vraag-monitor", SITE + "/", "", "Ja", "x"]


def test_run_alle_per_consultant(monkeypatch):
    reg = {"Sets": [["Set-ID"], rij("a", "finn@folloagency.com", "S"), rij("b", "weg@folloagency.com", "S"),
                    rij("c", "nooit@folloagency.com", "S")]}
    sa = FakeGoogle([], {"R": reg})
    finn = FakeGoogle(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "", ""]]), ga())

    class Kluis:
        def __init__(self, *_):
            pass

        def consultant(self, email):
            return {"finn@folloagency.com": finn, "weg@folloagency.com": Verlopen([], {})}.get(email)

    monkeypatch.setattr(cli, "Kluis", Kluis)
    monkeypatch.setattr(cli, "haal_op", lambda url: __import__("vraagmonitor.content", fromlist=["Pagina"]).Pagina(url, status=404))
    monkeypatch.setattr(cli.GoogleClient, "from_env", classmethod(lambda c: sa))
    monkeypatch.setattr(cli, "installatie", lambda: {"register_id": "R"})
    assert cli.main(["run-alle"]) == 0
    status = {r[0]: r[11:] for r in sa.sheets["R"]["Sets"][1:]}
    assert status["a"][4] == "OK" and status["a"][1] == 1          # Search Console OK, 1 vraag
    assert status["b"][7].startswith("Koppeling verlopen")
    assert status["c"][7].startswith("Niet gekoppeld")
    assert finn.status("S", "a")["search_console"] == "OK"
