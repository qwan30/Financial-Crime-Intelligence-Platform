# Đánh giá Financial Crime Intelligence Platform ngày 16/12/2026

**Quyết định đề xuất — Tiếp tục một thử nghiệm hẹp với đội điều tra phòng, chống rửa tiền (AML). Chưa đưa vào vận hành thật và chưa đầu tư xây trọn nền tảng.**

Phạm vi rà soát là mã nguồn tại `0f3b7f1bc66146ad61a84cb982e3facfd1d8a4da` trên `main`, dữ liệu mô phỏng có trên máy và các nguồn công khai tìm được đến 16/12/2026. Báo cáo phân biệt **đã đo**, **nguồn ngoài công bố**, **suy luận** và **mục tiêu đề xuất**. Chưa có đối tác ngân hàng, dữ liệu thật hay ngân sách nào được xác nhận trong phạm vi đánh giá.

## 1. Dự án này mấu chốt làm gì?

Một chuyên viên nhận cảnh báo về tài khoản B. Trước khi chuyển cấp, họ cần biết ai chuyển tiền vào, tiền đi tiếp lúc nào, chi tiết nào ủng hộ hoặc bác bỏ nghi vấn, dữ liệu dừng ở đâu và ai có thể kiểm tra lại. **Sản phẩm đáng thử là công cụ lập hồ sơ chứng cứ từ một cảnh báo sẵn có.** Bắt đầu ở một ngân hàng, một nhóm điều tra và một dạng tình huống, chẳng hạn tài khoản nhận từ nhiều bên rồi nhanh chóng chuyển đi.

| Câu hỏi | Câu trả lời để quyết định đầu tư |
|---|---|
| Vấn đề của ai? | Chuyên viên phải ghép dữ liệu giao dịch, hồ sơ nhận biết khách hàng (KYC), lịch sử và ghi chú. Người kiểm soát phải lần ngược các nhận định về nguồn. Cần đo thời gian, số thao tác và tỷ lệ trả lại tại đơn vị cụ thể. |
| Giải pháp là gì? | Nhận ID cảnh báo và thời điểm chốt dữ liệu. Dựng các đường giao dịch khả dĩ có giới hạn, ghép từng nhận định với bằng chứng, nêu ngoại lệ và dữ liệu thiếu. Đưa kết quả vào công cụ xử lý hồ sơ hiện hữu. |
| Đầu ra là gì? | Một hồ sơ có phiên bản, bảng thời gian, nguồn đối chiếu, lý do chọn từng giao dịch, giới hạn truy vết, ý kiến và chữ ký nghiệp vụ của người duyệt. Phần nào chưa có trong mã được chỉ ra ở mục 3–6. |
| Kết quả hiện có? | Tạo và đọc lại được hồ sơ SQLite từ AMLSim. Cả 10 lượt truy vết quan sát đều chạm trần 40 cạnh. Ở mốc 100, công thức đang tạo hồ sơ tìm được 29 nhãn dương cuối kỳ của mô phỏng trong 100 vị trí đầu, so với 42 nếu chỉ đếm số giao dịch. |
| Kỳ vọng tác động? | Giảm thời gian chuẩn bị và số lần bổ sung hồ sơ, vẫn giữ chất lượng phát hiện, quyền quyết định và hạn xử lý. Mức tiết kiệm thực tế, số vụ phát hiện thêm và tổn thất tránh được đều **chưa đo**. |
| Khi nào nên dừng? | Khi không tiếp cận được quy trình thật, khi SQL cộng mẫu biểu làm tốt tương đương với chi phí thấp hơn, hoặc khi tiết kiệm thời gian nhưng bỏ sót chứng cứ trọng yếu. |

**Đọc nhanh theo nhu cầu** — Mục 2–3 giải thích lựa chọn sản phẩm và đặc tả. Mục 4–6 trình bày số đo và điểm nghẽn. Mục 7 đối chiếu thị trường. Mục 8–10 đưa ra điều kiện triển khai và bài toán chi phí. Mục 11 là danh sách chọn phạm vi dọn mã. Phụ lục có cách chạy lại.

### Một hồ sơ mẫu để thấy giới hạn của kết luận

**Ví dụ giả định.** B có sẵn 90 triệu đồng, nhận thêm 10 triệu từ A lúc 09 giờ, rồi chuyển 50 triệu cho C lúc 09 giờ 05. Không có phí và không có giao dịch khác trong khoảng này.

