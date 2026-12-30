# Đánh giá xếp hạng sau cảnh báo, thăm dò

## Tái lập

Tại checkout đã đồng bộ theo uv.lock, dùng [gói công khai và lệnh tạo đặc trưng](2026-12-27-backend-acceptance.md#thử-nghiệm-mô-hình-riêng-biệt-measured). Trong đoạn tạo JSON, thay đường dẫn đầu ra bằng `artifacts/review-20261227/features.json` nếu chưa có. Runner kiểm tra SHA-256 gói và toàn bộ dòng JSON chuẩn hoá, bao gồm thứ tự và nhãn. Chạy từ gốc bằng PowerShell. Lệnh thực nghiệm ghi lại hai phụ lục, thời gian thay đổi giữa các máy.

```powershell
uv run --locked python -m pytest -q tests/research/test_ranking_eval.py
if ($LASTEXITCODE) { throw "tests failed" }
uv run --locked python -m research.ranking_eval
if ($LASTEXITCODE) { throw "replay failed" }
```

[Manifest](ranking-manifest.json) ghi hash tệp, ma trận, nhãn, cấu hình và danh sách ID theo đúng thứ tự trong mỗi tập. Hash byte của mã và JSON có thể đổi theo xuống dòng hoặc định dạng. [CSV](ranking-results.csv) có 210 hàng. Các lần chạy dùng K=100, thứ tự test ổn định trong mỗi nhóm đồng điểm và kỳ vọng nếu phá hòa đều ở biên. AP dùng điểm gốc sau hiệu chỉnh (nếu có), trước ưu tiên bắt buộc, trên nhãn đã biết. Recall tính trên dương đã biết. Precision là dương đã biết chia 100, giữ cả chưa rõ trong mẫu số. Cột demoted đếm ca rời top 100 của quy tắc hiện hành. Cột benign chỉ là âm tính theo bộ sinh. Không có xác nhận của người điều tra.

## AMLSim, measured

20.000 tài khoản cùng mạng fan-in, 118.250 giao dịch đến tick 149, nhãn cuối kỳ. Mỗi seed 42–61 chia phân tầng 60/15/10/15, test 3.000 gồm 143 dương. Tập validation để trống về sử dụng. Mô hình seed 11, Logistic cân bằng và LightGBM 200 cây theo [baseline](../src/fincrime/training/baselines.py), isotonic riêng trên calibration. Đặc trưng trên toàn mạng trước khi chia, có liên kết xuyên tập. Chỉ thăm dò hồi cứu. Không biết trọng yếu và nghĩa vụ báo cáo, nên cột bỏ sót trọng yếu trống, số bắt buộc giả định 0. Quy tắc hiện hành chuẩn hóa trên các ứng viên test, cùng quy ước phá hoà cho mọi phương pháp.

|Điểm|Dương/100|Âm/100|Recall|AP|
|---|---:|---:|---:|---:|
|Hiện hành|16,65|83,35|0,1164|0,1201|
|Đếm vào|30,80|69,20|0,2154|0,1751|
|Người gửi phân biệt|21,30|78,70|0,1490|0,1367|
|Người nhận phân biệt|12,15|87,85|0,0850|0,0906|
|Hợp đối tác hai chiều|17,65|82,35|0,1234|0,1292|
|Logistic F5|38,95|61,05|0,2724|0,2630|
|Logistic F7|93,45|6,55|0,6535|0,7067|
|LightGBM F5|66,00|34,00|0,4615|0,5090|
|LightGBM F7|84,20|15,80|0,5888|0,6671|
|LightGBM F11|82,95|17,05|0,5801|0,6479|

Đối chiếu 20/20 seed của ba LightGBM với [CSV gốc](2026-12-28-amlsim-context.csv) khớp số dương, AP 6 chữ số và kỳ vọng phá hòa 4 chữ số. Cùng mạng được lấy mẫu lại nên các lần chia phụ thuộc nhau.

## Mạng tách nhóm theo thời gian, measured

Ba mạng độc lập theo seed 101/202/303 có 4.000/1.500/2.000 đỉnh riêng, cửa sổ tick 0–29, 40–69, 80–109 lần lượt cho train, calibration và test. Giả định nhãn mỗi mạng sẵn sàng ngay sau khi đóng cửa sổ, trước cửa sổ tiếp. Test chỉ dùng nhãn để chấm, 223 nhãn cách nhau 9 vị trí bị đánh dấu chưa rõ, còn 141 dương đã biết. 25 cảnh báo bắt buộc chọn trước trong 100 ở mọi phương pháp. Bộ sinh rút nhãn trước, xác suất dương 8%, 35% dương là trọng yếu, bắt buộc độc lập 1,5%. Số nguồn tiềm năng Poisson trung bình 7 nếu dương, 2 nếu âm. Thiết kế cố ý có tín hiệu fan-in, cùng cơ chế ở ba mạng, chỉ một mạng kiểm tra. Đây là fixture phân hạng riêng, không phải sổ kế toán hay quần thể cảnh báo ngân hàng.

|Điểm|Dương/âm/chưa rõ|Recall|AP|Bỏ sót trọng yếu đã biết|Dương rời top so với hiện hành|
|---|---|---:|---:|---:|---:|
|Hiện hành|21/73/6|0,149|0,191|44|0|
|Người gửi phân biệt|68/26/6|0,482|0,782|29|8|
|Logistic F7|68/26/6|0,482|0,792|30|9|
|LightGBM F7|67/25/8|0,475|0,749|30|9|
|LightGBM F11|69/25/6|0,489|0,747|28|8|

Đọc, kiểm tra và tạo ma trận AMLSim mất 1.595 ms, sinh cả ba mạng kèm đặc trưng mất 937 ms. CSV đo fit gồm hiệu chỉnh, score theo lô gồm trích cột cho luật đếm, dựng đối tượng và tính top hiện hành cho luật hiện hành, dự đoán và hiệu chỉnh cho ML. Lô test mạng mới mất 0,030 ms để lấy cột người gửi đã tính và 13,104 ms chấm F11 sau fit 402,299 ms. Chi phí chung tạo đặc trưng tính riêng, không đo độ trễ phục vụ hay từng nhóm đặc trưng độc lập.

## Quyết định, inferred

Giữ quy tắc hiện hành trong sản phẩm. F11 đưa 6 ca trọng yếu đã biết ra khỏi top hiện hành và chỉ thêm một dương so với đếm người gửi trên mạng mới. Khả năng giảm công sức với mức an toàn tương đương còn INCONCLUSIVE. Chưa có bằng chứng lỗi mạng đòi hỏi GNN. Cần đối chứng theo thời gian, nhóm và người chấm độc lập trước khi đổi hàng đợi.
