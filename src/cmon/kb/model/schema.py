"""SQLite schema, states and vocabularies of the knowledge model (kb-contract.md sections 2 and 5).

stdlib ``sqlite3`` only. One database per deployment (``--kb-db PATH``, WAL mode) or ``:memory:`` for tests.
Forward-only migrations are listed in ``MIGRATIONS``; ``schema_version`` records what was applied.
"""
from __future__ import annotations

# --- lifecycles (contract 2.3) ---------------------------------------------------------------------------------
DOC_UPLOADED, DOC_PROCESSING, DOC_EXTRACTED, DOC_FAILED = "UPLOADED", "PROCESSING", "EXTRACTED", "FAILED"
PENDING_REVIEW, REQUIRES_CLARIFICATION = "PENDING_REVIEW", "REQUIRES_CLARIFICATION"
APPROVED, REJECTED = "APPROVED", "REJECTED"
FACT_STATES = (PENDING_REVIEW, REQUIRES_CLARIFICATION, APPROVED, REJECTED)
DRAFT, ACTIVE, SUPERSEDED = "DRAFT", "ACTIVE", "SUPERSEDED"
VERSION_STATES = (DRAFT, PENDING_REVIEW, APPROVED, ACTIVE, SUPERSEDED, REJECTED)
VERSION_TRANSITIONS = {DRAFT: {PENDING_REVIEW, REJECTED}, PENDING_REVIEW: {APPROVED, REJECTED, DRAFT},
                       APPROVED: {ACTIVE, REJECTED}, ACTIVE: {SUPERSEDED},
                       SUPERSEDED: {ACTIVE},  # only by rollback: the stored snapshot is re-activated (Lara ruling 2)
                       REJECTED: set()}
FACT_TRANSITIONS = {PENDING_REVIEW: {REQUIRES_CLARIFICATION, APPROVED, REJECTED},
                    REQUIRES_CLARIFICATION: {PENDING_REVIEW, REJECTED}, APPROVED: set(), REJECTED: set()}
# An approved fact is never rejected or deleted; it leaves active knowledge only by an explicit retire (four-eyes).

# --- evidence (contract 2.2, business rules 4) -----------------------------------------------------------------
DOCUMENTED, APPROVED_ALIAS, INFERRED = "DOCUMENTED", "APPROVED_ALIAS", "INFERRED"
ADMIN_PROVIDED, CONFLICTING, UNKNOWN = "ADMIN_PROVIDED", "CONFLICTING", "UNKNOWN"
EVIDENCE_CLASSES = (DOCUMENTED, APPROVED_ALIAS, INFERRED, ADMIN_PROVIDED, CONFLICTING, UNKNOWN)
ACTIVE_CLASSES = (DOCUMENTED, APPROVED_ALIAS, ADMIN_PROVIDED)  # contract 4: what reaches analysis
METHODS = ("TABLE_MAPPING", "TEXT_RULE", "ADMIN", "CLARIFICATION", "ALIAS_CONFIRMED", "OCR")

# --- vocabularies (contract 2.1) -------------------------------------------------------------------------------
ENTITY_TYPES = ("application", "business_service", "technical_service", "ci", "external_system", "location", "team")
CI_TYPES = ("server", "vm", "host", "db_instance", "middleware", "network_device", "load_balancer", "storage",
            "cluster", "container_platform", "virtualization")
LOC_TYPES = ("country", "site", "datacenter", "environment")
RELATIONSHIP_TYPES = ("depends_on", "hosted_on", "runs_on", "part_of", "supports", "communicates_with",
                      "failover_of", "shared_by", "owned_by", "located_in", "monitored_as",
                      # business rules 1 (architecture flows), the cmon.catalogue/1 dependency types
                      "calls", "stores_in", "uses_storage", "routes_via", "load_balanced_by", "publishes_to",
                      "consumes_from", "authenticates_via")
SINGLE_VALUED_RELATIONSHIPS = ("hosted_on", "runs_on", "located_in", "owned_by")
MULTI_VALUED_ATTRIBUTES = ("monitored_by", "ip_address", "business_services", "application_ids",
                           # monitoring_tool vocabulary: one fact per entry, merged by ActiveKB
                           "severity_map", "metric_unit", "recovery_terms", "recovery_pair", "glossary",
                           # CMON dictionary entries (cmon.kb.legacy): one fact per entry, keyed inside the value
                           "dictionary_entry")
