"""Eén signaal per vraag, met een toelichting in cijfers. Volgorde = prioriteit."""

from __future__ import annotations

from vraagmonitor.config import SetConfig
from vraagmonitor.gsc import Meting


def delta(nu: float, toen: float):
    return round(nu / toen - 1, 3) if toen else ""


def _fmt(x) -> str:
    return f"{x:.1f}".replace(".", ",") if isinstance(x, float) else str(x)


def bepaal(cfg: SetConfig, m: dict[str, Meting | None], doelpagina: str, aandelen: list[tuple[str, float]]) -> tuple[str, str]:
    nu, j = m.get("nu"), m.get("12m")
    vn, vj = (nu.vertoningen if nu else 0), (j.vertoningen if j else 0)
    alle = [x.vertoningen if x else 0 for x in m.values()]
    if not any(alle):
        return "Geen data", "Geen vertoningen in Search Console, nu en 3, 6 en 12 maanden geleden."
    if max(alle) < cfg.min_vertoningen:
        return "Weinig data", f"Hoogstens {max(alle)} vertoningen per 28 dagen: te weinig om iets over te zeggen."
    if len(aandelen) >= 2 and aandelen[1][1] >= cfg.kannibalisatie and vn >= cfg.min_vertoningen:
        return "Kannibalisatie", f"{aandelen[0][0]} {round(aandelen[0][1] * 100)}% en {aandelen[1][0]} {round(aandelen[1][1] * 100)}% van de vertoningen."
    top = aandelen[0][0] if aandelen else ""
    if doelpagina and top and top != doelpagina and vn >= cfg.min_vertoningen:
        return "Doelpagina rankt niet", f"{top} rankt in plaats van {doelpagina}."
    # kliks als er genoeg zijn, anders vertoningen
    kn, kj = (nu.kliks if nu else 0), (j.kliks if j else 0)
    metriek, a, b = ("kliks", kn, kj) if max(kn, kj) >= 10 else ("vertoningen", vn, vj)
    pn, pj = (nu.positie if nu else None), (j.positie if j else None)
    dp = round(pj - pn, 1) if pn and pj else 0
    pos = f"; positie {_fmt(pj)} → {_fmt(pn)}" if pn and pj else ""
    if vj == 0 and vn > 0:
        return "Nieuw", f"Nu {vn} vertoningen, 12 maanden geleden niet zichtbaar" + (f"; positie {_fmt(pn)}" if pn else "") + "."
    d = delta(a, b)
    if b >= cfg.min_vertoningen and ((d != "" and d <= cfg.daling) or dp <= -cfg.positie_verschil):
        return "Daler", f"{metriek.capitalize()} {round(d * 100) if d != '' else 0}% t.o.v. 12 maanden ({b} → {a}){pos}."
    if a >= cfg.min_vertoningen and ((d != "" and d >= cfg.stijging) or dp >= cfg.positie_verschil):
        return "Stijger", f"{metriek.capitalize()} +{round(d * 100) if d != '' else 0}% t.o.v. 12 maanden ({b} → {a}){pos}."
    if pn and cfg.kans_van <= pn <= cfg.kans_tot and vn >= cfg.min_vertoningen:
        return "Kans", f"Positie {_fmt(pn)} met {vn} vertoningen: dicht bij de top 3."
    return "Stabiel", f"{vn} vertoningen" + (f", positie {_fmt(pn)}" if pn else "") + "."
