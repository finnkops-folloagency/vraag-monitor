"""De volledige nachtelijke run tegen een nagebootste Search Console en Sheets."""

import re
from datetime import date

from vraagmonitor.config import SetConfig
from vraagmonitor.gsc import maanden, pad, vensters
from vraagmonitor.matcher import Matcher, key, query_regex
from vraagmonitor.monitor import DATA_KOP, draai, parse_datum
from vraagmonitor.sheet import Werksheet, kolom

VANDAAG = date(2026, 12, 17)


class FakeGoogle:
    """Search Console: rijen (datum, query, page, vertoningen, kliks, positie). Sheets: tabs in het geheugen."""

    def __init__(self, gsc_rows, tabs):
        self.gsc = gsc_rows
        self.tabs = tabs
        self.calls = []

    def search_analytics(self, site, body):
        self.calls.append(body)
        rx = re.compile(body["dimensionFilterGroups"][0]["filters"][0]["expression"])
        s, e = date.fromisoformat(body["startDate"]), date.fromisoformat(body["endDate"])
        agg = {}
        for d, q, p, imp, cl, pos in self.gsc:
            if not (s <= d <= e) or not rx.search(q):
                continue
            k = (q,) if body["dimensions"] == ["query"] else (q, p)
            a = agg.setdefault(k, [0, 0, 0.0])
            a[0] += imp; a[1] += cl; a[2] += pos * imp
        rows = [{"keys": list(k), "impressions": a[0], "clicks": a[1], "position": a[2] / a[0]} for k, a in agg.items()]
        return rows[body["startRow"]: body["startRow"] + body["rowLimit"]]

    # Sheets
    def sheets_meta(self, sid):
        return {"sheets": [{"properties": {"title": t, "sheetId": i, "gridProperties": {"rowCount": 1000, "columnCount": 40}}}
                           for i, t in enumerate(self.tabs)]}

    def _rng(self, rng):
        tab, cells = rng.rsplit("!", 1)
        return tab.strip("'"), cells

    def sheets_get(self, sid, rng):
        tab, _ = self._rng(rng)
        return [list(r) for r in self.tabs.get(tab, [])]

    def sheets_clear(self, sid, rng):
        tab, _ = self._rng(rng)
        self.tabs[tab] = self.tabs[tab][:1]

    def sheets_put(self, sid, rng, values):
        tab, _ = self._rng(rng)
        self.tabs[tab] = [list(v) for v in values]

    def sheets_put_many(self, sid, data):
        for rng, values in data:
            tab, cell = self._rng(rng)
            m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
            col = sum((ord(c) - 64) * 26 ** i for i, c in enumerate(reversed(m.group(1))))
            row = int(m.group(2))
            grid = self.tabs[tab]
            while len(grid[row - 1]) < col:
                grid[row - 1].append("")
            grid[row - 1][col - 1] = values[0][0]

    def sheets_batch_update(self, sid, reqs):
        for r in reqs:
            if "addSheet" in r:
                self.tabs[r["addSheet"]["properties"]["title"]] = []


ACTIES_KOP = ["Datum", "Vraag-ID", "Vraag", "URL", "Type actie", "Omschrijving", "Door", "Kliks 28d voor",
              "Kliks 28d na 90 dagen", "Effect kliks", "Positie voor", "Positie na 90 dagen", "Effect positie",
              "GEO citations voor", "GEO citations na 90 dagen", "Learning"]


def werkboek():
    return {
        "PAA vragen": [
            ["Vraag-ID", "Vraag", "Cluster", "Doelpagina (URL waar het antwoord hoort)", "Prioriteit", "Status"],
            ["V00001", "Wat is een goede bellyboat?", "Bellyboat", "https://www.fishstorexl.nl/bellyboats/", "1", ""],
            ["V00002", "Welk schepnet voor snoek?", "Schepnet", "/schepnetten/", "", ""],
            ["V00003", "Is swingen vreemdgaan?", "Overig", "", "", "Gepauzeerd"],
        ],
        "PAA data": [DATA_KOP],
        "PAA acties": [ACTIES_KOP,
                       ["01-06-2026", "V00001", "", "/bellyboats/", "Content update", "FAQ", "Finn"],
                       ["01-12-2026", "V00001", "", "", "FAQ toegevoegd", "", "Finn"],          # na-meting ligt in de toekomst
                       ["01-05-2026", "V00002", "", "", "Interne link", "", "Finn", "7"]],      # voor-meting al gevuld
    }


def gsc_data():
    rows = []
    nu = date(2026, 12, 1)
    vorig_jaar = date(2025, 12, 1)
    # bellyboat: nu 2 pagina's (kannibalisatie), vorig jaar alleen de doelpagina
    rows += [(nu, "wat is een goede bellyboat", "https://www.fishstorexl.nl/bellyboats/", 600, 30, 4.0),
             (nu, "wat is goede bellyboat", "https://www.fishstorexl.nl/blog/bellyboat-kopen/", 400, 10, 9.0),
             (vorig_jaar, "wat is een goede bellyboat", "https://www.fishstorexl.nl/bellyboats/", 500, 50, 3.0),
             (date(2026, 5, 20), "wat is een goede bellyboat", "https://www.fishstorexl.nl/bellyboats/", 100, 4, 8.0),
             # andere zoekopdrachten die niet mogen meetellen
             (nu, "wat is een goede bellyboat motor", "https://www.fishstorexl.nl/x/", 999, 99, 1.0),
             (nu, "bellyboat kopen", "https://www.fishstorexl.nl/bellyboats/", 999, 99, 1.0),
             (nu, "is swingen vreemdgaan", "https://www.fishstorexl.nl/y/", 50, 1, 5.0)]
    return rows


