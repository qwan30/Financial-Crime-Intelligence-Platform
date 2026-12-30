# AML Machine Learning Learning Keywords

Danh sách này dùng để học các khái niệm trước khi chọn model cho project AML. Nên học theo thứ tự từ nghiệp vụ, dữ liệu, model, evaluation đến production.

## 1. Nền tảng AML

- Anti-Money Laundering
- AML transaction monitoring
- Suspicious activity detection
- Suspicious account
- Money laundering typologies
- Structuring / smurfing
- Rapid movement of funds
- Money mule
- Circular money flow
- Layering
- Pass-through account
- Shared counterparties
- Alert generation
- Alert prioritization
- Investigator workflow
- False positive in AML
- False negative in AML
- Risk-based approach
- Transaction monitoring system

Tìm kiếm:

```text
AML transaction monitoring machine learning
AML alert prioritization
AML false positive reduction
AML graph analytics
```

## 2. Synthetic data và ground truth

- Synthetic data
- Synthetic transaction generator
- Synthetic financial transaction data
- Data simulator
- Scenario-based data generation
- Rule-based label generation
- Ground truth
- Label noise
- Class prevalence
- Class imbalance
- Synthetic-to-real gap
- Data realism
- Data validation
- Data provenance
- Data distribution shift
- Concept drift

Tìm kiếm:

```text
synthetic data for AML machine learning
synthetic transaction data generation
synthetic-to-real domain gap
label leakage in synthetic data
synthetic data validation
```

## 3. Transaction data và feature engineering

- Transaction feature engineering
- Account-level aggregation
- Transaction velocity
- Transaction count
- Transaction amount
- Total inflow
- Total outflow
- Average transaction amount
- Maximum transaction amount
- Unique counterparties
- Inflow/outflow ratio
- Time-window aggregation
- Rolling window features
- Burstiness
- Recency
- Frequency
- Monetary features
- Behavioral features
- Feature scaling
- Feature normalization
- Feature selection
- Feature importance
- Feature interaction

Tìm kiếm:

```text
AML transaction feature engineering
account level transaction aggregation
transaction velocity feature
rolling window features for fraud detection
```

## 4. Graph cho AML

- Transaction graph
- Financial transaction network
- Graph analytics
- Node
- Edge
- Directed graph
- Weighted graph
- Temporal graph
- Dynamic graph
- Heterogeneous graph
- Account network
- Counterparty network
- Degree
- In-degree
- Out-degree
- Weighted degree
- Centrality
- PageRank
- Connected component
- Community detection
- Motif
- Cycle detection
- Multi-hop neighborhood
- Money-flow path
- Graph feature engineering
- Graph embedding
- Node classification
- Link prediction
- Graph anomaly detection

Tìm kiếm:

```text
graph machine learning for AML
transaction graph fraud detection
financial crime graph analytics
temporal graph neural network AML
graph features for suspicious account detection
```

## 5. Supervised machine learning cơ bản

- Supervised learning
- Binary classification
- Training set
- Validation set
- Test set
- Feature matrix
- Target label
- Model fitting
- Model parameters
- Model hyperparameters
- Loss function
- Regularization
- Overfitting
- Underfitting
- Generalization
- Random seed
- Cross-validation
- Stratified split
- Temporal split
- Model inference
- `fit`
- `predict`
- `predict_proba`

## 6. Logistic Regression

- Logistic Regression
- Sigmoid function
- Log-odds
- Linear decision boundary
- Model coefficient
- Maximum likelihood
- Binary cross-entropy
- L1 regularization
- L2 regularization
- Class weight
- Probability output
- Probability calibration
- Interpretable model
- Baseline model

Tìm kiếm:

```text
logistic regression binary classification explained
logistic regression coefficients and odds ratio
logistic regression class imbalance
logistic regression probability calibration
```

Các khái niệm cần phân biệt:

