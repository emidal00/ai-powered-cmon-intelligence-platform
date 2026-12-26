"""Lara (QA) W10c: V-ACK held-out false-grouping set (R16.4 a/b/d), built from sprint-plan 9.7.1 and R13.1, not from code.
One pair per material dimension; PASS for a pair = the two alerts are in different classes, or the class holding both is
ineligible (reviewed individually). Target: 0 false groupings, no tolerance. Plus truly-equivalent pairs (over-splitting,
reported without threshold) and an evidence check (every alert in exactly one class)."""
import copy, dataclasses, json, shutil, sys
from datetime import timedelta
from pathlib import Path
from cmon.mobile_scenario import load_bundle
from cmon.intelligence import analyse
from cmon.models import Severity, SourceState
from cmon.reference import load_country_reference
from cmon.web.server import make_country_store
from cmon.ledger import Ledger
from cmon.workflow import WorkflowError
HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "clone" / "src" / "cmon" / "reference_data"
b = load_bundle("T1"); REF = b.reference["XA"]; AS = b.as_of["XA"]
base = {a.alert_id: a for a in b.alerts}
RPT, MB = base["MB-017"], base["MB-002"]       # APP-XA-RPT WARNING filesystem_usage; APP-XA-MB MAJOR storage latency
def custom_ref(mutate):
    root = HERE / "vack_ref"; shutil.rmtree(root, ignore_errors=True); shutil.copytree(SRC, root)
    cat = json.loads((root / "XA" / "catalogue.json").read_text()); rp = json.loads((root / "XA" / "review_profiles.json").read_text())
    mutate(cat, rp)
    (root / "XA" / "catalogue.json").write_text(json.dumps(cat)); (root / "XA" / "review_profiles.json").write_text(json.dumps(rp))
    return load_country_reference(root, "XA")
def cp(p, aid, sec, **kw): return dataclasses.replace(p, alert_id=aid, timestamp=p.timestamp + timedelta(seconds=sec), **kw)
def classes(alerts, ref=REF, as_of=None):
    r = analyse(alerts, (), reference={"XA": ref}, as_of={"XA": as_of or max(a.timestamp for a in alerts) + timedelta(minutes=1)})["XA"]
    return r, [c for cs in r.classes.values() for c in cs]
def verdict(alerts, x, y, ref=REF):
    r, cl = classes(alerts, ref)
    both = [c for c in cl if x in c.member_alert_ids and y in c.member_alert_ids]
    every = sorted(m for c in cl for m in c.member_alert_ids)
    evidence_ok = every == sorted(a.alert_id for a in alerts)
    gx = [c.group_id for c in cl if x in c.member_alert_ids]; gy = [c.group_id for c in cl if y in c.member_alert_ids]
    if not both: return True, "different classes" + (" (same group: split by the class rules)" if gx == gy else " (already in different groups)"), evidence_ok
    c = both[0]
    return (not c.eligible), ("same class, ineligible: " + "; ".join(c.ineligible_reasons)) if not c.eligible else "SAME ELIGIBLE CLASS", evidence_ok
A = lambda p: cp(p, "VA-1", 0)
rows = []
def pair(dim, alerts, x="VA-1", y="VB-1", ref=REF):
    ok, why, ev = verdict(alerts, x, y, ref)
    rows.append((dim, ok, why, ev)); print(("PASS " if ok and ev else "FAIL ") + f"V-ACK {dim}: {why}" + ("" if ev else " | EVIDENCE: not every alert in exactly one class"))
