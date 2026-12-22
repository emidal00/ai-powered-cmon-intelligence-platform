"""Mobile banking demonstration CLI.

    python -m cmon.mobile_demo --snapshot T1|T2 --country CC [--variant NAME] [--json]

Prints one country's intelligence report (text, or JSON with ``--json``). A
country is mandatory (SEG-2): output never mixes countries. Synthetic data
only; no network, no model.
"""

from __future__ import annotations

import argparse
import json
import sys

from cmon.intelligence import analyse, render_report_text, report_to_dict
from cmon.mobile_scenario import BASE, load_bundle, snapshots, variants


def run(snapshot: str, country: str, variant: str = BASE, as_json: bool = False) -> str:
    bundle = load_bundle(snapshot, variant)
    reports = analyse(bundle.alerts, bundle.heartbeats, bundle.reference, bundle.as_of,
                      coverage_start=bundle.coverage_start)
    if country not in reports:
        raise SystemExit(f"no alerts for country {country} in snapshot {snapshot} ({variant})")
    report = reports[country]
    if as_json:
        return json.dumps(report_to_dict(report), indent=2, sort_keys=True) + "\n"
    header = f"Mobile banking demonstration: snapshot {snapshot}, variant {variant}\n"
    return header + render_report_text(report)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m cmon.mobile_demo", description=__doc__.splitlines()[0])
    p.add_argument("--snapshot", required=True, choices=sorted(snapshots()))
    p.add_argument("--country", required=True, help="two-letter country code (mandatory, one country per report)")
    p.add_argument("--variant", default=BASE, choices=[BASE, *variants()])
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    args = p.parse_args(argv)
    try:
        out = run(args.snapshot, args.country.upper(), args.variant, args.json)
    except ModuleNotFoundError as exc:
        if not (exc.name or "").startswith("cmon."):
            raise
        sys.stderr.write(f"{exc.name} is not installed yet (Dev-1 module). Until it lands, run "
                         "tests/standin_demo.py with the same arguments.\n")
        raise SystemExit(2) from None
    sys.stdout.write(out)


if __name__ == "__main__":
    main()
