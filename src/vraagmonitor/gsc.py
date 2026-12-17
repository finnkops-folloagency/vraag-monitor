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
    paginas: dict[str, int] = field(default_factory=dict)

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
    def __init__(self, google, site: str, regex: str, matcher: Matcher):
        self.g, self.site, self.regex, self.m = google, site, regex, matcher
        self.api_calls = 0

    def _rijen(self, start: date, eind: date, dims: list[str]) -> list[dict]:
        out: list[dict] = []
        for n in range(MAX_PAGINAS):
            body = {
                "startDate": str(start), "endDate": str(eind), "dimensions": dims, "type": "web",
                "rowLimit": PAGINA, "startRow": n * PAGINA, "dataState": "final",
                "dimensionFilterGroups": [{"filters": [
                    {"dimension": "query", "operator": "includingRegex", "expression": self.regex}]}],
            }
            self.api_calls += 1
            rijen = self.g.search_analytics(self.site, body)
            out.extend(rijen)
            if len(rijen) < PAGINA:
                break
        return out

    def meet(self, start: date, eind: date, met_paginas: bool = False) -> dict[str, Meting]:
        """Per Vraag-ID de opgetelde cijfers over alle zoekopdrachten die bij de vraag horen."""
        per_vraag: dict[str, Meting] = {}
        for r in self._rijen(start, eind, ["query"]):
            for vid in self.m.ids(r["keys"][0]):
                per_vraag.setdefault(vid, Meting()).voeg_toe(
                    int(r.get("impressions", 0)), int(r.get("clicks", 0)), float(r.get("position", 0)))
        if met_paginas:
            for r in self._rijen(start, eind, ["query", "page"]):
                for vid in self.m.ids(r["keys"][0]):
                    m = per_vraag.setdefault(vid, Meting())
                    p = pad(r["keys"][1])
                    m.paginas[p] = m.paginas.get(p, 0) + int(r.get("impressions", 0))
        return per_vraag
