"""Rule-based statements from document text (kb-contract v2 section 1: "text rules marked INFERRED").

A sentence gives a candidate relationship only when it reads ``<identifier> <relation phrase> <identifier>[,
<identifier> and <identifier>]``, for example "The gateway gw-01 depends on api-01 and api-02." Everything else
is "statement not extracted": nothing is guessed from prose, names or layout.

- Identifiers: tokens with letters and digits (``xa-db01``, ``gi1/0/1``), upper-case codes with hyphens
  (``APP-XA-PAY``), or dotted host names. IP addresses, ports, dates and version strings are never identifiers.
- Relation phrases map to the contract's relationship types (``RELATIONS``). "A fails over to B" gives
  ``B failover_of A``.
- A negated statement ("does not depend on", "no longer calls", "never") is not extracted.
- Entity types: an ``APP-<CC>-...`` code is an application (the catalogue's identifier format); anything else is a
  component whose type the store resolves from known entities (``loose`` match), never from the wording.
Generic: no application, country or scenario names. Standard library only.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

RELATIONS: tuple[tuple[str, str, bool], ...] = (  # (phrase regex, relationship type, reversed)
    (r"(?:is\s+)?hosted\s+on", "hosted_on", False),
    (r"runs?\s+on", "hosted_on", False),  # AA-2a ruling: "runs on" a host is hosted_on ("runs in" a site: located_in)
    (r"depends?\s+on|is\s+dependent\s+on", "depends_on", False),
    (r"connects?\s+to|communicates?\s+with|talks?\s+to", "communicates_with", False),
    (r"calls", "calls", False),
    (r"stores?\s+(?:its\s+)?data\s+in|stores?\s+in|writes?\s+to", "stores_in", False),
    (r"uses?\s+storage(?:\s+on)?", "uses_storage", False),
    (r"routes?\s+(?:via|through)|is\s+routed\s+(?:via|through)|goes\s+through", "routes_via", False),
    (r"is\s+load[\s-]balanced\s+by", "load_balanced_by", False),
    (r"publishes?\s+to", "publishes_to", False),
    (r"consumes?\s+from|reads?\s+from", "consumes_from", False),
    (r"authenticates?\s+(?:via|against|through)", "authenticates_via", False),
    (r"fails?\s+over\s+to", "failover_of", True),
    (r"is\s+(?:the\s+|a\s+)?standby\s+(?:for|of)", "failover_of", False),
    (r"runs?\s+in|is\s+located\s+in|located\s+in|resides?\s+in|(?:is\s+)?hosted\s+at(?:\s+site)?", "located_in", False),
    (r"is\s+(?:a\s+)?part\s+of", "part_of", False),
)
_VERB = re.compile(r"\b(" + "|".join(f"(?:{p})" for p, _, _ in RELATIONS) + r")\b", re.I)
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*[A-Za-z0-9]|[A-Za-z0-9]")
_IP = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{1,2}/\d{1,2}/\d{2,4}$")
_VERSION = re.compile(r"^v?\d+(?:\.\d+)+[a-z]?$|^\d+[a-z]{1,2}$", re.I)
_PORT = re.compile(r"^\d{1,5}(?:/(?:tcp|udp))?$", re.I)
_CODE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+$")
_APP = re.compile(r"^APP-[A-Z]{2}-[A-Z0-9-]+$")
_NEG = re.compile(r"\b(?:not|no\s+longer|never|n't)\b", re.I)
# AA-2a: a hedge or a condition makes a statement uncertain (it stays held, never auto-activated)
HEDGE = re.compile(r"\b(?:may|might|could|can|should|would|probably|possibly|perhaps|maybe|likely|unlikely|usually|"
                   r"typically|normally|generally|often|sometimes|occasionally|mostly|presumably|apparently|"
                   r"if|unless|when|whenever|except|until|assum\w*|believ\w*|expect\w*|plann\w*|intend\w*|"
                   r"suppos\w*|appear\w*|seem\w*|in\s+case|depending)\b|\?", re.I)
_MODE = re.compile(r"\bactive\s*[/-]\s*(active|standby|passive)\b", re.I)
_SENT = re.compile(r"(?<=[.!?;])\s+")
_JOIN = re.compile(r"^[\s,]*(?:and|&)?[\s,]*(?:the\s+)?$", re.I)
MAX_FILLER_WORDS = 3


def is_identifier(tok: str) -> bool:
    if _IP.match(tok) or _DATE.match(tok) or _VERSION.match(tok) or _PORT.match(tok):
        return False
    letters, digits = any(c.isalpha() for c in tok), any(c.isdigit() for c in tok)
    if letters and digits:
        return True
    return bool(_CODE.match(tok)) or (tok.count(".") >= 2 and letters and not tok.endswith("."))


def identifiers(text: str) -> list[str]:
    return [m.group(0) for m in _TOKEN.finditer(text or "") if is_identifier(m.group(0))]


@dataclass(frozen=True)
class Statement:
    subject: str
    predicate: str
    object: str
    sentence: str
    mode: str | None = None  # failover mode stated in the same sentence

    attributes: tuple = ()  # extra relationship attributes stated in the sentence (port, protocol)

    def candidate(self) -> dict:
        def ref(i: str) -> dict:
            return {"type": "application", "id": i} if _APP.match(i) else {"type": "ci", "id": i, "loose": True}
        obj = {"type": "location", "id": self.object} if self.predicate == "located_in" else ref(self.object)
        attrs = dict(self.attributes)
        if self.mode:
            attrs["mode"] = self.mode
        return {"subject": ref(self.subject), "predicate": self.predicate, "object": obj, "attributes": attrs,
                "rule": "identifier + relation phrase + identifier", "sentence": self.sentence,
                "explicit": not HEDGE.search(self.sentence)}


def _words(s: str) -> int:
    return len(re.findall(r"[A-Za-z]+", s))


def statements(text: str) -> tuple[list[Statement], list[str]]:
    """``(statements, notes)``. Notes say why a sentence with a relation phrase gave nothing."""
    out: list[Statement] = []
    notes: list[str] = []
    for sent in _SENT.split(text or ""):
        sent = sent.strip()
        if not sent:
            continue
        if _NEG.search(sent) and _VERB.search(sent):  # AA-2a: a negated sentence creates no relationship at all
            notes.append("negated sentence: no relationship is extracted")
            continue
        toks = [(m.start(), m.end(), m.group(0)) for m in _TOKEN.finditer(sent) if is_identifier(m.group(0))]
        verbs = list(_VERB.finditer(sent))
        for vi, v in enumerate(verbs):
            phrase = v.group(0)
            pred, rev = next((t, r) for p, t, r in RELATIONS if re.fullmatch(p, phrase, re.I))
            end = verbs[vi + 1].start() if vi + 1 < len(verbs) else len(sent)
            start = verbs[vi - 1].end() if vi else 0
            before = [t for t in toks if start <= t[0] and t[1] <= v.start()]
            after = [t for t in toks if v.end() <= t[0] and t[1] <= end]
            if not before or not after:
                notes.append(f'"{phrase}" without an identifier on both sides')
                continue
            subj = before[-1]
            gap = sent[subj[1]:v.start()]
            if _NEG.search(gap) or _NEG.search(sent[max(0, v.start() - 12):v.start()]):
                notes.append(f'negated statement ("{phrase}") is not extracted')
                continue
            if _words(gap) > MAX_FILLER_WORDS or _words(sent[v.end():after[0][0]]) > MAX_FILLER_WORDS:
                notes.append(f'"{phrase}" too far from its identifiers; not extracted')
                continue
            objs = [after[0]]
            for t in after[1:]:
                if not _JOIN.match(sent[objs[-1][1]:t[0]]):
                    break
                objs.append(t)
            for o in objs:
                if o[2] == subj[2]:
                    continue
                s_, o_ = (o[2], subj[2]) if rev else (subj[2], o[2])
                m = _MODE.search(sent) if pred == "failover_of" else None
                mode = ("active_active" if m.group(1).lower() == "active" else "active_standby") if m else None
                if pred == "failover_of" and mode is None and re.search(r"standby", phrase, re.I):
                    mode = "active_standby"
                port = _PORT_PHRASE.search(sent[o[1]:end])
                proto = port and (port.group("proto") or port.group("proto0"))
                attrs = (("port", port.group("port") + (f"/{proto.lower()}" if proto and "/" not in port.group("port")
                                                        else "")),) if port else ()
                out.append(Statement(s_, pred, o_, sent[:500], mode, attrs))
                if port and pred != "communicates_with":  # a stated port is also a network flow (D3 rule)
                    out.append(Statement(s_, "communicates_with", o_, sent[:500], None, attrs))
    uniq = list(dict.fromkeys(out))
    return uniq, notes


_PORT_PHRASE = re.compile(r"\b(?:on|over|via|using)\s+(?:(?P<proto0>tcp|udp)\s+)?(?:port\s+)?"
                          r"(?P<port>\d{1,5}(?:/(?:tcp|udp))?)(?:\s+(?P<proto>tcp|udp))?\b", re.I)
_TEAM = r"(?P<team>[A-Z0-9][\w&-]*(?:\s+[A-Z0-9][\w&-]*){0,5})"
_OWNED = re.compile(r"\b(?:is\s+)?(?:owned|supported|managed|operated)\s+by\s+(?:the\s+)?(?:team\s+)?" + _TEAM, re.I)
_EXTERNAL = re.compile(r"\bexternal\s+(?:system\s+|service\s+|party\s+)?(?:called\s+)?"
                       r"(?P<name>[A-Z][\w-]*(?:\s+[A-Z][\w-]*){0,4})")
_PAIR = re.compile(r"\b(?:pair|cluster|couple)\s+(?:of\s+)?(?P<a>\S+)\s+and\s+(?P<b>\S+?)[.,;]?$|"
                   r"\b(?:pair|cluster)\s+(?P<c>\S+)\s+and\s+(?P<d>\S+?)(?=[\s.,;]|$)", re.I)
_RUN_MODE = re.compile(r"^(?:the\s+)?(?P<a>\S+)\s+and\s+(?P<b>\S+)\s+(?:run|are|operate|work)\s+(?:in\s+)?(?:an?\s+)?"
                       r"active\s*[/-]\s*(?P<m>active|standby|passive)\b", re.I)
_PRIMARY = re.compile(r"(?P<p>\S+)\s+is\s+the\s+primary\b", re.I)
_ITS_STANDBY = re.compile(r"(?P<s>\S+)\s+is\s+its\s+(?:standby|secondary|replica)\b", re.I)
# A component named with its kind ("the message broker mq-01"): the kind is its type, as text (INFERRED).
KIND_WORDS = (("message broker", "middleware"), ("message queue", "middleware"), ("queue manager", "middleware"),
              ("broker", "middleware"), ("middleware", "middleware"), ("integration bus", "middleware"),
              ("load balancer", "load_balancer"), ("database server", "db_instance"), ("database", "db_instance"),
              ("firewall", "network_device"), ("router", "network_device"), ("switch", "network_device"),
              ("storage array", "storage"))
_KIND = re.compile(r"\b(?:the\s+|a\s+|an\s+)?(" + "|".join(re.escape(k) for k, _ in KIND_WORDS) + r")\s+(?P<id>\S+)",
                   re.I)
_SEVERITIES = {"critical": "CRITICAL", "major": "MAJOR", "minor": "MINOR", "warning": "WARNING", "info": "INFO",
               "informational": "INFO"}
_SEV_NOTE = re.compile(r"^(?P<tool>[A-Za-z][\w-]*)\s+(?P<val>[A-Za-z0-9][\w-]*)\s+(?:alerts?|events?)\s+(?:are|is|map\s+to|"
                       r"mean)\s+(?P<rest>.+)$", re.I)


def _clean(tok: str) -> str:
    return tok.strip("()[]{}.,;:'\"")


def other_claims(text: str) -> list[dict]:
    """Statements that are not ``identifier + phrase + identifier`` (KB-D9), as store candidates:
    ownership by a named team, an external system, a redundancy pair or a stated active/active pair, a standby
    of the primary named earlier in the paragraph, a component named with its kind, and a monitoring note that
    gives a tool value's severity. Each is INFERRED until an editor confirms it."""
    out: list[dict] = []
    primary = None

    def ref(i: str, **kw) -> dict:
        return {"type": "application", "id": i} if _APP.match(i) else {"type": "ci", "id": i, "loose": True, **kw}
    for sent in _SENT.split(text or ""):
        sent = sent.strip().rstrip(".")
        if not sent:
            continue
        ids = [_clean(t) for t in identifiers(sent)]
        ids = [i for i in ids if is_identifier(i)]
        m = _PRIMARY.search(sent)
        if m and is_identifier(_clean(m.group("p"))):
            primary = _clean(m.group("p"))
        if _NEG.search(sent):
            continue
        m = _OWNED.search(sent)
        if m:
            before = [i for i in identifiers(sent[:m.start()]) if is_identifier(_clean(i))]
            team = m.group("team").strip()
            if before and team and not is_identifier(team.split()[0]):
                subj = _clean(before[-1])
                out.append({"subject": ref(subj), "predicate": "owned_by", "object": {"type": "team", "id": team},
                            "rule": "identifier + owned by + team"})
                out.append({"subject": ref(subj), "predicate": "owner_team", "value": team,
                            "rule": "identifier + owned by + team"})
        m = _EXTERNAL.search(sent)
        if m:
            name = m.group("name").strip()
            subj = [i for i in ids if i not in name.split()]
            if len(subj) == 1:
                ext = {"type": "external_system", "id": name}
                out.append({"subject": ext, "predicate": "is_a", "rule": "external + name"})
                out.append({"subject": ref(subj[0]), "predicate": "depends_on", "object": ext,
                            "rule": "identifier + external system"})
        m = _RUN_MODE.search(sent)
        if m and is_identifier(_clean(m.group("a"))) and is_identifier(_clean(m.group("b"))):
            mode = "active_active" if m.group("m").lower() == "active" else "active_standby"
            out.append({"subject": ref(_clean(m.group("b"))), "predicate": "failover_of",
                        "object": ref(_clean(m.group("a"))), "attributes": {"mode": mode},
                        "rule": "pair + active/<mode>"})
        else:
            m = _PAIR.search(sent)
            if m:
                a, b = _clean(m.group("a") or m.group("c")), _clean(m.group("b") or m.group("d"))
                if is_identifier(a) and is_identifier(b) and a != b:
                    group = "pair:" + ";".join(sorted((a.casefold(), b.casefold())))
                    for i in (a, b):  # grouped, roles and mode not stated (QT-1 when no document states them)
                        out.append({"subject": ref(i), "predicate": "redundancy_group", "value": group,
                                    "rule": "pair X and Y"})
        m = _ITS_STANDBY.search(sent)
        if m and primary and is_identifier(_clean(m.group("s"))) and _clean(m.group("s")) != primary:
            out.append({"subject": ref(_clean(m.group("s"))), "predicate": "failover_of", "object": ref(primary),
                        "attributes": {"mode": "active_standby"}, "rule": "X is its standby (primary named before)"})
        for m in _KIND.finditer(sent):
            i = _clean(m.group("id"))
            if is_identifier(i) and not _APP.match(i):
                st = dict(KIND_WORDS)[m.group(1).lower()]
                out.append({"subject": ref(i, subtype=st), "predicate": "is_a", "rule": "kind + identifier"})
        m = _SEV_NOTE.match(sent)
        if m:
            words = re.findall(r"[A-Za-z]+", m.group("rest"))
            sev = [_SEVERITIES[w.lower()] for w in words if w.lower() in _SEVERITIES]
            if sev and len(set(sev)) == 1:
                out.append({"subject": {"type": "monitoring_tool", "id": m.group("tool")}, "predicate": "severity_map",
                            "value": {m.group("val").casefold(): sev[0]}, "rule": "tool value + severity"})
    return out
