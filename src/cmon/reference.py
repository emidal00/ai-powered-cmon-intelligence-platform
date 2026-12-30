"""Versioned, country-partitioned reference data (interface I-4).

Loads and validates, with hand-written standard-library checks:

* the application catalogue (``<COUNTRY>/catalogue.json``, schema ``cmon.catalogue/1``,
  docs/next-phase/application-dependency-model.md sections 3 and 4);
* application dictionaries (``<COUNTRY>/dictionaries/*.json``, ``cmon.dictionary/1``,
  docs/next-phase/application-dictionary-schema.md sections 4 and 5);
* the source registry (``<COUNTRY>/sources.json``, ``cmon.sources/1``);
* recovery policies (``GLOBAL/policies.json`` and ``<COUNTRY>/policies.json``,
  ``cmon.policies/1``).

Every load error is a :class:`ReferenceDataError` whose message names the file
and the field. One :class:`ReferenceData` holds one country; every lookup takes a
resource ID only, so a caller cannot ask for "resource X in any country".
Vocabularies are built for every catalogue component at load time, so
dictionary conflicts fail at load, never at run time.

No network, no model: plain JSON files and deterministic rules.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
from typing import Any, Iterable, Mapping

from cmon.models import Category, Severity
from cmon.vocabulary import BASE_VOCABULARY, ConditionDef, Phrase, Vocabulary

# --------------------------------------------------------------------------------------
# Constants from the schemas
# --------------------------------------------------------------------------------------

CRITICALITIES = ("TIER1", "TIER2", "TIER3")
_CRIT_RANK = {"TIER1": 3, "TIER2": 2, "TIER3": 1}
UNKNOWN = "UNKNOWN"

ROLES = ("api_gateway", "microservice", "database", "os_host", "storage_array", "network_switch",
         "load_balancer", "cache", "message_queue", "batch_host", "other")
# ``runs_on`` is added to the schema enum by demonstration-scenario.md section 1.
# C1 label (sprint-plan 9.10.1, "edge classes v1"): a display class per dependency type; no parameters.
EDGE_CLASSES_VERSION = "edge classes v1"
EDGE_CLASS = {"calls": "runtime", "publishes_to": "runtime", "consumes_from": "runtime", "stores_in": "data",
              "hosted_on": "hosting", "runs_on": "hosting", "uses_storage": "storage", "routes_via": "network",
              "load_balanced_by": "network", "authenticates_via": "auth",
              "depends_on": "runtime"}  # the generic dependency (Q4): classed like calls
DEPENDENCY_TYPES = ("calls", "stores_in", "hosted_on", "uses_storage", "routes_via", "load_balanced_by",
                    "publishes_to", "consumes_from", "authenticates_via", "runs_on",
                    # the generic "A needs B" of a dependency list with no type (KB, Q4 ruling): a runtime edge
                    # like calls, not a placement edge; analysis follows every edge type the same way
                    "depends_on")
# Edges that describe placement; a cycle made only of these is impossible (CV6, R8.8 names
# runs_on and stores_in; hosted_on and uses_storage are their schema synonyms).
PHYSICAL_TYPES = frozenset({"hosted_on", "uses_storage", "runs_on", "stores_in"})

CONDITION_CLASSES = ("resource_exhaustion", "resource_saturation", "capacity", "availability",
                     "hardware_fault", "configuration", "connectivity", "replication", "job_failure",
                     "latency", "error_rate", "throughput_backlog", "other")
DEFAULT_CAUSE_HINT = {
    "resource_exhaustion": "cause", "resource_saturation": "cause", "capacity": "cause",
    "availability": "cause", "hardware_fault": "cause", "configuration": "cause",
    "connectivity": "neutral", "replication": "neutral", "job_failure": "neutral",
    "latency": "symptom", "error_rate": "symptom", "throughput_backlog": "symptom", "other": "neutral",
}
CAUSE_HINTS = ("cause", "symptom", "neutral")
IMPACT_COMPARISONS = ("gt", "ge", "lt", "le")

_COUNTRY = re.compile(r"^[A-Z]{2}$")
_WORD = re.compile(r"^[a-z]{1,40}$")
_DICT_ID = re.compile(r"^DICT-[A-Z]{2}-[A-Z0-9-]{1,40}$")
_APP_ID = re.compile(r"^APP-[A-Z]{2}-[A-Z0-9-]{1,40}$")
_SVC_ID = re.compile(r"^BS-[A-Z]{2}-[A-Z0-9-]{1,40}$")
_DC_ID = re.compile(r"^[A-Z]{2}-[A-Z0-9-]{1,20}$")
_ONCALL = re.compile(r"^oncall-[a-z0-9-]{2,60}$")
_CONTACT = re.compile(r"^[a-z0-9-]{3,64}$")
_COND_ID = re.compile(r"^[a-z][a-z0-9_]{2,60}$")
_CODE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
_FIELD = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_POLICY_ID = re.compile(r"^POL-[A-Z0-9-]{1,60}$")
_DIGIT_RUN = re.compile(r"\d{6,}")


class ReferenceDataError(ValueError):
    """A reference file failed validation. The message names the file and the field."""


def _err(file: str, path: str, problem: str) -> ReferenceDataError:
    return ReferenceDataError(f"{file}: {path}: {problem}")


def canonical_hash(doc: Any) -> str:
    """SHA-256 of the canonical JSON (sorted keys, no whitespace)."""
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def short_hash(digest: str) -> str:
    return "sha256:" + digest[:12]


# --------------------------------------------------------------------------------------
# Small checking helpers
# --------------------------------------------------------------------------------------


class _Checker:
    def __init__(self, file: str) -> None:
        self.file = file

    def fail(self, path: str, problem: str) -> ReferenceDataError:
        return _err(self.file, path, problem)

    def obj(self, value: Any, path: str, required: Iterable[str], optional: Iterable[str] = ()) -> dict:
        if not isinstance(value, dict):
            raise self.fail(path, "must be an object")
        required = tuple(required)
        allowed = set(required) | set(optional)
        for key in required:
            if key not in value:
                raise self.fail(f"{path}.{key}" if path else key, "is required")
        for key in value:
            if key not in allowed:
                raise self.fail(f"{path}.{key}" if path else key, "is not allowed")
        return value

    def string(self, value: Any, path: str, pattern: re.Pattern | None = None, *, min_len: int = 1,
               max_len: int | None = None, nullable: bool = False) -> str | None:
        if value is None and nullable:
            return None
        if not isinstance(value, str) or len(value) < min_len:
            raise self.fail(path, "must be a non-empty string" if min_len else "must be a string")
        if max_len is not None and len(value) > max_len:
            raise self.fail(path, f"must be at most {max_len} characters")
        if pattern is not None and not pattern.match(value):
            raise self.fail(path, f"{value!r} does not match {pattern.pattern}")
        return value

    def integer(self, value: Any, path: str, lo: int, hi: int | None = None) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise self.fail(path, "must be an integer")
        if value < lo or (hi is not None and value > hi):
            raise self.fail(path, f"must be between {lo} and {hi}" if hi is not None else f"must be >= {lo}")
        return value

    def boolean(self, value: Any, path: str, nullable: bool = False) -> bool | None:
        if value is None and nullable:
            return None
        if not isinstance(value, bool):
            raise self.fail(path, "must be true or false")
        return value

    def enum(self, value: Any, path: str, allowed: Iterable[str]) -> str:
        allowed = tuple(allowed)
        if value not in allowed:
            raise self.fail(path, f"{value!r} is not one of {', '.join(allowed)}")
        return value

    def array(self, value: Any, path: str, *, unique: bool = False, min_items: int = 0) -> list:
        if not isinstance(value, list):
            raise self.fail(path, "must be an array")
        if len(value) < min_items:
            raise self.fail(path, f"must have at least {min_items} item(s)")
        if unique:
            seen = []
            for item in value:
                if item in seen:
                    raise self.fail(path, f"duplicate item {item!r}")
                seen.append(item)
        return value

    def no_personal_data(self, value: str | None, path: str) -> None:
        if value is None:
            return
        if "@" in value or _DIGIT_RUN.search(value):
            raise self.fail(path, "must not look like personal data (no '@', no runs of 6+ digits)")

    def approval(self, value: Any, path: str = "approval") -> dict:
        from cmon.workflow import same_person  # existing four-eyes name rule

        self.obj(value, path, ("status", "submitted_by", "validated_by", "approved_by", "approved_at", "change_reason"))
        self.enum(value["status"], f"{path}.status", ("DRAFT", "APPROVED", "RETIRED"))
        for key in ("submitted_by", "validated_by", "approved_by"):
            self.string(value[key], f"{path}.{key}")
        self.string(value["change_reason"], f"{path}.change_reason", max_len=500)
        ts = self.string(value["approved_at"], f"{path}.approved_at")
        try:
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            raise self.fail(f"{path}.approved_at", "must be an ISO-8601 date-time") from None
        if parsed.tzinfo is None:
            raise self.fail(f"{path}.approved_at", "must include a time zone")
        people = [("submitted_by", value["submitted_by"]), ("validated_by", value["validated_by"]),
                  ("approved_by", value["approved_by"])]
        for i in range(3):
            for j in range(i + 1, 3):
                if same_person(people[i][1], people[j][1]):
                    raise self.fail(f"{path}.{people[j][0]}",
                                    f"must be a different person from {people[i][0]} (three distinct people)")
        return value


def _check_status(c: _Checker, doc: dict, allow_draft: bool) -> None:
    status = doc["approval"]["status"]
    if status == "APPROVED" or (status == "DRAFT" and allow_draft):
        return
    raise c.fail("approval.status", f"is {status}; only APPROVED files load")


# --------------------------------------------------------------------------------------
# Catalogue
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ImpactField:
    field: str
    description: str
    threshold: float
    comparison: str  # gt | ge | lt | le

    def exceeds(self, value: float) -> bool:
        return {"gt": value > self.threshold, "ge": value >= self.threshold,
                "lt": value < self.threshold, "le": value <= self.threshold}[self.comparison]

    @property
    def threshold_text(self) -> str:
        sym = {"gt": ">", "ge": ">=", "lt": "<", "le": "<="}[self.comparison]
        return f"{sym} {self.threshold:g}"


def parse_impact_value(text: str | None) -> Decimal | None:
    """Decimal value of an impact attribute, or ``None`` if absent or not a finite number (W5b, 9.2)."""
    if text is None:
        return None
    try:
        v = Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        return None
    return v if v.is_finite() else None


def impact_value_exceeds(value: Decimal, threshold: float, comparison: str) -> bool:
    t = Decimal(str(threshold))
    return {"gt": value > t, "ge": value >= t, "lt": value < t, "le": value <= t}[comparison]


@dataclass(frozen=True)
class Application:
    application_id: str
    name: str
    criticality: str
    customer_facing: bool
    owner_team: str
    oncall_ref: str
    dictionary_id: str | None
    customer_impact_evidence_fields: tuple[ImpactField, ...]


@dataclass(frozen=True)
class BusinessService:
    service_id: str
    name: str
    application_ids: tuple[str, ...]
    customer_facing: bool


@dataclass(frozen=True)
class Component:
    resource_id: str
    name: str
    category: Category
    role: str
    data_center: str
    application_ids: tuple[str, ...]
    owner_team: str | None
    oncall_ref: str | None
    monitored_by: tuple[str, ...]
    ownership_verification: "OwnershipVerification | None" = None  # SD-5, optional (R15.1)


@dataclass(frozen=True)
class OwnershipVerification:
    source: str | None
    verified_on: date | None
    verified_by_role: str | None


@dataclass(frozen=True)
class OwnershipStatus:
    """SD-5 ownership status of one component (R15.2-R15.4; texts per sprint-plan 9.7.5 Q13)."""
    status: str  # VERIFIED | NOT VERIFIED | UNKNOWN
    reason: str  # "" | missing | incomplete | too old | date after as_of | no owner | not in catalogue
    basis: str

    @property
    def text(self) -> str:
        return f"ownership {self.status} ({self.basis})"


OWNERSHIP_MAX_AGE = timedelta(days=180)
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def ownership_status(catalogue: "Catalogue | None", resource_id: str, as_of: datetime,
                     max_age: timedelta = OWNERSHIP_MAX_AGE) -> OwnershipStatus:
    """VERIFIED when owner_team, source and verified_on are present and verified_on is at most ``max_age``
    before the UTC date of ``as_of``; NOT VERIFIED with one reason otherwise; UNKNOWN without an owner."""
    comp = catalogue.component(resource_id) if catalogue is not None else None
    if comp is None:
        return OwnershipStatus("UNKNOWN", "not in catalogue", "component not in the catalogue")
    cref = catalogue.ref
    if not comp.owner_team:
        return OwnershipStatus("UNKNOWN", "no owner", f"no owner_team in {cref}")
    v = comp.ownership_verification
    if v is None:
        return OwnershipStatus("NOT VERIFIED", "missing", f"no verification record in {cref}")
    if not v.source or v.verified_on is None:
        missing = " and ".join(n for n, x in (("source", v.source), ("verified_on", v.verified_on)) if not x)
        return OwnershipStatus("NOT VERIFIED", "incomplete", f"verification record incomplete: {missing} missing; {cref}")
    today = as_of.astimezone(timezone.utc).date()
    day = v.verified_on.isoformat()
    if v.verified_on > today:
        return OwnershipStatus("NOT VERIFIED", "date after as_of", f"verification date {day} is after as_of; {cref}")
    age = (today - v.verified_on).days
    if age > max_age.days:
        return OwnershipStatus("NOT VERIFIED", "too old",
                               f"verified {day}, {age} days before as_of; maximum {max_age.days} days; {cref}")
    by = f" by {v.verified_by_role}" if v.verified_by_role else ""
    return OwnershipStatus("VERIFIED", "", f"source {v.source}, verified {day}{by}, {age} days before as_of; {cref}")


@dataclass(frozen=True, order=True)
class Dependency:
    """``from_id`` depends on ``to_id`` (consumer -> provider)."""

    from_id: str
    to_id: str
    type: str

    def render(self) -> str:
        return f"{self.from_id} -[{self.type}]-> {self.to_id}"


def render_path(path: Iterable[Dependency]) -> str:
    return ", ".join(d.render() for d in path)


class Catalogue:
    """One country's application catalogue; immutable after construction."""

    def __init__(self, country: str, version: int, content_hash: str, applications: Iterable[Application],
                 services: Iterable[BusinessService], components: Iterable[Component],
                 dependencies: Iterable[Dependency], data_centers: Mapping[str, str]) -> None:
        self.country = country
        self.version = version
        self.content_hash = content_hash
        self._apps = MappingProxyType({a.application_id: a for a in applications})
        self._services = tuple(sorted(services, key=lambda s: s.service_id))
        self._components = MappingProxyType({c.resource_id: c for c in components})
        self._deps = tuple(sorted(dependencies))
        self.data_centers = MappingProxyType(dict(data_centers))
        out: dict[str, list[Dependency]] = {r: [] for r in self._components}
        inc: dict[str, list[Dependency]] = {r: [] for r in self._components}
        for d in self._deps:
            out[d.from_id].append(d)
            inc[d.to_id].append(d)
        self._out = {k: tuple(sorted(v, key=lambda d: (d.to_id, d.type))) for k, v in out.items()}
        self._in = {k: tuple(sorted(v, key=lambda d: (d.from_id, d.type))) for k, v in inc.items()}
        self._tp: dict[str, frozenset[str]] = {}
        self._td: dict[str, frozenset[str]] = {}
        self._cycles = _strongly_connected(sorted(self._components), self._out)
        self._scc_of = {m: scc for scc in self._cycles for m in scc}

    @property
    def ref(self) -> str:
        return f"{self.country}-CAT-{self.version}"

    @property
    def version_line(self) -> str:
        return f"{self.ref} ({short_hash(self.content_hash)})"

    # --- lookups -----------------------------------------------------------------------
    def component(self, resource_id: str) -> Component | None:
        return self._components.get(resource_id)

    def components(self) -> tuple[Component, ...]:
        return tuple(self._components[k] for k in sorted(self._components))

    def application(self, application_id: str) -> Application | None:
        return self._apps.get(application_id)

    def applications(self) -> tuple[Application, ...]:
        return tuple(self._apps[k] for k in sorted(self._apps))

    def services(self) -> tuple[BusinessService, ...]:
        return self._services

    def dependencies(self) -> tuple[Dependency, ...]:
        return self._deps

    def applications_of(self, resource_id: str) -> tuple[Application, ...]:
        comp = self._components.get(resource_id)
        if comp is None:
            return ()
        return tuple(self._apps[a] for a in sorted(comp.application_ids))

    def criticality_of(self, resource_id: str) -> str:
        return _max_criticality(a.criticality for a in self.applications_of(resource_id))

    def providers(self, resource_id: str) -> tuple[Dependency, ...]:
        return self._out.get(resource_id, ())

    def dependants(self, resource_id: str) -> tuple[Dependency, ...]:
        return self._in.get(resource_id, ())

    def transitive_providers(self, resource_id: str) -> frozenset[str]:
        if resource_id not in self._tp:
            self._tp[resource_id] = self._reach(resource_id, self._out, lambda d: d.to_id)
        return self._tp[resource_id]

    def transitive_dependants(self, resource_id: str) -> frozenset[str]:
        if resource_id not in self._td:
            self._td[resource_id] = self._reach(resource_id, self._in, lambda d: d.from_id)
        return self._td[resource_id]

    @staticmethod
    def _reach(start: str, edges: Mapping[str, tuple[Dependency, ...]], nxt) -> frozenset[str]:
        seen: set[str] = set()
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for d in edges.get(node, ()):
                n = nxt(d)
                if n not in seen:
                    seen.add(n)
                    queue.append(n)
        seen.discard(start)
        return frozenset(seen)

    def path(self, a: str, b: str, max_hops: int) -> tuple[Dependency, ...] | None:
        """Shortest directed path a -> b with at most ``max_hops`` edges.

        Ties go to the lexicographically smallest sequence of resource IDs (BFS
        over sorted neighbours). ``()`` when ``a == b``; ``None`` if there is none.
        """
        if a not in self._components or b not in self._components:
            return None
        if a == b:
            return ()
        prev: dict[str, Dependency] = {}
        frontier = [a]
        seen = {a}
        for _ in range(max_hops):
            nxt_frontier = []
            for node in frontier:  # frontier is kept in lexicographic path order
                for d in self._out.get(node, ()):
                    if d.to_id in seen:
                        continue
                    seen.add(d.to_id)
                    prev[d.to_id] = d
                    nxt_frontier.append(d.to_id)
            if b in seen:
                out = []
                node = b
                while node != a:
                    d = prev[node]
                    out.append(d)
                    node = d.from_id
                return tuple(reversed(out))
            frontier = nxt_frontier
        return None

    def cycles(self) -> tuple[frozenset[str], ...]:
        return self._cycles

    def scc(self, resource_id: str) -> frozenset[str]:
        return self._scc_of.get(resource_id, frozenset({resource_id}))


