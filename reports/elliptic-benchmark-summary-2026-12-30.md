# Elliptic benchmark receipt

Dataset: `elliptic-bitcoin-v1`

The raw archive was downloaded from Kaggle dataset version 1 and stored under
`data/raw/elliptic/`, which is ignored by Git. Archive SHA256 is
`70ed052c52002392720615a03261039b62d1ad594f6081ad021cb174a8ad5717`.

The adapter loaded 46,564 labeled transactions and 234,355 total edges. Unknown
labels were excluded from supervised metrics. The temporal split uses time
steps 1–30 for training, 31–37 for calibration and 38–49 for test.

The benchmark excluded the documented future-derived feature groups `f23–f94`
and `f131–f166`. It used the selected hybrid path with graph-degree proxy,
calibrated LightGBM and Logistic Regression. Five seeds were executed. The
models produced identical rankings across those seeds because the fitted
configuration was deterministic on this fixed cohort.

| Method | Precision@100 | Recall@100 | PR-AUC | Brier | ECE | False-negative cost |
|---|---:|---:|---:|---:|---:|---:|
| Rules proxy | 0.0100 | 0.0012 | 0.0479 | 0.0712 | 0.1028 | 8369 |
| Calibrated LightGBM | 0.9900 | 0.1196 | 0.5537 | 0.0368 | 0.0214 | 7291 |
| Calibrated Logistic Regression | 0.5700 | 0.0688 | 0.1267 | 0.0812 | 0.1212 | 7753 |

The benchmark uses 36,624 edges whose endpoints are both in the labeled cohort.
Each degree contribution is restricted to the temporal snapshot where both
endpoint transactions have appeared. LightGBM had mean p95 inference latency of
approximately 121 ms across five local single-process runs. This is a benchmark
observation, not a production SLO.

## Interpretation

The LightGBM result is evidence that the selected method ranks this anonymized
crypto cohort better than the implemented rules proxy and Logistic Regression
under the stated temporal split. It is not evidence of performance on bank AML
data. The Kaggle metadata documents future-derived feature risks and unknown
feature semantics. The evaluation remains `EXPLORATORY_ONLY` and
`auto_disposition=false`.

Source artifacts:

- `research/reports/elliptic-bitcoin-v1/elliptic-receipt.json`
- `research/reports/elliptic-bitcoin-v1/benchmark-realtime.json`
- `research/reports/elliptic-bitcoin-v1/benchmark-realtime-multiseed.json`
