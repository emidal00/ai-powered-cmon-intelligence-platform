# Lara: W10d-01 store level: a multi-alert `reviewed` call covering a CRITICAL alert on a non-C record.
import argparse
from cmon.web.server import build
from cmon.workflow import WorkflowError
found = {"C": 0, "AB": 0}
for seed in (1, 2, 3, 4, 5):
    s, _ = build(argparse.Namespace(dataset="synthetic", country=None, snapshot=None, variant=None, roles=None, seed=seed, incidents=80, host="127.0.0.1", port=0, export=None, web_fonts=False))
    st = s.to_state() if hasattr(s, "to_state") else None
    for g in s.groups if hasattr(s, "groups") else []:
        pass
    groups = st["groups"]
    for g in groups:
        sev = [str(a["severity"]).upper() for a in g["alerts"]]
        if "CRITICAL" not in sev or len(sev) < 2 or g.get("incident_id"): continue
        try:
            inc = s.open_incident([g["group_id"]], "Ana Lee")
        except WorkflowError as e:
            continue
        d = s.incident_to_dict(inc); tier = d["tier"]
        n0 = len(s.ledger.entries(country=inc.country))
        try:
            s.review(inc.incident_id, s.alert_ids(inc), "Ana Lee"); r = "ACCEPTED"
        except WorkflowError as e: r = "REFUSED: " + str(e)
        n1 = len(s.ledger.entries(country=inc.country))
        key = "C" if tier == "C" else "AB"
        if found[key] < 3:
            print(f"{'PASS' if r.startswith('REFUSED') and n1 == n0 else 'FAIL'} W10d-01e seed {seed} {g['group_id']} tier {tier} alerts {len(sev)} sev {sorted(set(sev))}: multi-alert review covering CRITICAL -> {r[:150]} | ledger +{n1-n0}")
        found[key] += 1
        # group action (Mark group reviewed) on the same record
        try:
            s.review_group(inc.incident_id, g["group_id"], [a["alert_id"] for a in g["alerts"]], "Ana Lee"); rg = "ACCEPTED"
        except Exception as e: rg = "REFUSED: " + str(e)
        if found[key] <= 3: print(f"     group review on same record -> {rg[:150]}")
print("counts", found)
