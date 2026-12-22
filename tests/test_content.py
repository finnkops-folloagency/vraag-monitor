from datetime import date

from tests.fake import FakeGoogle
from tests.test_monitor import NAMEN, VANDAAG, cfg, ga, gsc, rij_dict, sheet
from vraagmonitor.content import beoordeel, lees_html
from vraagmonitor.monitor import draai_set
from vraagmonitor.signalen import bepaal, wat_te_doen
from vraagmonitor.gsc import Meting

HTML = """<html><head><title>Vishengels kopen | FishStoreXL</title>
<script type="application/ld+json">{"@type": "WebPage", "dateModified": "2024-03-01"}</script></head>
<body><nav><h2>Welke hengel voor snoek menu</h2></nav>
<h1>Vishengels</h1><p>Wij verkopen hengels.</p>
<h2>Welke hengel voor snoek?</h2>
<p>""" + " ".join(["Een goede hengel is belangrijk voor elke visser die graag buiten is."] * 12) + """</p>
<h2>Levering</h2><p>Snel.</p></body></html>"""


def test_content_check_geeft_concrete_punten():
    p = lees_html("https://x.nl/vishengels/", HTML)
    assert p.gewijzigd == date(2024, 3, 1) and not p.faq_schema
    assert [t for _, _, t in p.koppen] == ["Vishengels", "Welke hengel voor snoek?", "Levering"]   # nav telt niet
    punten = beoordeel(p, "Welke hengel voor snoek?", "/vishengels/", VANDAAG)
    tekst = " ".join(punten)
    assert "alinea van 144 woorden" in tekst
    assert "'snoek'" in tekst and "eerste zin" in tekst          # antwoord noemt snoek niet
    assert len(punten) <= 4
    geen_kop = beoordeel(p, "Hoe lang moet een karperhengel zijn?", "/vishengels/", VANDAAG)
    assert any("Voeg een H2 toe: 'Hoe lang moet een karperhengel zijn?'" in x for x in geen_kop)
    assert any("'karperhengel'" in x for x in geen_kop)


def test_daler_alleen_met_genoeg_basis_en_advies_alleen_met_vertoningen():
    m = {"periode": Meting(4), "vergelijk": Meting(22)}
    assert bepaal(cfg(), m, "", [], "dezelfde periode vorig jaar", 100)[0] != "Daler"     # 22 → 4 is ruis
    m = {"periode": Meting(40), "vergelijk": Meting(220)}
    s, uitleg = bepaal(cfg(), m, "", [], "dezelfde periode vorig jaar", 100)
    assert s == "Daler" and "(220 → 40)" in uitleg and "vorig jaar" in uitleg
    assert wat_te_doen("Geen data", "", "", "", None, 5000, ooit_vertoningen=False) == ""
    assert wat_te_doen("Daler", "x", "/a/", "", 3.0, 10, True, ["Voeg een H2 toe"]).endswith("• Voeg een H2 toe")


def test_run_met_content_check_en_gekozen_vergelijking():
    from vraagmonitor.content import Pagina
    opgehaald = []

    def haal(url):
        opgehaald.append(url)
        return lees_html(url, HTML)

    g = FakeGoogle(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "720", "PAA"]]), ga())
    draai_set(cfg(), g, VANDAAG, content_haal=haal)
    r = rij_dict(g, 2)
    assert r["Signaal"] == "Daler" and opgehaald == ["https://www.fishstorexl.nl/vishengels/"]
    assert r["Content-check pagina"] == "/vishengels/" and "• " in r["Wat te doen"]
    acties = g.sheets["S"]["Vraag-monitor acties"]
    assert acties[2][1] == "28 dagen t.o.v. vorig jaar" and acties[2][2] == "Alle clusters"
    # consultant kiest een andere vergelijking: volgende run rekent daarmee
    acties[2][1] = "Vorige maand t.o.v. de maand ervoor"
    draai_set(cfg(), g, VANDAAG, content_haal=haal)
    r = rij_dict(g, 2)
    assert r["Vergelijking"] == "Vorige maand t.o.v. de maand ervoor" and g.sheets["S"]["Vraag-monitor acties"][2][1] == r["Vergelijking"]


def test_blog_die_verkoopt_via_productpagina():
    g = FakeGoogle(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "720", "PAA"]]), ga())
    g.ga_items = [(date(2026, 11, 20), "/vishengels/", "Snoekhengel Pro", 900.0), (date(2026, 11, 20), "/vishengels/", "Lijn", 100.0)]
    g.ga_views = [(date(2026, 11, 20), "/products/snoekhengel-pro", "Snoekhengel Pro", 50)]
    draai_set(cfg(), g, VANDAAG)
    r = rij_dict(g, 2)
    assert r["Koopt vooral"].startswith("Snoekhengel Pro (€ 900, 90% van de productomzet via /vishengels/)")
    assert "Zet het antwoord ook als FAQ op /products/snoekhengel-pro" in r["Wat te doen"]


def test_trackingwaarschuwing_in_actietabblad():
    g = FakeGoogle(gsc(), sheet(import_rijen=[["Welke hengel voor snoek?", "720", "PAA"]]),
                   ga() + [(date(2026, 12, 1), "/checkouts/abc/thank-you", 5, 2000.0)])
    draai_set(cfg(), g, VANDAAG)
    assert g.sheets["S"]["Vraag-monitor acties"][5][0].startswith("⚠ Let op: 62% van de organische omzet")
    g.ga_rows = ga()
    draai_set(cfg(), g, VANDAAG)
    assert g.sheets["S"]["Vraag-monitor acties"][5][0] == ""


def test_omzet_koppelt_ook_als_ga4_de_taalmap_weglaat():
    from tests.test_monitor import SITE
    from vraagmonitor.ga4 import kies_koppeling, zonder_taal
    assert zonder_taal("/nl-be/Shampoo/") == "/shampoo" and zonder_taal("/nl") == "/"
    fn, naam = kies_koppeling(["/nl/shampoo/", "/fr/shampoo/"], {"/shampoo": 100.0, "/": 50.0})
    assert naam == "zonder taalmap"
    rijen = [(date(2026, 12, 1), "welke shampoo voor krullen", SITE + "/nl/shampoo/", 500, 30, 3.0),
             (date(2026, 12, 1), "keune shampoo", SITE + "/fr/shampoo/", 500, 30, 2.0)]
    g = FakeGoogle(rijen, sheet(import_rijen=[["Welke shampoo voor krullen?", "", ""]]),
                   [(date(2026, 12, 1), "/shampoo", 50, 1000.0)])
    draai_set(cfg(), g, VANDAAG)
    assert rij_dict(g, 2)["Omzet vraag (geschat)"] == 500.0     # helft van de kliks op /shampoo (alle talen)
