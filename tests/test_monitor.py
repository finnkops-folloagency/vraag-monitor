import json
import re
from datetime import date

from tests.fake import FakeGoogle
from vraagmonitor.config import SetConfig
from vraagmonitor.gsc import maanden, pad, vensters
from vraagmonitor.matcher import Matcher, key, query_regex
from vraagmonitor.monitor import draai_set, is_nieuw_werk, parse_datum, vind_sets, werk_historie_bij
from vraagmonitor.tabel import NAMEN

VANDAAG = date(2026, 12, 17)
NU, JAAR = date(2026, 12, 1), date(2025, 12, 1)
SITE = "https://www.fishstorexl.nl"


def cfg(**kw):
    return SetConfig(id="fsxl", klant="FishStoreXL", site=SITE, gsc_property=SITE + "/", sheet_id="S",
                     ga4_property="123", **kw)


def gsc():
    return [
        (NU, "wat is een goede bellyboat", SITE + "/bellyboats/", 600, 30, 4.0),
        (NU, "wat is goede bellyboat", SITE + "/blog/bellyboat-kopen/", 400, 10, 9.0),
        (JAAR, "wat is een goede bellyboat", SITE + "/bellyboats/", 500, 50, 3.0),
        (date(2026, 5, 20), "wat is een goede bellyboat", SITE + "/bellyboats/", 100, 4, 8.0),
        (NU, "welke hengel voor snoek", SITE + "/vishengels/", 300, 12, 6.0),
        (JAAR, "welke hengel voor snoek", SITE + "/vishengels/", 300, 40, 2.0),
        (NU, "wat is een goede bellyboat motor", SITE + "/x/", 999, 99, 1.0),
        (NU, "bellyboat kopen", SITE + "/bellyboats/", 200, 30, 2.0),       # ander zoekwoord op dezelfde pagina
    ]


def ga():
    return [(NU, "/bellyboats/", 80, 1200.0), (JAAR, "/bellyboats/", 40, 600.0)]


def sheet(rijen=None, import_rijen=None):
    tabs = {"Blad1": [["iets"]]}
    if rijen is not None:
        tabs["Vraag-monitor"] = [list(NAMEN)] + rijen
    if import_rijen is not None:
        tabs["Vraag-monitor import"] = [["Vraag", "Zoekvolume", "Bron"]] + import_rijen
    return {"S": tabs}


def rij_dict(g, nr):
    grid = g.sheets["S"]["Vraag-monitor"]
    kop = grid[0]
    r = grid[nr - 1] + [""] * len(kop)
    return dict(zip(kop, r))


def test_matcher_en_vensters():
    m = Matcher({"A": "Wat is een goede bellyboat?"})
    assert m.ids("wat is goede bellyboat") == ["A"] and m.ids("wat is een goede bellyboat motor") == []
    # varianten: zonder vraagwoorden, meervoud, volgorde, tikfout, los/aaneen
    assert key("Hoe oud wordt een karper?") == key("hoe oud worden karpers") == key("karper oud")
    for q in ("goede bellyboat", "goede bellyboot", "goede belly boat", "bellyboat goede?"):
        assert m.ids(q) == ["A"], q
    assert m.ids("bellyboat kopen") == [] and m.ids("goede boot") == []
    rx = query_regex(["Wat is een goede bellyboat?"])
    assert re.search(rx, "goede bellyboat") and re.search(rx, "wat is een bellyboat") and not re.search(rx, "karper")
    assert vensters(VANDAAG)["nu"] == (date(2026, 11, 17), date(2026, 12, 14))
    assert [m[0] for m in maanden(VANDAAG)][-1] == "2026-11" and len(maanden(VANDAAG)) == 15
    assert pad("https://x.nl/a/?b=1") == "/a/" and pad("a/") == "/a/"


