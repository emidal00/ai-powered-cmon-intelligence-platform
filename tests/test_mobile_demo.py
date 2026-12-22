"""Mobile banking demonstration: bundle, variants, no-hardcoding proofs, CLI (Tala, Dev-2).

These tests never assert the expected root cause: that is in the QA-only oracle,
which developers do not read. They prove that conclusions come from data:
renaming, shuffling, re-identifying, time-shifting and country-swapping keep
the conclusions; the variants that change the facts change the leader; removing
one event removes exactly its conflict item.

Criteria: R9.7, R8.6 (grep), H-1..H-10 / R4.10 / R10.8 (V-RENAME, V-SHUFFLE, V-IDS,
V-SHIFT, V-SWAP), MB-1.5, MB-G.2, MB-G.3, MB-9.6, MB-9.7, R1.16 (V-NEGATION), R9.9
(V-IMPACT), I-15 load_bundle, sprint-plan section 7 invariants.
"""

from __future__ import annotations

import copy
import io
import json
import random
import re
import socket
import subprocess
import sys
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path

import pytest

from cmon.intelligence import analyse, render_report_text, report_to_dict, situations_view
from cmon.labels import label_rule_problems
from cmon.mobile_scenario import SCENARIO_DIR, apply_variant, load_bundle, variants
from cmon.models import alert_from_dict, heartbeat_from_dict
from cmon.reference import default_reference_root, reference_from_documents

pytestmark = pytest.mark.usefixtures("standin_pipeline")

SRC = Path(__file__).resolve().parents[1] / "src" / "cmon"
REF_ROOT = default_reference_root()


def reports(snapshot="T1", variant="base"):
    b = load_bundle(snapshot, variant)
    return analyse(b.alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)


def main(rep):
    return max(rep.assessments, key=lambda a: (len(a.situation.episode_ids), a.situation.situation_key))


def leader(rep):
    return main(rep).situation.candidates[0].resource_id


def summary(rep, rmap=lambda s: s, amap=lambda s: s):
    """Conclusions without names that legitimately change (hashes, IDs): mapped back through rmap/amap."""
    out = []
    for a in rep.assessments:
        s = a.situation
        out.append((
            amap(s.situation_key.split(":", 1)[1]),
            sorted(rmap(g.resource_id) for g in a.tier_input.groups),
            [(rmap(c.resource_id), c.rank, c.score, c.role,
              sorted(x.code for x in c.conflicting)) for c in s.candidates],
            s.confidence.text.split(":")[0].split(" Margin")[0],
            s.sensitivity is not None,
            a.recommendation.value, str(getattr(a.review_tier, "value", a.review_tier)),
            sorted(x.code for x in a.missing_information),
            a.customer_impact.label.value,
        ))
    return sorted(out)


# --- bundle and invariants --------------------------------------------------------------


def test_i15_load_bundle_snapshots_and_per_country_as_of():
    t1, t2 = load_bundle("T1"), load_bundle("T2")
    assert len(t2.alerts) == 29 and len(t1.alerts) == 21
    assert set(t1.reference) == {"XA", "XB"} and set(t1.as_of) == {"XA", "XB"}
    assert t1.as_of["XA"] < t2.as_of["XA"]
    assert max(a.timestamp for a in t1.alerts) <= t1.as_of["XA"]
    with pytest.raises(ValueError):
        load_bundle("T9")
    with pytest.raises(ValueError):
        load_bundle("T1", "V-NOPE")


