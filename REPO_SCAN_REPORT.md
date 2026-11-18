# BÁO CÁO KIỂM KÊ & XÁC MINH HẬU KHẮC PHỤC V1 (`repo-scan` — Độ sâu `full`)

- **Dự án:** Financial Crime Intelligence Platform (`v0.1.0` — Stabilized V1)
- **Ngày cập nhật xác minh:** 18/11/2026 *(so với baseline quét ngày 17/11/2026)*
- **Nhánh Git / Commit HEAD:** `feat/v1-stabilization` @ `4ab3b8a`
- **Trạng thái cổng chất lượng:** **10/10 phát hiện (`F-01..F-10`) + cầu nối End-to-End ĐÃ KHẮC PHỤC (`RESOLVED`)** · **639 passed / 9 skipped (`0 failed`) Pytest + JUnit XML Receipt** · **51/51 Vitest PASS** · **8/8 Playwright E2E PASS (`LIVE_E2E=1`)** · **0 lỗi Ruff & MyPy Strict (101 tệp)**
- **Báo cáo tương tác HTML (100% Offline):** [REPO_SCAN_REPORT.html](REPO_SCAN_REPORT.html)

> **Tổng kết đợt ổn định hóa & hoàn thiện End-to-End V1 (`feat/v1-stabilization`):**
> 1. **Giải phóng dung lượng ổ đĩa:** Đã xóa toàn bộ 4 Git worktrees dư thừa (`.worktrees/`), `.drawio-tmp/`, `nonexistent/`, `.superpowers/` và `apps/investigator-web/.mypy_cache/`, giảm tổng dung lượng workspace từ **4.55 GiB (`117,995` tệp)** xuống còn **1.44 GiB (`38,818` tệp)** — **giải phóng 3.11 GiB (`79,177` tệp)**.
> 2. **Cầu nối End-to-End, Dual-Dialect Storage & Tối ưu O(1) Streaming:** Kết nối liền mạch AMLSim/Point-in-Time Scoring -> `TraceLab` -> kho lưu trữ quan hệ SQLite/PostgreSQL 17 (`fincrime seed-alert-cases` & `import-canvas`); bổ sung API hàng đợi `/cases`, lịch sử phán quyết `/feedback`, xuất hồ sơ `/sar`, Prometheus `/metrics`, kiểm thực số học AI (`CLAIM-012`), biên nhận JUnit XML chống XXE (`CLAIM-016`), và tối ưu `OnlineGraphAccumulator` lên **38,260 events/s** (`0.13s` cho 5,000 sự kiện, tương đương bit-exact `float.hex()`).
> 3. **Forensic Command Center UI & Live E2E:** `apps/investigator-web` (34 tệp nguồn/test/config, 10,636 LOC / 9,677 SLOC) triển khai hệ thống thiết kế Command Center (`design-tokens.css`, `@container` responsive table cho Hàng đợi Vụ án, native `<dialog>` cho xuất SAR & Phiên xác thực, `[role="tablist"]` Inspector), đạt `51/51` Vitest, `8/8` Playwright E2E (bao gồm `LIVE_E2E=1` không mock), và tách vendor chunks (`cytoscape`: `443.83 kB`, `react-vendor`: `193.69 kB`, `index`: `84.34 kB` — toàn bộ `< 500 kB`).

---

## 1. TỔNG QUAN PHÂN LOẠI BỀ MẶT REPOSITORY SAU DỌN DẸP (SURFACE CLASSIFICATION)

Tổng dung lượng không gian làm việc hiện tại (không tính `.git/` gốc): **38,818 tệp**, **1.44 GiB** (`1,550,473,574 bytes`, đã giảm **3.11 GiB** so với mức `4.55 GiB` trước khi dọn).