def _max_criticality(values: Iterable[str]) -> str:
    best = None
    for v in values:
        if v in _CRIT_RANK and (best is None or _CRIT_RANK[v] > _CRIT_RANK[best]):
            best = v
    return best or UNKNOWN


def criticality_rank(value: str) -> int:
    return _CRIT_RANK.get(value, 0)


def _strongly_connected(nodes: list[str], out: Mapping[str, tuple[Dependency, ...]],
                        edge_filter=lambda d: True) -> tuple[frozenset[str], ...]:
    """Tarjan's algorithm (iterative); returns SCCs with >= 2 members, sorted."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    result: list[frozenset[str]] = []
    counter = 0
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter([d.to_id for d in out.get(root, ()) if edge_filter(d)]))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            node, it = work[-1]
            advanced = False
            for nxt in it:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter([d.to_id for d in out.get(nxt, ()) if edge_filter(d)])))
                    advanced = True
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                comp = set()
                while True:
                    m = stack.pop()
                    on_stack.discard(m)
                    comp.add(m)
                    if m == node:
                        break
                if len(comp) > 1:
                    result.append(frozenset(comp))
    return tuple(sorted(result, key=lambda s: sorted(s)))


def parse_catalogue(doc: Any, file: str, country: str, *, allow_draft: bool = False) -> Catalogue:
    c = _Checker(file)
    c.obj(doc, "", ("schema", "country", "version", "approval", "data_centers", "applications",
                    "business_services", "components", "dependencies"))
    if doc["schema"] != "cmon.catalogue/1":
        raise c.fail("schema", "must be 'cmon.catalogue/1'")
    c.string(doc["country"], "country", _COUNTRY)
    if doc["country"] != country:
        raise c.fail("country", f"{doc['country']} does not match {country}")
    version = c.integer(doc["version"], "version", 1)
    c.approval(doc["approval"])
    _check_status(c, doc, allow_draft)

    def same_country(value: str, path: str) -> None:
        parts = value.split("-")
        cc = parts[1] if parts[0] in ("APP", "BS", "DICT") else parts[0]
        if cc != country:
            raise c.fail(path, f"{value} belongs to country {cc}, not {country}")

    dcs: dict[str, str] = {}
    for i, dc in enumerate(c.array(doc["data_centers"], "data_centers")):
        p = f"data_centers[{i}]"
        c.obj(dc, p, ("dc_id", "name"))
        c.string(dc["dc_id"], f"{p}.dc_id", _DC_ID)
        c.string(dc["name"], f"{p}.name")
        same_country(dc["dc_id"], f"{p}.dc_id")
        if dc["dc_id"] in dcs:
            raise c.fail(f"{p}.dc_id", f"duplicate {dc['dc_id']}")
        dcs[dc["dc_id"]] = dc["name"]

    apps: dict[str, Application] = {}
    for i, a in enumerate(c.array(doc["applications"], "applications")):
        p = f"applications[{i}]"
        c.obj(a, p, ("application_id", "name", "criticality", "customer_facing", "owner_team", "oncall_ref",
                     "dictionary_id", "customer_impact_evidence_fields"), ("recovery_policy",))
        aid = c.string(a["application_id"], f"{p}.application_id", _APP_ID)
        same_country(aid, f"{p}.application_id")
        if aid in apps:
            raise c.fail(f"{p}.application_id", f"duplicate {aid}")
        c.string(a["name"], f"{p}.name", max_len=120)
        c.enum(a["criticality"], f"{p}.criticality", CRITICALITIES)
        c.boolean(a["customer_facing"], f"{p}.customer_facing")
        c.string(a["owner_team"], f"{p}.owner_team")
        c.no_personal_data(a["owner_team"], f"{p}.owner_team")
        c.string(a["oncall_ref"], f"{p}.oncall_ref", _ONCALL)
        c.no_personal_data(a["oncall_ref"], f"{p}.oncall_ref")
        dict_id = c.string(a["dictionary_id"], f"{p}.dictionary_id", _DICT_ID, nullable=True)
        if dict_id is not None:
            same_country(dict_id, f"{p}.dictionary_id")
        fields_ = []
        for j, f in enumerate(c.array(a["customer_impact_evidence_fields"], f"{p}.customer_impact_evidence_fields",
                                      unique=True)):
            fp = f"{p}.customer_impact_evidence_fields[{j}]"
            c.obj(f, fp, ("field", "description", "threshold", "comparison"))
            c.string(f["field"], f"{fp}.field", _FIELD)
            c.string(f["description"], f"{fp}.description")
            if isinstance(f["threshold"], bool) or not isinstance(f["threshold"], (int, float)):
                raise c.fail(f"{fp}.threshold", "must be a number")
            c.enum(f["comparison"], f"{fp}.comparison", IMPACT_COMPARISONS)
            fields_.append(ImpactField(f["field"], f["description"], float(f["threshold"]), f["comparison"]))
        apps[aid] = Application(aid, a["name"], a["criticality"], a["customer_facing"], a["owner_team"],
                                a["oncall_ref"], dict_id, tuple(fields_))

    services = []
    seen_svc: set[str] = set()
    for i, s in enumerate(c.array(doc["business_services"], "business_services")):
        p = f"business_services[{i}]"
        c.obj(s, p, ("service_id", "name", "application_ids", "customer_facing"))
        sid = c.string(s["service_id"], f"{p}.service_id", _SVC_ID)
        same_country(sid, f"{p}.service_id")
        if sid in seen_svc:
            raise c.fail(f"{p}.service_id", f"duplicate {sid}")
        seen_svc.add(sid)
        c.string(s["name"], f"{p}.name")
        for j, aid in enumerate(c.array(s["application_ids"], f"{p}.application_ids", unique=True, min_items=1)):
            if aid not in apps:
                raise c.fail(f"{p}.application_ids[{j}]", f"unknown application {aid!r}")
        c.boolean(s["customer_facing"], f"{p}.customer_facing")
        services.append(BusinessService(sid, s["name"], tuple(sorted(s["application_ids"])), s["customer_facing"]))

    comps: dict[str, Component] = {}
    for i, k in enumerate(c.array(doc["components"], "components")):
        p = f"components[{i}]"
        c.obj(k, p, ("resource_id", "name", "category", "role", "data_center", "application_ids", "owner_team",
                     "oncall_ref", "monitored_by"), ("ownership_verification",))
        rid = c.string(k["resource_id"], f"{p}.resource_id", max_len=120)
        if rid in comps:
            raise c.fail(f"{p}.resource_id", f"duplicate component {rid!r}")
        c.string(k["name"], f"{p}.name")
        c.enum(k["category"], f"{p}.category", [x.value for x in Category])
        c.enum(k["role"], f"{p}.role", ROLES)
        c.string(k["data_center"], f"{p}.data_center", min_len=0)
        if k["data_center"] and k["data_center"] not in dcs:
            raise c.fail(f"{p}.data_center", f"unknown data centre {k['data_center']!r}")
        for j, aid in enumerate(c.array(k["application_ids"], f"{p}.application_ids", unique=True)):
            if aid not in apps:
                raise c.fail(f"{p}.application_ids[{j}]", f"unknown application {aid!r}")
        c.string(k["owner_team"], f"{p}.owner_team", nullable=True)
        c.no_personal_data(k["owner_team"], f"{p}.owner_team")
        c.string(k["oncall_ref"], f"{p}.oncall_ref", _ONCALL, nullable=True)
        c.no_personal_data(k["oncall_ref"], f"{p}.oncall_ref")
        for j, s in enumerate(c.array(k["monitored_by"], f"{p}.monitored_by", unique=True)):
            c.string(s, f"{p}.monitored_by[{j}]")
        ver = None
        if "ownership_verification" in k:  # SD-5 (R15.1)
            vp = f"{p}.ownership_verification"
            v = c.obj(k["ownership_verification"], vp, (), ("source", "verified_on", "verified_by_role"))
            src = c.string(v.get("source"), f"{vp}.source", max_len=120, nullable=True)
            role = c.string(v.get("verified_by_role"), f"{vp}.verified_by_role", max_len=120, nullable=True)
            c.no_personal_data(role, f"{vp}.verified_by_role")
            von = None
            if v.get("verified_on") is not None:
                raw = v["verified_on"]
                if not isinstance(raw, str) or not _ISO_DATE.match(raw):
                    raise c.fail(f"{vp}.verified_on", f"{raw!r} is not a date (YYYY-MM-DD)")
                try:
                    von = date.fromisoformat(raw)
                except ValueError:
                    raise c.fail(f"{vp}.verified_on", f"{raw!r} is not a valid date") from None
            ver = OwnershipVerification(src, von, role)
        comps[rid] = Component(rid, k["name"], Category(k["category"]), k["role"], k["data_center"],
                               tuple(sorted(k["application_ids"])), k["owner_team"], k["oncall_ref"],
                               tuple(k["monitored_by"]), ver)

    deps: list[Dependency] = []
    seen_dep: set[tuple[str, str, str]] = set()
    for i, d in enumerate(c.array(doc["dependencies"], "dependencies")):
        p = f"dependencies[{i}]"
        c.obj(d, p, ("from", "to", "type"))
        for end in ("from", "to"):
            c.string(d[end], f"{p}.{end}")
            if d[end] not in comps:
                raise c.fail(f"{p}.{end}", f"unknown component {d[end]!r} (edges must stay inside this "
                                           f"country's catalogue)")
        c.enum(d["type"], f"{p}.type", DEPENDENCY_TYPES)
        if d["from"] == d["to"]:
            raise c.fail(p, f"self-loop on {d['from']!r}")
        key = (d["from"], d["to"], d["type"])
        if key in seen_dep:
            raise c.fail(p, f"duplicate edge {key}")
        seen_dep.add(key)
        deps.append(Dependency(d["from"], d["to"], d["type"]))

    out: dict[str, list[Dependency]] = {r: [] for r in comps}
    for d in deps:
        out[d.from_id].append(d)
    phys = _strongly_connected(sorted(comps), {k: tuple(v) for k, v in out.items()},
                               lambda d: d.type in PHYSICAL_TYPES)
    if phys:
        members = ", ".join(sorted(phys[0]))
        raise c.fail("dependencies", f"cycle made only of physical edges ({', '.join(sorted(PHYSICAL_TYPES))}) "
                                     f"is impossible: {members}")
    return Catalogue(country, version, canonical_hash(doc), apps.values(), services, comps.values(), deps, dcs)


# --------------------------------------------------------------------------------------
# Dictionaries
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Dictionary:
    dictionary_id: str
    country: str
    version: int
    content_hash: str
    synonyms: Mapping[str, str]
    noise_words: frozenset[str]
    problem_phrases: tuple[Phrase, ...]
    recovery_phrases: tuple[Phrase, ...]
    conditions: tuple[ConditionDef, ...]
    file: str
    warnings: tuple[str, ...] = ()

    @property
    def ref(self) -> str:
        return f"{self.dictionary_id} v{self.version}"

    @property
    def version_line(self) -> str:
        return f"{self.ref} ({short_hash(self.content_hash)})"


def _phrase(c: _Checker, value: Any, path: str) -> Phrase:
    c.obj(value, path, ("text", "match"), ("sources",))
    c.string(value["text"], f"{path}.text", max_len=60)
    c.enum(value["match"], f"{path}.match", ("tokens", "prefix"))
    sources = tuple(c.array(value.get("sources", []), f"{path}.sources", unique=True))
    for j, s in enumerate(sources):
        c.string(s, f"{path}.sources[{j}]")
    try:
        return Phrase(value["text"], value["match"], sources)
    except ValueError as exc:  # V6
        raise c.fail(f"{path}.text", str(exc)) from None


def _policy_block(c: _Checker, value: Any, path: str) -> None:
    """Old per-dictionary ``recovery_policy`` block: accepted for schema compatibility, not used.

    v2.1 moved recovery policies into policies.json (dictionary schema, v2.1 amendments).
    """
    c.obj(value, path, (), ("quiet_period_minutes", "expected_reporting_interval_minutes", "confirmation_required",
                            "require_source_liveness", "liveness_exemption_reason"))
    if value.get("require_source_liveness") is False and not value.get("liveness_exemption_reason"):
        raise c.fail(f"{path}.liveness_exemption_reason", "is required when require_source_liveness is false")


def parse_dictionary(doc: Any, file: str, country: str, *, allow_draft: bool = False) -> Dictionary:
    c = _Checker(file)
    c.obj(doc, "", ("schema", "dictionary_id", "country", "version", "owner", "approval", "synonyms", "noise_words",
                    "problem_phrases", "recovery_phrases", "conditions"), ("default_recovery_policy",))
    if doc["schema"] != "cmon.dictionary/1":
        raise c.fail("schema", "must be 'cmon.dictionary/1'")
    did = c.string(doc["dictionary_id"], "dictionary_id", _DICT_ID)
    c.string(doc["country"], "country", _COUNTRY)
    if doc["country"] != country or did.split("-")[1] != country:
        raise c.fail("country", f"{did}: country {doc['country']} does not match {country}")
    version = c.integer(doc["version"], "version", 1)
    c.obj(doc["owner"], "owner", ("team", "contact_ref"))
    c.string(doc["owner"]["team"], "owner.team", max_len=120)
    c.string(doc["owner"]["contact_ref"], "owner.contact_ref", _CONTACT)
    c.approval(doc["approval"])
    _check_status(c, doc, allow_draft)
    ignored_policies: list[str] = []  # sprint-plan 9.3: accepted, ignored, and linted
    if "default_recovery_policy" in doc:
        _policy_block(c, doc["default_recovery_policy"], "default_recovery_policy")
        ignored_policies.append("default_recovery_policy")

    syn = doc["synonyms"]
    if not isinstance(syn, dict):
        raise c.fail("synonyms", "must be an object")
    for k, v in syn.items():
        c.string(k, f"synonyms.{k}", _WORD)
        c.string(v, f"synonyms.{k}", _WORD)
        base = BASE_VOCABULARY.synonyms.get(k)
        if base is not None and base != v:  # R7.8: a dictionary may not change a BASE synonym
            raise c.fail(f"synonyms.{k}", f"changes the BASE synonym {k!r} -> {base!r} to {v!r}")
    noise = c.array(doc["noise_words"], "noise_words", unique=True)
    for j, w in enumerate(noise):
        c.string(w, f"noise_words[{j}]", _WORD)
    problem = tuple(_phrase(c, p, f"problem_phrases[{j}]") for j, p in enumerate(c.array(doc["problem_phrases"],
                                                                                         "problem_phrases")))
    recovery = tuple(_phrase(c, p, f"recovery_phrases[{j}]") for j, p in enumerate(c.array(doc["recovery_phrases"],
                                                                                           "recovery_phrases")))
    merged_syn = {**BASE_VOCABULARY.synonyms, **syn}
    merged_noise = BASE_VOCABULARY.noise_words | frozenset(noise)
    warnings: list[str] = []
    conds: list[ConditionDef] = []
    seen_ids: set[str] = set()
    ref = f"{did} v{version}"
    for i, cd in enumerate(c.array(doc["conditions"], "conditions")):
        p = f"conditions[{i}]"
        c.obj(cd, p, ("condition_id", "name", "condition_class", "match_tokens"),
              ("cause_hint", "codes", "categories", "recovery_policy"))
        cid = c.string(cd["condition_id"], f"{p}.condition_id", _COND_ID)
        if cid in seen_ids:
            raise c.fail(f"{p}.condition_id", f"duplicate condition {cid!r}")
        seen_ids.add(cid)
        c.string(cd["name"], f"{p}.name", max_len=120)
        cls = c.enum(cd["condition_class"], f"{p}.condition_class", CONDITION_CLASSES)
        hint = cd.get("cause_hint")
        if hint is not None:
            c.enum(hint, f"{p}.cause_hint", CAUSE_HINTS)
        default_hint = DEFAULT_CAUSE_HINT[cls]
        patterns = []
        for j, alt in enumerate(c.array(cd["match_tokens"], f"{p}.match_tokens", min_items=1)):
            ap = f"{p}.match_tokens[{j}]"
            c.array(alt, ap, unique=True, min_items=1)
            for t in alt:
                c.string(t, ap, _WORD)
                if t in merged_syn and merged_syn[t] != t:  # V4
                    raise c.fail(ap, f"token {t!r} is a synonym of {merged_syn[t]!r}; use {merged_syn[t]!r}")
                if t in merged_noise:
                    raise c.fail(ap, f"token {t!r} is a noise word and can never match")
            if len(alt) == 1:
                warnings.append(f"{file}: {ap}: single-token match pattern {alt[0]!r} (lint warning)")
            patterns.append(frozenset(alt))
        codes = tuple(c.array(cd.get("codes", []), f"{p}.codes", unique=True))
        for j, code in enumerate(codes):
            c.string(code, f"{p}.codes[{j}]", _CODE)
        cats = c.array(cd.get("categories", []), f"{p}.categories", unique=True)
        for j, cat in enumerate(cats):
            c.enum(cat, f"{p}.categories[{j}]", [x.value for x in Category])
        if "recovery_policy" in cd:
            _policy_block(c, cd["recovery_policy"], f"{p}.recovery_policy")
            ignored_policies.append(f"{p}.recovery_policy")
        conds.append(ConditionDef(
            condition_id=cid, name=cd["name"], condition_class=cls, cause_hint=hint or default_hint,
            match_tokens=tuple(patterns), codes=codes, categories=tuple(Category(x) for x in cats),
            hint_overridden=hint is not None and hint != default_hint, source_ref=ref))
    for path in ignored_policies:
        warnings.append(f"{file}: {path}: recovery_policy in {did} is ignored; policies come from policies.json "
                        f"(lint warning)")
    code_owner: dict[str, str] = {}
    for cd in conds:  # lint: a code shared between conditions (sprint-plan 9.2)
        for code in cd.codes:
            if code in code_owner:
                warnings.append(f"{file}: conditions.{cd.condition_id}.codes: code {code!r} is also used by "
                                f"{code_owner[code]} (lint warning; the lowest condition_id wins)")
            else:
                code_owner[code] = cd.condition_id
    rec_texts = {(p.text, p.match) for p in recovery}
    for j, p in enumerate(problem):  # V8 within the file
        if (p.text, p.match) in rec_texts:
            raise c.fail(f"problem_phrases[{j}]", f"{p.text!r} is also a recovery phrase")
    return Dictionary(did, country, version, canonical_hash(doc), MappingProxyType(dict(syn)), frozenset(noise),
                      problem, recovery, tuple(sorted(conds, key=lambda x: x.condition_id)), file, tuple(warnings))


def merge_vocabulary(dictionaries: Iterable[Dictionary]) -> Vocabulary:
    """BASE, then the given dictionaries in the given order (callers pass ascending application ID).

    Conflicts raise :class:`ReferenceDataError` naming both files (schema section 2).
    """
    dictionaries = list(dictionaries)
    if not dictionaries:
        return BASE_VOCABULARY
    synonyms = dict(BASE_VOCABULARY.synonyms)
    syn_from: dict[str, str] = {}
    noise = set(BASE_VOCABULARY.noise_words)
    rec = list(BASE_VOCABULARY.recovery_phrases)
    prob = list(BASE_VOCABULARY.problem_phrases)
    conds: dict[str, ConditionDef] = {}
    cond_from: dict[str, str] = {}
    provenance = list(BASE_VOCABULARY.provenance)
    seen_dicts: set[str] = set()
    for d in dictionaries:
        if d.dictionary_id in seen_dicts:
            continue
        seen_dicts.add(d.dictionary_id)
        provenance.append(f"{d.ref} {short_hash(d.content_hash)}")
        for k, v in d.synonyms.items():
            if k in syn_from and synonyms[k] != v:
                raise ReferenceDataError(f"{d.file}: synonyms.{k}: conflicts with {syn_from[k]} "
                                         f"({k!r} -> {synonyms[k]!r} versus {v!r})")
            synonyms[k] = v
            syn_from.setdefault(k, d.file)
        noise |= d.noise_words
        for p in d.recovery_phrases:
            if p not in rec:
                rec.append(p)
        for p in d.problem_phrases:
            if p not in prob:
                prob.append(p)
        for cd in d.conditions:
            if cd.condition_id in conds:
                other = conds[cd.condition_id]
                same = (other.name, other.condition_class, other.cause_hint, other.match_tokens, other.codes,
                        other.categories) == (cd.name, cd.condition_class, cd.cause_hint, cd.match_tokens,
                                              cd.codes, cd.categories)
                if not same:
                    raise ReferenceDataError(f"{d.file}: conditions.{cd.condition_id}: defined differently in "
                                             f"{cond_from[cd.condition_id]}")
                continue
            conds[cd.condition_id] = cd
            cond_from[cd.condition_id] = d.file
    rec_keys = {(p.text, p.match, p.sources) for p in rec}
    for p in prob:  # V8 across the merged vocabulary
        if (p.text, p.match, p.sources) in rec_keys:
            raise ReferenceDataError(f"{', '.join(d.file for d in dictionaries)}: phrase {p.text!r} is both a "
                                     f"recovery and a problem phrase in the merged vocabulary")
    return Vocabulary(
        synonyms=synonyms, noise_words=frozenset(noise), recovery_phrases=tuple(rec), problem_phrases=tuple(prob),
        negation_phrases=BASE_VOCABULARY.negation_phrases,
        conditions=tuple(sorted(conds.values(), key=lambda x: x.condition_id)),
        has_application_dictionary=True, provenance=tuple(provenance))


# --------------------------------------------------------------------------------------
# Source registry
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceInfo:
    source_id: str
    expected_reporting_interval: timedelta | None
    stateless: bool


@dataclass(frozen=True)
class SourceRegistry:
    country: str
    version: int
    content_hash: str
    sources: Mapping[str, SourceInfo]

    @property
    def ref(self) -> str:
        return f"{self.country}-SRC-{self.version}"

    @property
    def version_line(self) -> str:
        return f"{self.ref} ({short_hash(self.content_hash)})"


def parse_sources(doc: Any, file: str, country: str, *, allow_draft: bool = False) -> SourceRegistry:
    c = _Checker(file)
    c.obj(doc, "", ("schema", "country", "version", "approval", "sources"))
    if doc["schema"] != "cmon.sources/1":
        raise c.fail("schema", "must be 'cmon.sources/1'")
    c.string(doc["country"], "country", _COUNTRY)
    if doc["country"] != country:
        raise c.fail("country", f"{doc['country']} does not match {country}")
    version = c.integer(doc["version"], "version", 1)
    c.approval(doc["approval"])
    _check_status(c, doc, allow_draft)
    out: dict[str, SourceInfo] = {}
    for i, s in enumerate(c.array(doc["sources"], "sources")):
        p = f"sources[{i}]"
        c.obj(s, p, ("source_id", "expected_reporting_interval_minutes", "stateless"))
        sid = c.string(s["source_id"], f"{p}.source_id")
        if sid in out:
            raise c.fail(f"{p}.source_id", f"duplicate source {sid!r}")
        interval = s["expected_reporting_interval_minutes"]
        if interval is not None:  # explicit null = deliberately unknown; anything else must be valid
            c.integer(interval, f"{p}.expected_reporting_interval_minutes", 1, 1440)
        c.boolean(s["stateless"], f"{p}.stateless")
        out[sid] = SourceInfo(sid, timedelta(minutes=interval) if interval is not None else None, s["stateless"])
    return SourceRegistry(country, version, canonical_hash(doc), MappingProxyType(out))


# --------------------------------------------------------------------------------------
# Policies
# --------------------------------------------------------------------------------------

_POLICY_FIELDS = ("quiet_period_minutes", "confirmation_required", "confirmation_min_severity",
                  "generic_check_confirms")
_OPTIONAL_POLICY_FIELDS = ("mandatory_call",)  # SD-3 K6 (R14.10): optional at every level, also in the global policy


@dataclass(frozen=True)
class Policy:
    policy_id: str
    version: int
    level: str  # global | application | condition
    application_id: str | None
    condition_id: str | None
    values: Mapping[str, Any]  # only the fields the policy sets
    content_hash: str

    @property
    def ref(self) -> str:
        return f"{self.policy_id} v{self.version}"


@dataclass(frozen=True)
class MandatoryCall:
    """SD-3 K6: the ``mandatory_call`` flag resolved for one application (condition, application, global)."""
    application_id: str | None  # None for a component with no catalogued application
    value: bool | None  # None when no policy in the chain sets the field
    source: str  # "POL-... vN (level)", or "" when no policy sets it


@dataclass(frozen=True)
class EffectivePolicy:
    quiet_period: timedelta
    confirmation_required: bool
    generic_check_confirms: bool
    policy_refs: tuple[str, ...]
    provenance: tuple[tuple[str, str], ...]

    def source_of(self, field_name: str) -> str:
        return dict(self.provenance).get(field_name, "")


def parse_policies(doc: Any, file: str, scope: str, *, allow_draft: bool = False) -> tuple[Policy, ...]:
    c = _Checker(file)
    c.obj(doc, "", ("schema", "scope", "approval", "policies"))
    if doc["schema"] != "cmon.policies/1":
        raise c.fail("schema", "must be 'cmon.policies/1'")
    if doc["scope"] != scope:
        raise c.fail("scope", f"{doc['scope']!r} does not match {scope!r}")
    c.approval(doc["approval"])
    _check_status(c, doc, allow_draft)
    out = []
    seen: set[str] = set()
    for i, p in enumerate(c.array(doc["policies"], "policies")):
        path = f"policies[{i}]"
        c.obj(p, path, ("policy_id", "version", "level"),
              ("application_id", "condition_id") + _POLICY_FIELDS + _OPTIONAL_POLICY_FIELDS)
        pid = c.string(p["policy_id"], f"{path}.policy_id", _POLICY_ID)
        if pid in seen:
            raise c.fail(f"{path}.policy_id", f"duplicate policy {pid!r}")
        seen.add(pid)
        version = c.integer(p["version"], f"{path}.version", 1)
        level = c.enum(p["level"], f"{path}.level", ("global", "application", "condition"))
        if scope == "GLOBAL":
            if level != "global" or "application_id" in p or "condition_id" in p:
                raise c.fail(f"{path}.level", "the global file holds only global policies, with no country data")
            for f in _POLICY_FIELDS:
                if p.get(f) is None:
                    raise c.fail(f"{path}.{f}", "is required in a global policy")
        else:
            if level == "global":
                raise c.fail(f"{path}.level", "a country file cannot hold a global policy")
            aid = c.string(p.get("application_id"), f"{path}.application_id", _APP_ID)
            if aid.split("-")[1] != scope:
                raise c.fail(f"{path}.application_id", f"{aid} is not in country {scope}")
            if level == "condition":
                c.string(p.get("condition_id"), f"{path}.condition_id", _COND_ID)
            elif "condition_id" in p:
                raise c.fail(f"{path}.condition_id", "only condition-level policies name a condition")
        values: dict[str, Any] = {}
        if p.get("quiet_period_minutes") is not None:
            values["quiet_period_minutes"] = c.integer(p["quiet_period_minutes"], f"{path}.quiet_period_minutes",
                                                       1, 1440)
        for f in ("confirmation_required", "generic_check_confirms", "mandatory_call"):
            if f in p and (f == "mandatory_call" or p[f] is not None):
                values[f] = c.boolean(p[f], f"{path}.{f}")
        if p.get("confirmation_min_severity") is not None:
            sev = c.string(p["confirmation_min_severity"], f"{path}.confirmation_min_severity")
            try:
                values["confirmation_min_severity"] = Severity.parse(sev)
            except (ValueError, KeyError):
                raise c.fail(f"{path}.confirmation_min_severity", f"unknown severity {sev!r}") from None
        out.append(Policy(pid, version, level, p.get("application_id"), p.get("condition_id"),
                          MappingProxyType(values), canonical_hash(p)))
    return tuple(out)



# --------------------------------------------------------------------------------------
# Review profiles (SD-7, sprint-plan 9.7.1): application-specific acknowledgement eligibility
# --------------------------------------------------------------------------------------

_PROFILE_ID = re.compile(r"^RP-[A-Z0-9-]{1,60}$")
_ATTR_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$")
_ACK_FIELDS = ("enabled", "max_severity", "never_class_conditions", "max_class_size", "max_class_span_minutes",
               "require_impact_evidence", "signature_attributes")


@dataclass(frozen=True)
class ReviewProfile:
    """One application review profile; frozen and hashable."""
    profile_id: str
    version: int
    application: str  # application ID, or "*" for RP-GLOBAL
    enabled: bool
    max_severity: Severity
    never_class_conditions: frozenset[str] = frozenset()
    max_class_size: int = 20
    max_class_span_minutes: int = 60
    require_impact_evidence: bool = False
    signature_attributes: tuple[str, ...] = ()
    severity_step: int = 1
    recurrence_count: int = 5
    recurrence_window_minutes: int = 60
    impact_step_items: tuple[tuple[str, str], ...] = ()

    @property
    def ref(self) -> str:
        return f"{self.profile_id} v{self.version}"

    @property
    def impact_step(self) -> dict[str, str]:
        return dict(self.impact_step_items)


# Used when no GLOBAL/review_profiles.json exists: the conservative RP-GLOBAL values of 9.7.1.
DEFAULT_GLOBAL_PROFILE = ReviewProfile("RP-GLOBAL", 1, "*", True, Severity.WARNING)


@dataclass(frozen=True)
class ReviewProfiles:
    """The global profile plus one country's application profiles."""
    global_profile: ReviewProfile
    by_application: Mapping[str, ReviewProfile]
    global_version_line: str | None = None   # "GLOBAL v1 (sha256:...)" when loaded from a file
    country_version_line: str | None = None  # "XA v1 (sha256:...)" when loaded from a file

    def for_application(self, application_id: str) -> ReviewProfile:
        """The application's own profile, otherwise the global profile."""
        return self.by_application.get(application_id, self.global_profile)


