"""Nour QA: independent oracle for Tala's rule-based assistant (AS-1..AS-14, SAF). Own resolver and question
set; every answer cites resolvable boot fields, uses no stray number, and refuses write, prediction and
cross-country questions. Skips without node or without components.js."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "src" / "cmon" / "web" / "components.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_assistant_oracle(tmp_path):
    if not COMP.exists():
        pytest.skip("components.js not on this branch yet (Tala)")
    from cmon.synthetic import generate_dataset
    from cmon.web.portal import PortalData
    boots = {"xa": PortalData.from_mobile("T2", "base", "XA").boot(),
             "hi": PortalData.from_mobile("T2", "V-IMPACT-HI", "XA").boot(),
             "jo": PortalData.from_alerts(list(generate_dataset(25, seed=7).alerts), "shift", "JO").boot()}
    for k, b in boots.items():
        (tmp_path / f"{k}.json").write_text(json.dumps(b), encoding="utf-8")
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "qa_assistant_oracle.js"), str(COMP), str(tmp_path)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith("ALL OK"), r.stdout[-3000:] + r.stderr