- **Dùng thư viện** là dùng implementation có sẵn của thuật toán.
- **Train from scratch** là train model chưa có tham số đã học trên dataset mới.
- **Pretrained model** là model đã được train trước trên dataset khác rồi đem dùng lại.
- Dùng `scikit-learn` không có nghĩa là đang dùng pretrained model.

## 7. Tree-based models

- Decision tree
- Random Forest
- Gradient Boosting
- XGBoost
- LightGBM
- CatBoost
- Boosting
- Bagging
- Feature split
- Tree depth
- Learning rate
- Number of estimators
- Subsampling
- Regularization
- Early stopping
- Class weighting
- `scale_pos_weight`
- Feature importance
- SHAP values
- Model monotonicity

Tìm kiếm:

```text
LightGBM for imbalanced tabular data
XGBoost versus LightGBM
CatBoost versus LightGBM
gradient boosting explained
SHAP explanation for LightGBM
```

## 8. Graph neural network và graph model

- Graph Neural Network
- GNN
- GCN
- GraphSAGE
- GAT
- Message passing
- Node embedding
- Neighborhood aggregation
- Node classification
- Temporal GNN
- Graph attention
- Oversmoothing
- Neighbor sampling
- Graph leakage
- Transductive learning
- Inductive learning
- PyTorch Geometric
- PyG `Data`
- PyG `MessagePassing`

Tìm kiếm:

```text
GraphSAGE node classification tutorial
PyTorch Geometric transaction graph
GNN temporal leakage
GNN for financial fraud detection
graph neural network versus graph features
```

## 9. Ranking và investigation budget

- Ranking model
- Risk score ranking
- Top-K ranking
- Precision@K
- Recall@K
- Precision@100
- Investigation budget
- Alert prioritization
- Learning to rank
- Pointwise ranking
- Pairwise ranking
- Listwise ranking
- Ranking loss
- LambdaMART
- LightGBM Ranker
- XGBoost Ranker
- Tie-breaking
- Deduplication
- Entity-level ranking
- Account-level ranking

Tìm kiếm:

```text
Precision at K fraud detection
learning to rank alert prioritization
LightGBM Ranker top K
AML investigation budget ranking
```

## 10. Evaluation metrics

- Precision
- Recall
- F1-score
- Accuracy
- Confusion matrix
- True positive
- True negative
- False positive
- False negative
- PR curve
- Precision-Recall AUC
- PR-AUC
- ROC curve
- ROC-AUC
- Average Precision
- Precision@K
- Recall@K
- Cost-sensitive evaluation
- Expected investigation cost
- Business metric
- Confidence interval
- Bootstrap confidence interval
- Statistical significance

Tìm kiếm:

```text
PR-AUC imbalanced classification
Precision@K versus PR-AUC
bootstrap confidence interval machine learning metrics
cost sensitive learning fraud detection
```

## 11. Data split và leakage

- Data leakage
- Target leakage
- Temporal leakage
- Graph leakage
- Train-test contamination
- Future information leakage
- Temporal validation
- Time-based split
- Out-of-time evaluation
- Backtesting
- Point-in-time correctness
- Feature availability time
- Event time
- Processing time
- Late-arriving event
- Out-of-order event
- Snapshot feature
- Historical graph state

Tìm kiếm:

```text
temporal leakage fraud detection
point in time correct features
graph leakage in node classification
time based split financial transactions
out of time validation AML
```

## 12. Calibration và risk score

- Probability calibration
- Reliability diagram
- Calibration curve
- Brier score
- Platt scaling
- Isotonic regression
- Expected Calibration Error
- Risk score
- Probability versus ranking score
- Threshold selection
- Decision threshold

Tìm kiếm:

```text
probability calibration for classification
Brier score explained
calibrated risk score fraud detection
Platt scaling versus isotonic regression
```

## 13. Explainability và investigator trust