def test_heartbeats_file_is_regenerated_identically_by_its_script(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen", SCENARIO_DIR / "generate_heartbeats.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    spec_doc = json.loads((SCENARIO_DIR / "heartbeat_spec.json").read_text())
    assert gen.generate(spec_doc) == json.loads((SCENARIO_DIR / "heartbeats.json").read_text())


@pytest.mark.parametrize("snapshot", ["T1", "T2"])
def test_mb_1_5_every_alert_in_exactly_one_group_and_every_group_in_one_situation(snapshot):
    b = load_bundle(snapshot)
    reps = analyse(b.alerts, b.heartbeats, b.reference, b.as_of)
    ids = [a.alert_id for r in reps.values() for g in r.groups for a in g.alerts]
    assert sorted(ids) == sorted(a.alert_id for a in b.alerts) and len(ids) == len(set(ids))
    for r in reps.values():
        sit_groups = [g for a in r.assessments for g in a.situation.group_ids]
        assert sorted(sit_groups) == sorted(g.group_id for g in r.groups)
        ep_groups = [g for e in r.episodes for g in e.problem_group_ids]
        assert sorted(ep_groups) == sorted(g.group_id for g in r.groups if g.kind == "problem")


@pytest.mark.parametrize("variant", ["base", *variants()])
def test_r3_6_label_rule_holds_for_every_statement_of_every_variant(variant):
    for snapshot in ("T1", "T2"):
        for r in reports(snapshot, variant).values():
            from cmon.intelligence import all_statements
            assert label_rule_problems(all_statements(r)) == []


def test_mb_g_3_each_country_output_contains_only_its_own_alert_ids():
    b = load_bundle("T2")
    reps = analyse(b.alerts, b.heartbeats, b.reference, b.as_of)
    by_country = {c: {a.alert_id for a in b.alerts if a.country == c} for c in reps}
    for c, r in reps.items():
        text = render_report_text(r) + json.dumps(report_to_dict(r))
        for other, ids in by_country.items():
            if other != c:
                assert not any(re.search(rf"\b{re.escape(i)}\b", text) for i in ids)


def test_mb_g_2_running_twice_is_byte_identical():
    assert render_report_text(reports("T2")["XA"]) == render_report_text(reports("T2")["XA"])


# --- R8.6: no scenario literal in src/**/*.py --------------------------------------------


def _scenario_literals():
    alerts = json.loads((SCENARIO_DIR / "alerts.json").read_text())
    lits = set()
    for a in alerts:
        lits |= {a["alert_id"], a["resource_id"], a["title"]}
    for v in variants():
        for a in json.loads((SCENARIO_DIR / "variants" / f"{v}.json").read_text()).get("add_alerts", []):
            lits |= {a["alert_id"], a["resource_id"], a["title"]}
    for f in REF_ROOT.rglob("*.json"):
        doc = json.loads(f.read_text())
        for app in doc.get("applications", []):
            lits |= {app["application_id"], app["name"], app["owner_team"]}
        for comp in doc.get("components", []):
            lits |= {comp["resource_id"]} | ({comp["owner_team"]} if comp["owner_team"] else set())
    return sorted(lits)


def test_r8_6_no_scenario_literal_in_any_python_source():
    lits = _scenario_literals()
    assert len(lits) > 40
    offenders = []
    for py in SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        for lit in lits:
            if lit in text:
                offenders.append((str(py.relative_to(SRC)), lit))
    assert offenders == []


# --- H-9: variants that change the facts change the leader ---------------------------------


@pytest.mark.parametrize("variant", ["V-NET", "V-DB", "V-CAT"])
def test_h_9_variants_that_change_the_true_cause_change_the_leader(variant):
    base = leader(reports("T1")["XA"])
    assert leader(reports("T1", variant)["XA"]) != base


def test_h_10_removing_the_array_health_event_removes_exactly_its_conflict_item():
    base = main(reports("T1")["XA"]).situation
    var = main(reports("T1", "V-NOCONFLICT")["XA"]).situation
    assert [(c.resource_id, c.rank, c.score, c.role) for c in base.candidates] == \
           [(c.resource_id, c.rank, c.score, c.role) for c in var.candidates]
    for cb, cv in zip(base.candidates, var.candidates):
        removed = [s for s in cb.conflicting if s not in cv.conflicting]
        assert all(s.code == "C10" for s in removed)
        assert [s for s in cv.conflicting if s not in cb.conflicting] == []
    assert sum(1 for c in base.candidates for s in c.conflicting if s.code == "C10") == 1
    assert all(s.code != "C10" for c in var.candidates for s in c.conflicting)
    assert any(c.conflicting for c in var.candidates)  # not "none found": other rules still apply


# --- recovery variants (Dev-1 lifecycle decides; here: the report reflects it) -------------


def _episode_on(rep, resource_with_condition_class):
    for e in rep.episodes:
        if e.resource_id == resource_with_condition_class:
            yield e


def test_mb_9_6_v_silent_keeps_the_silent_sources_episode_unconfirmed():
    base, silent = reports("T2")["XA"], reports("T2", "V-SILENT")["XA"]
    changed = [(eb.episode_id, eb.state, es.state) for eb, es in zip(base.episodes, silent.episodes)
               if eb.state != es.state]
    assert changed and all(str(s).endswith("RECOVERY_DETECTED") for _, _, s in changed)
    text = render_report_text(silent)
    assert re.search(r"not reporting since 09:21", text)


def test_mb_9_7_v_recur_returns_the_episode_to_ongoing_with_flap_count_one():
    rep = reports("T2", "V-RECUR")["XA"]
    recur = [e for e in rep.episodes if e.flap_count == 1]
    assert len(recur) == 1 and str(recur[0].state).endswith("ONGOING")


def test_r1_16_v_negation_is_a_critical_problem_not_a_recovery():
    rep = reports("T2", "V-NEGATION")["XA"]
    added = json.loads((SCENARIO_DIR / "variants" / "V-NEGATION.json").read_text())["add_alerts"][0]["alert_id"]
    g = next(g for g in rep.groups if added in g.alert_ids)
    assert g.kind == "problem"
    assert any(s.code == "UNCL" and added in s.refs for a in rep.assessments for s in a.what_happened)


@pytest.mark.parametrize("variant,label", [("V-IMPACT-HI", "OBSERVED"), ("V-IMPACT-LO", "UNKNOWN")])
def test_r9_9_impact_variants(variant, label):
    a = main(reports("T1", variant)["XA"])
    assert a.customer_impact.label.value == label
    assert main(reports("T1")["XA"]).customer_impact.label.value == "UNKNOWN"


def test_v_unhealthy_adds_a_recorded_unhealthy_check():
    rep = reports("T2", "V-UNHEALTHY")["XA"]
    assert any(e.unhealthy_checks for e in rep.episodes)


# --- H-4..H-8: renaming, order, IDs, time shift, country swap -------------------------------


def _raw():
    alerts = json.loads((SCENARIO_DIR / "alerts.json").read_text())
    beats = json.loads((SCENARIO_DIR / "heartbeats.json").read_text())
    snaps = json.loads((SCENARIO_DIR / "snapshots.json").read_text())
    ref = {}
    for c in ("XA", "XB"):
        d = REF_ROOT / c
        ref[c] = {"catalogue": json.loads((d / "catalogue.json").read_text()),
                  "dictionaries": [json.loads(f.read_text()) for f in sorted((d / "dictionaries").glob("*.json"))]
                  if (d / "dictionaries").is_dir() else [],
                  "sources": json.loads((d / "sources.json").read_text()),
                  "policies": json.loads((d / "policies.json").read_text()) if (d / "policies.json").exists() else None}
    glob = json.loads((REF_ROOT / "GLOBAL" / "policies.json").read_text())
    return alerts, beats, snaps, ref, glob


def _walk(obj, fn):
    if isinstance(obj, dict):
        return {fn(k): _walk(v, fn) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v, fn) for v in obj]
    if isinstance(obj, str):
        return fn(obj)
    return obj


