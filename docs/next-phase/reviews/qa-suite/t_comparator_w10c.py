# Lara W10c (from W10d): worked example A (R12.2-R12.11, R12.21) on hand-built snapshots. Oracle = requirements text.
import copy, json
from cmon.followup import compare, material_changes, not_comparable_line, new_alert_ids_for, RecordComparison
from cmon.acknowledgement import FollowUpThresholds
from datetime import datetime, timezone
fails = 0; rows = []
def check(cid, label, cond, info=""):
    global fails
    if not cond: fails += 1
    line = ("PASS " if cond else "FAIL ") + f"{cid} {label}" + (f"  [{info}]" if info != "" else "")
    print(line); rows.append(line)
G = FollowUpThresholds(profiles=(("RP-GLOBAL", 1),))
RPX = FollowUpThresholds(severity_step=2, impact_step_items=(("txn_failure_rate", "5"),), profiles=(("RP-XA-TEST", 1),))
B = {"situation_key": "S-XA-1", "as_of": "2026-03-10T09:00:00+00:00", "recommendation": "monitor", "tier": "B",
     "conflict_signals": [], "customer_impact": {"label": "DERIVED", "status": "not_observed", "field": "txn_failure_rate", "alert_id": "XT-203", "observed": []},
     "episode_states": [{"resource_id": "xa-test-app07", "condition_id": "response_time_high", "state": "RECOVERY_DETECTED", "blockers": []}],
     "candidates": [{"resource_id": "xa-test-app07", "rank": 1, "score": 5, "role": "leading"}],
     "affected_applications": ["TEST-APP-LEDGER"], "effective_criticality": "TIER2", "max_severity": "MAJOR",
     "reference_versions": ["catalogue XA-TEST-CAT v3"], "alert_ids": ["XT-201", "XT-202", "XT-203"],
     "alert_index": [{"alert_id": a, "timestamp": "2026-03-10T08:5%d:00+00:00" % i, "resource_id": "xa-test-app07", "condition_key": "response_time_high", "event_type": "problem"} for i, a in enumerate(["XT-201", "XT-202", "XT-203"])]}
def cur(**kw):
    c = copy.deepcopy(B)
    for k, v in kw.items(): c[k] = v
    return c
def codes(cmp): return sorted({t.code for t in cmp.triggers})
def run(c, new, t=G, base=B, bprime=None, gate=False): return compare(base, c, new, t, bprime, gate)
OBS = lambda aid, val: {"label": "OBSERVED", "status": "observed", "field": "txn_failure_rate", "alert_id": aid, "value": val, "threshold": 5,
                        "observed": [{"application_id": "TEST-APP-LEDGER", "field": "txn_failure_rate", "alert_id": aid, "value": val, "threshold": "5", "comparison": "gt", "threshold_text": "> 5"}]}
cases = [
 ("A1", cur(recommendation="call_administrator"), ["XT-204"], ["T1"]),
 ("A2", cur(customer_impact=OBS("XT-205", 9)), ["XT-205"], ["T2"]),
 ("A3", cur(tier="C"), ["XT-206"], ["T3"]),
 ("A4", cur(conflict_signals=["SIG1"]), ["XT-207"], ["T4"]),
 ("A5", cur(episode_states=[{"resource_id": "xa-test-app07", "condition_id": "response_time_high", "state": "ONGOING", "blockers": []}]), [], ["T5"]),
 ("A6", cur(candidates=[{"resource_id": "xa-test-db07", "rank": 1, "score": 6}]), ["XT-208"], ["T6"]),
 ("A7", cur(max_severity="CRITICAL"), ["XT-209"], ["T7"]),
 ("A8", cur(), ["XT-210"], []),
 ("A10", cur(max_severity="CRITICAL"), ["XT-211"], ["T7"]),
]
for cid, c, new, exp in cases:
    r = run(c, new)
    check(cid, f"codes {exp}", codes(r) == exp, codes(r))
