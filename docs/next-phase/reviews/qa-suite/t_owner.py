# Lara W10d: SD-5 (R15) on my own catalogue built from V-OWNER's, as_of 2026-03-10 (T1). Oracle = R15 text.
import json, re, os
from pathlib import Path
from datetime import datetime, timezone
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse, render_report_text, report_to_dict
from cmon.reference import load_country_reference, default_reference_root, ownership_status
fails = 0
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{info}]" if info != "" else ""))
V = os.path.join(os.getcwd(), "src/cmon") + "/scenarios/mobile_banking/variants"
O = os.path.join(os.path.dirname(os.path.abspath(__file__)), "refs_" + os.path.basename(__file__)[:-3]); os.makedirs(O, exist_ok=True)
cat = json.load(open(f"{V}/XA-catalogue-v3-owner.json"))
ver = cat["version"]; cid_ = cat.get("catalogue_id") or cat.get("id")
setv = {"mb-db-01": {"source": "XA-OWN-REG-7", "verified_on": "2025-09-11", "verified_by_role": "service owner"},
        "mb-net-sw01": {"source": "XA-OWN-REG-7", "verified_on": "2025-09-10"},
        "mb-gw-01": {"source": "XA-OWN-REG-7"},
        "mb-dbhost-01": {"source": "XA-OWN-REG-7", "verified_on": "2026-01-10"},
        "mb-app-mobile": {"source": "XA-OWN-REG-7", "verified_on": "2026-03-11"},
        "mb-stor-01": {"source": "XA-OWN-REG-7", "verified_on": "2026-03-01"}}
for c in cat["components"]:
    c.pop("ownership_verification", None)
    if c["resource_id"] in setv: c["ownership_verification"] = setv[c["resource_id"]]
    if c["resource_id"] == "mb-stor-01": c["owner_team"] = None
json.dump(cat, open(f"{O}/cat-own.json", "w"))
ref = load_country_reference(default_reference_root(), "XA", catalogue_path=Path(f"{O}/cat-own.json"))
cref = ref.catalogue.ref
as_of = datetime(2026, 3, 10, 9, 8, 30, tzinfo=timezone.utc)
def txt(r): return ownership_status(ref.catalogue, r, as_of).text if hasattr(ownership_status(ref.catalogue, r, as_of), "text") else str(ownership_status(ref.catalogue, r, as_of))
st = {r: ownership_status(ref.catalogue, r, as_of) for r in ["mb-db-01", "mb-net-sw01", "mb-gw-01", "mb-svc-auth", "mb-stor-01", "mb-app-mobile", "mb-dbhost-01"]}
print("catalogue ref:", cref)
for r, s in st.items(): print("  ", r, "|", getattr(s, "text", s))
T = lambda r: getattr(st[r], "text", "")
check("R15.2", "exactly 180 days -> VERIFIED with exact text", T("mb-db-01") == f"ownership VERIFIED (source XA-OWN-REG-7, verified 2025-09-11 by service owner, 180 days before as_of; {cref})", T("mb-db-01"))
check("R15.2b", "without verified_by_role -> no 'by'", T("mb-dbhost-01") == f"ownership VERIFIED (source XA-OWN-REG-7, verified 2026-01-10, 59 days before as_of; {cref})", T("mb-dbhost-01"))
check("R15.3a", "181 days -> too old text", T("mb-net-sw01") == f"ownership NOT VERIFIED (verified 2025-09-10, 181 days before as_of; maximum 180 days; {cref})", T("mb-net-sw01"))
check("R15.3b", "incomplete text", T("mb-gw-01") == f"ownership NOT VERIFIED (verification record incomplete: verified_on missing; {cref})", T("mb-gw-01"))
check("R15.3c", "missing text", T("mb-svc-auth") == f"ownership NOT VERIFIED (no verification record in {cref})", T("mb-svc-auth"))
check("R15.3d", "future date text", T("mb-app-mobile") == f"ownership NOT VERIFIED (verification date 2026-03-11 is after as_of; {cref})", T("mb-app-mobile"))
check("R15.4a", "no owner_team -> UNKNOWN", getattr(st["mb-stor-01"], "status", "") == "UNKNOWN", getattr(st["mb-stor-01"], "status", ""))
# report-level checks
b = load_bundle("T1", "V-OWNER"); r2 = dict(b.reference); r2["XA"] = ref
rep = analyse(b.alerts, b.heartbeats, reference=r2, as_of=b.as_of)
text = render_report_text(rep["XA"])
cl = [l.strip() for l in text.splitlines() if "contact" in l.lower()]
print("contact lines (first 8):"); [print("   ", l[:230]) for l in cl[:8]]
check("R15.5a", "every 'Suggested ... contact' line with a team is labelled INFERRED and ends 'CMON sends nothing.'", all(("INFERRED" in l or "contact UNKNOWN" in l) and re.search(r"CMON sends nothing\.( \([A-Z0-9-]+\))?$", l.rstrip()) for l in cl if "Suggested" in l), [l for l in cl if "Suggested" in l and not re.search(r"CMON sends nothing\.( \([A-Z0-9-]+\))?$", l.rstrip())][:2])
check("R15.5b", "no contact line labelled DERIVED or OBSERVED", not any(re.search(r"\b(DERIVED|OBSERVED)\b", l) and "Suggested" in l for l in cl))
check("R15.4b", "mb-stor-01 (no owner) -> 'contact UNKNOWN' and M9", any("mb-stor-01" in l and "contact UNKNOWN" in l and "M9" in l for l in cl), [l for l in cl if "mb-stor-01" in l][:2])
bad = [l for l in text.splitlines() if "ownership VERIFIED" in l and ("mb-net-sw01" in l or "mb-gw-01" in l or "mb-app-mobile" in l or "mb-svc-auth" in l)]
check("R15.5c", "VERIFIED never shown for a component that fails R15.2", not bad, bad[:2])
d = json.dumps(report_to_dict(rep["XA"]), default=str)
check("R15.7", "report for XA only, no XB component or catalogue in XA report", "XB-" not in d and "xb-" not in d, re.findall(r"[Xx][Bb][-:][A-Za-z0-9-]+", d)[:5])
# load error on bad date
cat2 = json.load(open(f"{O}/cat-own.json"))
for c in cat2["components"]:
    if c["resource_id"] == "mb-db-01": c["ownership_verification"]["verified_on"] = "2025-13-01"
