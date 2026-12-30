"""Evidence labels for every statement CMON shows an operator (interface I-1).

Each statement carries exactly one label (requirement R3.6). The label rule
(correlation-strategy.md section 8) says what each label is for and what it
must cite:

========  ==========================================================  ===========================================
Label     Used for                                                    Cites (``refs``)
========  ==========================================================  ===========================================
OBSERVED  values read from alert or heartbeat fields                  alert IDs; heartbeat refs
DERIVED   deterministic results from observed facts and lookups in    a rule ID ("Rule 1"), or a reference ID and
          approved, versioned reference data                          version ("CAT-EXAMPLE-1", "POL-EXAMPLE v1")
INFERRED  statements that go beyond the data (may be affected,        the basis: feature codes, reference versions
          candidate ranking, suggested contact)
UNKNOWN   missing evidence (M-items, customer impact without          optional; the text says what would resolve it
          evidence, unmapped components)
========  ==========================================================  ===========================================

``Statement`` checks types only. ``label_rule_problems`` checks the citation
part of the rule, so a renderer or a test can refuse uncited statements.
Standard library only; no network, no model.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, Iterable, Mapping


class Label(str, Enum):
    OBSERVED = "OBSERVED"
    DERIVED = "DERIVED"
    INFERRED = "INFERRED"
    UNKNOWN = "UNKNOWN"

    @property
    def operator_text(self) -> str:
        return OPERATOR_TEXT[self]


# Plain words for operators (BA-20).
OPERATOR_TEXT: Mapping[Label, str] = MappingProxyType({
    Label.OBSERVED: "Seen in alerts",
    Label.DERIVED: "Calculated by rule",
    Label.INFERRED: "Inferred, not confirmed",
    Label.UNKNOWN: "Unknown",
})

# Labels whose statements must cite at least one reference.
_MUST_CITE = (Label.OBSERVED, Label.DERIVED, Label.INFERRED)


@dataclass(frozen=True)
class Statement:
    """One labelled statement.

    ``refs``: alert IDs, "Rule 1", "CAT-EXAMPLE-1", "DICT-EXAMPLE v1", "POL-EXAMPLE v1",
    heartbeat refs and so on, in the order given. ``code``: a short machine code
    such as "F1", "C4", "M3", "RULE1", "TIER" or "SENS".
    """

    label: Label
    text: str
    refs: tuple[str, ...] = ()
    code: str = ""

    def __post_init__(self) -> None:
        # Fast paths (performance: millions of statements at 100k alerts): an exact Label and an exact
        # tuple need no conversion; every other value is checked and converted exactly as before.
        if type(self.label) is not Label:
            try:
                object.__setattr__(self, "label", Label(self.label))
            except ValueError:
                raise ValueError(f"unknown label: {self.label!r}") from None
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("statement text must be a non-empty string")
        refs = self.refs
        if type(refs) is not tuple:
            if isinstance(refs, str) or not isinstance(refs, Iterable):
                raise TypeError("refs must be a sequence of strings")
            refs = tuple(refs)
        if not all(isinstance(r, str) and r.strip() for r in refs):
            raise ValueError("every ref must be a non-empty string")
        object.__setattr__(self, "refs", refs)
        if not isinstance(self.code, str):
            raise TypeError("code must be a string")

    @property
    def operator_text(self) -> str:
        return self.label.operator_text

    def render(self) -> str:
        """``[LABEL] text (refs)``, one line, for plain-text reports."""
        cite = f" ({', '.join(self.refs)})" if self.refs else ""
        return f"[{self.label.value}] {self.text}{cite}"

    def to_dict(self) -> dict[str, Any]:
        return {"label": self.label.value, "text": self.text, "refs": list(self.refs), "code": self.code}


def statement_from_dict(data: Mapping[str, Any]) -> Statement:
    return Statement(label=data["label"], text=data["text"], refs=tuple(data.get("refs", ())),
                     code=data.get("code", ""))


def label_rule_problems(statements: Iterable[Statement]) -> list[str]:
    """Citation problems under the label rule; an empty list means none.

    OBSERVED, DERIVED and INFERRED statements must cite at least one ref.
    Whether a ref is the right kind (an alert ID for OBSERVED and so on) depends
    on the data, so callers that know their alert IDs can check that too.
    """
    problems = []
    for n, s in enumerate(statements):
        if not isinstance(s, Statement):
            problems.append(f"item {n} is not a Statement")
        elif s.label in _MUST_CITE and not s.refs:
            problems.append(f"item {n} ({s.label.value}, code {s.code or '-'}) cites nothing: {s.text}")
    return problems
