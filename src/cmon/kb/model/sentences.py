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
    (r"runs?\s+on", "runs_on", False),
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

    def candidate(self) -> dict:
        def ref(i: str) -> dict:
            return {"type": "application", "id": i} if _APP.match(i) else {"type": "ci", "id": i, "loose": True}
        return {"subject": ref(self.subject), "predicate": self.predicate, "object": ref(self.object),
                "attributes": {"mode": self.mode} if self.mode else {},
                "rule": "identifier + relation phrase + identifier"}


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
                out.append(Statement(s_, pred, o_, sent[:500], mode))
    uniq = list(dict.fromkeys(out))
    return uniq, notes