def _run(alerts, beats, ref, glob, as_of, cutoff=None):
    A = [alert_from_dict(a) for a in alerts]
    if cutoff is not None:
        A = [a for a in A if a.timestamp <= cutoff]
    H = [heartbeat_from_dict(h) for h in beats]
    R = {c: reference_from_documents(c, catalogue=r["catalogue"], dictionaries=r["dictionaries"], sources=r["sources"],
                                     policies=r["policies"], global_policies=glob) for c, r in ref.items()}
    return analyse(A, H, R, as_of)


def _as_of(snaps, snap, shift=timedelta(0), swap=False):
    from datetime import datetime
    out = {}
    for c, t in snaps[snap]["as_of"].items():
        cc = {"XA": "XB", "XB": "XA"}[c] if swap else c
        out[cc] = datetime.fromisoformat(t.replace("Z", "+00:00")) + shift
    cut = snaps[snap]["cutoff"]
    return out, (datetime.fromisoformat(cut.replace("Z", "+00:00")) + shift if cut else None)


@pytest.mark.parametrize("snap", ["T1", "T2"])
def test_h_4_r4_10_v_rename_same_conclusions_with_names_replaced(snap):
    alerts, beats, snaps, ref, glob = _raw()
    resources = {c["resource_id"] for r in ref.values() for c in r["catalogue"]["components"]} | \
                {a["resource_id"] for a in alerts}
    teams = {x for r in ref.values() for c in r["catalogue"]["components"] + r["catalogue"]["applications"]
             for x in [c["owner_team"]] if x}
    sources = {a["source"] for a in alerts}
    mapping = {r: "zq" + str(i) + "-" + r[::-1] for i, r in enumerate(sorted(resources))}
    mapping |= {t: f"Team {i}" for i, t in enumerate(sorted(teams))}
    mapping |= {s: f"src{i}-tool" for i, s in enumerate(sorted(sources))}
    fn = lambda s: mapping.get(s, s)
    back = {v: k for k, v in mapping.items()}
    as_of, cut = _as_of(snaps, snap)
    base = _run(alerts, beats, ref, glob, as_of, cut)
    ren = _run(_walk(alerts, fn), _walk(beats, fn), _walk(ref, fn), glob, as_of, cut)
    for c in base:
        assert summary(ren[c], rmap=lambda r: back.get(r, r)) == summary(base[c])


