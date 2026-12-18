"""Opdrachtregel.

  vraagmonitor sets                    toon alle sets uit het register
  vraagmonitor run-alle                meet alle actieve sets en werk het register bij
  vraagmonitor run-alle --alleen-nieuw alleen sets met nieuw werk (nieuwe set, nieuwe vragen)
  vraagmonitor run <set-id>            meet één set
  --droog                              meet wel, maar schrijf niets
  vraagmonitor installatie             controleer installatie.yml (voor GitHub Actions)
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

import yaml

from vraagmonitor.google import GoogleClient
from vraagmonitor.kluis import Kluis
from vraagmonitor.monitor import Status, draai_set, instellingen_uit_sheet, is_nieuw_werk, status_rij, vind_sets

SCHRIJF = {"sheets_put", "sheets_put_many", "sheets_clear", "sheets_batch_update"}


class DroogGoogle:
    """Leest echt, schrijft niets."""

    def __init__(self, g):
        self._g = g

    def __getattr__(self, naam):
        if naam in SCHRIJF:
            def niets(*a, **k):
                print(f"  [droog] {naam} overgeslagen")
                return {}
            return niets
        return getattr(self._g, naam)


def installatie() -> dict:
    p = Path("installatie.yml")
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vraagmonitor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sets")
    ra = sub.add_parser("run-alle")
    ra.add_argument("--alleen-nieuw", action="store_true")
    ra.add_argument("--droog", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("set")
    r.add_argument("--droog", action="store_true")
    sub.add_parser("installatie")
    args = ap.parse_args(argv)

    if args.cmd == "installatie":
        data = installatie()
        sa, wip = str(data.get("service_account_email") or ""), str(data.get("workload_identity_provider") or "")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
                fh.write(f"provider={wip}\nservice_account={sa}\n")
        if not (sa and wip) and not os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON"):
            print("::error::Installatie niet af: zie setup/installeer.sh")
            return 1
        print("Installatie compleet")
        return 0

    sa = GoogleClient.from_env()
    if not sa:
        raise SystemExit("Geen toegang tot Google: zie README, Installatie")
    inst = installatie()
    reg = inst.get("register_id")
    sets, fouten = vind_sets(sa, reg)
    for f in fouten:
        print(f"::warning::{f}")

    if args.cmd == "sets":
        for s, _ in sets:
            print(f"{s.id:32} {s.klant:22} {s.consultant_email:34} {'actief' if s.actief else 'uit'}")
        print(f"{len(sets)} set(s)")
        return 0

    kluis = Kluis(sa, inst.get("gcp_project", "follo-planner"))
    if args.cmd == "run":
        sets = [x for x in sets if x[0].id == args.set]
        if not sets:
            raise SystemExit(f"Set '{args.set}' staat niet in het register.")
    mislukt = gemeten = 0
    for s, rij in sets:
        st = Status(s.id)
        try:
            g = kluis.consultant(s.consultant_email)
            if not g:
                st.melding = "Niet gekoppeld: klik in de artifact op Activeer met mijn Google-account"
            else:
                s = instellingen_uit_sheet(s, g)
                if not s.actief:
                    st.melding = "Gepauzeerd"
                elif args.cmd == "run-alle" and args.alleen_nieuw and not is_nieuw_werk(s, g):
                    continue
                else:
                    st = draai_set(s, DroogGoogle(g) if args.droog else g)
                    gemeten += 1
            print(st.samenvatting())
        except Exception as e:  # één set mag de rest niet stoppen
            mislukt += 1
            st.melding = f"Run mislukt: {str(e)[:150]}"
            print(f"::error::{s.id}: {e}")
            traceback.print_exc()
        if not args.droog:
            try:
                sa.sheets_put(reg, f"Sets!L{rij}:S{rij}", [status_rij(st)])
            except Exception as e:
                print(f"::warning::register niet bijgewerkt voor {s.id}: {e}")
    return 1 if mislukt and not gemeten else 0


if __name__ == "__main__":
    sys.exit(main())
