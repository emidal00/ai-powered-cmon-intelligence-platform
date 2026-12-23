"""Sprint 1 QA (Nour): contract tests from contracts.md v1 §0 and §5, and Abd's S1 criteria.

Each section skips until its module lands (progressive.py, kb.py, intake.py, portal routes).
The frozen-output gate (§0) runs now: existing outputs must stay byte-identical to e23cbd6.
Before regenerating, list changed vs unchanged hashes for Adam:  python tests/test_s1_qa_contracts.py --diff
Regenerate the golden file ONLY with Adam's approval (contracts §0.1):  python tests/test_s1_qa_contracts.py --write
Synthetic data only; no network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

from cmon.intelligence import analyse, report_to_dict
from cmon.mobile_scenario import load_bundle, variants
from cmon.web import server as _server
from cmon.web.server import App, build, export_preview

GOLDEN = Path(__file__).with_name("s1_golden_hashes.json")
METHODS = {"RULE-BASED", "STATISTICAL"}
LABELS = {"OBSERVED", "DERIVED", "INFERRED", "UNKNOWN"}


def _h(obj) -> str:
    data = obj if isinstance(obj, (bytes, str)) else json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def _reports(snapshot="T1", variant="base", shuffle_seed=None, **kw):
    b = load_bundle(snapshot, variant)
    alerts = list(b.alerts)
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(alerts)
    return analyse(alerts, b.heartbeats, reference={**b.reference, **kw.get("reference", {})}, as_of=b.as_of,
                   coverage_start=getattr(b, "coverage_start", None)), b


def frozen_outputs() -> dict[str, str]:
    """Hashes of the outputs contracts §0 freezes: report_to_dict, /api/state, exports, index.html."""
    out = {"index.html": _h((Path(__file__).parents[1] / "src/cmon/web/index.html").read_bytes())}
    for snap in ("T1", "T2"):
        for var in ("base", *variants()):
            try:
                reports, _ = _reports(snap, var)
            except ValueError:
                continue
            for c, r in sorted(reports.items()):
                out[f"report_to_dict/{snap}/{var}/{c}"] = _h(report_to_dict(r))
    for snap in ("T1", "T2"):
        for c in ("XA", "XB"):
            store, others = build(argparse.Namespace(dataset="mobile", country=c, snapshot=snap, variant="base",
                                                     roles=None, seed=42, incidents=40))
            _, state = App(store, "mobile", country=c, other_ids=others).handle("GET", "/api/state", None, {"country": c})
            out[f"api_state/{snap}/{c}"] = _h(state)
            out[f"export/{snap}/{c}"] = _h(export_preview(store, "mobile", country=c))
    return out


# ---- §0: nothing existing changes ------------------------------------------------------------------
def test_existing_outputs_byte_identical():
    want = json.loads(GOLDEN.read_text())
    got = frozen_outputs()
    changed = sorted(k for k in want if got.get(k) != want[k])
    assert not changed, f"contracts §0: existing output changed for {changed[:10]} ({len(changed)} total)"


def test_no_network_or_llm_imports_in_core_and_web():
    src = Path(__file__).parents[1] / "src/cmon"
    banned = ("import requests", "import httpx", "import urllib.request", "from urllib.request", "import socket",
              "openai", "anthropic", "import aiohttp", "http.client")
    hits = [f"{p.relative_to(src)}: {b}" for p in src.rglob("*.py") for b in banned
            if b in p.read_text(encoding="utf-8") and p.name not in {"server.py", "__main__.py"}]
    assert not hits, f"S1-20 network/LLM import: {hits}"


# ---- §1: progressive analysis (Omar) ----------------------------------------------------------------
def _progressive():
    return pytest.importorskip("cmon.progressive", reason="progressive.py not on this branch yet")


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


@pytest.mark.parametrize("snap", ["T1", "T2"])
def test_progressive_contract(snap):
    prog = _progressive()
    reports, b = _reports(snap)
    for c, r in sorted(reports.items()):
        before = _h(report_to_dict(r))
        v = prog.progressive_view(r, b.reference[c])
        assert _h(report_to_dict(r)) == before, "progressive_view changed the report"
        assert v["schema"] == "cmon.progressive/1" and v["country"] == c
        assert set(v) >= {"knowledge", "noise", "overview", "co_occurrence", "recurrence", "missing_knowledge"}
        assert v["knowledge"]["basis"] in {"NONE", "PARTIAL", "FULL"}
        d = report_to_dict(r)
        assert [o["situation_key"] for o in v["overview"]] == [s["situation_key"] for s in d["situations"]]
        groups = {g["group_id"]: g for g in d["groups"]}
        n = v["noise"]
        assert n["problem_groups"] + n["recovery_groups"] == len(groups), "S1-10 groups reconcile"
        assert n["situations"] == len(d["situations"])
        sit_of = {g: s["situation_key"] for s in d["situations"] for g in s["group_ids"]}
        for co in v["co_occurrence"]:
            assert co["linked"] is False, "co-occurrence is never linked"
            assert len({sit_of.get(g) for g in co["group_ids"]}) == len(co["group_ids"]), "co-occurring groups share a situation"
        assert v["co_occurrence"] == sorted(v["co_occurrence"], key=lambda x: (x["first"], x["group_ids"]))
        for o in v["overview"]:
            assert o["recommendation"] in {"CALL", "MONITOR", "NO ACTION"}
            assert o["customer_impact"]["state"] in {"OBSERVED", "UNKNOWN"}
            crit = any(groups[g]["max_severity"] == "critical" for g in o["drill"]["group_ids"])
            if crit:
                assert o["recommendation"] == "CALL", "S1-15 CRITICAL gives CALL"
        for node in _walk(v):
            if "method" in node:
                assert node["method"] in METHODS, f"S1-18 method label {node['method']}"
            if "label" in node and isinstance(node["label"], str) and node["label"].isupper():
                assert node["label"] in LABELS, node["label"]


def test_progressive_no_knowledge_and_shuffle():
    prog = _progressive()
    from cmon.reference import empty_reference
    b = load_bundle("T1")
    none_ref = {c: empty_reference(c) for c in b.reference}
    views = []
    for seed in (None, 1, 2):
        alerts = list(b.alerts)
        if seed is not None:
            random.Random(seed).shuffle(alerts)
        reports = analyse(alerts, b.heartbeats, reference=none_ref, as_of=b.as_of,
                          coverage_start=getattr(b, "coverage_start", None))
        views.append(json.dumps({c: prog.progressive_view(r, none_ref[c]) for c, r in sorted(reports.items())},
                                sort_keys=True))
        for c, r in reports.items():
            v = prog.progressive_view(r, none_ref[c])
            assert v["knowledge"]["basis"] == "NONE"
            ids = [a for g in report_to_dict(r)["groups"] for a in g["alert_ids"]]
            assert len(ids) == len(set(ids)), "S1-12 every alert in exactly one group"
            for o in v["overview"]:
                assert not [a for a in o["affected"] if a["kind"] == "application"], "S1-13 no application without KB"
                assert o["missing_knowledge"], "S1-14 knowledge missing is shown"
    assert views[0] == views[1] == views[2], "S1-19 shuffle-identical"


# ---- §2: Knowledge Base view (Dev-2) ----------------------------------------------------------------
def test_kb_contract():
    kb = pytest.importorskip("cmon.kb", reason="kb.py not on this branch yet")
    b = load_bundle("T1")
    for c, ref in sorted(b.reference.items()):
        v = kb.kb_view(ref)
        assert v["schema"] == "cmon.kb/1"
        for e in v["edges"]:
            assert e["status"] in {"DOCUMENTED", "INFERRED", "MISSING"}, "S1-30 exactly one status"
            assert e["used_by_rules"] is (e["status"] == "DOCUMENTED")
            if e["status"] == "MISSING":
                assert e["to"] is None or e["provenance"]["source"] == "check"
        assert v["edges"] == sorted(v["edges"], key=lambda e: (e["status"], e["from"], e["to"] or "", e["type"] or ""))
        assert [a["application_id"] for a in v["applications"]] == sorted(a["application_id"] for a in v["applications"])
        assert [x["resource_id"] for x in v["components"]] == sorted(x["resource_id"] for x in v["components"])
        cnt = v["counts"]
        assert cnt["documented"] == sum(e["status"] == "DOCUMENTED" for e in v["edges"])
        assert cnt["missing"] == sum(e["status"] == "MISSING" for e in v["edges"])
        assert cnt["inferred"] == sum(e["status"] == "INFERRED" for e in v["edges"]) == 0, "no proposals passed"


# ---- §3: intake dry run (Dev-2) ---------------------------------------------------------------------
def _ref_tree_hash() -> str:
    root = Path(__file__).parents[1] / "src/cmon/reference_data"
    return _h("".join(f"{p}:{_h(p.read_bytes())}" for p in sorted(root.rglob("*")) if p.is_file()))


def test_intake_samples_contract():
    intake = pytest.importorskip("cmon.intake", reason="intake.py not on this branch yet")
    items = intake.intake_samples("XA")["samples"]  # the module function behind GET /api/intake/samples
    assert items, "bundled sample mappings listed"
    before = _ref_tree_hash()
    for s in items:
        m = intake.load_mapping(s["mapping"])
        rows = s.get("rows") or intake.read_rows(s["csv"], "csv")
        rep = intake.dry_run(m, rows, s.get("source_name", "sample"))
        assert rep["schema"] == "cmon.intake-report/1"
        assert rep["rows_read"] == rep["rows_loaded"] + len(rep["rows_refused"]) == len(rows), "S1-22 rows add up"
        assert rep["checks"]["rows_add_up"] is True and rep["checks"]["cross_country_rows"] == 0
        assert len(rep["records_preview"]) <= 20
        shuffled = list(rows)
        random.Random(7).shuffle(shuffled)
        rep2 = intake.dry_run(m, shuffled, s.get("source_name", "sample"))
        strip = lambda r: {k: v for k, v in r.items() if k not in {"records_preview", "rows_refused", "source_sha256"}}
        assert strip(rep2) == strip(rep), "MR-7 shuffled rows give an identical report"
        # MR-6: a row from another country is refused
        if rows and "country" in json.dumps(s["mapping"]):
            foreign = [dict(rows[0], **{k: "XB" for k, v in rows[0].items() if v == "XA"})]
            if foreign[0] != rows[0]:
                r3 = intake.dry_run(m, foreign, "foreign")
                assert r3["rows_loaded"] == 0 and len(r3["rows_refused"]) == 1, "MR-6"
    assert _ref_tree_hash() == before, "S1-26 dry run wrote to reference data"


def _app_xa():
    """XA mobile T1 server app; with Tala's portal data when the branch has build_portal (portal= argument)."""
    args = argparse.Namespace(dataset="mobile", country="XA", snapshot="T1", variant="base",
                              roles=None, seed=42, incidents=40)
    store, others = build(args)
    if hasattr(_server, "build_portal"):
        return App(store, "mobile", country="XA", other_ids=others, portal=_server.build_portal(args, store))
    return App(store, "mobile", country="XA", other_ids=others)