def test_nieuwe_set_maakt_tabblad_en_importeert():
    g = FakeGoogle(gsc(), sheet(import_rijen=[["Wat is een goede bellyboat?", "1.300", "Ahrefs"],
                                              ["wat is goede bellyboat", "50", "Ahrefs"],      # dubbel
                                              ["Welke hengel voor snoek?", "720", "PAA"]]), ga())
    st = draai_set(cfg(), g, VANDAAG)
    assert "Vraag-monitor import" not in g.sheets["S"]                 # import opgeruimd
    assert g.sheets["S"]["Vraag-monitor"][0] == NAMEN
    a, b = rij_dict(g, 2), rij_dict(g, 3)
    assert (a["Vraag-ID"], a["Zoekvolume"], a["Status"], a["Bron"]) == ("V00001", 1300, "Actief", "Ahrefs")
    assert b["Vraag-ID"] == "V00002"
    assert st.nieuw_geimporteerd == 2 and st.dubbel_overgeslagen == 1
    assert a["Vertoningen 28d"] == 1000 and a["Kliks 28d"] == 40 and a["Positie"] == 6.0
    assert a["Vertoningen Δ% 12m"] == 1.0 and a["Kliks Δ% 12m"] == -0.2
    assert a["Signaal"] == "Kannibalisatie" and "/blog/bellyboat-kopen/ 40%" in a["Toelichting"]
    assert a["Top-URL"] == "/bellyboats/" and a["Aantal URL's"] == 2
    assert a["Sessies top-URL"] == 80 and a["Omzet top-URL"] == 1200.0 and a["Omzet top-URL Δ%"] == 1.0
    # omzet per vraag: de helft van de kliks op /bellyboats/ komt van deze vraag
    assert a["Omzet vraag (geschat)"] == 600.0
    assert a["Gematchte zoekopdrachten"].startswith("2: wat is een goede bellyboat (600) | wat is goede bellyboat (400)")
    assert a["Vergelijking"] == "28 dagen t.o.v. vorig jaar" and a["Vertoningen vergelijkperiode"] == 500
    assert a["Vertoningen per maand"].split("; ")[3] == "500" and a["Vertoningen per maand"].split("; ")[8] == "100"
    assert b["Signaal"] == "Daler" and "Kliks -70%" in b["Toelichting"] and "positie 2,0 → 6,0" in b["Toelichting"]
    s = g.status("S", "fsxl")
    assert s["search_console"] == "OK" and s["ga4"] == "OK" and s["met_data"] == 2


def test_invoer_blijft_staan_en_acties_worden_gemeten():
    leeg = [""] * len(NAMEN)

    def rij(**kw):
        r = list(leeg)
        for k, v in kw.items():
            r[NAMEN.index(k)] = v
        return r
    rijen = [rij(**{"Vraag-ID": "V00007", "Vraag": "Wat is een goede bellyboat?", "Status": "Actief",
                    "Doelpagina": "https://www.fishstorexl.nl/bellyboats/", "Cluster": "Bellyboats",
                    "Actiedatum": "01-06-2026", "Actie": "Content update", "Actie omschrijving": "FAQ"}),
             rij(**{"Vraag": "Welke hengel voor snoek?"}),                                  # zonder ID geplakt
             rij(**{"Vraag-ID": "V00009", "Vraag": "Is swingen vreemdgaan?", "Status": "Gepauzeerd"}),
             rij(**{"Vraag-ID": "V00010", "Vraag": "wat is goede bellyboat", "Status": "Actief"})]
    g = FakeGoogle(gsc(), sheet(rijen), ga())
    draai_set(cfg(), g, VANDAAG)
    a = rij_dict(g, 2)
    assert a["Cluster"] == "Bellyboats" and a["Doelpagina"] == "https://www.fishstorexl.nl/bellyboats/"
    assert a["Doelpagina rankt"] == "Ja"
    assert a["Kliks voor actie"] == 4 and a["Positie voor actie"] == 8.0 and a["Kliks na actie"] == 0
    assert a["Actiehistorie"].startswith("2026-06-01 · Content update · FAQ · kliks 4→0")
    b = rij_dict(g, 3)
    assert b["Vraag-ID"] == "V00011" and b["Status"] == "Actief"                       # volgende vrije ID
    assert rij_dict(g, 4)["Signaal"] == "Gepauzeerd" and rij_dict(g, 4)["Vertoningen 28d"] == ""
    assert rij_dict(g, 5)["Signaal"] == "Variant" and "V00007" in rij_dict(g, 5)["Toelichting"]
    # tweede run: actie niet opnieuw meten, historie blijft één regel
    n = len(g.calls)
    draai_set(cfg(), g, VANDAAG)
    assert len(rij_dict(g, 2)["Actiehistorie"].split("\n")) == 1
    assert len(g.calls) - n == 5 + 15 + 3      # geen actievensters meer; +1 pagina's vergelijkperiode, +2 kliks per pagina