def parse_review_profiles(doc: Any, file: str, scope: str, *, catalogue: "Catalogue | None" = None,
                          dictionaries: Mapping[str, "Dictionary"] | None = None,
                          allow_draft: bool = False) -> tuple[tuple[ReviewProfile, ...], tuple[str, ...]]:
    """Validate one review_profiles file (``scope`` is a country code or ``GLOBAL``). Returns (profiles, lint)."""
    c = _Checker(file)
    is_global = scope == "GLOBAL"
    c.obj(doc, "", ("schema", "file", "version", "approved_by_role", "approval", "profiles"), ("country",))
    if doc["schema"] != "cmon.review_profiles/1":
        raise c.fail("schema", "must be 'cmon.review_profiles/1'")
    if doc["file"] != "review_profiles":
        raise c.fail("file", "must be 'review_profiles'")
    if is_global:
        if "country" in doc:
            raise c.fail("country", "the global file holds no country data")
    else:
        if doc.get("country") != scope:
            raise c.fail("country", f"{doc.get('country')!r} does not match {scope!r}")
    version = c.integer(doc["version"], "version", 1)
    c.string(doc["approved_by_role"], "approved_by_role", max_len=120)
    c.no_personal_data(doc["approved_by_role"], "approved_by_role")
    c.approval(doc["approval"])
    _check_status(c, doc, allow_draft)
    apps = {a.application_id: a for a in catalogue.applications()} if catalogue is not None else {}
    dicts = dict(dictionaries or {})
    out: list[ReviewProfile] = []
    lint: list[str] = []
    seen_ids: set[str] = set()
    seen_apps: set[str] = set()
    rows = c.array(doc["profiles"], "profiles", min_items=1 if is_global else 0)
    if is_global and len(rows) != 1:
        raise c.fail("profiles", "the global file holds exactly one profile, RP-GLOBAL")
    for i, row in enumerate(rows):
        p = f"profiles[{i}]"
        c.obj(row, p, ("profile_id", "application", "acknowledgement"), ("follow_up",))
        pid = c.string(row["profile_id"], f"{p}.profile_id", _PROFILE_ID)
        if pid in seen_ids:
            raise c.fail(f"{p}.profile_id", f"duplicate profile {pid!r}")
        seen_ids.add(pid)
        app_id = c.string(row["application"], f"{p}.application")
        if is_global:
            if pid != "RP-GLOBAL" or app_id != "*":
                raise c.fail(f"{p}.profile_id", "the global profile is RP-GLOBAL with application '*'")
        else:
            if app_id == "*" or pid == "RP-GLOBAL":
                raise c.fail(f"{p}.application", "'*' and RP-GLOBAL are only allowed in GLOBAL/review_profiles.json")
            if app_id not in apps:
                raise c.fail(f"{p}.application", f"unknown application {app_id!r} in the {scope} catalogue")
            if app_id in seen_apps:
                raise c.fail(f"{p}.application", f"a second profile for {app_id}")
            seen_apps.add(app_id)
        a = c.obj(row["acknowledgement"], f"{p}.acknowledgement", ("enabled", "max_severity"), _ACK_FIELDS[2:])
        ap = f"{p}.acknowledgement"
        enabled = c.boolean(a["enabled"], f"{ap}.enabled")
        sev_raw = c.string(a["max_severity"], f"{ap}.max_severity")
        if sev_raw.upper() not in ("INFO", "WARNING", "MINOR", "MAJOR"):
            raise c.fail(f"{ap}.max_severity", f"{sev_raw!r} is not one of INFO, WARNING, MINOR, MAJOR "
                                                "(CRITICAL is never class-eligible)")
        max_sev = Severity.parse(sev_raw)
        never = c.array(a.get("never_class_conditions", []), f"{ap}.never_class_conditions", unique=True)
        known_conds: set[str] = set()
        app = apps.get(app_id)
        if app is not None and app.dictionary_id in dicts:
            known_conds = {cd.condition_id for cd in dicts[app.dictionary_id].conditions}
        for j, cid in enumerate(never):
            c.string(cid, f"{ap}.never_class_conditions[{j}]", _COND_ID)
            if not is_global and cid not in known_conds:
                lint.append(f"{file}: {ap}.never_class_conditions[{j}]: condition {cid!r} is not in a dictionary "
                            f"linked to {app_id} (lint warning)")
        size = c.integer(a.get("max_class_size", 20), f"{ap}.max_class_size", 2, 20)
        span = c.integer(a.get("max_class_span_minutes", 60), f"{ap}.max_class_span_minutes", 1, 60)
        req = c.boolean(a.get("require_impact_evidence", False), f"{ap}.require_impact_evidence")
        attrs = c.array(a.get("signature_attributes", []), f"{ap}.signature_attributes", unique=True)
        if len(attrs) > 10:
            raise c.fail(f"{ap}.signature_attributes", "at most 10 attribute names")
        for j, n in enumerate(attrs):
            c.string(n, f"{ap}.signature_attributes[{j}]", _ATTR_NAME)
        fu = c.obj(row.get("follow_up", {}), f"{p}.follow_up", (), ("severity_step", "recurrence", "impact_step"))
        fp = f"{p}.follow_up"
        step = c.integer(fu.get("severity_step", 1), f"{fp}.severity_step", 1, 2)
        rec = c.obj(fu.get("recurrence", {"count": 5, "window_minutes": 60}), f"{fp}.recurrence",
                    ("count", "window_minutes"))
        rcount = c.integer(rec["count"], f"{fp}.recurrence.count", 2, 100)
        rwin = c.integer(rec["window_minutes"], f"{fp}.recurrence.window_minutes", 5, 1440)
        istep = fu.get("impact_step", {})
        if not isinstance(istep, dict):
            raise c.fail(f"{fp}.impact_step", "must be an object")
        fields = {f.field for f in app.customer_impact_evidence_fields} if app is not None else set()
        items = []
        for k in sorted(istep):
            v = istep[k]
            if k not in fields:
                raise c.fail(f"{fp}.impact_step.{k}", f"{k!r} is not an impact field of {app_id}")
            if not isinstance(v, str):
                raise c.fail(f"{fp}.impact_step.{k}", "must be a decimal string")
            try:
                dv = Decimal(v)
            except InvalidOperation:
                raise c.fail(f"{fp}.impact_step.{k}", f"{v!r} is not a decimal") from None
            if not dv.is_finite() or dv <= 0:
                raise c.fail(f"{fp}.impact_step.{k}", f"{v!r} must be a positive decimal")
            items.append((k, v))
        out.append(ReviewProfile(pid, version, app_id, enabled, max_sev, frozenset(never), size, span, req,
                                 tuple(sorted(attrs)), step, rcount, rwin, tuple(items)))
    return tuple(out), tuple(lint)

