"""Het tabblad '<tab> acties': één blik op wat nu aandacht vraagt.

Alles is formule op het hoofdtabblad, dus het volgt direct wat de consultant invult: zet je
een Actiedatum, dan schuift de vraag van 'Actie nodig' naar 'In uitvoering'. De monitor
zet het tabblad alleen neer (en opnieuw bij een nieuwe indeling).
"""

from __future__ import annotations

from vraagmonitor.gsc import PERIODES
from vraagmonitor.sheet import kolom
from vraagmonitor.tabel import LAYOUT_VERSIE, PCT, SIGNAAL_KLEUR, _bereik, _rgb

ALLE_CLUSTERS = "Alle clusters"
KEUZE_PERIODE, KEUZE_CLUSTER = "B3", "C3"   # keuzelijsten bovenaan het actietabblad

# Automatische versie: verandert deze code of de indeling van het hoofdtabblad (de formules verwijzen naar
# kolomnummers), dan bouwt elke sheet dit tabblad bij de eerstvolgende run opnieuw op. Keuzes en maandhistorie blijven.
def _versie() -> str:
    import hashlib
    with open(__file__, encoding="utf-8") as f:
        return hashlib.sha1((f.read() + LAYOUT_VERSIE).encode()).hexdigest()[:10]


VERSIE = _versie()
PUNTKOMMA_TALEN = {"nl", "de", "fr", "es", "it", "pt", "da", "sv", "nb", "no", "fi", "pl", "cs", "ru", "tr", "id", "ro", "hu"}
ACTIE = "^(Daler|Kannibalisatie|Doelpagina rankt niet)$"

# Een lege Actiedatum is in Sheets soms een lege tekst, en tekst is groter dan elk getal:
# daarom expliciet op "" testen.
GEEN_RECENTE_ACTIE = '((({AD}="")+({AD}<TODAY()-90))>0)'
# Clusterfilter uit de keuzelijst in C3: leeg of "Alle clusters" = alles.
IN_CLUSTER = '((($C$3="' + ALLE_CLUSTERS + '")+($C$3="")+({CL}=$C$3))>0)'

# (titel, uitleg, filter, aantal rijen, kolommen uit het hoofdtabblad)
SECTIES = [
    ("Actie nodig", "Dalende vragen, kannibalisatie en vragen waarop de verkeerde pagina rankt. Grootste impact bovenaan.",
     'REGEXMATCH({S};"{ACTIE}")*({ST}<>"Gepauzeerd")*{GR}*{IC}', 20,
     ["Signaal", "Vraag", "Wat te doen", "Groei zichtbaarheid", "Groei kliks", "Rankende URL's", "Doelpagina"]),
    ("Kansen", "Positie 4 tot 15 met genoeg vertoningen: met een kleine verbetering in de top 3.",
     '({S}="Kans")*({ST}<>"Gepauzeerd")*{GR}*{IC}', 15,
     ["Signaal", "Vraag", "Wat te doen", "Groei zichtbaarheid", "Groei kliks", "Rankende URL's", "Doelpagina"]),
    ("Gaat goed", "Stijgers en nieuwe zichtbaarheid: leer ervan.",
     'REGEXMATCH({S};"^(Stijger|Nieuw)$")*{IC}', 10,
     ["Signaal", "Vraag", "Wat te doen", "Groei zichtbaarheid", "Groei kliks", "Rankende URL's", "Doelpagina"]),
    ("In uitvoering", "Vragen met een actie in de laatste 90 dagen. Het effect verschijnt 90 dagen na de actiedatum.",
     '({AD}<>"")*({AD}>=TODAY()-90)*{IC}', 15,
     ["Signaal", "Vraag", "Actie omschrijving", "Effect actie kliks", "Groei zichtbaarheid", "Actie", "Actiedatum"]),
]
TELLERS = [
    ("Actie nodig", 'SUMPRODUCT(REGEXMATCH({S};"{ACTIE}")*({ST}<>"Gepauzeerd")*{GR}*{IC})'),
    ("Kansen", 'SUMPRODUCT(({S}="Kans")*({ST}<>"Gepauzeerd")*{GR}*{IC})'),
    ("Gaat goed", 'SUMPRODUCT(REGEXMATCH({S};"^(Stijger|Nieuw)$")*{IC})'),
    ("In uitvoering", 'SUMPRODUCT(({AD}<>"")*({AD}>=TODAY()-90)*{IC})'),
    ("Stabiel", 'SUMPRODUCT(({S}="Stabiel")*{IC})'),
    ("Te weinig data", 'SUMPRODUCT(REGEXMATCH({S};"^(Weinig data|Geen data)$")*{IC})'),
]
BREEDTES = [150, 320, 400, 100, 90, 320, 220]
TREND_RIJ = 7          # titel van de grafiek; de grafiek zelf staat eronder
SECTIES_VANAF = 26     # eerste sectie onder de grafiek
TREND_KOL = 9          # kolom I: Maand, J: Vertoningen, K: Kliks (bron van de grafiek)
TREND_MAANDEN = 24
DONKER, LICHT = "#1E0032", "#F2EEFF"


