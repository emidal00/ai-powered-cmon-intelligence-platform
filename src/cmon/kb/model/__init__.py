"""Unified knowledge model of the administrator-managed Knowledge Base (kb-contract v2, ADR-014).

``KnowledgeStore(path)`` is the whole model: SQLite persistence, prototype roles, audit, documents and blocks,
processing runs with reconciliation, entity resolution, facts with provenance, quality checks and
clarifications, review actions, per-country KB versions, approval, activation and rollback.
``active_kb(store, country)`` / ``cmon.kb.active(country)`` is the only read interface for operational code.
"""
from __future__ import annotations

from cmon.kb.model.active import KB_APPROVAL, ActiveKB, active_kb, compose_reference
from cmon.kb.model.extract import MappingError, mapping_signature
from cmon.kb.model.auto import AutoMixin
from cmon.kb.model.quality import QualityMixin
from cmon.kb.model.review import ReviewMixin
import functools
import inspect

from cmon.kb.model.store import FourEyesError, KnowledgeError, KnowledgeStoreCore, NotFound, RoleError, actor_of


class KnowledgeStore(AutoMixin, ReviewMixin, QualityMixin, KnowledgeStoreCore):
    """See the module docstrings of ``store``, ``quality``, ``review`` and ``active``.

    Every mutation takes ``actor`` as a name or as ``{name, role}`` (contract 10 R-2). With a role, the action
    must be one that role may do, the person must hold it, and the audit records it."""


# mutation -> its actor parameter
MUTATIONS = {"upload": "actor", "confirm_mapping": "actor", "process": "actor", "decide_merge": "actor",
             "raise_clarification": "actor", "answer": "actor", "confirm": "actor", "reject": "actor",
             "edit": "actor", "approve_facts": "approver", "create_draft": "actor", "retire": "actor",
             "request_retirement": "actor", "validate_version": "actor", "submit": "actor",
             "approve_version": "approver", "return_version": "approver", "reject_version": "approver",
             "activate": "actor", "rollback": "actor", "propose_fact": "actor", "confirm_item": "actor"}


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


def auto_activate_run(store: KnowledgeStore, documents, actor, countries) -> dict:
    """SD-13a/SD-14 store API: after documents are uploaded (``pipeline.ingest_files`` or ``store.upload`` +
    ``add_blocks``), run the automatic pipeline for them: confirm safe mappings, process, check, and publish a new
    ACTIVE version per affected country. ``documents``: ``[{document_id, status: "uploaded", mapping_proposals}]``.
    Returns ``{method, mappings, versions: {country: version_id | None}}``."""
    return store.auto_run(documents, actor, countries)


def compose_active_reference(store: KnowledgeStore, country: str):
    """SD-14 store API: the ``ReferenceData`` composed from the country's ACTIVE KB version (outside the JSON
    catalogue approval check, which is unchanged), or None when the country has no active version. The
    approval record is ``active_kb(store, country).approval``; exclusions are in ``.reference_exclusions``."""
    k = active_kb(store, country)
    return k.reference() if k is not None else None


__all__ = ["ActiveKB", "FourEyesError", "KB_APPROVAL", "KnowledgeError", "KnowledgeStore", "MappingError", "NotFound",
           "RoleError", "active_kb", "auto_activate_run", "compose_active_reference", "compose_reference",
           "mapping_signature"]
