"""Serve XA T1 with hostile KB text (catalogue names, owner team, on-call ref, application name) on a scoped server."""
import json, shutil, sys
from pathlib import Path
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.reference import load_country_reference
from cmon.web.server import make_country_store, serve
HERE = Path(__file__).resolve().parent; SRC = HERE.parent / "clone" / "src" / "cmon" / "reference_data"
root = HERE / "kbxss_ref"; shutil.rmtree(root, ignore_errors=True); shutil.copytree(SRC, root)
cat = json.loads((root / "XA" / "catalogue.json").read_text())
EVIL = '<img src=x onerror="window.__kbx=1">'
for c in cat["components"]:
    if c["resource_id"] in ("mb-stor-01", "mb-db-01", "rp-batch-07"):
        c["name"] = "Comp " + EVIL; c["owner_team"] = "Team <script>window.__kbx=2</script>"
cat["applications"][0]["name"] = "App " + EVIL
(root / "XA" / "catalogue.json").write_text(json.dumps(cat))
ref = load_country_reference(root, "XA")
b = load_bundle("T1")
r = analyse(b.alerts, b.heartbeats, reference={"XA": ref, "XB": b.reference["XB"]}, as_of=b.as_of, coverage_start=b.coverage_start)
s = make_country_store(r, "XA")
port = int(sys.argv[1]); print("serving", port, flush=True)
serve(s, "mobile", port=port, country="XA").serve_forever()
