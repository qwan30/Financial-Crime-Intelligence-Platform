# AML Model Selection Options

Tài liệu này tổng hợp các lựa chọn model cho bài toán xếp hạng account có rủi ro AML. Bài toán hiện tại có các đặc điểm sau:

- Dữ liệu transaction dạng bảng.
- Có quan hệ graph giữa các account.
- Có label `suspicious` và `normal`.
- Dữ liệu có thể mất cân bằng.
- Mục tiêu vận hành là ưu tiên top 100 account cho investigator.
- Cần kiểm soát temporal leakage và giải thích được kết quả.

## Bảng so sánh model

| Model / phương pháp | Input phù hợp | Mức phù hợp | Ưu điểm | Hạn chế | Vai trò hoặc khả năng thay thế |
|---|---|---:|---|---|---|
| **Rule-based system** | Transaction và business rules | Cao | Dễ audit, dễ giải thích, phù hợp compliance | Có thể tạo nhiều false positive, khó phát hiện pattern mới, phải chỉnh thủ công | Baseline nghiệp vụ. Không nên bỏ hoàn toàn |
| **Logistic Regression** | Transaction features và graph-derived features | Cao | Dễ giải thích, nhanh, ổn định, dễ calibration | Khó học interaction phi tuyến phức tạp | Baseline machine learning dễ giải thích |
| **Random Forest** | Tabular features | Khá cao | Dễ dùng, học quan hệ phi tuyến, ít preprocessing | Model có thể lớn, ranking và calibration có thể kém hơn boosting | Baseline tree-based thay cho LightGBM |
| **XGBoost** | Tabular features | Rất cao | Mạnh trên dữ liệu bảng, học interaction tốt, có nhiều cơ chế regularization | Có thể chậm hơn LightGBM, cần tuning | Model thay thế trực tiếp cho LightGBM |
| **LightGBM** | Tabular features và graph features | Rất cao | Nhanh, hiệu quả với dữ liệu bảng, phù hợp ranking, hỗ trợ class weight | Có thể học artifact của synthetic generator, cần kiểm soát leakage và calibration | Model chính hiện tại |
| **CatBoost** | Tabular data có categorical features | Cao nếu có categorical data | Xử lý categorical feature tốt, ít preprocessing | Ít cần thiết nếu feature đã được mã hóa thành số | Thay LightGBM khi có nhiều categorical features |
| **LightGBM Ranker / XGBoost Ranker** | Account groups và relevance label | Rất cao nếu mục tiêu là top-K | Tối ưu trực tiếp ranking thay vì chỉ classification | Cần định nghĩa group theo thời gian hoặc investigation batch | Thay classifier nếu mục tiêu chính là top 100 |
| **GraphSAGE / GAT / GCN** | Raw transaction graph | Có điều kiện | Học representation trực tiếp từ graph, có thể bắt quan hệ nhiều bước | Khó giải thích hơn, dễ leakage, khó streaming, cần nhiều thí nghiệm | Thay graph feature engineering nếu topology là tín hiệu chính |
| **Graph embedding + LightGBM** | Graph embedding và tabular features | Cao | Kết hợp graph với model bảng, đơn giản hơn GNN thuần | Embedding khó giải thích hơn feature thủ công, cần kiểm tra temporal leakage | Thay graph feature thủ công |
| **Isolation Forest** | Transaction features không cần label | Có điều kiện | Dùng được khi thiếu label, phát hiện điểm bất thường | Không biết anomaly có phải money laundering hay không, khó đánh giá Precision@100 | Bổ sung hoặc dùng khi chưa có label |
| **Autoencoder anomaly detection** | Transaction sequence hoặc graph features | Có điều kiện | Học pattern normal và phát hiện deviation | Khó giải thích, cần tuning, dễ nhầm anomaly với suspicious | Bổ sung cho supervised model, không nên dùng đơn độc |
| **Hybrid rules + ML ranking** | Rule alerts, transaction features, graph features | Rất cao cho production | Giữ logic compliance, giảm false positive bằng model, dễ đưa investigator vào quy trình | Kiến trúc phức tạp hơn, cần quản lý hai nguồn tín hiệu | Lựa chọn production thực tế nhất |

## Các hướng có thể thay phương pháp hiện tại

### Phương án 1 — Rule-based alerts + Logistic Regression

```text
Rule-based alerts
        ↓
Logistic Regression
        ↓
Risk score
        ↓
Top 100 accounts
```

Phù hợp khi cần khả năng giải thích cao, dataset chưa lớn hoặc muốn có baseline dễ audit.