json.dump(cat2, open(f"{O}/cat-bad.json", "w"))
try:
    load_country_reference(default_reference_root(), "XA", catalogue_path=Path(f"{O}/cat-bad.json")); check("R15.1", "verified_on 2025-13-01 fails to load naming file and field", False, "loaded")
except Exception as e:
    check("R15.1", "verified_on 2025-13-01 fails to load naming file and field", "verified_on" in str(e) and "cat-bad" in str(e), str(e)[:200])
# V-OWNER as shipped: one VERIFIED, one NOT VERIFIED too old
b = load_bundle("T1", "V-OWNER"); r3 = analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of)
c3 = b.reference["XA"].catalogue
vs = {r: ownership_status(c3, r, b.as_of["XA"]).status for r in ("mb-stor-01", "mb-db-01")}
reason = ownership_status(c3, "mb-db-01", b.as_of["XA"]).text
check("R15.7b", "V-OWNER: mb-stor-01 VERIFIED, mb-db-01 NOT VERIFIED (too old)", vs == {"mb-stor-01": "VERIFIED", "mb-db-01": "NOT VERIFIED"} and "maximum 180 days" in reason, (vs, reason))
base = load_bundle("T1"); rb = render_report_text(analyse(base.alerts, base.heartbeats, reference=base.reference, as_of=base.as_of)["XA"])
check("R15.7c", "base catalogue: every contact NOT VERIFIED (missing)", "ownership VERIFIED" not in rb and "no verification record" in rb)
# R15.6 no network, no send controls
import subprocess
src = Path(os.path.join(os.getcwd(), "src/cmon") + "")
hits = [str(p) for p in src.rglob("*.py") if re.search(r"^\s*(import|from)\s+(socket|smtplib|urllib\.request|http\.client|requests|ssl)\b", p.read_text(), re.M) and "web" not in p.parts]
check("R15.6a", "no network/mail imports outside web/", not hits, hits)
html = (src / "web" / "index.html").read_text()
btns = re.findall(r"<button[^>]*>([^<]*)</button>", html)
callish = [b_ for b_ in btns if re.search(r"\b(call|notify|page|send)\b", b_, re.I)]
check("R15.6c", "only call-related button is 'Record administrator call'", all(b_.strip() == "Record administrator call" for b_ in callish), callish)
print("FAILS", fails)
