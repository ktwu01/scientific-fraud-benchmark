# Track S evaluation plan

## Task semantics

Track S is a fixed-bundle classification task. The gold distinction is `positive_screened` versus `negative_control`. A positive means that the selected Blacklight manifest reports a numerical screening signal. A control means that the paper is absent from that manifest. These labels are not confirmed-fraud findings.

The formal MVP input contains an opaque task ID, journal, year, and abstract. Title, DOI, URL, screening summary, and gold fields are withheld. The run is therefore an abstract/metadata-only baseline, not an investigation track.

## Leakage audit

Run `python src/audit_benchmark10.py` on the committed files before rebuilding anything. It reads the cases, inputs and source manifest offline. Before a model run, check that `input_contract` passes. This covers the case count, label balance, unique opaque IDs, row alignment, public fields and an integer shuffle seed. Each input must match the corresponding case on exactly `case_id`, `journal`, `year` and `abstract`. A contract violation exits nonzero. Passing those checks still leaves the following risks.

| Probe on the ten v1 records | Correct | Same rule after one change |
|---|---:|---:|
| Replay the public shuffle using row position | 10/10 | 4/10 after sorting records by case ID |
| Predict screened if `journal.istitle()`, control otherwise | 9/10 | 5/10 after `journal.casefold()` |

**Order.** The [builder](../src/build_benchmark10.py) concatenates five screened records and five controls. Shuffling that label sequence with the manifest seed (`20261217`) predicts labels by position without reading any paper. This requires knowledge of the construction and access to the original positions. The [runner](../src/run_benchmark10.py) sends one record per request and omits the row number. The replay demonstrates a risk for consumers of the ordered file.

**Journal formatting.** Four screened records and no controls pass Python's title-case test. This cue is visible in a single request. Folding case makes the rule predict control for every record. Other differences such as journal suffixes remain.

Both rules were examined on the same small sample. The comparisons change copies in memory and score against labels by case ID. They show sensitivity to presentation. They cannot establish model behavior, performance on new papers or the absence of other shortcuts. For a future split, standardize journal metadata across sources and choose the presentation order independently of labels. Keep historical inputs and scores together.

The builder records the selected controls in `cases.jsonl` and selection details in `source_manifest.json`. Scoring uses the stored records without querying Europe PMC.

## Output and verification

A valid output has one row per known case and uses one of three predictions: `positive_screened`, `negative_control`, or `abstain`. It includes normalized probabilities for all three values, confidence in `[0,1]`, evidence strings, a reason, model ID, and dataset version.

The verifier rejects unknown, duplicate, missing, or extra case IDs. It rejects invalid probabilities, confidence values, prediction enums, evidence types, model metadata, and dataset versions. It reports evidence quote grounding separately by checking exact occurrence in the supplied abstract.

## Leaderboard rubric

The primary metric is macro-F1 over the two non-abstain labels. Abstentions count as errors for this metric. The leaderboard also reports accuracy, balanced accuracy, per-class precision/recall/F1, confusion matrix, coverage, abstention rate, selective accuracy, Brier score, log loss, invalid rate, and evidence-grounding rate.

The leaderboard names the task `screening-signal classification`. It does not use the phrase fraud-detection accuracy. Explanation quality is not inferred from a free-text reason.

## Reproduction command

```bash
python src/build_benchmark10.py
python src/audit_benchmark10.py
python src/run_benchmark10.py
python src/score_benchmark10.py
```

The ten-task release is a smoke test. Expansion to 50 or 500 tasks requires another leakage audit and a review of abstract availability, frozen control selection, source hashes, and retrieval permissions.
