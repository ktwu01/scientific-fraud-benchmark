# Benchmark MVP: 10-task Track S

This directory contains the frozen Track S run. See the [input audit](../../docs/evaluation.md#leakage-audit) for two remaining shortcut risks.

## Contents

- `cases.jsonl`: ten frozen cases with provenance and gold labels withheld from the model;
- `inputs.jsonl`: model-visible records with opaque IDs and no title, DOI, URL, screening summary, or label;
- `model_outputs.jsonl`: the formal `gpt-6-luna` output;
- `score.json`: deterministic verifier output;
- `leaderboard.json`: one-row leaderboard artifact;
- `source_manifest.json`: retrieval time, source hashes, control-selection protocol, and shuffle seed;
- `leaky_model_outputs.jsonl` and `leaky_score.json`: retired artifacts preserved for audit history only.

The dataset has five `positive_screened` cases and five `negative_control` cases. A positive means that Blacklight publicly reported a numerical RNG screening signal. A control means that the paper was absent from the selected Blacklight manifest. These labels are not confirmed fraud findings and do not encode author intent.

## Formal result

The model scored macro-F1 `0.65`, accuracy `0.60`, balanced accuracy `0.60`, and coverage `0.80`. It abstained on two tasks. Evidence quote grounding was `1.00` under the exact-substring verifier.

The earlier perfect score was caused by leaky inputs and is not a leaderboard result.

## Reproduce

```bash
python src/build_benchmark10.py
python src/audit_benchmark10.py
python src/run_benchmark10.py
python src/score_benchmark10.py
```

Sources:

- <https://blacklight.science/posts/papers-report-rng-data>
- <https://www.ebi.ac.uk/europepmc/webservices/rest/search>