# P-6: never extracted, whatever the mapping says. Listed as "not extracted (out of scope)".
OUT_OF_SCOPE_HEADERS = ("eol", "end_of_life", "eol_date", "end_of_support", "version", "software_version",
                        "os_version", "patch", "patch_level", "firmware", "firmware_version", "licence", "license",
                        "cost", "hardware_lifecycle")
REASON_CODES = ("UNSUPPORTED_FORMAT", "IMAGE_NOT_READ", "NO_MAPPING", "EMPTY", "DUPLICATE_ROW", "INVALID_VALUE",
                "AMBIGUOUS_IDENTITY", "CONFLICT", "OUT_OF_SCOPE_COUNTRY", "ADMIN_SKIPPED", "OUT_OF_SCOPE_FIELD",
                "STATEMENT_NOT_EXTRACTED", "OCR_IDENTIFIER_UNVERIFIED", "OCR_LABEL_ONLY", "PERSONAL_DATA",
                "DIAGRAM_EDGES_NOT_READ", "TYPE_NOT_CONFIRMED", "MONITORING_UNMAPPED", "TOOL_NOT_STATED")
REJECT_CODES = ("incorrect", "incomplete", "duplicate", "out_of_scope", "other")  # business rules A-3
ROLES = ("kb_viewer", "kb_editor", "kb_validator", "kb_approver", "kb_auditor", "kb_admin")
# SD-13: the KB administrator, scoped to a country, acts alone in every KB role
ADMIN_COVERS = ("kb_viewer", "kb_editor", "kb_validator", "kb_approver", "kb_auditor")  # kb_validator: contract 10 R-1

