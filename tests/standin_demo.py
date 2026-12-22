"""Run ``cmon.mobile_demo`` with the test-only stand-ins for missing Dev-1 modules.

    PYTHONPATH=src python tests/standin_demo.py --snapshot T1 --country XA

Once Omar's classify/grouping/lifecycle/briefing/review land, this is the same
as ``python -m cmon.mobile_demo``; stand-ins are only installed for missing pieces.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import standins  # noqa: E402

installed = standins.install()
if installed:
    print(f"[test stand-ins installed: {', '.join(installed)}]", file=sys.stderr)

from cmon.mobile_demo import main  # noqa: E402

main(sys.argv[1:])
