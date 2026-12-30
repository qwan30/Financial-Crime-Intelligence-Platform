# Repo Scan Review và Kế hoạch khắc phục

- **Repository:** `financial-crime-intelligence-platform`
- **Commit được quét:** `5764a9b`
- **Ngày quét:** 2026-12-30
- **Phạm vi:** source code, API, ML pipeline, data contracts, UI, CI/CD và deployment
- **Working tree trước khi ghi báo cáo:** sạch

## Tóm tắt điều hành

Project hiện có nền tảng code khá tốt về typing, test và packaging. Các cổng kỹ thuật local đang xanh, nhưng project chưa có đủ bằng chứng để gọi là production AML system.

Hai blocker cấp độ dừng phát hành là:

1. **Tính hợp lệ của model chưa được chứng minh.** Dữ liệu synthetic, label là eventual account involvement, split ngẫu nhiên trên cùng quần thể account và chưa có independent temporal hoặc external holdout. Model có thể đang học lại rule của generator.
2. **API có nguy cơ lộ dữ liệu khi cấu hình thiếu.** Authentication mặc định chuyển sang optional khi không có token. Object-level authorization và tenant isolation chưa được triển khai.

Kết quả hiện tại nên được mô tả là **exploratory synthetic retrospective research**. Chưa nên gọi là bằng chứng model học hành vi rửa tiền thật hoặc tốt hơn hệ thống AML production.

## Kiểm chứng đã chạy

| Kiểm tra | Kết quả đo được |
|---|---|
| `uv run --locked pytest -q --tb=short` | Pass. Một số test PostgreSQL được skip khi local không có `TEST_DATABASE_URL` |
| `uv run --locked ruff check src apps research tests migrations` | `All checks passed!` |
| `uv run --locked mypy src apps research migrations` | `Success: no issues found in 89 source files` |
| `npm audit --omit=dev --audit-level=high` | `found 0 vulnerabilities` |
| `npm run build` trong `apps/case_ui` | Pass |
| Git tracked secrets | Không phát hiện `.env` hoặc secret file được track |

Các kết quả trên xác nhận chất lượng code hiện tại. Chúng chưa xác nhận external validity của model hoặc production readiness của API.

## Bảng phát hiện ưu tiên

| Mức | Phát hiện | Bằng chứng | Tác động |
|---|---|---|---|
| **P0** | Model chưa chứng minh khả năng tổng quát ngoài synthetic generator | `research/train_baseline.py:54-66`, `:204-238`; `reports/2026-12-28-amlsim-product-review.md:11-13` | Metric có thể cao vì feature và label cùng mô tả rule sinh dữ liệu |
| **P0** | Authentication fail-open khi thiếu cấu hình | `apps/case_api/auth.py:98-99`; `infra/docker-compose.yml:61-64` | API có thể đọc và ghi dữ liệu mà không cần token nếu bị publish ra ngoài local |
| **P0** | Không có object-level authorization hoặc tenant isolation | `apps/case_api/main.py:303-329`; storage schema không có tenant ownership | Token hợp lệ của analyst này có thể đọc case của analyst hoặc organization khác |
| **P1** | Risk score phụ thuộc vào cohort request | `src/fincrime/cases/alert_bridge.py:115-145` | Cùng account có thể đổi điểm khi thêm account khác, score không ổn định |
| **P1** | Chưa có rule-based baseline | `research/train_baseline.py` chỉ benchmark Logistic Regression và LightGBM | Chưa chứng minh cải thiện so với AML rules hiện hữu |
| **P1** | Chưa đo chi phí false negative | Metric hiện tại tập trung vào Precision@K | Có thể tăng precision bằng cách bỏ sót account rủi ro cao |
| **P1** | Split chỉ ngẫu nhiên cùng quần thể | `research/train_baseline.py:54-66` | Không đại diện cho dữ liệu tương lai hoặc account mới |
| **P1** | Split contract không phát hiện overlap giữa các track non-train | `src/fincrime/data/splits.py:30-80` | Một case có thể xuất hiện đồng thời ở validation và calibration |
| **P1** | Fractional label bị truncate trước khi validate | `src/fincrime/evaluation/detection.py:30-48,76-92` | Label `.5` có thể biến thành `0`, làm sai metric và calibration |
| **P1** | Chưa có dữ liệu thật hoặc anonymized được phê duyệt | Các báo cáo hiện tại chỉ xác nhận AMLSim synthetic | Chưa có bằng chứng external validity hoặc legal provenance |
| **P1** | Audit log chưa đầy đủ | Feedback history chưa bao phủ access, export, auth và config events | Khó điều tra ai đã xem hoặc thay đổi dữ liệu |
| **P1** | Chưa có backup, restore và reconciliation drill | `reports/2026-12-27-backend-acceptance.md:57` đánh dấu NFR06 chưa đạt | Rủi ro mất case, snapshot và quyết định |
| **P2** | Monitoring drift chưa có action loop | `src/fincrime/monitoring/drift.py` chủ yếu là thư viện offline | Chưa có alert, rollback hoặc retraining trigger |
| **P2** | Hai workbench được duy trì song song | `apps/case_api/static/index.html` và `apps/case_ui` | Auth flow và behavior có thể lệch nhau |
| **P2** | Repo scan report cũ | `REPO_SCAN_REPORT.md/.html` mô tả commit và UI đã thay đổi | Có thể dẫn tới quyết định release dựa trên thông tin sai |
| **P2** | Security CI chưa quét toàn bộ Python source | `.github/workflows/security.yml:70-75` chỉ quét `src/` | API trong `apps/case_api` nằm ngoài Bandit gate |
| **P2** | Advisory bị ignore không có expiry hoặc rationale | `.github/workflows/security.yml:50` | Lỗ hổng có thể bị bỏ qua vĩnh viễn |
| **P2** | CI action và image dùng mutable tags | `.github/workflows/*.yml`, `infra/Dockerfile.api`, `infra/docker-compose.yml` | Build có thể thay đổi ngoài review |
| **P2** | Kafka và Redis dùng cấu hình plaintext | `infra/docker-compose.yml:8-29` | Không phù hợp khi stack chạy trên shared network |
| **P3** | Dependency `httpx2` không được sử dụng | `pyproject.toml:33` | Tăng dependency surface không cần thiết |

