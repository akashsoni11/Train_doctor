# Dataset grouping and frozen splits

Reproduce with `.venv/bin/python scripts/prepare_splits.py`.

| Partition | Programs | All logs | Eligible five-epoch logs | Baselines | Mutated |
|---|---:|---:|---:|---:|---:|
| Training | 41 | 10,168 | 10,060 | 3,122 | 6,938 |
| Validation | 9 | 1,647 | 1,637 | 590 | 1,047 |
| Test | 9 | 2,412 | 2,276 | 648 | 1,628 |
| Total | 59 | 14,227 | 13,973 | 4,360 | 9,613 |

## Provenance and grouping

Source `docs/PROVENANCE.md` defines each StackOverflow ID as the seed-program
identifier. All 59 observed IDs resolve to seed metadata and existing seed files.
Manifest filenames agree with these IDs, and per-program log counts agree with
metadata. Every file checksum is revalidated against the audit before splitting.
This validates source-declared lineage, not independent semantic code similarity
between programs. The metadata row without observed logs is not a split group.

Previously explored program 31556268 is reserved for training. Baselines and
mutations from a program always share its split, including quarantined records.
No individually held-out training curves were opened during this step.

## Eligibility policy

Policy is versioned in `configs/dataset_policy_v1.json`.

- Keep all 14,227 records in the run index.
- Quarantine 247 logs with ambiguous epoch ordering/duplicates. Never infer a
  restart boundary, average repeated epochs, or reorder rows automatically.
- Conservatively apply this quarantine to full-log ordering problems, even after
  epoch 4. This uses retrospective quality metadata for cohort eligibility;
  later log rows must never become features. Report this coverage limitation.
- Retain 5 short logs in the index, excluded from the primary benchmark. Their
  termination causes remain unknown.
- For identical files with matching labels, retain the lexicographically first
  source ID. Exclude `44164749_Loss_0081.csv` and
  `64522751_Regularization_0015.csv`; both duplicate sets are within programs.
- Conflicting duplicate labels quarantine all copies; duplicates spanning program
  IDs stop split creation until lineage is reviewed. Neither occurs here.

## Split selection and freeze

Fixed seed: 20261220. Shuffle program IDs with the training reservation fixed.
Use the first permutation with baseline and all seven mutation families present
in each eligible partition (the second permutation met this condition). Selection
uses source labels and eligibility metadata, not metric values or model results.
Group fractions are approximately 70/15/15; run fractions differ by program size.

The split and index refuse overwriting with different contents. Checksums, source
revision, policy and reservation hashes are in `data/manifests/split_summary.json`.
No scaler, imputer, model or threshold has been fitted.

All seven families are represented, but support is uneven: Activation has only
24 eligible training examples, versus 146 validation and 142 test examples.
Keep this split fixed; report the limitation and per-class support. Training-fold
comparisons must handle absent/rare classes explicitly. Do not optimize splits
based on held-out model performance.

## Outputs

- `data/manifests/splits.csv`: one row per program and assigned split.
- `data/manifests/run_index.csv`: one row per source log, with opaque run ID,
  provenance, labels, coverage, eligibility and exclusion reasons. This is
  metadata, not a model feature table. IDs, paths, hashes, architecture and source
  labels must not enter the initial metric-only predictors.
- `data/manifests/split_summary.json`: counts and reproducibility checksums.

## Remaining dataset work

Build canonical epoch tables, prefix features and sequence arrays. Preserve
missing/non-finite masks. Fit learned preprocessing inside training folds only.
Create a blinded symptom audit; all symptom labels are currently unknown.
The CSV index is an inspectable manifest; planned processed Parquet tables have
not yet been produced.
