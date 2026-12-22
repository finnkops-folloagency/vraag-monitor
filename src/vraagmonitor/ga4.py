"""GA4: organische sessies en aankoopomzet per landingspagina (pad)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from vraagmonitor.gsc import pad


@dataclass
class Landing:
    sessies: int = 0
    omzet: float = 0.0
    transacties: float = 0.0


def per_landingspagina(google, property_id: str, start: date, eind: date) -> dict[str, Landing]:
    body = {
        "dateRanges": [{"startDate": str(start), "endDate": str(eind)}],
        "dimensions": [{"name": "landingPage"}],
        "metrics": [{"name": "sessions"}, {"name": "purchaseRevenue"}, {"name": "transactions"}],
        "dimensionFilter": {"filter": {"fieldName": "sessionDefaultChannelGroup",
                                       "stringFilter": {"value": "Organic Search"}}},
        "limit": 100000,
    }
    out: dict[str, Landing] = {}
    for r in google.ga4_report(property_id, body).get("rows", []):
        p = pad(r["dimensionValues"][0]["value"])
        m = out.setdefault(p, Landing())
        m.sessies += int(float(r["metricValues"][0]["value"] or 0))
        m.omzet += float(r["metricValues"][1]["value"] or 0)
        if len(r["metricValues"]) > 2:
            m.transacties += float(r["metricValues"][2]["value"] or 0)
    return out
