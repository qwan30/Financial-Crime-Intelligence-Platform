# Điều tra cảnh báo tổng hợp trên FCIP

Chạy tại gốc checkout với Python 3.12, uv và PowerShell. Chỉ dùng dữ liệu giả lập. Chế độ này giới hạn ở `source:demo:fan-in-07:v1` và mã băm phiếu nhập của [ca mẫu](../../configs/pilot-alert.json). Dùng một kho mới cho mỗi tổ chức. Không mở kho này từ dịch vụ khác. Máy chủ cũ ở chế độ optional có thể đọc hồ sơ ban đầu trước khi lưu chứng cứ điều tra.

## Chạy thử tự động

```powershell
$env:DEEPSEEK_API_KEY = ""
$env:DATABASE_URL = ""
$env:CASE_API_TOKEN = ""
$env:CASE_API_TOKENS = ""
$env:CASE_API_AUTH_MODE = ""
$env:CASE_API_REVIEWERS = ""
$env:CASE_API_PILOT_USERS = ""
uv sync --locked
if ($LASTEXITCODE) { throw "Sync failed" }
uv run --locked pytest -s tests/api/test_pilot_http.py::test_sqlite_cli_http_restart
if ($LASTEXITCODE) { throw "SQLite failed" }
```

Muốn kiểm tra cả PostgreSQL 17, cung cấp `TEST_DATABASE_URL` trong môi trường tiến trình với driver `postgresql+psycopg`, chỉ trỏ tới cơ sở thử nghiệm riêng cho phép tạo schema. Fixture tạo schema ngẫu nhiên, chạy Alembic rồi thu hồi schema vừa tạo. Chuẩn bị [mẫu AMLSim có kiểm tra hash](../../README.md#prepare-the-amlsim-sample) cho bài hồi quy cũ. Chạy các lệnh này trước khi đặt cấu hình thủ công.

```powershell
if (-not $env:TEST_DATABASE_URL) { throw "Disposable PostgreSQL 17 required" }
uv run --locked pytest -s tests/api/test_pilot_http.py tests/api/test_investigation.py
if ($LASTEXITCODE) { throw "HTTP checks failed" }
uv run --locked pytest -rs --junitxml=artifacts/pilot-acceptance/pytest.xml
if ($LASTEXITCODE) { throw "Regression failed" }
uv run --locked python -c "from pathlib import Path; from fincrime.release.manifest import verify_junit_xml_receipt; assert verify_junit_xml_receipt(Path('artifacts/pilot-acceptance/pytest.xml'), allow_skips=False)"
if ($LASTEXITCODE) { throw "Receipt incomplete" }
uv run --locked python -m research.attribution_eval
if ($LASTEXITCODE) { throw "Allocation audit failed" }
```

## Thực hiện bằng tay

Ví dụ dùng hai danh tính cục bộ. Trong thí điểm với người dùng, phân phối riêng từng token. Không in hoặc ghi token vào tệp. Tạo tiến trình con từ cùng cửa sổ PowerShell để kế thừa biến môi trường.

```powershell
$maker = [guid]::NewGuid().ToString("N")
$checker = [guid]::NewGuid().ToString("N")
$env:DATABASE_URL = "sqlite:///artifacts/pilot-$([guid]::NewGuid().ToString('N')).db"
$env:DEEPSEEK_API_KEY = ""
$env:CASE_API_TOKEN = ""
$env:CASE_API_AUTH_MODE = "required"
$env:CASE_API_TOKENS = "maker:$maker,checker:$checker"
$env:CASE_API_REVIEWERS = "checker"
$env:CASE_API_PILOT_USERS = "maker,checker"
uv run --locked fincrime import-source-alert --input configs/pilot-alert.json
if ($LASTEXITCODE) { throw "Import failed" }
$server = Start-Process -FilePath ".venv/Scripts/python.exe" -ArgumentList "-m","uvicorn","apps.case_api.main:app","--host","127.0.0.1","--port","8017","--no-access-log" -PassThru -WindowStyle Hidden
$base = "http://127.0.0.1:8017/cases/source:demo:fan-in-07:v1"
$write = @{Authorization="Bearer $maker"}
$review = @{Authorization="Bearer $checker"}
```

Chờ máy chủ sẵn sàng. Nếu cổng đã có dịch vụ, chọn cổng trống trước khi khởi chạy. Không gửi token tới máy chủ khác.

```powershell
if ($server.HasExited) { throw "Uvicorn failed" }
Invoke-RestMethod "http://127.0.0.1:8017/healthz"
$discovery = (Invoke-RestMethod "$base/discovery?q=hub" -Headers $write).data
$discovery.candidates
$discovery.transactions | Format-Table id,source,target,status,amount_vnd,available_at
$selection = @{query="hub";account_id="hub";entity_id="entity-hub";edge_ids=@("t5");assessment="candidate"}
$write["If-Match"] = '"' + $discovery.snapshot_hash + '"'
$first = (Invoke-RestMethod "$base/investigation" -Method Post -Headers $write -ContentType "application/json" -Body ($selection | ConvertTo-Json)).data
$first.attribution
$selection["include_opening"] = $true
$write["If-Match"] = '"' + $first.snapshot_hash + '"'
$second = (Invoke-RestMethod "$base/investigation" -Method Post -Headers $write -ContentType "application/json" -Body ($selection | ConvertTo-Json)).data
$second.attribution
$proposal = @{analystId="maker";disposition="ESCALATE";reason="Review settlement references";snapshotHash=$second.snapshot_hash;adjudicationStatus="PENDING"}
Invoke-RestMethod "$base/feedback" -Method Post -Headers $write -ContentType "application/json" -Body ($proposal | ConvertTo-Json)
$proposal.analystId = "checker"
$proposal.adjudicationStatus = "ACCEPTED"
Invoke-RestMethod "$base/feedback" -Method Post -Headers $review -ContentType "application/json" -Body ($proposal | ConvertTo-Json)
(Invoke-RestMethod "$base/sar" -Headers $review).data.markdownReport
Stop-Process -InputObject $server
```

Tìm chính xác, không phân biệt hoa thường, theo ID tài khoản, thực thể, giao dịch, bí danh hoặc thiết bị. Thử `alias-shared`, `device-shared` và `t5`. Khám phá tối đa 3 chặng và 40 dòng, giữ riêng trạng thái chặn và chờ. Chọn `assessment="disputed"` để bác liên kết, không tự hợp nhất. Mỗi lần lưu là đánh giá đầy đủ cho phiên bản mới. Cạnh đã thêm vẫn nằm trong hồ sơ. Dùng `include_opening=true` để đưa bằng chứng số dư vào đánh giá đó. Số dư và danh tính người thao tác lấy từ máy chủ. Chỉ t3 thuộc phép tính quy tiền. Khoản t5 ở tài khoản khác.

Thiếu token trả 401, ngoài quyền trả 403. Thiếu If-Match trả 428. Khi gặp 409, đọc lại ảnh chụp rồi đánh giá lại. Dữ liệu sai hoặc thiếu toàn vẹn trả 422. Nhập lại trả phiếu gốc. Thay đổi cảnh báo cần phiên bản nguồn mới, nằm ngoài phạm vi pilot v1. Quyết định chỉ có hiệu lực trên mã băm đã duyệt. SAR luôn là bản nháp.

## Xác minh hiện vật nghiên cứu cục bộ

Chạy [đối chứng xếp hạng](../../reports/ranking-evaluation.md) và bộ pytest đầy đủ trước. Mẫu sau dựng lại F7 seed 11 trên split 42, đo PSI điểm thô calibration so với test, xác minh đúng danh mục nghiên cứu và JUnit. Chi phí tiền mặt bằng 0 cho lượt chạy nội bộ không gọi dịch vụ trả phí. Thư mục artifacts không đưa vào Git. Đây là phép kiểm kỹ thuật trên cây làm việc.

```powershell
@'
from pathlib import Path
from fincrime.monitoring.drift import fit_psi_bins, calculate_psi
from fincrime.release.manifest import build_release_manifest, verify_release_manifest
from fincrime.training.baselines import fit_lightgbm, predict_scores
from research.ranking_eval import replay, create_deterministic_splits
from research.attribution_eval import evaluate
from fincrime.cases.source_alert import SourceAlert, import_alert
from tempfile import TemporaryDirectory
import json
out = Path("artifacts/pilot-acceptance")
receipt = out / "pytest.xml"
ids, x, y = replay()
train, _, cal, test = create_deterministic_splits(y, 42)
model = fit_lightgbm(x[train, :7], y[train], 11)
model.booster_.save_model(str(out / "f7.txt"))
psi = calculate_psi(fit_psi_bins(predict_scores(model, x[cal, :7])), predict_scores(model, x[test, :7]))
with TemporaryDirectory() as tmp:
    alert = SourceAlert.model_validate_json(Path("configs/pilot-alert.json").read_bytes())
    trace = import_alert(alert, f"sqlite:///{tmp}/trace.db")
(out / "trace.json").write_text(json.dumps({"trace":trace.model_dump(), "exhaustive":evaluate()},indent=2))
files = dict(dataset=Path("data/raw/amlsim/sample/20K_fanin200.tgz"),
             split=Path("reports/ranking-manifest.json"), feature_config=Path("research/ranking_eval.py"),
             model_weights=out / "f7.txt", trace_report=out / "trace.json")
manifest = build_release_manifest("RESEARCH_RELEASE",files,psi,0,True,
    ("Local working tree, AMLSim split 42, F7 uncalibrated scores, no deployment",),
    junit_xml_path=receipt)
print(psi, "verified", verify_release_manifest(manifest,files,junit_xml_path=receipt))
(out / "manifest.json").write_text(manifest.model_dump_json(indent=2))
'@ | uv run --locked python -
if ($LASTEXITCODE) { throw "Manifest failed" }
```