## Phân tích model và dữ liệu

### 1. Nguy cơ model học rule của generator

`research/train_baseline.py` chỉ dùng năm feature aggregate:

- `in_degree`
- `out_degree`
- `incoming_amount`
- `outgoing_amount`
- `pass_through_ratio`

Label được đọc từ `is_fraud`, trong khi AMLSim tạo label theo account involvement. Product review xác nhận dữ liệu có 20.000 account và 954 positive. Repo cũng ghi rõ label chưa phải transaction truth hoặc path truth.

Nếu generator tạo suspicious account bằng fan-in, volume hoặc pass-through, rồi feature lại mô tả đúng các quy tắc đó, model có thể đạt metric cao mà không học được hành vi có khả năng tổng quát.

### 2. Split hiện tại không đại diện cho deployment

`create_deterministic_splits` dùng stratified random split với tỷ lệ 60/15/10/15. Train, calibration và test cùng lấy từ một quần thể account.

Acceptance report đã đánh dấu NFR08 là chưa đạt. `train_baseline.py` cũng ghi các prerequisite còn thiếu:

- approved independent temporal split protocol
- label availability semantics
- independent generator seed/config evidence
- independent tri-state trace gold

### 3. So sánh hiện tại chưa đủ để kết luận LightGBM thắng

Kết quả hiện tại cho thấy LightGBM có 56 positive trong top 100 và Logistic Regression có 35. Đây là kết quả retrospective trên cùng synthetic population. Chưa có:

- rule-based monitoring baseline
- transaction-only versus transaction-plus-graph ablation
- independent graph baseline
- temporal holdout
- external holdout
- false-negative weighted cost

### 4. Risk score hiện tại không ổn định theo cohort

`_compute_heuristic_risk_scores` chuẩn hóa volume và degree bằng max của toàn bộ cohort rồi clamp vào `[0.05, 0.99]`.

Hệ quả là score của một account thay đổi khi cohort có thêm một account cực lớn. Score này nên được gọi là heuristic ranking score cho tới khi có reference statistics cố định và calibration độc lập.

### 5. Lỗi integrity trong evaluation

`detection.py` cast label sang `np.int64` trước khi kiểm tra domain. Một label `0.5` có thể bị biến thành `0`. Đây là silent data corruption trong research pipeline.

`data/splits.py` kiểm tra overlap giữa train và union các track còn lại. Nó không kiểm tra pairwise overlap giữa validation, calibration, test và heldout.

## Phân tích API và production controls

### Authentication và authorization

Default app hiện có thể chạy với:

```text
auth mode = optional
bindings = 0
```

Repro local cho thấy request không token có thể đọc queue và ghi feedback trong memory mode.

Ngay cả khi dùng required auth, bound token mới chỉ xác thực identity. Nó chưa giới hạn analyst được đọc case nào. `CASE_API_PILOT_USERS` chỉ bảo vệ một pilot case cụ thể.

### Auditability và recovery

Feedback history chưa phải audit trail đầy đủ. Cần thêm access log, export log, authentication event, configuration change và immutable adjudication event.

Compose chỉ có một PostgreSQL volume. Chưa có backup schedule, restore rehearsal, replication hoặc reconciliation report.

### Deployment boundary

