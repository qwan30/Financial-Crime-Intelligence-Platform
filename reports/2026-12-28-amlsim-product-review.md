# Độ tin cậy của thử nghiệm AMLSim và hướng sản phẩm sau cảnh báo

Ngày 28/12/2026 · Đánh giá bổ sung cho [nghiệm thu 27/12](2026-12-27-backend-acceptance.md) và [tầm nhìn sản phẩm](../review-spec-16-12-2026.md). Phân tích hồi cứu trên mẫu đã xem trước, không có tập kiểm tra niêm phong mới.

**Khuyến nghị** — Giữ backend quản lý hồ sơ. Thử một bài toán hẹp cho chuyên viên điều tra nhận cảnh báo nhiều nguồn chuyển vào rồi chuyển tiếp. Cung cấp khoảng tiền có thể quy thuộc, căn cứ và dữ liệu cần bổ sung để thu hẹp khoảng đó. Đo giá trị gia tăng so với SQL tối ưu và so với đồ thị hiện tại. Chưa đủ bằng chứng bán sản phẩm phát hiện tài khoản lừa đảo hoặc cam kết giảm cảnh báo sai.

## 1. Con số 56% trả lời câu hỏi nào?

**Đã đo.** Từ 3.000 tài khoản kiểm tra có 143 nhãn dương, LightGBM đưa 56 nhãn dương vào 100 vị trí đầu. Precision@100 là 56/100, Recall@100 là 56/143 = 39,16%. Còn 87 nhãn dương ngoài danh sách. Với cách coi nhãn mô phỏng là chuẩn và top 100 là cảnh báo, 44/100 lựa chọn mang nhãn âm. Tỷ lệ báo động giả trên toàn bộ tài khoản âm (FPR) là 44/2.857 = 1,54%. Hai tỷ lệ 44% và 1,54% dùng mẫu số khác nhau. Không có giao dịch lừa đảo thật hay số tiền thiệt hại được xác nhận trong phép tính.

