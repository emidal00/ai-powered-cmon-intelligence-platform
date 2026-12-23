"""S1-36 scenario isolation (Lara's ISO tests, docs/next-phase/reviews/qa-suite/test_preview_isolation_reconciliation.py,
adopted by Nour). Open defect ISO-1 (docs/next-phase/reviews/qa-preview-iso-rec.md): T1 base and V-IMPACT-HI exports share
'cmon-preview-ledger-<hash of group IDs>'. strict xfail: when Omar's fix lands these XPASS and fail, so remove the marker.
Lara's REC tests are covered by tests/test_s1_qa_reconcile.py (all snapshots, variants and countries)."""
import argparse
import json
import re

import pytest

from cmon.web.server import build, export_preview

ISO_1 = pytest.mark.xfail(strict=True, reason="ISO-1 open: preview storage key ignores snapshot/variant (Omar fixing)")


def _boot(**k):
    d = dict(dataset="mobile", country="XA", snapshot="T1", variant="base", roles=None, seed=42, incidents=40)
    d.update(k)
    store, _ = build(argparse.Namespace(**d))
    html = export_preview(store, d["dataset"], country=d["country"])
    raw = re.search(r'<script id="cmon-boot" type="application/json">(.*?)</script>', html, re.S).group(1)
    return json.loads(raw.replace("<\\/", "</"))


def _group_key(boot):  # what index.html keys the preview ledger on today
    return ",".join(sorted(g["group_id"] for g in boot["state"]["groups"]))


@ISO_1
def test_iso_boot_identifies_the_scenario():
    boot = _boot(variant="V-IMPACT-HI")
    assert boot.get("dataset") == "mobile"
    assert boot.get("snapshot") == "T1" and boot.get("variant") == "V-IMPACT-HI", sorted(boot)


@ISO_1
def test_iso_same_groups_other_scenario_get_other_storage_scope():
    b1, b2 = _boot(variant="base"), _boot(variant="V-IMPACT-HI")
    assert _group_key(b1) == _group_key(b2), "precondition: variants keep group membership"
    scope = lambda b: (b.get("dataset"), b.get("country"), b.get("snapshot"), b.get("variant"), _group_key(b))
    assert scope(b1) != scope(b2), "T1 base and V-IMPACT-HI carry no scenario identity for the storage key"
