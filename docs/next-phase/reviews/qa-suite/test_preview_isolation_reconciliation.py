"""Lara (QA) for Nour/Omar: Owner observations on the four previews (2026-12-23).
ISO: two exported previews of different scenarios (snapshot/variant/dataset) must not share browser storage.
REC: header counts must reconcile: total groups = problem groups + recovery groups; recommendation counts cover problem
groups only (R1.18) and the header must say so. Both FAIL at b9ca4b3 if the defects are real; move into tests/ when adopted."""
import argparse, json, re, hashlib
import pytest
from cmon.web.server import build, export_preview

def _ns(**k):
    d = dict(dataset="mobile", country="XA", snapshot="T1", variant="base", roles=None, seed=42, incidents=40,
             host="127.0.0.1", port=0, export=None, web_fonts=False); d.update(k); return argparse.Namespace(**d)

def _export(**k):
    store, _ = build(_ns(**k)); c = k.get("country", "XA")
    html = export_preview(store, k.get("dataset", "mobile"), web_fonts=False, country=c)
    boot = json.loads(re.search(r'<script id="cmon-boot" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    return html, boot

def _ledger_key_material(boot):
    """What index.html uses today for 'cmon-preview-ledger-<id>': the sorted group IDs only (index.html LocalEngine)."""
    return ",".join(sorted(g["group_id"] for g in boot["state"]["groups"]))

def test_iso_boot_identifies_the_scenario():
    """The boot must carry dataset, snapshot and variant so the storage key can include them."""
    _, boot = _export(variant="V-IMPACT-HI")
    assert boot.get("dataset") == "mobile"
    assert boot.get("snapshot") == "T1" and boot.get("variant") == "V-IMPACT-HI", sorted(boot)

@pytest.mark.parametrize("a,b", [(dict(variant="base"), dict(variant="V-IMPACT-HI"))])
def test_iso_different_scenarios_have_different_storage_scope(a, b):
    """Same group IDs (variants change attributes, not membership) must still give different storage scopes."""
    _, b1 = _export(**a); _, b2 = _export(**b)
    scope = lambda bt: (bt.get("dataset"), bt.get("country"), bt.get("snapshot"), bt.get("variant"), _ledger_key_material(bt))
    assert scope(b1) != scope(b2) or _ledger_key_material(b1) != _ledger_key_material(b2), \
        "T1 base and V-IMPACT-HI exports share the ledger key material and carry no scenario identity"

@pytest.mark.parametrize("snap,variant", [("T1", "base"), ("T1", "V-IMPACT-HI"), ("T2", "base")])
def test_rec_counts_reconcile(snap, variant):
    _, boot = _export(snapshot=snap, variant=variant)
    G = boot["state"]["groups"]
    prob = [g for g in G if g["kind"] == "problem"]; rec = [g for g in G if g["kind"] == "recovery"]
    assert len(G) == len(prob) + len(rec)
    by = {r: sum(1 for g in prob if g["recommendation"] == r) for r in ("call_administrator", "monitor", "no_action")}
    assert sum(by.values()) == len(prob)          # R1.18: recommendation counts cover problem groups only
    assert all(g["recommendation"] == "no_action" for g in rec)

# The rendered-header check is an e2e test (preview_iso_rec.js): grepping the HTML is hollow (the words occur in code).
