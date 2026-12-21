"""Content-check: de pagina zelf bekijken en precies zeggen wat er herschreven moet worden.

Per vraag die actie of een kans heeft, haalt de monitor de doelpagina (of anders de pagina die
nu rankt) op en controleert met vaste regels:
- staat de vraag als kop op de pagina, en hoe hoog;
- staat er direct onder die kop een los te citeren antwoord van 40 tot 60 woorden dat met de
  kernwoorden begint (dat is wat Google in PAA en AI-overviews overneemt);
- komen alle kernwoorden van de vraag op de pagina voor;
- noindex, een canonical naar een andere pagina, de datum van de laatste wijziging en FAQ-schema.

Geen AI en geen kosten: alleen de HTML van de pagina, met regels. Wat er uitkomt zijn concrete
zinnen met de kop, de woorden en de aantallen erin.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser

from vraagmonitor.matcher import FUNCTIEWOORDEN, kern, stam, tokens

OVERSLAAN = {"script", "style", "noscript", "nav", "footer", "aside", "svg", "template"}
BLOK = {"p", "li", "dd", "td", "blockquote"}
KOP = {"h1", "h2", "h3", "h4", "h5", "h6"}
USER_AGENT = "Mozilla/5.0 (compatible; FolloVraagMonitor/1.0; +https://folloagency.com)"
ANTWOORD_MIN, ANTWOORD_MAX = 40, 60
MAX_PUNTEN = 4


@dataclass
class Pagina:
    url: str
    status: int = 0
    title: str = ""
    blokken: list[tuple[str, int, str]] = field(default_factory=list)  # (soort, niveau, tekst)
    tekst: str = ""
    noindex: bool = False
    canonical: str = ""
    gewijzigd: date | None = None
    faq_schema: bool = False

    @property
    def koppen(self) -> list[tuple[int, int, str]]:
        """(index in blokken, niveau, tekst)"""
        return [(i, n, t) for i, (s, n, t) in enumerate(self.blokken) if s == "h"]


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.p = Pagina("")
        self.diep = 0          # binnen een over te slaan element
        self.huidig: list[str] | None = None
        self.soort, self.niveau = "", 0
        self.in_title = False
        self.ld: list[str] | None = None
        self.ld_teksten: list[str] = []
        self.alles: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.ld = []
            return
        if tag in OVERSLAAN:
            self.diep += 1
            return
        if tag == "title":
            self.in_title = True
        elif tag == "meta":
            naam = (a.get("name") or a.get("property") or "").lower()
            inhoud = a.get("content") or ""
            if naam == "robots" and "noindex" in inhoud.lower():
                self.p.noindex = True
            if naam in ("article:modified_time", "og:updated_time") and not self.p.gewijzigd:
                self.p.gewijzigd = _datum(inhoud)
        elif tag == "link" and "canonical" in (a.get("rel") or "").lower():
            self.p.canonical = a.get("href") or ""
        elif "itemtype" in a and "FAQPage" in (a.get("itemtype") or ""):
            self.p.faq_schema = True
        if self.diep:
            return
        if tag in KOP or tag in BLOK:
            self._sluit()
            self.huidig, self.soort = [], ("h" if tag in KOP else "p")
            self.niveau = int(tag[1]) if tag in KOP else 0
        elif tag == "br" and self.huidig is not None:
            self.huidig.append(" ")

    def handle_endtag(self, tag):
        if tag == "script" and self.ld is not None:
            self.ld_teksten.append("".join(self.ld))
            self.ld = None
            return
        if tag in OVERSLAAN:
            self.diep = max(0, self.diep - 1)
            return
        if tag == "title":
            self.in_title = False
        if tag in KOP or tag in BLOK:
            self._sluit()

    def handle_data(self, data):
        if self.ld is not None:
            self.ld.append(data)
            return
        if self.in_title:
            self.p.title += data
            return
        if self.diep:
            return
        self.alles.append(data)
        if self.huidig is not None:
            self.huidig.append(data)

    def _sluit(self):
        if self.huidig is not None:
            t = re.sub(r"\s+", " ", "".join(self.huidig)).strip()
            if t:
                self.p.blokken.append((self.soort, self.niveau, t))
        self.huidig = None


def _datum(tekst: str) -> date | None:
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", (tekst or "").strip())
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


def _ld_doorzoek(x, p: Pagina) -> None:
    if isinstance(x, list):
        for y in x:
            _ld_doorzoek(y, p)
    elif isinstance(x, dict):
        t = x.get("@type")
        if t == "FAQPage" or (isinstance(t, list) and "FAQPage" in t):
            p.faq_schema = True
        if x.get("dateModified"):
            d = _datum(str(x["dateModified"]))
            if d and (not p.gewijzigd or d > p.gewijzigd):
                p.gewijzigd = d
        for v in x.values():
            if isinstance(v, (list, dict)):
                _ld_doorzoek(v, p)


def lees_html(url: str, html: str, status: int = 200) -> Pagina:
    ps = _Parser()
    ps.feed(html or "")
    ps._sluit()
    p = ps.p
    p.url, p.status = url, status
    p.title = re.sub(r"\s+", " ", p.title).strip()
    p.tekst = re.sub(r"\s+", " ", " ".join(ps.alles))
    for t in ps.ld_teksten:
        try:
            _ld_doorzoek(json.loads(t), p)
        except (json.JSONDecodeError, ValueError):
            if "FAQPage" in t:
                p.faq_schema = True
    return p


def haal_op(url: str, sessie=None) -> Pagina:
    import requests

    s = sessie or requests
    try:
        r = s.get(url, timeout=20, headers={"User-Agent": USER_AGENT, "Accept-Language": "nl,en;q=0.8"})
    except Exception:  # netwerk, TLS, time-out
        return Pagina(url, status=-1)
    if r.status_code != 200 or "html" not in r.headers.get("Content-Type", "html"):
        return Pagina(url, status=r.status_code)
    return lees_html(r.url or url, r.text, r.status_code)


# Beoordelen ----------------------------------------------------------------------------------

def _stammen(tekst: str) -> set[str]:
    return {stam(w) for w in tokens(tekst)}


def _vraagzin(vraag: str) -> str:
    v = re.sub(r"\s+", " ", vraag or "").strip().rstrip("?").strip()
    return (v[:1].upper() + v[1:] + "?") if v else ""


def _woorden(tekst: str) -> int:
    return len(tokens(tekst))


def _kort(t: str, n: int = 70) -> str:
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def beoordeel(p: Pagina, vraag: str, pad_: str, vandaag: date) -> list[str]:
    """Concrete herschrijfpunten voor deze vraag op deze pagina, belangrijkste eerst."""
    if p.status != 200:
        reden = "geen antwoord" if p.status == -1 else f"status {p.status}"
        return [f"Content-check: {pad_} kon niet worden opgehaald ({reden}). Controleer de pagina handmatig."]
    punten: list[str] = []
    k = list(dict.fromkeys(kern(vraag)))
    pagina = _stammen(p.tekst + " " + p.title + " " + " ".join(t for _, _, t in p.koppen))
    if p.noindex:
        punten.append(f"{pad_} staat op noindex: Google mag hem niet tonen. Haal de noindex weg of kies een andere doelpagina.")
    if p.canonical:
        from vraagmonitor.gsc import pad as _pad
        if _pad(p.canonical) not in ("", pad_):
            punten.append(f"De canonical van {pad_} wijst naar {_pad(p.canonical)}: Google ziet die pagina als het origineel.")
    ontbreekt = [w for w in k if w not in pagina]
    if ontbreekt:
        origineel = [w for w in tokens(vraag) if w not in FUNCTIEWOORDEN and stam(w) in ontbreekt]
        punten.append("Deze woorden uit de vraag staan nergens op de pagina: "
                      + ", ".join(f"'{w}'" for w in dict.fromkeys(origineel)) + ". Gebruik ze in de kop en in het antwoord.")
    # beste kop voor deze vraag
    koppen = p.koppen
    beste, score = None, 0.0
    for i, niveau, tekst in koppen:
        s = len(set(k) & _stammen(tekst)) / len(set(k)) if k else 0
        if s > score:
            beste, score = (i, niveau, tekst), s
    if not beste or score < 0.75:
        if beste and score >= 0.5:
            punten.append(f"De kop '{_kort(beste[2])}' dekt de vraag maar half. Herschrijf hem als de vraag zelf: "
                          f"'{_vraagzin(vraag)}', met daaronder een antwoord van {ANTWOORD_MIN} tot {ANTWOORD_MAX} woorden.")
        else:
            punten.append(f"Er staat geen kop met deze vraag op de pagina. Voeg een H2 toe: '{_vraagzin(vraag)}', "
                          f"met direct daaronder een antwoord van {ANTWOORD_MIN} tot {ANTWOORD_MAX} woorden.")
    else:
        i, niveau, tekst = beste
        volgende = next((b for b in p.blokken[i + 1:] if b[0] == "p" or b[0] == "h"), None)
        if not volgende or volgende[0] == "h":
            punten.append(f"Onder de kop '{_kort(tekst)}' staat geen tekst. Zet er een antwoord van "
                          f"{ANTWOORD_MIN} tot {ANTWOORD_MAX} woorden onder.")
        else:
            antwoord = volgende[2]
            n = _woorden(antwoord)
            eerste_zin = re.split(r"(?<=[.!?])\s", antwoord, maxsplit=1)[0]
            if n > 90:
                punten.append(f"Het antwoord onder '{_kort(tekst)}' begint met een alinea van {n} woorden. Begin met één alinea "
                              f"van {ANTWOORD_MIN} tot {ANTWOORD_MAX} woorden die de vraag direct beantwoordt; de uitleg komt daarna.")
            elif n < 25:
                punten.append(f"Het antwoord onder '{_kort(tekst)}' is maar {n} woorden. Maak er een volledig antwoord van "
                              f"{ANTWOORD_MIN} tot {ANTWOORD_MAX} woorden van.")
            mist = [w for w in k if w not in _stammen(eerste_zin)]
            if mist and len(mist) >= max(1, len(k) // 2):
                woorden = [w for w in tokens(vraag) if w not in FUNCTIEWOORDEN and stam(w) in mist]
                punten.append(f"De eerste zin onder '{_kort(tekst, 50)}' noemt " + ", ".join(f"'{w}'" for w in dict.fromkeys(woorden))
                              + " niet. Herhaal het onderwerp in de eerste zin, zodat Google hem los kan citeren.")
        if niveau > 3:
            punten.append(f"De vraag staat als H{niveau}. Maak er een H2 of H3 van.")
        pos = [j for j, _, _ in koppen].index(i)
        if len(koppen) >= 6 and pos / len(koppen) > 0.7:
            punten.append(f"De vraag staat laag op de pagina (kop {pos + 1} van {len(koppen)}). Zet hem hoger.")
    if p.gewijzigd and (vandaag - p.gewijzigd).days > 365:
        punten.append(f"Laatst bijgewerkt op {p.gewijzigd.strftime('%d-%m-%Y')}. Werk het antwoord bij en toon de nieuwe datum.")
    if not p.faq_schema and len(punten) < MAX_PUNTEN and beste and score >= 0.75:
        punten.append("Geen FAQ-structured data. Neem deze vraag en het antwoord op in FAQPage-schema.")
    return punten[:MAX_PUNTEN]


class ContentCheck:
    """Haalt elke pagina hoogstens één keer per run op."""

    def __init__(self, site: str, max_paginas: int, haal=haal_op):
        self.site = (site or "").rstrip("/")
        self.max, self.haal = max_paginas, haal
        self.cache: dict[str, Pagina] = {}
        self.overgeslagen = 0

    def punten(self, pad_: str, vraag: str, vandaag: date) -> list[str] | None:
        if not pad_ or not self.site:
            return None
        if pad_ not in self.cache:
            if len(self.cache) >= self.max:
                self.overgeslagen += 1
                return None
            self.cache[pad_] = self.haal(self.site + pad_)
        return beoordeel(self.cache[pad_], vraag, pad_, vandaag)
