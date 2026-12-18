"""Opdrachtregel.

  vraagmonitor sets                    toon alle sets die met het service account zijn gedeeld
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
from vraagmonitor.monitor import REGISTER_KOP, Status, draai_set, is_nieuw_werk, register_rij, vind_sets
from vraagmonitor.sheet import kolom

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

    g = GoogleClient.from_env()
    if not g:
        raise SystemExit("Geen toegang tot Google: zie README, Installatie")
    sets, fouten = vind_sets(g)
    for f in fouten:
        print(f"::warning::{f}")

    if args.cmd == "sets":
        for s in sets:
            print(f"{s.id:32} {s.klant:25} {s.site:35} {'actief' if s.actief else 'uit'}")
        print(f"{len(sets)} set(s)")
        return 0

    werk = DroogGoogle(g) if args.droog else g
    if args.cmd == "run":
        kies = [s for s in sets if s.id == args.set]
        if not kies:
            raise SystemExit(f"Set '{args.set}' niet gevonden. Is de sheet gedeeld met het service account?")
        print(draai_set(kies[0], werk).samenvatting())
        return 0

    statussen: dict[str, Status] = {}
    mislukt = 0
    for s in sets:
        if not s.actief:
            continue
        try:
            if args.alleen_nieuw and not is_nieuw_werk(s, g):
                continue
            st = draai_set(s, werk)
            statussen[s.id] = st
            print(st.samenvatting())
        except Exception as e:  # één set mag de rest niet stoppen
            mislukt += 1
            statussen[s.id] = Status(s.id, melding=f"Run mislukt: {str(e)[:150]}")
            print(f"::error::{s.id}: {e}")
            traceback.print_exc()

    reg = installatie().get("register_id")
    if reg and statussen and not args.droog:
        try:
            oud = {r[0]: r for r in g.sheets_get(reg, "Sets!A2:S") if r}
            rijen = [register_rij(s, statussen.get(s.id)) if s.id in statussen else
                     (oud.get(s.id) or register_rij(s, None)) for s in sets]
            g.sheets_clear(reg, "Sets!A2:S")
            g.sheets_put(reg, f"Sets!A1:{kolom(len(REGISTER_KOP))}{len(rijen) + 1}", [REGISTER_KOP] + rijen)
        except Exception as e:
            print(f"::warning::register niet bijgewerkt: {e}")
    return 1 if mislukt and mislukt == len(statussen) else 0


if __name__ == "__main__":
    sys.exit(main())