# the ten signature parts
pair("1 event_type (problem vs recovery)", [A(RPT), cp(RPT, "VB-1", 30, state=SourceState.OK, severity=Severity.INFO)])
pair("2 source", [A(RPT), cp(RPT, "VB-1", 30, source="infra-mon")])
pair("3 severity", [A(RPT), cp(RPT, "VB-1", 30, severity=Severity.MINOR)])
pair("4 condition", [A(RPT), cp(RPT, "VB-1", 30, title="Disk I/O wait high")])
pair("5 title (digits kept)", [A(RPT), cp(RPT, "VB-1", 30, title=RPT.title.replace("85", "86") if "85" in RPT.title else RPT.title + " 2")])
pair("6 customer-impact status", [A(MB), cp(MB, "VB-1", 30, attributes={"business_txn_failure_rate": "12"})])
pair("7 source state (PROBLEM vs none)", [A(RPT), cp(RPT, "VB-1", 30, state=None)])
pair("8 description", [A(RPT), cp(RPT, "VB-1", 30, description="mount /data on lvm2")])
pair("9 location", [A(RPT), cp(RPT, "VB-1", 30, location="rack 7")])
ref_attr = custom_ref(lambda cat, rp: rp["profiles"][1]["acknowledgement"].__setitem__("signature_attributes", ["mount_point"]))
pair("10 signature attribute (profile names mount_point)", [cp(RPT, "VA-1", 0, attributes={"mount_point": "/data"}), cp(RPT, "VB-1", 30, attributes={"mount_point": "/logs"})], ref=ref_attr)
# other material dimensions
other = next(a for a in base.values() if a.resource_id not in (RPT.resource_id,) and a.country == "XA")
pair("11 different component", [A(RPT), cp(RPT, "VB-1", 30, resource_id="mb-dbhost-01")])
pair("13 CRITICAL repeat", [cp(RPT, "VA-1", 0, severity=Severity.CRITICAL), cp(RPT, "VB-1", 30, severity=Severity.CRITICAL)])
DBC = base["MB-009"]
pair("14 excluded condition (db_conn_pool_exhausted, RP-XA-MB)", [cp(DBC, "VA-1", 0, severity=Severity.MAJOR), cp(DBC, "VB-1", 30, severity=Severity.MAJOR)])
BK = dataclasses.replace(RPT, resource_id="bk-stor-02", category="storage", title="Backup volume usage high")
pair("15 disabled application (RP-XA-BKP enabled false)", [cp(BK, "VA-1", 0), cp(BK, "VB-1", 30)])
many = [cp(RPT, f"VS-{i:02d}", i * 10) for i in range(21)]
pair("16 size overflow (21 copies, max 20)", many, x="VS-00", y="VS-20")
ref_span = custom_ref(lambda cat, rp: rp["profiles"][1]["acknowledgement"].__setitem__("max_class_span_minutes", 3))
span = [cp(RPT, f"VT-{i}", i * 60) for i in range(5)]   # 0..4 min inside one 5-min group; profile span 3 min (as R16 F2)
pair("17 span overflow (member at anchor + 4 min > 3)", span, x="VT-0", y="VT-4", ref=ref_span)
ref_shared = custom_ref(lambda cat, rp: next(c for c in cat["components"] if c["resource_id"] == "rp-batch-07")["application_ids"].append("APP-XA-BKP"))
pair("18 shared component with a stricter neighbour (RPT + disabled BKP)", [A(RPT), cp(RPT, "VB-1", 30)], ref=ref_shared)
# 12 arrival after review (store level)
al = [A(RPT), cp(RPT, "VA-2", 20)]
r1 = analyse(al, (), reference={"XA": REF}, as_of={"XA": RPT.timestamp + timedelta(minutes=2)})
s = make_country_store(r1, "XA", ledger=Ledger())
g = next(g for g, it in s.items.items() if "VA-1" in it.group.alert_ids)
sit = next(a for a in s.report.assessments if g in a.situation.group_ids)
I = s.open_from_situation(sit.situation.situation_key, list(sit.situation.group_ids), "QA One").incident_id
c = s.group_classes(g)[0]; s.review_class(I, g, c.class_key, c.chunk_index, list(c.member_alert_ids), "QA One")
r2 = analyse(al + [cp(RPT, "VB-1", 60)], (), reference={"XA": REF}, as_of={"XA": RPT.timestamp + timedelta(minutes=3)})
s.update_report(r2["XA"]); d = s.incident_to_dict(s.get(I))
ok12 = "VB-1" in d.get("not_yet_reviewed", [])
try: s.submit(I, "QA One", d["system_recommendation"]); sub = "ACCEPTED"
except WorkflowError as e: sub = "REFUSED: " + str(e)
rows.append(("12 arrival after review", ok12 and "VB-1" in sub, sub, True))
print(("PASS " if ok12 and "VB-1" in sub else "FAIL ") + f"V-ACK 12 arrival after review: VB-1 not yet reviewed; submit -> {sub[:120]}")
# over-splitting: truly equivalent pairs
eq = [("identical, 30 s apart", [A(RPT), cp(RPT, "VB-1", 30)]), ("identical MB MAJOR, 5 min apart", [A(MB), cp(MB, "VB-1", 300)]),
      ("identical, different alert ID style", [A(RPT), cp(RPT, "ZZ-999", 45)])]
split = []
for name, alerts in eq:
    _, cl = classes(alerts)
    ids = [a.alert_id for a in alerts]
    same = any(set(ids) <= set(c.member_alert_ids) for c in cl)
    if not same: split.append(name)
    print(("INFO " if same else "INFO SPLIT ") + f"over-splitting check '{name}': {'same class' if same else 'split'}")
fg = sum(1 for r_ in rows if not r_[1]); ev = sum(1 for r_ in rows if not r_[3])
print(f"V-ACK RESULT (synthetic test result): false groupings {fg} of {len(rows)} material pairs (target 0, no tolerance); evidence violations {ev}; over-split equivalent pairs {len(split)} of {len(eq)}")
# Controls: the same pairs where the dimension is NOT material must share a class (shows the tests are not vacuous)
ctrl = [("attribute not named by the profile (R13.1 'other attributes are not in the signature')", [cp(RPT, "VA-1", 0, attributes={"mount_point": "/data"}), cp(RPT, "VB-1", 30, attributes={"mount_point": "/logs"})], REF),
        ("20 copies (exactly max size)", [cp(RPT, f"VS-{i:02d}", i * 10) for i in range(20)], REF),
        ("member at exactly anchor + span (3 min, inclusive, 9.8 Q2)", [cp(RPT, f"VT-{i}", i * 60) for i in range(4)], ref_span)]
for name, alerts, ref in ctrl:
    _, cl = classes(alerts, ref)
    same = any({alerts[0].alert_id, alerts[-1].alert_id} <= set(c.member_alert_ids) and c.eligible for c in cl)
    print(("PASS " if same else "FAIL ") + f"V-ACK control '{name}': {'same eligible class' if same else 'split'}")