# --------------------------------------------------------------------------------------
# ReferenceData
# --------------------------------------------------------------------------------------

DEFAULT_GLOBAL_POLICY = Policy(
    policy_id="POL-DEFAULT", version=1, level="global", application_id=None, condition_id=None,
    values=MappingProxyType({"quiet_period_minutes": 15, "confirmation_required": False,
                             "confirmation_min_severity": Severity.CRITICAL, "generic_check_confirms": False}),
    content_hash=canonical_hash({"policy_id": "POL-DEFAULT"}))


class ReferenceData:
    """One country's reference data; immutable. Caches are keyed by ``(country, resource_id)``."""

    def __init__(self, country: str, catalogue: Catalogue | None, dictionaries: Mapping[str, Dictionary],
                 sources: SourceRegistry | None, policies: Iterable[Policy], global_policy: Policy,
                 global_policy_hash: str | None = None, warnings: Iterable[str] = (),
                 review_profiles: ReviewProfiles | None = None, aliases: "AliasTable | None" = None) -> None:
        if not _COUNTRY.match(country):
            raise ReferenceDataError(f"country {country!r} must be two upper-case letters")
        if catalogue is not None and catalogue.country != country:
            raise ReferenceDataError(f"catalogue country {catalogue.country} does not match {country}")
        self.country = country
        self.catalogue = catalogue
        self.dictionaries = MappingProxyType(dict(dictionaries))
        self.sources = sources
        self.global_policy = global_policy
        self._global_hash = global_policy_hash
        self.policies = tuple(sorted(policies, key=lambda p: p.policy_id))
        self.warnings = tuple(warnings)
        self.review_profiles = review_profiles or ReviewProfiles(DEFAULT_GLOBAL_PROFILE, MappingProxyType({}))
        self.aliases = aliases
        self._app_policy: dict[str, Policy] = {}
        self._cond_policy: dict[tuple[str, str], Policy] = {}
        apps = {a.application_id for a in catalogue.applications()} if catalogue else set()
        for p in self.policies:
            where = f"policies.{p.policy_id}"
            if p.application_id not in apps:
                raise ReferenceDataError(f"{country}/policies.json: {where}.application_id: unknown application "
                                         f"{p.application_id!r}")
            if p.level == "application":
                if p.application_id in self._app_policy:
                    raise ReferenceDataError(f"{country}/policies.json: {where}: second application policy for "
                                             f"{p.application_id}")
                self._app_policy[p.application_id] = p
            else:
                key = (p.application_id, p.condition_id)
                if key in self._cond_policy:
                    raise ReferenceDataError(f"{country}/policies.json: {where}: second condition policy for {key}")
                self._cond_policy[key] = p
        self._vocab: dict[tuple[str, str], Vocabulary] = {}
        if catalogue is not None:
            for app in catalogue.applications():
                if app.dictionary_id is not None and app.dictionary_id not in self.dictionaries:
                    raise ReferenceDataError(f"{country}/catalogue.json: applications.{app.application_id}."
                                             f"dictionary_id: no approved dictionary {app.dictionary_id!r} "
                                             f"in {country}")
            for comp in catalogue.components():
                self._vocab[(country, comp.resource_id)] = self._build_vocab(comp.resource_id)
        # A condition policy must name a condition of the application's dictionary.
        for (aid, cid), p in self._cond_policy.items():
            app = catalogue.application(aid) if catalogue else None
            d = self.dictionaries.get(app.dictionary_id) if app and app.dictionary_id else None
            if d is None or cid not in {c.condition_id for c in d.conditions}:
                raise ReferenceDataError(f"{country}/policies.json: policies.{p.policy_id}.condition_id: unknown "
                                         f"condition {cid!r} for {aid}")
        self._crit: dict[tuple[str, str], str] = {}

    # --- vocabulary --------------------------------------------------------------------
    def _build_vocab(self, resource_id: str) -> Vocabulary:
        assert self.catalogue is not None
        dicts = [self.dictionaries[a.dictionary_id] for a in self.catalogue.applications_of(resource_id)
                 if a.dictionary_id is not None]
        return merge_vocabulary(dicts)

    def vocabulary_for(self, resource_id: str) -> Vocabulary:
        base = self._vocab.get((self.country, resource_id), BASE_VOCABULARY)
        extra = getattr(self, "_tool_recovery", ())
        if not extra:  # no Knowledge Base monitoring vocabulary: unchanged
            return base
        key = (self.country, resource_id, "tools")
        hit = self._vocab.get(key)
        if hit is None:
            from dataclasses import replace
            hit = self._vocab[key] = replace(base, recovery_phrases=base.recovery_phrases + extra,
                                             provenance=base.provenance + (self._tool_recovery_ref,))
        return hit

    def add_monitoring(self, tools: Mapping[str, Mapping[str, Any]], ref: str) -> list[str]:
        """Knowledge Base ``monitoring_tool`` vocabulary (``ActiveKB.monitoring_vocabulary()``): each tool's
        ``recovery_terms`` become recovery phrases that apply only to alerts from that tool (``Phrase.sources``).
        Severity maps and metric units are kept on ``self.monitoring`` for display; they change no grouping.
        Returns the terms that could not be used (a phrase is lower-case words only)."""
        phrases, skipped = [], []
        for tool in sorted(tools):
            for term in tools[tool].get("recovery_terms", ()):
                t = " ".join(str(term).lower().split())
                if re.fullmatch(r"[a-z]+(?: [a-z]+)*", t):
                    phrases.append(Phrase(t, "tokens", (tool,)))
                else:
                    skipped.append(f"{tool}: {term!r}")
        self.monitoring = MappingProxyType({k: dict(v) for k, v in sorted(tools.items())})
        self._tool_recovery = tuple(phrases)
        self._tool_recovery_ref = ref
        self._vocab = {k: v for k, v in self._vocab.items() if len(k) == 2}
        return skipped

    def condition(self, resource_id: str, condition_id: str | None) -> ConditionDef | None:
        if condition_id is None:
            return None
        for c in self.vocabulary_for(resource_id).conditions:
            if c.condition_id == condition_id:
                return c
        return None

    # --- sources -----------------------------------------------------------------------
    def source(self, source_id: str) -> SourceInfo | None:
        if self.sources is None:
            return None
        return self.sources.sources.get(source_id)

    # --- policy ------------------------------------------------------------------------
    def resolve_policy(self, resource_id: str, condition_id: str | None, max_severity: Severity) -> EffectivePolicy:
        """Per application: condition policy, then application policy, then global; strictest across apps."""
        apps = self.catalogue.applications_of(resource_id) if self.catalogue else ()
        g = self.global_policy
        chains: list[list[Policy]] = []
        for app in apps:
            chain = []
            if condition_id is not None and (app.application_id, condition_id) in self._cond_policy:
                chain.append(self._cond_policy[(app.application_id, condition_id)])
            if app.application_id in self._app_policy:
                chain.append(self._app_policy[app.application_id])
            chain.append(g)
            chains.append(chain)
        if not chains:
            chains = [[g]]

        def resolve(chain: list[Policy], f: str) -> tuple[Any, Policy]:
            for p in chain:
                if f in p.values:
                    return p.values[f], p
            return g.values[f], g  # pragma: no cover - global defines every field

        refs: list[Policy] = []
        prov: list[tuple[str, str]] = []

        def pick(f: str, better) -> Any:
            best_v, best_p = None, None
            for chain in chains:
                v, p = resolve(chain, f)
                if best_p is None or better(v, best_v):
                    best_v, best_p = v, p
            assert best_p is not None
            if best_p not in refs:
                refs.append(best_p)
            prov.append((f, f"{best_p.ref} ({best_p.level})"))
            return best_v

        quiet = pick("quiet_period_minutes", lambda a, b: a > b)
        flag = pick("confirmation_required", lambda a, b: a and not b)
        min_sev = pick("confirmation_min_severity", lambda a, b: a < b)
        generic = pick("generic_check_confirms", lambda a, b: (not a) and b)
        unmapped = not apps
        required = bool(flag) or max_severity >= min_sev or (unmapped and max_severity >= Severity.MAJOR)
        order = {"condition": 0, "application": 1, "global": 2}
        refs.sort(key=lambda p: (order[p.level], p.policy_id))
        return EffectivePolicy(quiet_period=timedelta(minutes=quiet), confirmation_required=required,
                               generic_check_confirms=bool(generic), policy_refs=tuple(p.ref for p in refs),
                               provenance=tuple(prov))

    def mandatory_call(self, resource_id: str, condition_id: str | None) -> tuple[MandatoryCall, ...]:
        """SD-3 K6 (R14.10): per application of the component, the first policy of the chain condition,
        application, global that sets ``mandatory_call``; one entry with no application when unmapped."""
        apps = self.catalogue.applications_of(resource_id) if self.catalogue else ()
        g = self.global_policy
        out = []
        for app_id in sorted(a.application_id for a in apps) or [None]:
            chain = []
            if app_id is not None:
                if condition_id is not None and (app_id, condition_id) in self._cond_policy:
                    chain.append(self._cond_policy[(app_id, condition_id)])
                if app_id in self._app_policy:
                    chain.append(self._app_policy[app_id])
            if g is not None:
                chain.append(g)
            hit = next((p for p in chain if "mandatory_call" in p.values), None)
            out.append(MandatoryCall(app_id, hit.values["mandatory_call"] if hit else None,
                                     f"{hit.ref} ({hit.level})" if hit else ""))
        return tuple(out)

    # --- criticality -------------------------------------------------------------------
    def effective_criticality(self, resource_id: str) -> str:
        key = (self.country, resource_id)
        if key not in self._crit:
            if self.catalogue is None or self.catalogue.component(resource_id) is None:
                self._crit[key] = UNKNOWN
            else:
                members = {resource_id} | self.catalogue.transitive_dependants(resource_id)
                self._crit[key] = _max_criticality(
                    a.criticality for r in sorted(members) for a in self.catalogue.applications_of(r))
        return self._crit[key]

    def is_mapped(self, resource_id: str) -> bool:
        return self.catalogue is not None and self.catalogue.component(resource_id) is not None

    # --- versions ----------------------------------------------------------------------
    def versions(self) -> tuple[str, ...]:
        out = []
        if self.catalogue is not None:
            out.append(f"catalogue {self.catalogue.version_line}")
        else:
            out.append(f"catalogue none for {self.country}")
        for did in sorted(self.dictionaries):
            out.append(f"dictionary {self.dictionaries[did].version_line}")
        if self.sources is not None:
            out.append(f"sources {self.sources.version_line}")
        g = self.global_policy
        out.append(f"policy {g.ref} ({short_hash(self._global_hash or g.content_hash)})")
        for p in self.policies:
            out.append(f"policy {p.ref} ({short_hash(p.content_hash)})")
        rp = self.review_profiles
        if rp.global_version_line:
            out.append(f"review_profiles {rp.global_version_line}")
        if rp.country_version_line:
            out.append(f"review_profiles {rp.country_version_line}")
        if self.aliases is not None:
            out.append(f"aliases {self.aliases.version_line}")
        out.append(f"vocabulary {BASE_VOCABULARY.provenance[0]}")
        return tuple(out)

    def profile_applications(self, resource_id: str) -> tuple[str, ...]:
        """Applications whose review profiles apply to a component (9.7.1): its own applications plus those of
        its transitive dependants, the set used for effective criticality. Empty when unmapped."""
        cat = self.catalogue
        if cat is None or cat.component(resource_id) is None:
            return ()
        members = {resource_id} | cat.transitive_dependants(resource_id)
        return tuple(sorted({a.application_id for r in members for a in cat.applications_of(r)}))


