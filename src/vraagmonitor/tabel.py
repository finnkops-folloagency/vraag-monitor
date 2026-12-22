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

# Drie blokken, van links naar rechts:
# 1. KERN: wat je moet zien om te weten of een vraag goed gaat en wat te doen (altijd zichtbaar).
# 2. JOUW ACTIE: wat de consultant invult als hij iets aanpast (paars).
# 3. DETAILS: alle meetdata, standaard ingeklapt. Klik op + boven de kolommen om ze te tonen.
KERN: list[Kolom] = [
    Kolom("Signaal", False, 150, "", "Daler, Kannibalisatie en Doelpagina rankt niet vragen actie. Kans = dicht bij de top 3. "
          "Stijger en Nieuw gaan goed. Stabiel, Weinig data en Geen data: niets te doen."),
    Kolom("Vraag", True, 340, "", "De zoekvraag zoals mensen hem stellen."),
    Kolom("Wat te doen", False, 380, "", "Concrete volgende stap, met de reden in cijfers. Bij Daler, Kans, Kannibalisatie en Doelpagina rankt niet "
          "leest de monitor de pagina en zegt hij precies wat je moet herschrijven. Alleen voor vragen die ooit vertoningen hadden."),
    Kolom("Groei zichtbaarheid", False, 100, PCT, "Vertoningen in Google (Search Console telt AI Overviews en AI Mode mee), "
          "volgens de vergelijking die je kiest bovenaan het actietabblad. Zie kolom Vergelijking."),
    Kolom("Groei kliks", False, 90, PCT, "Kliks, volgens dezelfde vergelijking."),
    Kolom("Omzet vraag (geschat)", False, 100, "€ #,##0", "GA4-omzet van alle pagina's waarmee je op deze vraag rankt, verdeeld naar het aandeel "
          "van deze vraag in de organische kliks van elke pagina. Gekozen periode. Een schatting: GA4 weet niet via welke zoekopdracht iemand kwam."),
    Kolom("Positie", False, 70, "0.0", "Gemiddelde positie in Google in de gekozen periode."),
    Kolom("Rankende URL's", False, 330, "", "Pagina's waarmee je nu op deze vraag gevonden wordt, met hun aandeel."),
    Kolom("Doelpagina", True, 240, "", "Pad of URL van de pagina waar het antwoord hoort. Vul in: dan ziet de monitor of de juiste pagina rankt."),
    Kolom("Zoekvolume", True, 90, "#,##0", "Maandelijks zoekvolume uit de bron (bijvoorbeeld Ahrefs)."),
]
JOUW_ACTIE: list[Kolom] = [
    Kolom("Actiedatum", True, 100, "dd-mm-yyyy", "Datum waarop je aanpassing live ging. De monitor meet het effect en haalt de vraag 90 dagen uit de actielijst."),
    Kolom("Actie", True, 150, "", "Type aanpassing."),
    Kolom("Actie omschrijving", True, 240, "", "Wat er precies is aangepast."),
    Kolom("Effect actie kliks", False, 95, PCT, "Kliks in de 28 dagen tot 90 dagen na de actie t.o.v. de 28 dagen ervoor."),
    Kolom("Status", True, 95, "", "Actief of Gepauzeerd. Gepauzeerd wordt niet gemeten."),
]
DETAILS: list[Kolom] = [
    Kolom("Vraag-ID", False, 80, "", "Vast ID, vult de monitor in. Nooit wijzigen: alle historie hangt eraan."),
    Kolom("Cluster", True, 140, "", "Eigen indeling, bijvoorbeeld categorie of thema."),
    Kolom("Prioriteit", True, 80, "", "1 = hoogst."),
    Kolom("Toelichting", False, 300, "", "Waarom dit signaal, in cijfers."),
    Kolom("Impact", False, 80, "#,##0", "Hoe zwaar de vraag weegt: hoogste van vertoningen in de periode, in de vergelijkperiode en zoekvolume. Bepaalt de volgorde in het overzicht."),
    Kolom("Vergelijking", False, 200, "", "De vergelijking waarmee Groei en Signaal zijn berekend. Kies hem bovenaan het actietabblad."),
    Kolom("Vertoningen periode", False, 100, "#,##0", "Vertoningen in de gekozen periode."),
    Kolom("Vertoningen vergelijkperiode", False, 110, "#,##0", "Vertoningen in de periode waarmee vergeleken wordt. Daler en Stijger pas vanaf 100 per 28 dagen."),
    Kolom("Kliks periode", False, 90, "#,##0", ""),
    Kolom("Kliks vergelijkperiode", False, 100, "#,##0", ""),
    Kolom("Gematchte zoekopdrachten", False, 340, "", "Zoekopdrachten uit Search Console die bij deze vraag zijn geteld (aantal, de grootste vijf met vertoningen). "
          "Ook varianten: zonder vraagwoorden, meervoud, andere volgorde, een tikfout, los of aaneen geschreven. "
          "Search Console laat zeldzame zoekopdrachten anoniem weg; die zijn per vraag niet te zien."),
    Kolom("Vertoningen 28d", False, 100, "#,##0", "Search Console, laatste 28 dagen met data."),
    Kolom("Vertoningen Δ% 3m", False, 95, PCT, "Ten opzichte van dezelfde 28 dagen 3 maanden eerder."),
    Kolom("Vertoningen Δ% 6m", False, 95, PCT, ""),
    Kolom("Vertoningen Δ% 12m", False, 95, PCT, "Seizoensvrij: het eerlijkste vergelijk."),
    Kolom("Kliks 28d", False, 80, "#,##0", ""),
    Kolom("Kliks Δ% 3m", False, 90, PCT, ""),
    Kolom("Kliks Δ% 6m", False, 90, PCT, ""),
    Kolom("Kliks Δ% 12m", False, 90, PCT, ""),
    Kolom("Positie Δ 3m", False, 90, PLAATS, "In plaatsen, + is beter."),
    Kolom("Positie Δ 6m", False, 90, PLAATS, ""),
    Kolom("Positie Δ 12m", False, 90, PLAATS, ""),
    Kolom("CTR", False, 70, "0.0%", ""),
    Kolom("Top-URL", False, 240, "", "Pagina met de meeste vertoningen voor deze vraag."),
    Kolom("Aantal URL's", False, 80, "0", ""),
    Kolom("Doelpagina rankt", False, 90, "", "Ja als de Top-URL de doelpagina is."),
    Kolom("Koopt vooral", False, 300, "", "GA4, 90 dagen, organisch: het product dat bezoekers het meest kopen nadat ze op de pagina van deze vraag landden, "
          "ook als de aankoop op een andere pagina plaatsvond (bijvoorbeeld een blog die naar een product linkt), met de productpagina."),
    Kolom("Transacties vraag (geschat)", False, 110, "#,##0.0", "GA4-aankopen van alle rankende pagina's, op dezelfde manier verdeeld als de omzet."),
    Kolom("Omzet vraag Δ%", False, 100, PCT, "Geschatte omzet van de vraag t.o.v. de vergelijkperiode."),
    Kolom("Sessies top-URL", False, 110, "#,##0", "GA4, organisch, landingspagina = Top-URL, gekozen periode. Gedeeld met alle andere zoekwoorden op die pagina."),
    Kolom("Omzet top-URL", False, 110, "€ #,##0", "GA4, organische aankoopomzet van de hele Top-URL (alle zoekwoorden samen), gekozen periode."),
    Kolom("Omzet top-URL Δ%", False, 110, PCT, "T.o.v. de vergelijkperiode."),
    Kolom("Content-check pagina", False, 200, "", "De pagina die de monitor heeft gelezen voor het herschrijfadvies in Wat te doen (doelpagina, anders de Top-URL)."),
    Kolom("Vertoningen per maand", False, 240, "", "Volledige maanden, oud naar nieuw, gescheiden door een puntkomma."),
    Kolom("Positie per maand", False, 240, "", "Zelfde maanden; leeg = geen vertoningen."),
    Kolom("Kliks voor actie", False, 95, "#,##0", "28 dagen voor de actiedatum."),
    Kolom("Kliks na actie", False, 95, "#,##0", "28 dagen tot 90 dagen na de actiedatum."),
    Kolom("Positie voor actie", False, 95, "0.0", ""),
    Kolom("Positie na actie", False, 95, "0.0", ""),
    Kolom("Actiehistorie", False, 340, "", "Alle eerdere acties met hun effect, nieuwste bovenaan."),
    Kolom("Bron", False, 200, "", "Waar de vraag vandaan komt."),
    Kolom("Toegevoegd op", False, 100, "dd-mm-yyyy", ""),
    Kolom("Bijgewerkt op", False, 100, "dd-mm-yyyy", "Laatste meting door de monitor."),
]
KOLOMMEN: list[Kolom] = KERN + JOUW_ACTIE + DETAILS
OBSOLEET = ["Groei 12m", "Groei 3m", "Sessies top-URL 28d", "Omzet top-URL 28d", "Omzet top-URL Δ% 12m"]  # kolommen van een eerdere versie die de monitor weghaalt
RUIS = ["Geen data", "Weinig data", "Gepauzeerd", "Variant"]  # standaard weggefilterd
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
PAARS, GRIJS, KERNKLEUR = "#784DFF", "#8A8A8A", "#1E0032"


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
    # alles eerst zichtbaar: een kolom die uit de ingeklapte detailgroep naar voren verhuist, blijft anders verborgen
    req.append({"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": 0, "endIndex": len(kop)},
                "properties": {"hiddenByUser": False}, "fields": "hiddenByUser"}})
    for i, naam in enumerate(kop):
        k = per_naam.get(naam)
        if not k:
            continue
        kleur = PAARS if k.invoer else KERNKLEUR if k in KERN else GRIJS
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
        if "Δ" in naam or naam in ("Effect actie kliks", "Groei zichtbaarheid", "Groei kliks", "Omzet vraag Δ%"):
            c = idx[naam]
            for type_, bg, fg in (("NUMBER_LESS", "#F4CCCC", "#990000"), ("NUMBER_GREATER", "#D9EAD3", "#274E13")):
                req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, 1, None, c, c + 1)], "booleanRule": {
                    "condition": {"type": type_, "values": [{"userEnteredValue": "0"}]},
                    "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg)}}}}}})
    spec = []
    if "Signaal" in idx:
        spec = [{"columnIndex": idx["Signaal"], "filterCriteria": {"hiddenValues": RUIS}}]
    req.append({"setBasicFilter": {"filter": {"range": _bereik(sid, 0, None, 0, len(kop)), "filterSpecs": spec}}})
    req.append({"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "ROWS", "startIndex": 0, "endIndex": 1},
                "properties": {"pixelSize": 42}, "fields": "pixelSize"}})
    # details inklappen in een kolomgroep
    det = [idx[k.naam] for k in DETAILS if k.naam in idx]
    if det and max(det) - min(det) + 1 == len(det):
        rng = {"sheetId": sid, "dimension": "COLUMNS", "startIndex": min(det), "endIndex": max(det) + 1}
        req.append({"addDimensionGroup": {"range": rng}})
        req.append({"updateDimensionGroup": {"dimensionGroup": {"range": rng, "depth": 1, "collapsed": True},
                    "fields": "collapsed"}})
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
        if nieuw or ontbrekend or self.ws.layout(self.tab) != LAYOUT_VERSIE:
            self.herindelen()
        return nieuw

    def herindelen(self) -> None:
        """Zet de kolommen in de vaste volgorde (kern, jouw actie, details) en maakt de opmaak opnieuw.
        Gegevens verhuizen mee met hun kolom; eigen kolommen van de gebruiker komen achteraan."""
        sid = self.ws.tabs[self.tab]["sheetId"]
        kop, req = list(self.kop), [{"clearBasicFilter": {"sheetId": sid}}]
        # oude opmaak eerst weg: kolommen verwijderen laat anders regels verdwijnen die we daarna nog tellen
        oud = self.ws.opmaak_info(self.tab)
        req += [{"deleteConditionalFormatRule": {"sheetId": sid, "index": 0}} for _ in range(oud["regels"])]
        req += [{"deleteDimensionGroup": {"range": g["range"]}} for g in oud["groepen"]]
        # kolommen die de monitor vroeger vulde maar niet meer kent, verdwijnen. Eigen kolommen van de
        # consultant en paarse invoerkolommen blijven altijd staan (achteraan), zodat er niets verloren gaat.
        weg = [n for n in set(OBSOLEET) | set(self.ws.monitor_kolommen(self.tab)) if n not in NAMEN]
        for naam in weg:
            if naam in kop:
                i = kop.index(naam)
                req.append({"deleteDimension": {"range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1}}})
                kop.pop(i)
        for doel, naam in enumerate(NAMEN):
            i = kop.index(naam)
            if i != doel:
                req.append({"moveDimension": {"source": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
                                              "destinationIndex": doel}})
                kop.insert(doel, kop.pop(i))
        req += opmaak_verzoeken(sid, kop)
        self.ws.g.sheets_batch_update(self.ws.id, req)
        self.ws.zet_layout(self.tab, LAYOUT_VERSIE, [k.naam for k in KOLOMMEN if not k.invoer])
        self.kop = kop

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
        """Getalnotatie over alle rijen. Google slaat rijen over die het filter verbergt, dus het
        filter gaat er in dezelfde batch even af en daarna met dezelfde keuzes weer op."""
        if self.tab not in self.ws.tabs or not self.rijen:
            return
        self.ws._laad_meta()
        laatste = max(r.nummer for r in self.rijen)
        sid = self.ws.tabs[self.tab]["sheetId"]
        f = self.ws.filters.get(self.tab) or {}
        nieuw = {k: v for k, v in f.items() if k in ("filterSpecs", "sortSpecs")}
        nieuw["range"] = _bereik(sid, 0, None, 0, len(self.kop))
        req = [{"clearBasicFilter": {"sheetId": sid}}] + getal_verzoeken(sid, self.kop, laatste)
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


# De indeling krijgt automatisch een nieuwe versie zodra de kolommen of de opmaakcode veranderen.
# Elke sheet ziet dat bij de eerstvolgende run en wordt dan volledig omgezet: kolommen erbij, eraf,
# op volgorde en opnieuw opgemaakt. Er hoeft nergens handmatig een versienummer opgehoogd te worden.
def _versie() -> str:
    import hashlib
    import inspect
    bron = repr([(k.naam, k.invoer, k.breedte, k.formaat, k.uitleg) for k in KOLOMMEN]) + repr(SIGNAAL_KLEUR) \
        + inspect.getsource(opmaak_verzoeken) + inspect.getsource(Tabel.herindelen)
    return hashlib.sha1(bron.encode()).hexdigest()[:10]


LAYOUT_VERSIE = _versie()
