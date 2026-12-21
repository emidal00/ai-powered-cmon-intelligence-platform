"""Alert data model, validation, and JSON ingestion."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum, IntEnum
from pathlib import Path
from typing import Any, Iterable

_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


class Category(str, Enum):
    """Technology domain the alert comes from."""

    APPLICATION = "application"
    DATABASE = "database"
    MIDDLEWARE = "middleware"
    NETWORK = "network"
    SERVER = "server"
    STORAGE = "storage"


class Severity(IntEnum):
    """Alert severity; a higher value is more severe."""

    INFO = 1
    WARNING = 2
    MINOR = 3
    MAJOR = 4
    CRITICAL = 5

    @classmethod
    def parse(cls, value: "Severity | str | int") -> "Severity":
        if isinstance(value, Severity):
            return value
        if isinstance(value, int):
            return cls(value)
        try:
            return cls[str(value).strip().upper()]
        except KeyError:
            raise ValueError(f"unknown severity: {value!r}") from None


@dataclass(frozen=True)
class Alert:
    """One operational alert as received from a monitoring source.

    ``timestamp`` must be timezone-aware; it is stored in UTC.
    ``country`` is an ISO-3166 alpha-2 code, stored upper-case.
    ``resource_id`` identifies the affected host, database instance, or service.
    """

    alert_id: str
    timestamp: datetime
    country: str
    resource_id: str
    source: str
    category: Category
    severity: Severity
    title: str
    description: str = ""
    location: str | None = None

    def __post_init__(self) -> None:
        for name in ("alert_id", "resource_id", "source", "title"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

        if not isinstance(self.timestamp, datetime):
            raise TypeError("timestamp must be a datetime")
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))

        country = str(self.country).strip().upper()
        if not _COUNTRY_RE.match(country):
            raise ValueError(f"country must be an ISO-3166 alpha-2 code, got {self.country!r}")
        object.__setattr__(self, "country", country)

        object.__setattr__(self, "category", Category(self.category))
        object.__setattr__(self, "severity", Severity.parse(self.severity))

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "timestamp": self.timestamp.isoformat(),
            "country": self.country,
            "resource_id": self.resource_id,
            "source": self.source,
            "category": self.category.value,
            "severity": self.severity.name.lower(),
            "title": self.title,
            "description": self.description,
            "location": self.location,
        }


def alert_from_dict(data: dict[str, Any]) -> Alert:
    """Build an :class:`Alert` from a JSON-style dict (ISO-8601 timestamp)."""
    ts = data["timestamp"]
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return Alert(
        alert_id=data["alert_id"],
        timestamp=ts,
        country=data["country"],
        resource_id=data["resource_id"],
        source=data["source"],
        category=data["category"],
        severity=data["severity"],
        title=data["title"],
        description=data.get("description", ""),
        location=data.get("location"),
    )


def load_alerts_json(path: str | Path) -> list[Alert]:
    """Load a JSON file containing a list of alert objects."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list of alerts")
    return [alert_from_dict(item) for item in raw]


def alerts_to_json(alerts: Iterable[Alert]) -> str:
    return json.dumps([a.to_dict() for a in alerts], indent=2)
