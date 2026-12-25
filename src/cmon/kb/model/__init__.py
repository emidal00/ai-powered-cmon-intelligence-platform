"""Unified knowledge model of the administrator-managed Knowledge Base (kb-contract v2, ADR-014).

``KnowledgeStore(path)`` is the whole model: SQLite persistence, prototype roles, audit, documents and blocks,
processing runs with reconciliation, entity resolution, facts with provenance, quality checks and
clarifications, review actions, per-country KB versions, approval, activation and rollback.
``active_kb(store, country)`` / ``cmon.kb.active(country)`` is the only read interface for operational code.
"""
from __future__ import annotations

from cmon.kb.model.active import ActiveKB, active_kb
from cmon.kb.model.extract import MappingError, mapping_signature
from cmon.kb.model.quality import QualityMixin
from cmon.kb.model.review import ReviewMixin
import functools
import inspect

from cmon.kb.model.store import FourEyesError, KnowledgeError, KnowledgeStoreCore, NotFound, RoleError, actor_of


class KnowledgeStore(ReviewMixin, QualityMixin, KnowledgeStoreCore):
    """See the module docstrings of ``store``, ``quality``, ``review`` and ``active``.

    Every mutation takes ``actor`` as a name or as ``{name, role}`` (contract 10 R-2). With a role, the action
    must be one that role may do, the person must hold it, and the audit records it."""


# mutation -> its actor parameter
MUTATIONS = {"upload": "actor", "confirm_mapping": "actor", "process": "actor", "decide_merge": "actor",
             "raise_clarification": "actor", "answer": "actor", "confirm": "actor", "reject": "actor",
             "edit": "actor", "approve_facts": "approver", "create_draft": "actor", "retire": "actor",
             "request_retirement": "actor", "validate_version": "actor", "submit": "actor",
             "approve_version": "approver", "return_version": "approver", "reject_version": "approver",
             "activate": "actor", "rollback": "actor", "propose_fact": "actor"}


def _acting(fn, pname: str):
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        ba = sig.bind(self, *args, **kwargs)
        name, role = actor_of(ba.arguments[pname]) if pname in ba.arguments else (None, None)
        if name is not None:
            ba.arguments[pname] = name
        self._roles.append(role)
        try:
            return fn(*ba.args, **ba.kwargs)
        finally:
            self._roles.pop()
    return wrapper


for _m, _p in MUTATIONS.items():
    setattr(KnowledgeStore, _m, _acting(getattr(KnowledgeStore, _m), _p))


__all__ = ["ActiveKB", "FourEyesError", "KnowledgeError", "KnowledgeStore", "MappingError", "NotFound", "RoleError",
           "active_kb", "mapping_signature"]
