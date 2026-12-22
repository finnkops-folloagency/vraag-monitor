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


def _organisch(extra: dict | None = None) -> dict:
    f = {"filter": {"fieldName": "sessionDefaultChannelGroup", "stringFilter": {"value": "Organic Search"}}}
    return {"andGroup": {"expressions": [f, extra]}} if extra else f


def producten_per_landingspagina(google, property_id: str, start: date, eind: date) -> dict[str, dict[str, float]]:
    """Welke producten kopen organische bezoekers, per landingspagina: {pad: {product: omzet}}.
    De omzet hoort bij de pagina waar de sessie begon, ook als de aankoop op een productpagina was."""
    body = {"dateRanges": [{"startDate": str(start), "endDate": str(eind)}],
            "dimensions": [{"name": "landingPage"}, {"name": "itemName"}], "metrics": [{"name": "itemRevenue"}],
            "dimensionFilter": _organisch(), "limit": 100000}
    out: dict[str, dict[str, float]] = {}
    for r in google.ga4_report(property_id, body).get("rows", []):
        p, item = pad(r["dimensionValues"][0]["value"]), r["dimensionValues"][1]["value"]
        v = float(r["metricValues"][0]["value"] or 0)
        if v > 0 and item and item != "(not set)":
            d = out.setdefault(p, {})
            d[item] = d.get(item, 0.0) + v
    return out


def productpagina_per_product(google, property_id: str, start: date, eind: date) -> dict[str, str]:
    """De pagina waarop elk product het vaakst bekeken wordt (de PDP): {product: pad}."""
    body = {"dateRanges": [{"startDate": str(start), "endDate": str(eind)}],
            "dimensions": [{"name": "pagePath"}, {"name": "itemName"}], "metrics": [{"name": "itemsViewed"}],
            "limit": 100000}
    beste: dict[str, tuple[int, str]] = {}
    for r in google.ga4_report(property_id, body).get("rows", []):
        p, item = pad(r["dimensionValues"][0]["value"]), r["dimensionValues"][1]["value"]
        n = int(float(r["metricValues"][0]["value"] or 0))
        if item and item != "(not set)" and n > beste.get(item, (0, ""))[0]:
            beste[item] = (n, p)
    return {k: v[1] for k, v in beste.items()}


def is_checkout(p: str) -> bool:
    return any(w in p.lower() for w in ("checkout", "/cart", "winkelwagen", "thank-you", "bedankt", "(not set)"))