# ---- §4: new routes need ?country= and refuse other countries (Tala / Dev-2 / Omar) -------------------
NEW_GET = ["/api/progressive", "/api/kb", "/api/intake/samples"]


@pytest.mark.parametrize("route", NEW_GET)
def test_new_route_country_scoping(route):
    app = _app_xa()
    status, body = app.handle("GET", route, None, {"country": "XA"})
    if status == 404 and body.get("error") == "not found":
        pytest.skip(f"{route} not on this branch yet")
    assert status == 200, body
    assert "XB" not in json.dumps(body).replace('"XB-', ""), f"{route}: another country's data in the response"
    s_none, _ = app.handle("GET", route, None, {})
    assert s_none in (400, 404), f"{route} without ?country= gave {s_none}"
    s_xb, _ = app.handle("GET", route, None, {"country": "XB"})
    assert s_xb == 404, f"{route}?country=XB gave {s_xb}"


def test_dry_run_request_refusals_and_no_store():
    intake = pytest.importorskip("cmon.intake", reason="intake.py not on this branch yet")
    before = _ref_tree_hash()
    assert intake.dry_run_request({"mapping": {"schema": "cmon.mapping/1"}, "rows": []}, "XA")[0] == 400, \
        "an invalid mapping is a 400 with the mapping error"
    sample = intake.intake_samples("XA")["samples"][0]
    assert intake.dry_run_request({"mapping": sample["mapping"], "rows": sample["rows"]}, "XB")[0] == 400, \
        "another country's mapping refused"
    assert intake.dry_run_request({"mapping": sample["mapping"], "rows": []}, "XA", body_bytes=3_000_000)[0] == 413
    status, rep = intake.dry_run_request({"mapping": sample["mapping"], "rows": sample["rows"]}, "XA")
    assert status == 200 and rep["rows_read"] == len(sample["rows"])
    assert _ref_tree_hash() == before, "S1-26 dry run wrote to reference data"