def cfg():
    return SetConfig(id="test", klant="Test", site="https://www.fishstorexl.nl",
                     gsc_property="https://www.fishstorexl.nl/", sheet_id="x")


def test_matcher_streng_maar_leestekenvrij():
    m = Matcher({"A": "Wat is een goede bellyboat?"})
    assert m.ids("wat is goede bellyboat") == ["A"]
    assert m.ids("WAT is een Goede bellyboat ?") == ["A"]
    assert m.ids("wat is een goede bellyboat motor") == []
    assert key("Hoe oud wordt een karper?") != key("hoe oud worden karpers")
    assert re.search(query_regex(["Wat is x?", "hoe y"]), "hoe kan dat")
    assert not re.search(query_regex(["Wat is x?"]), "bellyboat kopen")


def test_vensters_en_maanden():
    v = vensters(VANDAAG)
    assert v["nu"] == (date(2026, 11, 17), date(2026, 12, 14))
    assert (v["nu"][0] - v["12m"][0]).days == 364
    m = maanden(VANDAAG)
    assert len(m) == 15 and m[-1][0] == "2026-11" and m[0][0] == "2025-09"   # 16 maanden terug, alleen volledige
    assert pad("https://www.fishstorexl.nl/bellyboats/?a=1") == "/bellyboats/" and pad("/x/") == "/x/"


def test_volledige_run():
    g = FakeGoogle(gsc_data(), werkboek())
    verslag = draai(cfg(), g, vandaag=VANDAAG, werksheet=Werksheet(g, "x"))
    kop, *rijen = g.tabs["PAA data"]
    assert kop == DATA_KOP
    assert [r[0] for r in rijen] == ["V00001", "V00002"]           # gepauzeerde vraag niet gemeten
    d = dict(zip(kop, rijen[0]))
    assert d["Vertoningen nu"] == 1000 and d["Kliks nu"] == 40 and d["Vertoningen -12m"] == 500
    assert d["Positie nu"] == 6.0 and d["Positie -12m"] == 3.0
    assert d["Top-URL"] == "/bellyboats/" and d["Doelpagina"] == "/bellyboats/"
    assert d["Aantal URL's"] == 2 and d["Aandeel 2e URL"] == 0.4
    assert "/blog/bellyboat-kopen/ (40%)" in d["Rankende URL's (aandeel vertoningen)"]
    assert d["Positiebron"] == "GSC" and isinstance(d["Bijgewerkt op"], int)
    leeg = dict(zip(kop, rijen[1]))
    assert leeg["Vertoningen nu"] == 0 and leeg["Positie nu"] == "" and leeg["Positiebron"] == ""
    assert verslag.vragen == 3 and verslag.gepauzeerd == 1 and verslag.met_data == 1

    hist = g.tabs["PAA historie"]
    maanden_v1 = [r[2] for r in hist[1:] if r[0] == "V00001"]
    assert maanden_v1 == ["2025-12", "2026-05"]    # 2026-12 is nog niet compleet

    acties = g.tabs["PAA acties"]
    a1 = dict(zip(ACTIES_KOP, acties[1] + [""] * 16))
    assert a1["Kliks 28d voor"] == 4 and a1["Positie voor"] == 8.0
    assert a1["Kliks 28d na 90 dagen"] == 0                         # 90 dagen later geen data, wel gemeten
    a2 = dict(zip(ACTIES_KOP, acties[2] + [""] * 16))
    assert a2["Kliks 28d na 90 dagen"] == ""                        # ligt in de toekomst
    a3 = dict(zip(ACTIES_KOP, acties[3] + [""] * 16))
    assert a3["Kliks 28d voor"] == "7"                              # bestaande waarde niet overschreven


def test_tweede_run_meet_acties_niet_opnieuw():
    g = FakeGoogle(gsc_data(), werkboek())
    draai(cfg(), g, vandaag=VANDAAG, werksheet=Werksheet(g, "x"))
    v2 = draai(cfg(), g, vandaag=VANDAAG, werksheet=Werksheet(g, "x"))
    assert v2.acties_gemeten == 0


def test_eigen_tabbladnamen_voor_tweede_set():
    boek = werkboek()
    boek["Kunstaas vragen"] = boek.pop("PAA vragen")
    g = FakeGoogle(gsc_data(), boek)
    c = cfg()
    c.tabbladen = {"vragen": "Kunstaas vragen", "data": "Kunstaas data", "acties": "Kunstaas acties",
                   "historie": "Kunstaas historie"}
    draai(c, g, vandaag=VANDAAG, werksheet=Werksheet(g, "x"))
    assert g.tabs["Kunstaas data"][1][0] == "V00001"


def test_datums_en_kolommen():
    assert parse_datum("01-11-2026") == date(2026, 11, 1)
    assert parse_datum("2026-11-01") == date(2026, 11, 1)
    assert parse_datum("46327") == date(2026, 11, 1)
    assert kolom(32) == "AF"
