"""De werksheet van een set: lezen van vragen en acties, schrijven van data en historie."""

from __future__ import annotations

from datetime import date


def kolom(n: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def datum_serieel(d: date) -> int:
    """Sheets-datum als getal, zodat datumformaat en MAX() werken (RAW schrijven)."""
    return (d - date(1899, 12, 30)).days


class Werksheet:
    def __init__(self, google, sheet_id: str):
        self.g, self.id = google, sheet_id
        self._laad_meta()

    def _laad_meta(self) -> None:
        meta = self.g.sheets_meta(self.id)
        self.locale = meta.get("properties", {}).get("locale", "nl_NL")
        self.tabs = {s["properties"]["title"]: s["properties"] for s in meta.get("sheets", [])}
        self.filters = {s["properties"]["title"]: s.get("basicFilter") for s in meta.get("sheets", [])}

    def opmaak_info(self, tab: str) -> dict:
        """Aantal voorwaardelijke opmaakregels en kolomgroepen op een tabblad."""
        meta = self.g.sheets_opmaak(self.id)
        for s in meta.get("sheets", []):
            if s["properties"]["title"] == tab:
                return {"regels": len(s.get("conditionalFormats", [])), "groepen": s.get("columnGroups", []),
                        "grafieken": [c["chartId"] for c in s.get("charts", [])]}
        return {"regels": 0, "groepen": [], "grafieken": []}

    def layout(self, tab: str) -> str:
        sid = self.tabs.get(tab, {}).get("sheetId")
        for m in self.g.metadata(self.id, f"vraagmonitor.layout.{sid}"):
            return str(m.get("metadataValue", ""))
        return ""

    def monitor_kolommen(self, tab: str) -> list[str]:
        """De grijze kolommen die de monitor bij de vorige indeling vulde."""
        import json
        sid = self.tabs.get(tab, {}).get("sheetId")
        for m in self.g.metadata(self.id, f"vraagmonitor.kolommen.{sid}"):
            try:
                return list(json.loads(m.get("metadataValue", "[]")))
            except ValueError:
                return []
        return []

    def zet_layout(self, tab: str, versie: str, kolommen: list[str] | None = None) -> None:
        import json
        sleutel = f"vraagmonitor.layout.{self.tabs[tab]['sheetId']}"
        if kolommen is not None:
            k2 = f"vraagmonitor.kolommen.{self.tabs[tab]['sheetId']}"
            self.g.sheets_batch_update(self.id, [
                {"deleteDeveloperMetadata": {"dataFilter": {"developerMetadataLookup": {"metadataKey": k2}}}},
                {"createDeveloperMetadata": {"developerMetadata": {"metadataKey": k2, "metadataValue": json.dumps(kolommen, ensure_ascii=False),
                                                                   "location": {"spreadsheet": True}, "visibility": "DOCUMENT"}}}])
        self.g.sheets_batch_update(self.id, [
            {"deleteDeveloperMetadata": {"dataFilter": {"developerMetadataLookup": {"metadataKey": sleutel}}}},
            {"createDeveloperMetadata": {"developerMetadata": {"metadataKey": sleutel, "metadataValue": versie,
                                                               "location": {"spreadsheet": True}, "visibility": "DOCUMENT"}}}])

    def heeft(self, tab: str) -> bool:
        return tab in self.tabs

    def lees(self, tab: str, breedte: int = 40) -> list[dict]:
        waarden = self.g.sheets_get(self.id, f"'{tab}'!A1:{kolom(breedte)}")
        if not waarden:
            return []
        kop, *rijen = waarden
        out = []
        for i, r in enumerate(rijen, start=2):
            if any(c.strip() for c in r):
                d = {h: (r[j] if j < len(r) else "") for j, h in enumerate(kop)}
                d["_rij"] = i
                out.append(d)
        return out

    def zorg_voor_tab(self, tab: str) -> None:
        if not self.heeft(tab):
            self.g.sheets_batch_update(self.id, [{"addSheet": {"properties": {
                "title": tab, "gridProperties": {"frozenRowCount": 1}}}}])
            self._laad_meta()

    def zorg_voor_ruimte(self, tab: str, rijen: int, kolommen: int) -> None:
        props = self.tabs[tab]
        grid = props.get("gridProperties", {})
        nodig_r, nodig_k = rijen + 1, kolommen
        if grid.get("rowCount", 0) >= nodig_r and grid.get("columnCount", 0) >= nodig_k:
            return
        self.g.sheets_batch_update(self.id, [{"updateSheetProperties": {
            "properties": {"sheetId": props["sheetId"], "gridProperties": {
                "rowCount": max(grid.get("rowCount", 0), nodig_r + 500),
                "columnCount": max(grid.get("columnCount", 0), nodig_k)}},
            "fields": "gridProperties.rowCount,gridProperties.columnCount"}}])
        self._laad_meta()

    def schrijf_blok(self, tab: str, kop: list[str], rijen: list[list]) -> None:
        """Vervangt de inhoud van het tabblad door kop + rijen. Opmaak blijft staan."""
        self.zorg_voor_tab(tab)
        self.zorg_voor_ruimte(tab, len(rijen), len(kop))
        laatste = kolom(len(kop))
        self.g.sheets_clear(self.id, f"'{tab}'!A2:{laatste}")
        self.g.sheets_put(self.id, f"'{tab}'!A1:{laatste}{len(rijen) + 1}", [kop] + rijen)

    def schrijf_cellen(self, cellen: list[tuple[str, object]]) -> None:
        if cellen:
            self.g.sheets_put_many(self.id, [(a1, [[w]]) for a1, w in cellen])


def kop_index(kop: list[str], begin: str) -> int | None:
    """Kolomnummer (1-based) van de eerste kop die met `begin` begint, hoofdletterongevoelig."""
    for i, h in enumerate(kop, start=1):
        if h.strip().lower().startswith(begin.lower()):
            return i
    return None