def reference_from_documents(country: str, *, catalogue: Mapping | None = None,
                             dictionaries: Iterable[Mapping] = (), sources: Mapping | None = None,
                             policies: Mapping | None = None, global_policies: Mapping | None = None,
                             allow_draft: bool = False, names: Mapping[str, str] | None = None,
                             review_profiles: Mapping | None = None,
                             global_review_profiles: Mapping | None = None,
                             aliases: Mapping | None = None) -> ReferenceData:
    """Build one country's :class:`ReferenceData` from parsed JSON documents.

    ``names`` gives display file names for error messages (keys: ``catalogue``,
    ``sources``, ``policies``, ``global``, or a dictionary ID).
    """
    names = dict(names or {})
    cat = parse_catalogue(catalogue, names.get("catalogue", f"{country}/catalogue.json"), country,
                          allow_draft=allow_draft) if catalogue is not None else None
    dicts: dict[str, Dictionary] = {}
    warnings: list[str] = []
    for doc in dictionaries:
        did = doc.get("dictionary_id", "?") if isinstance(doc, Mapping) else "?"
        d = parse_dictionary(doc, names.get(did, f"{country}/dictionaries/{did}.json"), country,
                             allow_draft=allow_draft)
        if d.dictionary_id in dicts:
            raise ReferenceDataError(f"{d.file}: dictionary_id: duplicate {d.dictionary_id}")
        dicts[d.dictionary_id] = d
        warnings.extend(d.warnings)
    src = parse_sources(sources, names.get("sources", f"{country}/sources.json"), country,
                        allow_draft=allow_draft) if sources is not None else None
    pols = parse_policies(policies, names.get("policies", f"{country}/policies.json"), country,
                          allow_draft=allow_draft) if policies is not None else ()
    if global_policies is not None:
        gl = parse_policies(global_policies, names.get("global", "GLOBAL/policies.json"), "GLOBAL",
                            allow_draft=allow_draft)
        if len(gl) != 1:
            raise ReferenceDataError(f"{names.get('global', 'GLOBAL/policies.json')}: policies: exactly one global "
                                     f"policy is required")
        g, ghash = gl[0], gl[0].content_hash
    else:
        g, ghash = DEFAULT_GLOBAL_POLICY, None
    gprof, gline = DEFAULT_GLOBAL_PROFILE, None
    if global_review_profiles is not None:
        (gprof,), lint = parse_review_profiles(global_review_profiles, names.get("global_review_profiles",
                                                                                "GLOBAL/review_profiles.json"),
                                               "GLOBAL", allow_draft=allow_draft)
        gline = f"GLOBAL v{global_review_profiles['version']} ({short_hash(canonical_hash(global_review_profiles))})"
    by_app: dict[str, ReviewProfile] = {}
    cline = None
    if review_profiles is not None:
        profs, lint = parse_review_profiles(review_profiles, names.get("review_profiles",
                                                                       f"{country}/review_profiles.json"),
                                            country, catalogue=cat, dictionaries=dicts, allow_draft=allow_draft)
        warnings.extend(lint)
        by_app = {pr.application: pr for pr in profs}
        cline = f"{country} v{review_profiles['version']} ({short_hash(canonical_hash(review_profiles))})"
    rps = ReviewProfiles(gprof, MappingProxyType(by_app), gline, cline)
    al = parse_aliases(aliases, names.get("aliases", f"{country}/aliases.json"), country, cat,
                       allow_draft=allow_draft) if aliases is not None else None
    return ReferenceData(country, cat, dicts, src, pols, g, ghash, warnings, rps, al)