Kafka dùng PLAINTEXT, Redis không có password và Nginx không terminate TLS. Các port hiện bind localhost, nên rủi ro trực tiếp trong local thấp hơn. Cấu hình sẽ không an toàn nếu được tái sử dụng trong shared network.

## Kế hoạch khắc phục theo giai đoạn

### P0. Khóa phạm vi claim và fail-closed security

1. Gắn nhãn kết quả hiện tại là `exploratory synthetic retrospective`.
2. Không gọi score là probability nếu chưa calibration.
3. Không promote model hoặc auto-disposition.
4. Tạo model card với label definition, feature cutoff, split protocol, cohort và limitations.
5. Chuyển production auth sang fail-closed.
6. Service không khởi động nếu thiếu required auth trong production profile.
7. Regenerate repo scan report theo HEAD hiện tại.

**Acceptance gate**

- Không có tài liệu nào overclaim hiệu quả trên AML production.
- Request không có token nhận 401 ở production profile.
- Thiếu auth secret làm service fail startup.

### P1. Data contract và leakage audit

1. Tạo dataset manifest với source, license, authority, anonymization, retention, event time, label available time và snapshot hash.
2. Enforce `feature_time <= label_available_at`.
3. Thêm temporal embargo.
4. Bắt buộc disjoint theo account, entity, case, edge và generator configuration.
5. Sửa `src/fincrime/data/splits.py` để kiểm tra pairwise overlap giữa mọi evaluation track.
6. Sửa `detection.py` để validate label trước khi cast. Label ngoài `{0,1}` phải fail closed.
7. Giữ final test set không dùng cho tuning.

**Acceptance gate**

- Overlap, missing provenance hoặc feature vượt cutoff làm pipeline fail.
- Manifest và split receipt được lưu cùng evaluation artifact.

### P2. Validation cohort độc lập

Bắt buộc xây dựng:

1. Temporal holdout theo event time.
2. Unseen-account hoặc unseen-entity holdout.
3. Independent generator seed/config holdout.
4. Typology holdout.
5. External public hoặc anonymized dataset sau legal và label audit.

Dữ liệu thật chỉ được thêm sau khi có nguồn được phê duyệt, license hoặc data-sharing agreement, PII minimization và retention policy. Không tải một dataset bất kỳ vào repo khi chưa có provenance.

### P3. Benchmark model công bằng

So sánh trên cùng split, feature cutoff và alert budget:

1. Rule-based baseline.
2. Heuristic hiện tại.
3. Logistic Regression với transaction features.
4. LightGBM với transaction features.
5. LightGBM với transaction và graph features.
6. Graph-only baseline.
7. Current queue ranking.

Bổ sung feature ablation, generator-artifact ablation, permutation-label test và stability analysis qua nhiều seed và cohort.

Metrics bắt buộc:

- Precision@K
- Recall@K
- PR-AUC
- false-negative weighted cost
- Brier score
- ECE và reliability diagram
- confidence intervals
- p95 latency và throughput
- missed high-risk cases

### P4. Review risk score và ranking

1. Tách `ranking_score` khỏi `calibrated_probability`.
2. Không normalize theo max của request cohort.
3. Fit normalization trên reference training statistics cố định.
4. Fit calibration trên calibration set độc lập.
5. Kiểm tra score stability khi thêm account hoặc đổi thời kỳ.
6. Định nghĩa threshold, alert budget và tie policy.
7. Hiển thị feature contribution, graph context và evidence.
8. Tách subject risk với neighbor risk trong API và UI.

### P5. Production controls và shadow pilot

1. Thêm tenant hoặc organization ownership vào schema.
2. Thêm object-level ACL cho mọi route đọc và ghi.
3. Thêm deny tests cho cross-tenant access.
4. Ghi immutable audit event cho access, export, auth, config và adjudication.
5. Thực hiện backup, restore và reconciliation drill.
6. Thêm drift alert, rollback policy và retraining decision.
7. Pin GitHub Actions bằng commit SHA.
8. Pin Docker images và `uv` bằng digest.
9. Quét toàn bộ `src`, `apps`, `research` và `migrations` bằng SAST.
10. Bỏ advisory ignore không có owner và expiry.
11. Chọn một workbench canonical hoặc tạo parity contract và E2E gate.
12. Chạy pilot ở shadow mode trên dữ liệu thật hoặc anonymized được phê duyệt.

## Definition of Done

Project chỉ nên xem xét promotion khi tất cả điều kiện sau đạt:

- Temporal holdout pass.
- Unseen-entity hoặc independent-generator holdout pass.
- Rule baseline được báo cáo cùng model baselines.
- Recall và false-negative cost đạt ngưỡng đã phê duyệt.
- Calibration report có Brier, ECE và reliability diagram.
- Data manifest có provenance và label availability.
- Auth fail-closed và tenant ACL có denial tests.
- Audit log, backup và restore drill đã được kiểm chứng.
- Drift policy và rollback path có test hoặc runbook.
- Không có auto-disposition khi chưa có approval độc lập.

