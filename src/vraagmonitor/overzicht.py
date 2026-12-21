"""Het tabblad '<tab> acties': één blik op wat nu aandacht vraagt.

Alles is formule op het hoofdtabblad, dus het volgt direct wat de consultant invult: zet je
een Actiedatum, dan schuift de vraag van 'Actie nodig' naar 'In uitvoering'. De monitor
zet het tabblad alleen neer (en opnieuw bij een nieuwe indeling).
"""

from __future__ import annotations

from vraagmonitor.sheet import kolom
from vraagmonitor.tabel import PCT, SIGNAAL_KLEUR, _bereik, _rgb

VERSIE = "5"
PUNTKOMMA_TALEN = {"nl", "de", "fr", "es", "it", "pt", "da", "sv", "nb", "no", "fi", "pl", "cs", "ru", "tr", "id", "ro", "hu"}
ACTIE = "^(Daler|Kannibalisatie|Doelpagina rankt niet)$"

# Een lege Actiedatum is in Sheets soms een lege tekst, en tekst is groter dan elk getal:
# daarom expliciet op "" testen.
GEEN_RECENTE_ACTIE = '((({AD}="")+({AD}<TODAY()-90))>0)'

# (titel, uitleg, filter, aantal rijen, kolommen uit het hoofdtabblad)
SECTIES = [
    ("Actie nodig", "Dalende vragen, kannibalisatie en vragen waarop de verkeerde pagina rankt. Grootste impact bovenaan.",
     'REGEXMATCH({S};"{ACTIE}")*({ST}<>"Gepauzeerd")*{GR}', 20,
     ["Signaal", "Vraag", "Wat te doen", "Groei 12m", "Rankende URL's", "Doelpagina"]),
    ("Kansen", "Positie 4 tot 15 met genoeg vertoningen: met een kleine verbetering in de top 3.",
     '({S}="Kans")*({ST}<>"Gepauzeerd")*{GR}', 15,
     ["Signaal", "Vraag", "Wat te doen", "Groei 12m", "Rankende URL's", "Doelpagina"]),
    ("Gaat goed", "Stijgers en nieuwe zichtbaarheid: leer ervan.",
     'REGEXMATCH({S};"^(Stijger|Nieuw)$")', 10,
     ["Signaal", "Vraag", "Wat te doen", "Groei 12m", "Rankende URL's", "Doelpagina"]),
    ("In uitvoering", "Vragen met een actie in de laatste 90 dagen. Het effect verschijnt 90 dagen na de actiedatum.",
     '({AD}<>"")*({AD}>=TODAY()-90)', 15,
     ["Signaal", "Vraag", "Actie omschrijving", "Effect actie kliks", "Actie", "Actiedatum"]),
]
TELLERS = [
    ("Actie nodig", 'SUMPRODUCT(REGEXMATCH({S};"{ACTIE}")*({ST}<>"Gepauzeerd")*{GR})'),
    ("Kansen", 'SUMPRODUCT(({S}="Kans")*({ST}<>"Gepauzeerd")*{GR})'),
    ("Gaat goed", 'SUMPRODUCT(REGEXMATCH({S};"^(Stijger|Nieuw)$"))'),
    ("In uitvoering", 'COUNTIF({AD};">="&(TODAY()-90))'),
    ("Stabiel", 'COUNTIF({S};"Stabiel")'),
    ("Te weinig data", 'COUNTIF({S};"Weinig data")+COUNTIF({S};"Geen data")'),
]
BREEDTES = [150, 340, 420, 90, 330, 240]
DONKER, LICHT = "#1E0032", "#F2EEFF"


def naam(tab: str) -> str:
    return f"{tab} acties"


def _plan(tab: str, kop: list[str], sep: str):
    """Geeft (cellen met formules/teksten, opmaakposities)."""
    q = "'" + tab.replace("'", "''") + "'"

    def k(n: str) -> str:
        c = kolom(kop.index(n) + 1)
        return f"{q}!{c}2:{c}"

    vars_ = {"S": k("Signaal"), "ST": k("Status"), "AD": k("Actiedatum"), "ACTIE": ACTIE}
    vars_["GR"] = GEEN_RECENTE_ACTIE.format(**vars_)

    def f(s: str) -> str:
        s = s.format(**vars_)
        return s.replace(";", sep)

    cellen = {
        "A1": "Wat vraagt nu aandacht",
        "A2": f('="Vragen in " & COUNTA({S}) & " · laatste meting " & TEXT(MAX(' + k("Bijgewerkt op") + ');"dd-mm-yyyy") & '
                '" · Zet een Actiedatum in het tabblad ' + tab + ' zodra je iets aanpast: de vraag schuift dan naar In uitvoering."'),
    }
    for i, (titel, formule) in enumerate(TELLERS):
        c = kolom(i + 1)
        cellen[f"{c}4"] = titel
        cellen[f"{c}5"] = "=" + f(formule)
    rij, secties = 7, []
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


