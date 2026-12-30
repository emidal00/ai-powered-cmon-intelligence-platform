# Runs one of Lara's scripts with IncidentStore.review split into one alert per call (W10d-01).
import runpy, sys
import cmon.workflow as wf
_orig = wf.IncidentStore.review
def review(self, iid, ids, analyst, reviewed=True):
    ids = list(ids)
    if not reviewed or len(ids) <= 1:
        return _orig(self, iid, ids, analyst, reviewed)
    for a in ids:
        r = _orig(self, iid, [a], analyst)
    return r
wf.IncidentStore.review = review
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