def test_nieuwe_actie_voegt_regel_toe_aan_historie():
    h = werk_historie_bij("2026-06-01 · Content update · kliks 4→0", "2026-11-01 · FAQ toegevoegd · kliks voor 3")
    assert h.split("\n")[0].startswith("2026-11-01") and len(h.split("\n")) == 2


def test_sets_uit_register_en_pauze_uit_sheet():
    from vraagmonitor.monitor import instellingen_uit_sheet
    reg = {"Sets": [["Set-ID"], ["fsxl", "FishStoreXL", SITE, "Finn", "finn@folloagency.com",
                                 "https://docs.google.com/spreadsheets/d/S/edit", "Vraag-monitor", SITE + "/", "123", "Ja", "x"],
                    ["kapot", "Zonder sheet"]]}
    g = FakeGoogle(gsc(), {"R": reg, **sheet(import_rijen=[["Welke hengel voor snoek?", "", ""]])}, ga())
    sets, fouten = vind_sets(g, "R")
    assert [s.id for s, _ in sets] == ["fsxl"] and sets[0][1] == 2 and len(fouten) == 1
    cfg = sets[0][0]
    assert cfg.sheet_id == "S" and cfg.consultant_email == "finn@folloagency.com" and cfg.actief
    assert is_nieuw_werk(cfg, g)
    draai_set(cfg, g, VANDAAG)
    assert not is_nieuw_werk(cfg, g)
    g.sheets["S"]["Vraag-monitor"].append(["", "Nieuwe vraag zonder id?"])
    assert is_nieuw_werk(cfg, g)
    g.meta["S"] = [{"metadataKey": "vraagmonitor.set", "metadataValue": json.dumps({"id": "fsxl", "actief": False, "ga4_property": "999"})}]
    cfg = instellingen_uit_sheet(cfg, g)
    assert not cfg.actief and cfg.ga4_property == "999"


def test_geen_toegang_search_console_wordt_gemeld():
    from vraagmonitor.google import GoogleError

    class Dicht(FakeGoogle):
        def search_analytics(self, site, body):
            raise GoogleError(403, "forbidden")
    g = Dicht(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "", ""]]))
    st = draai_set(cfg(), g, VANDAAG)
    assert st.search_console.startswith("Geen toegang")


def test_datums():
    assert parse_datum("01-11-2026") == date(2026, 11, 1) == parse_datum("2026-11-01") == parse_datum("46327")


def test_oude_indeling_wordt_omgezet_en_actietabblad_gemaakt():
    oude_kop = ["Groei 12m", "Vraag-ID", "Vraag", "Zoekvolume", "Cluster", "Doelpagina", "Prioriteit", "Status", "Actiedatum",
                "Actie", "Actie omschrijving", "Signaal", "Toelichting", "Vertoningen 28d"]
    g = FakeGoogle(gsc(), {"S": {"Blad1": [["x"]], "Vraag-monitor": [oude_kop,
                   ["-50%", "V00001", "Welke hengel voor snoek?", "500", "Hengels", "/vishengels/", "1", "Actief", "", "", "", "", "", ""]]}}, ga())
    draai_set(cfg(), g, VANDAAG)
    kop = g.sheets["S"]["Vraag-monitor"][0]
    assert kop[:len(NAMEN)] == list(NAMEN)
    r = rij_dict(g, 2)
    assert r["Vraag-ID"] == "V00001" and r["Doelpagina"] == "/vishengels/" and r["Cluster"] == "Hengels"
    assert r["Signaal"] == "Daler" and r["Wat te doen"].startswith("Herstellen") and r["Impact"] == 500
    assert "Vraag-monitor acties" in g.sheets["S"] and "Groei 12m" not in kop
    assert r["Groei zichtbaarheid"] == 0.0 and r["Groei kliks"] == -0.7
    trend = [x for x in g.sheets["S"]["Vraag-monitor acties"] if len(x) > 10 and str(x[8])[:2] == "20"]
    assert trend and trend[-1][8] == "2026-11" and sum(x[9] for x in trend) > 0
    f = "".join(v for v in g.formules.values() if str(v).startswith("="))
    assert "ARRAY_CONSTRAIN(CHOOSECOLS(SORT(FILTER('Vraag-monitor'!A2:" in f and "," not in f


