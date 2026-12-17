"""Eén nachtelijke run voor één vragenset.

1. Vragen lezen uit het tabblad vragen (status Gepauzeerd telt niet mee).
2. Search Console: de laatste 28 dagen en dezelfde 28 dagen 3, 6 en 12 maanden eerder.
3. Tabblad data volledig verversen (één rij per vraag).
4. Tabblad historie: per vraag per kalendermaand, zo ver terug als Search Console gaat.
5. Tabblad acties: lege meetcellen invullen (voor de actie en 90 dagen erna).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from vraagmonitor.config import SetConfig
from vraagmonitor.gsc import VENSTER, Meting, Rapporten, laatste_dag, maanden, pad, vensters
from vraagmonitor.matcher import Matcher, query_regex
from vraagmonitor.sheet import Werksheet, datum_serieel, kolom, kop_index

GEPAUZEERD = "gepauzeerd"
MIN_AANDEEL_URL = 0.05  # een URL telt als rankende pagina vanaf 5% van de vertoningen

DATA_KOP = [
    "Vraag-ID", "Vraag", "Cluster", "Doelpagina", "Top-URL", "Rankende URL's (aandeel vertoningen)",
    "Aantal URL's", "Aandeel 2e URL",
    "Vertoningen nu", "Vertoningen -3m", "Vertoningen -6m", "Vertoningen -12m",
    "Kliks nu", "Kliks -3m", "Kliks -6m", "Kliks -12m",
    "Positie nu", "Positie -3m", "Positie -6m", "Positie -12m",
    "GEO mentions nu", "GEO mentions -3m", "GEO mentions -6m", "GEO mentions -12m",
    "GEO citations nu", "GEO citations -3m", "GEO citations -6m", "GEO citations -12m",
    "AI Overview citatie", "AI-engines met vermelding", "Positiebron", "Bijgewerkt op",
]
HISTORIE_KOP = ["Vraag-ID", "Vraag", "Maand", "Vertoningen", "Kliks", "Positie", "Top-URL", "Aantal URL's",
                "Rankende URL's (aandeel vertoningen)"]


@dataclass
class Vraag:
    id: str
    tekst: str
    cluster: str = ""
    doelpagina: str = ""


@dataclass
class Verslag:
    set_id: str
    vragen: int = 0
    gepauzeerd: int = 0
    met_data: int = 0
    historie_rijen: int = 0
    acties_gemeten: int = 0
    api_calls: int = 0
    meldingen: list[str] = field(default_factory=list)

    def samenvatting(self) -> str:
        return (f"{self.set_id}: {self.vragen} vragen ({self.gepauzeerd} gepauzeerd), {self.met_data} met "
                f"Search Console-data, {self.historie_rijen} historierijen, {self.acties_gemeten} actiemetingen, "
                f"{self.api_calls} API-calls")


def _waarde(rij: dict, begin: str) -> str:
    """Waarde uit de kolom met precies deze kop, anders de eerste kop die ermee begint."""
    for k, v in rij.items():
        if k.strip().lower() == begin.lower():
            return str(v if v is not None else "").strip()
    for k, v in rij.items():
        if k.strip().lower().startswith(begin.lower()):
            return str(v if v is not None else "").strip()
    return ""


def lees_vragen(rijen: list[dict]) -> tuple[list[Vraag], int]:
    vragen, gepauzeerd, gezien = [], 0, set()
    for r in rijen:
        vid, tekst = _waarde(r, "Vraag-ID"), _waarde(r, "Vraag")
        if not vid or not tekst or vid in gezien:
            continue
        gezien.add(vid)
        if _waarde(r, "Status").lower() == GEPAUZEERD:
            gepauzeerd += 1
            continue
        vragen.append(Vraag(vid, tekst, _waarde(r, "Cluster"), pad(_waarde(r, "Doelpagina"))))
    return vragen, gepauzeerd


def _url_tekst(aandelen: list[tuple[str, float]], n: int = 3) -> str:
    return " | ".join(f"{p} ({round(a * 100)}%)" for p, a in aandelen[:n])


def _pos(m: Meting | None):
    return m.positie if m and m.positie is not None else ""


def data_rijen(vragen: list[Vraag], metingen: dict[str, dict[str, Meting]], vandaag: date) -> list[list]:
    rijen = []
    for v in vragen:
        nu = metingen["nu"].get(v.id)
        aandelen = [a for a in (nu.aandelen() if nu else []) if a[1] >= MIN_AANDEEL_URL]
        per = {w: metingen[w].get(v.id) for w in ("nu", "3m", "6m", "12m")}
        rijen.append([
            v.id, v.tekst, v.cluster, v.doelpagina,
            aandelen[0][0] if aandelen else "", _url_tekst(aandelen), len(aandelen),
            round(aandelen[1][1], 3) if len(aandelen) > 1 else 0,
            *[per[w].vertoningen if per[w] else 0 for w in per],
            *[per[w].kliks if per[w] else 0 for w in per],
            *[_pos(per[w]) for w in per],
            *[""] * 8,                       # GEO mentions en citations: fase 3
            "", "",                          # AI Overview en engines: fase 2 en 3
            "GSC" if nu and nu.vertoningen else "",
            datum_serieel(vandaag),
        ])
    return rijen


def historie_rijen(vragen: list[Vraag], per_maand: list[tuple[str, dict[str, Meting]]]) -> list[list]:
    rijen = []
    for v in vragen:
        for maand, metingen in per_maand:
            m = metingen.get(v.id)
            if not m or not m.vertoningen:
                continue
            aandelen = [a for a in m.aandelen() if a[1] >= MIN_AANDEEL_URL]
            rijen.append([v.id, v.tekst, maand, m.vertoningen, m.kliks, _pos(m),
                          aandelen[0][0] if aandelen else "", len(aandelen), _url_tekst(aandelen)])
    return rijen


def parse_datum(tekst: str) -> date | None:
    tekst = (tekst or "").strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%y"):
        try:
            return datetime.strptime(tekst, fmt).date()
        except ValueError:
            pass
    if re.fullmatch(r"\d{5}", tekst):  # Sheets-serienummer
        return date(1899, 12, 30) + timedelta(days=int(tekst))
    return None


def meet_acties(ws: Werksheet, cfg: SetConfig, rapporten: Rapporten, vandaag: date, verslag: Verslag) -> None:
    tab = cfg.tab("acties")
    if not ws.heeft(tab):
        return
    kop = (ws.g.sheets_get(ws.id, f"'{tab}'!A1:Z1") or [[]])[0]
    k = {naam: kop_index(kop, begin) for naam, begin in {
        "datum": "Datum", "id": "Vraag-ID", "kv": "Kliks 28d voor", "kn": "Kliks 28d na",
        "pv": "Positie voor", "pn": "Positie na"}.items()}
    if not all(k.values()):
        verslag.meldingen.append(f"tabblad {tab}: kolommen niet herkend, acties niet gemeten")
        return
    eind = laatste_dag(vandaag)
    cache: dict[tuple[date, date], dict[str, Meting]] = {}
    cellen: list[tuple[str, object]] = []

    def meting(start: date, stop: date) -> dict[str, Meting] | None:
        if (start, stop) not in cache:
            if len(cache) >= cfg.max_nieuwe_actiemetingen:
                return None
            cache[(start, stop)] = rapporten.meet(start, stop)
        return cache[(start, stop)]

    for r in ws.lees(tab, breedte=len(kop)):
        d, vid = parse_datum(_waarde(r, "Datum")), _waarde(r, "Vraag-ID")
        if not d or not vid:
            continue
        rij = r["_rij"]
        stappen = [("kv", "pv", d - timedelta(days=VENSTER), d - timedelta(days=1)),
                   ("kn", "pn", d + timedelta(days=cfg.acties_na_dagen - VENSTER + 1),
                    d + timedelta(days=cfg.acties_na_dagen))]
        for kk, pk, start, stop in stappen:
            if _waarde(r, kop[k[kk] - 1]) or stop > eind:
                continue
            res = meting(start, stop)
            if res is None:
                verslag.meldingen.append("maximum actiemetingen bereikt; de rest volgt morgen")
                break
            m = res.get(vid)
            cellen.append((f"'{tab}'!{kolom(k[kk])}{rij}", m.kliks if m else 0))
            cellen.append((f"'{tab}'!{kolom(k[pk])}{rij}", _pos(m)))
            verslag.acties_gemeten += 1
    ws.schrijf_cellen(cellen)


def draai(cfg: SetConfig, google, vandaag: date | None = None, werksheet: Werksheet | None = None) -> Verslag:
    vandaag = vandaag or date.today()
    verslag = Verslag(cfg.id)
    ws = werksheet or Werksheet(google, cfg.sheet_id)
    if not ws.heeft(cfg.tab("vragen")):
        raise RuntimeError(f"tabblad '{cfg.tab('vragen')}' ontbreekt in de werksheet")

    vragen, verslag.gepauzeerd = lees_vragen(ws.lees(cfg.tab("vragen")))
    verslag.vragen = len(vragen) + verslag.gepauzeerd
    if not vragen:
        verslag.meldingen.append("geen actieve vragen")
        return verslag

    matcher = Matcher({v.id: v.tekst for v in vragen})
    rapporten = Rapporten(google, cfg.gsc_property, query_regex([v.tekst for v in vragen]), matcher)

    metingen = {naam: rapporten.meet(start, stop, met_paginas=(naam == "nu"))
                for naam, (start, stop) in vensters(vandaag).items()}
    verslag.met_data = sum(1 for v in vragen if metingen["nu"].get(v.id) and metingen["nu"][v.id].vertoningen)
    ws.schrijf_blok(cfg.tab("data"), DATA_KOP, data_rijen(vragen, metingen, vandaag))

    per_maand = [(naam, rapporten.meet(start, stop, met_paginas=True))
                 for naam, start, stop in maanden(vandaag, cfg.historie_maanden)]
    hist = historie_rijen(vragen, per_maand)
    verslag.historie_rijen = len(hist)
    ws.schrijf_blok(cfg.tab("historie"), HISTORIE_KOP, hist)

    meet_acties(ws, cfg, rapporten, vandaag, verslag)
    verslag.api_calls = rapporten.api_calls
    return verslag
