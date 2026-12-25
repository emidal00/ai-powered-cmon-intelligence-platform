"""QA check (Nour): no FALSE_POSITIVE_CANDIDATE finding scopes a group that holds a CRITICAL alert, and
no DUPLICATE finding involving a CRITICAL alert is a noise candidate.
Usage: PYTHONPATH=<build>/src python tests/qa_ops/critical_check.py DATASET CC[,CC] [--window 24h]
Synthetic data only. Exits 1 if any FP candidate scopes a CRITICAL alert."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_ops as so  # noqa: E402
from cmon import window, noise  # noqa: E402
from cmon.intelligence import analyse  # noqa: E402
from cmon.reference import reference_from_documents, empty_reference  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("dataset", type=Path); ap.add_argument("countries")
ap.add_argument("--window", default="24h"); a = ap.parse_args()
m = json.loads((a.dataset / "meta.json").read_text()); as_of = so.ts(m["as_of"]); bad_total = 0
for c in a.countries.split(","):
    al = so.load_country(a.dataset, c)
    for kb in (True, False):
        ref = (reference_from_documents(c, catalogue=json.loads((a.dataset / "catalogue" / f"{c}.json").read_text()))
               if kb else empty_reference(c))
        win = window.parse_window({"window": a.window}, as_of); kept, beats, echo = window.apply(al, [], win, win.end)
        rep = analyse(kept, beats, {c: ref}, {c: win.end}, coverage_start={c: win.start})[c]
        nb = noise.assess(rep, ref if kb else None, window=echo); groups = {g.group_id: g for g in rep.groups}
        gids = [g for f in nb["findings"] if f["type"] == "FALSE_POSITIVE_CANDIDATE" for g in f["scope"]["group_ids"]]
        bad = [g for g in gids if any(x.severity.name == "CRITICAL" for x in groups[g].alerts)]
        # Abd (savings check): a DUPLICATE finding that involves a CRITICAL alert is never a noise candidate
        dups = [f for f in nb["findings"] if f["type"] == "DUPLICATE"
                and any(x.severity.name == "CRITICAL" for g in f["scope"]["group_ids"] for x in groups[g].alerts)]
        dup_bad = [f for f in dups if f.get("noise_candidate")]
        bad_total += len(bad) + len(dup_bad)
        print(c, "kb" if kb else "nokb", "fp_groups", len(gids), "with_critical", len(bad),
              "critical_duplicates", len(dups), "of_which_noise_candidate", len(dup_bad))
sys.exit(1 if bad_total else 0)