def test_grafiek_altijd_zelfde_ontwerp_en_data_eerst():
    from vraagmonitor import overzicht
    spec = overzicht.grafiek_spec(7)["basicChart"]
    assert [s["type"] for s in spec["series"]] == ["LINE", "LINE"]
    assert [s["targetAxis"] for s in spec["series"]] == ["LEFT_AXIS", "RIGHT_AXIS"]
    volgorde = []

    class Spion(FakeGoogle):
        def sheets_put(self, sid, rng, values):
            if "acties'!I2" in rng:
                volgorde.append("data")
            return super().sheets_put(sid, rng, values)

        def sheets_batch_update(self, sid, reqs):
            if any("addChart" in r for r in reqs):
                volgorde.append("grafiek")
            return super().sheets_batch_update(sid, reqs)

    g = Spion(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "", ""]]), ga())
    draai_set(cfg(), g, VANDAAG)
    assert volgorde.index("data") < volgorde.index("grafiek")


def test_zoekopdracht_telt_maar_bij_een_vraag():
    """Geen dubbeltelling: een zoekopdracht hoort bij hoogstens één vraag, en alleen als alle kernwoorden gelijk zijn."""
    m = Matcher({"A": "Wat is een goede bellyboat?", "B": "Hoe duur is een bellyboat?", "C": "Goede belly boat?",
                 "D": "Wat is een bellyboat?"})
    for q in ("goede bellyboat", "goede belly boat", "bellyboat duur", "bellyboat", "belly boat", "bellyboat kopen"):
        assert len(m.ids(q)) <= 1, q
    assert m.ids("bellyboat") == ["D"] and m.ids("bellyboat kopen") == [] and m.ids("bellyboat duur") == ["B"]


def test_codewijziging_wordt_bij_volgende_run_overal_doorgevoerd():
    """Een kolom die de monitor niet meer vult verdwijnt; een nieuwe kolom komt op zijn plek; eigen kolommen blijven."""
    import json as _json
    g = FakeGoogle(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "", ""]]), ga())
    draai_set(cfg(), g, VANDAAG)
    grid = g.sheets["S"]["Vraag-monitor"]
    for rij, extra in zip(grid, [["Oude monitorkolom", "Eigen notitie"], ["x", "mijn tekst"]]):
        rij.extend(extra)
    sid = list(g.sheets["S"]).index("Vraag-monitor")
    g.meta["S"] = [m for m in g.meta["S"] if not m["metadataKey"].startswith(f"vraagmonitor.kolommen.{sid}")
                   and not m["metadataKey"].startswith(f"vraagmonitor.layout.{sid}")]
    g.meta["S"] += [{"metadataKey": f"vraagmonitor.kolommen.{sid}", "metadataValue": _json.dumps(["Oude monitorkolom"])},
                    {"metadataKey": f"vraagmonitor.layout.{sid}", "metadataValue": "oud"}]
    draai_set(cfg(), g, VANDAAG)
    kop = g.sheets["S"]["Vraag-monitor"][0]
    assert "Oude monitorkolom" not in kop and kop[-1] == "Eigen notitie" and kop[:len(NAMEN)] == list(NAMEN)
    assert rij_dict(g, 2)["Eigen notitie"] == "mijn tekst"
