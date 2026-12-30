# FCIP · Bàn giao triển khai điều tra sau cảnh báo

## Bổ sung sau phiên nghiệm thu 28/12/2026

- Phiên trước đã hoàn tất MVP backend bằng CLI, FastAPI, Uvicorn, SQLite và PostgreSQL. Kết quả này chưa bao gồm kiểm thử trực tiếp bằng trình duyệt.
- Cần tạo conversation mới để kiểm thử real-surface bằng trình duyệt. Phạm vi tối thiểu là mở Case API trên loopback, kiểm tra `/healthz`, `/docs`, queue, workbench, discovery, investigation, SAR và các trạng thái 401/403/409/422 trên trình duyệt thật.
- Dùng `tests/api/test_pilot_http.py`, `docs/runbooks/investigation.md`, `reports/investigation-acceptance.md` và `artifacts/pilot-acceptance/pytest.xml` làm baseline. Không coi TestClient hoặc Uvicorn HTTP probe là bằng chứng browser.
- Dùng dữ liệu mô phỏng, cơ sở dữ liệu SQLite mới và AI tắt. Không đọc `.env`, không dùng dữ liệu khách hàng, không sửa `D:/projects/momo-wallet`, không push/deploy/PR. Giữ mọi thay đổi hiện hành.
- Bằng chứng browser cần ghi URL, thao tác, trạng thái HTTP hoặc nội dung hiển thị, ảnh chụp nếu có, thời điểm và giới hạn. Nếu trình duyệt không thể khởi động hoặc route không hiển thị, ghi `INCONCLUSIVE`.

28/12/2026 · [Lệnh thực thi cho phiên mới](prompt.md) · [Nghiệm thu backend](reports/2026-12-27-backend-acceptance.md) · [Kiểm toán dữ liệu](reports/2026-12-28-amlsim-product-review.md) · [Tầm nhìn và thiết kế thí điểm, mục 8–9](review-spec-16-12-2026.md)

## Kết quả người dùng cần

Chuyên viên AML nhận cảnh báo một tài khoản nhận tiền từ nhiều nguồn rồi chuyển tiếp. Họ cần tìm chủ thể thật, xem những gì đã biết tại thời điểm chốt, phân biệt tiền đã hạch toán với lệnh bị chặn, khoanh khoảng tiền có thể liên quan, xác định chứng cứ tiếp theo và bảo vệ kết luận trước kiểm soát viên. Kiểm soát viên phải truy được từng kết luận về nguồn, giả định, thời điểm và phiên bản.

Ưu tiên một quy trình chạy được từ đầu đến cuối. Ba vấn đề liên quan trực tiếp với nhau. Nhãn kiểm chứng độc lập cho biết có đang đo đúng hay không. Giới hạn phân bổ dòng tiền ngăn quy kết quá mức. Đánh giá cảnh báo sai kiểm tra xem có bớt công sức với cùng mức an toàn hay không. Chưa có số liệu người dùng thật để kết luận lợi thế cạnh tranh.

### Phạm vi và điểm xuất phát