def test_dry_run_route_country_and_no_state_change():
    app = _app_xa()
    _, st0 = app.handle("GET", "/api/state", None, {"country": "XA"})
    status, body = app.handle("POST", "/api/intake/dry-run", {"mapping": {}, "rows": []}, {"country": "XA"})
    if status == 404:
        pytest.skip("POST /api/intake/dry-run not on this branch yet (Tala)")
    assert status == 400, body
    s_xb, _ = app.handle("POST", "/api/intake/dry-run", {"mapping": {}, "rows": []}, {"country": "XB"})
    assert s_xb == 404
    _, st1 = app.handle("GET", "/api/state", None, {"country": "XA"})
    assert st0 == st1, "dry run changed server state"

if __name__ == "__main__" and "--write" in sys.argv:
    GOLDEN.write_text(json.dumps(frozen_outputs(), indent=1, sort_keys=True) + "\n")
    print("wrote", GOLDEN)

if __name__ == "__main__" and "--diff" in sys.argv:
    want, got = json.loads(GOLDEN.read_text()), frozen_outputs()
    changed = sorted(k for k in want if got.get(k) != want[k])
    for k in changed:
        print("CHANGED", k)
    print(f"{len(changed)} changed, {sum(got.get(k) == want[k] for k in want)} unchanged, "
          f"{len(set(got) - set(want))} new: {sorted(set(got) - set(want))}")
