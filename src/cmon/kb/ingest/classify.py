"""Document class and column-mapping suggestion (kb-contract §1, "classify + suggest"). Rule-based, generic.

For each table block it proposes a field per column, and for the document it proposes a class:
- ``application_dictionary``, ``inventory``, ``dependency_list``, ``monitoring_dictionary``, ``location_org``;
- ``architecture`` (text that describes flows, together with any tables);
- ``mixed`` (two or more classes are strong); ``unknown`` (nothing matched).

Every proposal carries its basis: which header synonym matched (exact, or as words) and which value pattern
matched, in what share of the sampled values. Nothing names an application, a country or a scenario.

Scoring, per column and field:
- header: 1.0 for an exact synonym, 0.75 when all the synonym's words are in the header;
- values: up to 1.0 by the share of sampled values that match the field's pattern;
- combined: ``max(0.9 * header, 0.7 * header + 0.3 * values)`` with a header match, and ``0.55 * values`` without one, so a column
  is never mapped with HIGH confidence from its values alone.
- An ambiguous header (for example "source", which can be a dependency's consumer or a monitoring tool) goes
  to the field of the document class the unambiguous columns point to.

Confidence: HIGH >= 0.85, MEDIUM >= 0.6, otherwise LOW. A LOW column is ``needs_review`` (below the
clarification floor). Columns such as versions, EOL dates and personal contact details are mapped to
``not_extracted`` with the rule (kb-business-rules P-6). The admin confirms or corrects every suggestion, and a
confirmed mapping is reused for the same ``header_signature``.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from cmon.kb.ingest.model import TABLE, TEXT

# field -> (class, entity type, header synonyms)
FIELDS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "application_id": ("application_dictionary", "application",
                       ("application id", "app id", "application code", "app code", "appid", "application ref",
                        "system id", "application identifier")),
    "application_name": ("application_dictionary", "application",
                         ("application name", "app name", "application", "system name", "system")),
    "criticality": ("application_dictionary", "application",
                    ("criticality", "tier", "business criticality", "service tier", "criticality tier")),
    "customer_facing": ("application_dictionary", "application",
                        ("customer facing", "customer-facing", "external facing", "public facing")),
    "business_service": ("application_dictionary", "business_service",
                         ("business service", "business service name", "service offering")),
    "business_service_id": ("application_dictionary", "business_service",
                            ("business service id", "service id", "bs id")),
    "serves_countries": ("application_dictionary", "application", ("serves countries", "countries served",
                                                                   "serving countries", "served countries")),
    "hostname": ("inventory", "ci", ("hostname", "host name", "host", "server", "server name", "node", "ci name",
                                     "ci", "asset name", "device", "device name", "instance", "component",
                                     "asset", "asset id", "ci id", "configuration item")),
    "resource_id": ("inventory", "ci", ("resource id", "resource", "resource name", "object id")),
    "components": ("application_dictionary", "ci", ("component ids", "components", "component list",
                                                    "member cis", "member components", "cis", "resource ids",
                                                    "component id list")),
    # A monitoring tool's own name for a resource (contract monitored_as {tool, resource_id}), and the
    # inventory item it maps to. Neither names the tool; the Tool column does.
    "monitoring_id": ("monitoring_dictionary", "monitoring_tool",
                      ("monitored name", "monitoring name", "monitored id", "monitoring id", "monitor id",
                       "monitored resource", "monitored object", "tool resource id", "name in tool",
                       "monitored as", "monitoring resource id")),
    "maps_to": (None, "ci", ("maps to", "mapped to", "maps to ci", "mapped ci", "cmdb ci", "inventory ci",
                             "ci reference", "target ci", "resolves to", "inventory id", "refers to")),
    # Generic identifier and name columns: neutral (class None); the table's other columns decide the entity.
    "entity_id": (None, "any", ("id", "identifier", "code", "key", "ref", "reference")),
    "entity_name": (None, "any", ("name", "display name", "label", "common name", "long name")),
    "fqdn": ("inventory", "ci", ("fqdn", "dns name", "fully qualified name", "dns")),
    "ip_address": ("inventory", "ci", ("ip", "ip address", "ipv4", "ip addr", "address", "management ip")),
    "ci_type": ("inventory", "ci", ("ci type", "type", "asset type", "class", "ci class", "component type",
                                    "device type", "role")),
    "environment": ("inventory", "location", ("environment", "env", "landscape", "stage", "environment type",
                                              "env type", "prod/dr", "prod dr", "prod or dr", "deployment",
                                              "deployment environment", "prod/dr/uat")),
    "site": ("inventory", "location", ("site", "datacenter", "data center", "data centre", "datacentre", "dc",
                                       "location", "room", "facility", "site/dc", "site dc", "dc site",
                                       "site/data centre", "site/datacenter", "dc name", "datacenter name",
                                       "data centre name", "hosting site", "hosting dc", "physical location",
                                       "dc location")),
    "ha_role": ("inventory", "ci", ("ha role", "node role", "cluster role", "redundancy role", "role",
                                    "active/standby", "active standby", "active/passive", "primary/secondary",
                                    "primary/standby", "standby role", "ha state", "failover role")),
    # Shared CIs (kb-contract v2 §2.1): neutral attributes (class None), so they never sway the document class.
    "owning_country": (None, "ci", ("owning country", "owner country", "owned by country", "home country",
                                    "country of ownership", "ownership country", "owning market", "owner cc",
                                    "owning cc", "primary country", "owning entity country")),
    "shared_by": (None, "ci", ("shared by", "shared with", "used by", "used by countries", "consumers",
                               "consuming countries", "consumer countries", "shared across", "shared countries",
                               "sharing countries", "consumed by", "countries using", "users countries")),
    "status": ("inventory", "ci", ("status", "state", "operational status", "lifecycle status")),
    "source": ("dependency_list", "relationship", ("from", "source", "consumer", "upstream", "caller",
                                                   "source system", "source component", "from component",
                                                   "client")),
    "target": ("dependency_list", "relationship", ("to", "target", "provider", "downstream", "callee",
                                                   "depends on", "destination", "target system",
                                                   "target component", "to component", "server side")),
    "port": ("dependency_list", "relationship", ("port", "port protocol", "tcp port", "service port",
                                                 "port/protocol", "ports")),
    "protocol": ("dependency_list", "relationship", ("protocol", "proto", "transport")),
    "direction": ("dependency_list", "relationship", ("direction", "flow direction")),
    "failover_mode": ("dependency_list", "relationship", ("failover", "failover mode", "ha mode", "redundancy",
                                                          "resilience", "ha")),
    "monitoring_tool": ("monitoring_dictionary", "monitoring_tool",
                        ("tool", "monitoring tool", "alert source", "source tool", "monitor", "event source")),
    "alert_name": ("monitoring_dictionary", "monitoring_tool", ("alert", "alert name", "event", "event name",
                                                                "condition", "check", "check name", "rule")),
    "metric": ("monitoring_dictionary", "monitoring_tool", ("metric", "metric name", "kpi", "counter",
                                                            "measure")),
    "metric_unit": ("monitoring_dictionary", "monitoring_tool", ("unit", "units", "metric unit", "uom")),
    "tool_severity": ("monitoring_dictionary", "monitoring_tool", ("severity", "tool severity", "source severity",
                                                                   "alert severity", "priority")),
    "cmon_severity": ("monitoring_dictionary", "monitoring_tool", ("cmon severity", "mapped severity",
                                                                   "normalised severity", "normalized severity")),
    "recovery_term": ("monitoring_dictionary", "monitoring_tool", ("recovery", "recovery term", "clear",
                                                                   "cleared by", "recovery event", "ok state")),
    "alias": ("monitoring_dictionary", "alias", ("alias", "aka", "also known as", "abbreviation", "short name")),
    "country": ("location_org", "location", ("country", "country code", "cc", "market", "iso country",
                                             "country iso")),
    "owner_team": ("location_org", "team", ("owner team", "owning team", "support team", "team", "owner",
                                            "support group", "resolver group", "assignment group")),
    "oncall_ref": ("location_org", "team", ("oncall", "on call", "oncall ref", "on-call", "escalation")),
}
# Not extracted in this delivery (kb-business-rules P-6, and Defined Alerts own thresholds).
NOT_EXTRACTED: dict[str, tuple[str, tuple[str, ...]]] = {
    "version": ("P-6: versions, EOL and patch levels are not extracted",
                ("version", "os version", "software version", "release", "patch", "patch level", "build",
                 "firmware", "eol", "end of life", "end of support", "eos", "support end", "os")),
    "personal": ("P-6: personal names and contact details are not extracted",
                 ("email", "e-mail", "mail", "phone", "mobile", "contact", "contact name", "manager",
                  "owner name", "person", "employee")),
    "threshold": ("thresholds belong to Defined Alerts, not the Knowledge Base",
                  ("threshold", "warning threshold", "critical threshold", "limit", "trigger")),
    "commercial": ("licence and cost are not extracted", ("licence", "license", "cost", "price", "contract")),
}
AMBIGUOUS = {"source", "owner", "type", "status", "priority", "resource", "address", "role", "tier", "system",
             "component", "check", "instance", "application", "location", "id", "name", "code", "key", "ref",
             "reference", "asset"}

_IP = re.compile(r"^(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:/\d{1,2})?$")
_HOST = re.compile(r"^(?=.*[a-z])(?=.*\d)[a-z0-9][a-z0-9-]{1,62}(?:\.[a-z0-9-]{1,63})*$", re.I)
_FQDN = re.compile(r"^[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+){2,}$", re.I)
_PORT = re.compile(r"^\d{1,5}(?:\s*/\s*(?:tcp|udp))?$|^(?:tcp|udp)\s*/?\s*\d{1,5}$", re.I)
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_ID_LIST = re.compile(r"^[A-Za-z0-9][\w.-]{2,}(?:\s*[;,]\s*[A-Za-z0-9][\w.-]{2,})+$")  # items of 3+ characters
_COUNTRY_LIST = re.compile(r"^[A-Z]{2}(?:\s*[,;|/ ]\s*[A-Z]{2})+$")
_SITE = re.compile(r"^(?:[A-Z]{2}[-_ ])?(?:DC|DR|DRC|SITE|DATACENT(?:ER|RE)|DATA CENT(?:ER|RE))[-_ ]?[A-Z0-9]{0,4}$|"
                   r"^(?:[A-Z]{2}[-_ ])?(?:PRIMARY|SECONDARY|MAIN|BACKUP)[-_ ](?:DC|SITE)$", re.I)
_HA_ROLE = re.compile(r"^(?:active|standby|passive|primary|secondary|master|slave|leader|follower|replica|"
                      r"hot[- ]standby|warm[- ]standby|cold[- ]standby|active[/ -](?:active|standby|passive))$", re.I)
_ENV = re.compile(r"^(?:prod|production|dr|uat|sit|dev|test|qa|preprod|pre-prod|staging|stg|drc)$", re.I)
_TIER = re.compile(r"^(?:tier\s*-?\s*[0-4]|t[0-4]|p[1-5]|gold|silver|bronze|mission critical|critical|high|"
                   r"medium|low)$", re.I)
_BOOL = re.compile(r"^(?:y|n|yes|no|true|false)$", re.I)
_SEVERITY = re.compile(r"^(?:critical|major|minor|warning|warn|info|informational|fatal|error|ok|clear|"
                       r"normal|sev\s*[0-5]|p[1-5]|[0-5])$", re.I)
_UNIT = re.compile(r"^(?:%|percent|ms|s|sec|seconds|min|mb|gb|tb|kb|bytes|mbps|gbps|count|req/s|tps|iops|"
                   r"rpm|°c|c)$", re.I)
_MODE = re.compile(r"^(?:active[/ _-]?(?:active|standby|passive)|standby|cold|warm|hot|none|n/a)$", re.I)
_PROTO = re.compile(r"^(?:tcp|udp|http|https|jdbc|grpc|amqp|mq|sftp|ldap|ldaps|smtp|soap|rest)$", re.I)
_DIRECTION = re.compile(r"^(?:in|out|inbound|outbound|both|bidirectional|->|<-|<->)$", re.I)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
_PHONE = re.compile(r"^(?!\d{4}-\d{2}-\d{2})(?!\d{1,3}(?:\.\d{1,3}){3})\+?\(?\d[\d ()-]{6,}\d$")

PATTERNS: dict[str, tuple[str, Any]] = {
    "ip_address": ("IPv4 address", _IP.match),
    "hostname": ("hostname (letters, digits, hyphens)", lambda v: _HOST.match(v) and not _IP.match(v)),
    "resource_id": ("hostname-like identifier", lambda v: _HOST.match(v) and not _IP.match(v)),
    "fqdn": ("fully qualified domain name", _FQDN.match),
    "port": ("port number (optionally /tcp or /udp)", lambda v: _PORT.match(v) and _port_ok(v)),
    "country": ("two-letter country code", _COUNTRY.match),
    "environment": ("environment word (PROD, DR, UAT...)", _ENV.match),
    "site": ("site or data-centre code (DC1, XX-DC2, SITE-A...)", _SITE.match),
    "ha_role": ("active/standby role word", _HA_ROLE.match),
    "owning_country": ("two-letter country code", _COUNTRY.match),
    "shared_by": ("list of two-letter country codes", _COUNTRY_LIST.match),
    "criticality": ("tier or criticality word", _TIER.match),
    "customer_facing": ("yes/no value", _BOOL.match),
    "tool_severity": ("severity word or level", _SEVERITY.match),
    "cmon_severity": ("severity word or level", _SEVERITY.match),
    "metric_unit": ("unit of measure", _UNIT.match),
    "failover_mode": ("failover mode (active/standby...)", _MODE.match),
    "protocol": ("protocol name", _PROTO.match),
    "direction": ("flow direction", _DIRECTION.match),
    "source": ("hostname-like identifier", lambda v: _HOST.match(v) and not _IP.match(v)),
    "monitoring_id": ("monitoring identifier", lambda v: _HOST.match(v) and not _IP.match(v)),
    "maps_to": ("hostname-like identifier", lambda v: _HOST.match(v) and not _IP.match(v)),
    "components": ("list of identifiers", lambda v: _ID_LIST.match(v)),
    "target": ("hostname-like identifier", lambda v: _HOST.match(v) and not _IP.match(v)),
}
PERSONAL_PATTERNS = (("e-mail address", _EMAIL.match), ("phone number", _PHONE.match))
SAMPLE = 200


def _port_ok(v: str) -> bool:
    n = int(re.search(r"\d+", v).group(0))
    return 0 < n <= 65535


def norm(h: str) -> str:
    """Header for matching: lower case, punctuation and underscores to spaces, single spaces."""
    h = re.sub(r"([a-z])([A-Z])", r"\1 \2", h or "")
    return " ".join(re.sub(r"[^0-9a-z/%]+", " ", h.lower().replace("_", " ")).split())


def header_signature(headers: list[str]) -> str:
    return hashlib.sha256("|".join(norm(h) for h in headers).encode("utf-8")).hexdigest()[:16]


def match_forms(raw: str) -> list[str]:
    """Normalised forms of a header tried for matching (``header_signature`` keeps ``norm`` unchanged): as
    written, with "/" read as a word break, and without a bracketed qualifier ("Environment (PROD/DR)")."""
    h = norm(raw)
    forms = [h, " ".join(h.replace("/", " ").split())]
    bare = norm(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", raw or ""))
    if bare and bare != h:
        forms += [bare, " ".join(bare.replace("/", " ").split())]
    return list(dict.fromkeys(f for f in forms if f))


def _header_matches(raw: str) -> list[tuple[str, float, str]]:
    """(field, score, basis) for every field whose synonyms match the header, over its match forms."""
    h = norm(raw)
    best: dict[str, tuple[float, str]] = {}
    for form in match_forms(raw):
        for f, sc, basis in _form_matches(form):
            if sc > best.get(f, (0.0, ""))[0]:
                best[f] = (sc, basis if form == h else f'{basis} (read as "{form}")')
    return [(f, sc, b) for f, (sc, b) in best.items()]


def _form_matches(h: str) -> list[tuple[str, float, str]]:
    words = set(h.split())
    out = []
    for f, (_, _, syns) in list(FIELDS.items()) + [(k, (None, None, v[1])) for k, v in NOT_EXTRACTED.items()]:
        best = 0.0
        basis = ""
        for s in syns:
            s2 = norm(s)
            if h == s2:
                best, basis = 1.0, f'header "{h}" is a synonym of {f}'
                break
            sw = set(s2.split())
            if len(sw) > 1 and sw <= words and best < 0.75:
                best, basis = 0.75, f'header "{h}" contains the words of "{s2}"'
            elif len(sw) == 1 and s2 in words and len(words) <= 3 and best < 0.6:
                best, basis = 0.6, f'header "{h}" contains the word "{s2}"'
        if best:
            out.append((f, best, basis))
    return out


def _values(block: dict[str, Any], col: int) -> list[str]:
    vals = []
    for r in block["content"]["rows"]:
        for c in r["cells"]:
            if c["col"] == col and c["value"] is not None and str(c["value"]).strip():
                vals.append(str(c["value"]).strip())
                break
        if len(vals) >= SAMPLE:
            break
    return vals


def _value_scores(vals: list[str]) -> dict[str, tuple[float, str]]:
    if not vals:
        return {}
    out = {}
    for f, (label, test) in PATTERNS.items():
        k = sum(1 for v in vals if test(v))
        if k:
            out[f] = (k / len(vals), f"{k} of {len(vals)} sampled values look like a {label}")
    return out


def _personal_values(vals: list[str]) -> str | None:
    for label, test in PERSONAL_PATTERNS:
        k = sum(1 for v in vals if test(v))
        if vals and k / len(vals) >= 0.5:
            return f"{k} of {len(vals)} sampled values look like a {label}"
    return None


def _confidence(score: float) -> str:
    return "HIGH" if score >= 0.85 else "MEDIUM" if score >= 0.6 else "LOW"


def suggest_table(block: dict[str, Any]) -> dict[str, Any]:
    headers = block["content"]["headers"]
    cols = []
    for h in headers:
        hn = norm(h["text"])
        vals = _values(block, h["col"])
        cands: dict[str, tuple[float, list[str]]] = {}
        hm = {f: (s, b) for f, s, b in _header_matches(h["text"])}
        vs = _value_scores(vals)
        for f in set(hm) | set(vs):
            hs, hb = hm.get(f, (0.0, ""))
            v, vb = vs.get(f, (0.0, ""))
            if f in NOT_EXTRACTED:
                score = hs
            elif hs:
                score = max(0.9 * hs, 0.7 * hs + 0.3 * v)
            else:
                score = 0.55 * v
            cands[f] = (round(score, 3), [b for b in (hb, vb) if b])
        personal = _personal_values(vals)
        if personal:
            cands["personal"] = (1.0, [personal])
        cols.append({"col": h["col"], "header": h["text"], "normalised": hn, "candidates": cands,
                     "ambiguous": hn in AMBIGUOUS, "sampled": len(vals)})
    # class evidence from unambiguous header matches
    class_score: dict[str, float] = {}
    class_basis: dict[str, list[str]] = {}
    for c in cols:
        if c["ambiguous"]:
            continue
        for f, (s, basis) in c["candidates"].items():
            if f in FIELDS and s >= 0.6 and FIELDS[f][0]:
                k = FIELDS[f][0]
                class_score[k] = class_score.get(k, 0.0) + s
                class_basis.setdefault(k, []).append(f'"{c["header"]}" -> {f}')
    lead = max(sorted(class_score), key=lambda k: class_score[k]) if class_score else None
    taken: set[str] = set()
    mapping = []
    order = sorted(cols, key=lambda c: (-max([s for s, _ in c["candidates"].values()] or [0]), c["col"]))
    chosen: dict[int, dict[str, Any]] = {}
    for c in order:
        ranked = sorted(c["candidates"].items(),
                        key=lambda kv: (-(kv[1][0] + (0.05 if kv[0] in FIELDS and FIELDS[kv[0]][0] == lead
                                                      and c["ambiguous"] else 0)), kv[0]))
        pick = next(((f, v) for f, v in ranked if f in NOT_EXTRACTED or f == "personal" or f not in taken), None)
        if pick is None or pick[1][0] < 0.3:
            chosen[c["col"]] = {"col": c["col"], "header": c["header"], "field": None, "confidence": "LOW",
                                "score": round(pick[1][0], 3) if pick else 0.0, "needs_review": True,
                                "basis": ["no header synonym or value pattern matched"]
                                + (pick[1][1] if pick else []), "alternatives": []}
            continue
        f, (score, basis) = pick
        if f in FIELDS:
            taken.add(f)
        if c["ambiguous"] and lead and f in FIELDS and FIELDS[f][0] == lead:
            basis = basis + [f'ambiguous header; resolved to the {lead} reading from the other columns']
        entry = {"col": c["col"], "header": c["header"], "field": f, "score": score,
                 "confidence": _confidence(score) if f in FIELDS else "HIGH",
                 "basis": basis,
                 "alternatives": [{"field": g, "score": v[0]} for g, v in ranked if g != f][:3]}
        if f in FIELDS:
            entry["entity_type"] = FIELDS[f][1]
            entry["needs_review"] = entry["confidence"] == "LOW"
        else:
            entry["not_extracted"] = (NOT_EXTRACTED.get(f) or ("P-6: personal data is not extracted",))[0]
            entry["needs_review"] = False
        chosen[c["col"]] = entry
    mapping = [chosen[c["col"]] for c in cols]
    fields = {m["field"] for m in mapping if m.get("field") in FIELDS}
    by_class: dict[str, float] = {}
    for m in mapping:
        if m.get("field") in FIELDS and m["confidence"] != "LOW" and FIELDS[m["field"]][0]:  # values alone never decide
            k = FIELDS[m["field"]][0]
            by_class[k] = by_class.get(k, 0.0) + m["score"]
    if {"source", "target"} <= {m["field"] for m in mapping if m["confidence"] != "LOW"}:
        by_class["dependency_list"] = by_class.get("dependency_list", 0.0) + 1.0
    doc_class, basis = _pick_class(by_class, class_basis)
    types = sorted({FIELDS[f][1] for f in fields})
    return {"block_id": block["block_id"], "locator": block["locator"],
            "header_signature": header_signature([h["text"] for h in headers]),
            "document_class": doc_class, "class_basis": basis, "class_scores": {k: round(v, 3) for k, v in
                                                                                sorted(by_class.items())},
            "entity_types": types, "columns": mapping,
            "needs_review": any(m["needs_review"] for m in mapping), "automatic": False}


def _pick_class(scores: dict[str, float], basis: dict[str, list[str]]) -> tuple[str, list[str]]:
    if not scores:
        return "unknown", ["no column matched a known field"]
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top, s = ranked[0]
    strong = [k for k, v in ranked if v >= 1.5 and v >= 0.6 * s]
    if len(strong) >= 2:
        return "mixed", [f"{k}: {round(scores[k], 2)} ({'; '.join(basis.get(k, [])[:4])})" for k in strong]
    return top, [f"{top}: {round(s, 2)}"] + basis.get(top, [])[:6]


def text_cues(text: str) -> tuple[int, list[str]]:
    """(relation statements, relation phrases) in the text, using Dev-2's text rules
    (``cmon.kb.model.sentences``), so there is one set of text rules. Imported here, not at module load:
    ``cmon.kb.model`` imports this module."""
    from cmon.kb.model.sentences import RELATIONS, statements

    found, _ = statements(text)
    phrases = sorted({m.group(0).lower() for p, _, _ in RELATIONS for m in re.finditer(rf"\b(?:{p})\b", text, re.I)})
    return len(found), phrases


def _is_architecture(n_statements: int, phrases: list[str]) -> bool:
    return n_statements >= 1 or len(phrases) >= 2


def suggest_text(block: dict[str, Any]) -> dict[str, Any]:
    n, phrases = text_cues(block["content"]["text"])
    arch = block["method"] != "OCR" and _is_architecture(n, phrases)  # OCR text never classifies a document
    basis = ([f"{n} relation statement(s) by the KB text rules; phrases: {', '.join(phrases[:8])}"]
             if phrases else ["no relation phrase from the KB text rules"])
    return {"block_id": block["block_id"], "locator": block["locator"],
            "document_class": "architecture" if arch else "unknown", "class_basis": basis,
            "method": block["method"], "automatic": False}


def suggest(extraction: dict[str, Any]) -> dict[str, Any]:
    """Suggestions for every table and text block, and a document class with its basis."""
    tables = [suggest_table(b) for b in extraction["blocks"] if b["kind"] == TABLE]
    texts = [suggest_text(b) for b in extraction["blocks"] if b["kind"] == TEXT]
    classes: dict[str, int] = {}
    for t in tables:
        if t["document_class"] not in ("unknown",):
            for k in (t["class_scores"] if t["document_class"] == "mixed" else {t["document_class"]: 1}):
                classes[k] = classes.get(k, 0) + 1
    body = "\n".join(b["content"]["text"] for b in extraction["blocks"] if b["kind"] == TEXT and b["method"] != "OCR")
    n_all, cues = text_cues(body)
    arch = [t for t in texts if t["document_class"] == "architecture"] or (
        [{"cues": cues}] if _is_architecture(n_all, cues) else [])
    if arch:
        classes["architecture"] = classes.get("architecture", 0) + 1
    if not classes:
        doc_class, basis = "unknown", ["no table column or text cue matched"]
    elif len(classes) == 1:
        doc_class = next(iter(classes))
        basis = [f"{n} block(s) point to {k}" for k, n in sorted(classes.items())]
    elif set(classes) == {"architecture", "dependency_list"} or ("architecture" in classes and len(arch) >= len(tables)):
        doc_class = "architecture"
        basis = [f"{n} block(s) point to {k}" for k, n in sorted(classes.items())] + [
            f"text describes flows ({', '.join(cues[:8])}); its tables are read as part of the architecture"]
    else:
        doc_class = "mixed"
        basis = [f"{n} block(s) point to {k}" for k, n in sorted(classes.items())]
    return {"schema": "cmon.kb.suggestion/1", "document_id": extraction["document"]["document_id"],
            "document_class": doc_class, "class_basis": basis, "tables": tables, "texts": texts,
            "automatic": False}