MIGRATIONS = [
    (1, """
CREATE TABLE users (person_key TEXT PRIMARY KEY, name TEXT NOT NULL, roles TEXT NOT NULL, countries TEXT NOT NULL);
CREATE TABLE documents (
    document_id TEXT PRIMARY KEY, name TEXT NOT NULL, size INTEGER NOT NULL, type TEXT NOT NULL,
    uploaded_by TEXT NOT NULL, uploaded_at TEXT NOT NULL, countries TEXT NOT NULL, applications TEXT NOT NULL,
    series_key TEXT NOT NULL, series_seq INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT);
CREATE INDEX ix_documents_series ON documents (series_key, series_seq);
CREATE TABLE uploads (id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(document_id),
    actor TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE blobs (document_id TEXT PRIMARY KEY REFERENCES documents(document_id), content BLOB NOT NULL);
CREATE TABLE blocks (document_id TEXT NOT NULL REFERENCES documents(document_id), block_id TEXT NOT NULL,
    kind TEXT NOT NULL, locator TEXT NOT NULL, content TEXT NOT NULL, ord INTEGER NOT NULL,
    PRIMARY KEY (document_id, block_id));
CREATE TABLE mappings (signature TEXT PRIMARY KEY, mapping TEXT NOT NULL, confirmed_by TEXT NOT NULL,
    confirmed_at TEXT NOT NULL);
CREATE TABLE runs (run_id INTEGER PRIMARY KEY, country TEXT NOT NULL, document_ids TEXT NOT NULL,
    status TEXT NOT NULL, actor TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
    reconciliation TEXT, error TEXT);
CREATE TABLE entities (entity_id TEXT PRIMARY KEY, type TEXT NOT NULL, subtype TEXT, country TEXT,
    primary_id TEXT NOT NULL, key TEXT NOT NULL, name TEXT, created_at TEXT NOT NULL, merged_into TEXT);
CREATE INDEX ix_entities_country_type ON entities (country, type);
CREATE INDEX ix_entities_key ON entities (key);
CREATE TABLE entity_keys (key TEXT NOT NULL, entity_id TEXT NOT NULL REFERENCES entities(entity_id),
    kind TEXT NOT NULL, PRIMARY KEY (key, entity_id));
CREATE TABLE aliases (id INTEGER PRIMARY KEY, entity_id TEXT NOT NULL REFERENCES entities(entity_id),
    alias_key TEXT NOT NULL, alias_text TEXT NOT NULL, tool TEXT, resource_id TEXT, country TEXT,
    status TEXT NOT NULL, maker TEXT NOT NULL, approved_by TEXT, source TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (entity_id, alias_key, tool));
CREATE INDEX ix_aliases_tool ON aliases (tool, resource_id);
CREATE INDEX ix_aliases_key ON aliases (alias_key, status);
CREATE TABLE facts (fact_id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, predicate TEXT NOT NULL,
    object TEXT, value TEXT, attributes TEXT NOT NULL, country TEXT, evidence_class TEXT NOT NULL,
    status TEXT NOT NULL, confidence TEXT, method TEXT NOT NULL, protected INTEGER NOT NULL DEFAULT 0,
    makers TEXT NOT NULL, edited_by TEXT NOT NULL, confirmed_by TEXT NOT NULL, approved_by TEXT,
    review_flags TEXT NOT NULL, reject_code TEXT, reason TEXT, created_at TEXT NOT NULL);
CREATE INDEX ix_facts_country_status ON facts (country, status);
CREATE INDEX ix_facts_subject ON facts (subject, predicate);
CREATE INDEX ix_facts_object ON facts (object);
CREATE TABLE provenance (id INTEGER PRIMARY KEY, fact_id TEXT NOT NULL REFERENCES facts(fact_id),
    document_id TEXT, document_version INTEGER, block_id TEXT, locator TEXT NOT NULL, text TEXT NOT NULL,
    method TEXT NOT NULL, extracted_at TEXT NOT NULL, run_id INTEGER, ref TEXT,
    UNIQUE (fact_id, document_id, block_id, locator, ref));
CREATE INDEX ix_provenance_fact ON provenance (fact_id);
CREATE INDEX ix_provenance_document ON provenance (document_id);
CREATE TABLE merge_proposals (id INTEGER PRIMARY KEY, a TEXT NOT NULL, b TEXT NOT NULL, score REAL NOT NULL,
    basis TEXT NOT NULL, status TEXT NOT NULL, proposed_by TEXT NOT NULL, decided_by TEXT, decided_at TEXT,
    reason TEXT, created_at TEXT NOT NULL, UNIQUE (a, b));
CREATE TABLE clarifications (q_id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, kind TEXT NOT NULL,
    country TEXT, about TEXT NOT NULL, question TEXT NOT NULL, options TEXT NOT NULL, asked_reason TEXT NOT NULL,
    evidence TEXT NOT NULL, priority INTEGER NOT NULL, status TEXT NOT NULL, answer TEXT, answered_by TEXT,
    answered_at TEXT, created_at TEXT NOT NULL);
CREATE TABLE corrections (correction_id INTEGER PRIMARY KEY, match_key TEXT NOT NULL, subject TEXT NOT NULL,
    field TEXT NOT NULL, value TEXT, object TEXT, fact_id TEXT NOT NULL REFERENCES facts(fact_id),
    by TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL);
CREATE INDEX ix_corrections_key ON corrections (match_key, status);
CREATE TABLE kb_versions (version_id TEXT PRIMARY KEY, country TEXT NOT NULL, number INTEGER NOT NULL,
    status TEXT NOT NULL, kind TEXT NOT NULL, created_from_run INTEGER, parent_version TEXT, rollback_of TEXT,
    diff_summary TEXT, created_by TEXT NOT NULL, created_at TEXT NOT NULL, submitted_by TEXT, approved_by TEXT,
    activated_at TEXT, reason TEXT, UNIQUE (country, number));
CREATE TABLE retirements (version_id TEXT NOT NULL REFERENCES kb_versions(version_id),
    fact_id TEXT NOT NULL REFERENCES facts(fact_id), by TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL,
    PRIMARY KEY (version_id, fact_id));
CREATE TABLE version_facts (version_id TEXT NOT NULL REFERENCES kb_versions(version_id),
    fact_id TEXT NOT NULL REFERENCES facts(fact_id), PRIMARY KEY (version_id, fact_id));
CREATE INDEX ix_version_facts_fact ON version_facts (fact_id);
CREATE TABLE audit (seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL, role TEXT,
    country TEXT, action TEXT NOT NULL, object_ids TEXT NOT NULL, before_hash TEXT, after_hash TEXT,
    reason TEXT, detail TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TRIGGER audit_append_only_u BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END;
CREATE TRIGGER audit_append_only_d BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END;
"""),
    # 2: OCR candidates whose identifiers match nothing known. They create no entity, merge or question
    # (QA ruling 2026-12-26); they wait for review as INFERRED candidates with their provenance.
    (2, """
CREATE TABLE candidates (candidate_id INTEGER PRIMARY KEY, country TEXT NOT NULL, document_id TEXT NOT NULL,
    block_id TEXT NOT NULL, locator TEXT NOT NULL, text TEXT NOT NULL, claims TEXT NOT NULL, method TEXT NOT NULL,
    evidence_class TEXT NOT NULL DEFAULT 'INFERRED', status TEXT NOT NULL DEFAULT 'PENDING_REVIEW', reason TEXT,
    run_id INTEGER, created_at TEXT NOT NULL, decided_by TEXT, decided_at TEXT,
    UNIQUE (country, document_id, block_id, claims));
CREATE INDEX ix_candidates_country ON candidates (country, status);
"""),
    # 3: contract 10 (Adam, 2026-12-25): validation signature and automated checks on versions, activated_by,
    # pending retirements, multi-request batches; persistent ingest registry and extraction cache.
    (3, """
ALTER TABLE kb_versions ADD COLUMN validated_by TEXT;
ALTER TABLE kb_versions ADD COLUMN validated_at TEXT;
ALTER TABLE kb_versions ADD COLUMN activated_by TEXT;
ALTER TABLE kb_versions ADD COLUMN quality_checks TEXT;
ALTER TABLE documents ADD COLUMN sha256 TEXT;
ALTER TABLE documents ADD COLUMN batch_id TEXT;
ALTER TABLE blocks ADD COLUMN method TEXT;
ALTER TABLE blocks ADD COLUMN confidence TEXT;
CREATE TABLE pending_retirements (fact_id TEXT NOT NULL REFERENCES facts(fact_id), country TEXT NOT NULL,
    by TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL, version_id TEXT,
    PRIMARY KEY (fact_id, status, at));
CREATE INDEX ix_pending_retirements ON pending_retirements (country, status);
CREATE TABLE batches (batch_id TEXT PRIMARY KEY, actor TEXT NOT NULL, countries TEXT NOT NULL,
    opened_at TEXT NOT NULL, last_at TEXT NOT NULL, files INTEGER NOT NULL, bytes INTEGER NOT NULL,
    status TEXT NOT NULL, closed_reason TEXT);
CREATE TABLE ingest_uploads (event INTEGER PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE extraction_cache (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE document_meta (document_id TEXT PRIMARY KEY REFERENCES documents(document_id), format TEXT,
    suggestion TEXT, flags TEXT NOT NULL, reconciliation TEXT NOT NULL, notes TEXT NOT NULL, upload_event TEXT);
"""),
    # 4: per-country document links (Tala's run): one document, one scope row per country. An upload from
    # another country adds its link and never changes an existing one. Backfilled from documents.countries.
    (4, """
CREATE TABLE document_scopes (document_id TEXT NOT NULL REFERENCES documents(document_id), country TEXT NOT NULL,
    applications TEXT NOT NULL, series_key TEXT NOT NULL, series_seq INTEGER NOT NULL, added_by TEXT NOT NULL,
    added_at TEXT NOT NULL, PRIMARY KEY (document_id, country));
CREATE INDEX ix_document_scopes_country ON document_scopes (country, series_key);
INSERT INTO document_scopes SELECT d.document_id, c.value, d.applications, d.series_key, d.series_seq,
    d.uploaded_by, d.uploaded_at FROM documents d, json_each(d.countries) c;
"""),
    # 5: every identifier form an entity was named by (primary, a first-label match), and whether a documented
    # inventory row used it, so the primary identifier is chosen deterministically whatever the order.
    (5, """
CREATE TABLE entity_forms (entity_id TEXT NOT NULL REFERENCES entities(entity_id), key TEXT NOT NULL,
    display TEXT NOT NULL, documented INTEGER NOT NULL, PRIMARY KEY (entity_id, key));
INSERT INTO entity_forms SELECT entity_id, key, primary_id, 1 FROM entities;
"""),
    # 6: KB-D4 performance. Proposal blocking key (filled by the store), lookup indexes.
    (6, """
ALTER TABLE entities ADD COLUMN block TEXT;
CREATE INDEX ix_entities_block ON entities (type, country, block);
CREATE INDEX ix_entity_keys_key ON entity_keys (key, kind);
CREATE INDEX ix_facts_method ON facts (method);
CREATE INDEX ix_merge_proposals_ab ON merge_proposals (a, b);
CREATE INDEX ix_aliases_entity ON aliases (entity_id);
CREATE INDEX ix_entities_merged ON entities (merged_into);
CREATE TABLE listed_findings (country TEXT PRIMARY KEY, listed TEXT NOT NULL, updated_at TEXT NOT NULL);
"""),
    (7, """
ALTER TABLE kb_versions ADD COLUMN method TEXT;
"""),
]
# SD-13a ruling 1: kb_editor and kb_approver are equivalent to kb_admin (compatibility); kb_viewer stays read-only
ADMIN_EQUIVALENT = ("kb_admin", "kb_editor", "kb_approver")
SCHEMA_VERSION = MIGRATIONS[-1][0]
