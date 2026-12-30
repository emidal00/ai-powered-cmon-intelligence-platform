# Local SLM integration alternatives

Package v2, after sponsor decision. Owner: Architect. Decision record:
[ADR-007](adr/ADR-007-local-only-staged-ai.md).

**Sponsor decision 6:** local AI models are approved for architecture
evaluation and synthetic-data proof of concept only. Real bank data must stay
in an approved bank environment. Any use of a model on real data, even inside
the bank, needs a further decision (D7).

**Fixed constraints for every alternative:**
- The core (`src/cmon/`) never imports a model library, never opens a socket,
  and never calls a model. Any model sits behind an interface in a **separate
  package** (proposed `cmon_ai/`, outside the core), with a deterministic
  default implementation.
- Rules decide (ADR-001). A model never sets a recommendation, severity, event
  type, tier, root-cause rank or customer impact.
- Model output is labelled INFERRED, cites evidence that exists in the input,
  and is checked by deterministic code before anyone sees it.

## 1. Alternatives

| ID | Alternative | What the model does | Where it plugs in | Value | Main risks |
|---|---|---|---|---|---|
| A0 | **No model** (current) | Nothing | — | Fully explainable; no new risk; works under DLP now | Wording variants need dictionary entries by hand |
| A1 | **Local embeddings for retrieval** | Embeds knowledge items and alert titles. Returns the nearest approved items for an incident (K2). | Retrieval layer, behind `Retriever` (the K1 keyword retriever is the default) | Better recall of runbooks for reworded conditions | Retrieval mistakes look authoritative. A vector index per country is needed (E3). |
| A2 | **Local SLM drafting with citations** | Drafts the incident summary and investigation steps **only** from the labelled statements of the `IntelligenceReport` and retrieved approved items (K3) | After step 13, behind `Drafter` (the default is the deterministic template summary) | A readable narrative for approvers and shift handover | Hallucination, overconfident wording, prompt injection through alert text |
| A3 | **SLM as a suggestion classifier for unmatched events** | For alerts with condition class `unknown` or event type UNCLASSIFIED, suggests a condition class or recovery reading | Shown next to the alert as "suggestion (INFERRED, not used by rules)". The live event type and class stay deterministic. | Points the analyst at likely meaning; finds dictionary gaps | Analysts may anchor on a wrong suggestion |
| A4 | **Offline dictionary authoring assistant** | In a batch over (synthetic, later approved) historical titles, proposes synonyms, recovery phrases and condition patterns | Produces a **draft** dictionary version, which goes through owner validation and independent approval (sponsor decision 7) | This is how the "AI dictionaries" can be built faster without putting a model in the decision path | Proposals drift towards over-merging. Human review time is still needed. |

**Recommendation:** evaluate **A4 first, then A2**, on synthetic data only.
A4 improves the deterministic system without adding a model to the run time.
A2 is the most visible benefit for analysts. A1 depends on a knowledge base
that does not exist yet (B-10). A3 adds the most anchoring risk for the least
gain, so it waits until A4 has reduced the unmatched rate.

## 2. Interface (in the separate package, not in the core)

```python
class Drafter(Protocol):
    def draft(self, report: dict, situation_id: str) -> DraftResult: ...   # input: report_to_dict output only

@dataclass(frozen=True)
class DraftResult:
    sentences: tuple[tuple[str, tuple[str, ...]], ...]   # (text, cited refs)
    model_id: str            # name + version + weights SHA-256, or "template-v1"
    prompt_sha256: str

class TemplateDrafter: ...   # deterministic default, no model
def check_draft(report: dict, situation_id: str, result: DraftResult) -> CheckOutcome
```

`check_draft` is deterministic and rejects the draft (falling back to the
template) if any of these hold:
- a sentence cites nothing, or cites an alert ID, rule or version not in the
  report;
- a number, time, severity, recommendation, tier or customer-impact value
  differs from the report;
- the draft uses a forbidden phrase ("root cause is", "confirmed", "customer
  impact confirmed", "no impact");
- it mentions a country, resource or application not in the situation.

## 3. Deployment options inside an approved bank environment (for later)

| Option | Description | Fit |
|---|---|---|
| D-a | CPU inference server on a bank VM. Quantised model of 1–8 billion parameters with an open-source runtime. No egress. | Lowest cost and enough for A2 and A4 batch use. Latency of seconds per draft is acceptable. |
| D-b | GPU node in the bank's private cloud | Needed only for interactive A2 at volume, or for larger models |
| D-c | Model on analyst workstations | **Rejected.** Data spreads to endpoints, with no central control or logging. |
| D-d | Development/evaluation environment, synthetic data only | **The only option approved now** (sponsor decision 6) |

For every option: weights obtained through an approved channel and pinned by
SHA-256; licence reviewed; telemetry disabled; no network egress (firewall
plus a runtime check); prompts and outputs logged to the ledger (production);
read-only access to inputs; no write access to anything.

## 4. Evaluation plan (synthetic data, development environment)

| Item | Plan |
|---|---|
| Datasets | The mobile banking scenario and its variants V1–V5, plus about 200 generated situations from the extended synthetic generator (Sprint 4), plus a labelled set of about 500 synthetic alert titles with true condition class and event type. All synthetic and committed. |
| A2 metrics | Citation validity (must be 100% after `check_draft`); rejection rate of `check_draft`; unsupported-claim rate in a human review of 50 drafts by the BA role (target 0 after the check); numeric and recommendation fidelity (must be 100%); usefulness rated by the BA role against the template; latency p95; memory and CPU use |
| A4 metrics | Precision of proposed synonyms and phrases against the labelled set; change in grouping F1 and in the unmatched-condition rate on the synthetic generator after approved adoption; human review minutes per accepted entry |
| A3 metrics | Precision and recall of suggested class against labels; how often the suggestion would have been wrong on high-severity alerts |
| Gates | Results labelled "synthetic test result". No pilot without a sponsor decision on D7 and a security review. Any metric below target means no promotion. |
| Reproducibility | Fixed seeds, model ID and weights hash, prompt template version and evaluation code all in the repository. |

## 5. Guardrails

- Alert text is treated as **untrusted data**. It may contain instructions
  (prompt injection through log text). Prompts put alert text in a delimited
  data block, and `check_draft` validates the output regardless.
- No model output feeds back into the rules. A4 proposals take effect only
  as approved dictionary versions.
- Customer impact is never generated. Missing information is copied from the
  report, never generated.
- Every model run records the model ID, weights hash and prompt hash.

## 6. Risks

| Risk | Mitigation |
|---|---|
| False claims presented as fact | Deterministic check, INFERRED label, template fallback |
| Data leakage | Synthetic only now. Real data only in an approved environment after D7. No egress. |
| Over-reliance by analysts | Drafts are optional and clearly marked. Review tiers do not depend on drafts. |
| Operating cost and skills | CPU-first option; evaluate before committing hardware |
| Model and licence supply chain | Approved source, pinned hash, licence review |
| Evaluation on synthetic data overstates quality | State it plainly. Real-data evaluation needs a separate approved study. |