## Định vị project sau đợt review

> Đây là applied research prototype kiểm tra liệu transaction graph có giúp xếp hạng alert tốt hơn transaction-only baseline hay không. Elliptic cung cấp một cohort crypto anonymized độc lập, nhưng không chứng minh external validity trên AML ngân hàng. Project chưa đủ bằng chứng để kết luận model học được hành vi rửa tiền thật hoặc tốt hơn hệ thống AML production. Bước tiếp theo là shadow-mode pilot trên dữ liệu ngân hàng đã được phê duyệt và external label audit.

## Ghi chú phạm vi

- Đợt này đã thêm adapter, benchmark, observability, audit event và backup drill.
- Không thêm dữ liệu ngân hàng thật vì repo chưa có nguồn với license hoặc legal approval.
- Các phát hiện được phân loại theo tác động validity, security và operational readiness. Không phải tất cả đều là vulnerability khai thác trực tiếp.

## Update after remediation and Elliptic validation

This section supersedes findings that were fixed in the working tree after the
original scan commit.

### Fixed in the current working tree

- Production auth fails closed and requires identity-bound tokens, organization,
  analyst allowlist and dedicated database configuration.
- Tenant database ownership is immutable and legacy unowned production data is
  rejected.
- Split audits detect pairwise entity, edge, generator-seed and case-ID overlap.
- Label validation now rejects fractional, boolean, non-finite and out-of-domain
  labels before integer conversion.
- Heuristic risk scores use fixed reference scales.
- CI actions and container bases are pinned. Bandit scans `src`, `apps`,
  `research` and `migrations`.
- Elliptic v1 was downloaded from Kaggle and is recorded in
  `data/manifests/elliptic-bitcoin-v1.json`. Raw files remain ignored.
- The Elliptic adapter excludes documented future-derived feature groups by
  default and produces a temporal split receipt.
- Hybrid rules plus calibrated LightGBM is the selected validation path, with
  Logistic Regression as an interpretable baseline.
- Offline observability now covers data quality, PSI drift, label delay, ranking
  stability and conservative action recommendations. Prometheus gauges and
  action counters are available for snapshots.
- Tenant-bound immutable audit events cover access, export, auth, config and
  adjudication routes. Writes fail closed when the audit append cannot commit.
- The backup/restore CLI drill records SHA-256 and byte reconciliation and
  refuses to overwrite an existing destination.
- The validation-gate CLI now fails closed on the existing AMLSim receipts. The
  measured result is `BLOCKED_DATA` because all three archives share 20,000 raw
  identifiers and thousands of transaction tuples, unseen-generator evidence is
  `NOT_EVALUABLE`, and no independent typology label manifest exists.
- The rollback and retention runbook defines the operator evidence required for
  artifact activation, immutable audit export and isolated PostgreSQL restore.
- A local ephemeral PostgreSQL 17 `pg_dump` and `pg_restore` rehearsal passed
  with matching organization and audit row counts. Off-host retention,
  encryption and ACL evidence remain outside this local test.

### Current measured Elliptic cohort

- 46,564 labeled transactions were loaded from 203,768 feature rows.
- 234,355 graph edges were loaded.
- 58 real-time-safe features were retained and 108 documented future-derived
  features were excluded.
- Temporal split uses steps 1–30 for training, 31–37 for calibration and 38–49
  for test.
- Five deterministic seeds were run for the selected benchmark. Results remain
  `EXPLORATORY_ONLY` and `auto_disposition=false`.
- Graph degree uses a temporal snapshot cutoff. The recomputed run used 36,624
  labeled-cohort edges and excludes an edge from a row until both endpoints are
  present at that row's time step.
- A group-disjoint holdout was measured with connected components over the
  labeled transaction-edge subgraph as an entity proxy. It has 13,409 groups
  and zero group overlap across train, calibration and test. This is not an
  unseen regulated-account validation because Elliptic does not publish those
  entity labels.

### Remaining blockers

- Elliptic is anonymized crypto transaction data, not regulated bank AML data.
- Kaggle metadata documents future-derived feature risks and opaque feature
  semantics. No real-time or bank-production claim is allowed.
- Bandit B314 was resolved by using `defusedxml`; the CI medium/high threshold
  is clean. Seven low-severity findings remain when Bandit is run without the
  CI severity threshold.
- Backup/restore and immutable audit event evidence are implemented locally.
  Off-host retention, production-native dump evidence and restore rehearsal
  still require operator approval.
- Shadow pilot and external bank-data validation remain open release gates.
