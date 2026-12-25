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
from cmon.kb.model.store import FourEyesError, KnowledgeError, KnowledgeStoreCore, RoleError


class KnowledgeStore(ReviewMixin, QualityMixin, KnowledgeStoreCore):
    """See the module docstrings of ``store``, ``quality``, ``review`` and ``active``."""


__all__ = ["ActiveKB", "FourEyesError", "KnowledgeError", "KnowledgeStore", "MappingError", "RoleError",
           "active_kb", "mapping_signature"]
