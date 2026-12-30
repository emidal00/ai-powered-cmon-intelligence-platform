"""Runs the plain-Node checks of src/cmon/web/components.js (tests/js/components_test.js) against real
boot payloads: XA T2, XA T2 V-IMPACT-HI and JO shift (generate_dataset(25, seed=7), no KB), as in Nour's
AS-1..AS-14. Skipped when Node is not installed."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from cmon.synthetic import generate_dataset
from cmon.web.portal import PortalData

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_components_js(tmp_path: Path) -> None:
    boots = [PortalData.from_mobile("T2", "base", "XA").boot(),
             PortalData.from_mobile("T2", "V-IMPACT-HI", "XA").boot(),
             PortalData.from_alerts(list(generate_dataset(25, seed=7).alerts), "shift", "JO").boot()]
    files = []
    for i, b in enumerate(boots):
        f = tmp_path / f"boot{i}.json"
        f.write_text(json.dumps(b), encoding="utf-8")
        files.append(str(f))
    script = Path(__file__).parent / "js" / "components_test.js"
    r = subprocess.run([NODE, str(script), *files], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert " passed" in r.stdout
