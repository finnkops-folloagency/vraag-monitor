"""Zoekopdrachten uit Search Console koppelen aan de vragen in de lijst.

Een zoekopdracht hoort bij een vraag als ze dezelfde kernwoorden hebben. Kernwoorden zijn de
woorden die overblijven zonder vraagwoorden, hulpwerkwoorden, lidwoorden en leestekens, in
een eenvoudige stam (meervoud en verbuiging tellen niet). Zo tellen deze allemaal als één vraag:

    "Hoe oud wordt een karper?"  "hoe oud worden karpers"  "karper hoe oud"  "oud karper"

Daarnaast vangt de matcher varianten op:
- een tikfout of andere schrijfwijze in één woord van 5 letters of meer (bellyboot / bellyboat);
- aaneen of los geschreven (belly boat / bellyboat).

Een zoekopdracht met een extra of ontbrekend kernwoord telt niet mee ("goede bellyboat motor"
is een andere vraag). Elke zoekopdracht telt bij hoogstens één vraag, zodat niets dubbel telt.
"""

from __future__ import annotations

import re
import unicodedata

# Woorden die niets zeggen over het onderwerp van de vraag (NL, EN, DE, FR).
# "niet", "geen" en "zonder" staan er bewust niet in: die veranderen de betekenis.
FUNCTIEWOORDEN = set("""
de het een t s je jij jou jouw u uw ik mij me mijn we wij ons onze zij ze hij zijn haar hun er te
wat hoe waarom welke welk wanneer waar wie hoeveel hoelang hoeveelste waarmee waarvoor waardoor
is zijn ben bent was waren wordt worden word werd kan kun kunt kunnen kon moet moeten mag mogen
wil wilt willen zal zult zullen zou zouden heb hebt heeft hebben had doe doet doen deed ga gaat gaan
van voor met in op aan om bij naar uit tot over door als dan dat die dit deze zo nog wel ook al
en of maar want eigenlijk precies
the a an what how why which when where who whom whose is are was were be do does did can could
should would will shall may might must to of for in on at by with from and or my your i you it its
der die das ein eine was wie warum welche wann wo wer ist sind kann können der den dem des und oder mit für
le la les un une des du quoi comment pourquoi quel quelle quand ou qui est sont peut et
""".split())

MIN_TIKFOUT = 5     # woorden vanaf deze lengte mogen één letter verschillen


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text or "").lower()
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^\w\s]", " ", text)
    return text.split()


def stam(w: str) -> str:
    """Eenvoudige stam: meervoud en verbuiging eraf, dubbele letters samen (boten = boot)."""
    for suf in ("en", "s", "e"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    return re.sub(r"(.)\1+", r"\1", w)


def kern(text: str) -> list[str]:
    t = tokens(text)
    k = [stam(w) for w in t if w not in FUNCTIEWOORDEN]
    return k or [stam(w) for w in t]


def key(text: str) -> str:
    """Matchsleutel: gesorteerde unieke kernwoorden. Gelijke sleutel = zelfde vraag."""
    return " ".join(sorted(set(kern(text))))


def _een_verschil(a: str, b: str) -> bool:
    """Levenshtein-afstand precies 1 (of twee letters omgedraaid)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def query_regexen(questions: list[str], max_lengte: int = 3500) -> list[str]:
    """RE2-filters voor de Search Console API: alleen zoekopdrachten met een woord dat begint
    zoals het langste kernwoord van een vraag. Dat houdt de antwoorden klein, ook bij een grote
    site. Lange lijsten worden over meerdere filters verdeeld (de API heeft een lengtegrens)."""
    prefixen = set()
    for q in questions:
        k = [w for w in tokens(q) if w not in FUNCTIEWOORDEN] or tokens(q)
        if k:
            w = max(k, key=len)
            prefixen.add(w[:4] if len(w) >= MIN_TIKFOUT else w)
    out, huidig = [], []
    for p in sorted(prefixen):
        stuk = re.escape(p)
        if huidig and len("|".join(huidig)) + len(stuk) > max_lengte:
            out.append("(^| )(" + "|".join(huidig) + ")")
            huidig = []
        huidig.append(stuk)
    if huidig:
        out.append("(^| )(" + "|".join(huidig) + ")")
    return out


def query_regex(questions: list[str]) -> str:
    """Eén filter (voor kleine lijsten en tests)."""
    return query_regexen(questions, 10**9)[0] if questions else "^$"


class Matcher:
    def __init__(self, vragen: dict[str, str]):
        """vragen: Vraag-ID -> vraagtekst."""
        self.by_key: dict[str, str] = {}
        self.per_woord: dict[str, set[str]] = {}
        for vid, tekst in sorted(vragen.items()):
            k = key(tekst)
            if k and k not in self.by_key:
                self.by_key[k] = vid
                for w in k.split():
                    self.per_woord.setdefault(w, set()).add(k)
        self._cache: dict[str, str] = {}

    def _zoek(self, woorden: list[str]) -> str:
        k = " ".join(sorted(set(woorden)))
        if k in self.by_key:
            return k
        uniek = sorted(set(woorden))
        # één woord met een tikfout: kandidaten delen alle andere woorden
        for i, w in enumerate(uniek):
            if len(w) < MIN_TIKFOUT:
                continue
            rest = uniek[:i] + uniek[i + 1:]
            kandidaten = set.intersection(*(self.per_woord.get(r, set()) for r in rest)) if rest else \
                {kk for kk in self.by_key if " " not in kk}
            for kk in kandidaten:
                ws = kk.split()
                if len(ws) == len(uniek):
                    over = [x for x in ws if x not in rest]
                    if len(over) == 1 and _een_verschil(over[0], w):
                        return kk
        return ""

    def sleutel(self, query: str) -> str:
        if query in self._cache:
            return self._cache[query]
        k = kern(query)
        gevonden = self._zoek(k)
        if not gevonden and 2 <= len(k) <= 8:  # aaneen of los geschreven
            for i in range(len(k) - 1):
                samen = k[:i] + [stam(k[i] + k[i + 1])] + k[i + 2:]
                if (gevonden := self._zoek(samen)):
                    break
        if not gevonden and len(k) <= 6:
            for i, w in enumerate(k):
                for j in range(3, len(w) - 2):
                    gesplitst = k[:i] + [stam(w[:j]), stam(w[j:])] + k[i + 1:]
                    if " ".join(sorted(set(gesplitst))) in self.by_key:
                        gevonden = " ".join(sorted(set(gesplitst)))
                        break
                if gevonden:
                    break
        self._cache[query] = gevonden
        return gevonden

    def ids(self, query: str) -> list[str]:
        k = self.sleutel(query)
        return [self.by_key[k]] if k else []