### Phương án 2 — LightGBM với transaction và graph features

```text
Transaction features + graph features
        ↓
LightGBM
        ↓
Calibration
        ↓
Risk ranking
        ↓
Top 100 accounts
```

Đây là phương án cân bằng giữa hiệu quả trên tabular data, tốc độ, khả năng giải thích và chi phí vận hành. Đây cũng là phương án gần với project hiện tại nhất.

### Phương án 3 — Learning-to-rank trực tiếp cho top 100

```text
Transaction features + graph features
        ↓
LightGBM Ranker hoặc XGBoost Ranker
        ↓
Top-K ranking
```

Phù hợp nếu mục tiêu chính là tối đa số suspicious account trong top 100. Cần định nghĩa rõ một group, chẳng hạn một ngày, một tuần hoặc một investigation batch.

### Phương án 4 — Graph embedding + model bảng

```text
Transaction graph
        ↓
Graph embedding
        ↓
LightGBM hoặc Logistic Regression
        ↓
Risk ranking
```

Phù hợp nếu graph topology có tín hiệu mạnh nhưng muốn giữ phần classifier dễ vận hành hơn GNN thuần.

### Phương án 5 — GNN trực tiếp trên transaction graph

```text
Transaction graph
        ↓
GraphSAGE / GAT / GCN
        ↓
Account representation hoặc account classification
```

Chỉ nên chọn khi graph rất quan trọng, có đủ dữ liệu và có khả năng kiểm soát temporal leakage, explainability và streaming inference. Đây không nên là lựa chọn đầu tiên cho một prototype synthetic nhỏ.

### Phương án 6 — Hybrid rules + calibrated LightGBM

```text
Rule alerts
        +
Transaction features
        +
Graph features
        ↓
Calibrated LightGBM
        ↓
Rank alerts
        ↓
Investigator review
```

Đây là hướng phù hợp nhất nếu mục tiêu là xây prototype gần với production. Model dùng để xếp hạng hoặc bổ sung cho rule, không tự động kết luận account phạm tội.

## Benchmark đề xuất

Nên so sánh theo thứ tự:

1. Rule-based baseline.
2. Logistic Regression.
3. LightGBM chỉ dùng transaction features.
4. LightGBM dùng transaction và graph features.
5. XGBoost với cùng feature.
6. LightGBM Ranker hoặc XGBoost Ranker.
7. Graph embedding hoặc GNN nếu cần nghiên cứu mở rộng.

Tất cả model cần dùng cùng:

- Dataset split.
- Label.
- Feature snapshot theo thời gian.
- Quy tắc deduplicate account.
- Top-K evaluation protocol.
- Random seed hoặc multi-seed protocol.

## Tiêu chí chọn model cuối cùng

Không nên chọn model chỉ vì PR-AUC cao nhất. Nên đánh giá đồng thời:

| Tiêu chí | Câu hỏi cần trả lời |
|---|---|
| Precision@100 | Trong 100 account đầu có bao nhiêu account suspicious? |
| Recall@100 | Có bỏ sót nhiều suspicious account không? |
| PR-AUC | Ranking có tốt trên nhiều threshold không? |
| Calibration | Score có phản ánh xác suất đáng tin không? |
| Stability | Kết quả có ổn định qua nhiều seed và time window không? |
| Explainability | Investigator có hiểu lý do account đứng top không? |
| Latency | Model có chấm điểm đủ nhanh không? |
| Leakage safety | Feature có sử dụng dữ liệu tương lai không? |

## Khuyến nghị hiện tại

Với project này, hướng nên ưu tiên là:

> **Hybrid rules + calibrated LightGBM sử dụng transaction features và graph features, với Logistic Regression làm baseline và XGBoost hoặc LightGBM Ranker làm đối chứng.**

Chỉ nên kết luận LightGBM tốt hơn model khác sau khi benchmark công bằng trên cùng split, feature snapshot và evaluation protocol.

## Decision after Elliptic validation

The next validation path selects **hybrid rules plus calibrated LightGBM with
transaction features and a graph-degree proxy**. Logistic Regression remains the
interpretable baseline. LightGBM Ranker is deferred until investigation-batch
groups are defined. GNN and graph embeddings are deferred until leakage-safe
node and edge snapshots are available.

The first Elliptic run used a temporal split and excluded the documented
future-derived feature groups. Its results are stored under
`research/reports/elliptic-bitcoin-v1/` and remain exploratory crypto-graph
validation. They do not establish bank AML performance.
