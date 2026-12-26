# Product and UX review for Tala's portal (Lara): baseline, before the first portal commit

**Review basis.** The Owner's words: users should immediately understand what happened, what is affected, the probable root cause, customer impact, monitoring gaps and recommended actions. Technical evidence, rule identifiers and policy details should be reached through drill-down.

**Method.** iPhone 14 profile (390 px), Chromium. Tala's branch `tala-sprint1-portal` is still at e23cbd6 with no changes, so this baseline covers:
- the current app (T2 preview);
- the design starting point `docs/design/platform/prototype.html`.

Screenshots: `scratchpad/iso/hdr-mobile-xa-t2.html.png`, `scratchpad/iso/proto-1.png`.

| # | Rating | Where | Finding | Concrete ask |
|---|---|---|---|---|
| U1 | must | Prototype, first screen | **No intelligence above the fold.** The whole first phone screen is chrome: proposal banner, breadcrumb, Assistant, the "show sources" checkbox and the intro paragraph. The situation card ("Funds transfers failing in Mobile Banking") starts below the fold | The first screen shows the situation headline plus the 6 answers (happened, affected, cause with confidence, customer impact, gaps, action). Move the intro text behind an info icon |
| U2 | must | Prototype header | The intro text is squeezed into about 45% of the width beside the checkbox, so it wraps over 12 lines | Stack them on screens under 600 px |
| U3 | must | Current app header | "20 alert groups" sits beside a legend that sums to 13; the 7 recovery groups are never named (see `reviews/qa-preview-iso-rec.md`) | Any count on the portal names its parts: "13 problem (1 call, 11 monitor, 1 no action) + 7 recovery" |
| U4 | must | Both | Customer impact must read **UNKNOWN** without an evidence field, and must cite the field when it is known (for example "14% failed transfers, VD-07") | Show it as its own answer row, never merged into "affected" |
| U5 | should | Prototype | "Show where each answer comes from" is **on** by default, which puts provenance on the overview | Default off; make provenance a tap on each answer (the drill-down) |
| U6 | should | Prototype | The "Assistant" button is prominent, but it is a FUTURE AI capability. It reads as built | Put it under More with a FUTURE AI tag, or hide it in the preview |
| U7 | should | Prototype | "Design proposal, not the built product" appears twice on the first screen | Once, in the banner |
| U8 | should | Current app | The first screen is operational ("1 alert group needs an administrator call", counts, group list). It gives no cause, impact or gaps | The portal overview replaces this as the landing page. Keep the alert groups one level down |
| U9 | could | Prototype | The bottom navigation (Summary, Brief, Gaps, Review, More) maps well onto the Owner's priorities | Keep it. "Review" leads to the existing four-eyes workflow unchanged |
| U10 | could | Both | Root-cause confidence should carry its method label: "rule-based (F1–F7), moderate", not a bare score | One-line label plus a "why" drill-down |

I will review the portal on the phone as soon as it has a commit or a served preview.

Lara (Product and UX review)
