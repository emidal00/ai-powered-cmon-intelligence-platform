"""Alert data model, validation, and JSON ingestion."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum, IntEnum
from pathlib import Path
from typing import Any, Iterable, Mapping

_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_ATTR_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
MAX_ATTRIBUTES = 32
MAX_ATTRIBUTE_VALUE = 1024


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


class SourceState(str, Enum):
    """State reported by the monitoring source itself (architecture section 3.2).

    OK, RESOLVED, CLEARED and RECOVERED mean the condition has cleared.
    """

    PROBLEM = "PROBLEM"
    OK = "OK"
    RESOLVED = "RESOLVED"
    CLEARED = "CLEARED"
    RECOVERED = "RECOVERED"

    @classmethod
    def parse(cls, value: "SourceState | str | None") -> "SourceState | None":
        """Case-insensitive. ``None`` or a blank string means "no state field"; anything else unknown raises."""
        if value is None or isinstance(value, SourceState):
            return value
        if not isinstance(value, str):
            raise ValueError(f"unknown source state: {value!r}")
        text = value.strip().upper()
        if not text:
            return None
        try:
            return cls(text)
        except ValueError:
            raise ValueError(f"unknown source state: {value!r}") from None

    @property
    def is_clear(self) -> bool:
        return self is not SourceState.PROBLEM


def _normalise_attributes(value: object) -> tuple[tuple[str, str], ...]:
    """Mapping or iterable of (key, value) pairs -> sorted tuple of pairs, validated.

    Keys match ``^[a-z][a-z0-9_]{0,63}$`` and are unique; at most 32 pairs.
    Values are strings (ints and floats from JSON are converted with str()).
    """
    if value is None:
        return ()
    items = list(value.items()) if isinstance(value, Mapping) else list(value)  # type: ignore[arg-type]
    pairs: dict[str, str] = {}
    for item in items:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError("attributes must be (name, value) pairs")
        key, val = item
        if not isinstance(key, str) or not _ATTR_KEY_RE.match(key):
            raise ValueError(f"invalid attribute name: {key!r}")
        if key in pairs:
            raise ValueError(f"duplicate attribute: {key}")
        if isinstance(val, bool) or not isinstance(val, (str, int, float)):
            raise ValueError(f"attribute {key} must be a string or number")
        val = str(val)
        if len(val) > MAX_ATTRIBUTE_VALUE:
            raise ValueError(f"attribute {key} is longer than {MAX_ATTRIBUTE_VALUE} characters")
        pairs[key] = val
    if len(pairs) > MAX_ATTRIBUTES:
        raise ValueError(f"at most {MAX_ATTRIBUTES} attributes are allowed, got {len(pairs)}")
    return tuple(sorted(pairs.items()))


def _require_text(obj: object, *names: str) -> None:
    for name in names:
        value = getattr(obj, name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")


def _utc(value: object) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("timestamp must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc)


def _country(value: object) -> str:
    country = str(value).strip().upper()
    if not _COUNTRY_RE.match(country):
        raise ValueError(f"country must be an ISO-3166 alpha-2 code, got {value!r}")
    return country


def _parse_ts(ts: object) -> object:
    if isinstance(ts, str):
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return ts


@dataclass(frozen=True)
class Alert:
    """One operational alert as received from a monitoring source.

    ``timestamp`` must be timezone-aware; it is stored in UTC.
    ``country`` is an ISO-3166 alpha-2 code, stored upper-case.
    ``resource_id`` identifies the affected host, database instance, or service.
    ``state`` is the source's own state field, if it sends one (``None`` if not).
    ``attributes`` are extra source fields as sorted ``(name, value)`` pairs, for
    example ``("business_txn_failure_rate", "12")``; a mapping is accepted and
    normalised.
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
    state: SourceState | None = None
    attributes: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        _require_text(self, "alert_id", "resource_id", "source", "title")
        object.__setattr__(self, "timestamp", _utc(self.timestamp))
        object.__setattr__(self, "country", _country(self.country))
        object.__setattr__(self, "category", Category(self.category))
        object.__setattr__(self, "severity", Severity.parse(self.severity))
        object.__setattr__(self, "state", SourceState.parse(self.state))
        object.__setattr__(self, "attributes", _normalise_attributes(self.attributes))

    def attribute(self, name: str) -> str | None:
        """The value of attribute ``name``, or ``None`` if the alert does not carry it."""
        return dict(self.attributes).get(name)

    def to_dict(self) -> dict[str, Any]:
        """JSON-style dict. ``state`` and ``attributes`` appear only when set,
        so alerts without them serialise exactly as before."""
        d = self._base_dict()
        if self.state is not None:
            d["state"] = self.state.value
        if self.attributes:
            d["attributes"] = dict(self.attributes)
        return d

    def _base_dict(self) -> dict[str, Any]:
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
    """Build an :class:`Alert` from a JSON-style dict (ISO-8601 timestamp).

    Optional keys: ``state`` (string or null) and ``attributes`` (an object of
    name -> string or number, or a list of [name, value] pairs).
    """
    ts = _parse_ts(data["timestamp"])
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
        state=data.get("state"),
        attributes=data.get("attributes") or (),
    )


def load_alerts_json(path: str | Path) -> list[Alert]:
    """Load a JSON file containing a list of alert objects."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list of alerts")
    return [alert_from_dict(item) for item in raw]


def alerts_to_json(alerts: Iterable[Alert]) -> str:
    return json.dumps([a.to_dict() for a in alerts], indent=2)


@dataclass(frozen=True)
class Heartbeat:
    """A liveness or health report from a monitoring source about one resource.

    ``healthy`` is ``True`` (the check passed), ``False`` (it failed) or
    ``None`` (the source only reports that it is alive). ``condition_id`` is the
    scope of a health check, if it checks one specific condition (QA-D-29);
    ``None`` means a generic check. ``timestamp`` must be timezone-aware and is
    stored in UTC; ``country`` is stored upper-case.
    """

    country: str
    resource_id: str
    source: str
    timestamp: datetime
    healthy: bool | None = None
    condition_id: str | None = None

    def __post_init__(self) -> None:
        _require_text(self, "resource_id", "source")
        object.__setattr__(self, "country", _country(self.country))
        object.__setattr__(self, "timestamp", _utc(self.timestamp))
        if self.healthy is not None and not isinstance(self.healthy, bool):
            raise ValueError("healthy must be true, false or null")
        if self.condition_id is not None and (not isinstance(self.condition_id, str) or not self.condition_id.strip()):
            raise ValueError("condition_id must be a non-empty string or null")

    def to_dict(self) -> dict[str, Any]:
        return {"country": self.country, "resource_id": self.resource_id, "source": self.source,
                "timestamp": self.timestamp.isoformat(), "healthy": self.healthy, "condition_id": self.condition_id}


def heartbeat_from_dict(data: dict[str, Any]) -> Heartbeat:
    return Heartbeat(country=data["country"], resource_id=data["resource_id"], source=data["source"],
                     timestamp=_parse_ts(data["timestamp"]), healthy=data.get("healthy"),
                     condition_id=data.get("condition_id"))


def load_heartbeats_json(path: str | Path) -> list[Heartbeat]:
    """Load a JSON file containing a list of heartbeat objects."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list of heartbeats")
    return [heartbeat_from_dict(item) for item in raw]
