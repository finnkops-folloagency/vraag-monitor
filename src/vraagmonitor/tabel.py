"""Het ene tabblad per set: één rij per vraag met invoer, metingen, signaal en acties.

Paarse koppen vult de consultant in, grijze koppen vult de monitor. De monitor schrijft
nooit in paarse kolommen van bestaande rijen (alleen een Vraag-ID als dat ontbreekt).
Kolommen worden op koptekst gevonden, dus volgorde mag veranderen en nieuwe kolommen
worden rechts toegevoegd. Er staan geen formules in: alles is platte data, zodat een
AI-model het tabblad direct kan lezen.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from vraagmonitor.sheet import Werksheet, kolom


@dataclass(frozen=True)
class Kolom:
    naam: str
    invoer: bool = False
    breedte: int = 110
    formaat: str = ""        # numberFormat-patroon
    uitleg: str = ""


PCT = "+0%;-0%;0%"
PLAATS = "+0.0;-0.0;0.0"

KOLOMMEN: list[Kolom] = [
    Kolom("Vraag-ID", False, 80, "", "Vast ID, vult de monitor in. Nooit wijzigen: alle historie hangt eraan."),
    Kolom("Vraag", True, 380, "", "De zoekvraag zoals mensen hem stellen."),
    Kolom("Zoekvolume", True, 95, "#,##0", "Maandelijks zoekvolume uit de bron (bijvoorbeeld Ahrefs)."),
    Kolom("Cluster", True, 150, "", "Eigen indeling, bijvoorbeeld categorie of thema."),
    Kolom("Doelpagina", True, 260, "", "Pad of URL van de pagina waar het antwoord hoort."),
    Kolom("Prioriteit", True, 80, "", "1 = hoogst."),
    Kolom("Status", True, 100, "", "Actief of Gepauzeerd. Gepauzeerd wordt niet gemeten."),
    Kolom("Actiedatum", True, 100, "dd-mm-yyyy", "Datum waarop de laatste actie voor deze vraag live ging."),
    Kolom("Actie", True, 160, "", "Type actie."),
    Kolom("Actie omschrijving", True, 260, "", "Wat er precies is aangepast."),
    Kolom("Signaal", False, 150, "", "Daler, Stijger, Kannibalisatie, Doelpagina rankt niet, Kans, Nieuw, Stabiel, Weinig data, Geen data, Variant of Gepauzeerd."),
    Kolom("Toelichting", False, 320, "", "Waarom dit signaal, in cijfers."),
    Kolom("Vertoningen 28d", False, 100, "#,##0", "Search Console, laatste 28 dagen met data."),
    Kolom("Vertoningen Δ% 3m", False, 95, PCT, "Ten opzichte van dezelfde 28 dagen 3 maanden eerder."),
    Kolom("Vertoningen Δ% 6m", False, 95, PCT, ""),
    Kolom("Vertoningen Δ% 12m", False, 95, PCT, "Seizoensvrij: het eerlijkste vergelijk."),
    Kolom("Kliks 28d", False, 80, "#,##0", ""),
    Kolom("Kliks Δ% 3m", False, 90, PCT, ""),
    Kolom("Kliks Δ% 6m", False, 90, PCT, ""),
    Kolom("Kliks Δ% 12m", False, 90, PCT, ""),
    Kolom("Positie", False, 75, "0.0", "Gemiddelde positie, gewogen naar vertoningen."),
    Kolom("Positie Δ 3m", False, 90, PLAATS, "In plaatsen, + is beter."),
    Kolom("Positie Δ 6m", False, 90, PLAATS, ""),
    Kolom("Positie Δ 12m", False, 90, PLAATS, ""),
    Kolom("CTR", False, 70, "0.0%", ""),
    Kolom("Top-URL", False, 260, "", "Pagina met de meeste vertoningen voor deze vraag."),
    Kolom("Rankende URL's", False, 320, "", "Pagina's met minstens 5% van de vertoningen, met aandeel."),
    Kolom("Aantal URL's", False, 80, "0", ""),
    Kolom("Doelpagina rankt", False, 90, "", "Ja als de Top-URL de doelpagina is."),
    Kolom("Sessies top-URL 28d", False, 110, "#,##0", "GA4, organisch, landingspagina = Top-URL. Gedeeld met andere vragen op die pagina."),
    Kolom("Omzet top-URL 28d", False, 110, "€ #,##0", "GA4, organische aankoopomzet met de Top-URL als landingspagina."),
    Kolom("Omzet top-URL Δ% 12m", False, 110, PCT, ""),
    Kolom("Vertoningen per maand", False, 260, "", "Volledige maanden, oud naar nieuw, gescheiden door een puntkomma."),
    Kolom("Positie per maand", False, 260, "", "Zelfde maanden; leeg = geen vertoningen."),
    Kolom("Kliks voor actie", False, 95, "#,##0", "28 dagen voor de actiedatum."),
    Kolom("Kliks na actie", False, 95, "#,##0", "28 dagen tot 90 dagen na de actiedatum."),
    Kolom("Effect actie kliks", False, 95, PCT, ""),
    Kolom("Positie voor actie", False, 95, "0.0", ""),
    Kolom("Positie na actie", False, 95, "0.0", ""),
    Kolom("Actiehistorie", False, 380, "", "Alle eerdere acties met hun effect, nieuwste bovenaan."),
    Kolom("Bron", False, 200, "", "Waar de vraag vandaan komt."),
    Kolom("Toegevoegd op", False, 100, "dd-mm-yyyy", ""),
    Kolom("Bijgewerkt op", False, 100, "dd-mm-yyyy", "Laatste meting door de monitor."),
]
NAMEN = [k.naam for k in KOLOMMEN]
INVOER = {k.naam for k in KOLOMMEN if k.invoer}
UITVOER = [k.naam for k in KOLOMMEN if not k.invoer and k.naam not in ("Vraag-ID", "Bron", "Toegevoegd op")]

STATUSSEN = ["Actief", "Gepauzeerd"]
ACTIES = ["Nieuwe content", "Content update", "FAQ toegevoegd", "Interne links", "Title of meta",
          "Structured data", "Samenvoegen of redirect", "Pruning", "Linkbuilding", "Overig"]
SIGNAAL_KLEUR = {
    "Daler": ("#F4CCCC", "#990000"), "Stijger": ("#D9EAD3", "#274E13"),
    "Kannibalisatie": ("#FCE5CD", "#783F04"), "Doelpagina rankt niet": ("#FFF2CC", "#7F6000"),
    "Kans": ("#EDE7FF", "#351C75"), "Nieuw": ("#CFE2F3", "#073763"), "Variant": ("#EEEEEE", "#666666"),
}
PAARS, GRIJS = "#351C75", "#5B5B5B"


def _rgb(h: str) -> dict:
    h = h.lstrip("#")
    return {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}


def _bereik(sid: int, r1: int, r2: int | None, c1: int, c2: int) -> dict:
    b = {"sheetId": sid, "startRowIndex": r1, "startColumnIndex": c1, "endColumnIndex": c2}
    if r2 is not None:
        b["endRowIndex"] = r2
    return b


def opmaak_verzoeken(sid: int, kop: list[str]) -> list[dict]:
    """Opmaak voor het hele tabblad, op basis van de kolommen zoals ze nu in de kop staan."""
    per_naam = {k.naam: k for k in KOLOMMEN}
    req: list[dict] = [{"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {
        "frozenRowCount": 1, "frozenColumnCount": 2}}, "fields": "gridProperties.frozenRowCount,gridProperties.frozenColumnCount"}}]
    for i, naam in enumerate(kop):
        k = per_naam.get(naam)
        if not k:
            continue
        kleur = PAARS if k.invoer else GRIJS
        req.append({"repeatCell": {"range": _bereik(sid, 0, 1, i, i + 1), "cell": {
            "note": k.uitleg or None,
            "userEnteredFormat": {"backgroundColor": _rgb(kleur), "wrapStrategy": "WRAP", "verticalAlignment": "MIDDLE",
                                  "textFormat": {"bold": True, "foregroundColor": _rgb("#FFFFFF")}}},
            "fields": "note,userEnteredFormat(backgroundColor,wrapStrategy,verticalAlignment,textFormat)"}})
        req.append({"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": i,
                    "endIndex": i + 1}, "properties": {"pixelSize": k.breedte}, "fields": "pixelSize"}})
    idx = {n: i for i, n in enumerate(kop)}

    def lijst(naam: str, waarden: list[str]) -> None:
        if naam in idx:
            req.append({"setDataValidation": {"range": _bereik(sid, 1, None, idx[naam], idx[naam] + 1), "rule": {
                "condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": w} for w in waarden]},
                "strict": False, "showCustomUi": True}}})

    lijst("Status", STATUSSEN)
    lijst("Actie", ACTIES)
    lijst("Prioriteit", ["1", "2", "3"])
    if "Actiedatum" in idx:
        req.append({"setDataValidation": {"range": _bereik(sid, 1, None, idx["Actiedatum"], idx["Actiedatum"] + 1),
                    "rule": {"condition": {"type": "DATE_IS_VALID"}, "strict": False}}})
    if "Signaal" in idx:
        c = idx["Signaal"]
        for tekst, (bg, fg) in SIGNAAL_KLEUR.items():
            req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, 1, None, c, c + 1)], "booleanRule": {
                "condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": tekst}]},
                "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg), "bold": True}}}}}})
    for naam in kop:
        if "Δ" in naam or naam == "Effect actie kliks":
            c = idx[naam]
            for type_, bg, fg in (("NUMBER_LESS", "#F4CCCC", "#990000"), ("NUMBER_GREATER", "#D9EAD3", "#274E13")):
                req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, 1, None, c, c + 1)], "booleanRule": {
                    "condition": {"type": type_, "values": [{"userEnteredValue": "0"}]},
                    "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg)}}}}}})
    req.append({"setBasicFilter": {"filter": {"range": _bereik(sid, 0, None, 0, len(kop))}}})
    return req


def getal_verzoeken(sid: int, kop: list[str], rijen: int) -> list[dict]:
    """Getalnotatie per kolom over alle rijen. Wordt na elke run opnieuw gezet: zo klopt het
    ook voor rijen die later zijn toegevoegd en voor tabbladen van een oudere versie."""
    per_naam = {k.naam: k for k in KOLOMMEN}
    out = []
    for i, naam in enumerate(kop):
        k = per_naam.get(naam)
        if k and k.formaat:
            soort = "DATE" if "yyyy" in k.formaat else "NUMBER"
            out.append({"repeatCell": {"range": _bereik(sid, 1, rijen + 1, i, i + 1), "cell": {"userEnteredFormat": {
                "numberFormat": {"type": soort, "pattern": k.formaat}}}, "fields": "userEnteredFormat.numberFormat"}})
    return out


@dataclass
class Rij:
    nummer: int              # rij in de sheet (2 = eerste datarij)
    waarden: dict[str, str]

    def get(self, naam: str) -> str:
        return str(self.waarden.get(naam, "") or "").strip()


class Tabel:
    """Leest en schrijft het tabblad van één set."""

    def __init__(self, ws: Werksheet, tab: str):
        self.ws, self.tab = ws, tab
        self.kop: list[str] = []
        self.rijen: list[Rij] = []

    def zorg_dat_hij_bestaat(self) -> bool:
        """Maakt het tabblad met kop en opmaak als het er nog niet is. Geeft True als nieuw."""
        nieuw = not self.ws.heeft(self.tab)
        if nieuw:
            self.ws.zorg_voor_tab(self.tab)
            if not self.ws.heeft(self.tab):  # droog draaien: er wordt niets aangemaakt
                self.kop = list(NAMEN)
                return True
            self.ws.g.sheets_put(self.ws.id, f"'{self.tab}'!A1:{kolom(len(NAMEN))}1", [NAMEN])
        kop = (self.ws.g.sheets_get(self.ws.id, f"'{self.tab}'!1:1") or [[]])[0]
        ontbrekend = [n for n in NAMEN if n not in kop]
        if ontbrekend:  # nieuwe kolommen uit een latere versie komen rechts erbij
            start = len(kop) + 1
            self.ws.zorg_voor_ruimte(self.tab, 1, len(kop) + len(ontbrekend))
            self.ws.g.sheets_put(self.ws.id, f"'{self.tab}'!{kolom(start)}1:{kolom(start + len(ontbrekend) - 1)}1", [ontbrekend])
            kop += ontbrekend
        self.kop = kop
        if nieuw or ontbrekend:
            self.ws.g.sheets_batch_update(self.ws.id, opmaak_verzoeken(self.ws.tabs[self.tab]["sheetId"], kop))
        return nieuw

    def lees(self) -> None:
        if not self.ws.heeft(self.tab):
            return
        waarden = self.ws.g.sheets_get(self.ws.id, f"'{self.tab}'!A1:{kolom(max(len(self.kop), len(NAMEN)) + 5)}")
        if not waarden:
            return
        self.kop = waarden[0]
        self.rijen = []
        for i, r in enumerate(waarden[1:], start=2):
            if any(str(c).strip() for c in r):
                self.rijen.append(Rij(i, {h: (r[j] if j < len(r) else "") for j, h in enumerate(self.kop)}))

    def kolomletter(self, naam: str) -> str:
        return kolom(self.kop.index(naam) + 1)

    def voeg_toe(self, nieuwe: list[dict[str, object]]) -> None:
        if not nieuwe:
            return
        start = (self.rijen[-1].nummer if self.rijen else 1) + 1
        self.ws.zorg_voor_ruimte(self.tab, start + len(nieuwe), len(self.kop))
        rijen = [[n.get(h, "") for h in self.kop] for n in nieuwe]
        self.ws.g.sheets_put(self.ws.id, f"'{self.tab}'!A{start}:{kolom(len(self.kop))}{start + len(nieuwe) - 1}", rijen)
        for i, n in enumerate(nieuwe):
            self.rijen.append(Rij(start + i, {h: str(n.get(h, "")) for h in self.kop}))

    def zet_getalnotatie(self) -> None:
        if self.tab in self.ws.tabs and self.rijen:
            laatste = max(r.nummer for r in self.rijen)
            sid = self.ws.tabs[self.tab]["sheetId"]
            req = getal_verzoeken(sid, self.kop, laatste)
            # het filter moet alle rijen omvatten; bestaande filterkeuzes blijven staan
            f = self.ws.filters.get(self.tab) or {}
            if f.get("range", {}).get("endRowIndex", 0) and f["range"]["endRowIndex"] < laatste:
                nieuw = {k: v for k, v in f.items() if k in ("filterSpecs", "sortSpecs", "criteria")}
                nieuw["range"] = _bereik(sid, 0, None, 0, len(self.kop))
                req.append({"setBasicFilter": {"filter": nieuw}})
            self.ws.g.sheets_batch_update(self.ws.id, req)

    def schrijf_cellen(self, cellen: list[tuple[int, str, object]]) -> None:
        """(rij, kolomnaam, waarde)"""
        self.ws.schrijf_cellen([(f"'{self.tab}'!{self.kolomletter(n)}{r}", w) for r, n, w in cellen])

    def schrijf_uitvoer(self, per_rij: dict[int, dict[str, object]]) -> None:
        """Schrijft alle grijze kolommen in één keer, per aaneengesloten kolomblok."""
        if not per_rij:
            return
        namen = [n for n in self.kop if n in UITVOER]
        blokken: list[list[str]] = []
        for n in namen:
            if blokken and self.kop.index(n) == self.kop.index(blokken[-1][-1]) + 1:
                blokken[-1].append(n)
            else:
                blokken.append([n])
        laatste = max(per_rij)
        data = []
        for blok in blokken:
            waarden = [[per_rij.get(r, {}).get(n, "") if r in per_rij else None for n in blok]
                       for r in range(2, laatste + 1)]
            # rijen zonder vraag laten we leeg: None wordt een lege cel
            waarden = [[("" if w is None else w) for w in rij] for rij in waarden]
            data.append((f"'{self.tab}'!{self.kolomletter(blok[0])}2:{self.kolomletter(blok[-1])}{laatste}", waarden))
        self.ws.g.sheets_put_many(self.ws.id, data)


def vandaag_serieel(d: date) -> int:
    return (d - date(1899, 12, 30)).days
