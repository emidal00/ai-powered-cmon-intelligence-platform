"""Append-only decision ledger with one SHA-256 hash chain per country.

Every workflow action on an incident adds one entry. Entries are never changed
or deleted: there is no API to do so, and an attempt through
``Ledger.update_entry`` or ``Ledger.delete_entry`` raises
``LedgerImmutableError`` after recording an ``access_denied`` entry.

Each entry holds ``seq`` (1, 2, 3 ... per country chain), ``at`` (UTC ISO 8601
from the server clock), ``country``, ``incident_id``, ``actor``,
``actor_role``, ``action``, ``payload``, ``prev_hash`` and ``hash``. ``hash``
is the SHA-256 of the canonical JSON of the entry without ``hash`` (sorted
keys, separators ``(",", ":")``, ASCII-only with ``\\uXXXX`` escapes). The
browser preview in ``web/index.html`` computes identical hashes.

**Tamper-evident, not tamper-proof.** The chain makes a change to a stored
entry detectable: ``verify`` recomputes every hash and names the first bad
sequence number. It does not stop anyone who can rewrite the whole store and
recompute every hash. This is an in-memory prototype. Production protection,
namely restricted insert-only write access, independent copies (SIEM and
write-once storage) and external anchoring of chain heads checked by an
independent job, is out of scope here (docs/next-phase/production-readiness.md
section 2).

Entries are kept as their canonical JSON text, so a "stored byte" is exactly
what the hash covers. Readers get fresh, read-only ``LedgerEntry`` views:
changing what a reader holds cannot change the ledger.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Mapping

GENESIS_HASH = "0" * 64
# "unknown" is for callers whose role is not established, such as a refused
# request to change the ledger through the API (names are typed, not authenticated).
ACTOR_ROLES = ("system", "analyst", "approver", "unknown")
ACTIONS = frozenset({
    # Used by the prototype workflow today:
    "opened", "system_recommended", "reviewed", "submitted", "returned", "approved", "access_denied",
    # Interface I-12 (next phase): review tiers, situations, calls and follow-up.
    "tier_assigned", "group_reviewed", "correlation_accepted", "correlation_rejected",
    "candidates_snapshot", "administrator_called", "follow_up_complete",
    "review_needed",  # one per update listing new alert IDs (R3.17, sprint-plan 9.4 O-5)
    # Linked follow-up review after material new evidence (SD-4b, SD-8; sprint-plan 9.5.2, 9.6.6 Q7).
    "follow_up_required", "follow_up_trigger",
    # Genesis of a broken-chain side log (sprint-plan 9.8 Q7).
    "side_log_opened",
    # Reserved by the architecture (section 4) for later backlog items:
    "tier_computed", "group_acknowledged", "lifecycle_changed", "closed",
    "feedback_submitted", "feedback_validated", "feedback_approved",
})
TAMPER_NOTE = "tamper-evident, not tamper-proof"
# While a country's chain fails verification nothing is appended to it (sprint-plan 9.8 Q7): these
# actions go to that country's side log instead; any other append is refused.
SIDE_LOG_ACTIONS = frozenset({"access_denied", "administrator_called"})
SIDE_LOG_RECORD = "side-log"


def side_file_sha256(rows: list[tuple[str, str]]) -> str:
    """SHA-256 of a side log as its ``.jsonl`` file: each stored entry body, one per line (Q7a)."""
    return sha256_hex("".join(body + "\n" for body, _ in rows))


class ChainBrokenError(ValueError):
    """An append other than a refusal or a call was attempted on a broken chain (9.8 Q7)."""


_FIELDS = {"seq": int, "at": str, "country": str, "incident_id": str, "actor": str, "actor_role": str,
           "action": str, "payload": dict, "prev_hash": str}


class LedgerError(ValueError):
    """An entry that the ledger will not accept."""


class LedgerImmutableError(LedgerError):
    """Raised on any attempt to change or delete a ledger entry."""


def canonical_json(obj: Any) -> str:
    """The exact text that is hashed. The browser preview mirrors this."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


