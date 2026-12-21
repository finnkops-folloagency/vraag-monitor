"""Search Console-rapporten per periode, gefilterd op vraagachtige zoekopdrachten."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import urlparse

from vraagmonitor.matcher import Matcher

GSC_VERTRAGING = 3        # Search Console loopt 2 à 3 dagen achter
VENSTER = 28              # dagen per meting
TERUG = {"3m": 91, "6m": 182, "12m": 364}  # hele weken terug, zodat de weekdagen gelijk blijven
PAGINA = 25_000
MAX_PAGINAS = 20


def laatste_dag(vandaag: date) -> date:
    return vandaag - timedelta(days=GSC_VERTRAGING)


def vensters(vandaag: date) -> dict[str, tuple[date, date]]:
    eind = laatste_dag(vandaag)
    out = {"nu": (eind - timedelta(days=VENSTER - 1), eind)}
    for naam, dagen in TERUG.items():
        e = eind - timedelta(days=dagen)
        out[naam] = (e - timedelta(days=VENSTER - 1), e)
    return out


# Vergelijkingen die de consultant kiest in het actietabblad. Sleutel = tekst in de keuzelijst.
STANDAARD_PERIODE = "28 dagen t.o.v. vorig jaar"
PERIODES = {
    "28 dagen t.o.v. vorig jaar": ("28d", "jaar"),
    "3 maanden t.o.v. vorig jaar": ("3m", "jaar"),
    "3 maanden t.o.v. 3 maanden ervoor": ("3m", "ervoor"),
    "Vorige maand t.o.v. vorig jaar": ("1m", "jaar"),
    "Vorige maand t.o.v. de maand ervoor": ("1m", "ervoor"),
}
VERGELIJK_TEKST = {"jaar": "dezelfde periode vorig jaar", "ervoor": "de periode ervoor"}


def _maand_terug(jaar: int, maand: int, n: int) -> tuple[int, int]:
    t = jaar * 12 + (maand - 1) - n
    return t // 12, t % 12 + 1


def _maandbereik(jaar: int, maand: int, aantal: int) -> tuple[date, date]:
    """`aantal` volledige maanden die eindigen met jaar-maand."""
    sj, sm = _maand_terug(jaar, maand, aantal - 1)
    ej, em = _maand_terug(jaar, maand, -1)
    return date(sj, sm, 1), date(ej, em, 1) - timedelta(days=1)


def periode_vensters(vandaag: date, periode: str) -> dict[str, tuple[date, date]]:
    """{"periode": (start, eind), "vergelijk": (start, eind)} voor de gekozen vergelijking."""
    lengte, soort = PERIODES.get(periode, PERIODES[STANDAARD_PERIODE])
    eind = laatste_dag(vandaag)
    if lengte == "28d":
        nu = (eind - timedelta(days=VENSTER - 1), eind)
        terug = 364 if soort == "jaar" else VENSTER
        return {"periode": nu, "vergelijk": (nu[0] - timedelta(days=terug), nu[1] - timedelta(days=terug))}
    n = 3 if lengte == "3m" else 1
    j, m = (eind.year, eind.month) if (eind + timedelta(days=1)).day == 1 else _maand_terug(eind.year, eind.month, 1)
    nu = _maandbereik(j, m, n)
    vj, vm = (j - 1, m) if soort == "jaar" else _maand_terug(j, m, n)
    return {"periode": nu, "vergelijk": _maandbereik(vj, vm, n)}


def maanden(vandaag: date, aantal: int = 16) -> list[tuple[str, date, date]]:
    """Volledige kalendermaanden binnen de 16 maanden die Search Console bewaart."""
    eind = laatste_dag(vandaag)
    vroegst = vandaag - timedelta(days=16 * 30)
    out = []
    jaar, maand = eind.year, eind.month
    for _ in range(aantal + 2):
        start = date(jaar, maand, 1)
        volgende = date(jaar + (maand == 12), maand % 12 + 1, 1)
        stop = volgende - timedelta(days=1)
        if stop <= eind and start >= vroegst:
            out.append((f"{jaar}-{maand:02d}", start, stop))
        jaar, maand = (jaar - 1, 12) if maand == 1 else (jaar, maand - 1)
    return sorted(out)[-aantal:]


def pad(url: str) -> str:
    """Alleen het pad, zodat Top-URL en Doelpagina altijd in dezelfde vorm staan."""
    url = (url or "").strip()
    if not url:
        return ""
    p = urlparse(url if "://" in url else "https://x" + ("" if url.startswith("/") else "/") + url)
    return p.path or "/"


@dataclass
class Meting:
    vertoningen: int = 0
    kliks: int = 0
    _pos_x_vert: float = 0.0
    paginas: dict[str, int] = field(default_factory=dict)        # pad -> vertoningen
    pagina_kliks: dict[str, int] = field(default_factory=dict)   # pad -> kliks
    zoekopdrachten: dict[str, int] = field(default_factory=dict)  # zoekopdracht -> vertoningen

    def voeg_toe(self, vert: int, kliks: int, pos: float) -> None:
        self.vertoningen += vert
        self.kliks += kliks
        self._pos_x_vert += pos * vert

    @property
    def positie(self) -> float | None:
        return round(self._pos_x_vert / self.vertoningen, 1) if self.vertoningen else None

    def aandelen(self) -> list[tuple[str, float]]:
        totaal = sum(self.paginas.values())
        if not totaal:
            return []
        return sorted(((p, v / totaal) for p, v in self.paginas.items()), key=lambda x: -x[1])


class Rapporten:
    def __init__(self, google, site: str, regexen: list[str] | str, matcher: Matcher):
        self.g, self.site, self.m = google, site, matcher
        self.regexen = [regexen] if isinstance(regexen, str) else list(regexen)
        self.api_calls = 0
        self._cache: dict[tuple, object] = {}

    def _pagina_rijen(self, start: date, eind: date, dims: list[str], regex: str | None) -> list[dict]:
        out: list[dict] = []
        for n in range(MAX_PAGINAS):
            body = {"startDate": str(start), "endDate": str(eind), "dimensions": dims, "type": "web",
                    "rowLimit": PAGINA, "startRow": n * PAGINA, "dataState": "final"}
            if regex:
                body["dimensionFilterGroups"] = [{"filters": [
                    {"dimension": "query", "operator": "includingRegex", "expression": regex}]}]
            self.api_calls += 1
            rijen = self.g.search_analytics(self.site, body)
            out.extend(rijen)
            if len(rijen) < PAGINA:
                break
        return out

    def _rijen(self, start: date, eind: date, dims: list[str]) -> list[dict]:
        """Alle rijen over alle filters, zonder dubbele (een zoekopdracht kan in twee filters vallen)."""
        gezien: dict[tuple, dict] = {}
        for rx in self.regexen:
            for r in self._pagina_rijen(start, eind, dims, rx):
                gezien.setdefault(tuple(r["keys"]), r)
        return list(gezien.values())

    def kliks_per_pagina(self, start: date, eind: date) -> dict[str, int]:
        """Alle organische kliks per pagina, ook van anonieme zoekopdrachten (voor de omzetverdeling)."""
        sleutel = ("paginas", start, eind)
        if sleutel not in self._cache:
            out: dict[str, int] = {}
            for r in self._pagina_rijen(start, eind, ["page"], None):
                p = pad(r["keys"][0])
                out[p] = out.get(p, 0) + int(r.get("clicks", 0))
            self._cache[sleutel] = out
        return self._cache[sleutel]

    def meet(self, start: date, eind: date, met_paginas: bool = False) -> dict[str, Meting]:
        """Per Vraag-ID de opgetelde cijfers over alle zoekopdrachten die bij de vraag horen."""
        sleutel = ("meet", start, eind, met_paginas)
        for k in (sleutel, ("meet", start, eind, True)):
            if k in self._cache:
                return self._cache[k]
        per_vraag: dict[str, Meting] = {}
        for r in self._rijen(start, eind, ["query"]):
            q = r["keys"][0]
            for vid in self.m.ids(q):
                m = per_vraag.setdefault(vid, Meting())
                m.voeg_toe(int(r.get("impressions", 0)), int(r.get("clicks", 0)), float(r.get("position", 0)))
                m.zoekopdrachten[q] = int(r.get("impressions", 0))
        if met_paginas:
            for r in self._rijen(start, eind, ["query", "page"]):
                for vid in self.m.ids(r["keys"][0]):
                    m = per_vraag.setdefault(vid, Meting())
                    p = pad(r["keys"][1])
                    m.paginas[p] = m.paginas.get(p, 0) + int(r.get("impressions", 0))
                    m.pagina_kliks[p] = m.pagina_kliks.get(p, 0) + int(r.get("clicks", 0))
        self._cache[sleutel] = per_vraag
        return per_vraag