@pytest.mark.parametrize("seed", range(5))
def test_h_5_v_shuffle_identical_output(seed):
    b = load_bundle("T2")
    want = {c: render_report_text(r) for c, r in analyse(b.alerts, b.heartbeats, b.reference, b.as_of).items()}
    a, h = list(b.alerts), list(b.heartbeats)
    random.Random(seed).shuffle(a)
    random.Random(seed + 7).shuffle(h)
    got = {c: render_report_text(r) for c, r in analyse(a, h, b.reference, b.as_of).items()}
    assert got == want


def test_h_6_v_ids_only_ids_change():
    alerts, beats, snaps, ref, glob = _raw()
    rng = random.Random(3)
    new_ids = rng.sample(range(10000, 99999), len(alerts))
    idmap = {a["alert_id"]: f"EVT{n}" for a, n in zip(alerts, new_ids)}
    alerts2 = [dict(a, alert_id=idmap[a["alert_id"]]) for a in alerts]
    back = {v: k for k, v in idmap.items()}
    as_of, cut = _as_of(snaps, "T1")
    base = _run(alerts, beats, ref, glob, as_of, cut)
    got = _run(alerts2, beats, ref, glob, as_of, cut)
    for c in base:
        assert summary(got[c], amap=lambda i: back.get(i, i)) == summary(base[c])


