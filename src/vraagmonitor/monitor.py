"""Eén run voor één set, en het vinden van alle sets.

Per set:
1. Tabblad klaarzetten (aanmaken en opmaken als het nieuw is).
2. Nieuwe vragen uit het tabblad '<tab> import' overnemen, ontdubbelen, Vraag-ID geven.
3. Search Console: laatste 28 dagen en dezelfde 28 dagen 3, 6 en 12 maanden eerder,
   plus volledige maanden voor de trend.
4. GA4 (als ingesteld): organische sessies en omzet van de Top-URL.
5. Actie per vraag meten (voor en 90 dagen na) en de actiehistorie bijwerken.
6. Alle grijze kolommen schrijven en de status in de sheet zetten.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from vraagmonitor.config import META_SET, META_STATUS, SetConfig
from vraagmonitor.ga4 import herschrijf, is_checkout, kies_koppeling, norm, per_landingspagina, producten_per_landingspagina, productpagina_per_product
from vraagmonitor.google import GoogleError
from vraagmonitor.content import ContentCheck
from vraagmonitor.gsc import (PERIODES, STANDAARD_PERIODE, VENSTER, VERGELIJK_TEKST, Meting, Rapporten, laatste_dag,
                              maanden, pad, periode_vensters, vensters)
from vraagmonitor import overzicht
from vraagmonitor.matcher import Matcher, key, query_regexen
from vraagmonitor.sheet import Werksheet, datum_serieel
from vraagmonitor.signalen import bepaal, delta, wat_te_doen
from vraagmonitor.tabel import Rij, Tabel

NL = ZoneInfo("Europe/Amsterdam")
MIN_AANDEEL_URL = 0.05
MAX_ACTIEVENSTERS = 40


@dataclass
class Status:
    set_id: str
    laatste_meting: str = ""
    vragen: int = 0
    actief: int = 0
    met_data: int = 0
    nieuw_geimporteerd: int = 0
    dubbel_overgeslagen: int = 0
    geen_vraag_overgeslagen: int = 0
    vergelijking: str = ""
    content_gecheckt: int = 0
    search_console: str = ""
    ga4: str = ""
    sheet: str = ""
    melding: str = ""
    api_calls: int = 0

    def samenvatting(self) -> str:
        return (f"{self.set_id}: {self.vragen} vragen ({self.actief} actief, {self.met_data} met data), "
                f"{self.nieuw_geimporteerd} geïmporteerd, Search Console {self.search_console or '-'}, "
                f"GA4 {self.ga4 or '-'}{', ' + self.melding if self.melding else ''}")


# Sets vinden ---------------------------------------------------------------------------
# Het register (tabblad Sets) is de lijst van alle sets. De koppelservice zet er een rij in
# als een consultant een set activeert; kolom A t/m K zijn instellingen, L t/m S status.

def sheet_id_uit(url: str) -> str:
    m = re.search(r"/spreadsheets/d/([\w-]+)", url or "")
    return m.group(1) if m else (url or "").strip()


def vind_sets(sa, register_id: str) -> tuple[list[tuple[SetConfig, int]], list[str]]:
    sets, fouten = [], []
    rijen = sa.sheets_get(register_id, "Sets!A2:K")
    for nr, r in enumerate(rijen, start=2):
        r = r + [""] * (11 - len(r))
        if not r[0].strip():
            continue
        try:
            cfg = SetConfig(id=r[0].strip(), klant=r[1], site=r[2], consultant=r[3], consultant_email=r[4].strip(),
                            sheet_id=sheet_id_uit(r[5]), tab=r[6] or "Vraag-monitor", gsc_property=r[7].strip(),
                            ga4_property=r[8].strip(), actief=r[9].strip().lower() != "nee", aangemaakt=r[10])
            if not (cfg.sheet_id and cfg.gsc_property):
                raise ValueError("sheet of Search Console ontbreekt")
            sets.append((cfg, nr))
        except Exception as e:
            fouten.append(f"register rij {nr}: {e}")
    return sets, fouten


def instellingen_uit_sheet(cfg: SetConfig, google) -> SetConfig:
    """De artifact zet pauze en GA4-keuze in de sheet zelf; die wint van het register."""
    for m in google.metadata(cfg.sheet_id, META_SET):
        try:
            v = json.loads(m["metadataValue"])
        except (KeyError, json.JSONDecodeError):
            continue
        if v.get("id") == cfg.id:
            cfg.actief = v.get("actief", True) is not False
            cfg.ga4_property = str(v.get("ga4_property") or cfg.ga4_property)
            cfg.periode = str(v.get("periode") or cfg.periode)
    return cfg


# Hulpfuncties ------------------------------------------------------------------------------

def parse_datum(tekst: str) -> date | None:
    tekst = (tekst or "").strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%y", "%d-%m-%Y %H:%M:%S"):
        try:
            return datetime.strptime(tekst, fmt).date()
        except ValueError:
            pass
    if re.fullmatch(r"\d{5}", tekst):
        return date(1899, 12, 30) + timedelta(days=int(tekst))
    return None


def getal(tekst: str) -> int | str:
    t = re.sub(r"[^\d]", "", str(tekst or ""))
    return int(t) if t else ""


def _pos(m: Meting | None):
    return m.positie if m and m.positie is not None else ""


def _nl(x) -> str:
    return f"{x:.1f}".replace(".", ",") if isinstance(x, float) else str(x)


def _aandelen(m: Meting | None) -> list[tuple[str, float]]:
    return [a for a in (m.aandelen() if m else []) if a[1] >= MIN_AANDEEL_URL]


def volgende_id(bestaande: list[str]) -> callable:
    nummers = [int(x[1:]) for x in bestaande if re.fullmatch(r"V\d+", x or "")]
    teller = [max(nummers, default=0)]

    def nieuw() -> str:
        teller[0] += 1
        return f"V{teller[0]:05d}"
    return nieuw


def historie_regel(d: date, actie: str, oms: str, kv, kn, pv, pn, na_vanaf: date) -> str:
    delen = [d.isoformat(), actie or "Actie"]
    if oms:
        delen.append(oms)
    if kn != "":
        e = delta(kn or 0, kv or 0)
        delen.append(f"kliks {kv}→{kn}" + (f" ({'+' if e > 0 else ''}{round(e * 100)}%)" if e != "" else ""))
    else:
        delen.append(f"kliks voor {kv}, na-meting vanaf {na_vanaf.isoformat()}")
    if pv != "" or pn != "":
        delen.append(f"positie {_nl(pv) if pv != '' else '-'}→{_nl(pn) if pn != '' else '-'}")
    return " · ".join(str(x) for x in delen)


def werk_historie_bij(oud: str, regel: str) -> str:
    regels = [r for r in (oud or "").split("\n") if r.strip()]
    datum = regel[:10]
    regels = [r for r in regels if r[:10] != datum]
    return "\n".join(sorted(regels + [regel], reverse=True))


# Eén set -------------------------------------------------------------------------------------

def importeer(ws: Werksheet, cfg: SetConfig, tabel: Tabel, vandaag: date, status: Status) -> None:
    nieuw_id = volgende_id([r.get("Vraag-ID") for r in tabel.rijen])
    # vragen die iemand onderaan heeft geplakt zonder ID
    cellen = []
    for r in tabel.rijen:
        if r.get("Vraag") and not r.get("Vraag-ID"):
            r.waarden["Vraag-ID"] = nieuw_id()
            cellen.append((r.nummer, "Vraag-ID", r.waarden["Vraag-ID"]))
            if not r.get("Status"):
                r.waarden["Status"] = "Actief"
                cellen.append((r.nummer, "Status", "Actief"))
            if not r.get("Toegevoegd op"):
                cellen.append((r.nummer, "Toegevoegd op", datum_serieel(vandaag)))
    tabel.schrijf_cellen(cellen)
    if not ws.heeft(cfg.import_tab):
        return
    rijen = ws.lees(cfg.import_tab)
    gezien = {key(r.get("Vraag")) for r in tabel.rijen}
    nieuw = []
    for r in rijen:
        vraag = next((str(v).strip() for k, v in r.items() if k.lower() in ("vraag", "question", "keyword", "zoekterm") and v), "")
        if not vraag:
            continue
        k = key(vraag)
        if not k or k in gezien:
            status.dubbel_overgeslagen += 1
            continue
        gezien.add(k)
        vol = next((v for kk, v in r.items() if kk.lower() in ("zoekvolume", "volume", "search volume")), "")
        bron = next((v for kk, v in r.items() if kk.lower() == "bron"), "") or "Import"
        cluster = next((str(v).strip() for kk, v in r.items()
                        if kk.lower() in ("cluster", "categorie", "category", "thema", "topic", "parent topic") and v), "")
        nieuw.append({"Vraag-ID": nieuw_id(), "Vraag": vraag, "Zoekvolume": getal(vol), "Status": "Actief",
                      "Cluster": cluster, "Bron": bron, "Toegevoegd op": datum_serieel(vandaag)})
    tabel.voeg_toe(nieuw)
    status.nieuw_geimporteerd = len(nieuw)
    ws.g.sheets_batch_update(ws.id, [{"deleteSheet": {"sheetId": ws.tabs[cfg.import_tab]["sheetId"]}}])


def schrijf_status(google, cfg: SetConfig, status: Status) -> None:
    sleutel = f"{META_STATUS}.{cfg.id}"
    google.sheets_batch_update(cfg.sheet_id, [
        {"deleteDeveloperMetadata": {"dataFilter": {"developerMetadataLookup": {"metadataKey": sleutel}}}},
        {"createDeveloperMetadata": {"developerMetadata": {
            "metadataKey": sleutel, "metadataValue": json.dumps(asdict(status), ensure_ascii=False),
            "location": {"spreadsheet": True}, "visibility": "DOCUMENT"}}},
    ])


def draai_set(cfg: SetConfig, google, vandaag: date | None = None, content_haal=None) -> Status:
    vandaag = vandaag or date.today()
    status = Status(cfg.id, laatste_meting=datetime.now(NL).strftime("%Y-%m-%d %H:%M"))
    try:
        ws = Werksheet(google, cfg.sheet_id)
    except GoogleError as e:
        status.sheet = f"Niet bereikbaar ({e.status}): jouw account moet de sheet kunnen bewerken"
        return status
    status.sheet = "OK"
    tabel = Tabel(ws, cfg.tab)
    tabel.zorg_dat_hij_bestaat()
    tabel.lees()
    importeer(ws, cfg, tabel, vandaag, status)

    status.vragen = sum(1 for r in tabel.rijen if r.get("Vraag"))
    actief = [r for r in tabel.rijen if r.get("Vraag") and r.get("Status").lower() != "gepauzeerd"]
    status.actief = len(actief)
    eerste_met_sleutel: dict[str, str] = {}
    for r in actief:
        eerste_met_sleutel.setdefault(key(r.get("Vraag")), r.get("Vraag-ID"))

    uitvoer: dict[int, dict[str, object]] = {}
    for r in tabel.rijen:
        if r.get("Vraag") and r not in actief:
            uitvoer[r.nummer] = {"Signaal": "Gepauzeerd", "Actiehistorie": r.get("Actiehistorie"),
                                 "Bijgewerkt op": datum_serieel(vandaag)}
    if not actief:
        tabel.schrijf_uitvoer(uitvoer)
        status.melding = "Nog geen actieve vragen"
        schrijf_status(google, cfg, status)
        return status

    matcher = Matcher({eerste_met_sleutel[k]: k for k in eerste_met_sleutel})
    bronnen = set(eerste_met_sleutel.values())
    keuze_periode, keuze_cluster = overzicht.lees_keuzes(ws, cfg.tab)
    periode = keuze_periode if keuze_periode in PERIODES else (cfg.periode if cfg.periode in PERIODES else STANDAARD_PERIODE)
    status.vergelijking = periode
    pv = periode_vensters(vandaag, periode)
    dagen = (pv["periode"][1] - pv["periode"][0]).days + 1
    label = VERGELIJK_TEKST[PERIODES[periode][1]]
    basis = round(cfg.min_basis * dagen / VENSTER)
    rapporten = Rapporten(google, cfg.gsc_property, query_regexen([r.get("Vraag") for r in actief]), matcher)
    try:
        metingen = {"periode": rapporten.meet(*pv["periode"], met_paginas=True),
                    "vergelijk": rapporten.meet(*pv["vergelijk"], met_paginas=True)}
        metingen.update({naam: rapporten.meet(s, e, met_paginas=(naam == "nu")) for naam, (s, e) in vensters(vandaag).items()})
        per_maand = [(n, rapporten.meet(s, e)) for n, s, e in maanden(vandaag, cfg.historie_maanden)]
        status.search_console = "OK"
    except GoogleError as e:
        status.search_console = ("Geen toegang: jouw account heeft geen toegang tot deze property"
                                 if e.status in (401, 403) else f"Fout {e.status}")
        schrijf_status(google, cfg, status)
        return status

    ga, pagina_kliks, producten, pdp = {}, {}, {}, {}
    waarschuwing = ""
    sl = norm  # hoe een pagina uit Search Console en GA4 dezelfde sleutel krijgt
    if cfg.ga4_property:
        try:
            ga = {"nu": per_landingspagina(google, cfg.ga4_property, *pv["periode"]),
                  "vergelijk": per_landingspagina(google, cfg.ga4_property, *pv["vergelijk"])}
            pagina_kliks = {"nu": rapporten.kliks_per_pagina(*pv["periode"]),
                            "vergelijk": rapporten.kliks_per_pagina(*pv["vergelijk"])}
            status.ga4 = "OK"
            # wat kopen bezoekers die op een pagina landen, en waar staat dat product (90 dagen: genoeg aankopen)
            p90 = (pv["periode"][1] - timedelta(days=89), pv["periode"][1])
            try:
                producten = producten_per_landingspagina(google, cfg.ga4_property, *p90)
                pdp = productpagina_per_product(google, cfg.ga4_property, *p90)
            except GoogleError:
                pass  # geen e-commerce-items in GA4: dan alleen omzet per pagina
            sl, _ = kies_koppeling(pagina_kliks["nu"].keys(), {k: v.omzet for k, v in ga["nu"].items()})
            ga = {w: herschrijf(d, sl) for w, d in ga.items()}
            pagina_kliks = {w: herschrijf(d, sl) for w, d in pagina_kliks.items()}
            producten = herschrijf(producten, sl)
            totaal = sum(x.omzet for x in ga["nu"].values())
            kassa = sum(x.omzet for k, x in ga["nu"].items() if is_checkout(k))
            if totaal and kassa / totaal >= 0.15:
                status.melding = waarschuwing = (f"Let op: {round(kassa / totaal * 100)}% van de organische omzet landt in GA4 op een checkout-pagina "
                                  "of zonder landingspagina: de sessie breekt bij het afrekenen. Omzet per vraag valt daardoor te laag uit; laat de tracking nakijken.")
        except GoogleError as e:
            status.ga4 = ("Geen toegang: jouw account heeft geen toegang tot deze GA4-property"
                          if e.status in (401, 403) else f"Fout {e.status}")
            ga = {}
    else:
        status.ga4 = "Niet ingesteld"

    def omzet_vraag(mt: Meting | None, wanneer: str, veld: str = "omzet") -> float:
        """Omzet (of transacties) van elke rankende pagina, naar het aandeel van deze vraag in de
        organische kliks van die pagina. GA4 kent de zoekopdracht niet; dit is de beste verdeling."""
        if not mt or not ga:
            return 0.0
        tot = 0.0
        for p_, kl in herschrijf(mt.pagina_kliks, sl).items():
            alle = pagina_kliks[wanneer].get(p_, 0)
            land = ga[wanneer].get(p_)
            if kl and alle and land:
                tot += getattr(land, veld) * min(1.0, kl / alle)
        return round(tot, 2)

    eind = laatste_dag(vandaag)
    actiecache: dict[tuple[date, date], dict[str, Meting]] = {}

    def actiemeting(s: date, e: date) -> dict[str, Meting] | None:
        if (s, e) not in actiecache:
            if len(actiecache) >= MAX_ACTIEVENSTERS:
                return None
            actiecache[(s, e)] = rapporten.meet(s, e)
        return actiecache[(s, e)]

    # content-check: eerst de vragen met de meeste impact
    site = cfg.site if "://" in (cfg.site or "") else ("https://" + cfg.site.strip("/") if cfg.site else "")
    check = ContentCheck(site, cfg.content_check_max, haal=content_haal) if content_haal else None

    def gewicht(r: Rij) -> int:
        b = eerste_met_sleutel[key(r.get("Vraag"))]
        return max((metingen[w][b].vertoningen if b in metingen[w] else 0) for w in ("periode", "vergelijk", "nu"))
    volgorde = sorted(actief, key=lambda r: -gewicht(r))

    for r in volgorde:
        vid = r.get("Vraag-ID")
        bron_id = eerste_met_sleutel[key(r.get("Vraag"))]
        m = {w: metingen[w].get(bron_id) for w in metingen}
        nu, pn_, vg = m["nu"], m["periode"], m["vergelijk"]
        aandelen = _aandelen(pn_)
        doel = pad(r.get("Doelpagina"))
        top = aandelen[0][0] if aandelen else ""
        if bron_id != vid:
            signaal, uitleg = "Variant", f"Zelfde zoekopdrachten als {bron_id}; cijfers tellen daar."
        else:
            signaal, uitleg = bepaal(cfg, m, doel, aandelen, label, basis)
        if pn_ and pn_.vertoningen:
            status.met_data += 1 if bron_id == vid else 0
        reeks = [pm.get(bron_id) for _, pm in per_maand]
        ooit = any(x and x.vertoningen for x in list(m.values()) + reeks)
        content, gecheckt = None, ""
        if check and bron_id == vid and ooit and signaal in ("Daler", "Kans", "Doelpagina rankt niet", "Kannibalisatie"):
            gecheckt = doel or top
            content = check.punten(gecheckt, r.get("Vraag"), vandaag)
            if content is None:
                gecheckt = ""
        verkoop, verkoop_advies = "", ""
        landing = doel if doel and sl(doel) in producten else top
        if landing and producten.get(sl(landing)) and bron_id == vid and ooit:
            items = producten[sl(landing)]
            tot = sum(items.values())
            item, omz = max(items.items(), key=lambda x: x[1])
            pp = pdp.get(item, "")
            euro = f"€ {round(omz):,}".replace(",", ".")
            verkoop = f"{item} ({euro}, {round(omz / tot * 100)}% van de productomzet via {landing})"
            if pp and sl(pp) != sl(landing) and sl(landing) != "/" and omz / tot >= 0.3 and omz >= 100:
                verkoop += f" · productpagina {pp}"
                verkoop_advies = (f"Wie via deze vraag op {landing} landt, koopt vooral {item} ({euro} in 90 dagen). "
                                  f"Zet het antwoord ook als FAQ op {pp} en link vanuit het antwoord direct naar die productpagina.")
        vol = getal(r.get("Zoekvolume"))
        zoek = sorted((pn_.zoekopdrachten if pn_ else {}).items(), key=lambda x: -x[1])
        o: dict[str, object] = {
            "Signaal": signaal, "Toelichting": uitleg,
            "Wat te doen": "\n".join(x for x in (wat_te_doen(signaal, uitleg, top, doel, pn_.positie if pn_ else None, vol, ooit, content),
                                                  ("• " + verkoop_advies) if verkoop_advies else "") if x),
            "Koopt vooral": verkoop,
            "Groei zichtbaarheid": delta(pn_.vertoningen if pn_ else 0, vg.vertoningen if vg else 0),
            "Groei kliks": delta(pn_.kliks if pn_ else 0, vg.kliks if vg else 0),
            "Impact": max(pn_.vertoningen if pn_ else 0, vg.vertoningen if vg else 0, vol or 0),
            "Vergelijking": periode,
            "Vertoningen periode": pn_.vertoningen if pn_ else 0,
            "Vertoningen vergelijkperiode": vg.vertoningen if vg else 0,
            "Kliks periode": pn_.kliks if pn_ else 0,
            "Kliks vergelijkperiode": vg.kliks if vg else 0,
            "Vertoningen 28d": nu.vertoningen if nu else 0,
            "Kliks 28d": nu.kliks if nu else 0,
            "Positie": _pos(pn_),
            "CTR": round(nu.kliks / nu.vertoningen, 4) if nu and nu.vertoningen else "",
            "Top-URL": top,
            "Rankende URL's": " | ".join(f"{p} ({round(a * 100)}%)" for p, a in aandelen[:3]),
            "Aantal URL's": len(aandelen),
            "Doelpagina rankt": ("Ja" if top == doel else "Nee") if doel and top else "",
            "Gematchte zoekopdrachten": (f"{len(zoek)}: " + " | ".join(f"{q} ({v})" for q, v in zoek[:5])) if zoek else "",
            "Content-check pagina": gecheckt,
            "Bijgewerkt op": datum_serieel(vandaag),
        }
        for w in ("3m", "6m", "12m"):
            o[f"Vertoningen Δ% {w}"] = delta(nu.vertoningen if nu else 0, m[w].vertoningen if m[w] else 0)
            o[f"Kliks Δ% {w}"] = delta(nu.kliks if nu else 0, m[w].kliks if m[w] else 0)
            pn, pw = _pos(nu), _pos(m[w])
            o[f"Positie Δ {w}"] = round(pw - pn, 1) if pn != "" and pw != "" else ""
        o["Vertoningen per maand"] = "; ".join(str(x.vertoningen if x else 0) for x in reeks)
        o["Positie per maand"] = "; ".join(_nl(_pos(x)) if x and x.positie else "" for x in reeks)
        if ga:
            if top:
                ln, lj = ga["nu"].get(sl(top)), ga["vergelijk"].get(sl(top))
                o["Sessies top-URL"] = ln.sessies if ln else 0
                o["Omzet top-URL"] = round(ln.omzet, 2) if ln else 0
                o["Omzet top-URL Δ%"] = delta(ln.omzet if ln else 0, lj.omzet if lj else 0)
            on, ov = omzet_vraag(pn_, "nu"), omzet_vraag(vg, "vergelijk")
            o["Omzet vraag (geschat)"] = on
            o["Transacties vraag (geschat)"] = round(omzet_vraag(pn_, "nu", "transacties"), 1)
            o["Omzet vraag Δ%"] = delta(on, ov)

        d = parse_datum(r.get("Actiedatum"))
        if d:
            voor = (d - timedelta(days=VENSTER), d - timedelta(days=1))
            na = (d + timedelta(days=cfg.acties_na_dagen - VENSTER + 1), d + timedelta(days=cfg.acties_na_dagen))
            zelfde = (r.get("Actiehistorie")[:10] == d.isoformat())
            kv, pv, kn, pn = "", "", "", ""
            if zelfde and r.get("Kliks voor actie") != "":
                kv, pv = getal(r.get("Kliks voor actie")) or 0, r.get("Positie voor actie").replace(",", ".")
                pv = float(pv) if pv else ""
            elif voor[1] <= eind and (res := actiemeting(*voor)) is not None:
                mv = res.get(bron_id)
                kv, pv = (mv.kliks if mv else 0), _pos(mv)
            if zelfde and r.get("Kliks na actie") != "":
                kn, pn = getal(r.get("Kliks na actie")) or 0, r.get("Positie na actie").replace(",", ".")
                pn = float(pn) if pn else ""
            elif na[1] <= eind and (res := actiemeting(*na)) is not None:
                mn = res.get(bron_id)
                kn, pn = (mn.kliks if mn else 0), _pos(mn)
            o.update({"Kliks voor actie": kv, "Kliks na actie": kn, "Positie voor actie": pv, "Positie na actie": pn,
                      "Effect actie kliks": delta(kn, kv) if kn != "" and kv != "" else ""})
            regel = historie_regel(d, r.get("Actie"), r.get("Actie omschrijving"), kv, kn, pv, pn, na[1] + timedelta(days=3))
            o["Actiehistorie"] = werk_historie_bij(r.get("Actiehistorie"), regel)
        else:
            o["Actiehistorie"] = r.get("Actiehistorie")
        uitvoer[r.nummer] = o

    tabel.schrijf_uitvoer(uitvoer)
    tabel.zet_getalnotatie()
    trend = [(naam, sum(x.vertoningen for k, x in pm.items() if k in bronnen), sum(x.kliks for k, x in pm.items() if k in bronnen))
             for naam, pm in per_maand]
    overzicht.bouw(ws, cfg.tab, tabel.kop, trend)
    overzicht.schrijf_trend(ws, cfg.tab, trend)
    clusters = sorted({r.get("Cluster") for r in tabel.rijen if r.get("Cluster")})
    overzicht.zet_keuzes(ws, cfg.tab, periode, clusters, keuze_cluster)
    overzicht.zet_waarschuwing(ws, cfg.tab, waarschuwing)
    status.content_gecheckt = len(check.cache) if check else 0
    status.api_calls = rapporten.api_calls
    if len(actiecache) >= MAX_ACTIEVENSTERS:
        status.melding = "Niet alle acties gemeten; de rest volgt bij de volgende run"
    schrijf_status(google, cfg, status)
    return status


def is_nieuw_werk(cfg: SetConfig, google) -> bool:
    """Voor de uurlijkse run: is er iets nieuws te doen voor deze set?"""
    if not google.metadata(cfg.sheet_id, f"{META_STATUS}.{cfg.id}"):
        return True  # nog nooit gemeten
    ws = Werksheet(google, cfg.sheet_id)
    if ws.heeft(cfg.import_tab) or not ws.heeft(cfg.tab):
        return True
    rijen = google.sheets_get(cfg.sheet_id, f"'{cfg.tab}'!A1:AZ")
    if not rijen:
        return True
    kop = rijen[0]
    if "Vraag" not in kop or "Vraag-ID" not in kop:
        return True
    v, i = kop.index("Vraag"), kop.index("Vraag-ID")
    return any(len(r) > v and r[v].strip() and not (r[i] if len(r) > i else "").strip() for r in rijen[1:])


STATUS_KOP = ["Laatste meting", "Vragen", "Actief gemeten", "Met data", "Koppeling Search Console",
              "Koppeling GA4", "Koppeling sheet", "Melding"]


def status_rij(s: Status) -> list:
    return [s.laatste_meting, s.vragen, s.actief, s.met_data, s.search_console, s.ga4, s.sheet, s.melding]