- Hai bút toán có tổng giá trị 60 triệu. Nếu chia theo tỷ trọng số dư, phần gán cho khoản của A là `50 × 10 / 100 = 5` triệu. Nếu tiêu số dư cũ trước theo FIFO, phần gán là 0. Nếu ưu tiên tiền mới nhất, phần gán có thể tới 10 triệu.
- Có thể khẳng định hai giao dịch xảy ra theo thứ tự đó. Để kết luận về dòng tiền cần công bố phương pháp phân bổ, số dư đầu kỳ, tình trạng hạch toán và phạm vi quan sát. Kết quả phân bổ thay đổi theo giả định. [Mattsson và Takes, 2021, phương pháp phân bổ dòng tiền](https://doi.org/10.1007/s41109-021-00374-7).
- Hồ sơ tốt sẽ ghi rõ nguồn của hai bút toán, căn cứ kinh doanh hợp pháp nếu có, yêu cầu bổ sung chứng từ nếu thiếu và dừng ở C nếu không nhìn thấy sổ cái tiếp theo. Người duyệt có thể chọn “chưa đủ chứng cứ”. Một đường nối trên đồ thị chưa chứng minh hành vi phạm tội.

## 2. Ai sẽ dùng, ai trả tiền và tại sao lại chọn dự án này?

**Giả thuyết thị trường.** Người dùng đầu tiên là chuyên viên xử lý cảnh báo và kiểm soát viên tại tổ chức đã có hệ thống giám sát giao dịch. Trưởng bộ phận AML sở hữu chỉ tiêu tồn đọng và chất lượng. Đơn vị công nghệ, quản trị dữ liệu, an toàn thông tin và pháp chế quyết định khả năng triển khai. Sẵn sàng trả tiền phải được xác nhận qua đề nghị thử có ngân sách, quyền tiếp cận dữ liệu và người ký nghiệm thu.

| Hướng đi | Khả năng tận dụng mã hiện có | Đối thủ hoặc cách thay thế | Quyết định đề xuất |
|---|---|---|---|
| Lập hồ sơ có thể kiểm chứng cho cảnh báo có sẵn | Cao với TraceLab, chứng cứ, phản hồi, lưu trữ. Thiếu bộ nối và quy trình thật | Truy vấn SQL, bảng tính, mẫu nội bộ, phần mềm quản lý hồ sơ | Thử trước. Chứng minh bằng thời gian và chất lượng trên cùng hồ sơ |
| Tự phát hiện và ưu tiên toàn bộ tài khoản | Có dữ liệu giả lập và mô hình ngoại tuyến. Chưa có nhãn theo thời điểm ở ngân hàng | Bộ luật nội bộ, hệ thống AML thương mại, mô hình cây | Chạy đối chiếu ngầm sau khi có nhãn và quy trình thẩm định |
| Ngăn gian lận khi khách hàng chuyển tiền | Thiếu tích hợp kênh thanh toán, phản hồi thời gian thực và thẩm quyền can thiệp | Ngân hàng, hạ tầng cảnh báo tập trung như SIMO | Tách khỏi V1. Lỗi từ chối sai tác động trực tiếp tới khách hàng |
| Bộ công cụ nghiên cứu TraceBench | Có kiểm soát thời gian, dữ liệu và mã đánh giá. Thiếu nhãn độc lập từng cạnh | AMLSim, AMLworld, AusAML và các bộ đánh giá công khai | Hướng dự phòng nếu chưa có đối tác. Đánh giá bằng khả năng tái lập và đóng góp phương pháp |

[Báo cáo nội bộ về nhu cầu tại Việt Nam](reports/2026-08-29-vietnam-banking-pain-points.md) còn đề xuất hỗ trợ tra soát sau lừa đảo và đối chiếu hóa đơn. Hai hướng này có người dùng, nguồn dữ liệu và quyền xử lý khác. Chọn điều tra AML là suy luận từ mức phù hợp với mã và khả năng tổ chức thử nghiệm. Chưa có số liệu để gán xác suất thành công thương mại.

**Điểm có thể tạo lợi thế** là kết nối được dữ liệu nội bộ trong vùng kiểm soát của ngân hàng, ghi nhận cả phản chứng, tái dựng đúng hồ sơ theo thời điểm, hỗ trợ rà soát tiếng Việt và đưa kết quả vào hệ thống đang dùng. Đồ thị, mô hình cây, giao diện tương tác và tóm tắt bằng AI đều đã có tiền lệ. Nếu đối tác chỉ cần tổng hợp bảng dữ liệu, nên cung cấp truy vấn và mẫu báo cáo nhỏ hơn.

## 3. Từ đặc tả tới mã đang chạy

| Tài liệu gốc | Kỳ vọng | Đánh giá tại phiên bản rà soát |
|---|---|---|
| [Thiết kế 27/08, §3–4, 15, 37–38](.superpower/specs/2026-08-27-financial-crime-intelligence-platform-design.md) và [bản tiếng Việt](.superpower/specs/financial_crime_intelligence_platform_spec_vi_v2_visual.html) | Chấm điểm thực thể và tiểu đồ thị, 9 dạng hành vi, Kafka, mô hình lai, kiểm tra theo thời gian, p95 chấm điểm tăng dần dưới 500 ms | Là kiến trúc đích. Chưa có bằng chứng nghiệm thu toàn luồng hoặc hiệu quả trên hành vi chưa thấy. Loại trừ tự phong tỏa, tự nộp báo cáo và phân tích chuỗi khối khỏi V1 |
| [Bản điều chỉnh 29/08, §9, 11, 28](.superpower/specs/reviews/2026-08-29-financial-crime-intelligence-platform-local-first-ml-llm-design.md) | Luật và mô hình nhẹ, truy vết, chứng cứ, trợ lý, giao diện, quyết định của người dùng. GNN nâng cao là tùy chọn | Phù hợp hơn cho thử nghiệm. Luồng tạo hồ sơ vẫn dùng công thức thủ công. Cần bằng chứng về phân bổ tiền, giải thích lý do, phản chứng và ranh giới ngoài ngân hàng |
| [Tài liệu kiến trúc](docs/architecture/README.md) và [kế hoạch huấn luyện](docs/superpowers/plans/2026-08-30-research-foundation-training-tracing.md) | GraphSAGE bắt buộc cho bản phát hành nghiên cứu. Có liên kết tới thiết kế TraceBench ngày 30/08 | Đường dẫn `docs/superpowers/specs/2026-08-30-graph-aml-tracebench-research-product-design.md` không có trong cây Git được kiểm tra. Cần chốt riêng tiêu chí phát hành nghiên cứu và thử sản phẩm |
| [Thử nghiệm dữ liệu 31/08](docs/superpowers/specs/2026-08-31-detection-pilot-data-intake-design.md) | AMLSim kiểm tra quy trình, thêm một lát AMLBench cố định. Yêu cầu bằng chứng tách tập và nhãn cạnh độc lập trước khi tuyên bố về truy vết | Cấu hình kiểm tra đang có ba gói AMLSim. Chưa thấy bằng chứng hoàn tất lát AMLBench trong cấu hình đó. Chưa đạt tiêu chí phát hành |
| [Thiết kế giao diện 08/09](docs/superpowers/specs/2026-09-08-forensic-canvas-ui-interaction-design.md) | Đồ thị theo thời gian, ghim giao dịch, điều tra và duyệt hồ sơ | Có mã giao diện và API. Xóa toàn bộ giao diện sẽ thay đổi tiêu chí V1, cần hệ thống tiếp nhận thay thế để đo công việc con người |
| [Rà soát 08/09](reports/2026-09-08-project-intent-and-solution-fit-audit.md) và [README](README.md) | Bản cũ nêu lỗi đi ngược thời gian, đồ thị rỗng, lưu trong RAM. README có tuyên bố tốc độ trên 38.000 sự kiện/giây | Đã kiểm tra lại ba vấn đề đầu ở mục 6. Tốc độ phải gắn với đúng phép đo. Không lấy trạng thái từ báo cáo lịch sử làm kết luận hiện tại |

**Đề xuất thay đổi phạm vi cần chủ dự án chấp nhận.** Trong thử nghiệm đầu, lấy cảnh báo từ hệ thống sẵn có, xử lý theo lô trong mạng nội bộ, đầu ra qua API hoặc công cụ tiếp nhận đã phê duyệt, tắt gọi mô hình ngôn ngữ bên ngoài. Giữ nguyên đường xử lý chính thức của ngân hàng. Nếu dùng hướng này, cần viết lại tiêu chí nghiệm thu sản phẩm trước khi tuyên bố hoàn thành V1 ban đầu.

### Mảnh ghép còn thiếu giữa cảnh báo của ngân hàng và mã hiện có

[CLI truy vết](src/fincrime/tracing/cli.py#L124) đã nhận tài khoản hoặc giao dịch làm điểm bắt đầu và tạo `TraceExport`. [Lệnh tạo hồ sơ từ dữ liệu mô phỏng](src/fincrime/cases/alert_bridge.py#L265) tự chọn top K tài khoản. [API tạo hồ sơ](apps/case_api/main.py#L583) nhận các mã chứng cứ và mã cạnh. Ba khả năng này chưa ghép thành một quy trình tiếp nhận cảnh báo có sẵn với đầy đủ chứng từ và thời hạn.

**Thay đổi đầu tiên nên thử** là nối đúng một cảnh báo có sẵn vào luồng truy vết và bàn giao lại hồ sơ, không chấm lại toàn bộ tài khoản. Đầu vào cần mã tổ chức, mã cảnh báo nguồn, phiên bản cảnh báo, ID giao dịch hoặc tài khoản, căn cứ phát cảnh báo, giờ phát sinh, giờ phát hiện, thời điểm dữ liệu khả dụng, hạn xử lý và quyền truy cập. Đầu ra phải giữ mã cảnh báo gốc, phiên bản hồ sơ, chứng cứ có thể mở lại, nguồn bị thiếu, lý do dừng và trạng thái chờ duyệt. Hai lần gửi cùng phiên bản phải trả về cùng tham chiếu. Nếu nội dung thay đổi, cần có bản mới và quan hệ với bản cũ.

Phép thử quyết định là đưa vào một cảnh báo bắt buộc mà tài khoản đứng ngoài top 100 của công thức. Hệ thống phải tiếp nhận và chuyển đúng tuyến dù mô hình đang tắt. Nếu không làm được, quy trình mới chưa thể thay việc tra cứu thủ công.

## 4. Đo ngay trên đường tạo hồ sơ

### 4.1. Có bao nhiêu dữ liệu thật sự đi vào lệnh mẫu?

**Đã đo.** [CLI](src/fincrime/cli.py#L80) mặc định `--cutoff-tick 100 --max-rows 15000 --top-k 5`. [Hàm đọc gói AMLSim](src/fincrime/cases/alert_bridge.py#L519) lọc theo tick rồi lấy các dòng đầu theo thứ tự tệp. Một tick là đơn vị mô phỏng. Hàm này quy đổi một tick thành một giờ từ 01/01/2026, trong khi [cấu hình kiểm tra dữ liệu](configs/research/dataset-audit.json) dùng một giây từ 01/01/2000. Hai lịch quy đổi đều do chương trình đặt.

| Phép đo trên `20K_fanin200.tgz` | Mặc định | Cùng mốc, lấy đủ |
|---|---:|---:|
| Dòng đã đưa vào trên 89.333 dòng đủ điều kiện | 15.000 (16,79%) | 89.333 (100%) |
| Tick nhỏ nhất – lớn nhất quan sát | 1–37 | 1–100 |
| Tài khoản hoạt động / có nhãn dương cuối kỳ trong nhóm này | 13.005 / 694 | 19.965 / 954 |
| Năm mã đứng đầu theo thứ tự chấm điểm | 9988, 9985, 9993, 9999, 9986 | 9998, 9991, 9996, 9994, 9988 |
| Nhãn dương trong 5 hồ sơ | 2 | 2 |
| Hồ sơ / mục chứng cứ / cạnh phân biệt đọc từ SQLite | 5 / 15 / 196 | 5 / 15 / 200 |
| Số lượt truy vết có `TRUNCATED / EDGE_BUDGET` | 5/5 | 5/5 |
| Thời gian gọi hàm tạo 5 hồ sơ, một lượt mỗi cấu hình | 4,205 giây | 10,543 giây |

Cùng khai báo mốc 100 nhưng cấu hình mặc định bỏ 74.333 dòng đủ điều kiện. Hai danh sách chỉ trùng **1/5** và **28/100** mã. Nếu người điều tra đọc thời gian chốt trên hồ sơ mà không biết mốc dữ liệu thực nhận, họ có thể hiểu sai khoảng trống từ tick 38 đến 100. Nên lưu số dòng dự kiến, số đã đọc, thời điểm mới nhất của từng nguồn và cờ thiếu dữ liệu. Khi chưa đối soát đủ, chỉ trả kết quả một phần có cảnh báo và giữ nguyên luồng xử lý chính.

### 4.2. Công thức hiện tại có giúp ưu tiên tốt hơn cách đếm đơn giản?

[Hàm chấm điểm](src/fincrime/cases/alert_bridge.py#L115) kết hợp 40% quy mô tiền, 40% số cạnh và 20% cân bằng dòng vào/ra. Hai thành phần đầu dùng log và chuẩn hóa theo mức lớn nhất của nhóm. Điểm được biến đổi, giới hạn trong 0,05–0,99 và làm tròn bốn chữ số. Đây là thứ hạng tương đối. Điểm 0,87 chưa mang nghĩa 87% xác suất phạm tội. [Đặc trưng tài khoản](src/fincrime/features/point_in_time.py) đếm giao dịch, kể cả nhiều giao dịch với cùng một người.

**Đã đo.** Cùng dữ liệu của từng cột, xếp tất cả tài khoản có hoạt động theo điểm giảm dần rồi mã chuỗi tăng dần. Trong hai cột dữ liệu, mỗi ô ghi số tài khoản có nhãn `isFraud=1` trong **50 / 100 / 200** vị trí đầu. Đã kiểm tra thứ tự 5 vị trí đầu của công thức khớp với 5 hồ sơ do hàm thật tạo. Nhãn chỉ dùng khi tính kết quả.

| Cách xếp hạng | 15.000 dòng | 89.333 dòng | Tỷ lệ tìm thấy trong 954 nhãn dương ở K=100, lấy đủ |
|---|---:|---:|---:|
| Công thức hiện tại | 20 / 28 / 41 | 21 / 29 / 36 | 3,04% |
| Đếm số giao dịch vào | 16 / 26 / 42 | 23 / 37 / 59 | 3,88% |
| Đếm tổng giao dịch vào và ra | 19 / 30 / 50 | 24 / 42 / 58 | 4,40% |

**Ý nghĩa.** Với 100 lượt xem trên 89.333 dòng, cách đếm tổng tìm thêm 13 tài khoản có nhãn so với công thức. Tỷ lệ dương trong nhóm hoạt động là 954/19.965 ≈ 4,78%. Cả hai cách tập trung được nhiều nhãn hơn chọn ngẫu nhiên, nhưng ngay cả cách đếm tổng vẫn để 912/954 ngoài top 100. Chuyển sang K=200 thì đếm đầu vào lại nhỉnh hơn đếm tổng một nhãn. Nên chốt K theo năng lực xử lý, giữ cả hai đối chứng và kiểm tra trên giai đoạn mới. Chưa có căn cứ tự động hạ ưu tiên vụ thật.

**Phân rã theo thời điểm ghi trong dữ liệu.** Trong 29 dương của công thức có 11 trường hợp `fraudStep` từ 0 đến 100, 3 sau mốc 100 và 15 bằng −1. Trong 42 dương của đếm tổng, các số tương ứng là 16, 7 và 19. Trường này chưa được xác nhận là lúc ngân hàng biết nhãn. Do đó, không gọi 29 hay 42 là số vụ phát hiện đúng ngay thời điểm chấm.

### 4.3. Từ điểm xếp hạng đến hàng đợi có bị mất thông tin?

- CLI trả 5 điểm theo thứ tự `9988 (0,8711) → 9985 (0,8569) → 9993 (0,8475) → 9999 (0,8454) → 9986 (0,8372)`. Sau khi tiến trình CLI kết thúc, mở lại SQLite qua API, `GET /cases` trả `9985 → 9986 → 9988 → 9993 → 9999`. [Kho lưu trữ](src/fincrime/storage/postgres.py#L460) ưu tiên thời điểm tạo mới nhất, dùng ID khi bằng nhau. API trả điểm cao nhất của đồ thị trong danh sách. Cần tách điểm tài khoản gốc, điểm lân cận, thứ tự ưu tiên nghiệp vụ và hạn xử lý.
- [Luồng tạo hồ sơ](src/fincrime/cases/alert_bridge.py#L335) dùng hạt giống tài khoản, duyệt hai chiều tối đa 3 bước và 40 cạnh. Đếm trực tiếp kết quả của `generate_candidates` trong hai lần chạy cho thấy cả 10 lượt đều hết ngân sách cạnh. Đây là 10 lượt có lặp tài khoản, không đủ để ước lượng tỷ lệ cắt ngoài thực tế. [Đối tượng kết quả](src/fincrime/tracing/models.py) có trạng thái và lý do dừng. Phần tạo `CaseSnapshot` chỉ truyền danh sách ID cạnh, ID chứng cứ và thông tin hồ sơ. Cần đưa lý do dừng, từng bước, nhánh chưa xét và quy tắc chọn vào hồ sơ lưu lại.
- Ba mục chứng cứ gồm điểm tổng hợp, tóm tắt truy vết và ghi chú bối cảnh. [Ghi chú giảm nhẹ](src/fincrime/cases/alert_bridge.py#L419) được tạo theo mẫu, gắn độ tin cậy 0,80 và nhắc chưa xác minh KYC. Chưa có chứng từ xác nhận giao dịch hợp lệ. Số đối tác ở đây lấy từ số nút khác trong đồ thị con, có thể gồm nút nhiều bước và thiếu đối tác bị cắt. Cần tách “chưa rõ” khỏi “có căn cứ giảm nghi vấn”, phân biệt đối tác trực tiếp với nút đã nhìn thấy.
- Tiền tệ và loại chuyển tiền được suy từ tên nguồn, ngân hàng và tên chủ tài khoản có giá trị giả lập, trường độ tin cậy định danh cạnh gán 0,95. Giữ các giá trị này trong chế độ minh họa. Khi nối dữ liệu thật, chỉ dùng thuộc tính có nguồn hoặc trả trạng thái chưa biết.

## 5. Benchmark mô hình ngoại tuyến

### 5.1. Nguồn, nhãn và phạm vi suy luận

**Đã đo lại từ tệp nén.** SHA-256 cả ba gói khớp [cấu hình](configs/research/dataset-audit.json). Đã đối chiếu nhãn và cả 5 đặc trưng của 20.000 dòng tài khoản mỗi gói với phép tổng hợp độc lập từ CSV, gồm cả tài khoản cô lập. Các bản ghi trùng cả bốn trường vẫn được giữ vì không có mã giao dịch gốc đủ mạnh để kết luận trùng bút toán.

| Kịch bản AMLSim | Giao dịch | Dòng trùng sau lần đầu | Nhãn dương / 20.000 | Trong đó `fraudStep=-1` | ID hoạt động ở cả hai phía mốc 100 |
|---|---:|---:|---:|---:|---:|
| Nhiều nguồn chuyển vào (fan-in) | 118.250 | 254 | 954 (4,77%) | 478 | 16.171 |
| Vòng chuyển tiền (cycle) | 117.805 | 1.420 | 945 (4,73% làm tròn) | 482 | 16.173 |
| Kết hợp | 120.558 | 1.684 | 1.804 (9,02%) | 906 | 16.308 |

Ba gói chứa **356.613 dòng giao dịch vật lý**. Ở gói kết hợp, `metadata.txt` ghi 1.803, còn `nodes.csv` có 1.804 dòng dương. Bảng dùng số dòng `isFraud=1` trong `nodes.csv` và giữ nguyên sai khác để đối soát. Ba gói dùng chung nền mô phỏng. Ví dụ, báo cáo cục bộ `cross-source-overlap.json` ghi fan-in và cycle có 20.000 mã gốc trùng và 5.791 bộ giao dịch phân biệt trùng. Không cộng thành 60.000 khách hàng độc lập. Khoảng một nửa nhãn dương có `fraudStep=-1`, chưa rõ thời điểm biết nhãn. [Manifest fan-in](data/manifests/amlsim-20k-fanin200.json) chỉ cho phép đánh giá giới hạn ở tài khoản và đồ thị. Một tài khoản có nhãn cuối kỳ không làm mọi giao dịch của nó trở thành giao dịch rửa tiền.

### 5.2. Đối chứng trên đúng cùng tập kiểm tra

[Quy trình huấn luyện](research/train_baseline.py#L55) lấy đặc trưng **cuối kỳ** về số lượt vào, số lượt ra, tiền vào, tiền ra và tỷ lệ chuyển tiếp. Tách tài khoản ngẫu nhiên phân tầng với seed 42 thành 12.000 huấn luyện, 3.000 xác thực, 2.000 hiệu chỉnh và 3.000 kiểm tra. Hai mô hình dùng trọng số cân bằng lớp và hiệu chỉnh đẳng điệu (isotonic) trên nhóm 2.000. Lượt so sánh dùng seed mô hình 11. Áp dụng riêng cho từng gói, huấn luyện lại trên chính gói đó.

**Đối chứng bổ sung của lần rà soát.** Tính công thức từ toàn bộ ảnh chụp cuối kỳ như một đồ thị dùng chung, sau đó giới hạn xếp hạng vào đúng 3.000 tài khoản kiểm tra. Mọi phương pháp dùng sắp xếp ổn định theo thứ tự tập kiểm tra khi bằng điểm, theo [mã đánh giá](src/fincrime/evaluation/detection.py). Đối chứng này khác đường CLI ở mục 4 về thời gian, tập ứng viên và xử lý đồng điểm.

| Gói / dương trong 3.000 | Phương pháp | Dương trong top 50 / 100 / 200 | P@100 | R@100 | AP | Brier |
|---|---|---:|---:|---:|---:|---:|
| Fan-in / 143 | Công thức tạo hồ sơ | 8 / 15 / 28 | 15% | 10,49% | 0,1136 | — |
| | Đếm tổng | 13 / 28 / 45 | 28% | 19,58% | 0,1786 | — |
| | Đếm vào | 12 / 33 / 41 | 33% | 23,08% | 0,1643 | — |
| | Hồi quy logistic | 20 / 35 / 58 | 35% | 24,48% | 0,2273 | 0,0410 |
| | LightGBM | 41 / 56 / 74 | 56% | 39,16% | 0,4406 | 0,0326 |
| Cycle / 142 | Công thức tạo hồ sơ | 14 / 20 / 32 | 20% | 14,08% | 0,1451 | — |
| | Đếm tổng | 20 / 32 / 52 | 32% | 22,54% | 0,2431 | — |
| | Đếm vào | 16 / 27 / 44 | 27% | 19,01% | 0,2086 | — |
| | Hồi quy logistic | 32 / 52 / 80 | 52% | 36,62% | 0,4074 | 0,0341 |
| | LightGBM | 43 / 68 / 85 | 68% | 47,89% | 0,5350 | 0,0288 |
| Kết hợp / 271 | Công thức tạo hồ sơ | 15 / 26 / 53 | 26% | 9,59% | 0,1876 | — |
| | Đếm tổng | 24 / 37 / 73 | 37% | 13,65% | 0,2966 | — |
| | Đếm vào | 23 / 40 / 71 | 40% | 14,76% | 0,2648 | — |
| | Hồi quy logistic | 38 / 66 / 111 | 66% | 24,35% | 0,4348 | 0,0626 |
| | LightGBM | 50 / 92 / 142 | 92% | 33,95% | 0,6015 | 0,0503 |

P@100 là số nhãn dương trong 100 vị trí đầu chia 100. R@100 lấy cùng tử số chia toàn bộ dương trong tập kiểm tra. AP là trung bình precision theo các bước tăng recall bằng `average_precision_score`, trường `pr_auc` trong mã. Brier là sai số bình phương trung bình của xác suất, càng thấp càng tốt. Dấu “—” dành cho điểm chưa được diễn giải thành xác suất.

**Diễn giải.** Trên fan-in, LightGBM mang thêm 21 nhãn so với logistic và 23 so với đếm vào ở cùng 100 lượt. Ma trận tại điểm cắt gồm 56 dương được chọn, 44 âm được chọn, 87 dương ngoài danh sách và 2.813 âm ngoài danh sách. Với gói kết hợp, 92% precision vẫn bỏ ngoài 179/271 nhãn dương. Tỷ lệ nền cũng cao hơn. Không so sánh trực tiếp 56/100 của bảng này với 29/100 ở mục 4 để hứa hẹn mức tăng khi triển khai.

### 5.3. Độ ổn định, sai lệch và điều có thể bác bỏ kết quả

**Đã tái lập.** Chạy lại `train_and_evaluate_baselines` trên fan-in với 11, 23, 37, 53, 71 cho kết quả từng seed trùng bản `artifacts/baseline-001/evaluation.json` trên máy. P@100 không đổi qua năm seed mô hình. [Hàm quyết định nâng cấp](src/fincrime/training/gates.py) lấy mẫu lại năm chênh lệch. Đây là hàm riêng, `train_baseline.py` không gọi hàm đó và chỉ báo chênh lệch trung bình với logistic. Mẫu lặp trên cùng tập kiểm tra không đo được biến động theo kỳ, ngân hàng hoặc mạng tài khoản.

**Kiểm tra độ nhạy bổ sung sau khi đã xem kết quả.** Giữ seed mô hình 11, thay seed chia tài khoản lần lượt 42, 43, 44, 45, 46. Mỗi ô là số nhãn dương trong top 100 theo đúng thứ tự ấy. Các lần chia có giao nhau. Đây là mô tả biến động, chưa phải khoảng tin cậy.

| Gói | Đếm tổng | Đếm vào | Logistic | LightGBM |
|---|---|---|---|---|
| Fan-in | 28, 22, 25, 21, 30 | 33, 30, 29, 33, 31 | 35, 35, 36, 36, 43 | 56, 68, 75, 66, 60 |
| Cycle | 32, 24, 29, 32, 34 | 27, 27, 29, 30, 31 | 52, 44, 52, 55, 57 | 68, 60, 60, 68, 66 |
| Kết hợp | 37, 40, 39, 56, 45 | 40, 47, 38, 54, 47 | 66, 61, 63, 72, 64 | 92, 96, 91, 95, 94 |

- **Đồng điểm có tác động.** Trên fan-in, LightGBM sau hiệu chỉnh có 81 tài khoản trên ngưỡng và 93 tài khoản đồng điểm tranh 19 vị trí. Nhóm trên có 54 dương, nhóm đồng điểm có 15. Đổi khóa phụ sang mã tài khoản tăng dần đưa kết quả từ 56 lên 58. Với logistic trên cycle, thay đổi cùng cách đưa 52 lên 63. Cần chốt quy tắc trước khi mở tập kiểm tra mới. Trên fan-in, AP của LightGBM trước hiệu chỉnh là 0,4764, sau hiệu chỉnh là 0,4406. Nên đánh giá riêng điểm dùng xếp hạng và xác suất hiển thị.
- **Giả thuyết và phép thử cũ chưa khớp.** [Cấu hình](configs/research/baseline.json) ghi so với luật, chứa ba chuỗi băm mẫu lặp a/b/c. Mã huấn luyện báo chênh lệch với logistic và băm thống kê kích thước, số dương từng tập. Cần đóng dấu cả danh sách ID từng tập, thứ tự, kỳ, thời điểm có nhãn và mã biến đổi. Các bước trạng thái tới `FROZEN` được gọi trước vòng huấn luyện. Cần kiểm tra hiện vật thực có ở mỗi bước.
- **Giới hạn quan trọng nhất.** Các tài khoản được chia sau khi tính đặc trưng trên đồ thị chung cuối kỳ. Chưa trả lời được “tại thời điểm cảnh báo, dùng dữ liệu đã biết thì kết quả ra sao?”. Tập xác thực được chia ra nhưng không thấy tham gia chọn cấu hình trong vòng huấn luyện này. Trạng thái hiện vật là `UNADMITTED_EXPLORATORY_ONLY` và `release_eligible=false`. Giữ nguyên phán quyết đó.
- **Ưu tiên tiếp theo.** Đưa đếm tổng, đếm vào, luật ngân hàng và LightGBM vào cùng một bản phát lại theo thời điểm. Chỉ nghiên cứu GNN nếu còn khoảng thiếu có thể đo sau khi thêm đặc trưng cửa sổ thời gian và số đối tác phân biệt.

## 6. Truy vết, hồ sơ, AI và khả năng vận hành

### 6.1. Cái gì đã được kiểm tra và cái gì vẫn thiếu?

| Phép thử chạy lại | Kết quả quan sát | Kết luận có giới hạn |
|---|---|---|
| [Thử thứ tự thời gian](research/dataset_consumption.py#L404) với A → B lúc 10 giờ, B → C lúc 9 giờ | Chỉ trả e1, loại e2 với `TEMPORAL_ORDER_VIOLATION` | Lỗi cũ không tái hiện ở tình huống này. [Mã truy vết](src/fincrime/tracing/candidates.py) đánh dấu cùng thời điểm là chưa biết thứ tự. Thứ tự thời gian chưa đủ chứng minh quan hệ nhân quả |
| [Bộ hồ sơ mẫu](data/manifests/eval_corpus_gold_cases.json) qua `audit_corpus` | 10 hồ sơ, 13 chứng cứ, nạp đúng 11/11 cạnh, không lệch tập ID | Đã khắc phục đường nạp rỗng trong phép thử này. Chưa có bộ chuẩn độc lập trên dòng tiền thật |
| Kiểm tra trợ lý cùng bộ mẫu | 10/10 khớp trạng thái dự kiến trong kênh giả lập. Có 3 lần sinh giả thuyết, 3 đầu ra không hợp lệ, 3 lần không khả dụng và 1 lần thiếu chứng cứ. 9/9 lượt trích dẫn thuộc hồ sơ, 5/5 nhận định có ID hợp lệ | [Mã chấm](src/fincrime/agent/evaluation.py#L523) kiểm tra ID. Chỉ số 0,40 gộp 3 lần không khả dụng và 1 lần thiếu chứng cứ. Riêng `claim-gold-01-1` được [ghi chú](research/dataset_consumption.py) là chưa đủ căn cứ dù ID hợp lệ. Chưa đo chất lượng nội dung, chi phí hay sai sót với DeepSeek thật |
| [Hàm đánh giá truy vết](src/fincrime/evaluation/tracing.py#L18) với một cạnh chuẩn liên quan a và đầu ra [a, a] | `relevant_recall=2.0`. Trường hợp danh sách rỗng, chỉ có nhãn chưa biết, trả ba số 0 | Hàm đếm cả ID lặp. Phải từ chối ID lặp hoặc chuẩn hóa tập và báo rõ mẫu số rỗng. Đây là phép thử trực tiếp hàm đo, chưa thấy đường sinh ứng viên trả trùng |
| [Xếp hạng cạnh](src/fincrime/tracing/rankers.py) | Bỏ `UNKNOWN` khỏi huấn luyện, truyền `group=[known_count]`. Luồng tạo hồ sơ gọi bộ sinh ứng viên trực tiếp | Khi huấn luyện nhiều truy vấn cùng nhau phải tách nhóm theo hồ sơ hoặc hạt giống. Chưa có kết quả xếp hạng cạnh đủ điều kiện công bố |

**Thử nghiệm về khả năng tái dựng.** Dùng hai cơ sở SQLite mới, mỗi cơ sở có A → B → C cách nhau một giờ, cùng mã cạnh `r0`, `r1`, cùng nguồn `sim-vnd` và thời điểm chốt. Lần đầu mỗi cạnh 100.000 đồng, lần sau 200.000 đồng. Cả hai chọn B. Tổng hai cạnh lần lượt là 200.000 và 400.000 đồng. Mã toàn vẹn của chứng cứ dẫn xuất đổi từ `28b7444c…` sang `d760b224…`, trong khi `snapshot_hash` cả hai cùng là `a73481ddd2e9d2a10717dbc9bff1e81f7478078292b2b202ecf1fa2e1ec5056c`. Khi nạp bản thay đổi vào **cùng** cơ sở đầu, kho từ chối vì nút A có nội dung khác.

[CaseSnapshot](src/fincrime/cases/models.py#L52) băm các mã tham chiếu và thông tin định danh của bản chụp. Kết quả trên phù hợp với cách chọn dữ liệu đầu vào cho hàm băm. Không có bằng chứng về va chạm SHA-256. Nếu dùng một mã để đối soát giữa hai hệ thống, cần gắn thêm băm nội dung cạnh, chứng cứ, dữ liệu nguồn, phiên bản luật hoặc mô hình, thời điểm quan sát và chính sách phân bổ. Mỗi lần sửa phải tạo phiên bản mới, giữ quan hệ với bản trước và diễn tập tái dựng từ bản sao lưu.

### 6.2. Tốc độ và chi phí truy vấn

**Điều kiện đo cục bộ.** Windows, AMD Ryzen 5 7535HS, Python 3.12.10, Polars 1.44.1, scikit-learn 1.9.0, LightGBM 4.7.0. Môi trường tạm theo `uv.lock`, `OMP_NUM_THREADS=2`, `POLARS_MAX_THREADS=2`, `OPENBLAS_NUM_THREADS=1`. Máy dùng chung có tác vụ nền. SQLite mới với 5 hồ sơ mặc định, không thêm mẫu giao diện, tắt mô hình bên ngoài. Dùng FastAPI TestClient trong tiến trình, một yêu cầu tại một thời điểm, một lần làm nóng rồi 50 lần mỗi tuyến, phân vị tuyến tính. Đếm SQL trong lượt riêng bằng sự kiện `before_cursor_execute` của SQLAlchemy.

| API | Trung vị (ms) | p95 (ms) | Lớn nhất (ms) | SELECT trong một yêu cầu |
|---|---:|---:|---:|---:|
| `GET /cases` trả 5 hồ sơ | 225,35 | 392,59 | 445,60 | 219 khi `limit=5` |
| `GET /cases/{id}/workbench` tài khoản 9988 | 67,06 | 147,01 | 205,56 | 43 |
| `GET /cases/{id}/sar` cùng hồ sơ | 14,07 | 29,31 | 38,74 | 6 |

`limit=1` đo 46 SELECT, thêm lọc `UNREVIEWED` đo 54. [API danh sách](apps/case_api/main.py#L483) nạp các hồ sơ, lọc rồi tính thông tin cho từng hồ sơ. [Tầng lưu trữ](src/fincrime/storage/postgres.py#L460) sắp xếp trong Python. **Việc cần làm trước khi tăng tải** là phân trang và lọc tại cơ sở dữ liệu, lấy phản hồi mới nhất và thống kê theo lô, lưu tổng hợp theo phiên bản. Kiểm tra cùng kết quả, kể cả đồng thời ghim và phản hồi. Đếm lại số truy vấn theo kích thước trang. Chưa có phép đo người dùng đồng thời, mạng, trình duyệt, xác thực doanh nghiệp hoặc máy chủ PostgreSQL dưới tải.

**Kiểm tra tuyên bố tốc độ.** Với 5.000 sự kiện đầu từ tập đủ đến tick 100, sắp theo thời gian rồi ID cạnh chuỗi, tạo sẵn đối tượng, gọi [`ingest`](src/fincrime/streaming/scoring.py#L371) từng dòng từ trạng thái rỗng. Sau một lượt làm nóng, năm lượt lần lượt là 16.790, 17.421, 11.112, 27.875 và 24.396 sự kiện/giây. Trung vị **17.421**. Chưa tái lập mức trên 38.000 của README trong phép đo này. Chưa biết hai điều kiện chạy có tương đương hay không. Phép đo loại trừ đọc tệp, lấy đặc trưng, suy luận, Kafka, ghi bền và API. Không suy ra độ phức tạp tiệm cận từ năm lần chạy.

Mốc p95 dưới 500 ms của đặc tả là **chấm điểm tăng dần**. Cả thời gian đọc hồ sơ và số sự kiện/giây bên trên đều không đánh giá được mốc đó. Cần đo từ lúc nhận sự kiện hợp lệ đến khi điểm và biên nhận được ghi bền, ghi riêng thời gian đợi, xử lý và chậm do nguồn dữ liệu. Nên báo p50/p95/p99, độ trễ hàng đợi, bộ nhớ đỉnh, số lần phát lại, tỷ lệ lỗi và chi phí trên một triệu sự kiện ở tải thường và tải đỉnh.

### 6.3. Kiểm thử có thể chạy lại

- Không cài nhóm `graph`, ngay cả khi bỏ tệp kiểm thử GraphSAGE, hai tệp kiểm thử huấn luyện vẫn lỗi nạp `ModuleNotFoundError: No module named 'torch'`. [Gói training](src/fincrime/training/__init__.py#L17) nhập GraphSAGE ngay khi nạp. Đây là bằng chứng cần tách phụ thuộc nếu giữ mô hình bảng.
- Có đủ nhóm thư viện, khi đặt `DATABASE_URL=sqlite:///:memory:`, một bài mong đợi 503 nhận 404. [Hàm tạo ứng dụng](apps/case_api/main.py#L338) chọn nhánh có kho dữ liệu nếu URL tồn tại. Bỏ biến trong tiến trình thử để khớp điều kiện [bài kiểm tra không có kho](tests/api/test_canvas_api.py#L100). Không sửa bài kiểm thử.
- Lượt toàn bộ Python không đặt `TEST_DATABASE_URL` cho kết quả **639 đạt, 9 bỏ qua, 8 cảnh báo**. Sau đó dùng PostgreSQL 17.12 trong Docker tạm, chạy [kiểm thử API canvas](tests/api/test_canvas_api.py) và [kho PostgreSQL](tests/cases/test_postgres_canvas.py) được **12 đạt, 19 cảnh báo**. Đối chiếu hai tệp JUnit theo lớp và tên bài, 9 bài bỏ qua đều đã chạy đạt, 3 bài lặp. Tổng cộng **648 bài khác nhau có kết quả đạt** qua hai lượt. Chưa đo độ phủ dòng mã, chưa chạy bộ giao diện hay kiểm thử phục hồi production.

**Kết luận kỹ thuật.** Bằng chứng mạnh nhất hiện nay là khả năng chạy cục bộ, tạo hồ sơ và kiểm nghiệm một số bất biến. Độ chính xác truy vết, mức tiết kiệm công sức và độ ổn định vận hành ở ngân hàng vẫn cần chứng minh riêng.

## 7. Đối chiếu phương pháp và giải pháp công khai đến 16/12/2026

Ba câu hỏi cần tách riêng khi đọc số liệu ngoài dự án. Họ đo trên tài khoản, giao dịch hay hồ sơ? Họ có nhìn thấy nhiều ngân hàng hơn ta không? Đích đánh giá là nhãn mô phỏng, quyết định báo cáo của điều tra viên hay hành vi phạm tội đã xác minh?

### 7.1. Những gì đã có trên thị trường

| Đối chứng và loại nguồn | Họ làm gì, kết quả nào được công bố? | Hàm ý cho dự án |
|---|---|---|
| Quy trình hiện có của đối tác dự kiến | Luật giám sát → truy vấn sổ cái → rà KYC và lịch sử → điền biểu mẫu → kiểm soát viên. Đây là đối chứng đề xuất, thời gian thực tế chưa biết | Đo cả quy trình hiện trạng và bản SQL tối ưu có mẫu tự điền. Nếu chỉ thắng quy trình chậm do thao tác sao chép, chưa chứng minh cần đồ thị |
| [HSBC và Google Cloud, 2023](https://cloud.google.com/blog/topics/financial-services/how-hsbc-fights-money-launderers-with-artificial-intelligence) | HSBC công bố phát hiện lượng hoạt động đáng ngờ gấp 2–4 lần, số cảnh báo giảm 60%. So sánh 12 tháng trước và sau triển khai, có xử lý mùa vụ và bỏ tháng đầu sau triển khai | Bằng chứng triển khai do đơn vị tham gia công bố, chịu ảnh hưởng của thay đổi vận hành. 60% là số cảnh báo, không phải mức giảm tỷ lệ bỏ sót hay công sức trên mỗi hồ sơ |
| [Quantexa Investigations](https://www.quantexa.com/solutions/intelligence-led-investigations/) | Hợp nhất dữ liệu, điều tra mạng lưới, tương tác với đồ thị, quản lý hồ sơ và báo cáo | Đối thủ trực tiếp về chức năng. Kiểm tra khả năng tích hợp, tiếng Việt, giải thích từng dòng và tổng chi phí trên cùng bộ hồ sơ trước khi quyết định mua hay tự làm |
| [AWS Quick và Snowflake Cortex AI, 2026](https://aws.amazon.com/blogs/machine-learning/automate-aml-alert-triage-with-amazon-quick-and-snowflake-cortex-ai/) | Hướng dẫn tham chiếu lấy ID cảnh báo, tập hợp bối cảnh, chính sách, tiền sử và sinh bản nháp đề xuất | Tương đồng trực tiếp với hướng trợ lý. Cần thử bản mẫu xác định trước khi trả phí tạo văn bản. Thời gian mô tả trong bài hướng dẫn chưa phải số đo ở Việt Nam |
| [ABN AMRO và Microsoft, 23/09/2026](https://www.microsoft.com/en/customers/story/27383-abn-amro-microsoft-fabric) | Bộ phận phát hiện tội phạm tài chính công bố thời gian truy vấn từ 20–30 giây xuống 2–3 giây và chi phí phân tích giảm 75% sau hợp nhất hạ tầng | Nên đo riêng thời gian truy xuất. Tốc độ truy vấn tăng không đồng nghĩa thời gian duyệt toàn hồ sơ giảm tương ứng |
| [SIMO tại Việt Nam, Thời báo Ngân hàng 08/12/2026](https://thoibaonganhang.vn/can-trong-lua-dao-thanh-toan-so-dip-cuoi-nam-191803.html) | Hơn 9,6 triệu lượt cảnh báo đến 11/11/2026. Bài viết cũng nêu kế hoạch phối hợp truy vết và ngăn chặn khẩn cấp dòng tiền | Chứng minh có hạ tầng phòng ngừa gian lận. Số lượt cảnh báo khách hàng không thể dùng làm số hồ sơ AML cần xử lý, quy mô khách hàng tiềm năng hay doanh thu |

**Quy tắc mua hay tự làm.** Yêu cầu nhà cung cấp hiện tại, nhóm SQL nội bộ và nhóm dự án xử lý cùng một tập hồ sơ đã ẩn danh hợp lệ. So thời gian nối dữ liệu, tỷ lệ trường có nguồn, số lần sửa, quyền chạy trong hạ tầng ngân hàng, phí ba năm gồm cả bảo trì và khả năng xuất lại dữ liệu khi ngừng hợp đồng. Nếu công cụ sẵn có làm được với chi phí thấp hơn, có thể chỉ phát triển bộ nối, kiểm tra chứng cứ và bộ đo độc lập.

### 7.2. Đối chứng định lượng từ công trình kỹ thuật

| Nguồn | Dữ liệu và chỉ số công bố | Giới hạn khi so với repo |
|---|---|---|
| [Anti-Money Laundering Alert Optimization, §3](https://arxiv.org/pdf/2112.07508#page=3) | Khoảng 500.000 giao dịch đã bị cảnh báo, 400.000 tài khoản, khoảng một năm ở một ngân hàng. Dương dưới 3% trong nhóm cảnh báo. Đặc trưng bậc lân cận tăng recall 11,6 điểm phần trăm tại FPR 20% so với mô hình cơ sở. Kết hợp với GuiltyWalker trong điều kiện nhãn sẵn có tăng 15,5 điểm | Nhãn suy từ giao dịch có trong báo cáo SAR theo tài khoản-ngày. Khi nhãn đến trễ lợi ích thay đổi. Gần với bài toán ưu tiên cảnh báo hơn dữ liệu toàn dân số của repo |
| [Altman và cộng sự, AMLworld, bảng 2](https://arxiv.org/pdf/2306.16424#page=9) | Chia theo thời gian 60/20/20. F1 lớp thiểu số trên HI-Small / LI-Small lần lượt là 62,86% / 20,83% với đặc trưng đồ thị và LightGBM, 63,23% / 27,30% với XGBoost, 56,77% / 16,45% với PNA | Phân loại giao dịch mô phỏng. Cùng họ phương pháp có thể đổi thứ hạng theo tỷ lệ nền. Không xếp chung F1 giao dịch với P@100 tài khoản |
| [Provably Powerful Graph Neural Networks for Directed Multigraphs, trang 7](https://arxiv.org/pdf/2306.11586#page=7) | Multi-PNA+EU báo cáo F1 lớp thiểu số 68,16% / 33,07% trên hai tập Small tương ứng. Kết hợp biểu diễn đa cạnh và cập nhật cạnh | Gợi ý đối chứng nghiên cứu sau khi có nhãn đúng đơn vị. Không lấy kết quả này làm số của GraphSAGE trong dự án |
| [BIS Project Aurora, giai đoạn 1](https://www.bis.org/project/aurora) | Mô phỏng phân tích phối hợp giữa tổ chức. Mức tốt nhất phát hiện tới gấp 3 lần các sơ đồ rửa tiền phức tạp và giảm tới 80% dương giả so với tiếp cận riêng lẻ dựa trên luật | Quyền nhìn dữ liệu khác căn bản. Không thể giả định một ngân hàng đơn lẻ được nhìn toàn mạng |
| [BIS và Bank of England, Hertha, 2025](https://www.bis.org/publications/project-hertha-identifying-financial-crime-patterns-real-time-retail-payment-systems) | 1,8 triệu tài khoản, 308 triệu giao dịch mô phỏng. Tín hiệu bổ sung từ hệ thống thanh toán giúp tìm thêm 12% tài khoản bất hợp pháp, cải thiện 26% ở hành vi chưa thấy | Phép thử đúng cho repo là so cùng mô hình khi có và khi che phần ngoài ngân hàng. 12% là mức cải thiện tương đối được báo cáo |
| [AusAML / AMLBench, thẻ dữ liệu](https://huggingface.co/datasets/DVK2026/AMLBench) | Tác giả mô tả 4 ngân hàng giả lập Úc, 50.000 khách hàng chính, 112.620 tài khoản, 35.554.888 giao dịch trong 7 tháng. Thẻ ghi CC BY 4.0 | Ưu tiên tạo lát nhỏ có phiên bản, kiểm tra điều khoản từng tệp và sơ đồ nhãn trước khi thử. Chưa tải và đo bộ này. Không coi nhãn kịch bản mặc nhiên là nhãn truy vết từng cạnh |
| [AMLworld-Compact, bản thảo 10/2026](https://arxiv.org/abs/2610.13627) | Thử bảy mô hình ngôn ngữ trọng số mở. Kiểm tra 1.000 đầu ra HI-Small cho thấy 56,2% phán đoán sai vẫn vượt qua kiểm tra từ vựng | Kiểm tra trích dẫn cần đi kèm xác minh thực thể, tiền, thời gian và chiều chuyển. Thí nghiệm phân loại khác với bài toán viết hồ sơ và chưa đánh giá nhà cung cấp của repo |

**Các hướng cần theo dõi.** [Pricing Cross-Bank Context, bản thảo 10/2026](https://arxiv.org/abs/2610.35996) khảo sát sáu kiến trúc và tới 32 vùng dữ liệu, gợi ý khai thác tốt trường đối tác nhìn thấy tại chỗ trước khi xin thêm dữ liệu. [FlowShield, bản thảo 08/2026](https://arxiv.org/abs/2608.17355) và [TRacer](https://doi.org/10.1109/TIFS.2023.3266162) là ví dụ truy dòng trên chuỗi khối. Dữ liệu sổ cái và đối tượng đánh giá khác ngân hàng. Không chuyển tỷ lệ thành công của chúng sang đề án này. [Học đồ thị theo nhóm](https://doi.org/10.1109/TKDE.2023.3272396) là hướng tham khảo nếu sau này có nhãn nhóm độc lập.

**Giới hạn khảo sát.** Đây là rà soát chọn lọc cho quyết định sản phẩm. Truy vấn học thuật ban đầu dùng “anti-money laundering transaction graph illicit fund tracing” từ 2023 đến 16/12/2026, giới hạn hai bản ghi mỗi nguồn để tìm đầu mối. arXiv, OpenAlex, Crossref mỗi nguồn trả hai kết quả, không trùng. Semantic Scholar trả HTTP 429, DBLP lỗi đọc phản hồi, thiếu thư viện OpenReview, CLI cục bộ không hỗ trợ xuất JSON theo hướng dẫn. Đã bổ sung tìm kiếm web, đọc trực tiếp báo cáo, bảng kết quả, bản thảo và văn bản pháp quy. Hai đầu mối chỉ có siêu dữ liệu [SSRN](https://doi.org/10.2139/ssrn.7454281) và [IC3K](https://doi.org/10.5220/0013071700003837) không được dùng để suy ra hiệu quả. Các báo cáo nhà cung cấp cần kiểm chứng độc lập. Không có bảng xếp hạng chung đáng tin cậy giữa các nguồn này.

## 8. Khoảng cách từ thử nghiệm đến vận hành tại Việt Nam

### 8.1. Nghĩa vụ cần ánh xạ vào luồng làm việc

Phạm vi dưới đây là các điểm kiểm tra cho thiết kế ngân hàng ở Việt Nam tại ngày rà soát. Pháp chế và bộ phận AML của tổ chức phải xác nhận áp dụng theo loại hình, quy trình tiếp nhận và văn bản đang có hiệu lực trước khi dùng thật.

| Căn cứ | Hàm ý thiết kế và điều cần nghiệm thu |
|---|---|
| [Luật 14/2022/QH15, Điều 37](https://vbpl.moj.gov.vn/nganhangnhanuoc/Pages/vbpq-toanvan.aspx?ItemID=157721) và [Luật sửa đổi 23/2026/QH16, hiệu lực 01/12/2026](https://vanban.chinhphu.vn/?docid=219491&pageid=27160&typegroupid=3) | Lưu riêng giờ phát sinh giao dịch và giờ phát hiện. Khoản 2 Điều 37 quy định 03 ngày làm việc từ ngày phát sinh hoặc 01 ngày làm việc từ ngày phát hiện giao dịch đáng ngờ. Trường hợp giao dịch đáng ngờ do khách hàng yêu cầu có dấu hiệu liên quan đến tội phạm, khoản 3 yêu cầu báo cáo cơ quan có thẩm quyền và NHNN trong 24 giờ từ thời điểm phát hiện. Kiểm thử lịch nghỉ, múi giờ, tuyến khẩn và chuyển cấp khi hệ thống lỗi |
| [Điều 26 sau sửa đổi, Công báo](https://congbaocdn.chinhphu.vn/180507251028987904/2026/9/22/470457-1789728200_v1_1790039297_signed.pdf) | Lưu căn cứ nghi ngờ từ thông tin khách hàng và giao dịch, dấu hiệu liên quan, lý giải của chuyên viên và quyết định duyệt. Điểm mô hình đứng riêng không xác lập nghĩa vụ báo cáo |
| [Thông tư 27/2025/TT-NHNN](https://vanban.chinhphu.vn/?docid=215394&pageid=27160) được sửa bởi [Thông tư 58/2026/TT-NHNN, Điều 3, 5, 7](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/12/58-nhnn.signed.pdf) từ 01/12/2026 | Cập nhật mẫu Phụ lục III. Phân biệt kênh dữ liệu điện tử và mẫu giấy khi không kết nối được hệ thống của Cục, tách luồng cơ quan khác theo khoản 3 Điều 37. Không loại giao dịch chỉ vì giá trị nhỏ hoặc chưa hoàn thành. [Đầu ra Markdown hiện có](apps/case_api/sar.py) chỉ nên là bản nháp nội bộ. Chưa có bằng chứng gửi đúng kênh và nhận xác nhận |
| [Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15](https://vanban.chinhphu.vn/?docid=214590&pageid=27160) và [Nghị định 356/2025/NĐ-CP](https://vbpl.moj.gov.vn/bocongan/Pages/vbpq-thuoctinh.aspx?ItemID=187276) | Lập danh mục trường, căn cứ và mục đích xử lý, người nhận, hạn lưu, phạm vi truy cập, đánh giá tác động và điều kiện chuyển dữ liệu nếu áp dụng. Trước khi được duyệt, không đưa dữ liệu khách hàng vào dịch vụ AI bên ngoài, nhật ký thử nghiệm hoặc môi trường cá nhân |

Các đồng hồ nghiệp vụ phải tiếp tục chạy kể cả khi thiếu dữ liệu, vượt ngân sách đồ thị hoặc nhà cung cấp AI lỗi. Đề xuất hiển thị hạn sớm để cảnh báo, giữ đủ từng mốc và lưu quy tắc pháp chế phê duyệt. Không để hàng đợi top K làm mất trường hợp bắt buộc rà soát.

### 8.2. Thứ tự xử lý các điểm nghẽn

| Ưu tiên và người chịu trách nhiệm | Thay đổi đề xuất | Phép thử để chấp nhận |
|---|---|---|
| P0 · Chủ dữ liệu | Bộ nối chỉ đọc nhận ID giao dịch gốc, ID lần sửa, nguồn, giờ sự kiện, giờ dữ liệu khả dụng, trạng thái hạch toán, đơn vị tiền, số dư, lịch sử KYC có thời hạn. Tách dữ liệu giả khỏi thật | Đối soát số dòng, tổng theo tiền tệ và trạng thái với nguồn. Thử giao dịch đến muộn, đảo bút toán, giao dịch hợp lệ trùng giá trị và thiếu số dư. Mọi dòng được nhận hoặc cách ly có lý do |
| P0 · Nhóm nền tảng | Khóa giao dịch theo nguồn và ID ổn định, không dùng vị trí dòng sau lọc. Lưu ảnh chụp có phiên bản, băm nội dung và mã cấu hình. Dùng số nguyên theo đơn vị nhỏ nhất hoặc decimal theo tiền tệ | Đảo thứ tự tệp và chạy lại cho cùng kết quả sau chuẩn hóa. Sửa số tiền làm đổi băm nội dung, truy được bản cũ. Phát lại không tạo hồ sơ trùng |
| P0 · Nghiệp vụ AML | Tách dấu hiệu, giả thuyết, phản chứng, mức chưa biết. Lưu thời điểm chốt, lý do dừng, căn cứ, người lập, người phê duyệt và dấu vết xuất | Ngân hàng ngoài tầm nhìn, đường cùng thời điểm, trung gian có số dư sẵn và đơn vị thu hộ hợp pháp đều được xử lý đúng theo bộ ca chuẩn |
| P0 · Quản trị truy cập và pháp chế | [Cấu hình xác thực](apps/case_api/auth.py) hỗ trợ token và chế độ tùy chọn. Khi vận hành cần danh tính doanh nghiệp, quyền theo tổ chức, vai trò và hồ sơ, tách người lập và người duyệt, nhật ký truy cập và xuất, mã hóa, quản lý khóa | Có ma trận quyền đã duyệt, kiểm tra cách ly theo vai trò, thu hồi quyền, đối soát nhật ký và chính sách lưu giữ. Chưa đạt thì tiếp tục dữ liệu mô phỏng |
| P0 · Vận hành | Giữ quy trình hiện tại làm đường dự phòng. Quy định ai xử lý cảnh báo tồn, trạng thái chờ và thông báo nguồn lỗi, có sổ giao nhận | Diễn tập dừng tác vụ giữa lô, phát lại cùng dữ liệu, trễ một nguồn, khôi phục từ sao lưu và đối soát hồ sơ. Không mất cảnh báo, quyết định đã ghi hay mốc hạn |
| P1 · API và dữ liệu | Giải quyết số truy vấn ở mục 6.2. Phân vùng theo thời gian, chỉ mục hai đầu giao dịch và giờ, chỉ lấy vùng lân cận cần thiết. Giới hạn công việc theo hồ sơ | Phát lại ngày cao điểm với tài khoản trung tâm, kiểm tra phân trang ổn định khi có người cùng sửa. Đo tải bằng PostgreSQL, báo rõ độ trễ từng chặng và tỷ lệ cắt |
| P1 · Quản trị mô hình | Lưu phiên bản đặc trưng, mô hình, hiệu chỉnh, ngưỡng và quyết định nâng cấp. Phân tích theo phân khúc và độ trễ nhãn. Chạy song song, có công tắc quay về luật | Mô hình lỗi hoặc dữ liệu lệch vẫn có danh sách bắt buộc. Khôi phục phiên bản trước và tái lập được cùng đầu vào, điểm, thứ tự và lý do |
| P2 · Nhóm AI và nghiên cứu | Chỉ thử sinh tóm tắt sau khi bản mẫu đã được đo. Xác minh từng con số, chủ thể, chiều chuyển, mốc giờ, câu phủ định, tham chiếu và phản chứng | So mù với mẫu cố định, ghi tỷ lệ sai trọng yếu, số lần sửa, thời gian và chi phí. Tắt AI vẫn hoàn tất duyệt. Không cho mô hình quyết định báo cáo hoặc phong tỏa |

**Kiến trúc thử tối thiểu.** Nguồn chỉ đọc → đối soát và cách ly → ảnh dữ liệu theo thời điểm → nhận ID cảnh báo → truy vấn đồ thị giới hạn → bảng chứng cứ có phiên bản → API nội bộ → chuyên viên và kiểm soát viên → biên nhận và phản hồi. Dùng PostgreSQL hiện có cho hồ sơ. Chỉ bổ sung hệ thống truyền sự kiện khi thời hạn nghiệp vụ hoặc đo tải chứng minh xử lý theo lô không đủ.

**Ví dụ lập kế hoạch tải, hoàn toàn giả định.** Với 1 triệu giao dịch/ngày, trung bình 11,57 sự kiện/giây. Nếu đỉnh gấp 20 lần thì cần khoảng 232 sự kiện/giây. Một giờ dừng ở mức đỉnh tạo khoảng 833.333 sự kiện chờ. Muốn xóa phần tồn trong 30 phút trong khi lượng vào vẫn ở đỉnh, cần tổng công suất khoảng 695 sự kiện/giây. 90 ngày ở mức 1 KB/dòng tương đương 90 GB thô theo hệ thập phân, chưa có chỉ mục, bản sao, nhật ký và chứng cứ. Dùng phân bố thực tế để thay giả định trước khi chọn hạ tầng.

## 9. Thử nghiệm để quyết định tiếp tục hay dừng

**Giả thuyết sản phẩm có thể bác bỏ.** Trên cảnh báo nhận nhiều nguồn rồi chuyển tiếp, cùng phạm vi dữ liệu và cùng chuẩn duyệt, hồ sơ có truy vết giúp giảm ít nhất 20% thời gian làm việc trung bình so với SQL tối ưu kèm mẫu tự điền. Tỷ lệ bỏ sót chứng cứ trọng yếu không tăng quá 2 điểm phần trăm. Giả thuyết đối lập thực dụng là mẫu SQL đã giải quyết gần hết vấn đề. Mọi ngưỡng trong mục này là đề xuất để thương lượng trước thử nghiệm, chưa phải cam kết dịch vụ hay tiêu chuẩn pháp lý.

### 9.1. Từ phỏng vấn tới thử nghiệm có đối chứng

| Giai đoạn dự kiến | Việc cần làm | Điều kiện để đi tiếp |
|---|---|---|
| Tuần 1–2, xác nhận nhu cầu | Quan sát 5 chuyên viên, 2 kiểm soát viên và 1 quản lý. Đo 30 hồ sơ đã xử lý, có cả trường hợp bị trả về. Tách thời gian tìm dữ liệu, đọc, viết, kiểm tra, sửa và chờ | Có người chịu trách nhiệm nghiệp vụ, quyền dùng mẫu phù hợp, đường tích hợp và chi phí hiện trạng. Nếu chủ yếu chờ bên thứ ba, ưu tiên cải tiến phối hợp thay vì đồ thị |
| Tuần 3–4, thử dữ liệu và SQL | Dựng ba phương án A hiện trạng, B SQL tối ưu cộng mẫu, C như B thêm truy vết có nguồn. Tắt AI và giữ nguyên danh sách cảnh báo. Dùng 30 ca ban đầu để sửa quy trình, không đưa lại vào tập chấm | Tái lập được nguồn, tổng, thời điểm và biên dữ liệu. Không còn trường giả mạo thông tin ngân hàng. Đóng băng cách tính, mẫu, ngân sách và dữ liệu chấm mới |
| Tuần 5–6, đánh giá mù | Khởi đầu với 120 hồ sơ mới phân tầng theo độ phức tạp và kết cục. Mỗi hồ sơ được hai người khác nhau xử lý theo B và C. Ngẫu nhiên hóa việc phân B/C cho từng người trong cặp, đảo thứ tự giữa các hồ sơ và cân bằng kinh nghiệm. Nếu lấy dư ca khó, tính trọng số theo tỷ lệ thực tế. Người chấm không biết phương án. Đo riêng A để ước lượng lợi ích tổng thể | Chỉ mở rộng nếu tiết kiệm công sức có dấu hiệu thực, không có lỗi nghiêm trọng và có cách thu đủ mẫu. 120 cặp tương đương 240 lượt xử lý, chưa bảo đảm đủ lực thống kê cho rủi ro hiếm |
| Tuần 7–8 hoặc lâu hơn, chạy song song | Trên vùng dữ liệu được phép, nhận bản sao chỉ đọc, chạy theo lô, che đầu ra khỏi quyết định chính thức. Đo đủ ngày cao điểm, nguồn trễ và thời gian nhãn trưởng thành | Chỉ thử có người sử dụng khi qua kiểm soát dữ liệu, quyền, pháp lý, phục hồi và chất lượng. Chưa đủ bằng chứng thì tiếp tục đo hoặc dừng, không tự động mở vì hết tuần |
| Thí điểm có giới hạn | Một nhóm, một dạng cảnh báo, có người duyệt, không tự đóng, không hạ mức bắt buộc, không gửi báo cáo tự động. Đối chiếu hằng ngày với luồng chính | Có chủ sở hữu vận hành, kinh phí sau thử, quyền dừng, kế hoạch xử lý tồn và bằng chứng chi phí thấp hơn giá trị. Thử mở rộng từng phân khúc |

**Năm câu hỏi có thể thay đổi quyết định ngay trong tuần đầu**

1. Với 20 hồ sơ gần nhất, mất bao nhiêu phút để tìm từng nguồn, và bao nhiêu phút bị mất vì thiếu quyền hoặc phải chờ phản hồi?
2. Khi trả hồ sơ về, kiểm soát viên thiếu chứng cứ gì? Một bảng truy vấn duy nhất có đủ giải quyết không?
3. Đơn vị có lưu phiên bản KYC, số dư, bút toán đảo, giờ nhận dữ liệu và lịch sử quyết định để tái dựng đúng một ngày cũ không?
4. Người có thẩm quyền nào sẽ xác nhận nhãn, mức sai sót chấp nhận được và quy tắc ưu tiên khẩn?
5. Ai ký thí điểm, ai trả chi phí kết nối và vận hành, và họ cần thấy chỉ tiêu nào để gia hạn?

### 9.2. Cách chấm và ngưỡng quyết định

- **Năng suất.** Đo số phút thực làm từ nhận tới hồ sơ được chấp nhận, gồm sửa lại và kiểm soát. Báo thêm thời gian lịch, trung vị và p90. So `1 − trung bình(C) / trung bình(B)`. Mục tiêu điểm ước lượng ít nhất 20%, cận dưới khoảng tin cậy 95% lớn hơn 0. Nếu cần cam kết chắc chắn ít nhất 20%, yêu cầu chính cận dưới đạt 20%. Mọi lỗi xử lý phải được tính cùng thời gian quay lại quy trình gốc.
- **Chất lượng.** Hai người chấm độc lập dùng danh mục sự kiện cần biết, nguồn, giá trị, thời gian, phản chứng và ranh giới. Bất đồng chuyển người thứ ba. Đo tỷ lệ hồ sơ thiếu ít nhất một chứng cứ trọng yếu. Điều kiện đề xuất là cận trên một phía 95% của chênh lệch C trừ B dưới 2 điểm phần trăm. Không chấp nhận sự cố lộ thông tin, nhầm khách hàng, bỏ tuyến bắt buộc hoặc quá hạn do công cụ. Dừng và điều tra ngay khi xảy ra.
- **Cỡ mẫu.** Nếu độ lệch chuẩn chênh lệch theo cặp là 12 phút và cần phát hiện giảm 4 phút, xấp xỉ `((1,96 + 0,84) × 12 / 4)²` cho 71 cặp độc lập, kiểm định hai phía 5%, lực 80%. Thử 120 cặp để ước lượng biến động, sau đó tính lại theo cụm và tỷ lệ bất đồng. Ngay cả 0 lỗi trên 120 quan sát độc lập vẫn cho cận trên một phía 95% khoảng `1 − 0,05^(1/120) = 2,47%`. Với 300 quan sát là 0,99%. Các cận này áp dụng cho **một tỷ lệ lỗi**, không thay phép so sánh không thua kém theo cặp.
- **Phân tích.** Chốt biến chính trước khi chấm. Dùng mô hình có hiệu ứng hồ sơ và người xử lý hoặc lấy mẫu lại theo cụm phù hợp thiết kế. Báo sai số theo nhóm khách hàng, mức độ kết nối và nguồn thiếu. Nếu ít người xử lý hoặc mạng liên thông khiến số cụm độc lập nhỏ, hạ mức kết luận và tuyển thêm đơn vị. Không điều chỉnh ngưỡng trên tập vừa đánh giá.

### 9.3. Ba phép thử kỹ thuật tách biệt

| Thử nghiệm | Đối chứng và kiểm soát | Kết quả cần báo |
|---|---|---|
| Ưu tiên tài khoản | So luật sẵn có, đếm giao dịch, logistic, LightGBM. Lần lượt thêm số đối tác phân biệt, cửa sổ, đặc trưng lân cận và bỏ từng nhóm. Cùng dữ liệu, thời điểm và K theo ngày | P@K, R@K nếu có mẫu số, AP, Brier, số dương tăng thêm trên 1.000 lượt xem, tỷ lệ báo động sai, số hồ sơ trùng mạng, khoảng tin cậy theo ngày hoặc cụm. Chỉ chọn mô hình phức tạp nếu cận dưới mức tăng dương và lợi ích vượt chi phí |
| Chất lượng truy vết | Cùng hạt giống, cửa sổ, chiều và ngân sách 10/20/40 cạnh, so truy vấn một bước, duyệt theo thời gian và TraceLab. Nhãn độc lập gồm liên quan, đã xác nhận lành tính, chưa biết. Giữ nhãn ngoài đầu vào | Recall trên toàn bộ cạnh liên quan kể cả cạnh không sinh ra, tỷ lệ cạnh lành tính và chưa biết trong kết quả, độ phủ nhánh, tỷ lệ bị cắt, lỗi thứ tự và sai số phân bổ tiền nếu có chuẩn. Tách lỗi sinh ứng viên khỏi lỗi xếp hạng |
| Trợ lý viết hồ sơ | So mẫu tự điền với AI trên cùng chứng cứ đã duyệt. Chèn tình huống phản chứng, số tiền gần nhau, cùng giờ, hai loại tiền và thiếu dữ liệu. Chấm mù bản tiếng Việt | Phát biểu đúng và có nguồn trên tổng phát biểu, tỷ lệ thiếu chứng cứ quan trọng, tỷ lệ từ chối đúng, lỗi trọng yếu, thời gian sửa, p95, chi phí mỗi hồ sơ đạt. Tính cả lỗi dịch vụ và bản bị loại |

**Thiết kế đánh giá mới.** Dành các kỳ liên tiếp cho huấn luyện, chọn mô hình, hiệu chỉnh và kiểm tra. Chỉ đưa vào đặc trưng dữ liệu đã nhận tại thời điểm chấm. Chỉ huấn luyện trên nhãn đã sẵn có, chừa khoảng đệm theo cửa sổ nhãn và thời gian hoàn tất điều tra. Báo hai nhóm riêng cho tài khoản đã biết và thực thể hoặc mạng hoàn toàn mới. Giữ một dạng hành vi và một cấu hình sinh dữ liệu chưa từng dùng để đánh giá khả năng khái quát. Nếu chưa có hợp đồng mới cho nhóm đã biết, giữ trạng thái không đạt của quy tắc tách thực thể hiện hành.

**Tránh đo trên những gì hệ thống đã chọn.** Quyết định chuyển cấp hoặc lập báo cáo là nhãn quy trình. Muốn ước lượng bỏ sót ngoài top K, lấy mẫu ngẫu nhiên phân tầng cả nhóm không được ưu tiên, ghi xác suất chọn dương ở mọi tầng, thẩm định độc lập và tính trọng số nghịch đảo xác suất lấy mẫu. Nếu một tầng không được quan sát, chỉ công bố kết quả trong phần được bao phủ. Không biến trường hợp chưa điều tra thành âm tính.

**Các tình huống phải đưa vào bộ ca chuẩn.** Bao phủ nhận từ nhiều bên, chuyển ra nhiều bên, chuyển tiếp nhanh, giao dịch vòng, chia nhỏ, phân tán qua nhiều người, che giấu qua nhiều lớp, chuyển nhiều chặng và tài khoản thu gom hộ. Ghép mỗi dạng với tình huống hợp pháp có cấu trúc tương tự như trả lương, cổng thanh toán, thu hộ hoặc hoàn tiền. Thêm cặp ca chỉ khác thứ tự thời gian, nguồn ngoài ngân hàng, số dư đầu kỳ, ngoại tệ, đảo giao dịch và nhóm nút kết nối dày. Ba gói đang có chưa chứng minh đủ chín dạng.

## 10. Giá trị kinh tế và mức đầu tư có thể chịu được

**Mô phỏng để ra quyết định, không phải dự báo doanh thu.** Giả sử 5.000 hồ sơ đủ điều kiện/tháng, 80% được dùng công cụ, chi phí lao động toàn phần 180.000 đồng/giờ. Chi phí vận hành thêm 45 triệu đồng/tháng và chi phí ban đầu 360 triệu đồng. Phút tiết kiệm đã trừ thời gian xác minh, sửa lại và xử lý lỗi. Một phút tiết kiệm trên mỗi hồ sơ áp dụng tạo năng lực trị giá `4.000 × 180.000 / 60 = 12 triệu đồng/tháng`.

| Tiết kiệm ròng mỗi hồ sơ áp dụng | Giờ giải phóng/tháng | Giá trị lao động/tháng | Sau vận hành/tháng | Hoàn vốn đơn giản |
|---|---:|---:|---:|---:|
| 2 phút | 133,3 | 24 triệu | −21 triệu | Không hoàn vốn |
| 4 phút | 266,7 | 48 triệu | +3 triệu | 120 tháng |
| 6 phút | 400,0 | 72 triệu | +27 triệu | 13,3 tháng |
| 10 phút | 666,7 | 120 triệu | +75 triệu | 4,8 tháng |

- Điểm hòa vốn vận hành là 3,75 phút. Để bù cả 360 triệu trong 12 tháng cần `(45 + 360/12) / 12 = 6,25` phút mỗi hồ sơ. Nếu hiện trạng là 20 phút, mục tiêu giảm 20% chỉ tiết kiệm 4 phút. **Đạt mục tiêu năng suất vẫn có thể không đáng đầu tư.**
- Nếu chỉ 40% áp dụng, mỗi phút có giá trị 6 triệu/tháng. Với mức tiết kiệm 6 phút, sau vận hành còn âm 9 triệu/tháng. Nếu ngân hàng không thể tái sử dụng thời gian giải phóng, giá trị tiền mặt còn thấp hơn.
- Khi lập ngân sách, cộng chi phí kết nối dữ liệu và hệ thống hồ sơ, pháp chế, nhân lực gắn nhãn, kiểm định mô hình, hạ tầng dự phòng, lưu trữ, trực vận hành, hỗ trợ và thay đổi biểu mẫu. Báo riêng chi phí cố định, chi phí theo lượt và chi phí chuyển nhà cung cấp. Ví dụ trên chưa chiết khấu dòng tiền.
- Đừng đưa tổng tiền đi qua đường truy vết, số hồ sơ chuyển cấp hoặc giá trị giao dịch bị cảnh báo vào doanh thu hay “tiền cứu được”. Muốn lượng hóa tổn thất tránh được cần nhóm so sánh, kết cục xác minh, thời gian theo dõi và xử lý trùng lặp.

**Quyết định theo kịch bản.** Có đối tác, đủ dữ liệu, chất lượng đạt và hiệu quả kinh tế dương theo thời hạn được duyệt thì thí điểm hẹp. Nếu SQL và mẫu đã đạt gần toàn bộ lợi ích thì chỉ triển khai phần đó. Nếu thiếu đối tác hoặc nhãn, giữ dự án như bộ nghiên cứu có thể tái lập và dừng chi cho hạ tầng thương mại. Nếu có sai phạm dữ liệu hoặc lỗi nghiêm trọng, dừng luồng mới và quay về quy trình đã phê duyệt.

## 11. Danh sách cho chủ dự án chọn trước khi gỡ mã

**Trạng thái ngày 16/12/2026 — Chưa xóa, di chuyển hay vô hiệu hóa bất kỳ phần nào.** Mã chưa được gọi trong một đường chạy vẫn có thể có người dùng qua CLI, kiểm thử, thư viện hoặc dự án khác. Các nhóm bên dưới là lựa chọn theo hướng sản phẩm. Mức rủi ro mô tả hậu quả khi gỡ mà chưa xử lý phụ thuộc.

| Mã chọn | Phạm vi chính xác | Đang được dùng ở đâu và mất gì nếu bỏ? | Khuyến nghị và bước kiểm tra sau khi chọn |
|---|---|---|---|
| **U1** | Toàn bộ [apps/investigator-web](apps/investigator-web), 34 tệp Git gồm 25 tệp `src`, 3 tệp Playwright chứa 4 ca kiểm thử và 6 tệp gốc. Kèm [Dockerfile.web](infra/Dockerfile.web), [nginx.conf](infra/nginx.conf) nếu không còn phục vụ API | **Cao.** Mất hàng đợi, đồ thị, ghim, phản hồi, xem báo cáo và phiên làm việc qua trình duyệt. [Compose](infra/docker-compose.yml) có dịch vụ web. [Kiểm thử hạ tầng](tests/streaming/test_compose_contract.py#L56) yêu cầu cả web và proxy | Chỉ gỡ khi chọn API độc lập và có nơi xử lý hồ sơ thay thế. Cập nhật Compose, proxy, [CI](.github/workflows/ci.yml#L124), [Dependabot](.github/dependabot.yml), [Sonar](sonar-project.properties), README và [quy trình phát hành](docs/runbooks/local-release.md). Kiểm tra tạo → đọc → ghim → duyệt → xuất qua API và điểm tiếp nhận mới |
| **U2** | Phương án thay U1, thu gọn [canvas](apps/investigator-web/src/canvas) và [CaseWorkspace](apps/investigator-web/src/CaseWorkspace.tsx), giữ hàng đợi, bảng thời gian, nguồn, phản hồi | **Vừa đến cao.** Mất tương tác đồ thị và các liên kết chọn cạnh nếu gỡ nguyên thư mục. Ảnh hưởng ứng dụng, CSS, thư viện Cytoscape và kiểm thử | Nếu chưa có hệ thống tiếp nhận, thử bảng giao dịch đơn giản trước. Chỉ gỡ đồ thị sau khi ghim và duyệt trên bảng hoạt động tương đương. Không chọn đồng thời U1 và U2 |
| **B1** | [Nhập mẫu canvas](src/fincrime/cases/import_canvas.py), lệnh `import-canvas` và cờ `--include-demo-fixture` của [CLI](src/fincrime/cli.py) | **Vừa.** Dùng để nhập mẫu, có kiểm thử API, canvas và tạo hồ sơ sử dụng. Gỡ cùng dữ liệu mẫu sẽ làm mất đối chứng | Tách tiện ích nhập mẫu khỏi bản vận hành. Giữ [mẫu kiểm thử](tests/fixtures/forensic_canvas.json) và khả năng dựng dữ liệu thử. Xác nhận `seed-alert-cases` độc lập |
| **B2** | [GraphSAGE](src/fincrime/training/graphsage.py), [advanced_gate](src/fincrime/training/advanced_gate.py), phần xuất tương ứng của [training](src/fincrime/training/__init__.py), nhóm `graph` trong [pyproject](pyproject.toml) | **Vừa.** Bỏ thí nghiệm GNN và một tiêu chí phát hành nghiên cứu. Chỉ gỡ Torch làm hỏng cả huấn luyện bảng như đã đo | Tách nhóm phụ thuộc tùy chọn trước. Nếu chọn gỡ, cập nhật khóa phụ thuộc, bài kiểm thử và tiêu chí nghiên cứu. Chạy lại baseline không Torch và so đối chiếu mục 5 |
| **B3** | [Bộ gọi DeepSeek](src/fincrime/agent/deepseek.py), cấu hình ngân sách, nhánh gọi trong [main.py](apps/case_api/main.py#L376), `POST /cases/{case_id}/hypothesis` và phần giao diện liên quan | **Cao.** [Gói agent](src/fincrime/agent/__init__.py) nhập nhà cung cấp. Workbench và SAR có nhánh giả thuyết. [agent/tools.py](src/fincrime/agent/tools.py) còn chứa kiểu nút, cạnh và hợp đồng kho dùng bởi bridge, lưu trữ, ghim, API | Tắt kết nối ra ngoài trước. Nếu gỡ hẳn, giữ mô hình dữ liệu dùng chung và thay nội dung bằng bản tóm tắt xác định. Kiểm tra đầy đủ luồng không AI. Không xóa nguyên thư mục `agent` |
| **B4** | [Streaming](src/fincrime/streaming), [phát lại nghiên cứu](research/dataset_replay.py), dịch vụ Kafka và Redis trong Compose | **Cao.** Nhánh lô chưa cần hạ tầng này. Tuy nhiên kiểm tra dữ liệu nhập bộ tích lũy trực tuyến, quy trình phát hành có kiểm tra phát lại và Compose có ràng buộc Kafka | Nên tách dịch vụ khỏi cấu hình chạy tối thiểu. Chỉ bỏ mã nếu từ bỏ mục tiêu gần thời gian thực và có cách tương đương để đối soát, cách ly, xử lý trùng |
| **B5** | [LambdaRank cho cạnh](src/fincrime/tracing/rankers.py) và [bài kiểm thử](tests/tracing/test_rankers.py) | **Thấp cho luồng mặc định, cao cho TraceBench học máy.** Tìm theo tên `fit_trace_ranker` và `rank_edges` trong Python do Git theo dõi chỉ ra tệp triển khai và kiểm thử | Có thể đưa sang nhóm nghiên cứu chờ nhãn. Giữ `candidates.py`, `snapshots.py` và chỉ số ba trạng thái. So kết quả CLI và các cạnh trả về trước và sau |
| **B6** | [Tích hợp MLflow](src/fincrime/mlops/tracking.py), phần xuất trong `mlops/__init__.py`, phụ thuộc `mlflow-skinny` | **Thấp nếu chỉ chạy lô tại chỗ.** Tìm `log_frozen_run` và `tracking_tags` chỉ thấy triển khai, xuất gói và [kiểm thử](tests/mlops/test_tracking.py). Chưa loại trừ người dùng ngoài repo | Chuyển thành tùy chọn nếu lưu được đầy đủ nguồn gốc bằng cách khác. Kiểm tra thông tin phiên bản, cấu hình, kết quả, biên nhận và phát lại. Giữ giám sát API và quản lý phát hành |
| **B7** | [Đầu ra SAR dạng Markdown](apps/case_api/sar.py), tuyến `GET /cases/{case_id}/sar`, [cửa sổ xem báo cáo](apps/investigator-web/src/components/SarReportModal.tsx) | **Cao nếu chưa có đầu ra thay thế.** Đang dùng chứng cứ, giao dịch ghim, ý kiến và giả thuyết | Ưu tiên đổi tên thành bản nháp điều tra và giới hạn quyền. Nếu đã có bộ xuất của ngân hàng thì gỡ sau khi xác minh ánh xạ, khả năng truy nguyên và bàn giao |

**Giữ phần lõi.** [Nạp và kiểm tra dữ liệu](src/fincrime/data), [đồ thị](src/fincrime/graph), [đặc trưng](src/fincrime/features), [truy vết](src/fincrime/tracing), [chứng cứ](src/fincrime/evidence), [nghiệp vụ hồ sơ](src/fincrime/cases), [lưu trữ](src/fincrime/storage), [di trú dữ liệu](migrations), API, phản hồi, giám sát và đối chứng đơn giản. `cases/canvas.py` còn phục vụ truy vấn của API và `pinning.py` dùng `SnapshotConflict` từ đó. Xóa React không kéo theo xóa logic này. Duy trì hàm tạo hồ sơ như đối chứng mô phỏng, tách riêng phần tạo thông tin giả trước khi nối nguồn thật.

**Gợi ý lựa chọn.** Nếu mục đích là kiểm chứng giá trị nhanh, tách B1, B2, B5 và B6 khỏi bản vận hành, tắt kết nối của B3, giữ giao diện hiện có tới khi có nơi thay thế. Nếu đã quyết định sản phẩm chỉ cung cấp API, có thể chọn U1 riêng. Tách tùy chọn, tắt kết nối và xóa hẳn là ba hành động khác nhau. Ví dụ cách ghi quyết định là “Gỡ U1 và B1, tách B2, giữ phần còn lại”. Không có lựa chọn mặc định được thi hành.

**Cách thực hiện sau khi có lựa chọn.** Chốt danh sách tệp thật và ứng dụng gọi bên ngoài, giữ mốc Git trước thay đổi, xử lý từng nhóm cùng phụ thuộc, thay kiểm thử chức năng cũ bằng kiểm thử bề mặt thay thế nếu phạm vi đã đổi. Đối chiếu dữ liệu và kết quả trước sau trên cùng đầu vào. Chạy lại kiểm thử, cấu hình Compose, đóng gói, quy trình phát hành và thí điểm người dùng khi có thay đổi giao diện. Không xóa dữ liệu, lịch sử điều tra, di trú hay bằng chứng nghiên cứu theo lựa chọn gỡ giao diện.

## Phụ lục A. Cách tái lập phép đo

### A1. Phạm vi dữ liệu và môi trường

- Các gói `data/raw/amlsim/sample/*.tgz`, kết quả `research/reports/dataset-audit-001/` và `artifacts/baseline-001/` có trên máy khi rà soát, thuộc đường dẫn Git bỏ qua. Một bản sao Git mới có thể thiếu chúng. [Manifest](data/manifests/amlsim-20k-fanin200.json) ghi nguồn IBM AMLSim tại `7338a4bcb1af9bcfea2201ad7daccfe2a4d569ca` và Apache-2.0. Đã kiểm tra băm gói cục bộ, chưa kiểm định độc lập toàn bộ quyền sử dụng lại từng nguồn.
- Hồ sơ kiểm tra dữ liệu cũ ghi `git_sha=3bfe0f2777fea264b8ed99b91cd493502b3805ce` và `dirty_tree=true`. Phép đo mới đối chiếu lại CSV và đặc trưng, huấn luyện và chạy mã tại phiên bản đầu báo cáo. Không tuyên bố đã tái tạo mọi hiện vật lịch sử từ một bản Git sạch.
- Băm SHA-256 tệp `per-account-features.json` được dùng cho fan-in, cycle và kết hợp lần lượt là `0f1177566839ea3bec913daaab648f33717bb4f0d0bd67cb3159828fb4d5f074`, `1ec18b89372510bb4ed08c0acd181a8b8db5b925b8fdddd87d111d1a50134a47` và `ad68d9ce60a1512d00322a972ec7d6911e753da3ce14fda6ffa05504b6268231`. Băm cấu hình huấn luyện là `4ac66a8a50188c6357b475fb547a6c045919f6bc03e50ec0cf009be5278a102d`.
- Nếu phải tái tạo các tệp đặc trưng từ ba gói, [hàm kiểm tra](research/dataset_audit.py#L1043) yêu cầu thư mục mới tương đối trong repo và [truy vấn lịch sử](research/dataset_audit.py#L150) cần cả `main` và `origin/feat/tracelab`. Kiểm tra lại băm, số dòng, cấu hình và nội dung bản ghi trước khi so sánh. Thay đổi siêu dữ liệu có thể làm băm khác.

### A2. Lệnh tham chiếu trong PowerShell

Chạy từ gốc dự án, trong tiến trình thử tách biệt, không cấp khóa AI hay URL cơ sở dữ liệu thật. Đường dẫn xuất là thư mục tạm riêng cho mỗi lượt. Nếu đã có bộ dữ liệu và hiện vật cũ thì có thể dùng ngay các lệnh sau.

```powershell
$run = Join-Path $env:TEMP ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
$env:UV_PROJECT_ENVIRONMENT = Join-Path $run 'venv'
$env:PYTHONPATH = 'src;.'
$env:OMP_NUM_THREADS = '2'
$env:POLARS_MAX_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '1'
$env:LOKY_MAX_CPU_COUNT = '2'
$env:DATABASE_URL = $null
$env:TEST_DATABASE_URL = $null
$env:DEEPSEEK_API_KEY = $null
uv sync --frozen --all-groups --no-install-project
$py = Join-Path $env:UV_PROJECT_ENVIRONMENT 'Scripts\python.exe'
& $py -m pytest -o addopts= -p no:cacheprovider -q -rs --tb=short
& $py -m research.train_baseline --output (Join-Path $run 'baseline')
foreach ($n in 15000,89333) {
    $db = (Join-Path $run "case-$n.db").Replace('\','/')
    & $py -m fincrime.cli seed-alert-cases --database-url "sqlite:///$db" --top-k 5 --cutoff-tick 100 --max-rows $n
}
```

Nếu thiếu hiện vật, trước lệnh huấn luyện chạy `& $py -m research.dataset_audit --config configs/research/dataset-audit.json --output research/reports/dataset-audit-<mã-mới>` với tên thư mục chưa dùng, rồi truyền `--features` đến tệp đặc trưng tương ứng. Không ghi đè kết quả cũ. Để kiểm tra PostgreSQL, đặt `TEST_DATABASE_URL` trỏ cơ sở thử riêng phiên bản 17 và chạy `& $py -m pytest tests/api/test_canvas_api.py tests/cases/test_postgres_canvas.py -q -rs`. Kiểm tra số bài bị bỏ qua trong biên nhận. Tệp `.github/workflows/ci.yml` hiện chạy riêng tệp thứ hai trong công việc PostgreSQL, nên bổ sung tệp thứ nhất khi sửa CI.

### A3. Quy tắc tái lập các đối chứng bổ sung

Các bảng mở rộng dùng phép tính riêng của lần rà soát. CLI hiện có chỉ in một phần số liệu. Dưới đây là quy tắc xác định đầu vào và thứ tự tính để kiểm tra độc lập.

1. Đọc `nodes.csv` theo khóa `nodeid` dạng chuỗi. Lọc `transactions.csv` với `time ≤ 100` rồi lấy 15.000 hoặc 89.333 dòng đầu. Dùng [AMLSimSampleAdapter](src/fincrime/data/adapters.py) với tiền tố `amlsim:`, đánh số dòng từ 0, sắp `(event_time, edge_id)`. Dùng `build_graph`, `account_features`, `_compute_heuristic_risk_scores` đúng như [bridge](src/fincrime/cases/alert_bridge.py#L246). Thay điểm bằng `in_degree` và `in_degree + out_degree` cho hai đối chứng, sắp `(-điểm, ID chuỗi)`. Tính giao nhau bằng tập ID, ghép nhãn sau khi đã chọn.
2. Với từng tệp đặc trưng, gọi `load_dataset_features`, `create_deterministic_splits(y, seed)`, giữ thứ tự chỉ số trả về. Kiểm tra đặc trưng theo từng tài khoản bằng tổng hợp trực tiếp giao dịch đến tick 149, tỷ lệ bằng 0 nếu không có tiền vào, nếu có thì `min(tiền ra / tiền vào, 1)`. Dùng năm trường trong `FEATURE_COLUMNS`, không dùng số dư đầu, `fraud_step` hoặc ID làm biến học.
3. Gọi [`fit_logistic` và `fit_lightgbm`](src/fincrime/training/baselines.py) với seed 11. Dùng `predict_scores` trên nhóm hiệu chỉnh và kiểm tra. Khớp `fit_score_calibrator` chỉ trên nhóm hiệu chỉnh, rồi `transform` nhóm kiểm tra. Tính AP và Brier trên toàn nhóm kiểm tra. Với điểm đếm và công thức, chỉ tính AP và số dương. Xếp ổn định `np.argsort(-scores, kind="stable")` rồi cộng nhãn tại 50, 100, 200. Kiểm tra đồng điểm bằng `np.lexsort((ids_test, -scores))`. Lặp toàn bộ với năm seed chia tập ở mục 5.3, không chọn seed tốt nhất.
4. Kiểm tra [`run_reverse_time_probe` và `audit_corpus`](research/dataset_consumption.py) với manifest mục 6. Ghi `status`, `stop_reasons` từ từng kết quả `generate_candidates` trước khi chuyển sang hồ sơ. Với phép thử mã băm, đặt thời điểm đầu 01/01/2026 00 giờ UTC, `top_k=1`, chạy `bridge_events_to_cases` với từng cặp bút toán trong hai kho mới, rồi chạy cặp thứ hai trong kho đầu.
5. Đo API qua `TestClient(create_app(database_url=…))` sau khi CLI đã thoát. Đo bằng `time.perf_counter` đến lúc nhận đủ phản hồi, kiểm tra HTTP 200 mỗi lượt. Với phần tích lũy, lấy 5.000 phần tử đầu **sau khi sắp xếp** tập 89.333 ở bước 1, đặt lại `OnlineGraphAccumulator.empty()` mỗi lượt, lấy 5.000 chia thời lượng vòng lặp `state = state.ingest(event)`. Thời gian trên máy khác có thể khác đáng kể.

**Điều còn chưa biết sau toàn bộ đánh giá.** Dự án đã chứng minh có thể tạo và đọc lại hồ sơ dựa trên dữ liệu mô phỏng. Chưa có bằng chứng đủ mạnh về giá trị tăng thêm so với SQL trong công việc thật, độ chính xác đường tiền, chất lượng AI thật hoặc chi phí vận hành tại ngân hàng. Khoản đầu tư hữu ích tiếp theo là một thử nghiệm có đối chứng với đội nghiệp vụ và dữ liệu được phép sử dụng.
