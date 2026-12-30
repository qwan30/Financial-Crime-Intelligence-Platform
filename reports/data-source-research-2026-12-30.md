# AML data source research

Date: 2026-12-30

## Research question

Which downloadable dataset can provide an independent validation cohort for this
project without misrepresenting synthetic data as real bank data?

## Measured findings

| Source | Data status | Labels and structure | Access and license evidence | Decision |
|---|---|---|---|---|
| [Elliptic Bitcoin Data Set](https://www.kaggle.com/datasets/ellipticco/elliptic-data-set) | Anonymized Bitcoin blockchain transaction graph | 203,769 transactions, 234,355 directed money-flow edges, 49 time steps, 4,545 illicit labels, 42,019 licit labels, remaining unknown | Kaggle access requires an account. The listing is reported as CC BY-NC-ND 4.0. The original source says features are partially withheld for IP reasons. Verify the live Kaggle terms before use or redistribution. | **Best independent public candidate** for graph and temporal validation. It is crypto transaction data, not bank AML data. |
| [Elliptic++](https://github.com/git-disl/EllipticPlusPlus) | Extension of the Elliptic benchmark | Adds 822,942 wallet addresses and actor-level labels plus transaction and address graphs | The original repository does not state an explicit dataset license. | **Hold** until authors confirm license and redistribution terms. |
| [IBM AML-Data](https://github.com/IBM-Labs/AML-Data) | Synthetic multi-agent virtual-world data | CSV transactions with laundering tag | Dataset is synthetic and released under CDLA-Sharing-1.0. Original data links are Box and Kaggle. | Useful synthetic stress cohort. It does not satisfy real-data external validity. |
| [SAML-D](https://github.com/BOztasUK/Anti_Money_Laundering_Transaction_Data_SAML-D) | Synthetic transaction-monitoring data | 9.5M transactions, 28 typologies, suspicious flag, graph structures | Public repository and Kaggle download are documented. License must be checked from the live dataset record before ingestion. | Useful synthetic typology holdout. It does not satisfy real-data external validity. |
| [SynthAML](https://www.nature.com/articles/s41597-023-02569-2) | Synthetic data fitted from Spar Nord bank distributions | 20,000 alerts and over 16M transactions, alert outcome and transaction history | Data is distributed through Figshare. The paper states there are no real public bank AML datasets and describes the release as synthetic. | Useful independent synthetic cohort. It does not satisfy real-data external validity. |
| [Zenodo History Transaction Financial Institutions 2023-2025](https://zenodo.org/records/21424806) | Claims anonymized banking transaction data | 500k+ transactions and non-fraud control class | Record is public but files are restricted. It is a negative-only control and has no laundering labels. | Do not use as supervised AML validation without access approval and a positive labeled cohort. |
| [Dutch AML Centre/FIOD network study](https://github.com/elenacandellone/suspicious-transactions-subjective-objective) | Real Dutch investigation data described by the authors | Five years of Anti-Money Laundering Centre data with subjective and objective suspicious reports | The authors state that the data is held by FIOD and is unavailable publicly under a data-use agreement. | Strong evidence that regulated-bank validation requires an access agreement. The repository contains code and documentation, not downloadable transaction rows. |

## Inference

The best public download for an **independent, labeled, temporal graph** is the
Elliptic Bitcoin dataset. It can test split discipline, temporal evaluation,
graph features, unknown-label handling and ranking stability. It cannot support
the claim that a model detects laundering in regulated bank accounts.

The sources from IBM, SAML-D and SynthAML are independent synthetic cohorts.
They are suitable for generator and typology holdouts after provenance checks.
They must remain labeled synthetic in every manifest and report.

## Download plan

1. Obtain the Elliptic dataset from the original Kaggle listing or an approved
   mirror only after recording the live license text, dataset version and SHA256.
2. Keep raw files outside Git under `data/raw/elliptic/`.
3. Record source URL, access date, license, checksum, schema, label semantics,
   time-step meaning and unknown-label policy in a dataset manifest.
4. Build a transaction-level adapter before any model training. Do not force the
   transaction graph into the existing account-level AMLSim schema.
5. Use time-ordered train, calibration and test cohorts. Keep unknown labels out
   of supervised metrics and report their proportion.
6. Run legal and license review before redistributing artifacts or claiming bank
   AML external validity.

## Download decision

The Elliptic Bitcoin v1 archive was downloaded from the Kaggle API on
2026-12-30, verified against SHA256
`70ed052c52002392720615a03261039b62d1ad594f6081ad021cb174a8ad5717`, and
extracted under `data/raw/elliptic/elliptic_bitcoin_dataset/`. The raw files are
ignored by Git. The manifest and benchmark receipt record the version, counts,
label policy and feature leakage exclusions.

This completes the public crypto validation download. A real bank AML dataset
still requires a direct data-sharing agreement with an institution, an approved
anonymization process and independent label provenance.
