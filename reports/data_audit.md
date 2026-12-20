# Initial Deep4ge audit

Source: https://github.com/SigmaJahan/deep4ge

Revision: `67ca7b72a610ba9f1f4bd7f2cb41d0646c66a30b`

Acquired and audited: 19 December 2026. Source repository includes an MIT license;
for framework code. Generated data is CC BY 4.0, as specified in
`reference/deep4ge/data/LICENSE_DATASET_CC_BY_4.0.md`; both license texts and
checksums are preserved in the machine-readable audit. Separate
source-program provenance and redistribution terms still require review.

| Source label | Complete prefix | Incomplete record | Short run | Total |
|---|---:|---:|---:|---:|
| Mutated | 9,615 | 230 | 0 | 9,845 |
| Baseline | 4,360 | 17 | 5 | 4,382 |
| Total | 13,975 | 247 | 5 | 14,227 |

There are 59 distinct `so_id` values. All manifest paths resolve to readable logs
within the source checkout; no unexpected mutation labels or missing group IDs
were found. These source IDs are candidate program groups, pending lineage review.

247 logs have duplicate or unordered epochs; 168 of these also fail the contiguous
prefix check. These issue counts overlap. They are conservatively quarantined;
no epoch deduplication or aggregation is applied. Repeated epochs can represent
ambiguous training boundaries and need inspection before selecting any segment.
The current audit flags ordering problems anywhere in a log, even after the
cutoff; this is a conservative first pass rather than the final eligibility rule.

Two byte-identical trace sets were found, both contained within individual
program IDs. Resolve them before assigning splits. No symptom or termination
cause is inferred from mutation status or log length. All symptoms remain unknown.

## Next dataset work

- Verify `so_id` lineage using source metadata without exposing held-out curves.
- Resolve repeated epochs and exact duplicates with a documented policy.
- Select training-only groups before manually inspecting or plotting traces.
- Produce the three development trace plots and a blinded symptom-review form.
- Freeze grouped splits, then build canonical run/epoch tables and aligned inputs.

## Validation

Five standard-library unit tests pass: numeric states, complete prefixes with
missing/non-finite values, short logs, invalid/duplicate/gapped epochs, and exclusion
of future values from prefix metric counts. Audit completed across all 14,227 logs.

This completes the initial acquisition and automated inventory, not the full
roadmap data-preparation milestone. Analysis packages and plots are still pending.
