"""Instellingen van één vragenset.

Een set is één lijst vragen voor één website, in één tabblad van een Google Sheet. De
instellingen staan niet in deze repo maar als ontwikkelaarsmetadata in die sheet zelf
(sleutel `vraagmonitor.set`), gezet door de artifact *Vraag-monitor instellen*. Een sheet
delen met het service account is dus de aanmelding; de repo vindt de sets zelf.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

META_SET = "vraagmonitor.set"
META_STATUS = "vraagmonitor.status"
STANDAARD_TAB = "Vraag-monitor"


@dataclass
class SetConfig:
    id: str
    klant: str
    site: str
    gsc_property: str
    sheet_id: str
    tab: str = STANDAARD_TAB
    ga4_property: str = ""
    consultant: str = ""
    consultant_email: str = ""
    actief: bool = True
    aangemaakt: str = ""
    # drempels voor signalen
    min_vertoningen: int = 20
    daling: float = -0.20
    stijging: float = 0.30
    positie_verschil: float = 3.0
    kannibalisatie: float = 0.20
    kans_van: float = 4.0
    kans_tot: float = 15.0
    acties_na_dagen: int = 90
    historie_maanden: int = 16

    @property
    def import_tab(self) -> str:
        return f"{self.tab} import"

    def naar_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def uit_metadata(waarde: str, sheet_id: str) -> SetConfig:
    raw = json.loads(waarde)
    raw["sheet_id"] = sheet_id  # altijd de sheet waarin de metadata staat
    bekend = {k: v for k, v in raw.items() if k in SetConfig.__dataclass_fields__}
    for verplicht in ("id", "klant", "site", "gsc_property"):
        if not str(bekend.get(verplicht) or "").strip():
            raise ValueError(f"set in sheet {sheet_id}: '{verplicht}' ontbreekt")
    return SetConfig(**bekend)
