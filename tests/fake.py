"""Nagebootste Google: Drive-lijst, metadata, Sheets-raster, Search Console en GA4."""

import json
import re
from datetime import date


def _col(letters: str) -> int:
    n = 0
    for c in letters:
        n = n * 26 + ord(c) - 64
    return n


def parse(rng: str):
    tab, cells = rng.rsplit("!", 1)
    tab = tab.strip("'")
    m = re.match(r"([A-Z]*)(\d*)", cells.split(":")[0])
    return tab, int(m.group(2) or 1), _col(m.group(1)) if m.group(1) else 1


class FakeGoogle:
    def __init__(self, gsc_rows, sheets, ga_rows=None, metadata=None):
        self.gsc = gsc_rows
        self.sheets = sheets                # {sheet_id: {tab: [[...]]}}
        self.ga_rows = ga_rows or []        # (datum, landingspagina, sessies, omzet)
        self.meta = metadata or {}          # {sheet_id: [{"metadataKey", "metadataValue"}]}
        self.calls = []

    def gedeelde_sheets(self):
        return [{"id": s, "name": s} for s in self.sheets]

    def metadata(self, sid, sleutel):
        return [m for m in self.meta.get(sid, []) if m["metadataKey"] == sleutel]

    def search_analytics(self, site, body):
        self.calls.append(body)
        f = body.get("dimensionFilterGroups")
        rx = re.compile(f[0]["filters"][0]["expression"] if f else "")
        s, e = date.fromisoformat(body["startDate"]), date.fromisoformat(body["endDate"])
        agg = {}
        for d, q, p, imp, cl, pos in self.gsc:
            if not (s <= d <= e) or not rx.search(q):
                continue
            k = {"query": (q,), "page": (p,)}.get(body["dimensions"][0], (q, p)) if len(body["dimensions"]) == 1 else (q, p)
            a = agg.setdefault(k, [0, 0, 0.0])
            a[0] += imp; a[1] += cl; a[2] += pos * imp
        rows = [{"keys": list(k), "impressions": a[0], "clicks": a[1], "position": a[2] / a[0]} for k, a in agg.items()]
        return rows[body["startRow"]: body["startRow"] + body["rowLimit"]]

    ga_items = []   # (datum, landingspagina, product, omzet)
    ga_views = []   # (datum, pagina, product, bekeken)

    def ga4_report(self, pid, body):
        r = body["dateRanges"][0]
        s, e = date.fromisoformat(r["startDate"]), date.fromisoformat(r["endDate"])
        dims = [d["name"] for d in body["dimensions"]]
        if "itemName" in dims:
            bron = self.ga_items if dims[0] == "landingPage" else self.ga_views
            agg = {}
            for d, p, item, v in bron:
                if s <= d <= e:
                    agg[(p, item)] = agg.get((p, item), 0) + v
            return {"rows": [{"dimensionValues": [{"value": p}, {"value": i}], "metricValues": [{"value": str(v)}]}
                             for (p, i), v in agg.items()]}
        agg = {}
        for d, lp, ses, omz in self.ga_rows:
            if s <= d <= e:
                a = agg.setdefault(lp, [0, 0.0]); a[0] += ses; a[1] += omz
        return {"rows": [{"dimensionValues": [{"value": lp}], "metricValues": [{"value": str(a[0])}, {"value": str(a[1])}]}
                         for lp, a in agg.items()]}

    def sheets_opmaak(self, sid):
        return {"sheets": [{"properties": {"title": t}, "conditionalFormats": [], "columnGroups": []} for t in self.sheets[sid]]}

    def sheets_formules(self, sid, data):
        self.formules = getattr(self, "formules", {})
        for rng, values in data:
            self.formules[rng] = values[0][0]
            self._zet(sid, *parse(rng), values)

    def sheets_meta(self, sid):
        tabs = self.sheets[sid]
        return {"properties": {"locale": "nl_NL"}, "sheets": [{"properties": {"title": t, "sheetId": i, "gridProperties": {"rowCount": 20000, "columnCount": 60}}}
                           for i, t in enumerate(tabs)]}

    def sheets_get(self, sid, rng):
        tab, r0, c0 = parse(rng)
        grid = self.sheets[sid][tab]
        uit = [list(map(str, row[c0 - 1:])) for row in grid[r0 - 1:]]
        if re.search(r"!\d+:\d+$", rng):  # één rij
            uit = uit[:1]
        return uit

    def _zet(self, sid, tab, r0, c0, values):
        grid = self.sheets[sid][tab]
        for i, row in enumerate(values):
            while len(grid) < r0 + i:
                grid.append([])
            g = grid[r0 + i - 1]
            for j, v in enumerate(row):
                while len(g) < c0 + j:
                    g.append("")
                g[c0 + j - 1] = v

    def sheets_put(self, sid, rng, values):
        self._zet(sid, *parse(rng), values)

    def sheets_put_many(self, sid, data):
        for rng, values in data:
            self._zet(sid, *parse(rng), values)

    def sheets_clear(self, sid, rng):
        tab, r0, _ = parse(rng)
        del self.sheets[sid][tab][r0 - 1:]

    def sheets_batch_update(self, sid, reqs):
        for r in reqs:
            if "addSheet" in r:
                self.sheets[sid][r["addSheet"]["properties"]["title"]] = []
            elif "deleteDimension" in r:
                d = r["deleteDimension"]["range"]
                titel = list(self.sheets[sid])[d["sheetId"]]
                for rij in self.sheets[sid][titel]:
                    if len(rij) > d["startIndex"]:
                        del rij[d["startIndex"]:d["endIndex"]]
            elif "moveDimension" in r:
                m = r["moveDimension"]
                titel = list(self.sheets[sid])[m["source"]["sheetId"]]
                i, d = m["source"]["startIndex"], m["destinationIndex"]
                for rij in self.sheets[sid][titel]:
                    while len(rij) <= max(i, d):
                        rij.append("")
                    rij.insert(d, rij.pop(i))
            elif "deleteSheet" in r:
                titel = list(self.sheets[sid])[r["deleteSheet"]["sheetId"]]
                del self.sheets[sid][titel]
            elif "deleteDeveloperMetadata" in r:
                k = r["deleteDeveloperMetadata"]["dataFilter"]["developerMetadataLookup"]["metadataKey"]
                self.meta[sid] = [m for m in self.meta.get(sid, []) if m["metadataKey"] != k]
            elif "createDeveloperMetadata" in r:
                self.meta.setdefault(sid, []).append(r["createDeveloperMetadata"]["developerMetadata"])
        return {}

    def status(self, sid, set_id):
        return json.loads(self.metadata(sid, f"vraagmonitor.status.{set_id}")[0]["metadataValue"])
