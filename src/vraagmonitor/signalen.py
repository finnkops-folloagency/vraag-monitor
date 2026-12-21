"""Eén signaal per vraag, met een toelichting in cijfers. Volgorde = prioriteit."""

from __future__ import annotations

from vraagmonitor.config import SetConfig
from vraagmonitor.gsc import Meting


def delta(nu: float, toen: float):
    return round(nu / toen - 1, 3) if toen else ""


def _fmt(x) -> str:
    return f"{x:.1f}".replace(".", ",") if isinstance(x, float) else str(x)


def bepaal(cfg: SetConfig, m: dict[str, Meting | None], doelpagina: str, aandelen: list[tuple[str, float]],
           label: str = "12 maanden", basis: int | None = None) -> tuple[str, str]:
    """m bevat "periode" en "vergelijk" (de gekozen vergelijking) en de vaste 28-dagenvensters.
    basis: minimum aantal vertoningen in de vergelijkperiode voor Daler/Stijger. Onder die grens
    zegt een procentuele daling niets (22 → 4 vertoningen is ruis)."""
    nu, j = m.get("periode", m.get("nu")), m.get("vergelijk", m.get("12m"))
    basis = cfg.min_basis if basis is None else basis
    vn, vj = (nu.vertoningen if nu else 0), (j.vertoningen if j else 0)
    alle = [x.vertoningen if x else 0 for x in m.values()]
    if not any(alle):
        return "Geen data", "Geen vertoningen in Search Console, nu en in de vergelijkperiodes."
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
    if vj == 0 and vn >= cfg.min_vertoningen:
        return "Nieuw", f"Nu {vn} vertoningen, in {label} niet zichtbaar" + (f"; positie {_fmt(pn)}" if pn else "") + "."
    d = delta(a, b)
    if vj >= basis and ((d != "" and d <= cfg.daling) or dp <= -cfg.positie_verschil):
        return "Daler", f"{metriek.capitalize()} {round(d * 100) if d != '' else 0}% t.o.v. {label} ({b} → {a}){pos}."
    if max(vn, vj) >= basis and ((d != "" and d >= cfg.stijging) or dp >= cfg.positie_verschil):
        return "Stijger", f"{metriek.capitalize()} +{round(d * 100) if d != '' else 0}% t.o.v. {label} ({b} → {a}){pos}."
    if pn and cfg.kans_van <= pn <= cfg.kans_tot and vn >= cfg.min_vertoningen:
        return "Kans", f"Positie {_fmt(pn)} met {vn} vertoningen: dicht bij de top 3."
    return "Stabiel", f"{vn} vertoningen" + (f", positie {_fmt(pn)}" if pn else "") + "."


ACTIE_NODIG = ("Daler", "Kannibalisatie", "Doelpagina rankt niet")
GAAT_GOED = ("Stijger", "Nieuw")


def wat_te_doen(signaal: str, uitleg: str, top: str, doel: str, positie, zoekvolume, ooit_vertoningen: bool = True,
                content: list[str] | None = None) -> str:
    """Wat de consultant nu doet, met de reden erachter en (waar gemeten) de concrete
    herschrijfpunten uit de content-check van de pagina. Alleen voor vragen die ooit
    vertoningen hadden: zonder vertoningen is er niets om op te bouwen."""
    if not ooit_vertoningen:
        return ""
    basis = _stap(signaal, uitleg, top, doel, positie)
    if content and signaal in ("Daler", "Kans", "Doelpagina rankt niet", "Kannibalisatie", "Stabiel"):
        return (basis + "\n" if basis else "Op de pagina:\n") + "\n".join(f"• {c}" for c in content)
    algemeen = {"Daler": " Ververs het antwoord en kijk wie nu boven je staat.",
                "Kans": " Zet het antwoord bovenaan, voeg een FAQ toe en link er intern naartoe."}
    return basis + algemeen.get(signaal, "") if basis else ""


def _stap(signaal: str, uitleg: str, top: str, doel: str, positie) -> str:
    pos = f"positie {_fmt(positie)}" if isinstance(positie, float) else ""
    if signaal == "Daler":
        waar = f" op {top}" if top else ""
        return f"Herstellen{waar}: {uitleg}"
    if signaal == "Kannibalisatie":
        return f"Kies één pagina voor deze vraag; laat de andere ernaar linken of voeg samen. {uitleg}"
    if signaal == "Doelpagina rankt niet":
        return f"Google kiest {top}. Versterk de doelpagina (antwoord en interne links) of maak {top} de doelpagina."
    if signaal == "Kans":
        return f"Bijna top 3 ({pos}) met {top or 'de pagina'}."
    if signaal == "Stijger":
        return f"Gaat goed: noteer wat werkte en pas het toe op vergelijkbare vragen. {uitleg}"
    if signaal == "Nieuw":
        return f"Nieuw zichtbaar{' via ' + top if top else ''}. Check of dit de juiste pagina is en vul de Doelpagina in."
    return ""
