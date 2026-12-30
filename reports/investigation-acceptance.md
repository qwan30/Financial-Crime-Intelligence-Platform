# Nghiệm thu MVP điều tra sau cảnh báo · 28/12/2026

**Quyết định kỹ thuật** — Cho phép chạy thử nội bộ trên kho mô phỏng riêng, một hồ sơ demo. Giữ nguyên cách xếp hạng. Chưa cho phép dùng dữ liệu ngân hàng, triển khai thực tế, tự đóng hồ sơ, chặn giao dịch hay nộp SAR.

[Chạy lại CLI và API](../docs/runbooks/investigation.md) · [Kết quả xếp hạng](ranking-evaluation.md) · [Biên nhận](../.orchestration/evidence/2026-12-28/verification.json) · [Nhật ký quyết định](../.orchestration/evidence/2026-12-28/decision.tsv)

## Luồng đã chạy · measured

CLI nhận cảnh báo có 4 giao dịch, 3 khả dụng lúc 10 giờ 05 ngày 01/05/2026, UTC+7. Dòng t4 khả dụng lúc 10 giờ 06 nên bị loại. Tìm `hub` lấy ứng viên `entity-hub` từ registry, giữ lý do và cho phép bác liên kết. Tra cứu chỉ đọc. Sổ độc lập cung cấp thêm t5 từ C sang E, lệnh bị chặn t6 và lệnh chờ t7. Chỉ chọn được cạnh đã hạch toán. T5 cung cấp ngữ cảnh cho bước sau.

T1 và t2 đưa 7 và 3 triệu VND vào hub. T3 chuyển 50 triệu VND sang C. Với cùng đơn vị, các khoản vào trước khoản ra, đủ sổ trong cửa sổ, không tín dụng và không có bút toán xen giữa, khoảng cho t3 là `[max(0,O−B), min(S,O)]`. Khi chưa có B, cận thô có điều kiện là **[0, 10] triệu VND**. Chọn chứng cứ B = 45 triệu tạo ảnh chụp mới, cận thành **[5, 10] triệu VND**. Độ rộng giảm 5 triệu. Không suy ra nguồn bất hợp pháp hay gán cận này cho t5. Cần đối chiếu tham chiếu thanh toán để phân biệt các phân bổ còn phù hợp.

[HTTP thật](../tests/api/test_pilot_http.py) đã khởi động lại Uvicorn trên cả SQLite và PostgreSQL 17.12. Nhập lại trả phiếu gốc, ghim t1 vẫn là 7 triệu VND, còn 2 sự kiện sau retry, duyệt `ACCEPTED`, AI `AI_UNAVAILABLE`. Người duyệt xác nhận đề xuất ESCALATE trên ảnh chụp. SAR vẫn là bản nháp. Ca AMLSim cũ khớp 5/5 ID và thứ tự CLI, ghim, phản hồi và đọc SAR thành công.

[SAR mẫu xuất từ API](../.orchestration/evidence/2026-12-28/synthetic-draft.md) dùng luồng riêng không ghim, chọn t5 và bổ sung số dư. Đã chạy lại yêu cầu HTTP bằng Windows PowerShell 5.1 với If-Match trong dấu ngoặc kép. Kiểm tra retry sau ghim bằng hash cũ trả 409 trên SQLite. Kiểm thử đồng thời và gửi lại ngay sau khi lưu đã chạy trên cả hai hệ.

## Ma trận FR/NFR/AC · measured

Mã kế thừa [ma trận gốc](2026-12-27-backend-acceptance.md). Kết quả áp dụng cho checkout đang sửa trên `b633a6154619c550b73383bc9b449f58823f72a1`. Không có số liệu khách hàng hoặc kiểm chứng với ngân hàng.