def naam(tab: str) -> str:
    return f"{tab} acties"


def _plan(tab: str, kop: list[str], sep: str):
    """Geeft (cellen met formules/teksten, opmaakposities)."""
    q = "'" + tab.replace("'", "''") + "'"

    def k(n: str) -> str:
        c = kolom(kop.index(n) + 1)
        return f"{q}!{c}2:{c}"

    vars_ = {"S": k("Signaal"), "ST": k("Status"), "AD": k("Actiedatum"), "CL": k("Cluster"), "ACTIE": ACTIE}
    vars_["GR"] = GEEN_RECENTE_ACTIE.format(**vars_)
    vars_["IC"] = IN_CLUSTER.format(**vars_)

    def f(s: str) -> str:
        s = s.format(**vars_)
        return s.replace(";", sep)

    cellen = {
        "A1": "Wat vraagt nu aandacht",
        "A2": f('="Vragen in " & COUNTA({S}) & " · laatste meting " & TEXT(MAX(' + k("Bijgewerkt op") + ');"dd-mm-yyyy") & '
                '" · Zet een Actiedatum in het tabblad ' + tab + ' zodra je iets aanpast: de vraag schuift dan naar In uitvoering."'),
        "A3": "Vergelijking en cluster ▸",
    }
    for i, (titel, formule) in enumerate(TELLERS):
        c = kolom(i + 1)
        cellen[f"{c}4"] = titel
        cellen[f"{c}5"] = "=" + f(formule)
    cellen[f"A{TREND_RIJ}"] = ("Grafiek: vertoningen (links) en kliks (rechts) per maand, opgeteld over alle vragen in deze set. Search Console bewaart 16 maanden; "
                               "de monitor bewaart elke maand, zodat de grafiek doorgroeit tot 24 maanden.")
    t = kolom(TREND_KOL)
    cellen[f"{t}1"], cellen[f"{kolom(TREND_KOL + 1)}1"], cellen[f"{kolom(TREND_KOL + 2)}1"] = "Maand", "Vertoningen", "Kliks"
    rij, secties = SECTIES_VANAF, []
    breed = kolom(len(kop))
    for titel, uitleg, voorwaarde, n, kolommen in SECTIES:
        cellen[f"A{rij}"] = titel
        cellen[f"B{rij}"] = uitleg
        for j, kn in enumerate(kolommen):
            cellen[f"{kolom(j + 1)}{rij + 1}"] = kn
        nrs = ";".join(str(kop.index(kn) + 1) for kn in kolommen)
        bron = f"{q}!A2:{breed}"
        cond = voorwaarde.format(**vars_)
        impact = kop.index("Impact") + 1
        # ARRAY_CONSTRAIN in plaats van TAKE: TAKE bestaat niet in elke Sheets-versie
        formule = (f'=IFERROR(ARRAY_CONSTRAIN(CHOOSECOLS(SORT(FILTER({bron};{cond});{impact};FALSE);{nrs});{n};{len(kolommen)});'
                   f'"Niets in deze lijst.")')
        cellen[f"A{rij + 2}"] = formule.replace(";", sep)
        secties.append((titel, rij, n, kolommen))
        rij += n + 4
    return cellen, secties


