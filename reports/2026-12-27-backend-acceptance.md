# Nghiệm thu backend điều tra cảnh báo AML · 27/12/2026

**Quyết định — Có thể diễn tập trên dữ liệu tổng hợp. Chưa đủ điều kiện dùng dữ liệu khách hàng, ký phát hành hoặc tự động ra quyết định.** Hàng đợi đã giữ đúng thứ tự ưu tiên của 5 hồ sơ mẫu và giảm từ 219 xuống 5 lệnh SELECT. Chưa có số đo về số phút điều tra viên tiết kiệm hoặc mức thay đổi tỷ lệ bỏ sót chứng cứ.

Phạm vi dựa trên [đánh giá ngày 16/12, đặc biệt mục 3, 6, 8 và 9](../review-spec-16-12-2026.md), hướng sản phẩm đã thảo luận và [PR #60](https://github.com/qwan30/Financial-Crime-Intelligence-Platform/pull/60). So với mã gốc `b633a615`, vòng này giữ giao diện CLI và Case API. Workbench là dữ liệu trả về cho ứng dụng khách. Không có giao diện web cho điều tra viên trong phạm vi bàn giao.

## Người dùng nhận được gì?

| Người dùng và vướng mắc | Kết quả trên mẫu (measured) | Giá trị dự kiến (inferred) |
|---|---|---|
| Chuyên viên AML phải tìm lại dữ liệu quanh một cảnh báo đã có | Nhập 1 cảnh báo, truy được 3/4 giao dịch, giải thích 1 dòng đến muộn, nêu 2 nguồn thiếu | Biết cần bổ sung KYC và số dư đầu kỳ trước khi kết luận |
| Trưởng nhóm cần đúng thứ tự xử lý | 5/5 vị trí API trùng CLI, trước đó 0/5 trên cùng lô | Tránh ưu tiên nhầm theo mã hồ sơ hoặc điểm của đối tác |
| Kiểm soát viên cần biết hồ sơ nào đã được duyệt | Hai người, 1 đề xuất, 1 lần duyệt, 2 sự kiện sau khi gửi lại và khởi động lại | Có thể đối chiếu quyết định với đúng phiên bản chứng cứ |
| Chủ hệ thống cần tái lập kết quả và nhận ra lỗi | 618 kiểm thử đạt, 0 bỏ qua. Lỗi dữ liệu đã thử chặn xuất hồ sơ, kiểm tra phát hành loại biên bản thiếu điều kiện | Giảm nguy cơ dựa vào hồ sơ hoặc biên bản kiểm thử sai |

**Mức khớp với ca mẫu.** [Cảnh báo FAN_IN](../configs/pilot-alert.json) có 7 triệu và 3 triệu VND đi vào, 50 triệu đi ra. Thêm 2 triệu phát sinh lúc 09:30 nhưng chỉ khả dụng lúc 10:06, sau giờ chốt 10:05 (UTC+7). Ba giao dịch quan sát được cộng thành 60 triệu tiền luân chuyển. Không thể quy 50 triệu đầu ra cho hai bên gửi, xác định nguồn của phần chênh lệch, hoặc suy ra vi phạm khi thiếu số dư và KYC. Ghim giao dịch 7 triệu chỉ ghi nhận lựa chọn của chuyên viên. Đây là bước chuẩn bị hồ sơ để con người đánh giá.

## Yêu cầu chức năng và tiêu chí nghiệm thu

FR là yêu cầu chức năng, NFR là yêu cầu phi chức năng. Mỗi hàng có phép thử nghiệm thu (AC). **Đạt** chỉ áp dụng cho điều kiện ghi trong hàng. **Một phần** còn thiếu khả năng cần cho vận hành. **Chưa đo** cần dữ liệu mới. **Chưa đạt** có khoảng trống đã biết. Các mã dưới đây dùng để truy vết trong lần đánh giá này.

| Mã | Chức năng và tiêu chí chấp nhận | Kết quả và bằng chứng |
|---|---|---|
| **1 · Dữ liệu và tiếp nhận** | | |
| FR01 | Kiểm tra tài nguyên và nguồn, chặn sai checksum hoặc gói không an toàn, đánh giá dung lượng trước nhập | **Đạt** cho mẫu. [Kiểm thử dữ liệu](../tests/data/) và [tài nguyên](../tests/feasibility/). Lệnh kiểm tra dung lượng không cấp phép cho dữ liệu thật |
| FR02 | Nhận cảnh báo có sẵn, giữ mã tổ chức, cảnh báo, phiên bản, quy tắc, giờ phát hiện, hạn, thời điểm dữ liệu khả dụng và danh mục nguồn thiếu | **Đạt** với một tài khoản synthetic-vnd, số tiền nguyên dương, tối đa 15.000 giao dịch. [Kiểm thử đầu vào](../tests/cases/test_source_alert.py) loại ID trùng, thời gian thiếu múi giờ, số lẻ và phiên bản mồ côi |
| FR03 | Đảo thứ tự rồi nhập lại không tạo bản sao, nội dung khác cùng phiên bản bị từ chối, v2 trỏ về v1 | **Đạt** trên SQLite và PostgreSQL. Phiếu nhập gốc giữ nguyên sau ghim. Bản làm việc có mã băm mới |
| FR04 | Lấy đầy đủ giao dịch từ sổ nguồn chỉ đọc, đối soát từng dòng, đảo bút toán, trạng thái hạch toán, KYC lịch sử và số dư | **Một phần**. Có tệp mô phỏng và thông báo dữ liệu thiếu. Chưa có kết nối ngân hàng, sổ giao nhận hay quy trình đối soát nguồn thật |
| **2 · Ưu tiên và truy vết** | | |
| FR05 | Tạo lô thử với thời điểm chốt và giới hạn số dòng, chọn top K bằng quy tắc có thể tái lập | **Đạt** với 5 hồ sơ AMLSim. [Cầu nối dữ liệu](../src/fincrime/cases/alert_bridge.py) dùng điểm tương đối. Cảnh báo nhập trực tiếp bỏ qua bước xếp hạng |
| FR06 | Tạo ảnh chụp, truy vết theo thời gian từ tài khoản hoặc giao dịch, giới hạn hướng, số chặng và số cạnh, mở rộng đồ thị | **Đạt** trong [CLI truy vết](../tests/tracing/test_cli.py), [thuật toán](../tests/tracing/) và API. Lô tạo hồ sơ giới hạn 3 chặng, 40 cạnh. Mọi tuyến chỉ là ứng viên |
| FR07 | Phân biệt thiếu thông tin với phản chứng, đếm đối tác trực tiếp, hiển thị lý do dừng và thứ tự chưa xác định | **Đạt** trên [ca hồi quy](../tests/cases/test_alert_bridge.py). Mẫu kiểm tra có 5 đối tác trực tiếp. Trên 5 bản nháp AMLSim, 5 nêu giới hạn cạnh và 2 nêu giao dịch cùng thời điểm |
| FR08 | Đo độ đúng từng cạnh với nhãn độc lập, phân biệt đúng, sai và chưa biết | **Một phần**. [Bộ đánh giá](../tests/evaluation/) hỗ trợ đánh giá, mẫu fan-in thiếu nhãn chuẩn độc lập theo cạnh. Chưa thể tính độ đúng truy vết thực tế |
| **3 · Hồ sơ, hàng đợi và chứng cứ** | | |
| FR09 | Tạo, đọc và tìm hồ sơ, phân trang ổn định trong cùng dữ liệu, lọc theo quyết định của phiên bản hiện hành | **Đạt** trong [API](../tests/api/test_case_api.py) và [kiểm tra SQL](../tests/api/test_queue_queries.py). Lọc sai trả 422, trang quá cuối vẫn trả đúng tổng. Tách điểm tài khoản gốc và điểm cao nhất trong đồ thị |
| FR10 | Xem workbench, ghim hoặc bỏ ghim với phiên bản hiện tại, phát hiện hồ sơ thiếu chứng cứ hoặc dữ liệu bị thay đổi | **Đạt** cho [các lỗi đã thử](../tests/cases/test_source_alert.py). Không có If-Match trả 428, đúng trả 200, cũ trả 409. Thiếu cạnh, sai dữ liệu chuẩn hóa hay lệch giữa ghim và giao dịch chặn workbench và SAR với 422 |
| FR11 | Tạo bản nháp SAR/STR, nêu chứng cứ, giới hạn, phiên bản và quyết định hiện hành, tách tiền tệ | **Đạt** cho [bản nháp](../tests/api/test_e2e_endpoints.py). 1.000 USD và 1.000 VND được liệt kê riêng, tổng vô hướng trả null. Không tự nộp báo cáo |
| FR12 | Theo dõi thời hạn, giao việc, nhắc quá hạn, lưu lịch sử xuất và chữ ký nghiệp vụ | **Một phần**. Có hạn trong bằng chứng nguồn và lịch sử phản hồi. Chưa có quy trình giao việc, cảnh báo quá hạn và sổ xuất được ký |
| **4 · Phê duyệt và AI hỗ trợ** | | |
| FR13 | Lập đề xuất, người duyệt khác danh tính xử lý cùng phiên bản và quyết định, giữ lịch sử khi có thay đổi | **Đạt** trong chế độ required với token gắn danh tính. [Hai người duyệt đồng thời](../tests/api/test_auth_review.py) nhận 200 và 409. Tự duyệt bị chặn 403. Quyết định cũ không gắn sang ảnh chụp mới |
| FR14 | Yêu cầu giả thuyết có dẫn chứng, kiểm tra số tiền và đơn vị, có thể kết thúc nghiệp vụ khi tắt AI | **Đạt** trên [kiểm thử giả lập](../tests/agent/test_workflow.py) và HTTP khi tắt AI. [10/10 ca chuẩn](../tests/agent/test_evaluation.py) khớp kỳ vọng, độ chính xác trích dẫn 1,0, tỷ lệ từ chối trả lời 40% |
| FR15 | Xác minh chủ thể, chiều chuyển, phủ định và phản chứng của câu do mô hình sinh trên ca mới | **Chưa đo** với nhà cung cấp thật. Chưa đủ cơ sở dùng AI cho quyết định hoặc gửi dữ liệu thật ra ngoài |
| **5 · Nghiên cứu, luồng sự kiện và phát hành** | | |
| FR16 | Huấn luyện và so sánh logistic với LightGBM trên cùng tập, ghi đúng chênh lệch và quyết định cho phép sử dụng | **Đạt** cho [thử nghiệm hồi cứu](../research/train_baseline.py). Kết quả NO-GO cho phát hành mô hình |
| FR17 | Phát lại cùng chuỗi sự kiện, phát hiện trùng hoặc sai thứ tự, so sánh đặc trưng online và offline, loại kết quả timeout một phần | **Đạt** trên [bộ phát lại](../tests/streaming/) và [kiểm thử đánh giá](../tests/research/test_dataset_audit.py). Chưa xác minh kết nối Kafka liên tục tới kho hồ sơ |
| FR18 | Cung cấp tình trạng dịch vụ, metrics, đo dịch chuyển phân phối, lưu hiện vật và kiểm tra danh mục phát hành | **Đạt** trong [kiểm thử giám sát](../tests/monitoring/) và [bộ kiểm tra phát hành](../tests/release/). Bản phát hành thật còn thiếu bằng chứng vận hành và phê duyệt |

## Yêu cầu phi chức năng và tiêu chí nghiệm thu

| Mã | Điều kiện cần kiểm tra | Kết quả |
|---|---|---|
| NFR01 · Toàn vẹn | Thay dữ liệu hoặc cấu hình truy vết phải đổi mã băm. Từ chối xuất khi phát hiện bất nhất | **Đạt** cho dữ liệu và các tình huống kiểm tra tại FR03, FR07 và FR10. Mã băm nội bộ không thay thế chứng thực nguồn độc lập |
| NFR02 · Nhất quán | Gửi lặp và tranh chấp cùng đề xuất chỉ tạo một kết quả duyệt. Dữ liệu đã lưu còn nguyên sau khởi động lại | **Đạt** với khóa giao dịch SQLite và PostgreSQL trong kiểm thử. Đã thử khởi động lại HTTP trên SQLite |
| NFR03 · Chi phí truy vấn | Trên bài kiểm tra 500 dòng, trang 5 hồ sơ và bộ lọc giới hạn 1 dùng tối đa 7 câu SQL mỗi yêu cầu, workbench tối đa 6 | **Đạt** trên hai hệ quản trị. Đây là ngưỡng hồi quy kỹ thuật, chưa có cam kết p95 ở tải đỉnh |
| NFR04 · Quyền riêng tư và truy cập | Từ chối yêu cầu sai quyền, phân tách người lập và duyệt, cách ly theo tổ chức và hồ sơ, kiểm soát khóa, truy cập và xuất | **Một phần**. Có token và vai trò duyệt khi bắt buộc đăng nhập. Thiếu phân quyền doanh nghiệp, cách ly khách hàng và nhật ký đầy đủ. Chế độ optional chỉ dùng demo |
| NFR05 · Tính chính xác tiền tệ | Dữ liệu đầu vào đúng đơn vị, tổng riêng theo tiền tệ, tính chính xác theo đơn vị nhỏ nhất xuyên suốt | **Một phần**. VND đầu vào là số nguyên có giới hạn, mô hình đồ thị và tổng vẫn dùng số thực. Chưa chứng minh độ chính xác sổ cái |
| NFR06 · Khả năng phục hồi | Thử mất nguồn, dừng giữa lô, phục hồi sao lưu, đối soát đủ cảnh báo, quyết định và hạn | **Chưa đạt**. Khởi động lại một dịch vụ và phát lại tệp chỉ kiểm tra được một phần của quy trình |
| NFR07 · Tái lập kiểm thử | Khóa phụ thuộc, lint, định dạng, kiểu, pytest có PostgreSQL và không bỏ qua, đóng gói, kiểm tra cấu hình Compose | **Đạt** tại máy cục bộ. Chưa chạy GitHub Actions hay triển khai. Không có bản phát hành đã ký |
| NFR08 · Chất lượng mô hình | Tách thời gian độc lập, biết khi nào nhãn khả dụng, có tập sinh độc lập và nhãn chuẩn theo cạnh | **Chưa đạt**. Chia ngẫu nhiên cùng một quần thể, mã băm split hiện chỉ ràng buộc thống kê, cấu hình còn hash mẫu. Cần khóa danh sách ID và thời điểm trước khi so sánh tiếp |
| NFR09 · Tác động nghiệp vụ | So với SQL tối ưu, tiết kiệm trung bình ≥20% với cận dưới 95% >0, cận trên một phía 95% chênh lệch bỏ sót <2 điểm phần trăm | **Chưa đo**. Không có quan sát của điều tra viên thật trong lần kiểm tra này |

**Tổng hợp** · 14/18 FR đạt trong phạm vi hẹp, 3 một phần, 1 chưa đo. 4/9 NFR đạt, 2 một phần, 2 chưa đạt, 1 chưa đo. Từng điều kiện an toàn phải đạt trước khi dùng dữ liệu thật. Không lấy trung bình các hàng để quyết định triển khai.

## Phép đo có thể kiểm tra lại

### Hàng đợi và tính minh bạch (measured)

So cùng [mẫu AMLSim](../data/manifests/amlsim-20k-fanin200.json) đã kiểm SHA-256, cùng Python 3.12, SQLite mới, AI tắt. Trong 118.250 dòng, 89.333 dòng đến tick 100. Lệnh mặc định lấy 15.000 dòng đầu sau lọc (16,79% phần đủ điều kiện, tick 1–37). Không suy rộng kết quả sang toàn bộ đồ thị.

| Thao tác | SELECT gốc | SELECT mới | Tổng câu SQL mới kể cả BEGIN |
|---|---:|---:|---:|
| GET /cases?limit=5 | 219 | 5 | 6 |
| GET /cases?limit=1 | 46 | 5 | 6 |
| GET /cases?limit=1&disposition=UNREVIEWED | 54 | 5 | 6 |
| Workbench tài khoản 9988 | 43 | 5 | 6 |
| SAR tài khoản 9988 | 6 | 7 | 8 |

Để lặp lại, chạy [thiết lập mẫu](../README.md#prepare-the-amlsim-sample) ở mỗi phiên bản. Dùng `seed_cases_from_amlsim_archive` với tham số mặc định, sau đó `TestClient(create_app(database_url=...))` trỏ cùng tệp. Sau khi ứng dụng khởi động, gắn sự kiện SQLAlchemy `before_cursor_execute` vào `client.app.state.engine` như [test truy vấn](../tests/api/test_queue_queries.py). Xóa bộ đếm trước mỗi GET, đếm từ đầu của từng lệnh. Dùng tiền tố `/cases/alert:amlsim-20k-fanin200:9988/` cho hai hàng cuối. Bài kiểm tra hồi quy dùng 500 dòng để chạy nhanh, phép đo trên dùng 15.000.

- Trang 5 hồ sơ giảm 214/219 = **97,72% số SELECT**. Đọc SAR thêm một SELECT trong luồng có kiểm tra toàn vẹn. Số câu lệnh không cho biết độ trễ, chi phí CPU hoặc thời gian làm việc của chuyên viên.
- Thứ tự cũ là 9985, 9986, 9988, 9993, 9999. Thứ tự hiện tại trùng CLI ở cả 5 vị trí, lần lượt 9988 (0,8711), 9985 (0,8569), 9993 (0,8475), 9999 (0,8454), 9986 (0,8372). Thời điểm tạo mới hơn vẫn được ưu tiên trước điểm. Điểm này không phải xác suất phạm tội.
- Đọc cả 5 SAR, số bản nêu `EDGE_BUDGET` tăng 0 → 5, `SAME_TIMESTAMP_ORDER_UNKNOWN` tăng 0 → 2, tổng số mục giảm nhẹ do thiếu thông tin giảm 5 → 0. Cảnh báo hiển thị rõ hơn, phạm vi truy vết vẫn bị giới hạn.

### Thử nghiệm mô hình riêng biệt (measured)

Chạy `uv run python -m research.train_baseline --output artifacts/review-20261227` với tệp đặc trưng có sẵn tại `research/reports/dataset-audit-001/amlsim-20k-fanin200/per-account-features.json` (ngoài Git, SHA-256 `0f1177566839ea3bec913daaab648f33717bb4f0d0bd67cb3159828fb4d5f074`). Chia 20.000 tài khoản theo tỷ lệ 60/15/10/15, seed chia tập 42, 3.000 tài khoản kiểm tra có 143 nhãn dương. Trung bình trên các seed huấn luyện 11, 23, 37, 53, 71 cùng một tập.

| Mô hình | Dương trong top 100 | Recall@100 | PR-AUC | Brier |
|---|---:|---:|---:|---:|
| Logistic regression | 35 | 24,48% | 0,2273 | 0,0410 |
| LightGBM | 56 | 39,16% | 0,4406 | 0,0326 |

Chênh lệch **21 nhãn dương trên 100 vị trí** chỉ áp dụng cho hai mô hình hồi cứu. Năm seed cùng điểm precision@100 không tạo ra năm quần thể độc lập. Không có đối chứng với luật trong lần huấn luyện này. Không suy ra số vụ phát hiện thêm trong vận hành. Không triển khai mô hình vào hàng đợi.

<details>
<summary>Tạo lại dữ liệu huấn luyện từ mẫu fan-in đã kiểm tra</summary>

Từ thư mục gốc, làm theo [hướng dẫn tải mẫu](../README.md#prepare-the-amlsim-sample). Đoạn PowerShell dưới đây dùng [cấu hình kiểm tra nguồn](../configs/research/dataset-audit.json), kiểm tra SHA-256 của gói và đối chiếu mã băm của toàn bộ trường trong 20.000 dòng theo đúng thứ tự. Tệp tạo lại chỉ chứa phần `data`, vì vậy mã băm toàn tệp khác bản lưu có thêm thông tin lần chạy. Dùng thư mục đầu ra mới cho mỗi lần chạy.

```powershell
@'
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from research.dataset_audit import AuditConfig, profile_source, read_members
from research.dataset_analysis import analyze_source

config = AuditConfig.model_validate_json(Path("configs/research/dataset-audit.json").read_bytes())
source = next(s for s in config.sources if s.source_id == "amlsim-20k-fanin200")
with TemporaryDirectory() as tmp:
    frames = profile_source(source, config, read_members(source), Path(tmp) / source.source_id)
    result = analyze_source(frames["public"], frames["nodes"], source.source_id, config.model_dump(mode="json"))
if not result["verification_passed"]:
    raise ValueError("Feature checks failed")
rows = result["per-account-features"]
digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
print(len(rows), digest)
if digest != "8c812c128e2e6e1456fb823072fb9b1b8bafd1952ab06ffb1ae6c022db91c6f2":
    raise ValueError("Reference rows differ")
out = Path("artifacts/review-fanin-repro/features.json")
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("x", encoding="utf-8") as f:
    json.dump({"data": rows}, f)
'@ | uv run --locked python -
if ($LASTEXITCODE -ne 0) { throw "Feature extraction failed" }
uv run --locked python -m research.train_baseline --features artifacts/review-fanin-repro/features.json --output artifacts/review-fanin-repro/models
if ($LASTEXITCODE -ne 0) { throw "Baseline training failed" }
```

Đã tạo lại 20.000 dòng từ gói fan-in và đối chiếu thành công mã băm phần dữ liệu với tệp huấn luyện ban đầu. Đọc `models/evaluation.json` để so sánh với bảng trên.

</details>

### Bằng chứng kiểm thử và phản biện

- Đã chạy cả 7 lệnh [CLI](../src/fincrime/cli.py) gồm `resource-profile`, `pilot-admission`, `write-run-artifact`, `seed-alert-cases`, `import-source-alert`, `trace-import-amlsim` và `trace`. Nhập toàn bộ mẫu fan-in, đặt mỗi tick bằng một giờ từ 01/01/2026 UTC rồi truy vết tài khoản 9988 hai chiều đến tick 100. Kết quả có 89.333 giao dịch trong ảnh chụp, trả 40 cạnh và trạng thái TRUNCATED với lý do EDGE_BUDGET. Có thêm [5 bài kiểm tra lệnh trace](../tests/tracing/test_cli.py).
- [Danh sách 12 thao tác HTTP](../README.md#run-the-case-api) bao gồm health, metrics, tạo/đọc/liệt kê hồ sơ, workbench, mở rộng, ghim, giả thuyết, ghi/đọc phản hồi và SAR. Đã kiểm tra OpenAPI và chạy Uvicorn thật trên loopback với 5 hồ sơ tạo mẫu và 1 cảnh báo nhập. Khi thiếu token, hàng đợi trả 401. AI tắt trả AI_UNAVAILABLE. Sau nhập lại và khởi động lại, bản nháp giữ đúng phiên bản, 1 ghim 7.000.000 VND và 2 sự kiện cho quyết định ESCALATE được chấp nhận. Tạo mới và đọc riêng hồ sơ còn được kiểm tra qua TestClient.
- [Quy trình xác minh](../docs/runbooks/local-release.md) trên PostgreSQL 17 và SQLite cho kết quả `618 passed in 99.21s (0:01:39)`, JUnit có 0 lỗi, 0 thất bại, 0 bỏ qua. Ruff trả `136 files already formatted` và `All checks passed!`. Mypy trả `Success: no issues found in 75 source files`. Đã tạo wheel và gói nguồn, cấu hình Compose hợp lệ.
- Phân bổ một lần theo tệp JUnit để tránh đếm trùng. Nhóm 1 có 169 (data, feasibility, source_alert), nhóm 2 có 60 (features, graph, tracing, alert_bridge), nhóm 3 có 83 (cases còn lại, evidence, API trừ auth_review và e2e_endpoints), nhóm 4 có 76 (agent, auth_review, e2e_endpoints), nhóm 5 có 230 (contracts, evaluation, monitoring, release, research, streaming, training, package). Đây là số test, không phải độ bao phủ dòng mã.
- Mốc gốc trả `1 failed, 578 passed in 177.24s (0:02:57)` tại kiểm tra replay. Lỗi không xảy ra ở lần xác minh cuối. Chưa xác định nguyên nhân chập chờn. Không tăng ngưỡng chờ. Một lần chạy khác dùng địa chỉ PostgreSQL thử nghiệm cũ đã bị dừng và thay bằng lần chạy đủ 618 test trên cơ sở dữ liệu mới.
- Người triển khai và người phản biện tách biệt. Các vòng rà soát đã phát hiện lỗi sai giao dịch ghim, gửi lại mở lại quyết định, mã tiền tệ chữ thường và biên bản lồng nhau. Đã sửa, thêm hồi quy và được phản biện lại. Xem [nhật ký](../.orchestration/evidence/2026-12-27/decision.tsv). Việc chấp nhận thay đổi mã không cấp phép vận hành.

## Đo tác động với người dùng (đề xuất, chưa thực hiện)

1. **Xác nhận nhu cầu.** Quan sát 5 chuyên viên, 2 kiểm soát viên, 1 quản lý trên 30 hồ sơ. Tách thời gian chờ dữ liệu khỏi thời gian tìm, đọc, viết, sửa và duyệt. Nếu nguyên nhân chính là thiếu quyền truy cập, xử lý quyền và nguồn trước.
2. **Thử có đối chứng.** A là quy trình hiện tại. B là truy vấn SQL tối ưu kèm mẫu tự điền. C là cùng dữ liệu, có truy vết và hồ sơ của hệ thống, tắt AI. Dùng 120 hồ sơ mới phân tầng, 2 người khác nhau xử lý B và C trên mỗi hồ sơ, tổng 240 lượt. Phân ngẫu nhiên, cân bằng kinh nghiệm và thứ tự. Hai người chấm độc lập không biết phương án, người thứ ba giải quyết bất đồng.
3. **Quyết định.** Đo `1 − phút trung bình C / phút trung bình B` gồm sửa, duyệt và quay về quy trình cũ khi có lỗi. Đo tỷ lệ hồ sơ thiếu ít nhất một chứng cứ trọng yếu. Dùng đồng thời hai ngưỡng NFR09. Tính lại cỡ mẫu theo cụm và mức bất đồng. 120 cặp chưa đủ để mặc định đạt về lỗi hiếm. Dừng ngay nếu lộ dữ liệu, nhầm khách hàng, bỏ tuyến bắt buộc hoặc quá hạn do công cụ.
4. **Ví dụ quy đổi (giả định).** Nếu B mất 20 phút và C mất 16 phút, 4.000 hồ sơ áp dụng mỗi tháng sẽ giải phóng khoảng 267 giờ công. Với giả định 180.000 đồng/giờ ở mục 9 của đánh giá gốc, giá trị năng lực là 48 triệu đồng/tháng. Trừ 45 triệu vận hành còn 3 triệu/tháng trước chi phí ban đầu 360 triệu. Hoàn vốn đơn giản sẽ mất 120 tháng nếu toàn bộ năng lực đổi được thành tiền. Chưa có bằng chứng đạt mức tiết kiệm này. Ngay cả khi đạt mục tiêu thời gian, cần đánh giá lại chi phí trước khi mở rộng.