# --------------------------------------------------------------------------------------
# C2 cross-tool resource aliases (sprint-plan 9.10.1): exact (source, name) -> component
# --------------------------------------------------------------------------------------

ALIAS_ATTR_NAME = "cmon_observed_resource_id"  # alert attribute keys allow [a-z0-9_] only (models.py)
ALIAS_ATTR_REF = "cmon_alias_ref"
RESERVED_ATTR_PREFIX = "cmon_"


@dataclass(frozen=True)
class AliasTable:
    country: str
    version: int
    content_hash: str
    entries: Mapping[tuple[str, str], str]  # (source, name) -> resource_id

    @property
    def ref(self) -> str:
        return f"{self.country}-ALIAS-{self.version}"

    @property
    def version_line(self) -> str:
        return f"{self.ref} ({short_hash(self.content_hash)})"


def parse_aliases(doc: Any, file: str, country: str, catalogue: "Catalogue | None", *,
                  allow_draft: bool = False) -> AliasTable:
    """``cmon.aliases/1``: approved per-country table; each failure names the file and the field."""
    c = _Checker(file)
    c.obj(doc, "", ("schema", "country", "version", "approval", "aliases"))
    if doc["schema"] != "cmon.aliases/1":
        raise c.fail("schema", "must be 'cmon.aliases/1'")
    if c.string(doc["country"], "country", _COUNTRY) != country:
        raise c.fail("country", f"{doc['country']!r} does not match {country!r}")
    version = c.integer(doc["version"], "version", 1)
    c.approval(doc["approval"])
    _check_status(c, doc, allow_draft)
    ids = {k.resource_id for k in catalogue.components()} if catalogue is not None else set()
    entries: dict[tuple[str, str], str] = {}
    for i, a in enumerate(c.array(doc["aliases"], "aliases")):
        p = f"aliases[{i}]"
        c.obj(a, p, ("source", "name", "resource_id"), ("note",))
        src = c.string(a["source"], f"{p}.source", max_len=120)
        if any(ch in src for ch in "*?"):
            raise c.fail(f"{p}.source", "no wildcard allowed")
        name = c.string(a["name"], f"{p}.name", max_len=120)
        c.no_personal_data(name, f"{p}.name")
        rid = c.string(a["resource_id"], f"{p}.resource_id")
        if rid not in ids:
            raise c.fail(f"{p}.resource_id", f"{rid!r} is not a component of the {country} catalogue")
        if name in ids:
            raise c.fail(f"{p}.name", f"{name!r} is a catalogue resource ID; the catalogue name always wins")
        if (src, name) in entries:
            raise c.fail(f"{p}.name", f"duplicate (source, name) ({src!r}, {name!r})")
        if a.get("note") is not None:
            c.string(a["note"], f"{p}.note", max_len=200)
        entries[(src, name)] = rid
    return AliasTable(country, version, canonical_hash(doc), MappingProxyType(entries))