- Checkout gốc `D:/projects/financial-crime-intelligence-platform`, nhánh lúc bàn giao `codex/fcip-backend-cleanup`, HEAD `b633a6154619c550b73383bc9b449f58823f72a1`. Có thay đổi chưa commit và tệp mới chưa được Git theo dõi, kể cả phần nhập nguồn, hàng đợi SQL, kiểm thử và báo cáo. Làm việc trên cây hiện tại. Tạo worktree chỉ từ HEAD sẽ thiếu chúng. Không phục hồi từ các bản tạm của vòng trước.
- [PR #60](https://github.com/qwan30/Financial-Crime-Intelligence-Platform/pull/60) giữ backend CLI/FastAPI và bỏ giao diện web, proxy cũng như một số mô hình thử nghiệm. Giữ quyết định này. Mục tiêu lần tới là chức năng công khai có thể tích hợp qua API. Chưa có yêu cầu mở lại frontend, sao chép hình ảnh, mã hay thương hiệu nhà cung cấp.
- [Kiến trúc](docs/architecture/README.md), [hướng dẫn chạy](README.md), [kiểm tra phát hành](docs/runbooks/local-release.md) và [nhật ký cũ](.orchestration/evidence/2026-12-27/decision.tsv). Bản trước có 618 test đạt, 0 bỏ qua với SQLite và PostgreSQL 17, đã thử Uvicorn khởi động lại với AI tắt. Hàng đợi 5 hồ sơ từ 219 còn 5 SELECT, đọc SAR từ 6 lên 7. Đây là mốc lịch sử. Cần đo lại sau tích hợp.
- [Ca mẫu](configs/pilot-alert.json) qua [import-source-alert](src/fincrime/cases/source_alert.py) nhận 4 dòng VND mô phỏng, 3 khả dụng, 1 đến muộn. Nhập lặp giữ phiếu gốc. Phiên bản kế tiếp liên kết bản trước. Hiện chỉ giữ cạnh được chọn, chứng cứ và mã băm. Cần một nguồn độc lập có quyền truy cập để khám phá thêm. Không suy ra toàn bộ sổ từ dữ liệu ghim.
- Luồng AMLSim [tạo hồ sơ](src/fincrime/cases/alert_bridge.py) xếp hạng theo quy tắc 40% quy mô tiền, 40% số giao dịch, 20% cân bằng. Nhập cảnh báo nguồn bỏ qua chấm lại. [Hàng đợi](src/fincrime/storage/queue.py) tìm mã hồ sơ và tài khoản gốc. [Canvas](src/fincrime/cases/canvas.py) giới hạn mở rộng trong cạnh của phiên bản. [Case API](apps/case_api/main.py) có workbench, ghim, phản hồi, giả thuyết và [SAR bản nháp](apps/case_api/sar.py). Required mode hỗ trợ tách người lập và người duyệt. Chưa có cách ly tổ chức và hồ sơ đầy đủ.
- Minh chứng MoMo do người dùng cung cấp nằm ở `D:/projects/momo-wallet/MoMo-research.md`, `docs/research/ai-opportunities.md` trong dự án đó và video TikTok đính kèm phiên gốc. Các mốc 00:45–00:57, 01:15, 01:27 và 01:52 lần lượt cho thấy cảnh báo người nhận, giải thích nguồn đánh giá, chưa ghi nhận rủi ro và thông báo chặn giao dịch. [MoMo công bố](https://www.momo.vn/tin-tuc/thong-bao/momo-va-bo-cong-an-dong-hop-tac-day-lui-lua-dao-8893) có chấm điểm tức thời và phân tích tài khoản, thiết bị, IP. Video không cho biết nhãn thật, backend nội bộ hay mức tổn thất tránh được. Không dùng tên, tài khoản hoặc hình ảnh trong video làm dữ liệu huấn luyện.

## Học gì từ Quantexa Investigations?

Đã đọc các trang chính thức liên kết dưới đây. Cột đầu là năng lực do hãng công bố. Hai cột sau là đối chiếu với FCIP và quyết định thiết kế cho MVP. Không có quyền truy cập hệ thống nội bộ của Quantexa để xác minh kiến trúc triển khai hoặc so hiệu năng trực tiếp.

| Năng lực công khai | FCIP đang có | Phần nên áp dụng |
|---|---|---|
| [Investigations và Explorer](https://www.quantexa.com/solutions/intelligence-led-investigations/) tìm kiếm đa nguồn, khám phá, quản lý hồ sơ và tạo báo cáo | Tìm trên hàng đợi và mở rộng cạnh trong hồ sơ | Tìm chủ thể ngoài hàng đợi trong dữ liệu được cấp quyền. Tách vùng khám phá khỏi ảnh chụp hồ sơ. Chọn chứng cứ để tạo phiên bản mới |
| [Entity Resolution](https://www.quantexa.com/platform/entity-resolution-software/) đối sánh nhiều nguồn, xử lý nối thừa hoặc thiếu | Mã tài khoản và nhãn mô phỏng | Mô hình hóa người, tổ chức, tài khoản và quan hệ có thời hạn. Hiển thị lý do nối, mâu thuẫn, nguồn và quyền bác bỏ. Dùng chung số điện thoại hoặc thiết bị chỉ là tín hiệu |
| [Knowledge Graph](https://www.quantexa.com/platform/graph-analytics/) xây mạng theo lô hoặc theo yêu cầu, phân tích và truy vết | Đồ thị giao dịch có giới hạn số cạnh, thời gian và số chặng | Phân biệt quan hệ sở hữu, dùng chung thiết bị và bút toán chuyển tiền. Chỉ cạnh tiền được hạch toán mới được tính vào bảo toàn dòng tiền |
| [Contextual Monitoring](https://www.quantexa.com/assets/x/670c53045c/solution-brief-contextual-monitoring_fincrime-final.pdf) bổ sung ngữ cảnh cho luồng giám sát đang có | Nhập được cảnh báo định danh theo nguồn | Giữ cảnh báo gốc, hiển thị lý do ưu tiên và phản chứng, thử phân biệt thu hộ hợp pháp với gom tiền bất thường |
| [Quantexa AI](https://www.quantexa.com/platform/ai-innovation/) kết hợp luật, thống kê, Graph ML, AI tạo sinh và chuyên gia | Điểm luật, nghiên cứu mô hình bảng, AI tùy chọn | Đo riêng giá trị dữ liệu, đặc trưng và mô hình. Tránh quy lợi ích của dữ liệu bổ sung cho thuật toán |
| [Q Assist](https://www.quantexa.com/platform/q-assist/) trả lời theo quyền, chỉ dữ liệu đã dùng, tạo báo cáo theo mẫu | Giả thuyết và SAR có trích dẫn | Tạo bản giải thích xác định trước, dẫn từng nhận định về chứng cứ. Không gửi dữ liệu ngoài, không để AI đặt số tiền, điều chỉnh quyền, tự duyệt hoặc tự nộp báo cáo |

Hãng nêu giảm 80% thời gian điều tra và 75% cảnh báo sai trong tài liệu giải pháp. Không có đủ mô tả mẫu, đối chứng và mức bỏ sót trong tài liệu này để dùng làm mục tiêu của FCIP. Chưa có căn cứ tuyên bố Quantexa thiếu một tính năng vì hãng không công khai. Giả thuyết khác biệt cần chứng minh là chuyên viên ra quyết định nhanh hơn khi biết cận tiền, điều kiện áp dụng và dữ liệu nào có khả năng thay đổi kết luận.

## ML truyền thống có hợp lý không?

Có, ở khâu xếp hạng trên dữ liệu dạng bảng. Quy mô hệ thống còn phụ thuộc truy vấn, cập nhật đặc trưng, phân quyền và chi phí dựng đồ thị. Chưa đo tải lớn hoặc chứng minh mô hình tối ưu. Truy vết theo thời gian dùng thuật toán đồ thị. Quy thuộc tiền cần ràng buộc bảo toàn và phép tính chính xác. GNN là ứng viên học quan hệ phức tạp. LLM chỉ hỗ trợ diễn đạt có dẫn nguồn.

[Altman và cộng sự, NeurIPS 2023, bảng 2 trang 9](https://arxiv.org/pdf/2306.16424#page=9) cho thấy trên HI-Small, F1 lớp thiểu số của đặc trưng đồ thị + LightGBM là 62,86% và GNN PNA là 56,77%. Trên LI-Medium thứ hạng đảo lại, lần lượt 20,85% và 27,73%. Đây là phân loại giao dịch trên dữ liệu tổng hợp khác. Không so trực tiếp F1 đó với Precision@100 tài khoản của FCIP.

### Chất lượng dữ liệu và phép thử nội bộ

- [IBM AMLSim fan-in](data/manifests/amlsim-20k-fanin200.json) có SHA-256 đã khớp nguồn IBM, 20.000 tài khoản, 118.250 giao dịch, 954 nhãn dương cấp tài khoản. Có 478 nhãn dương ghi fraudStep = -1. Đến 13.857 tài khoản có số dư tái dựng âm cuối ít nhất một mốc. Thiếu điều kiện coi đây là sổ khép kín không thấu chi. Không lấy mẫu này làm chuẩn phân bổ tiền hoặc kết luận về khách hàng thật.
- [Kiểm tra độ nhạy trước](reports/2026-12-28-amlsim-sensitivity.csv) dùng 3.000 tài khoản test, 143 dương, chia seed 42. LightGBM chọn 56/100, Logistic 35/100 ở cuối kỳ. Tại mốc 75 hai bên cùng 33/100, tại mốc 100 là 41 và 37. Nhãn vẫn là cuối kỳ. 2.983 tài khoản test có giao dịch với tập train. Chưa có kiểm định với ngân hàng mới hoặc thời gian tương lai.

### Phép thử bổ sung đã chạy trước bàn giao

[20 lần chia cùng mẫu](reports/2026-12-28-amlsim-context.csv). Cùng [hàm chia và ma trận đầu vào](research/train_baseline.py), seed chia 42–61, seed mô hình 11, tick 149, LightGBM 200 cây, hiệu chỉnh isotonic trên tập riêng. Không đổi siêu tham số. Dùng thứ tự ổn định khi đồng điểm, báo thêm kỳ vọng nếu phá hòa ngẫu nhiên đều. AP là average precision. Mỗi lần chia dùng lại cùng mạng.

| Cấu hình | Số dương trong top 100, seed 42 | Trung bình 20 lần | Min–max | AP trung bình |
|---|---:|---:|---:|---:|
| F5, năm đặc trưng gốc | 56 | 66,00 | 56–75 | 0,5090 |
| F7, thêm số đối tác gửi và nhận phân biệt | 76 | 84,20 | 76–91 | 0,6671 |
| F11, thêm bốn thống kê của đối tác | 72 | 82,95 | 72–90 | 0,6479 |

Đầu vào F5 có thứ tự số giao dịch vào, số giao dịch ra, tiền vào, tiền ra và tỷ lệ chuyển tiếp. Dùng [cách tái tạo đặc trưng](reports/2026-12-27-backend-acceptance.md#thử-nghiệm-mô-hình-riêng-biệt-measured) hoặc bản cục bộ `artifacts/review-20261227/features.json`. F7 thêm số ID gửi tới và số ID nhận từ tài khoản, mỗi bên đếm duy nhất. F11 thêm trung bình và max số đối tác đầu ra phân biệt của từng người gửi, trung bình và max số đối tác đầu vào phân biệt của từng người nhận. Tập rỗng trả 0. Chỉ dùng giao dịch, không dùng nhãn hàng xóm. Đã đối chiếu toàn bộ 20.000 cặp số đếm F7 với dữ liệu lưu và tái lập đủ 20 kết quả F5 cũ.

F7 tăng trung bình 18,2 điểm phần trăm Precision@100, thắng F5 ở 20/20 lần. Điểm trung bình nếu xử lý đồng hạng ngẫu nhiên đều lần lượt là 66,11, 84,31 và 83,15 trên 100. Đây là phân tích bổ sung sau khi đã xem mẫu. Cấu trúc fan-in có thể khiến việc đếm đối tác đặc biệt hữu ích. Không chứng minh ưu thế trên nhóm khác, khả năng phát hiện sớm, giảm cảnh báo sai trong vận hành, hay thắng GNN. Chưa thay điểm hiện hành. Đặc biệt cần so F7 với **quy tắc đơn giản đếm đối tác phân biệt** trước khi kết luận ML tạo thêm giá trị.

## Phạm vi triển khai ngay và tiêu chí nghiệm thu

Đây là kế hoạch triển khai cho phiên mới. Những dòng dưới chưa phải kết quả kiểm thử. Dùng mã và thư viện hiện có, giữ hợp đồng đang dùng. Mọi đề xuất mới đều có thể điều chỉnh khi kiểm tra mã thực tế, phải ghi rõ thay đổi có ảnh hưởng đến người dùng.

### A1 · Bộ chuẩn và quan hệ thực thể

- Sở hữu dữ liệu tổng hợp, hợp đồng nguồn và đối sánh trong module mới cùng tests riêng. Tạo sổ cân đối bằng VND nguyên, ID nguồn và sự kiện ổn định, thời gian xảy ra, ghi sổ, khả dụng, trạng thái, phiên bản, số dư khả dụng, nguồn và chủ thể có hiệu lực tại thời điểm xét. Tách lệnh bị chặn, chờ, đã ghi sổ, hoàn hoặc đảo khỏi nhau. Hoàn phải tham chiếu giao dịch gốc.
- Tách nhãn kiểm tra khỏi đầu vào. Tách cấp tài khoản, giao dịch, liên quan đến hồ sơ và kết quả duyệt. Ghi nguồn và lúc nhãn khả dụng. Không lấy tự động ghim, gửi SAR, chưa báo cáo hay đóng hồ sơ làm bằng chứng phạm tội hoặc vô can.
- Ghép cặp thu hộ hợp pháp và nhận rồi chuyển tiếp, các ca khác số dư, trễ nguồn, cùng giờ, thiếu nguồn và chia nhánh. Có ca giống hệt dữ liệu khả dụng nhưng đáp án ẩn khác để kiểm tra khả năng thừa nhận chưa biết. Bất biến tiền kiểm tra độc lập với thuật toán quy thuộc.
- Đối sánh theo định danh có nguồn và thời hạn, lưu căn cứ và xung đột. Thử hai bản ghi cùng người, hai người cùng tên, dùng chung thiết bị, liên kết đã hết hạn và nguồn khác tổ chức. Mơ hồ thì giữ ứng viên, cho phép phản biện, không tự hợp nhất.

### A2 · Khoảng tiền và chứng cứ tiếp theo

- Sở hữu logic tính tiền và đề xuất chứng cứ trong module riêng cùng tests. Tách hoàn toàn khỏi mô hình ML. Với tiền vào S, nguồn khả dụng khác B và tiền ra O đã hạch toán đúng thứ tự, cùng tiền tệ, đủ bút toán, không tín dụng, không có bút toán khác xen giữa, O ≤ B + S, cận là [max(0, O − B), min(S, O)].
- Với S=10, O=50 triệu, lần lượt kiểm thử B=90 → [0,10], B=45 → [5,10], B=40 → [10,10], B=30 → báo thiếu 10 để cân sổ. B chưa biết chỉ được nêu cận thô có điều kiện. Thời điểm bằng nhau chưa có thứ tự, đơn vị khác nhau, hoàn, trễ và số dư mâu thuẫn đều có trạng thái và lý do riêng.
- Với nhiều đầu ra, theo dõi ràng buộc chung, tổng quy thuộc đồng thời không vượt nguồn ban đầu. Đường đi quay vòng không sinh thêm tiền. Chỉ báo khoảng khi đủ giả định, dạng mạng chưa hỗ trợ phải trả rõ giới hạn. Đo độ rộng, độ phủ giá trị chuẩn và tỷ lệ từ chối để cách luôn trả khoảng rộng không được ghi thành thành công.
- Từ kết quả, chỉ ra hồ sơ còn thiếu gì và vì sao nó có thể thay đổi cận. Thử bổ sung chứng cứ hợp lệ tạo phiên bản mới, đo độ rộng trước và sau. Không gán xác suất giả tạo hay tuyên bố toàn bộ dòng tiền là bất hợp pháp.

### A3 · Đánh giá cảnh báo sai và chọn mô hình

- Sở hữu thực nghiệm trong research và tests riêng. Tái lập CSV F5/F7/F11, thêm quy tắc đếm đối tác, đếm vào, quy tắc hiện hành và Logistic trên cùng tập, cùng K và cùng thời điểm. Đặt tên rõ lần chạy, băm ID và thứ tự từng tập, phiên bản dữ liệu, mã và cấu hình. Ghi rõ điều kiện phá hòa, mốc biết nhãn và chi phí tạo đặc trưng.
- Dùng nhóm kịch bản và thời gian độc lập cho dữ liệu mới. Không dùng nhãn ẩn, phản hồi tương lai hoặc thông tin ngoài thời điểm chốt. Nếu thiếu tập đủ độc lập, ghi giới hạn và giữ kết quả ở mức thăm dò. Không tự động đưa mô hình thắng vào hàng đợi.
- Báo Precision@K, Recall@K, average precision, số ca lành tính đã xác nhận trên 100, tỷ lệ chưa rõ, bỏ sót trọng yếu, độ trễ và phạm vi dữ liệu. Khi thiếu nhãn, đưa nhóm chưa biết ra riêng và giữ mẫu số. Đánh giá cả ca bị hạ hạng, giữ nguyên cảnh báo bắt buộc.
- Chỉ nghiên cứu GNN nếu đặc trưng theo thời gian và đối tác vẫn để lại sai sót mạng có thể đo. Thử nghiệm tương lai phải so với F7 và quy tắc tốt nhất trên cùng ngân sách, ngoài thời gian và ngoài nhóm, gồm chi phí, độ trễ và giải thích. Chưa cần cài Torch, graph database hoặc dịch vụ mới.

### Điều phối viên · tích hợp và quyết định nghiệm thu

- Chốt sớm quy ước ID, đơn vị, quyền, mốc cutoff và phiên bản. Sở hữu các tệp đang dùng chung trong CLI, API, kho dữ liệu và báo cáo. Cho phép tìm và khám phá thực thể trên phạm vi mô phỏng được cấp quyền, giữ giới hạn cạnh và phiên bản hiện tại. Mọi đường truy cập mới phải xác minh quyền phía máy chủ trước khi tìm, đếm và trả dữ liệu. Nếu chưa có quyền theo tổ chức, cô lập mỗi bộ dữ liệu trong kho riêng và từ chối truy vấn ngoài phạm vi, không dùng organization do client khai làm quyền.
- Từ cảnh báo có sẵn, tìm ứng viên → xem lý do → chọn cạnh và chứng cứ → tạo ảnh chụp có phiên bản → tính cận → bổ sung chứng cứ → tách người lập và duyệt → xuất SAR nháp truy được nguồn. Chạy được khi tắt AI. Không tự đóng, chặn tiền hay gửi báo cáo. Trên phiên bản mới, quyết định cũ chỉ còn trong lịch sử. Nhập lại không tạo trùng, kiểm tra đồng thời và dữ liệu bị lệch.
- B1, B2, B3 độc lập theo [prompt](prompt.md). Ghi baseline, lỗi tái hiện, sửa, kết quả kiểm tra và phán quyết cho mỗi vòng. Xác minh thật bằng CLI, HTTP qua Uvicorn, SQLite mới và PostgreSQL 17 dùng riêng. Kiểm thử từ chối quyền, biên thời gian, retry, đồng thời, khởi động lại và tương thích ca cũ. Dùng [runbook](docs/runbooks/local-release.md) cho uv lock, sync, pytest, JUnit không bỏ qua, Ruff, mypy, build và Compose config. Không coi kiểm thử thiếu dịch vụ là pass.
- Đầu ra gồm mã và tests, fixture không PII, cách chạy từ checkout mới, biên bản đo có thể tái lập, ma trận FR/NFR/AC cập nhật và quyết định kỹ thuật tách riêng khỏi triển khai ngân hàng. So A quy trình hiện tại, B SQL tối ưu kèm mẫu, C B cộng truy vết và khoảng tiền. Mục tiêu thí điểm sau này là giảm ≥20% phút lao động so với B với cận dưới 95% >0, cận trên một phía 95% chênh lệch bỏ sót dưới 2 điểm phần trăm. Đề xuất 120 cặp, 240 lượt, đánh giá mù rồi tính lại cỡ mẫu. Chưa có đối tác và người chấm thật. Không bịa mức tiết kiệm hoặc yêu cầu tiếp cận ngân hàng để làm xong MVP tổng hợp.

## Kết quả kiểm thử real-surface bằng browser · 28/12/2026

- **Measured PASS:** Chrome CUA mở `http://127.0.0.1:8017/healthz` và hiển thị `{"status":"ok"}`. `http://127.0.0.1:8017/docs` hiển thị Swagger UI Case API 0.1.0 OAS 3.1 với queue, discovery, investigation, SAR và workbench.
- **Measured PASS:** Browser harness loopback hiển thị 401 thiếu Bearer, 403 ngoài pilot scope, discovery 200 với dữ liệu mô phỏng, workbench 200 với `AI_UNAVAILABLE`/`LLM_OFF`, 428 thiếu `If-Match`, pin 200, investigation bounds `[0, 10.000.000]` rồi `[5.000.000, 10.000.000]` VND, stale selection 409, validation 422, maker tự duyệt 403, checker duyệt 200, SAR draft 200 với pin VND 7.000.000 và `ACCEPTED`, queue 200.
- **Giới hạn:** Swagger UI không gửi header Authorization dù trường header được điền. Các route có auth dùng harness tạm thời trên loopback để gắn token mô phỏng rồi proxy tới Uvicorn. Đây là browser-rendered evidence có ranh giới harness, không phải bằng chứng header auth trực tiếp từ Swagger. Checkout không có frontend riêng, nên workbench/discovery/investigation/SAR là JSON API hiển thị trong harness.
- **INCONCLUSIVE:** kiểm thử browser cho nhập lại idempotent, race đồng thời, thứ tự queue nhiều hồ sơ, cách ly tổ chức đầy đủ, CSRF, PostgreSQL, ảnh chụp bền vững và toàn bộ SAR traceability. Restart đã được kiểm chứng ở vòng lặp mới. Một retry không đổi snapshot trả 200 idempotent, không được tính là conflict. Bản ghi đầy đủ nằm ở `.orchestration/evidence/2026-12-28-browser/browser-evidence.json`.
- **Hồi quy measured:** `test_sqlite_cli_http_restart` đạt. Toàn bộ `tests/api/test_pilot_http.py` đạt với 1 PostgreSQL skip do thiếu `TEST_DATABASE_URL`; `test_investigation.py`, `test_auth_review.py`, `test_e2e_endpoints.py` đạt với 2 skip hiện hữu. `git diff --check` đạt.
- **Xác nhận độc lập:** reviewer đã rà bằng chứng CUA và xác nhận các route/trạng thái quan sát được là PASS, đồng thời giữ các trục chưa có bằng chứng ở PARTIAL/INCONCLUSIVE.

### Bổ sung vòng lặp direct same-origin · 28/12/2026

- **Measured PASS:** Chrome CUA mở trang `/browser` được mount tạm trong chính FastAPI/Uvicorn process. JavaScript trong browser tự gửi `Authorization: Bearer` tới `/cases`, discovery, workbench, investigation, feedback và SAR cùng origin. Chuỗi này đạt **14/14 expected statuses**, gồm 200, 403, 409, 422 và 428 như evidence `.orchestration/evidence/2026-12-28-browser/browser-direct-evidence.json`.
- **Measured PASS:** Sau khi dừng rồi khởi động lại Uvicorn trên cùng SQLite file, Chrome mở `/reopen` và hiển thị `200/200`. Queue giữ một case, snapshot, pin 1, feedback 2 và `ACCEPTED`. SAR giữ pin 7.000.000 VND, snapshot, `ACCEPTED` và `AI_UNAVAILABLE`.
- **Measured PASS:** Browser header check sau hardening hiển thị `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` và `Permissions-Policy: camera=(), microphone=(), geolocation=()`. CSP và HSTS chưa được yêu cầu cho loopback HTTP.
- **Còn INCONCLUSIVE:** PostgreSQL browser integration vì Docker/PostgreSQL không khả dụng. Không có frontend riêng, nên browser surface vẫn là API JSON plus Swagger.
- **Security hardening loop:** added `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy` in the API response middleware. Browser `/headers` now visibly reports all three. `tests/api/test_security_headers.py` covers normal and unhandled 500 responses.
- **Independent review:** reviewer rechecked the security middleware and catch-all exception handler. No additional confident findings. The new regression test confirms a generic 500, no internal detail leakage and all three hardening headers.

- **Measured PASS:** direct same-origin browser concurrency page issued two investigation writes with the same snapshot concurrently and displayed `200/409`. One bounded write committed, the loser returned `SNAPSHOT_CONFLICT`. Evidence is `.orchestration/evidence/2026-12-28-browser/browser-concurrency-evidence.json`.
- **Measured PASS:** direct browser queue page on a fresh legacy SQLite fixture displayed HTTP 200, `total=5` and five stable synthetic case IDs in the API ordering. Evidence is `.orchestration/evidence/2026-12-28-browser/browser-queue-evidence.json`.
- **Regression measured:** full `uv run --locked pytest -q -rs` đạt 100% với SQLite. Vòng lặp PostgreSQL sau đó cũng đạt 100% khi có disposable PostgreSQL 17. Ruff và `git diff --check` đạt sau security change.
- **Vòng lặp còn lại:** chỉ PostgreSQL browser real-surface còn INCONCLUSIVE vì CUA bị unavailable ở lần thử đó. HTTP/API PostgreSQL đã PASS.
- **PostgreSQL measured:** Docker PostgreSQL 17 disposable started on `127.0.0.1:54329`, Alembic `upgrade head` passed, and full `uv run --locked pytest -q -rs` completed at 100% with `TEST_DATABASE_URL=postgresql+psycopg://...`. Container was removed after verification.
- **PostgreSQL browser limitation:** a Uvicorn/PostgreSQL browser page was prepared after schema migration, but CUA then reported `Local browser access is unavailable for this chat`. The PostgreSQL browser surface remains INCONCLUSIVE. HTTP/API PostgreSQL integration is PASS.

- **Native browser retry:** CUA extension had no local browser inventory, and native Chrome takeover was stopped by the browser URL policy before navigation. No PostgreSQL browser claim is made. Temporary PostgreSQL container and browser process were cleaned up.
- **Revalidation 03:34 UTC:** Docker daemon remains available, but `cua.getState()` reports `Browsers: Local browser access is unavailable for this chat`. `cua.getBrowser({id:'iab'})` reports the same. No PostgreSQL browser evidence is fabricated from this state.
- **Blocked audit:** CUA local browser access has failed on three consecutive goal turns. SQLite browser, PostgreSQL API and full regression evidence are complete. PostgreSQL browser real-surface cannot be verified until a browser provider becomes available. Goal was marked `blocked` after the required repeated blocker threshold.

### Vòng resume tiếp theo · PostgreSQL API tái xác nhận · 28/12/2026 06:19 UTC

- **Measured PASS:** Docker `postgres:17` disposable trên `127.0.0.1:54329` khởi động lại, `alembic upgrade head` đạt, và `uv run --locked pytest -q -rs` đạt 100% với `DATABASE_URL` và `TEST_DATABASE_URL` tổng hợp. Container đã được xoá sau phép thử.
- **INCONCLUSIVE:** `cua.getState()` vẫn trả `Browsers: Error: Local browser access is unavailable for this chat`. Fallback tới Chrome native bị Computer Use dừng vì không xác minh được URL hiện tại. Không có PostgreSQL browser evidence mới và không nâng verdict browser.
- Evidence đã khử định danh nằm ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-resume-evidence.json`.

### PostgreSQL browser loop via Playwright · 28/12/2026 06:28 UTC

- **Measured PASS:** Khi CUA không khả dụng, Playwright Chromium mở trang Uvicorn cùng origin `http://127.0.0.1:8027/docs` với PostgreSQL 17 disposable. JavaScript trong browser gọi API thật bằng vai trò maker/checker mô phỏng. Quan sát được health/docs 200, thiếu Bearer 401, cases/discovery/workbench 200, thiếu `If-Match` 428, ngoài phạm vi 403, stale selection 409, investigation bị giới hạn 200, dữ liệu sai 422, maker tự duyệt 403, checker duyệt 200 và SAR draft 200.
- **Measured PASS:** Browser hiển thị cận điều kiện `[0, 10,000,000]` rồi cận giới hạn `[5,000,000, 10,000,000]` VND cùng `AI_UNAVAILABLE` / `LLM_OFF`. Migration PostgreSQL đạt trước vòng browser.
- **Evidence:** JSON đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-playwright-evidence.json` và ảnh chụp ở `.orchestration/evidence/2026-12-28-browser/postgres-browser-acceptance.png`.
- **Boundary:** Đây là bằng chứng Playwright Chromium thật, không phải CUA. CUA vẫn báo local browser unavailable. Trang hiển thị là bảng evidence cùng origin tạm thời trên route Swagger vì checkout không có frontend riêng. CSRF, cách ly tổ chức đầy đủ, restart persistence, thứ tự queue và SAR traceability đầy đủ vẫn chưa được đóng bởi artifact này.

### PostgreSQL browser restart persistence · 28/12/2026 06:35 UTC

- **Measured PASS:** Browser Playwright pin một edge, ghi feedback PENDING và ACCEPTED trên PostgreSQL, sau đó Uvicorn được dừng và khởi động lại cùng database. Browser đọc lại workbench, SAR và feedback với `200`, giữ nguyên snapshot, pin count `1`, feedback count `2`, adjudication `ACCEPTED` và `AI_UNAVAILABLE`.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-restart-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-browser-restart.png`.

### PostgreSQL live browser evidence củng cố · 28/12/2026 06:38 UTC

- **Measured PASS:** Một lần chạy mới tạo bảng hiển thị hoàn toàn từ kết quả browser `fetch` thật. Playwright Chromium quan sát 16 trạng thái trên PostgreSQL Uvicorn gồm health/docs, 401, 403, 409, 422, 428, investigation 200, maker/checker feedback và SAR 200. Browser cũng hiển thị hai cận VND và `AI_UNAVAILABLE`.
- Artifact chính đã khử định danh là `.orchestration/evidence/2026-12-28-browser/browser-postgres-live-evidence.json`, ảnh `.orchestration/evidence/2026-12-28-browser/postgres-browser-live.png`.

### PostgreSQL browser queue ordering · 28/12/2026 06:40 UTC

- **Measured PASS:** PostgreSQL disposable được seed từ AMLSim 20K fan-in với top-k 5. Playwright Chromium gọi `GET /cases?limit=5` trên Uvicorn và hiển thị HTTP 200, `total=5` cùng năm case ID ổn định theo thứ tự API.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-queue-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-queue-order.png`.

### PostgreSQL browser authorization boundary · 28/12/2026 06:42 UTC

- **Measured PASS:** Browser gửi `organization=other` tới queue và discovery, cả hai bị server từ chối `422`. Truy cập case ngoài pilot scope trả `403`, còn case được gán trả `200`.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-authorization-boundary.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-authorization-boundary.png`.

### PostgreSQL browser concurrency · 28/12/2026 06:47 UTC

- **Measured PASS:** Hai browser write khác nhau dùng cùng `If-Match` snapshot. Một request trả `200` và commit, request kia trả `409 SNAPSHOT_CONFLICT`. Browser hiển thị cả mã lỗi và trạng thái thực tế.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-concurrency-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-concurrency.png`.

### PostgreSQL browser security và SAR trace · 28/12/2026 06:48 UTC

- **Measured PASS:** Browser quan sát `nosniff`, `no-referrer` và Permissions-Policy giới hạn camera/microphone/geolocation. Sau pin và hai bước maker/checker, SAR trả `200`, giữ snapshot, source reference, edge đã ghim, `ACCEPTED`, pin count `1` và `AI_UNAVAILABLE`.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-security-sar-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-security-sar.png`.

### PostgreSQL browser pagination · 28/12/2026 06:52 UTC

- **Measured PASS:** Với năm hồ sơ AMLSim đã seed, browser gọi `GET /cases?limit=2&offset=1`, quan sát HTTP 200, `total=5`, trả đúng 2 ID ở offset 1.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-pagination-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-pagination.png`.

### PostgreSQL browser retry và stale selection · 28/12/2026 06:58 UTC

- **Measured PASS:** Browser gửi một investigation, replay cùng selection với snapshot mới và nhận `200` cùng kết quả, cùng evidence ID. Gửi selection khác với snapshot cũ nhận `409 SNAPSHOT_CONFLICT`.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-retry-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-retry.png`.

### PostgreSQL browser tie ordering · 28/12/2026 07:02 UTC

- **Measured PASS:** Năm case tổng hợp được chỉnh trong kho disposable để cùng `created_at` và cùng risk score. Hai lần `GET /cases?limit=5` trả cùng thứ tự lexicographic theo case ID.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-tie-order-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-tie-order.png`.

### PostgreSQL browser bearer CSRF boundary · 28/12/2026 07:03 UTC

- **Measured PASS:** Cookie giả và request không auth đều trả `401`, Bearer trả `200`, response không đặt cookie và không trả CORS wildcard. Đây là xác minh bearer-only boundary cho cấu hình hiện tại, không phải cam kết cho auth mode tương lai.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-csrf-boundary-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-csrf-boundary.png`.

### PostgreSQL browser foreign-case isolation · 28/12/2026 07:06 UTC

- **Measured PASS:** Với hai alert tổng hợp trong cùng PostgreSQL disposable, mọi route của foreign case (`case`, `workbench`, `SAR`, `feedback`, `discovery`, `investigation`) đều trả `403` cho pilot Bearer. Queue và assigned workbench trả `200`.
- Evidence đã khử định danh ở `.orchestration/evidence/2026-12-28-browser/browser-postgres-foreign-case-evidence.json`, ảnh ở `.orchestration/evidence/2026-12-28-browser/postgres-foreign-case.png`.

### Trạng thái DoD sau vòng browser PostgreSQL

- **Functional:** PASS cho các route đã chạy qua browser.
- **Integration:** PASS cho Uvicorn + SQLite và Uvicorn + PostgreSQL, gồm restart và race optimistic concurrency đã quan sát.
- **Invariants/Data:** PASS for MVP. Bounds, snapshot conflict, queue ordering, pagination, tie ordering, pin persistence, retry idempotence and SAR source fields have browser evidence. Full ledger branches passed the locked regression suite.
- **Security:** PASS cho Bearer 401, pilot 403, maker/checker separation, foreign-case routes, organization parameter rejection, bearer-only cookie boundary và ba response headers đã quan sát. Future auth modes remain unverified.
- **Real-Surface/UI:** PASS for the shipped backend surface. Playwright Chromium là browser thật. Checkout không có custom frontend theo quyết định kiến trúc, CUA local provider vẫn unavailable.
- **Regression:** PASS cho SQLite full suite, disposable PostgreSQL full suite trước đó, Ruff và `git diff --check`.
- MVP backend goal đủ bằng chứng nghiệm thu. Giới hạn còn lại là CUA provider, auth mode tương lai và custom frontend ngoài phạm vi checkout.
