from datetime import datetime, timedelta, timezone

import pytest

from cmon.models import Alert, Category, Severity

T0 = datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc)


@pytest.fixture
def make_alert():
    def _make(alert_id, seconds=0, country="JO", resource_id="jo-amm-db01",
              category=Category.DATABASE, title="Database connection pool exhausted",
              source="infra-monitor", severity=Severity.MAJOR):
        return Alert(
            alert_id=alert_id,
            timestamp=T0 + timedelta(seconds=seconds),
            country=country,
            resource_id=resource_id,
            source=source,
            category=category,
            severity=severity,
            title=title,
        )
    return _make


@pytest.fixture(scope="module")
def standin_pipeline():
    """Install the test-only stand-ins for missing Dev-1 modules for one module, then remove them."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import standins

    installed = standins.install()
    yield installed
    standins.uninstall()