def resolve_resource(reference: "ReferenceData", source: str, name: str) -> tuple[str, str | None]:
    """A catalogue component resolves to itself; otherwise an exact (source, name) alias; otherwise the
    name stays as given (unmapped). No case folding, no fuzzy matching."""
    cat = reference.catalogue
    if cat is not None and cat.component(name) is not None:
        return name, None
    al = reference.aliases
    if al is not None and (source, name) in al.entries:
        return al.entries[(source, name)], al.ref
    return name, None


def resolve_aliases(alerts: Iterable[Any], heartbeats: Iterable[Any], reference: "ReferenceData"
                    ) -> tuple[list[Any], list[Any]]:
    """C2: rewrite aliased resource names to their component, once, before grouping. A resolved alert keeps
    every field and gains the observed name and alias reference as attributes. Raises ``ValueError`` for an
    input alert that already carries a reserved ``cmon_`` attribute."""
    from dataclasses import replace

    out_a = []
    for a in alerts:
        if any(k.startswith(RESERVED_ATTR_PREFIX) for k, _ in a.attributes):
            raise ValueError(f"alert {a.alert_id}: attribute names starting with {RESERVED_ATTR_PREFIX!r} are "
                             f"reserved for CMON")
        rid, ref = resolve_resource(reference, a.source, a.resource_id)
        if ref is not None:
            a = replace(a, resource_id=rid, attributes=tuple(a.attributes) + ((ALIAS_ATTR_NAME, a.resource_id),
                                                                              (ALIAS_ATTR_REF, ref)))
        out_a.append(a)
    out_h = []
    for h in heartbeats:
        rid, ref = resolve_resource(reference, h.source, h.resource_id)
        out_h.append(replace(h, resource_id=rid) if ref is not None else h)
    return out_a, out_h


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ReferenceDataError(f"{path}: line {exc.lineno}: invalid JSON ({exc.msg})") from None