@pytest.mark.parametrize("snap", ["T1", "T2"])
def test_h_7_v_shift_across_midnight_same_conclusions(snap):
    from datetime import datetime
    alerts, beats, snaps, ref, glob = _raw()
    shift = timedelta(hours=14, minutes=30)

    def sh(doc):
        d = dict(doc)
        d["timestamp"] = (datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")) + shift).isoformat()
        return d
    as_of, cut = _as_of(snaps, snap)
    as_of2, cut2 = _as_of(snaps, snap, shift)
    base = _run(alerts, beats, ref, glob, as_of, cut)
    got = _run([sh(a) for a in alerts], [sh(h) for h in beats], ref, glob, as_of2, cut2)
    for c in base:
        assert summary(got[c]) == summary(base[c])


@pytest.mark.parametrize("snap", ["T1", "T2"])
def test_h_8_r10_8_v_swap_mirrors_the_results(snap):
    alerts, beats, snaps, ref, glob = _raw()
    sw = lambda s: s.replace("XA", "\0").replace("XB", "XA").replace("\0", "XB")
    as_of, cut = _as_of(snaps, snap)
    as_of2, cut2 = _as_of(snaps, snap, swap=True)
    base = _run(alerts, beats, ref, glob, as_of, cut)
    ref2 = {sw(c): _walk(r, sw) for c, r in ref.items()}
    got = _run(_walk(alerts, sw), _walk(beats, sw), ref2, glob, as_of2, cut2)
    assert sorted(got) == sorted(base)
    for c in base:
        assert summary(got[sw(c)]) == summary(base[c])


# --- demo CLI and no network ----------------------------------------------------------------


def _cli(*args):
    from cmon.mobile_demo import main as demo_main
    buf = io.StringIO()
    with redirect_stdout(buf):
        demo_main(list(args))
    return buf.getvalue()


def test_r9_7_demo_cli_prints_the_nine_headings_per_country(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket, "socket", boom)
    out = _cli("--snapshot", "T1", "--country", "XA")
    for h in ("What happened", "Related events", "Affected applications",
              "Probable root cause candidates (INFERRED, not a verified cause)",
              "Supporting and conflicting evidence", "Recommendation", "Why this recommendation",
              "Missing information", "Recovery"):
        assert f"-- {h}" in out
    assert "country XA" in out and "country XB" not in out


def test_demo_cli_json_and_variant():
    out = json.loads(_cli("--snapshot", "T2", "--country", "XB", "--json"))
    assert out["country"] == "XB" and out["environment"] == "synthetic"
    assert "V-NET" in _cli("--snapshot", "T1", "--country", "XA", "--variant", "V-NET").splitlines()[0]


def test_demo_cli_requires_a_country():
    with pytest.raises(SystemExit):
        _cli("--snapshot", "T1")


def test_situations_view_payload_for_the_web_is_one_country():
    rep = reports("T2")["XA"]
    v = situations_view(rep)
    blob = json.dumps(v)
    assert v["country"] == "XA" and '"XB' not in blob
    assert len(v["situations"]) == len(rep.assessments)


def test_apply_variant_rejects_unknown_alert_ids():
    with pytest.raises(ValueError, match="unknown alert"):
        apply_variant([{"alert_id": "x"}], [], {"variant": "V", "remove_alert_ids": ["y"]})


# --- read-only Situations view in index.html (Dev-2 block only) ------------------------------


def _page():
    return (SRC / "web" / "index.html").read_text(encoding="utf-8")


def test_situations_block_is_delimited_and_renders_only_precomputed_data():
    html = _page()
    assert html.count("<!-- SITUATIONS:BEGIN -->") == 1 and html.count("<!-- SITUATIONS:END -->") == 1
    block = html.split("<!-- SITUATIONS:BEGIN -->")[1].split("<!-- SITUATIONS:END -->")[0]
    assert '<script id="situations-js">' in block and "boot.situations" in block
    # No decision logic in the browser: no severity thresholds, scoring or rule evaluation.
    for word in ("CRITICAL", "MAJOR", "score +", "Rule 1", "fetch(", "XMLHttpRequest"):
        assert word not in block
    assert "</script>" in block and html.index("<!-- SITUATIONS:END -->") < html.index("<footer")


def test_situations_view_embeds_into_the_page_for_one_country():
    from cmon.web.server import render_page
    rep = reports("T1")["XA"]
    page = render_page({"mode": "preview", "dataset": "mobile", "situations": situations_view(rep)})
    boot = json.loads(page.split('<script id="cmon-boot" type="application/json">')[1].split("</script>")[0])
    assert boot["situations"]["country"] == "XA"
    assert len(boot["situations"]["situations"]) == len(rep.assessments)


def test_demo_cli_names_a_missing_dev1_module_instead_of_a_traceback(monkeypatch, capsys):
    import cmon.mobile_demo as md

    def missing(*a, **k):
        raise ModuleNotFoundError("No module named 'cmon.lifecycle'", name="cmon.lifecycle")
    monkeypatch.setattr(md, "run", missing)
    with pytest.raises(SystemExit) as ei:
        md.main(["--snapshot", "T1", "--country", "XA"])
    assert ei.value.code == 2 and "cmon.lifecycle is not installed yet" in capsys.readouterr().err


def test_w8_2_main_xa_t1_situation_shows_eight_link_lines_and_json_keeps_all():
    rep = reports("T1")["XA"]
    a = main(rep)
    assert len(a.situation.episode_ids) == 9
    lines = [s for s in a.related_events if s.code == "LINK"]
    # 22 links: the 23 lines of phase 2 were 22 link lines plus the INFERRED "may be one problem" line.
    assert len(lines) == 8 and len(a.situation.links) == 22
    more = [s.text for s in a.related_events if s.code == "LINKMORE"]
    assert more == ["14 further links between these events (full list in the JSON report)"]
    d = next(s for s in report_to_dict(rep)["situations"] if s["situation_key"] == a.situation.situation_key)
    assert len(d["links"]) == 22


@pytest.mark.parametrize("variant", ["base", *variants()])
def test_w8_fix2_leading_group_ids_are_the_leaders_groups_and_reports_stay_valid(variant):
    from cmon.intelligence import all_statements
    for snapshot in ("T1", "T2"):
        for r in reports(snapshot, variant).values():
            assert label_rule_problems(all_statements(r)) == []
            for a in r.assessments:
                leaders = [c.resource_id for c in a.situation.candidates if c.role == "leading"]
                got = set(a.tier_input.leading_group_ids)
                if not leaders:
                    assert got == set()
                else:
                    assert got and {g.resource_id for g in a.tier_input.groups if g.group_id in got} == set(leaders)


def test_w8_fix2_open_decision_record_button_only_passes_key_and_group_ids():
    block = _page().split("<!-- SITUATIONS:BEGIN -->")[1].split("<!-- SITUATIONS:END -->")[0]
    assert "Open decision record" in block
    assert "window.cmonOpenSituation(btn.dataset.key, JSON.parse(btn.dataset.groups))" in block
    assert block.count("cmonOpenSituation(") == 1 and "fetch(" not in block and "/api/" not in block


@pytest.mark.parametrize("variant", ["base", *variants()])
def test_w8_fix3_snapshots_carry_the_new_keys_and_reports_stay_valid(variant):
    from cmon.intelligence import all_statements, assessment_snapshot
    from cmon.ledger import canonical_json
    for snapshot in ("T1", "T2"):
        for r in reports(snapshot, variant).values():
            assert label_rule_problems(all_statements(r)) == []
            for a in r.assessments:
                snap = assessment_snapshot(a, r.as_of, "rules", r.reference_versions)
                canonical_json(snap)
                assert snap["customer_impact"]["label"] == a.customer_impact.label.value
                assert len(snap["episode_states"]) == len(a.tier_input.episodes)
                assert snap["alert_ids"] == sorted(x.alert_id for g in a.tier_input.groups for x in g.alerts)
                assert snap["conflict_signals"] == sorted({s.code for s in a.tier_reasons
                                                           if s.code.startswith("SIG")})


def test_w10_04_05_situations_block_shows_operator_text_not_internal_names():
    block = _page().split("<!-- SITUATIONS:BEGIN -->")[1].split("<!-- SITUATIONS:END -->")[0]
    assert "s.review_tier_text" in block and "Tier ${" not in block
    assert "s.operator_label" in block


def test_w10_04_cli_report_says_full_review():
    out = _cli("--snapshot", "T1", "--country", "XA")
    assert out.count("Full review") >= 1 and "review tier C" not in out


# --- SD-5 (R15.7): V-OWNER changes the ownership status, nothing else --------------------------


def _contact_lines(rep):
    return [s for s in main(rep).recommendation_explanation if s.code in ("OWNER", "CONTACT")]


@pytest.mark.parametrize("snapshot", ["T1", "T2"])
def test_r15_7_base_contacts_are_all_not_verified_missing(snapshot):
    lines = _contact_lines(reports(snapshot)["XA"])
    assert lines and all("ownership NOT VERIFIED (no verification record in XA-CAT-1)" in s.text for s in lines)
    assert all(s.label.value == "INFERRED" for s in lines if s.code == "CONTACT")
    assert all(s.text.endswith("CMON sends nothing.") for s in lines if s.code == "CONTACT")


def test_r15_7_v_owner_gives_one_verified_and_one_too_old_with_the_same_ranking():
    base, var = main(reports("T1")["XA"]), main(reports("T1", "V-OWNER")["XA"])
    assert [(c.resource_id, c.rank, c.score, c.role) for c in base.situation.candidates] == \
           [(c.resource_id, c.rank, c.score, c.role) for c in var.situation.candidates]
    assert base.recommendation is var.recommendation
    contacts = [s for s in var.recommendation_explanation if s.code == "CONTACT"]
    verified = [s for s in contacts if "ownership VERIFIED (" in s.text]
    too_old = [s for s in contacts if "ownership NOT VERIFIED (verified " in s.text and "maximum 180 days" in s.text]
    missing = [s for s in contacts if "ownership NOT VERIFIED (no verification record in XA-CAT-3)" in s.text]
    assert len(verified) == 1 and len(too_old) == 1 and len(missing) == len(contacts) - 2
    assert "28 days before as_of; XA-CAT-3" in verified[0].text and "400 days before as_of" in too_old[0].text
    assert all(s.label.value == "INFERRED" for s in contacts)


# --- SD-3 (R14.16): demonstration checklist and V-SD3 ----------------------------------------


def test_r14_16_t1_has_no_checklist_and_no_rule_1r():
    for rep in reports("T1").values():
        assert all(a.recovery_checklist is None and a.situation_rule == "" for a in rep.assessments)


def test_r14_16_t2_checklist_keeps_call_with_k3_unknown_for_short_data():
    a = main(reports("T2")["XA"])
    assert a.recommendation.value == "call_administrator" and a.situation_rule == ""
    got = {c.code: c.outcome for c in a.recovery_checklist.checks}
    assert got == {"K0": "FAIL", "K1": "FAIL", "K2": "FAIL", "K3": "UNKNOWN", "K4": "UNKNOWN", "K5": "FAIL",
                   "K6": "UNKNOWN"}
    k3 = a.recovery_checklist.checks[3]
    assert k3.reason.startswith("no data before ") and k3.reason.endswith("UTC; 24 h window not covered")
    assert "18.5 min" in a.recovery_checklist.checks[2].reason
    retained = [s.text for s in a.recommendation_explanation if s.code == "RETAIN"]
    assert [t.split(":")[1].strip() for t in retained] == ["K0 FAIL", "K1 FAIL", "K2 FAIL", "K3 UNKNOWN",
                                                           "K4 UNKNOWN", "K5 FAIL", "K6 UNKNOWN"]


def test_r14_16_v_sd3_gives_monitor_under_rule_1r_with_all_checks_pass():
    rep = reports("T2", "V-SD3")["XA"]
    hits = [a for a in rep.assessments if a.situation_rule == "Rule 1R"]
    assert len(hits) == 1
    a = hits[0]
    assert a.recommendation.value == "monitor" and a.recovery_checklist.all_pass
    assert a.recommendation_explanation[0].text.startswith("MONITOR: recovered CRITICAL, all recovery checks passed")
    assert main(rep).recommendation.value == "call_administrator"  # the main situation still fails its checks


# --- C2 V-ALIAS (sprint-plan 9.10.1, hooks A-1, A-2, A-5) ------------------------------------------


def test_c2_a2_v_alias_joins_the_main_situation_with_the_expected_effects():
    without, with_ = reports("T1", "V-ALIAS-NOFILE")["XA"], reports("T1", "V-ALIAS")["XA"]
    assert len(with_.assessments) == len(without.assessments) - 1
    mw, m = main(without), main(with_)
    assert leader(with_) == leader(without)
    margin = lambda a: a.situation.candidates[0].score - a.situation.candidates[1].score  # noqa: E731
    assert margin(m) == margin(mw) - 1
    db = {c.resource_id: c for c in m.situation.candidates}["mb-db-01"]
    db0 = {c.resource_id: c for c in mw.situation.candidates}["mb-db-01"]
    f5 = lambda c: next(f for f in c.features if f.code == "F5")  # noqa: E731
    assert (f5(db0).points, f5(db).points) == (0, 1) and f5(db).statement.text == "Reported by db-mon and db-perf"
    assert any("; reported as MBDB01 by db-perf (alias XA-ALIAS-1)" in s.text for s in m.what_happened)
    assert any(s.code == "M1" and "MBDB01" in s.text for s in mw.missing_information)
    assert m.recommendation is mw.recommendation
    sit = max(report_to_dict(with_)["situations"], key=lambda s: len(s["episode_ids"]))
    node = next(n for n in sit["dependency_graph"]["nodes"] if n["id"] == "mb-db-01")
    assert node["observed_names"] == [{"source": "db-perf", "name": "MBDB01", "alias_ref": "XA-ALIAS-1"}]


def test_c2_a1_without_alias_file_base_has_no_aliases_line():
    assert not any(v.startswith("aliases") for v in reports("T1")["XA"].reference_versions)


def test_c2_a5_every_alert_in_exactly_one_group_with_and_without_aliases():
    for v in ("V-ALIAS", "V-ALIAS-NOFILE"):
        b = load_bundle("T1", v)
        ids = sorted(a.alert_id for rep in reports("T1", v).values() for g in rep.groups for a in g.alerts)
        assert ids == sorted(a.alert_id for a in b.alerts)


@pytest.mark.parametrize("case", ["base", "V-SD3"])
def test_q_u5_recovery_validated_status_reason_names_recovery_alerts_then_evidence(case):
    """Adam's Q-U5 answer (9.10.2): "Recovery confirmed by evidence: <ids>"; ids = recovery alert IDs, then
    the episode's evidence_refs; refs = those ids, then the policy refs (R1.21)."""
    b = load_bundle("T2", case)
    rep = analyse(b.alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)["XA"]
    eps = {}
    for e in rep.episodes:
        eps.setdefault(e.resource_id, []).append(e)
    seen = 0
    for sit in report_to_dict(rep)["situations"]:
        for n in sit["dependency_graph"]["nodes"]:
            if n.get("status") != "RECOVERY_VALIDATED":
                continue
            seen += 1
            sr = n["status_reason"]
            assert sr["label"] == "DERIVED" and sr["code"] == "GSTATUS"
            prefix = "Recovery confirmed by evidence: "
            assert sr["text"].startswith(prefix)
            ids = sr["text"][len(prefix):].split(", ")
            assert any(ids == list(dict.fromkeys((*e.recovery_alert_ids, *e.evidence_refs)))
                       for e in eps[n["id"]]), (n["id"], ids)
            assert sr["refs"][:len(ids)] == ids
            pol = [r for e in eps[n["id"]] for r in e.policy.policy_refs]
            assert sr["refs"][len(ids):] and all(r in pol for r in sr["refs"][len(ids):])
    assert seen >= 1


def test_w5g_a17_every_mobile_outlook_reads_insufficient_history():
    for case in ("base", *variants()):
        for snap in ("T1", "T2"):
            b = load_bundle(snap, case)
            reps = analyse(b.alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)
            for rep in reps.values():
                for s in report_to_dict(rep)["situations"]:
                    for o in s["forecast"]["recurrence_outlook"]:
                        assert o["status"] == "insufficient_history" and o["probability"] is None, (case, snap)
                        assert o["statement"]["text"].startswith("Forecast, not observed: ")