[Nguồn IBM AMLSim](https://github.com/IBM/AMLSim/tree/7338a4bcb1af9bcfea2201ad7daccfe2a4d569ca) tạo dữ liệu tổng hợp. Đã tải đối chiếu [gói 20K_fanin200.tgz](https://raw.githubusercontent.com/IBM/AMLSim/7338a4bcb1af9bcfea2201ad7daccfe2a4d569ca/sample/20K_fanin200.tgz) với gói cục bộ ở `data/raw/amlsim/sample/` và [manifest](../data/manifests/amlsim-20k-fanin200.json). Cả hai khớp SHA-256 `e2479ab7a1ecfcd369a7738c855364825561bf9d888d2ad53174e0ed10fd1f1b`. Phiên bản này có 200 mẫu fan-in, 20.000 tài khoản, 954 tài khoản mang nhãn dương và 118.250 giao dịch. Mỗi giao dịch có nguồn, đích, giá trị và mốc thời gian mô phỏng. Có 254 dòng lặp xét theo bốn trường. Giữ nguyên vì chưa có mã bút toán để phân biệt trùng thật với hai giao dịch giống nhau.

**Nhãn.** Đối chiếu ID và nhãn của cả 20.000 dòng với `nodes.csv`. Trường `isFraud` thuộc tài khoản. Có 478/954 tài khoản dương và toàn bộ 19.046 tài khoản âm ghi `fraudStep = -1`. Không dùng -1 làm bằng chứng vô can hay thời điểm nhãn trở nên khả dụng. Trong 56 kết quả đúng theo nhãn mô phỏng, 25 có giá trị -1. Mẫu không xác nhận được cạnh nào mang tiền của một nạn nhân cụ thể.

## 2. Kết quả có ổn định không?

[Quy trình huấn luyện](../research/train_baseline.py) dùng số giao dịch vào, số giao dịch ra, tổng tiền vào, tổng tiền ra và tỷ lệ chuyển tiếp. Tập huấn luyện, xác thực, hiệu chỉnh và kiểm tra có lần lượt 12.000, 3.000, 2.000 và 3.000 tài khoản. Tập xác thực được tách ra nhưng không được dùng để chọn mô hình trong vòng này. Cả năm seed mô hình cũ dùng chung một lần chia tài khoản. Điểm ở hàng đợi AMLSim hiện đến từ [quy tắc riêng](../src/fincrime/cases/alert_bridge.py). Cảnh báo nguồn bỏ qua chấm điểm.

**Độ nhạy theo phần dữ liệu được thấy.** Giữ seed chia 42, seed mô hình 11. Ở từng mốc, tính lại năm đặc trưng bằng tất cả giao dịch đến hết mốc đó và huấn luyện lại trên cùng danh sách tài khoản với nhãn cuối kỳ. Hàng cuối dùng trực tiếp tệp đặc trưng tham chiếu. Các ô là số nhãn dương trong 100 vị trí đầu.

| Mốc mô phỏng | Đếm giao dịch vào | Logistic | LightGBM | Chênh lệch LightGBM với Logistic |
|---:|---:|---:|---:|---:|
| 25 | 11 | 10 | 12 | +2 |
| 50 | 16 | 21 | 22 | +1 |
| 75 | 23 | 33 | 33 | 0 |
| 100 | 28 | 37 | 41 | +4 |
| 125 | 34 | 33 | 51 | +18 |
| 149 | 33 | 35 | 56 | +21 |

Tại mốc 100 có 33/143 nhãn dương trong tập kiểm tra ghi mốc lớn hơn 100 và 79/143 ghi -1. Phép thử cho thấy độ nhạy khi giảm lịch sử quan sát. Vì vẫn dùng nhãn cuối kỳ để huấn luyện, kết quả chưa đo được hiệu quả dự báo tại thời điểm giao dịch. Mốc 100 dùng toàn bộ 89.333 dòng đủ điều kiện, khác lệnh tạo hồ sơ mặc định giới hạn 15.000 dòng.

**Độ nhạy theo cách chia.** Khi giữ seed mô hình 11 và thay seed chia từ 42 đến 61 tại mốc 149, LightGBM đạt 56–75, trung vị 66. Logistic đạt 30–48, trung vị 38. Đếm giao dịch vào đạt 24–37, trung vị 31. LightGBM vượt Logistic trong cả 20 lần trên mẫu cuối kỳ. Các lần chia dùng lại cùng mạng, không tạo thành khoảng tin cậy hoặc 20 ngân hàng độc lập. Với seed 42, 2.983/3.000 tài khoản kiểm tra giao dịch trực tiếp với ít nhất một tài khoản huấn luyện. Quan hệ này cho thấy phụ thuộc mạng nhưng tự nó không chứng minh lộ nhãn.

**Đồng điểm.** Ở lần gốc, sau hiệu chỉnh isotonic, 81 tài khoản nằm trên ngưỡng, gồm 54 nhãn dương. Còn 19 vị trí cho 93 tài khoản cùng điểm, trong đó 15 dương. [Bộ chấm](../src/fincrime/evaluation/detection.py) giữ thứ tự đầu vào khi đồng điểm. Cực trị có thể là 54–69 tùy thứ tự, kỳ vọng 57,06 nếu phá hòa ngẫu nhiên đồng đều. Đây là biên toán học, không phải khoảng tin cậy. Lần tới cần chốt quy tắc phá hòa không dùng nhãn trước khi đánh giá.

[Tải bảng 6 mốc và 20 lần chia](2026-12-28-amlsim-sensitivity.csv). Hai nhóm có chung dòng tham chiếu. Để tái lập, dùng [quy trình tạo đặc trưng từ gói fan-in](2026-12-27-backend-acceptance.md#thử-nghiệm-mô-hình-riêng-biệt-measured). Với mỗi mốc lọc `time <= tick`, cộng theo thứ tự CSV, giữ cả tài khoản chưa hoạt động. Tỷ lệ là min(tiền ra / tiền vào, 1), bằng 0 nếu tiền vào bằng 0. Ở mốc 149, sai lệch tuyệt đối lớn nhất so với năm đặc trưng lưu sẵn là 3,50 × 10⁻¹⁰ sau làm tròn lên. Gọi `create_deterministic_splits` theo seed trong bảng, [huấn luyện](../src/fincrime/training/baselines.py), hiệu chỉnh bằng tập calibration và xếp giảm dần ổn định trong test. Không dùng ID, nhãn hay fraudStep làm đặc trưng.

## 3. Dữ liệu có đủ để quy thuộc dòng tiền?

**Đã đo.** Dùng số nguyên theo 1/100 đơn vị tiền mô phỏng, khởi tạo bằng `init_balance`, cộng tiền nhận và trừ tiền gửi theo từng tài khoản. Chỉ xét sau khi gộp hết giao dịch của cùng mốc. Tổng thay đổi toàn mạng mỗi mốc bằng 0. Mọi số dư đầu kỳ đều dương. Có **13.857/20.000** tài khoản từng âm cuối ít nhất một mốc, trong đó **8.480** còn âm khi kết thúc.

Đây là kết quả tái dựng từ tệp, không xác định được có thấu chi, thiếu bút toán hay quy ước đặc thù của trình mô phỏng. Với giả định sổ khép kín và không cấp tín dụng, dữ liệu không thỏa điều kiện cân đối ở cấp tài khoản. Không dùng mẫu làm chuẩn đo số tiền có nguồn gốc bất hợp pháp. Cũng không suy ra tài khoản âm là gian lận.

**Minh họa cho tính năng đề xuất.** Với một tài khoản trung gian, một khoản vào cần xem xét S và một khoản ra O, gọi B là số dư khả dụng từ các nguồn khác trước lúc chuyển. Khoản S phải được ghi có và khả dụng trước O. Nếu chỉ biết hai khoản cùng mốc, cần thêm thứ tự hạch toán để xác nhận điều kiện này. Chỉ khi biết chính xác B, đã hạch toán đủ, cùng tiền tệ, không cấp tín dụng, không có bút toán khác xen giữa và O ≤ B + S, phần có thể đến từ S nằm trong khoảng từ max(0, O − B) đến min(S, O). Phần này chưa chứng minh ý định hay tính bất hợp pháp.

| S = 10 triệu, O = 50 triệu | Kết luận được phép |
|---|---|
| B = 90 triệu | Khoảng 0–10 triệu. Phân bổ theo tỷ lệ cho 5 triệu là một giả định |
| B = 40 triệu | Phải dùng đủ 10 triệu dưới các giả định trên |
| B = 30 triệu | Thiếu 10 triệu để cân sổ. Dừng tính và yêu cầu đối soát |
| B chưa biết | Nêu cận thô 0–10 triệu và yêu cầu số dư, lịch sử bút toán, hạn mức tín dụng |

Không cộng các cận trên riêng lẻ qua nhiều nhánh. Nếu cùng 10 triệu có thể đi theo hai nhánh, tổng quy thuộc đồng thời vẫn tối đa 10 triệu trong mô hình bảo toàn tiền. Với [ca mẫu](../configs/pilot-alert.json), hai nguồn 7 và 3 triệu là hai khoản riêng. Nếu chỉ xét khoản 7 triệu, phải đưa 3 triệu còn lại vào nguồn khác khi đủ điều kiện. Ví dụ này là đề xuất kiểm thử, chưa phải tính năng đã cài đặt.

## 4. Vị trí sản phẩm so với MoMo

- **Video do chủ dự án cung cấp.** 00:45–00:57 hiển thị cảnh báo người nhận có rủi ro cao. 01:15 màn hình giải thích người dùng báo cáo kết hợp AI. 01:27 ghi chưa ghi nhận rủi ro. Khoảng 01:52 hiện thông báo giao dịch có dấu hiệu rủi ro và hướng dẫn liên hệ hỗ trợ để mở khóa. Video minh họa giao diện, không xác minh danh tính, hành vi của người nhận hoặc tỷ lệ chặn đúng. Không lưu ảnh nhận diện trong báo cáo.
- **Tài liệu MoMo của chủ dự án.** Mục Fraud trong `MoMo-research.md` và AI-04 trong `docs/research/ai-opportunities.md` đề xuất đo tổn thất đã xác nhận và mức cản trở giao dịch hợp lệ. Các tệp đó không cung cấp lịch sử giao dịch, nhãn tổn thất hay quyền truy cập vào MoMo.
- **Năng lực đã công bố.** [MoMo](https://www.momo.vn/tin-tuc/thong-bao/momo-va-bo-cong-an-dong-hop-tac-day-lui-lua-dao-8893) mô tả chấm điểm tức thời và phân tích quan hệ tài khoản, thiết bị, IP. [Quantexa](https://www.quantexa.com/solutions/intelligence-led-investigations/) đã giới thiệu điều tra mạng lưới và hỗ trợ giải thích. Đã có nghiên cứu về [phân bổ trên mạng theo thời gian](https://doi.org/10.1007/s41109-021-00374-7) và [ưu tiên cảnh báo AML bằng đồ thị](https://arxiv.org/abs/2112.07508). Không thể khẳng định các đơn vị thiếu một chức năng chỉ vì họ không công khai nội bộ.

**Suy luận sản phẩm.** Người chuyển tiền cần biết có nên dừng. Chuyên viên xử lý cảnh báo cần biết giao dịch nào thực sự đã hạch toán, khoản tiền nào có thể liên quan, còn thiếu gì, và ai đã duyệt. Khi hệ thống ngăn một lệnh trước hạch toán, giữ nó như một sự kiện rủi ro. Chỉ đưa vào đường tiền đã chuyển khi có bằng chứng hạch toán. Tài khoản chưa bị báo cáo vẫn là trường hợp cần đánh giá theo ngữ cảnh. Một cảnh báo về lừa đảo và một kết luận AML có đối tượng, tiêu chuẩn chứng cứ và thời hạn khác nhau.

## 5. Ba phép thử để quyết định có tiếp tục đầu tư

| Ưu tiên | Việc cần xây và đối chứng | Điều kiện tiếp tục đề xuất |
|---|---|---|
| 1 · Nhãn chuẩn | Tách nhãn tài khoản, giao dịch, cạnh liên quan tới hồ sơ và kết quả điều tra. Ghi nguồn, lúc phát sinh, lúc biết, người duyệt và trạng thái chưa biết. Lấy mẫu cả nhóm ít được kiểm tra | 100% kết luận trong bộ chuẩn có căn cứ và mốc khả dụng. Không mặc định hồ sơ đã đóng, giao dịch bị chặn hay chưa bị báo cáo là âm hoặc dương. Hai người chấm độc lập, bất đồng có người phân xử |
| 2 · Quy thuộc tiền | Tạo sổ tổng hợp cân đối có nguồn tiền ẩn để kiểm thử. Ghép cặp cùng đồ thị, thay số dư, hạch toán, hoàn tiền hoặc thời điểm khả dụng. So với SQL tối ưu, truy vết hiện tại và các giả định FIFO, LIFO, tỷ lệ | Trên ca biết đáp án, 100% khoảng chứa giá trị chuẩn, không đếm trùng hoặc vượt nguồn. Đo thêm độ rộng khoảng và tỷ lệ trả lời để loại cách luôn trả khoảng rộng. Với sổ không cân, phải báo thiếu căn cứ |
| 3 · Giảm cảnh báo sai | Phân biệt tài khoản thu hộ hợp pháp với mạng nhận rồi chuyển tiếp. Giữ cảnh báo bắt buộc. So trên cùng số hồ sơ và cùng mức bao phủ ca trọng yếu, kiểm tra cả nhóm bị hạ hạng | Đo số hồ sơ lành tính đã xác nhận trên 100 lượt, tỷ lệ chưa rõ, phút mỗi hồ sơ và bỏ sót. Theo mục 9 của tầm nhìn, mục tiêu tiết kiệm ≥20% thời gian so với SQL tối ưu, cận dưới 95% >0 và cận trên một phía 95% của chênh lệch bỏ sót <2 điểm phần trăm |

**Quyết định dừng.** Nếu SQL có mẫu tự điền xử lý ca phức tạp tốt tương đương, giữ giải pháp đơn giản. Nếu đồ thị đã đủ, không đầu tư thêm mô hình. Chỉ mở rộng khi phân tích khoảng tiền hoặc gợi ý chứng cứ tiếp theo tạo lợi ích đo được. Chưa có dữ liệu người dùng thật để kết luận đạt các ngưỡng trên.