| Trục | Phép thử nghiệm thu | Kết quả và quyết định |
|---|---|---|
| FR01–03, NFR01 | Kiểm hash, thứ tự nhập, lặp, sai phiên bản và trễ nguồn | Đạt trên [ca nguồn](../tests/cases/test_source_alert.py). Hồ sơ mới cần phiên bản nguồn kế tiếp. Chỉ phiếu demo v1 khớp nguồn khám phá |
| FR04, FR08 | Sổ cân, hoàn/đảo tham chiếu gốc, nhãn ngoài đầu vào, xung đột, thời hạn và tổ chức | Đạt trên [8 ca](../research/ledger_truth.py) và [kiểm thử](../tests/cases/test_ledger.py). Thu hộ và chuyển tiếp có cùng quan sát, đáp án ẩn 5 và 10 triệu. Không xác định được đáp án duy nhất. Độ đúng theo cạnh trên dữ liệu ngân hàng chưa đo |
| FR05–07, FR09–10 | Giới hạn 3 chặng và 40 cạnh, khám phá rồi chọn, phản biện, kiểm tra sai lệch | Đạt trên [API](../tests/api/test_investigation.py). Chứng cứ thay đổi tạo hash khác. Các cạnh t4, t6, t7 bị từ chối. Sửa t5 kể cả dữ liệu chuẩn hóa khiến SAR và workbench trả 422 |
| FR11, FR13–14, NFR02 | Hai người, đề xuất đúng phiên bản, cạnh tranh, retry, restart và AI tắt | Đạt. Tự duyệt 403, thiếu If-Match 428, xung đột 409. Hai ghi khác nhau cùng hash cho một 200 và một 409. Ảnh chụp mới bắt đầu chưa duyệt. Quyết định cũ ở lịch sử |
| NFR04 | Quyền phía máy chủ trước khi tìm, đếm, mở, sửa và xuất | Đạt trong pilot. Token ngoài danh sách và case ngoài phạm vi trả 403. Kho từ chối nhập tổ chức thứ hai. Chưa có IAM đa tổ chức. Chạy riêng, bật quyền từ đầu. Optional chỉ dành cho demo cũ |
| NFR05 | Tiền nguyên, từ chối điều kiện sai, ràng buộc chung nhiều nhánh | Đạt cho [một hub](../tests/cases/test_attribution.py). Với B lần lượt 90, 45, 40, 30 triệu, kết quả [0,10], [5,10], [10,10] và thiếu 10 triệu. Từ chối vòng, cùng thời điểm thiếu thứ tự, hoàn, đảo và đơn vị khác. Nhập giới hạn tổng khả dụng ở 2^53−1 VND do đồ thị dùng float |
| FR16, NFR08 | So cùng tập và K, kiểm soát thời gian, ca hạ hạng, bắt buộc và chưa biết | Đạt phép thử thăm dò. [210 dòng](ranking-results.csv) và [hash tập theo thứ tự](ranking-manifest.json). Giữ luật hiện hành, chưa nghiên cứu GNN |
| FR17–18, NFR07 | Replay, parity, budget, PSI, JUnit, định dạng, kiểu, build, Compose | Đạt cục bộ. 671 test, 0 lỗi, 0 bỏ qua. F7 seed 11 split 42 cho PSI điểm thô 0,01025 dưới 0,1. Manifest nghiên cứu xác minh thành công. Chưa phát hành sản phẩm hoặc chạy CI từ xa |
| NFR03 | Đếm SELECT ở cùng bài SQLite 500 dòng, 5 hồ sơ | Hàng đợi cũ 5 → 6, SAR AMLSim 7 → 7. Ca nguồn cũ 5 → 6 và 7 → 8 do kiểm tra kho được bảo vệ. Pilot sau bổ sung chứng cứ dùng 5 cho hàng đợi một hồ sơ, 7 cho SAR, 4 cho khám phá. Không suy ra p95 |
| FR12, FR15, NFR06, NFR09 | Giao việc, ký xuất, AI thật, khôi phục toàn bộ và hiệu quả lao động | INCONCLUSIVE ngoài phạm vi. Chưa có đối tác, người chấm hay phục hồi hệ thống ngân hàng |

[Oracle vét cạn](../research/attribution_eval.py) liệt kê phân bổ nguyên trên hai đầu ra nhỏ. 1.350 cấu hình, 940 cân sổ, 410 thiếu tiền bị từ chối (30,37%). Bao phủ 6.756/6.756 phân bổ hợp lệ, 0 sai khác cả tập nghiệm và cực trị. Độ rộng trung bình 2,2553 VND trên sổ cân. Cỡ tiền thử 1–6 VND đầu vào, 0–8 VND số dư, mỗi đầu ra 1–5 VND. [Đối chiếu 8 ca](../tests/cases/test_attribution.py) giữ cả hai đáp án ẩn, từ chối khi thiếu dòng hoặc không xác định thứ tự.

## Xếp hạng và quyết định tiếp theo

**Measured** — Trên 20 lần chia cùng mạng AMLSim, LightGBM F5/F7/F11 lần lượt 66,00/84,20/82,95 dương trên 100, Logistic F7 đạt 93,45. Các lần chia phụ thuộc nhau, dùng nhãn cuối kỳ. Mạng mới tách nhóm và thời gian giữ 25/25 ca bắt buộc. Trong 100 vị trí, hiện hành có 21 dương, 73 âm, 6 chưa biết. Đếm người gửi có 68/26/6, F11 có 69/25/6. Số ca trọng yếu bỏ sót tương ứng 44, 29 và 28. F11 đưa 6 ca trọng yếu từng có trong top hiện hành ra ngoài. Nhãn âm do bộ sinh tạo. Không có xác nhận của điều tra viên.

**Inferred** — Tiếp tục thử chức năng điều tra. Dừng nâng hạng mô hình và chưa đầu tư GNN. Một mạng thử với tín hiệu fan-in được thiết kế trước chưa xác nhận mức giảm cảnh báo sai an toàn. Đối chứng tương lai gồm A quy trình hiện tại, B SQL tối ưu kèm mẫu và C thêm truy vết cùng khoảng tiền vào B. Đề xuất 120 cặp, 240 lượt chấm mù rồi tính lại cỡ mẫu. Chỉ xét mở rộng nếu giảm trung bình ≥20% phút lao động so với B với cận dưới 95% >0 và cận trên một phía 95% của chênh lệch bỏ sót <2 điểm phần trăm. Chưa đo các chỉ tiêu này.