# every reason starts with its code and says "Calculated by rule", DERIVED
st = material_changes(B, cur(recommendation="call_administrator", tier="C", max_severity="CRITICAL"), ["XT-204"], G)
check("R12.12/R12.23", "statements DERIVED, text starts with code, 'Calculated by rule', cite alert ID", all(s.label.value == "DERIVED" if hasattr(s.label, 'value') else str(s.label) == "DERIVED" for s in st) and all(s.text.split()[0] in ("T1", "T3", "T7") and "Calculated by rule" in s.text and "XT-204" in s.refs for s in st), [s.text[:90] for s in st])
t7 = [s for s in st if s.text.startswith("T7")]
check("R12.23", "T7 reason names its threshold and source", t7 and "RP-GLOBAL v1" in t7[0].text and "1 level" in t7[0].text, t7[0].text if t7 else None)
# R12.2 (c) no new ids, no T5 -> nothing
check("R12.2c", "recommendation+tier+severity changed but no new alert and no T5 -> no trigger", codes(run(cur(recommendation="call_administrator", tier="C", max_severity="CRITICAL"), [])) == [])
# R12.2 (d) / A10 fallback: baseline without alert_ids, XT-211 at 08:59
b_old = {k: v for k, v in B.items() if k != "alert_ids"}
ids, note = new_alert_ids_for(b_old, {"XT-201": datetime(2026,3,10,8,50,tzinfo=timezone.utc), "XT-211": datetime(2026,3,10,8,59,tzinfo=timezone.utc)})
r = compare(b_old, cur(max_severity="CRITICAL"), ids, G)
check("R12.2d", "A10 against B without alert_ids: no trigger and the timestamp-rule statement", codes(r) == [] and "timestamp rule" in note and "no alert_ids" in note, (codes(r), note))
ids2, note2 = new_alert_ids_for(B, {"XT-201": datetime(2026,3,10,8,50,tzinfo=timezone.utc), "XT-211": datetime(2026,3,10,8,59,tzinfo=timezone.utc)})
check("R12.2b", "late XT-211 (08:59 < as_of) counts as new by ID", ids2 == ("XT-211",) and note2 == "", (ids2, note2))
# R12.3
check("R12.3", "NO ACTION -> MONITOR fires; equal does not", codes(run(cur(recommendation="monitor"), ["X"], base=cur(recommendation="no_action"))) == ["T1"] and codes(run(cur(), ["X"])) == [])
# R12.4
c = cur(customer_impact=OBS("XT-205", 9)); bimp = cur(customer_impact=OBS("XT-203", 9))
c2 = copy.deepcopy(bimp); c2["customer_impact"]["observed"].append({"application_id": "TEST-APP-LEDGER", "field": "login_failure_rate", "alert_id": "XT-250", "value": 8})
check("R12.4a", "UNKNOWN -> OBSERVED fires", codes(run(c, ["XT-205"], base=cur(customer_impact={"label": "UNKNOWN", "status": "no_field", "observed": []}))) == ["T2"])
check("R12.4b", "new OBSERVED field on same app fires", codes(run(c2, ["XT-250"], base=bimp)) == ["T2"])
c3 = cur(customer_impact=OBS("XT-237", 13))
check("R12.4c", "same field higher value, impact_step off -> no T2", codes(run(c3, ["XT-237"], base=bimp)) == [])
r = run(cur(customer_impact=OBS("XT-205", 9)), ["XT-205"])
t2 = [t for t in r.triggers if t.code == "T2"]
check("R12.4d", "T2 reason cites alert ID, field, value and threshold (R9.9)", t2 and all(x in t2[0].reason for x in ("XT-205", "txn_failure_rate")) and "9" in t2[0].reason and "5" in t2[0].reason, t2[0].reason if t2 else None)
# A25/A26 impact_step (W7b-2? R12.4 W6e) - record
check("A25", "impact rose 9->13, step 5 -> no T2", codes(run(cur(customer_impact=OBS("XT-237", 13)), ["XT-237"], t=RPX, base=bimp)) == [])
check("A26", "impact rose 9->14, step 5 -> T2", codes(run(cur(customer_impact=OBS("XT-238", 14)), ["XT-238"], t=RPX, base=bimp)) == ["T2"], codes(run(cur(customer_impact=OBS("XT-238", 14)), ["XT-238"], t=RPX, base=bimp)))
# R12.5
check("R12.5", "A->B fires, C->C does not", codes(run(cur(tier="B"), ["X"], base=cur(tier="A"))) == ["T3"] and codes(run(cur(tier="C"), ["X"], base=cur(tier="C"))) == [])
# R12.6
r = run(cur(conflict_signals=["SIG1", "SIG4"]), ["X"], base=cur(conflict_signals=["SIG1"]))
check("R12.6", "{1}->{1,4} fires naming 4; {1}->{1} does not", codes(r) == ["T4"] and "4" in r.triggers[0].reason and "1" not in r.triggers[0].reason.split("signal")[1].split()[0] and codes(run(cur(conflict_signals=["SIG1"]), ["X"], base=cur(conflict_signals=["SIG1"]))) == [], [t.reason for t in r.triggers])
# R12.7
EV = lambda st, bl=(): [{"resource_id": "xa-test-app07", "condition_id": "response_time_high", "state": st, "blockers": list(bl), "episode_id": "EP-2"}]
check("R12.7a", "RV->RV with a new 'not reporting since' blocker fires (no new alert)", codes(run(cur(episode_states=EV("RECOVERY_VALIDATED", [{"label": "UNKNOWN", "text": "apm-agent not reporting since 09:10"}])), [], base=cur(episode_states=EV("RECOVERY_VALIDATED")))) == ["T5"])
check("R12.7b", "DETECTED -> ONGOING does not fire", codes(run(cur(episode_states=EV("ONGOING")), ["X"], base=cur(episode_states=EV("DETECTED")))) == [])
bb = cur(episode_states=[dict(EV("RECOVERY_DETECTED")[0], episode_id="EP-1")])
check("R12.7c", "same (resource, condition) under a changed episode ID still fires", codes(run(cur(episode_states=EV("ONGOING")), [], base=bb)) == ["T5"])
# R12.8
check("R12.8a", "new affected application fires T6", codes(run(cur(affected_applications=["TEST-APP-LEDGER", "TEST-APP-PAY"]), ["X"])) == ["T6"])
check("R12.8b", "TIER2 -> TIER1 fires T6", codes(run(cur(effective_criticality="TIER1"), ["X"])) == ["T6"])
check("R12.10d", "same leader, different score -> nothing", codes(run(cur(candidates=[{"resource_id": "xa-test-app07", "rank": 1, "score": 9}]), ["X"])) == [])
# R12.9
check("R12.9a", "MAJOR -> MAJOR no T7", codes(run(cur(), ["X"])) == [])
check("A22", "MAJOR -> CRITICAL with step 2 fires (floor)", codes(run(cur(max_severity="CRITICAL"), ["X"], t=RPX)) == ["T7"])
check("R12.9b", "step 2: MINOR->MAJOR no; WARNING->MAJOR yes", codes(run(cur(), ["X"], t=RPX, base=cur(max_severity="MINOR"))) == [] and codes(run(cur(), ["X"], t=RPX, base=cur(max_severity="WARNING"))) == ["T7"])
# R12.10 g
check("R12.10g", "lower tier alone -> no code", codes(run(cur(tier="A"), ["X"])) == [])
# A9 / A11 / A12 / A13 with B' (B' = TIER1, tier C)
Bp = cur(effective_criticality="TIER1", tier="C", reference_versions=["catalogue XA-TEST-CAT v4"])
c9 = copy.deepcopy(Bp)
r = run(c9, [], bprime=Bp)
rc = RecordComparison((r,), ())
lines = rc.info_lines()
check("A9", "no trigger; reference line then explained T3 and T6 lines", codes(r) == [] and lines and lines[0] == "Reference data changed since approval (catalogue XA-TEST-CAT v3 → catalogue XA-TEST-CAT v4)" and any(l.startswith("Changed since approval, explained by the reference-data change") and ": T3 " in l for l in lines) and any(": T6 " in l for l in lines), lines)
r = run(c9, ["XT-213"], bprime=Bp)
check("A11", "repeat + catalogue v4: no trigger (no record), explained T3/T6", codes(r) == [] and sorted({t.code for t in r.explained}) == ["T3", "T6"], (codes(r), [t.code for t in r.explained]))
c12 = cur(recommendation="call_administrator", tier="C", max_severity="CRITICAL", effective_criticality="TIER1", reference_versions=["catalogue XA-TEST-CAT v4"])
r = run(c12, ["XT-214"], bprime=Bp)
check("A12", "T1,T7 trigger; T3,T6 explained", codes(r) == ["T1", "T7"] and sorted({t.code for t in r.explained}) == ["T3", "T6"], (codes(r), [t.code for t in r.explained]))
c13 = cur(candidates=[{"resource_id": "xa-test-db07", "rank": 1}], effective_criticality="TIER1", tier="C", reference_versions=["catalogue XA-TEST-CAT v4"])
r = run(c13, ["XT-216"], bprime=Bp)
check("A13", "T6 (new leader) creates; explained T3,T6", codes(r) == ["T6"] and sorted({t.code for t in r.explained}) == ["T3", "T6"], (codes(r), [t.code for t in r.explained]))
r = compare(b_old, c13, ["XT-216"], G, None, True)
lines = RecordComparison((r,), ("Re-assessment not possible (older snapshot); reference-change gate applied",)).info_lines()
check("A14", "fallback gate: nothing created; 'possibly due to' lines for T3 and T6", codes(r) == [] and any(l.startswith("T3 changed since approval; possibly due to the reference-data change") for l in lines) and any(l.startswith("T6 changed since approval; possibly due") for l in lines), (codes(r), lines))
check("R12.11", "B' compare twice gives identical result", run(c12, ["XT-214"], bprime=Bp) == run(c12, ["XT-214"], bprime=Bp))
# R12.21 (revised by Abd, dc044e0)
nb = {k: v for k, v in B.items() if k != "episode_states"}
r5 = compare(nb, cur(episode_states=EV("ONGOING")), [], G); r1 = compare(nb, cur(recommendation="call_administrator"), ["XT-204"], G)
l5 = not_comparable_line(list(r5.not_comparable)); l1 = not_comparable_line(list(r1.not_comparable))
check("R12.21a", "no episode_states + A5 -> no trigger, line 'T5, D5'", codes(r5) == [] and l5 == "Not comparable with this approval: T5, D5 (snapshot has no episode_states)", (codes(r5), l5))
check("R12.21b", "same baseline + A1 -> T1 and same line", codes(r1) == ["T1"] and l1 == l5, (codes(r1), l1))
n3 = {k: v for k, v in B.items() if k not in ("episode_states", "customer_impact", "conflict_signals")}
l3 = not_comparable_line(list(compare(n3, cur(), ["X"], G).not_comparable))
check("R12.21c", "no three keys -> example line", l3 == "Not comparable with this approval: T2, D2, T4, T5, D5 (snapshot has no customer_impact, conflict_signals, episode_states)", l3)
n4 = {k: v for k, v in n3.items() if k != "alert_index"}
l4 = not_comparable_line(list(compare(n4, cur(), ["X"], G).not_comparable))
check("R12.21e", "four keys missing -> full line", l4 == "Not comparable with this approval: T2, D2, T4, T5, D5, T8 (snapshot has no customer_impact, conflict_signals, episode_states, alert_index)", l4)
n1 = {k: v for k, v in B.items() if k != "alert_index"}
l1i = not_comparable_line(list(compare(n1, cur(), ["X"], G).not_comparable))
check("R12.21f", "only alert_index missing -> T8 line", l1i == "Not comparable with this approval: T8 (snapshot has no alert_index)", l1i)
check("R12.21d", "baseline B (all keys) -> no line", not_comparable_line(list(compare(B, cur(), ["X"], G).not_comparable)) == "", not_comparable_line(list(compare(B, cur(), ["X"], G).not_comparable)))
# T6 edge: baseline without a rank-1 candidate (no leader) -> current leader: fires? (record behaviour)
r = run(cur(candidates=[{"resource_id": "xa-test-app07", "rank": 1}]), ["X"], base=cur(candidates=[]))
print("INFO T6 when the baseline had no candidates and the current has a leader:", [t.reason for t in r.triggers])
# W7b-2 codes (not in W7b-1): record behaviour of A15-A24
for cid, c, new, base, t in [("A15", cur(recommendation="no_action"), ["XT-217"], B, G), ("A16", cur(), ["XT-218"], bimp, G),
                             ("A17", cur(episode_states=EV("RECOVERY_VALIDATED")), [], B, G), ("A18", cur(effective_criticality="TIER3"), ["XT-219"], B, G),
                             ("A19", cur(max_severity="MINOR"), ["XT-220"], B, G)]:
    print(f"INFO {cid} (D code, W7b-2 not built): codes {codes(compare(base, c, new, t))}")
print("FAILS", fails)
