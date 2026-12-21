"""Instellingen van één vragenset.

Een set is één lijst vragen voor één website, in één tabblad van een Google Sheet. Alle
sets staan in het Vraag-monitor register (tabblad Sets); de koppelservice zet een set
daar neer zodra de consultant hem activeert. Pauze en GA4-keuze staan daarnaast als
ontwikkelaarsmetadata (`vraagmonitor.set`) in de klantsheet, gezet door de artifact.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

META_SET = "vraagmonitor.set"
META_STATUS = "vraagmonitor.status"
META_KOPPELING = "vraagmonitor.koppeling"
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
    min_basis: int = 100          # vertoningen per 28 dagen in de vergelijkperiode voor Daler/Stijger
    daling: float = -0.20
    stijging: float = 0.30
    positie_verschil: float = 3.0
    kannibalisatie: float = 0.20
    kans_van: float = 4.0
    kans_tot: float = 15.0
    acties_na_dagen: int = 90
    historie_maanden: int = 16
    periode: str = ""             # standaardvergelijking uit de artifact; de keuzelijst in het actietabblad wint
    content_check_max: int = 150  # pagina's per run voor de content-check

    @property
    def import_tab(self) -> str:
        return f"{self.tab} import"

    def naar_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