def bouw(ws, tab: str, kop: list[str]) -> None:
    """Zet het actietabblad neer als het ontbreekt of verouderd is."""
    doel = naam(tab)
    if ws.heeft(doel) and ws.layout(doel) == VERSIE:
        return
    sep = ";" if ws.locale.split("_")[0] in PUNTKOMMA_TALEN else ","
    cellen, secties = _plan(tab, kop, sep)
    if not ws.heeft(doel):
        index = ws.tabs[tab].get("index", 0)
        ws.g.sheets_batch_update(ws.id, [{"addSheet": {"properties": {"title": doel, "index": index,
                                 "gridProperties": {"rowCount": 120, "columnCount": 8, "frozenRowCount": 5}}}}])
        ws._laad_meta()
    if not ws.heeft(doel):  # droog draaien
        return
    sid = ws.tabs[doel]["sheetId"]
    ws.g.sheets_clear(ws.id, f"'{doel}'!A1:H120")
    ws.g.sheets_formules(ws.id, [(f"'{doel}'!{a1}", [[w]]) for a1, w in cellen.items()])

    def opmaak(r1, r2, c1, c2, fmt, velden):
        return {"repeatCell": {"range": _bereik(sid, r1, r2, c1, c2), "cell": {"userEnteredFormat": fmt},
                               "fields": "userEnteredFormat(" + velden + ")"}}

    wit = {"foregroundColor": _rgb("#FFFFFF"), "bold": True}
    oud = ws.opmaak_info(doel)
    req = [{"deleteConditionalFormatRule": {"sheetId": sid, "index": 0}} for _ in range(oud["regels"])]
    req += [
        {"updateSheetProperties": {"properties": {"sheetId": sid, "tabColorStyle": {"rgbColor": _rgb("#784DFF")},
                                                  "gridProperties": {"frozenRowCount": 5, "hideGridlines": True}},
                                   "fields": "tabColorStyle,gridProperties.frozenRowCount,gridProperties.hideGridlines"}},
        opmaak(0, 1, 0, 6, {"textFormat": {"fontSize": 18, "bold": True, "foregroundColor": _rgb(DONKER)}}, "textFormat"),
        opmaak(1, 2, 0, 6, {"textFormat": {"foregroundColor": _rgb("#4B4753")}, "wrapStrategy": "OVERFLOW_CELL"}, "textFormat,wrapStrategy"),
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
    for titel, rij, n, kolommen in secties:
        r0 = rij - 1  # 0-based rij van de sectietitel
        req += [
            opmaak(r0, r0 + 1, 0, 1, {"textFormat": {"fontSize": 13, "bold": True, "foregroundColor": _rgb(DONKER)}}, "textFormat"),
            opmaak(r0, r0 + 1, 1, 6, {"textFormat": {"italic": True, "foregroundColor": _rgb("#4B4753")}}, "textFormat"),
            opmaak(r0 + 1, r0 + 2, 0, 6, {"backgroundColor": _rgb(DONKER), "textFormat": wit}, "backgroundColor,textFormat"),
            opmaak(r0 + 2, r0 + 2 + n, 0, 6, {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}, "wrapStrategy,verticalAlignment"),
            opmaak(r0 + 2, r0 + 2 + n, 3, 4, {"numberFormat": {"type": "NUMBER", "pattern": PCT}}, "numberFormat"),
        ]
        if kolommen[-1] == "Actiedatum":
            req.append(opmaak(r0 + 2, r0 + 2 + n, 5, 6, {"numberFormat": {"type": "DATE", "pattern": "dd-mm-yyyy"}}, "numberFormat"))
        for tekst, (bg, fg) in SIGNAAL_KLEUR.items():
            req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, r0 + 2, r0 + 2 + n, 0, 1)], "booleanRule": {
                "condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": tekst}]},
                "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg), "bold": True}}}}}})
        for type_, bg, fg in (("NUMBER_LESS", "#F4CCCC", "#990000"), ("NUMBER_GREATER", "#D9EAD3", "#274E13")):
            req.append({"addConditionalFormatRule": {"rule": {"ranges": [_bereik(sid, r0 + 2, r0 + 2 + n, 3, 4)], "booleanRule": {
                "condition": {"type": type_, "values": [{"userEnteredValue": "0"}]},
                "format": {"backgroundColor": _rgb(bg), "textFormat": {"foregroundColor": _rgb(fg)}}}}}})
    ws.g.sheets_batch_update(ws.id, req)
    ws.zet_layout(doel, VERSIE)