| Nhóm phân loại (`repo-scan`) | Số tệp | Tổng dung lượng | Tỷ lệ đĩa | LOC / SLOC | Thành phần chính |
|---|---:|---:|---:|---:|---|
| **1. Project Code** | 196 | 1.36 MB | 0.092% | 40,625 / 35,313 | `src/fincrime/`, `apps/`, `research/`, `tests/`, `migrations/`, `infra/`, `.github/` |
| **2. Project Docs & Specs** | 75 | 7.80 MB | 0.528% | 47,661 / 43,363 | `docs/`, `.superpower/`, `.orchestration/`, `reports/*.md`, `data/manifests/` |
| **3. Embedded / Installed Third-Party** | 38,132 | 1.27 GiB | 87.846% | — | `.venv/`, `node_modules/`, `data/raw/` (ignored), `uv.lock`, `package-lock.json` |
| **4. Build, Cache & Temp Artifacts** | 415 | 170.56 MB | 11.535% | — | `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, `dist/` (đã xóa sạch `.worktrees/` & `.drawio-tmp/`) |

### 1.1. Thống kê chi tiết mã nguồn `Project Code` theo phân hệ

| Phân hệ / Thư mục | Số tệp | Tổng dòng (LOC) | SLOC thực | Dung lượng |
|---|---:|---:|---:|---:|
| `apps/case_api` | 6 | 1,851 | 1,612 | 62.4 KB |
| `apps/investigator-web (src+e2e+cfg)` | 34 | 10,636 | 9,677 | 324.6 KB |
| `infra/configs/.github/root` | 18 | 682 | 585 | 20.6 KB |
| `migrations` | 2 | 175 | 146 | 6.3 KB |
| `research/*.py` | 6 | 4,641 | 4,235 | 187.2 KB |
| `src/fincrime (root)` | 3 | 172 | 144 | 6.9 KB |
| `src/fincrime/agent` | 6 | 1,783 | 1,531 | 63.8 KB |
| `src/fincrime/cases` | 7 | 1,635 | 1,406 | 59.6 KB |
| `src/fincrime/contracts` | 2 | 106 | 81 | 2.9 KB |
| `src/fincrime/data` | 10 | 881 | 741 | 30.3 KB |
| `src/fincrime/evaluation` | 3 | 139 | 109 | 5.3 KB |
| `src/fincrime/evidence` | 3 | 187 | 150 | 5.9 KB |
| `src/fincrime/feasibility` | 1 | 70 | 56 | 2.3 KB |
| `src/fincrime/features` | 2 | 44 | 35 | 1.5 KB |
| `src/fincrime/graph` | 3 | 100 | 81 | 3.2 KB |
| `src/fincrime/mlops` | 2 | 100 | 82 | 3.5 KB |
| `src/fincrime/monitoring` | 3 | 214 | 169 | 7.4 KB |
| `src/fincrime/release` | 2 | 309 | 264 | 10.4 KB |
| `src/fincrime/storage` | 2 | 486 | 424 | 17.7 KB |
| `src/fincrime/streaming` | 5 | 912 | 771 | 33.2 KB |
| `src/fincrime/tracing` | 6 | 1,706 | 1,469 | 61.0 KB |
| `src/fincrime/training` | 6 | 399 | 325 | 13.9 KB |
| `tests` | 64 | 13,397 | 11,220 | 457.7 KB |
| **Tổng Project Code** | **196** | **40,625** | **35,313** | **1.36 MB** |

### 1.2. Trạng thái Git Working Tree tại thời điểm xuất báo cáo
- **Tệp đã sửa đổi chưa commit:** Không có (`0` tệp)
- **Tệp chưa theo dõi (Untracked):** Không có (`0` tệp ngoài cặp báo cáo `REPO_SCAN_REPORT.{md,html}`)
- **Bảo vệ `.gitignore`:** `.env`, `data/raw/`, `artifacts/`, `dist/`, `.worktrees/` và `.superpowers/` đều được chặn sạch khỏi Git.

---

## 2. KIỂM KÊ THƯ VIỆN BÊN THỨ BA & MÃ NGUỒN NHÚNG (CROSS-STACK DEPENDENCY AUDIT)

### 2.1. Trạng thái thành phần nhúng & liên kết ngoài sau ổn định hóa V1
| Thành phần | Vị trí | Phiên bản / Marker | Trạng thái V1 |
|---|---|---|---|
| **numpy & scipy (Trực tiếp)** | `pyproject.toml` + `uv.lock` | `numpy>=2.0,<3`, `scipy>=1.14,<2` | **ĐÃ KHẮC PHỤC (`F-10`):** Đã khai báo chính thức trong `[project].dependencies` và đồng bộ `uv.lock`. |
| **IBM AMLSim (Local Raw Data)** | `data/raw/amlsim/` (Git-ignored) | `amlsim:1.0.0`, commit `7338a4b` | **ĐÃ BỌC AN TOÀN:** Nằm ngoài Git (`data/raw/`); `research/dataset_audit.py` đã kiểm tra tồn tại `.git` để chạy sạch trên CI checkout mới. |
| **Archify / Audit Static HTML** | `docs/architecture/archify/*.html`, `reports/audits/...` | `fonts.googleapis.com` / prototype CDN | **GHI NHẬN TÀI LIỆU TĨNH:** Chỉ nằm trong tài liệu minh họa tĩnh; ứng dụng `apps/investigator-web` và `REPO_SCAN_REPORT.html` hoàn toàn không dùng CDN ngoài. |

### 2.2. Khai báo chính thức qua Package Managers
- **Backend Python (`pyproject.toml` + `uv.lock`, Python `>=3.12,<3.13`):** `pydantic>=2.11`, `polars>=1.30`, `pyarrow>=20`, `numpy>=2.0`, `scipy>=1.14`, `scikit-learn>=1.6`, `lightgbm>=4.6`, `networkx>=3.4`, `httpx>=0.28`, `fastapi>=0.115`, `uvicorn>=0.34`, `mlflow-skinny>=3.0`, `prometheus-client>=0.21`, `sqlalchemy>=2.0`, `alembic>=1.13`, `psycopg[binary]>=3.2`. Entrypoint CLI: `fincrime = "fincrime.cli:main"`. Nhóm `dev`: `hatchling==1.27.0`, `pytest>=8.3`, `ruff>=0.11`, `mypy>=1.15`. Nhóm `graph`: `torch>=2.7,<=2.12.0`, `torch-geometric>=2.6`, `pyg-lib`.
- **Frontend (`apps/investigator-web/package.json`):** `react@19.0.0`, `react-dom@19.0.0`, `cytoscape@^3.31.0`, `vite@^6.2.0` (manualChunks tách `cytoscape` & `react-vendor`), `typescript@~5.7.3`, `vitest@^3.0.7` (`v3.2.7`), `@playwright/test@^1.62.1`.
- **Hạ tầng (`infra/docker-compose.yml`):** `postgres:17-alpine`, `redis:8.0-alpine`, `bitnami/kafka:4.0` (KRaft mode).

---

## 3. PHÁN QUYẾT 4 CẤP ĐỘ THEO MODULE (POST-REMEDIATION V1 VERDICTS)

| Module / Phân hệ | Phán quyết (`Verdict`) | Tóm tắt đánh giá & Bằng chứng xác minh |
|---|---|---|
| **apps/case_api — Hardened FastAPI Case, Queue, SAR & Telemetry Service (auth, mappers, sar, main)** | **Core Asset** | Triển khai 4 module rõ ràng (auth.py, mappers.py, sar.py, main.py): xác thực Bearer token hằng-thời-gian (secrets.compare_digest) kèm ràng buộc danh tính analyst, GET /cases (hàng đợi phân trang, tìm kiếm q, lọc disposition), GET /cases/{id}/feedback, GET /cases/{id}/sar (hồ sơ SAR/STR Markdown ký SHA-256), GET /metrics (Prometheus middleware chuẩn hóa route template) và hỗ trợ khởi tạo dual-dialect SQLite / PostgreSQL 17. *Đã thăng hạng Core Asset (F-01, F-03, F-09 RESOLVED; kiểm chứng qua tests/api/test_hardening.py & test_e2e_endpoints.py).* |
| **src/fincrime/agent — Guarded DeepSeek Copilot, Numeric Grounding & Corpus Evaluator** | **Core Asset** | Triển khai GuardedDeepSeekProvider (đóng httpx.Client trong finally:), đưa Fund Trace Topology vào construct_investigator_prompt, khóa CLAIM-012 qua is_claim_numerically_grounded (kiểm tra đối chiếu số tiền/đơn vị k/m/b/triệu/tỷ trong nhận định AI với chứng cứ trích dẫn trong ngưỡng sai số 1%), và hợp nhất populate_corpus_fixtures. *F-08 & CLAIM-012 RESOLVED; toàn bộ tests/tracing + tests/agent PASS.* |
| **src/fincrime/cases — Alert-to-Case TraceLab Bridge, Pinning & Canvas BFS** | **Core Asset** | Đóng cầu nối End-to-End qua alert_bridge.py (bridge_events_to_cases & seed_cases_from_amlsim_archive: chấm điểm rủi ro point-in-time -> TraceLab generate_candidates -> lưu đồ thị nhân quả + chứng cứ cân bằng SUPPORTING/MITIGATING vào SQLite/PostgreSQL), cùng CaseSnapshot bất biến, PinningService khóa hàng SELECT ... FOR UPDATE và CanvasService 3-hop / 100 cạnh. *F-09 RESOLVED; kiểm chứng thực tế qua tests/cases/test_alert_bridge.py & test_service.py.* |
| **src/fincrime/evidence — Evidence Integrity & Lineage** | **Core Asset** | Chuẩn hóa dữ liệu bằng canonical_json_bytes và kiểm thực integrity_hash SHA-256 ở tầng Pydantic model_validator, bắt buộc timezone-aware UTC. *Thiết kế sạch, không có nợ kỹ thuật.* |
| **src/fincrime/data & contracts — Ingestion, Quarantine & Splits** | **Core Asset** | Kiểm tra checksum SHA-256 và giới hạn giải nén (chống ZipSlip/ZipBomb), chia tập train/val/test theo thời gian chống rò rỉ tương lai, ghi Parquet write-once và provenance manifest. *Bao gồm cả src/fincrime/contracts (schemas cho manifest & training).* |
| **src/fincrime/graph, features & tracing — Temporal Graph & TraceLab Engine** | **Core Asset** | Tích hợp hoàn chỉnh động cơ nhân quả thời gian TraceLab (tracing/models.py, snapshots.py, candidates.py, cli.py) hỗ trợ duyệt forward/backward/both công bằng theo RootBranch chống ngập smurfing, mã loại trừ chuẩn hóa (TEMPORAL_ORDER_VIOLATION, OUTSIDE_WINDOW, GAP_EXCEEDED, EDGE_ALREADY_IN_PATH) và xuất JSON định danh SHA-256. *Đã gộp đầy đủ nhánh feat/tracelab; đạt 0 lỗi ruff và 0 lỗi mypy strict.* |
| **src/fincrime/training, evaluation, mlops, monitoring & release** | **Core Asset** | Huấn luyện Logistic Regression, LightGBM, GraphSAGE (PyG), cổng kiểm định thăng hạng 5-seed bootstrap, đánh giá PSI drift, Prometheus API telemetry, xác minh MLflow và đóng gói release manifest ký SHA-256 kèm kiểm thực biên nhận JUnit XML chống XXE (verify_junit_xml_receipt). *F-04 & CLAIM-016 RESOLVED: bảo toàn Adam momentum qua nhiều epoch và xác thực biên nhận JUnit XML trên thực tế.* |
| **src/fincrime/storage & migrations — Dual-Dialect SQLite & PostgreSQL 17 Persistence** | **Core Asset** | Định nghĩa 7 bảng SQLAlchemy Core với JSON().with_variant(JSONB(), 'postgresql'), TZDateTime chuẩn hóa UTC trên SQLite, create_storage_engine + ensure_storage_schema (PRAGMA foreign_keys=ON), list_cases/list_feedback và migration Alembic hoàn chỉnh. *F-09 RESOLVED: chạy trực tiếp zero-Docker với SQLite cục bộ và tương thích 100% DDL JSONB trên PostgreSQL 17.* |
| **src/fincrime/streaming — O(1) Persistent Online Accumulator & Hardened Quarantine** | **Core Asset** | Tối ưu hóa OnlineGraphAccumulator bằng cấu trúc dữ liệu bền vững bất biến (_PSeq, _PMap 32x32, ingest_many) đạt >38,260 events/s tuần tự (>43,239 events/s theo lô) trên 5,000 sự kiện AMLSim với độ chính xác bit-exact float.hex() tuyệt đối so với đồ thị batch, kết hợp replay_records và JSONL quarantine chống path traversal. *F-02 & O(N^2) Bottleneck RESOLVED: giảm thời gian nạp 5,000 sự kiện từ >60s TIMEOUT xuống 0.13s.* |
| **apps/investigator-web — React 19 + Cytoscape Forensic Command Center** | **Core Asset** | Trung tâm chỉ huy điều tra số học (design-tokens.css, tabular-nums, không dùng CDN ngoài): Hàng đợi Vụ án (@container responsive table + KPI), hộp thoại <dialog> chuẩn gốc cho xuất hồ sơ SAR/STR & Phiên xác thực Bearer, thanh tab phân vùng Inspector ([role='tablist']), dòng thời gian Lịch sử Phán quyết, và bộ kiểm thử Playwright E2E live-fullstack không mock. *F-06, F-07, F-10 RESOLVED: 51/51 Vitest tests PASS, 8/8 Playwright E2E PASS (gồm LIVE_E2E=1), npm run build 0 cảnh báo.* |
| **research/ — Packaged Dataset Exploitation, Replay & Audit Suite** | **Core Asset** | Đóng gói chính thức với research/__init__.py, khai báo numpy/scipy trong pyproject.toml, đồng bộ hóa run_reverse_time_probe với TraceLab và Fund Trace Topology, bảo vệ trường hợp thiếu data/raw/amlsim/.git khi chạy trên CI sạch. *Đã thăng hạng từ Extract & Merge -> Core Asset (F-05, F-10 RESOLVED; 0 lỗi ruff, 0 lỗi mypy strict, 14/14 research tests PASS).* |
| **src/fincrime/cli.py & Entrypoints + PEP 561 py.typed** | **Core Asset** | Bổ sung src/fincrime/py.typed, khai báo [project.scripts] fincrime = "fincrime.cli:main" với 7 subcommands (resource-profile, write-run-artifact, pilot-admission, trace-import-amlsim, trace, import-canvas, seed-alert-cases) tự động che mật khẩu DB URL và cấu hình [tool.mypy] packages. *Đã thăng hạng Core Asset (F-05, F-10 RESOLVED; uv run mypy không tham số kiểm tra thành công 101 tệp).* |
| **tests/ — Full-Stack Automated Verification Suite (648 tests)** | **Core Asset** | Bộ kiểm thử tự động mở rộng lên 648 test cases bao phủ toàn bộ domain, Alert-to-Case TraceLab bridge, dual-dialect SQLite E2E lifecycle, numeric claim grounding, O(1) streaming parity, JUnit XML XXE safety, Compose/Dockerfile contracts và gói research. *Thực thi toàn bộ suite đạt 639 passed, 9 skipped (9 test PostgreSQL chạy unskipped trên job CI postgres-integration), 0 failed.* |
| **infra/, configs/ & .github/workflows/ci.yml — App Containers, Compose & Postgres CI** | **Core Asset** | Bổ sung infra/Dockerfile.api (non-root Python 3.12 + uv), infra/Dockerfile.web + nginx.conf (multi-stage Node 20 -> Nginx 1.27 SPA + API proxy), profile 'app' trong docker-compose.yml (100% cổng 127.0.0.1 + healthcheck), cùng job postgres-integration (postgres:17-alpine) và xác thực JUnit XML receipt trong .github/workflows/ci.yml. *Đã thăng hạng từ Extract & Merge -> Core Asset (toàn bộ hợp đồng container và cổng CI xanh 100%).* |
| **Spec Directory Consolidation (.superpower vs docs/superpowers)** | **Extract & Merge** | Thư mục rác .superpowers/ đã được xóa khỏi đĩa và đưa vào .gitignore; hiện còn tài liệu thiết kế tại .superpower/specs/ và docs/superpowers/. *Có thể hợp nhất .superpower/specs/ về docs/superpowers/ trong đợt dọn tài liệu tiếp theo.* |
| **docs/, data/manifests/, .orchestration/ & reports/*.md** | **Core Asset** | Tài liệu kiến trúc hệ thống (archify HTML/SVG/GIF/WebM, sơ đồ C4/ERD Draw.io & Mermaid), runbook phát hành cục bộ, manifest dữ liệu và nhật ký quyết định SDLC. *Lưu ý nhỏ: 7 tệp HTML archify tĩnh có gọi fonts.googleapis.com khi mở trực tuyến; REPO_SCAN_REPORT.html hoàn toàn self-contained offline.* |
| **Managed Environments & Raw Corpus (.venv, node_modules, lockfiles, amlbench)** | **Core Asset** | Các môi trường phụ thuộc được khóa chặt qua uv.lock (đã đồng bộ numpy/scipy/fincrime entrypoint) và package-lock.json cùng tập mẫu amlbench ngoài Git. *Môi trường cài đặt hợp lệ; loại trừ khỏi thống kê SLOC mã nguồn sở hữu.* |
| **data/raw/amlsim/ — Bản Clone IBM AMLSim v1.0.0 Cục Bộ (Ngoài Git)** | **Deprecate** | Nằm trong vùng data/raw/ (đã gitignore): chứa repo IBM AMLSim v1.0.0 cục bộ trong khi pipeline chỉ đọc 3 tệp .tgz mẫu; research/dataset_audit.py đã được bọc bảo vệ để chạy an toàn khi không có thư mục này. *Không ảnh hưởng Git hay CI; có thể xóa các tệp .java/.groovy cục bộ nếu muốn tiết kiệm thêm ~35 MB đĩa.* |
| **Local Tooling Caches (.mypy_cache, .pytest_cache, .ruff_cache, dist/)** | **Core Asset** | Đã dọn sạch hoàn toàn .worktrees/ (3.09 GB), .drawio-tmp/ (90.09 MB), nonexistent/, .superpowers/ và apps/investigator-web/.mypy_cache/ — giải phóng ~3.17 GiB dung lượng ổ đĩa. *Chỉ còn bộ nhớ đệm kiểm thử/kiểu tĩnh cục bộ và gói wheel/sdist kiểm chứng trong dist/ (tất cả đều nằm trong .gitignore).* |

---

## 4. BẢNG ĐỐI CHIẾU KHẮC PHỤC 10 PHÁT HIỆN KỸ THUẬT (`F-01` .. `F-10`)

| Mã | Mức độ gốc | Trạng thái | Phân loại | Vị trí (`file`) | Nội dung & Bằng chứng khắc phục |
|---|---|---|---|---|---|
| **F-01** | High | **RESOLVED** | Security / AuthN & Rate Limit | `apps/case_api/auth.py, apps/case_api/main.py` | **Xác thực Bearer Token, chống giả mạo analyst_id và giới hạn tần suất /hypothesis**: Trước khi sửa, các endpoint /cases/** không yêu cầu xác thực, nhận trực tiếp analyst_id từ client và thiếu giới hạn tốc độ gọi LLM. ĐÃ KHẮC PHỤC: Bổ sung AuthConfig (CASE_API_TOKEN, CASE_API_TOKENS, CASE_API_AUTH_MODE) so khớp hằng-thời-gian secrets.compare_digest, ép khớp danh tính analyst_id (401 UNAUTHORIZED / 403 FORBIDDEN), kiểm tra 409 SNAPSHOT_CONFLICT trên /feedback, và gắn SlidingWindowRateLimiter (429 RATE_LIMITED) cho /hypothesis. Kiểm chứng bởi tests/api/test_hardening.py. |
| **F-02** | High | **RESOLVED** | Security / Path Traversal | `src/fincrime/streaming/replay.py:20-25, 98-106` | **Chống Path Traversal trên tên topic trong DurableFileQuarantineStore**: Trước khi sửa, _file_for ghép trực tiếp tên topic vào đường dẫn tệp JSONL mà chưa chặn ký tự ../, / hoặc \. ĐÃ KHẮC PHỤC: Kiểm thực topic bằng regex ^[a-zA-Z0-9._-]+$ (chặn '.', '..') trên BrokerRecord, QuarantinedRecord và DurableFileQuarantineStore._file_for, đồng thời xác minh resolved_path.is_relative_to(base_dir). Kiểm chứng bởi tests/streaming/test_replay.py. |
| **F-03** | Medium | **RESOLVED** | Concurrency & Memory Safety | `apps/case_api/main.py:114-145, 586-695` | **Đồng bộ hóa khóa đọc hypothesis_cache (LRU 256) và thu hồi _InFlightLock**: Trước khi sửa, get_workbench đọc hypothesis_cache không giữ global_cache_lock, cache không giới hạn kích thước và in_flight_locks không bao giờ giải phóng. ĐÃ KHẮC PHỤC: Chuyển hypothesis_cache sang OrderedDict LRU (tối đa 256 mục) được bảo vệ bởi global_cache_lock ở mọi điểm đọc/ghi/xóa, và thu hồi khóa _InFlightLock theo bộ đếm waiters trong khối finally. Kiểm chứng đa luồng trong tests/api/test_hardening.py. |
| **F-04** | Medium | **RESOLVED** | ML Training Correctness | `src/fincrime/training/graphsage.py:52-95` | **Bảo toàn trạng thái Adam optimizer qua các epoch trong train_graphsage_epoch**: Trước khi sửa, train_graphsage_epoch tạo mới torch.optim.Adam mỗi lần gọi làm mất bộ đệm exp_avg / exp_avg_sq. ĐÃ KHẮC PHỤC: Bổ sung tham số keyword tùy chọn optimizer: torch.optim.Optimizer | None = None (mặc định tạo mới nếu không truyền để tương thích ngược). Kiểm chứng bảo toàn state buffer qua nhiều epoch trong tests/training/test_graphsage.py. |
| **F-05** | Medium | **RESOLVED** | CI / Type & Lint Gate | `src/fincrime/py.typed, research/__init__.py, pyproject.toml, .github/workflows/ci.yml` | **Chuẩn hóa PEP 561 py.typed, đóng gói research/ và xóa sạch 38 lỗi ruff**: Trước khi sửa, uv run mypy mặc định lỗi thiếu py.typed, mypy trên research/ lỗi duplicate-module và toàn repo tồn tại 38 lỗi ruff. ĐÃ KHẮC PHỤC: Tạo src/fincrime/py.typed và research/__init__.py, cấu hình [tool.mypy] packages = ["fincrime", "apps", "research"], mở rộng .github/workflows/ci.yml và đạt 0 lỗi trên cả ruff format --check (138 tệp), ruff check và mypy strict (91 tệp). |
| **F-06** | Medium | **RESOLVED** | Frontend Resilience & A11y | `apps/investigator-web/src/api.ts, apps/investigator-web/src/CaseWorkspace.tsx` | **Phân tích an toàn API Envelope, hỗ trợ Bearer Token và thay thế window.alert()**: Trước khi sửa, api.ts gọi trực tiếp res.json() dễ văng SyntaxError/TypeError khi gặp lỗi 502 HTML hoặc JSON ngoài envelope, và CaseWorkspace dùng window.alert() chặn luồng UI. ĐÃ KHẮC PHỤC: Xây dựng requestEnvelope/parseEnvelope chuẩn hóa mọi lỗi HTTP/JSON về ErrorEnvelope an toàn, tiêm VITE_CASE_API_TOKEN, và thay toàn bộ 5 lệnh alert() bằng banner thông báo nội tuyến có nút đóng (data-testid="workspace-notice", role="alert"/"status"). Kiểm chứng qua 41/41 Vitest tests. |
| **F-07** | Low | **RESOLVED** | Frontend Architecture | `apps/investigator-web/src/canvas/ForensicCanvas.tsx, src/CaseWorkspace.tsx` | **Loại bỏ props clusters và onToggleCluster không sử dụng trên ForensicCanvas**: Trước khi sửa, CaseWorkspace truyền clusters và onToggleCluster vào ForensicCanvas dù component chỉ gạch dưới bỏ qua (_clusters, _onToggleCluster). ĐÃ KHẮC PHỤC: Dọn bỏ 2 props dư thừa khỏi ForensicCanvasProps và JSX trong khi giữ nguyên export kiểu ClusterProjection và tính năng gom cụm trong InspectorDrawer. |
| **F-08** | Low | **RESOLVED** | Resource Leak & Prompt Topology | `src/fincrime/agent/deepseek.py:56-76, workflow.py:95-105, research/dataset_consumption.py:191` | **Đóng kết nối httpx.Client tạm thời và tích hợp Fund Trace Topology vào prompt**: Trước khi sửa, fallback httpx.Client() trong deepseek.py (và mock_client trong dataset_consumption.py) không được đóng; kết quả get_fund_trace trong workflow.py bị bỏ qua. ĐÃ KHẮC PHỤC: Đóng client tạm trong khối finally:/context manager và truyền kết quả TraceGraphResult vào construct_investigator_prompt để cung cấp tóm tắt đồ thị giao dịch có kiểm soát cho LLM. Kiểm chứng trong tests/agent/test_deepseek.py & test_workflow.py. |
| **F-09** | Low | **RESOLVED** | Performance & Modularity | `src/fincrime/storage/postgres.py:42-46, cases/pinning.py, apps/case_api/mappers.py` | **Xác thực trực tiếp JSONB không qua json.dumps và tách module DTO mappers**: Trước khi sửa, 11 vị trí gọi Model.model_validate_json(json.dumps(row.payload)) gây tuần tự hóa kép và main.py lặp lại hàng trăm dòng khởi tạo/mapping DTO. ĐÃ KHẮC PHỤC: Dùng hàm dùng chung validate_jsonb_payload(Model, row.payload) tại cả 11 vị trí và trích xuất toàn bộ DTO + hàm ánh xạ sang apps/case_api/mappers.py (giảm main.py từ 1,085 xuống 740 dòng sạch). |
| **F-10** | Low | **RESOLVED** | Packaging, CLI & Bundle Splitting | `pyproject.toml:21-27, src/fincrime/cli.py, apps/investigator-web/vite.config.ts` | **Khai báo numpy/scipy, entrypoint CLI fincrime và tách vendor chunk Cytoscape/React**: Trước khi sửa, pyproject.toml thiếu khai báo trực tiếp numpy/scipy và [project.scripts], còn gói JS build đơn khối nặng 697.8 kB (>500 kB). ĐÃ KHẮC PHỤC: Khai báo numpy>=2.0,<3, scipy>=1.14,<2 và fincrime = "fincrime.cli:main" trong pyproject.toml; cấu hình manualChunks trong vite.config.ts tách cytoscape (443.83 kB), react-vendor (193.69 kB) và index (59.58 kB) — toàn bộ dưới ngưỡng 500 kB với 0 cảnh báo. |

---

## 5. KẾT QUẢ KIỂM THỬ, LINT, TYPE & BUILD GATES (ĐO TRỰC TIẾP NGÀY 18/11/2026)

| Công cụ / Cổng kiểm tra | Lệnh thực thi thực tế | Kết quả xác minh trực tiếp |
|---|---|---|
| **Ruff Format Gate** | `uv run ruff format --check src apps research tests migrations` | **PASS (Exit 0):** `142 files already formatted` (`0` lỗi định dạng). |
| **Ruff Lint Gate** | `uv run ruff check src apps research tests migrations` | **PASS (Exit 0):** `All checks passed!` (giảm từ `38` lỗi xuống **`0` lỗi**). |
| **MyPy (Bare Default CLI)** | `uv run mypy` | **PASS (Exit 0):** `Success: no issues found in 101 source files` (xác nhận `src/fincrime/py.typed` + `[tool.mypy] packages`). |
| **MyPy (Explicit CI Gate)** | `uv run mypy src apps research migrations` | **PASS (Exit 0):** `Success: no issues found in 79 source files` (Strict mode). |
| **Pytest & JUnit XML Receipt** | `uv run --all-groups pytest --junitxml=... -q --tb=short` | **PASS (Exit 0):** **`639 passed, 9 skipped, 0 failed`** trên **648 test cases**; `verify_junit_xml_receipt(...) is True` (9 test PostgreSQL chạy unskipped trên job CI `postgres-integration`). |
| **CLI Entrypoint & Alert Seeding** | `uv run fincrime seed-alert-cases --include-demo-fixture` | **PASS (Exit 0):** Hiển thị đầy đủ 7 subcommands và nạp trực tiếp vụ án nhân quả `TraceLab` từ AMLSim vào SQLite/PostgreSQL. |
| **Python Package Build** | `uv build` | **PASS (Exit 0):** Đóng gói thành công `financial_crime_intelligence_platform-0.1.0.tar.gz` & `...-py3-none-any.whl`. |
| **Vitest (Frontend Unit/UI)** | `cd apps/investigator-web && npm test -- --run` | **PASS (Exit 0):** `7 passed (7)` test files, **`51 passed (51)` tests**. |
| **Frontend Production Build** | `cd apps/investigator-web && npm run build` | **PASS (Exit 0, 0 warnings):** `index.css` (`18.84 kB`), `index.js` (`84.34 kB`), `react-vendor.js` (`193.69 kB`), `cytoscape.js` (`443.83 kB`) — toàn bộ `< 500 kB`. |
| **Playwright Real-Browser E2E** | `npx playwright test` & `LIVE_E2E=1 npx playwright test` | **PASS (Exit 0):** **`8 passed (8)`** trên Chromium headless (`1440x900` & `1920x1080`) bao gồm kiểm thử tích hợp không mock với FastAPI + SQLite + `/metrics`. |

---

## 6. ĐỊNH HƯỚNG TIẾP THEO CHO GIAI ĐOẠN V2 (POST-V1 ROADMAP)

1. **Streaming Transport Adapters (V2):** Kết nối máy trạng thái `fincrime.streaming.replay` với Kafka 4.0 consumer/producer và Redis 8.0 state/rate-limit store thực tế theo cấu hình `infra/docker-compose.yml`.
2. **OIDC / SSO Federation (V2):** Nâng cấp lớp xác thực Bearer token gắn `analyst_id` hiện tại trong `apps/case_api/auth.py` lên OAuth2/OIDC JWT ký bất đối xứng khi triển khai đa người dùng tập trung.
3. **Hợp nhất thư mục tài liệu `.superpower/specs/`:** Gom các bản đặc tả lịch sử trong `.superpower/specs/` về `docs/superpowers/` và nội địa hóa font trong các tệp HTML minh họa `docs/architecture/archify/` nếu cần mở trực tiếp trên máy trạm cách ly mạng.

---
*Báo cáo được tái tạo tự động từ dữ liệu kiểm kê thực tế sau khi hoàn tất ổn định hóa nhánh `feat/v1-stabilization`.*
