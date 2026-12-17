"""Eén YAML-bestand per vragenset in sets/.

Een set is één lijst vragen voor één website, met één werksheet. Een klant kan meerdere
sets hebben (bijvoorbeeld per land, per merk of per thema) en elke set kan een andere
website of Search Console-property gebruiken. Bestanden die met _ beginnen worden overgeslagen.
Geheimen staan nooit in deze bestanden.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

STANDAARD_TABBLADEN = {
    "vragen": "PAA vragen",
    "data": "PAA data",
    "acties": "PAA acties",
    "historie": "PAA historie",
}
# Secties voor latere bronnen; nu nog niet gebruikt, wel toegestaan zodat sets vooruit kunnen.
TOEKOMST = {"serp", "geo"}


@dataclass
class SetConfig:
    id: str
    klant: str
    site: str
    gsc_property: str
    sheet_id: str
    consultant: str = ""
    actief: bool = True
    tabbladen: dict[str, str] = field(default_factory=dict)
    historie_maanden: int = 16
    acties_na_dagen: int = 90
    max_nieuwe_actiemetingen: int = 30
    serp: dict = field(default_factory=dict)
    geo: dict = field(default_factory=dict)

    def tab(self, rol: str) -> str:
        return {**STANDAARD_TABBLADEN, **(self.tabbladen or {})}[rol]


def laad(pad: str | Path) -> SetConfig:
    pad = Path(pad)
    raw = yaml.safe_load(pad.read_text(encoding="utf-8")) or {}
    raw.setdefault("id", pad.stem)
    onbekend = set(raw) - set(SetConfig.__dataclass_fields__)
    if onbekend:
        raise ValueError(f"{pad.name}: onbekende velden {sorted(onbekend)}")
    for verplicht in ("klant", "site", "gsc_property", "sheet_id"):
        if not str(raw.get(verplicht) or "").strip():
            raise ValueError(f"{pad.name}: verplicht veld '{verplicht}' ontbreekt")
    onbekende_tabs = set(raw.get("tabbladen") or {}) - set(STANDAARD_TABBLADEN)
    if onbekende_tabs:
        raise ValueError(f"{pad.name}: onbekende tabbladen {sorted(onbekende_tabs)}")
    cfg = SetConfig(**raw)
    if not cfg.site.startswith(("http://", "https://")):
        raise ValueError(f"{pad.name}: site moet beginnen met https://")
    return cfg


def laad_alle(map_: str | Path = "sets") -> list[SetConfig]:
    sets = [laad(p) for p in sorted(Path(map_).glob("*.yml")) if not p.name.startswith("_")]
    ids = [s.id for s in sets]
    dubbel = {i for i in ids if ids.count(i) > 1}
    if dubbel:
        raise ValueError(f"dubbele set-ID's: {sorted(dubbel)}")
    return sets
