"""CMON alert intelligence core: alert ingestion and duplicate grouping."""

from cmon.grouping import AlertGroup, GroupingConfig, group_alerts
from cmon.models import Alert, Category, Severity, alert_from_dict, load_alerts_json

__all__ = [
    "Alert",
    "AlertGroup",
    "Category",
    "GroupingConfig",
    "Severity",
    "alert_from_dict",
    "group_alerts",
    "load_alerts_json",
]
__version__ = "0.1.0"