def load_country_reference(root: Path, country: str, *, allow_draft: bool = False,
                           catalogue_path: Path | None = None, policies_path: Path | None = None,
                           sources_path: Path | None = None, aliases_path: Path | None = None) -> ReferenceData:
    """Load ``root/<country>`` plus ``root/GLOBAL/policies.json``.

    ``catalogue_path`` replaces the country's catalogue file (used for catalogue
    variants such as a second catalogue version); ``policies_path``, ``sources_path``
    and ``aliases_path`` likewise replace the country's policies, sources and
    aliases files. ``aliases.json`` is optional (C2, sprint-plan 9.10.1).
    """
    root = Path(root)
    cdir = root / country
    names = {}
    cat_file = catalogue_path or (cdir / "catalogue.json")
    catalogue = _read_json(cat_file) if cat_file.exists() else None
    names["catalogue"] = str(cat_file.relative_to(root)) if cat_file.is_relative_to(root) else cat_file.name
    dict_docs = []
    ddir = cdir / "dictionaries"
    if ddir.is_dir():
        for f in sorted(ddir.glob("*.json")):
            doc = _read_json(f)
            names[doc.get("dictionary_id", f.stem) if isinstance(doc, dict) else f.stem] = str(f.relative_to(root))
            dict_docs.append(doc)
    src_file = sources_path or (cdir / "sources.json")
    al_file = aliases_path or (cdir / "aliases.json")
    pol_file = policies_path or (cdir / "policies.json")
    glob_file = root / "GLOBAL" / "policies.json"
    rp_file = cdir / "review_profiles.json"
    grp_file = root / "GLOBAL" / "review_profiles.json"
    def _name(f: Path, default: str, override: Path | None) -> str:
        if override is None:
            return default
        return str(f.relative_to(root)) if f.is_relative_to(root) else f.name

    names.update(sources=_name(src_file, f"{country}/sources.json", sources_path),
                 aliases=_name(al_file, f"{country}/aliases.json", aliases_path),
                 policies=(f"{country}/policies.json" if policies_path is None else
                           str(pol_file.relative_to(root)) if pol_file.is_relative_to(root) else pol_file.name),
                 **{"global": "GLOBAL/policies.json"})
    from cmon.kb.consolidate import with_active_kb  # SD-14: active KB first (no KB: this exact call)
    return with_active_kb(country, dict(
        catalogue=catalogue, dictionaries=dict_docs,
        sources=_read_json(src_file) if src_file.exists() else None,
        policies=_read_json(pol_file) if pol_file.exists() else None,
        global_policies=_read_json(glob_file) if glob_file.exists() else None,
        allow_draft=allow_draft, names=names,
        review_profiles=_read_json(rp_file) if rp_file.exists() else None,
        global_review_profiles=_read_json(grp_file) if grp_file.exists() else None,
        aliases=_read_json(al_file) if al_file.exists() else None))


def load_reference_dir(root: Path, *, allow_draft: bool = False) -> dict[str, ReferenceData]:
    """Load every ``<COUNTRY>`` directory under ``root`` (``GLOBAL`` holds the global policy)."""
    root = Path(root)
    out: dict[str, ReferenceData] = {}
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if d.name == "GLOBAL" or d.name.startswith((".", "_")):
            continue
        if not _COUNTRY.match(d.name):
            raise ReferenceDataError(f"{d}: directory name must be a two-letter country code")
        out[d.name] = load_country_reference(root, d.name, allow_draft=allow_draft)
    return out


def default_reference_root() -> Path:
    return Path(__file__).resolve().parent / "reference_data"


def empty_reference(country: str) -> ReferenceData:
    """No catalogue, no dictionaries, no sources: BASE vocabulary and the global policy only."""
    root = default_reference_root() / "GLOBAL" / "policies.json"
    grp = default_reference_root() / "GLOBAL" / "review_profiles.json"
    if root.exists():
        return reference_from_documents(country, global_policies=_read_json(root),
                                        global_review_profiles=_read_json(grp) if grp.exists() else None)
    return ReferenceData(country, None, {}, None, (), DEFAULT_GLOBAL_POLICY)