def bouw(ws, tab: str, kop: list[str], trend: list[tuple[str, int, int]] | None = None) -> None:
    """Zet het actietabblad neer als het ontbreekt of verouderd is."""
    doel = naam(tab)
    if ws.heeft(doel) and ws.layout(doel) == VERSIE:
        return
    sep = ";" if ws.locale.split("_")[0] in PUNTKOMMA_TALEN else ","
    cellen, secties = _plan(tab, kop, sep)
    if not ws.heeft(doel):
        index = ws.tabs[tab].get("index", 0)
        ws.g.sheets_batch_update(ws.id, [{"addSheet": {"properties": {"title": doel, "index": index,
                                 "gridProperties": {"rowCount": 140, "columnCount": 12, "frozenRowCount": 5}}}}])
        ws._laad_meta()
    if not ws.heeft(doel):  # droog draaien
        return
    sid = ws.tabs[doel]["sheetId"]
    ws.zorg_voor_ruimte(doel, 140, 12)
    ws.g.sheets_clear(ws.id, f"'{doel}'!A1:H140")  # kolom I:K (maandtotalen) blijft staan
    ws.g.sheets_formules(ws.id, [(f"'{doel}'!{a1}", [[w]]) for a1, w in cellen.items()])
    # eerst de maanddata: een grafiek op lege data maakt Google zelf om naar een staafdiagram
    schrijf_trend(ws, tab, trend or [])

    def opmaak(r1, r2, c1, c2, fmt, velden):
        return {"repeatCell": {"range": _bereik(sid, r1, r2, c1, c2), "cell": {"userEnteredFormat": fmt},
                               "fields": "userEnteredFormat(" + velden + ")"}}

    wit = {"foregroundColor": _rgb("#FFFFFF"), "bold": True}
    oud = ws.opmaak_info(doel)
    req = [{"deleteConditionalFormatRule": {"sheetId": sid, "index": 0}} for _ in range(oud["regels"])]
    # opmaak van een vorige indeling wissen (alleen kolom A:H; de maandtotalen in I:K blijven)
    req.append({"repeatCell": {"range": _bereik(sid, 0, 140, 0, 8), "cell": {}, "fields": "userEnteredFormat"}})
    req += [
        {"updateSheetProperties": {"properties": {"sheetId": sid, "tabColorStyle": {"rgbColor": _rgb("#784DFF")},
                                                  "gridProperties": {"frozenRowCount": 5, "hideGridlines": True}},
                                   "fields": "tabColorStyle,gridProperties.frozenRowCount,gridProperties.hideGridlines"}},
        opmaak(0, 1, 0, 7, {"textFormat": {"fontSize": 18, "bold": True, "foregroundColor": _rgb(DONKER)}}, "textFormat"),
        opmaak(1, 2, 0, 7, {"textFormat": {"foregroundColor": _rgb("#4B4753")}, "wrapStrategy": "OVERFLOW_CELL"}, "textFormat,wrapStrategy"),
        opmaak(3, 4, 0, len(TELLERS), {"backgroundColor": _rgb(LICHT), "textFormat": {"bold": True, "foregroundColor": _rgb(DONKER)},
                                       "horizontalAlignment": "CENTER"}, "backgroundColor,textFormat,horizontalAlignment"),
        opmaak(4, 5, 0, len(TELLERS), {"backgroundColor": _rgb(LICHT), "textFormat": {"fontSize": 20, "bold": True,
                                       "foregroundColor": _rgb("#784DFF")}, "horizontalAlignment": "CENTER",
                                       "numberFormat": {"type": "NUMBER", "pattern": "0"}},
               "backgroundColor,textFormat,horizontalAlignment,numberFormat"),
    ]
    for j, b in enumerate(BREEDTES):
        req.append({"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": j, "endIndex": j + 1},
                    "properties": {"pixelSize": b}, "fields": "pixelSize"}})
    breed = len(BREEDTES)
    for titel, rij, n, kolommen in secties:
        r0 = rij - 1  # 0-based rij van de sectietitel
        req += [
            opmaak(r0, r0 + 1, 0, 1, {"textFormat": {"fontSize": 13, "bold": True, "foregroundColor": _rgb(DONKER)}}, "textFormat"),
            opmaak(r0, r0 + 1, 1, breed, {"textFormat": {"italic": True, "foregroundColor": _rgb("#4B4753")}}, "textFormat"),
            opmaak(r0 + 1, r0 + 2, 0, breed, {"backgroundColor": _rgb(DONKER), "textFormat": wit, "wrapStrategy": "WRAP",
                                              "verticalAlignment": "BOTTOM"}, "backgroundColor,textFormat,wrapStrategy,verticalAlignment"),
            opmaak(r0 + 2, r0 + 2 + n, 0, breed, {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}, "wrapStrategy,verticalAlignment"),
        ]
        pct = [j for j, kn in enumerate(kolommen) if kn.startswith("Groei") or kn.startswith("Effect")]
        for j in pct:
            req.append(opmaak(r0 + 2, r0 + 2 + n, j, j + 1, {"numberFormat": {"type": "NUMBER", "pattern": PCT}}, "numberFormat"))
            for type_, bg, fg in (("NUMBER_LESS", "#F4CCCC", "#990000"), ("NUMBER_GREATER", "#D9EAD3", "#274E13")):
                req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, r0 + 2, r0 + 2 + n, j, j + 1)], "booleanRule": {
                    "condition": {"type": type_, "values": [{"userEnteredValue": "0"}]},
                    "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg)}}}}}})
        if "Actiedatum" in kolommen:
            j = kolommen.index("Actiedatum")
            req.append(opmaak(r0 + 2, r0 + 2 + n, j, j + 1, {"numberFormat": {"type": "DATE", "pattern": "dd-mm-yyyy"}}, "numberFormat"))
        for tekst, (bg, fg) in SIGNAAL_KLEUR.items():
            req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, r0 + 2, r0 + 2 + n, 0, 1)], "booleanRule": {
                "condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": tekst}]},
                "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg), "bold": True}}}}}})
    # grafiek: zichtbaarheid (links) en kliks (rechts) per maand, bron in kolom I:K
    t0 = TREND_KOL - 1
    req += [
        opmaak(TREND_RIJ - 1, TREND_RIJ, 0, 1, {"textFormat": {"italic": True, "foregroundColor": _rgb("#4B4753")},
                                                 "wrapStrategy": "OVERFLOW_CELL"}, "textFormat,wrapStrategy"),
        opmaak(0, 1, t0, t0 + 3, {"backgroundColor": _rgb(DONKER), "textFormat": wit}, "backgroundColor,textFormat"),
        opmaak(1, TREND_MAANDEN + 1, t0 + 1, t0 + 3, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0"}}, "numberFormat"),
    ]
    req += [{"deleteEmbeddedObject": {"objectId": c}} for c in oud["grafieken"]]
    spec = grafiek_spec(sid)
    req.append({"addChart": {"chart": {"spec": spec, "position": {"overlayPosition": {
        "anchorCell": {"sheetId": sid, "rowIndex": TREND_RIJ, "columnIndex": 0}, "widthPixels": 1100, "heightPixels": 340}}}}})
    antwoord = ws.g.sheets_batch_update(ws.id, req)
    # vastleggen: soms past Google de grafiek bij het aanmaken nog aan
    for r in (antwoord or {}).get("replies", []):
        if "addChart" in r:
            ws.g.sheets_batch_update(ws.id, [{"updateChartSpec": {"chartId": r["addChart"]["chart"]["chartId"], "spec": spec}}])
    ws.zet_layout(doel, VERSIE)


def grafiek_spec(sid: int) -> dict:
    """Altijd dezelfde grafiek: twee lijnen, vertoningen links en kliks rechts, Follo-kleuren."""
    t0 = TREND_KOL - 1

    def bron(c):
        return {"sourceRange": {"sources": [_bereik(sid, 0, TREND_MAANDEN + 1, c, c + 1)]}}

    return {"title": "Zichtbaarheid en kliks, laatste 24 maanden", "fontName": "Inter", "hiddenDimensionStrategy": "SHOW_ALL",
            "basicChart": {"chartType": "COMBO", "legendPosition": "BOTTOM_LEGEND", "headerCount": 1,
                           "axis": [{"position": "BOTTOM_AXIS"}, {"position": "LEFT_AXIS", "title": "Vertoningen"},
                                    {"position": "RIGHT_AXIS", "title": "Kliks"}],
                           "domains": [{"domain": bron(t0)}],
                           "series": [{"series": bron(t0 + 1), "type": "LINE", "targetAxis": "LEFT_AXIS",
                                       "color": _rgb("#784DFF"), "lineStyle": {"width": 3}},
                                      {"series": bron(t0 + 2), "type": "LINE", "targetAxis": "RIGHT_AXIS",
                                       "color": _rgb("#E8590C"), "lineStyle": {"width": 3}}]}}


def schrijf_trend(ws, tab: str, reeks: list[tuple[str, int, int]]) -> None:
    """Maandtotalen bijwerken. Oudere maanden die Search Console niet meer geeft, blijven staan."""
    doel = naam(tab)
    if not ws.heeft(doel):
        return
    t, e = kolom(TREND_KOL), kolom(TREND_KOL + 2)
    bestaand = ws.g.sheets_get(ws.id, f"'{doel}'!{t}2:{e}{TREND_MAANDEN + 40}")

    def getal(x) -> int:
        cijfers = "".join(c for c in str(x) if c.isdigit())
        return int(cijfers) if cijfers else 0

    maanden = {r[0]: (getal(r[1]) if len(r) > 1 else 0, getal(r[2]) if len(r) > 2 else 0)
               for r in bestaand if r and len(str(r[0])) == 7}
    for m, v, k in reeks:
        maanden[m] = (v, k)
    rijen = [[m, v, k] for m, (v, k) in sorted(maanden.items())][-TREND_MAANDEN:]
    ws.g.sheets_clear(ws.id, f"'{doel}'!{t}2:{e}{TREND_MAANDEN + 40}")
    if rijen:
        ws.g.sheets_put(ws.id, f"'{doel}'!{t}2:{e}{len(rijen) + 1}", rijen)


def lees_keuzes(ws, tab: str) -> tuple[str, str]:
    """De vergelijking en het cluster die de consultant bovenaan het actietabblad koos."""
    doel = naam(tab)
    if not ws.heeft(doel):
        return "", ""
    r = (ws.g.sheets_get(ws.id, f"'{doel}'!{KEUZE_PERIODE}:{KEUZE_CLUSTER}") or [[]])[0]
    return (str(r[0]).strip() if r else ""), (str(r[1]).strip() if len(r) > 1 else "")


def zet_keuzes(ws, tab: str, periode: str, clusters: list[str], cluster: str = "") -> None:
    """Keuzelijsten bovenaan het actietabblad, elke run opnieuw (de clusterlijst groeit mee)."""
    doel = naam(tab)
    if not ws.heeft(doel):
        return
    sid = ws.tabs[doel]["sheetId"]
    cluster = cluster if cluster in clusters else ALLE_CLUSTERS
    ws.g.sheets_put(ws.id, f"'{doel}'!{KEUZE_PERIODE}:{KEUZE_CLUSTER}", [[periode, cluster]])

    def lijst(c: int, waarden: list[str], notitie: str) -> list[dict]:
        return [
            {"setDataValidation": {"range": _bereik(sid, 2, 3, c, c + 1), "rule": {
                "condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": w} for w in waarden]},
                "strict": True, "showCustomUi": True}}},
            {"repeatCell": {"range": _bereik(sid, 2, 3, c, c + 1), "cell": {"note": notitie, "userEnteredFormat": {
                "backgroundColor": _rgb("#EDE7FF"), "textFormat": {"bold": True, "foregroundColor": _rgb("#351C75")},
                "borders": {"bottom": {"style": "SOLID_MEDIUM", "color": _rgb("#784DFF")}}}},
                "fields": "note,userEnteredFormat(backgroundColor,textFormat,borders)"}},
        ]

    req = lijst(1, list(PERIODES), "Waarmee vergelijk je? Na de volgende meting (elke nacht om 05:00) rekent de monitor "
                                   "Groei, Signaal en omzet opnieuw uit met deze vergelijking.")
    req += lijst(2, [ALLE_CLUSTERS] + clusters[:490], "Filter de tellers en lijsten op één cluster. Werkt direct. "
                                                    "Clusters komen uit de kolom Cluster in het hoofdtabblad.")
    req.append({"repeatCell": {"range": _bereik(sid, 2, 3, 0, 1), "cell": {"userEnteredFormat": {
        "textFormat": {"bold": True, "foregroundColor": _rgb(DONKER)}, "horizontalAlignment": "RIGHT", "verticalAlignment": "MIDDLE"}},
        "fields": "userEnteredFormat(textFormat,horizontalAlignment,verticalAlignment)"}})
    ws.g.sheets_batch_update(ws.id, req)


WAARSCHUWING = "A6"


def zet_waarschuwing(ws, tab: str, tekst: str) -> None:
    """Een opvallende regel onder de tellers als er iets mis is met de data (bijvoorbeeld tracking). Leeg = weg."""
    doel = naam(tab)
    if not ws.heeft(doel):
        return
    sid = ws.tabs[doel]["sheetId"]
    ws.g.sheets_put(ws.id, f"'{doel}'!{WAARSCHUWING}", [["⚠ " + tekst if tekst else ""]])
    fmt = ({"backgroundColor": _rgb("#FCE5CD"), "textFormat": {"bold": True, "foregroundColor": _rgb("#783F04")},
            "wrapStrategy": "OVERFLOW_CELL"} if tekst else {})
    ws.g.sheets_batch_update(ws.id, [{"repeatCell": {"range": _bereik(sid, 5, 6, 0, 7), "cell": {"userEnteredFormat": fmt},
                                       "fields": "userEnteredFormat(backgroundColor,textFormat,wrapStrategy)"}}])