def utc_iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class LedgerEntry:
    """Read-only view of one stored entry. ``payload`` is a read-only mapping."""

    seq: int
    at: str
    country: str
    incident_id: str
    actor: str
    actor_role: str
    action: str
    payload: Mapping[str, Any]
    prev_hash: str
    hash: str

    def to_dict(self) -> dict[str, Any]:
        """A plain, independent copy (safe to change; the ledger is unaffected)."""
        return {"seq": self.seq, "at": self.at, "country": self.country, "incident_id": self.incident_id,
                "actor": self.actor, "actor_role": self.actor_role, "action": self.action,
                "payload": _thaw(self.payload), "prev_hash": self.prev_hash, "hash": self.hash}


@dataclass(frozen=True)
class VerifyResult:
    country: str
    ok: bool
    entries: int
    first_bad_seq: int | None = None
    reason: str = ""
    head_hash: str = GENESIS_HASH

    def to_dict(self) -> dict[str, Any]:
        return {"country": self.country, "ok": self.ok, "entries": self.entries,
                "first_bad_seq": self.first_bad_seq, "reason": self.reason,
                "head_hash": self.head_hash, "assurance": TAMPER_NOTE}


class Ledger:
    """In-memory append-only ledger: one hash chain per country (tamper-evident only)."""

    def __init__(self) -> None:
        # country -> list of (canonical body without hash, hash). Append-only.
        self._chains: dict[str, list[tuple[str, str]]] = {}
        # country -> side-log name ("side-<first bad seq>") -> its own hash chain (9.8 Q7).
        self._side: dict[str, dict[str, list[tuple[str, str]]]] = {}

    # -- writing (append only) -------------------------------------------------

    def append(self, *, country: str, incident_id: str, actor: str, actor_role: str, action: str,
               payload: Mapping[str, Any], at: datetime) -> LedgerEntry:
        if not isinstance(country, str) or not country:
            raise LedgerError("every entry needs a country")
        if actor_role not in ACTOR_ROLES:
            raise LedgerError(f"unknown actor role: {actor_role!r}")
        if action not in ACTIONS:
            raise LedgerError(f"unknown ledger action: {action!r}")
        if not isinstance(actor, str) or not actor:
            raise LedgerError("every entry needs an actor")
        if self._chains.get(country):
            v = self.verify(country)
            if not v.ok:  # 9.8 Q7: never extend untrusted history
                if action not in SIDE_LOG_ACTIONS:
                    raise ChainBrokenError(f"the {country} chain failed verification at seq {v.first_bad_seq}; "
                                           f"nothing is appended to it")
                return self._side_append(v, incident_id, actor, actor_role, action, payload, at)
        chain = self._chains.setdefault(country, [])
        prev = chain[-1][1] if chain else GENESIS_HASH
        # Round-trip through canonical JSON: a deep copy that later changes to
        # the caller's payload cannot reach.
        body_obj = {"seq": len(chain) + 1, "at": utc_iso(at), "country": country, "incident_id": incident_id,
                    "actor": actor, "actor_role": actor_role, "action": action,
                    "payload": json.loads(canonical_json(dict(payload))), "prev_hash": prev}
        body = canonical_json(body_obj)
        chain.append((body, sha256_hex(body)))
        return self._view(body, chain[-1][1])

    def _side_append(self, v: VerifyResult, incident_id: str, actor: str, actor_role: str, action: str,
                     payload: Mapping[str, Any], at: datetime) -> LedgerEntry:
        """Append to ``side-<first bad seq>`` of the country, its own hash chain. Its genesis
        entry records the first bad seq, the last good and stored head hashes and the detection time."""
        base = f"side-{v.first_bad_seq}"
        logs = self._side.setdefault(v.country, {})
        names = [k for k in logs if k == base or k.startswith(base + "-")]
        name = names[-1] if names else base   # the newest side log of this break is the active one
        side = logs.get(name)
        genesis = {"side_log": name, "first_bad_seq": v.first_bad_seq, "reason": v.reason,
                   "last_good_hash": v.head_hash, "stored_head_hash": self._chains[v.country][-1][1],
                   "detected_at": utc_iso(at)}
        if side is not None:
            sv = self._verify_chain(v.country, side)
            if not sv.ok:  # Q7a: never append to a broken side log; open its successor side-<n>-<k>
                k = len(names) + 1
                prev, name = name, f"{base}-{k}"
                genesis = {**genesis, "side_log": name, "predecessor": prev,
                           "predecessor_first_bad_seq": sv.first_bad_seq,
                           "predecessor_sha256": side_file_sha256(side),
                           "predecessor_last_verified_seq": sv.first_bad_seq - 1}
                side = None
        if side is None:
            side = logs[name] = []
            self._push(side, v.country, SIDE_LOG_RECORD, "cmon-system", "system", "side_log_opened", genesis, at)
        return self._push(side, v.country, incident_id, actor, actor_role, action, {**dict(payload), "side_log": name},
                          at)

    def _push(self, chain: list[tuple[str, str]], country: str, incident_id: str, actor: str, actor_role: str,
              action: str, payload: Mapping[str, Any], at: datetime) -> LedgerEntry:
        prev = chain[-1][1] if chain else GENESIS_HASH
        body = canonical_json({"seq": len(chain) + 1, "at": utc_iso(at), "country": country,
                               "incident_id": incident_id, "actor": actor, "actor_role": actor_role,
                               "action": action, "payload": json.loads(canonical_json(dict(payload))),
                               "prev_hash": prev})
        chain.append((body, sha256_hex(body)))
        return self._view(body, chain[-1][1])

    def side_logs(self, country: str) -> list[str]:
        return list(self._side.get(country, {}))

    def side_entries(self, country: str, incident_id: str | None = None) -> tuple[LedgerEntry, ...]:
        """Readable side-log entries of the country, every side log in creation order."""
        out = []
        for side in self._side.get(country, {}).values():
            for body, digest in side:
                e = self._view(body, digest)
                if e is not None and (incident_id is None or e.incident_id == incident_id):
                    out.append(e)
        return tuple(out)

    def verify_side(self, country: str, name: str) -> VerifyResult:
        """Same checks as verify(), on one side log."""
        return self._verify_chain(country, self._side.get(country, {}).get(name, []))

    def update_entry(self, country: str, seq: int, *, actor: str, actor_role: str, at: datetime,
                     **_changes: Any) -> None:
        """Always refused: entries cannot be changed. The attempt is recorded."""
        self._refuse("update", country, seq, actor, actor_role, at)

    def delete_entry(self, country: str, seq: int, *, actor: str, actor_role: str, at: datetime) -> None:
        """Always refused: entries cannot be deleted. The attempt is recorded."""
        self._refuse("delete", country, seq, actor, actor_role, at)

    def _refuse(self, what: str, country: str, seq: object, actor: str, actor_role: str, at: datetime) -> None:
        target = self.entry(country, seq) if isinstance(seq, int) else None
        if target is not None:
            self.record_denied(country=country, incident_id=target.incident_id, actor=actor or "unknown",
                               actor_role=actor_role if actor_role in ACTOR_ROLES else "unknown",
                               attempted=f"{what} ledger entry", reason="ledger entries cannot be changed or deleted",
                               at=at, extra={"target_seq": seq, "target_incident_id": target.incident_id})
        raise LedgerImmutableError(f"ledger entries cannot be changed or deleted ({what} {country} seq {seq} refused)")

    def record_denied(self, *, country: str, incident_id: str, actor: str, actor_role: str, attempted: str,
                      reason: str, at: datetime, extra: Mapping[str, Any] | None = None) -> LedgerEntry:
        payload: dict[str, Any] = {**(extra or {}), "attempted": attempted, "reason": reason}
        return self.append(country=country, incident_id=incident_id, actor=actor, actor_role=actor_role,
                           action="access_denied", payload=payload, at=at)

    # -- reading ---------------------------------------------------------------

    @staticmethod
    def _view(body: str, digest: str) -> LedgerEntry | None:
        """A read-only view, or None if the stored text is not a readable entry (verify() says where)."""
        try:
            d = json.loads(body)
        except ValueError:
            return None
        if not isinstance(d, dict) or any(not isinstance(d.get(k), t) or isinstance(d.get(k), bool) and t is int
                                          for k, t in _FIELDS.items()):
            return None
        return LedgerEntry(seq=d["seq"], at=d["at"], country=d["country"], incident_id=d["incident_id"],
                           actor=d["actor"], actor_role=d["actor_role"], action=d["action"],
                           payload=_freeze(d["payload"]), prev_hash=d["prev_hash"], hash=digest)

    def countries(self) -> list[str]:
        return sorted(self._chains)

    def entries(self, country: str | None = None, incident_id: str | None = None) -> tuple[LedgerEntry, ...]:
        """Readable entries in chain order. ``incident_id`` filters within the country chain(s).

        A stored entry that cannot be read (for example, altered into invalid
        JSON) is skipped here rather than raising; ``verify`` reports it.
        """
        out = []
        for c in ([country] if country else self.countries()):
            for body, digest in self._chains.get(c, []):
                e = self._view(body, digest)
                if e is not None and (incident_id is None or e.incident_id == incident_id):
                    out.append(e)
        return tuple(out)

    def entry(self, country: str, seq: int) -> LedgerEntry | None:
        chain = self._chains.get(country, [])
        if isinstance(seq, int) and not isinstance(seq, bool) and 1 <= seq <= len(chain):
            return self._view(*chain[seq - 1])
        return None

    def __len__(self) -> int:
        return sum(len(c) for c in self._chains.values())

    # -- verification ----------------------------------------------------------

    def verify(self, country: str) -> VerifyResult:
        """Recompute one country's chain. Needs no other country's data.

        Returns ``ok=False`` and the first bad sequence number if any stored
        entry was altered. Tamper-evident only: a whole-chain rewrite with
        recomputed hashes passes, which is why production anchors chain heads
        externally.
        """
        return self._verify_chain(country, self._chains.get(country, []))

    @staticmethod
    def _verify_chain(country: str, chain: list[tuple[str, str]]) -> VerifyResult:
        prev = GENESIS_HASH
        for n, (body, digest) in enumerate(chain, start=1):
            bad = None
            try:
                d = json.loads(body)
            except ValueError:
                d, bad = None, "entry is not valid JSON"
            if bad is None:
                if not isinstance(d, dict):
                    bad = "entry is not a JSON object"
                elif sha256_hex(body) != digest:
                    bad = "hash does not match the entry content"
                elif d.get("seq") != n:
                    bad = f"sequence number is {d.get('seq')!r}, expected {n}"
                elif d.get("prev_hash") != prev:
                    bad = "prev_hash does not match the previous entry's hash"
                elif d.get("country") != country:
                    bad = f"entry belongs to country {d.get('country')!r}"
                elif canonical_json(d) != body:
                    bad = "entry is not in canonical form"
            if bad:
                return VerifyResult(country, False, len(chain), n, bad, prev)
            prev = digest
        return VerifyResult(country, True, len(chain), None, "", prev)

    def verify_all(self) -> dict[str, VerifyResult]:
        return {c: self.verify(c) for c in self.countries()}


def chain_version(ledger: Ledger, country: str) -> tuple[int, int]:
    """A cheap token that changes whenever ``country``'s chain changes (an append, or a stored entry altered
    or replaced): its length and the hash of its stored (body, hash) pairs. Read-only, for response caches
    only (O4); it proves nothing about integrity (use ``Ledger.verify``). Not a Ledger method, so the
    ledger's public write/read surface stays as tested."""
    chain = ledger._chains.get(country, [])
    return len(chain), hash(tuple(chain))
