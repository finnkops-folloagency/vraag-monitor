"""Opdrachtregel.

  vraagmonitor check [sets/]        valideer alle sets
  vraagmonitor ids [sets/]          JSON-lijst van actieve set-ID's (voor GitHub Actions)
  vraagmonitor run <set-id>         draai één set en schrijf naar de werksheet
  vraagmonitor run <set-id> --droog lees alles en meet, maar schrijf niets
  vraagmonitor installatie          controleer installatie.yml (voor GitHub Actions)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from vraagmonitor.config import laad, laad_alle
from vraagmonitor.google import GoogleClient
from vraagmonitor.monitor import draai
from vraagmonitor.sheet import Werksheet


class DroogWerksheet(Werksheet):
    def schrijf_blok(self, tab, kop, rijen):
        print(f"  [droog] {tab}: {len(rijen)} rijen niet geschreven")

    def schrijf_cellen(self, cellen):
        print(f"  [droog] {len(cellen)} cellen niet geschreven")


def _set(arg: str, map_: str):
    p = Path(arg)
    return laad(p) if p.suffix == ".yml" else laad(Path(map_) / f"{arg}.yml")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vraagmonitor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for naam in ("check", "ids"):
        s = sub.add_parser(naam)
        s.add_argument("map", nargs="?", default="sets")
    r = sub.add_parser("run")
    r.add_argument("set")
    r.add_argument("--map", default="sets")
    r.add_argument("--droog", action="store_true")
    sub.add_parser("installatie")
    args = ap.parse_args(argv)

    if args.cmd == "check":
        sets = laad_alle(args.map)
        for s in sets:
            print(f"ok  {s.id:30} {s.site}  {'actief' if s.actief else 'uit'}")
        print(f"{len(sets)} set(s) geldig")
        return 0

    if args.cmd == "ids":
        print(json.dumps([s.id for s in laad_alle(args.map) if s.actief]))
        return 0

    if args.cmd == "installatie":
        data = yaml.safe_load(Path("installatie.yml").read_text(encoding="utf-8")) or {}
        sa, wip = str(data.get("service_account_email") or ""), str(data.get("workload_identity_provider") or "")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
                fh.write(f"provider={wip}\nservice_account={sa}\n")
        if not (sa and wip) and not os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON"):
            print("::error::Installatie niet af: vul service_account_email en workload_identity_provider "
                  "in installatie.yml (zie setup/installeer.sh)")
            return 1
        print("Installatie compleet")
        return 0

    cfg = _set(args.set, args.map)
    google = GoogleClient.from_env()
    if not google:
        raise SystemExit("Geen toegang tot Google: zie README, Installatie")
    ws = (DroogWerksheet if args.droog else Werksheet)(google, cfg.sheet_id)
    verslag = draai(cfg, google, werksheet=ws)
    print(verslag.samenvatting())
    for m in verslag.meldingen:
        print(f"  ! {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