- Model interpretability
- Explainable AI
- XAI
- Feature importance
- SHAP
- Local explanation
- Global explanation
- Counterfactual explanation
- Reason codes
- Investigator feedback
- Human-in-the-loop
- Auditability
- Model transparency

Tìm kiếm:

```text
SHAP for AML transaction monitoring
explainable fraud detection model
reason codes for suspicious account
human in the loop AML machine learning
```

## 14. Offline và streaming feature parity

- Offline feature computation
- Online feature computation
- Streaming feature generation
- Feature parity
- Feature consistency
- Incremental graph update
- Stateful stream processing
- Event-time processing
- Watermark
- Late event handling
- Idempotency
- Duplicate event
- Deterministic computation
- Bit-exact parity
- Numerical parity
- Floating-point precision
- `allclose`
- Exact equality

Tìm kiếm:

```text
offline online feature parity machine learning
streaming feature computation
incremental graph feature update
event time versus processing time
late arriving events machine learning
```

## 15. MLOps và reproducibility

- MLflow
- Experiment tracking
- Model registry
- Model artifact
- Dataset versioning
- Feature versioning
- Git commit tracking
- Reproducible experiment
- Model lineage
- Model deployment
- Model monitoring
- Data drift
- Concept drift
- Feature drift
- Model decay
- Model rollback
- Champion model
- Challenger model

Tìm kiếm:

```text
MLflow experiment tracking tutorial
MLflow model registry
machine learning reproducibility
data drift monitoring fraud detection
concept drift AML
```

## 16. Production AML

- Batch scoring
- Real-time scoring
- Streaming inference
- Feature store
- Model serving
- Latency
- Throughput
- Scalability
- SLA
- Alert queue
- Case management
- Investigator feedback loop
- Human review
- Model governance
- Model validation
- Audit trail
- Compliance approval
- Champion-challenger testing

Tìm kiếm:

```text
production AML machine learning architecture
real time transaction monitoring architecture
AML model governance
model validation financial crime
```

## 17. So sánh model và model selection

- Model benchmarking
- Baseline comparison
- Ablation study
- Hyperparameter tuning
- Grid search
- Random search
- Bayesian optimization
- Nested cross-validation
- Multi-seed evaluation
- Model stability
- Sensitivity analysis
- Robustness testing
- Model selection criteria
- Pareto trade-off
- Accuracy versus interpretability
- Performance versus latency

Tìm kiếm:

```text
ablation study machine learning
model benchmarking imbalanced classification
multi seed evaluation machine learning
model selection for fraud detection
```

## 18. Thứ tự học đề xuất

### Giai đoạn 1 — Bắt buộc

1. AML transaction monitoring.
2. Synthetic data và label generation.
3. Transaction feature engineering.
4. Logistic Regression.
5. LightGBM.
6. Precision@K và PR-AUC.
7. Class imbalance.

### Giai đoạn 2 — Rất quan trọng

8. Transaction graph.
9. Graph feature engineering.
10. Temporal split.
11. Temporal leakage.
12. Calibration.
13. False positive và false negative.
14. Ablation study.

### Giai đoạn 3 — Mở rộng

15. Learning to rank.
16. LightGBM Ranker.
17. GraphSAGE và GAT.
18. Anomaly detection.
19. SHAP.
20. Offline-online feature parity.

### Giai đoạn 4 — Production

21. MLflow.
22. Feature store.
23. Streaming inference.
24. Data drift.
25. Concept drift.
26. Model monitoring.
27. AML model governance.

## Search query tổng hợp

```text
AML transaction monitoring machine learning end to end
synthetic transaction data generation suspicious account labels
graph features for AML detection
LightGBM versus XGBoost fraud detection
Logistic Regression baseline imbalanced classification
Precision@100 alert prioritization
learning to rank AML alerts
temporal leakage transaction fraud detection
point in time correct feature engineering
probability calibration risk scoring
SHAP explainable AML model
offline online feature parity streaming ML
AML model validation and governance
```
