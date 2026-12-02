# Báo cáo rà soát quyển đồ án, lần 2, vòng 1

**Phạm vi:** Chương 3, Phần kết luận, mục lục, danh mục hình/bảng và tham chiếu chéo sang Chương 1–2 trong `quyen.txt` (2882 dòng, trang in 1–73). Chương 3 nằm ở trang in 57–69, Phần kết luận ở trang 70–71.
**Nguồn đối chiếu:** `src/ke-hoach-chuong-3.md` (viết tắt KH), `src/quyet-dinh-viet-quyen.md` (QĐ), `src/muc-luc.md`, `src/DA.md`, `src/specs/`, tài liệu Ragas chính thức.
**Ngày rà:** 27/11/2026
**Quy ước vị trí:** `q:<dòng>` là dòng trong `quyen.txt`, "tr." là số trang in.

## Đánh giá nhanh

Chương 3 bám sát kế hoạch. Thầy không tìm thấy số liệu bịa. Không có chức năng chưa cài đặt nào được mô tả như đã làm. Tám hạn chế ở 3.6 khớp đúng mục 6 của KH. Hướng phát triển chỉ gồm các ý đã được cho phép, và ảnh s4/s9b không bị mô tả nội dung câu trả lời. Còn **3 mục Phải sửa**:
- một câu tóm tắt sai so với chính mục 3.1.1;
- một cam kết đánh giá giao diện (một trong ba mục tiêu của đề tài) bị bỏ sót, không có dòng CHỜ;
- một kết luận "đạt mục tiêu" mạnh hơn mức mà cách kiểm chứng ở Bảng 2.6 cho phép.

---

## PHẦN 1. PHẢI SỬA

### P1. "Chạy bằng Docker Compose với… ứng dụng vỏ" mâu thuẫn với 3.1.1
- **Vị trí:**
  - 3.6, tr. 68, q:2718, câu đầu: "Hệ thống đã chạy được bằng Docker Compose với đủ khung chat, ứng dụng vỏ và trang quản trị."
  - Phần kết luận mục 1, tr. 70, q:2753–2754: "Hệ thống đã được cài đặt và chạy bằng Docker Compose với khung chat, ứng dụng vỏ và trang quản trị".
- **Căn cứ:** KH:14 và chính 3.1.1 (q:2348–2352, Bảng 3.1 q:2364–2366) ghi rằng Docker Compose gồm **ba dịch vụ: CSDL, máy chủ API, giao diện web**. Ứng dụng vỏ là ứng dụng Expo chạy trên điện thoại, nằm ngoài Compose. Hội đồng đọc Bảng 3.1 rồi đọc 3.6 sẽ thấy ngay chỗ vênh. Chữ "đủ" cũng là khẳng định chung chung.
- **Đề xuất:**
  - 3.6: "Hệ thống chạy bằng Docker Compose với ba dịch vụ CSDL, máy chủ API và giao diện web (gồm khung chat và trang quản trị); ứng dụng vỏ viết bằng Expo mở khung chat trong WebView."
  - Kết luận 1: "Hệ thống đã được cài đặt gồm khung chat, trang quản trị (chạy bằng Docker Compose) và ứng dụng vỏ; …"

### P2. Thiếu hẳn phần đánh giá giao diện so với S-Link, không có dòng CHỜ
- **Vị trí:** 3.5.6, tr. 68, q:2708–2710. Phần kết luận mục 2, dòng CHỜ q:2763–2764.
- **Căn cứ:**
  - DA.md:136: "giao diện được so sánh theo bảng tiêu chí khảo sát".
  - DA.md:11, 33: "trải nghiệm giao diện còn hạn chế" là **một trong ba hạn chế** đề tài cam kết khắc phục.
  - Chương 2, 2.3.4 (tr. 38, q:1605–1606): "Giao diện được so sánh với S-Link theo bảng tiêu chí khảo sát ở Chương 3."
  - 3.5.6 hiện chỉ nói "mức câu trả lời cuối và thời gian phản hồi". Như vậy mục tiêu thứ ba không có chỗ nào trong Chương 3 nhận lời. Đây đúng là trường hợp "thiếu dữ kiện mà không ghi CHỜ". KH mục 5 cũng bỏ sót ý này, nên nhóm cần bổ sung vào KH trước.
- **Đề xuất:**
  - Thêm vào cuối 3.5.6: "Giao diện được so sánh với S-Link theo bảng tiêu chí khảo sát (mục 2.3.4)." và dòng **[CHỜ: bảng tiêu chí giao diện và kết quả so sánh với S-Link]**.
  - Bổ sung "giao diện" vào dòng CHỜ ở Kết luận mục 2.
  - Báo user cập nhật KH mục 5.

### P3. "Đạt mục tiêu ≥ 0,9 ở Bảng 2.6" chưa đúng với cách kiểm chứng của chính Bảng 2.6
- **Vị trí:**
  - 3.5.4, tr. 67, q:2690: "Độ trung thực đạt 0,954, đạt mục tiêu đề xuất ≥ 0,9 ở Bảng 2.6."
  - Phần kết luận mục 2, tr. 70, q:2759–2760: "…độ trung thực 0,954 trên 92 câu có trả lời, đạt mục tiêu đề xuất ≥ 0,9."
- **Căn cứ:**
  - Bảng 2.6 (q:1568–1571) ghi cách kiểm chứng là "LLM chấm **trên tập kiểm tra**, kiểm chứng bằng **chấm tay trên một mẫu**".
  - Theo 3.5.1 (q:2645–2647) tập kiểm tra chưa có. Việc chấm tay cũng đang ở trạng thái CHỜ (q:2702).
  - Cấu hình đo (trọng số 0,5, mô hình nhúng qwen3) khác cấu hình chạy thử (0,65, gemini-embedding-001).
  - KH:95 có cho phép câu này, nhưng nếu thiếu điều kiện đi kèm thì hội đồng sẽ hỏi: "Đo trên tập nào? Ai chấm tay?" Thêm điều kiện không cần dữ kiện mới, vì nó lấy từ chính các dòng CHỜ của KH:98.
- **Đề xuất:**
  - 3.5.4: "Độ trung thực 0,954 cao hơn mục tiêu đề xuất ≥ 0,9 ở Bảng 2.6. Tuy vậy số này mới đo trên một cấu hình, chưa trên tập kiểm tra và chưa được kiểm chứng bằng chấm tay như cách kiểm chứng của Bảng 2.6, nên chưa đủ để kết luận đạt yêu cầu."
  - Kết luận mục 2: "…độ trung thực 0,954 trên 92 câu có trả lời, cao hơn mục tiêu đề xuất ≥ 0,9 nhưng chưa được kiểm chứng trên tập kiểm tra."

---

## PHẦN 2. NÊN SỬA

### a) Tính chân thực và độ chặt của lập luận

**N1. Chú thích Hình 3.2(a) khẳng định nội dung mà ảnh không có.**
- **Vị trí:** tr. 61, q:2504 và danh mục hình q:278: "(a) câu trả lời kèm trích dẫn và danh sách nguồn".
- **Căn cứ:** KH:55 ghi ảnh s4 chụp lúc LLM lỗi, nên câu trả lời trong ảnh là đoạn dự phòng, không phải câu trả lời bình thường. Chú thích vì thế đang mô tả điều ảnh không thể hiện. Phần thân bài (q:2495–2496) đã viết cẩn thận ("vị trí của câu trả lời và danh sách nguồn").
- **Đề xuất:** trong khi chờ chụp lại, đổi chú thích thành "(a) vị trí câu trả lời và danh sách nguồn (ảnh tạm)", rồi khôi phục chú thích cũ khi đã có ảnh mới.

**N2. Bảng 3.3 ghi "Đạt" cho UC07 và UC08 trong khi hậu điều kiện ở Chương 2 chưa được đáp ứng đủ.**
- **Vị trí:** ca 9, 10, 12 (tr. 66, q:2624–2633).
- **Căn cứ:**
  - UC07 hậu điều kiện (q:1720–1722): "có hai bộ đoạn (chia theo cấu trúc và chia cố định)… câu trả lời đệm cùng nhóm tri thức bị hủy". Cả hai việc này đều chưa cài (3.2.2, 3.2.7).
  - UC08 bước 6 (q:1776–1778) yêu cầu làm "trong một giao dịch", mà hạn chế cuối ở 3.6 nói việc này chưa gộp.
  - Mô tả từng ca là đúng. Nhưng cột "Use case" ghi trọn mã UC07/UC08 nên người đọc dễ hiểu là cả use case đã đạt.
- **Đề xuất:** thêm sau câu "Ca 13 chưa đạt…" (q:2638): "Các ca 9, 10 và 12 chỉ kiểm tra những bước được mô tả trong ca. Việc tạo bộ đoạn chia cố định, hủy câu trả lời đệm theo nhóm tri thức và kích hoạt phiên bản trong một giao dịch chưa được cài đặt (mục 3.6)."

**N3. 3.4 nói các ca kiểm thử theo "use case và nhánh ngoại lệ đặc tả ở mục 2.4", nhưng 2.4 chỉ đặc tả UC02, UC03, UC06, UC07, UC08.**
- **Vị trí:** tr. 65, q:2592–2593. Các ca 1, 2 (UC01), 7 (UC09) và 8 (UC05) không có đặc tả ở 2.4.
- **Đề xuất:** "…theo các use case ở mục 2.2 và các nhánh ngoại lệ đặc tả ở mục 2.4."

**N4. Ngưỡng căn cứ: không rõ hiệu chỉnh trên bộ câu nào và giá trị bao nhiêu.**
- **Vị trí:** 3.2.5, tr. 59, q:2447–2448: "Ngưỡng căn cứ ở bước (7) được hiệu chỉnh bằng thực nghiệm trên bộ câu hỏi của nhóm."
- **Căn cứ:**
  - KH:33 chỉ có đúng câu này.
  - Chương 2 (2.5.3, q:1865–1866) ghi "Hai ngưỡng được chọn trên tập điều chỉnh", mà tập điều chỉnh chưa có (3.5.1).
  - Nếu ngưỡng được hiệu chỉnh trên chính bộ 100 câu dùng cho lượt đo Ragas, đó là chỉnh tham số trên tập dùng để báo cáo. Hội đồng chắc chắn sẽ hỏi điểm này.
  - Ngưỡng chọn nhóm (cũng ở 2.5.3) không được nhắc tới.
- **Đề xuất:** giữ nguyên câu và thêm dòng **[CHỜ: giá trị hai ngưỡng (căn cứ, chọn nhóm) và bộ câu hỏi dùng để hiệu chỉnh; xác nhận bộ này không trùng bộ dùng ở 3.5.4]**.

**N5. Tham số truy xuất chưa có nguồn gốc: trọng số 0,65, hằng số 60, k, "điểm tổng hợp".**
- **Vị trí:** 3.2.4, tr. 59, q:2437–2443. 3.2.6, q:2455.
- **Căn cứ:**
  - Chương 1 (1.2.2 d, q:920) ghi "Hằng số k và số đoạn lấy từ mỗi nhánh là tham số được chọn trên tập điều chỉnh". 1.2.2 e) ghi N và k cũng chọn trên tập điều chỉnh.
  - Chương 3 đưa giá trị mặc định 0,65 nhưng không nói vì sao chọn. Lượt đo ở 3.5.4 lại dùng 0,5.
  - "Điểm tổng hợp" của bước xếp hạng lại mặc định không được định nghĩa ở đâu trong quyển, và KH:31 cũng không có định nghĩa. Thầy không viết thay vì không có dữ kiện.
  - Số đoạn k của cấu hình chạy thử chưa được nêu. Chỉ lượt đo có ghi "4 đoạn".
- **Đề xuất:**
  - Viết phép hợp nhất bằng công thức nối với (1.4) thay cho câu dài bằng lời (xem A5).
  - Thêm dòng **[CHỜ: cách tính điểm tổng hợp của bước xếp hạng lại; cách chọn trọng số 0,65 và hằng số 60; N và k của cấu hình chạy thử]**.

**N6. Lượt đo Ragas thiếu các thông tin để tái lập, và không có dòng CHỜ cho những thông tin này.**
- **Vị trí:** 3.5.4, tr. 67, q:2677–2681.
- **Căn cứ:**
  - Bảng 3.5 cần đáp án chuẩn (Answer correctness, Context recall), nên lượt đo phải dùng một bộ có đáp án. Tuy vậy quyển không nói đó là bộ nào trong Bảng 3.4. Dòng CHỜ "tổng số câu" ở q:2700 chưa bao quát ý này.
  - Ragas thay đổi định nghĩa chỉ số qua các phiên bản. Ví dụ Context precision có các biến thể dùng hoặc không dùng đáp án chuẩn ([docs Ragas, Context Precision](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/context_precision/)).
  - Answer relevancy và Answer correctness dùng mô hình nhúng để tính độ tương đồng ([Answer relevance](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/answer_relevance/), [Answer correctness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/answer_correctness/)), mà mô hình nhúng của bộ chấm chưa được ghi.
  - Phiên bản kho tài liệu lúc đo cũng chưa ghi.
- **Đề xuất:** gộp thành một dòng **[CHỜ: bộ câu hỏi dùng trong lượt đo (Bảng 3.4); phiên bản Ragas và biến thể chỉ số; mô hình nhúng của bộ chấm; phiên bản kho tài liệu lúc đo]**, đặt cạnh dòng CHỜ về LLM sinh câu trả lời.

**N7. qwen3-embedding:0.6b cho vector tối đa 1024 chiều, trong khi cột vector có 1536 chiều.**
- **Vị trí:** 3.1.2 (q:2398–2400): "vector 1536 chiều, đúng cột vector đã thiết kế ở mục 2.6", "không phải sửa… lược đồ CSDL". 3.5.4 (q:2678).
- **Căn cứ:**
  - Qwen3-Embedding-0.6B có số chiều tối đa 1024 (MRL 32–1024) ([Hugging Face](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B)).
  - Chương 1 (1.3.3, q:1213–1214) ghi "nếu khác số chiều thì phải đổi kiểu cột vector".
  - Như vậy lượt đo hoặc chạy trên một lược đồ hoặc bản sao khác, hoặc có xử lý số chiều. Quyển chưa nói cách nào, và hội đồng sẽ hỏi.
- **Đề xuất:** thêm vào 3.5.4 dòng **[CHỜ: số chiều vector và CSDL dùng trong lượt đo với qwen3-embedding:0.6b]**. Ở 3.1.2, thêm vế "…không phải sửa mã nguồn hay lược đồ CSDL, nhưng phải tạo lại vector cho toàn bộ đoạn (mục 1.3.3)".

**N8. Ba chỉ số Ragas mới xuất hiện ở Chương 3 mà không có định nghĩa, và nguồn [15] không định nghĩa chúng.**
- **Vị trí:** 3.5.4, Bảng 3.5 và đoạn q:2690–2699.
- **Căn cứ (đã kiểm chứng):**
  - Bài báo Ragas [15] (EACL 2024 Demo, tr. 150–158, doi 10.18653/v1/2024.eacl-demo.16, thông tin trích dẫn **đúng**, [ACL Anthology](https://aclanthology.org/2024.eacl-demo.16.bib)) chỉ định nghĩa ba chỉ số: faithfulness, answer relevance và context relevance ([arXiv:2309.15217](https://arxiv.org/pdf/2309.15217)). Context precision, Context recall và Answer correctness được định nghĩa trong tài liệu thư viện, không có trong bài báo.
  - Chương 1 (1.2.4, Bảng 1.10) cũng không định nghĩa ba chỉ số này.
  - Nhận xét hiện có là **đúng**:
    - Context precision và recall của Ragas có phiên bản do LLM chấm, khác Precision@k và Recall@k theo nhãn.
    - Answer correctness đối chiếu với đáp án chuẩn.
    - Định nghĩa Faithfulness và Answer relevancy ở 1.2.4 khớp tài liệu Ragas ([Faithfulness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/), [Answer relevance](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/answer_relevance/)).
  - Còn thiếu ba ý:
    - Context precision của Ragas **nhạy với thứ tự**: nó lấy trung bình Precision@k tại các vị trí có đoạn liên quan.
    - Context recall là tỷ lệ nhận định của đáp án chuẩn suy ra được từ các đoạn đã truy xuất ([Context recall](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/context_recall/)).
    - Answer correctness kết hợp có trọng số độ đúng theo nhận định (dạng F1) với độ tương đồng ngữ nghĩa ([Answer correctness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/answer_correctness/)). Vì vậy nó **không phải** "tỷ lệ đúng" ở Bảng 1.10.
- **Đề xuất:**
  - Thêm sau Bảng 3.5: "Context precision là trung bình Precision@k tại các vị trí có đoạn được LLM xác định là giúp suy ra đáp án chuẩn, nên đoạn liên quan càng đứng đầu thì điểm càng cao. Context recall là tỷ lệ nhận định trong đáp án chuẩn suy ra được từ các đoạn đã truy xuất. Answer correctness kết hợp có trọng số độ đúng của các nhận định so với đáp án chuẩn và độ tương đồng ngữ nghĩa giữa hai câu, nên không đồng nhất với tỷ lệ đúng ở Bảng 1.10 [23]."
  - Thêm tài liệu [23]: Ragas, "Ragas Documentation: Available Metrics," https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/, truy cập tháng 11/2026.

**N9. "Với hai chỉ số có hai cột" viết chưa chính xác.**
- **Vị trí:** tr. 68, q:2697.
- **Căn cứ:** Bảng 3.5 có một cột "Điểm" chứa hai giá trị ngăn bằng "/". Ngoài ra "tính điểm thấp" chưa nói rõ câu bị từ chối được đưa vào chấm như thế nào. Tài liệu Ragas không nêu cách xử lý câu trả lời từ chối, nên cần nhóm xác nhận.
- **Đề xuất:** "Với hai chỉ số có hai giá trị, điểm tính trên mọi câu thấp hơn điểm tính trên câu có trả lời vì các câu hệ thống không trả lời được nhận điểm thấp." Thêm vào dòng CHỜ ở q:2700 vế "cách đưa câu bị từ chối vào chấm".

**N10. Kết luận mục 2 coi hai cơ chế chưa được kiểm chứng là "kết quả đạt được".**
- **Vị trí:** tr. 70, q:2760–2762: "Câu hỏi viết không dấu không còn bị từ chối nhầm…, và câu trả lời không có trích dẫn hợp lệ bị thay…"
- **Căn cứ:**
  - KH:29 và KH:33 mô tả đây là cơ chế đã cài đặt. Nhưng Bảng 3.3 không có ca nào kiểm tra câu không dấu hoặc nhánh 9a.
  - Bảng 1.6 (q:700–705) cam kết kiểm chứng bằng Recall@k trên các cặp câu có dấu và không dấu.
  - 1.2.3 a) (q:982–983) hứa "kết quả so sánh có, không có chuẩn hóa được trình bày ở Chương 3".
- **Đề xuất:**
  - Viết: "Hệ thống đã cài đặt việc so khớp phạm vi trên dạng bỏ dấu và bước thay câu trả lời không có trích dẫn hợp lệ" kèm dòng **[CHỜ: chạy lại 5 câu không dấu, viết tắt của khảo sát S-Link; số đo có, không có chuẩn hóa]**.
  - Đặt dòng CHỜ thứ hai ở 3.5.3.

**N11. 3.2.1 nói việc xem và sửa nội dung trích xuất "tương ứng bước (C) của Hình 1.1".**
- **Vị trí:** tr. 58, q:2411–2412.
- **Căn cứ:** bước (C) là kiểm tra nội dung **bản scan** do OCR trích xuất (2.2.3, q:1403–1405; Hình 2.14). Hệ thống hiện chưa phân biệt bản scan, và KH:25 không nêu sự tương ứng này. Đây là suy diễn.
- **Đề xuất:** "Trước khi tài liệu được chia đoạn, quản trị viên xem và sửa được nội dung trích xuất của mọi tài liệu; do chưa phân biệt bản scan, bước (C) của Hình 1.1 chưa được tách riêng."

**N12. Tiêu đề 3.2.1 có chữ "Thu thập" nhưng nội dung không có dữ kiện về thu thập và quy mô kho.**
- **Vị trí:** tr. 58, q:2408–2414.
- **Căn cứ:** quyển chưa có số tài liệu, số đoạn, nguồn và ngày thu thập. Những số này là quy mô thực nghiệm mà hội đồng luôn hỏi.
- **Đề xuất:** thêm **[CHỜ: nguồn, ngày thu thập, số tài liệu và số đoạn của kho thử nghiệm]**.

**N13. Kết luận mục 3 dẫn sai Chương 1 khi viết "chưa chọn trong đồ án (mục 1.2.3)".**
- **Vị trí:** tr. 71, q:2797–2798.
- **Căn cứ:** 1.2.3 b) (q:993–996) chỉ nêu hai cách, dựa trên quy tắc hoặc dùng LLM, và không nói đồ án không chọn cách dùng LLM.
- **Đề xuất:** "Ngoài ra, các nội dung Chương 1 đã xếp ngoài phạm vi (mục 1.1.4) và phương án viết lại bằng LLM nêu ở mục 1.2.3 b) có thể được phát triển tiếp."

**N14. 3.5.5 chưa nhận lời hứa của 1.2.4 về cách tính phân vị.**
- **Vị trí:** tr. 68, q:2704–2706.
- **Căn cứ:** 1.2.4 (q:1108–1109): "Chương 3 ghi rõ cách tính được dùng".
- **Đề xuất:** "Phân vị được tính theo hạng gần nhất như mục 1.2.4." Nếu nhóm chưa chốt cách tính thì đưa ý này vào dòng CHỜ.

**N15. Lý do 3.5.2 nêu cho việc chưa so sánh cấu hình mới đúng một nửa.**
- **Vị trí:** tr. 67, q:2669–2671: "…chưa được thực hiện, một phần vì bộ đoạn chia cố định chưa được tạo".
- **Căn cứ:** "một phần" để lửng lý do còn lại. Lý do đó đã có trong quyển: bộ dữ liệu gán nhãn chưa có (3.5.1).
- **Đề xuất:** "…chưa được thực hiện vì bộ đoạn chia cố định (mục 3.2.2) và bộ dữ liệu gán nhãn (mục 3.5.1) chưa có."

**N16. Vài chi tiết suy diễn nhẹ hoặc chưa có trong KH.**
- Mở đầu Chương 3 (tr. 57, q:2342) viết "giao diện đã hoàn thành", trong khi còn ba dòng CHỜ ảnh. Nên đổi thành "giao diện đã cài đặt".
- 3.2.3 (q:2434) viết "lưu cùng tin nhắn", còn KH:29 chỉ ghi "được lưu để kiểm tra". Nên bỏ "cùng tin nhắn", trừ khi Ngọc xác nhận.
- 3.3.2 (q:2539–2556) có các chi tiết màn hình như "ba mục", bộ lọc, các trường của màn hình tải lên và "tách theo hai cách chia". KH không có các chi tiết này, thầy cũng không có ảnh để đối chiếu, nên nhóm cần tự soát lại với ảnh a2–a8.

**N17. Bảng 3.1 ghi chức năng vào cột "Công nghệ".**
- **Vị trí:** tr. 57, q:2361–2363. Dòng "Máy chủ mô phỏng ứng dụng của trường" có giá trị "Ký danh tính sinh viên bằng khóa dùng chung", tức là một chức năng chứ không phải công nghệ.
- **Đề xuất:** đổi tên cột thành "Công nghệ, vai trò", hoặc thêm **[CHỜ: công nghệ của máy chủ mô phỏng]**.

**N18. Gọi tên riêng một thành viên trong văn bản học thuật.**
- **Vị trí:** 3.5.4, q:2677 ("được Khánh thực hiện"). Các dòng CHỜ q:2405 và q:2700 cũng có "(Khánh xác nhận)".
- **Đề xuất:** "Lượt đo chất lượng câu trả lời được thực hiện ngày 27/11/2026 bằng công cụ Ragas [15]." Ghi chú người xác nhận trong dòng CHỜ thì giữ được, vì các dòng này sẽ bị xóa ở bản cuối.

### b) Dấu hiệu văn bản AI

Thầy đã quét toàn bộ Chương 3 và Phần kết luận bằng mã Unicode U+2013 và U+2014: **không còn gạch ngang dài**. Các khoảng số "150-200", "CN01-CN09" dùng gạch nối thường, đúng quy định.

**A1. Lặp nguyên văn tám gạch đầu dòng hạn chế, và hướng phát triển là bản đảo nghĩa của từng dòng.**
- **Vị trí:** 3.6 (q:2724–2738) và Kết luận mục 2 (q:2766–2775) giống nhau từng chữ. Kết luận mục 3 (q:2779–2796) viết lại đúng tám dòng đó theo dạng "Chưa X" thành "X".
- **Dấu hiệu:** lặp cấu trúc, lạm dụng gạch đầu dòng, phần kết luận không tổng hợp mà chép lại.
- **Đề xuất:** 3.6 giữ danh sách chi tiết. Kết luận mục 2 viết thành đoạn văn gom ba nhóm, ví dụ:
  > "Hệ thống còn ba nhóm hạn chế (chi tiết ở mục 3.6). Thứ nhất, thực nghiệm chưa đầy đủ: chưa có bộ đoạn chia cố định nên chưa so được với RAG cơ bản đúng nghĩa. Thứ hai, một số quy tắc nghiệp vụ chưa được cài đặt: QT4, QT5 và việc từ chối câu đòi dữ liệu cá nhân (QT7); BM25 chưa tách từ tiếng Việt và xếp hạng lại mặc định chưa dùng cross-encoder. Thứ ba, một số điểm vận hành chưa hoàn chỉnh: cách xử lý khi Dịch vụ LLM lỗi, bản scan và tài liệu dài, trạng thái lưu trong bộ nhớ máy chủ, hủy bộ nhớ đệm theo nhóm tri thức và giao dịch kích hoạt phiên bản."

  Kết luận mục 3 cũng gom theo ba nhóm đó trong 3–4 câu, mỗi câu nêu việc cần làm, rồi đến bốn hướng mở rộng.

**A2. Ba lần nhắc "mục 1.3.3" trong hai đoạn liền nhau.**
- **Vị trí:** 3.1.2, tr. 58, q:2391, q:2395 và q:2397–2398.
- **Dấu hiệu:** lặp tham chiếu, câu có cảm giác ghép từ các ghi chú.
- **Đề xuất:** "Nhóm chọn lớp kết nối tự viết thay cho LangChain, trả lời câu hỏi còn để ngỏ ở mục 1.3.3, vì… Mô hình là phần cấu hình: quản trị viên chọn LLM, mô hình nhúng và mô hình xếp hạng lại trên trang quản trị, khóa API được mã hóa khi lưu. Bản chạy thử dùng LLM Gemini 2.5 Flash và mô hình nhúng gemini-embedding-001 với vector 1536 chiều, đúng cột vector ở mục 2.6."

**A3. Câu "siêu văn bản" nói về chính quyển.**
- **Vị trí:** mở đầu Chương 3, tr. 57, q:2342–2344: "Những phần chưa có số liệu được ghi rõ là đang chờ; …"
- **Dấu hiệu:** câu này nói về cách trình bày chứ không về nội dung, và sẽ thành thừa khi các dòng CHỜ được lấp.
- **Đề xuất:** giữ ở bản nháp, nhưng ghi nhớ xóa ở bản cuối. Chỉ giữ vế "những chức năng đã thiết kế nhưng chưa cài đặt được liệt kê ở mục 3.6."

**A4. Văn dịch: "để đo đóng góp riêng của nó".**
- **Vị trí:** 3.5.2, q:2667.
- **Đề xuất:** "…sau đó bật lần lượt từng cải tiến để đo đóng góp của từng cải tiến."

**A5. Công thức được diễn tả bằng một câu dài.**
- **Vị trí:** 3.2.4, q:2437–2440: "mỗi nhánh cộng vào điểm của đoạn một lượng bằng trọng số của nhánh chia cho (60 + thứ hạng của đoạn trong nhánh)".
- **Dấu hiệu:** câu dài, khó đọc, trong khi Chương 1 đã có công thức (1.4).
- **Đề xuất:** "…hợp nhất bằng RRF có trọng số, mở rộng công thức (1.4): điểm(d) = Σᵣ wᵣ / (60 + rankᵣ(d)), với w_vector đặt được (mặc định 0,65) và w_BM25 = 1 − w_vector." Nếu cần, đánh số công thức là (3.1).

**A6. Cụm đệm thừa.**
- **Vị trí:** 3.3.2, q:2555: "bộ đoạn chia cố định hiện chưa có đoạn nào, đúng với tình trạng ở mục 3.2.2".
- **Đề xuất:** "…bộ đoạn chia cố định hiện chưa có đoạn nào (mục 3.2.2)."

**A7. Bổ ngữ chung chung.**
- **Vị trí:** 3.6, q:2718, chữ "với đủ khung chat". Sửa chung với P1.

---

## PHẦN 3. MÂU THUẪN VỚI CHƯƠNG 1–2 (để user quyết)

User đã quyết định không sửa Chương 1 lượt này. Các mục dưới đây chỉ ghi lại để nhóm xử lý cùng đợt sửa theo góp ý của thầy.

**M1. BM25 trên văn bản đã tách từ tiếng Việt.**
- Chương 1 ghi đã tách từ ở: 1.2.2 b) (q:870–873), Bảng 1.6 (q:728), Bảng 1.11 (q:1167), 1.3.2 (q:1181), 1.3.4 (q:1237–1239, kèm lời hứa "Thư viện tách từ… được chọn và so sánh ở Chương 3") và 1.4 (q:1255).
- Chương 2 ghi đã tách từ ở: Bảng 2.3 (q:1448), UC07 bước 5 (q:1732), 2.5.2 (q:1818), 2.5.4 (q:1889) và cột `tokenized_text` ở 2.6 (q:2085).
- Chương 3 (3.2.4, q:2443) ghi BM25 hiện tách theo khoảng trắng. KH:121 đã ghi nhận điểm này.
- Lời hứa so sánh thư viện tách từ ở 1.3.4 chưa có chỗ nào nhận lời.

**M2. Hai bộ đoạn.**
- 1.2.2 a) (q:831) và q:894 ghi "Mỗi tài liệu trong hệ thống có hai bộ đoạn".
- Chương 2 ghi tương tự ở: UC07 hậu điều kiện và bước 4 (q:1721, 1730), 2.5.4 (q:1881–1882), 2.7.1 (q:2278, "hai bộ đoạn đã cùng nằm trong CSDL").
- Chương 3 (3.2.2) ghi chưa tạo bộ đoạn chia cố định.

**M3. Xếp hạng lại bằng cross-encoder.**
- Lời mở đầu (q:416–417), 1.2.2 e) và 1.3.3 (q:1209, "Mô hình xếp hạng lại là một cross-encoder đa ngôn ngữ") mô tả cross-encoder là thành phần của hệ thống. DA.md:109 (CN12) cũng vậy.
- Chương 3 (3.2.4) ghi mặc định dùng "điểm tổng hợp", cross-encoder chỉ là tùy chọn.

**M4. Hủy bộ nhớ đệm.**
- Theo nhóm tri thức khi nạp mới: 2.2.5 (q:1527), UC07 bước 6, 2.5.4 (q:1889–1891) và 2.8 (q:2330) thiết kế hủy theo nhóm. 3.2.7 ghi chưa cài.
- Khi xóa tài liệu:
  - 2.2.5 và 2.8 thiết kế hủy theo **nhóm**.
  - specs/2.2-usecase.md:48 và specs/2.6-csdl.md:29 ghi hủy theo **tài liệu**.
  - 3.2.7 chỉ viết "bị hủy khi… xóa tài liệu", không nói theo cách nào. Cần Ngọc xác nhận rồi ghi rõ ở 3.2.7. Báo cáo lần 1 vòng 3 cũng đã nhắc cập nhật specs về điểm này.
- Giao dịch: UC08 bước 6 (q:1776) và 1.3.4 (q:1218–1220) ghi "kích hoạt phiên bản và hủy bộ nhớ đệm trong cùng một giao dịch". Hạn chế cuối ở 3.6 ghi chưa gộp.

**M5. Quy tắc nghiệp vụ chưa cài.**
- QT4, QT5: Bảng 2.4 (q:1496–1506) mô tả cách đáp ứng.
- QT7: Bảng 2.4, UC02 4a và 2.5.3 mô tả việc từ chối dữ liệu cá nhân, trong khi ca 13 ở Bảng 3.3 chưa đạt.
- Chương 2 viết như đã có, Chương 3 ghi là hạn chế.

**M6. Khi Dịch vụ LLM lỗi.** UC02 8a (q:1654–1655) ghi "hệ thống báo lỗi, chỉ lưu thông báo lỗi". Hạn chế ở 3.6 ghi hệ thống trả các đoạn liên quan.

**M7. Bản scan.** 1.1.5 (q:639–642), 2.2.3 (q:1406–1408), UC07 3a và Hình 2.14 có nút quyết định cho bản scan. Chương 3 (3.2.1) ghi chưa phân biệt bản scan.

**M8. Tham số được chọn trên tập điều chỉnh.**
- 1.2.2 d), 1.2.2 e), 1.3.3 (q:1210–1211) và 2.5.3 (q:1866) ghi tham số được chọn trên tập điều chỉnh.
- Tập điều chỉnh chưa có (3.5.1). Ngưỡng ở 3.2.5 lại được hiệu chỉnh trên "bộ câu hỏi của nhóm". Xem thêm N4 và N5.

**M9. Chỉ số đánh giá.**
- 1.2.4 và Bảng 1.10 không có Context precision, Context recall, Answer correctness.
- "Tỷ lệ đúng" ở Chương 1 khác Answer correctness của Ragas (xem N8). Có thể bổ sung vào Chương 1 khi sửa, hoặc giữ định nghĩa ở 3.5.4 như đề xuất N8.

**M10. Số chiều vector.** 1.3.3 (q:1212–1214) và 2.6 dùng cột 1536 chiều, đổi số chiều thì phải đổi cột. Lượt đo dùng qwen3-embedding:0.6b, tối đa 1024 chiều. Xem N7.

**M11. Bộ câu dùng để so với S-Link.**
- 1.1.2 (q:496–498) hứa hỏi lại đúng 48 câu khảo sát.
- 3.5.6 (q:2708–2709) ghi "trên cùng tập kiểm tra và theo cùng tiêu chí chấm với bộ khảo sát", tức một tập khác.
- Nên ghi rõ cả hai: 48 câu khảo sát và tập kiểm tra.

**M12. Lời mở đầu đi trước nội dung.** Lời mở đầu (q:426–428) giới thiệu Chương 3 có "thực nghiệm đóng góp của từng cải tiến và so sánh với S-Link", trong khi cả hai phần đang ở trạng thái CHỜ. Câu này không sai về kế hoạch, nhưng cần soát lại khi chốt bản cuối.

---

## PHẦN 4. GHI NHẬN

- **G1. Mục lục và danh mục khớp thân bài.**
  - Tên mục 3.1–3.6 và Phần kết luận 1–3 khớp đúng `muc-luc.md:162–218`.
  - Số trang của 30 dòng mục lục Chương 3 và Kết luận, 10 dòng Hình 3.x và 5 dòng Bảng 3.x đều khớp thân bài (thầy kiểm tra bằng script).
  - Hình 3.1–3.10 và Bảng 3.1–3.5 đều được tham chiếu trong văn bản, đánh số liên tục.
- **G2. Tham chiếu chéo đúng.**
  - Bảng 2.5 (mục tiêu TTFT), Bảng 2.6 (Faithfulness ≥ 0,9) và Bảng 2.25 (các cờ) đều đúng nội dung được dẫn.
  - Các mã UC01–UC09 và nhánh 2a, 3a, 4a, 5a, 7a khớp Chương 2.
  - Mục 2.5.6 (đăng nhập), 2.2.5, 2.5.4 và QT1, QT2, QT3, QT7 dẫn đúng.
  - Riêng "bước (C) của Hình 1.1" chưa chính xác (N11).
- **G3. Số liệu khớp KH, không có số lạ.**
  - 12/13 ca, 1741/24/0 và 426 ca kiểm thử tự động.
  - Các bộ 100/300/56 câu.
  - Năm chỉ số Ragas và cấu hình đo (qwen3-embedding:0.6b, trọng số 0,5, tắt xếp hạng lại, 4 đoạn, gpt-4.1-mini).
  - Trọng số 0,65, từ điển 7 mục, hạn 7 ngày, tối đa 3 câu hỏi liên quan.
  - 3.5.3 không dùng số Ragas, đúng KH:81.
  - Hai cấu hình mô hình được ghi riêng, đúng QĐ mục 8.
- **G4. Các dòng CHỜ khớp kế hoạch.** Tất cả 17 dòng CHỜ trong KH đều có mặt và đặt đúng mục. Chỗ còn thiếu dòng CHỜ được nêu ở P2, N4–N7, N10, N12 và N14.
- **G5. Ảnh s4/s9b.** Không có câu nào mô tả nội dung câu trả lời trong hai ảnh, và cả hai đều có dòng CHỜ chụp lại. Riêng chú thích Hình 3.2(a) cần sửa (N1).
- **G6. Hạn chế và hướng phát triển.** Tám hạn chế khớp đúng KH:105–112, không thêm, không bớt. Hướng phát triển chỉ gồm khắc phục tám hạn chế đó và bốn ý được phép (viết lại bằng LLM, tích hợp S-Link, tự động thu thập thông báo, tra cứu dữ liệu cá nhân).
- **G7. Lời hứa của Chương 1 (KH mục 8).**
  - LangChain được trả lời ở 3.1.2, có lý do, không chê LangChain.
  - So sánh mô hình nhúng và mô hình xếp hạng lại có dòng CHỜ.
  - Hiện trạng tách từ được ghi đúng.
- **G8. Không gạch ngang dài; không dùng LangChain hay tên thư viện tách từ.** Đúng KH:23.
- **G9. Định nghĩa Ragas.** Định nghĩa Faithfulness và Answer relevancy ở 1.2.4, cùng nhận xét Context precision/recall khác Precision@k/Recall@k ở 3.5.4, đều đúng với tài liệu Ragas. Nguồn [15] có thật và đúng thông tin trích dẫn. Chỉ còn thiếu định nghĩa ba chỉ số mới (N8).
- **G10. Độ dài.** Chương 3 hiện dài 13 trang (tr. 57–69), so với dự kiến 22–25 trang (QĐ mục 2). Phần còn thiếu chủ yếu là 3.5. Phần kết luận dài 2 trang, đúng dự kiến.

---

## Kết luận

**Chưa đạt.** Còn 3 mục Phải sửa (P1–P3). Cả ba đều sửa được bằng vài câu hoặc thêm một dòng CHỜ, không cần dữ kiện mới, trừ việc bổ sung tiêu chí giao diện vào KH ở P2.

Thứ tự nên làm:
1. P1–P3.
2. N1–N10, vì đây là những câu hội đồng dễ hỏi nhất: ngưỡng, tham số, tái lập lượt đo Ragas, số chiều vector, định nghĩa chỉ số, "kết quả đạt được" chưa kiểm chứng.
3. Gom lại phần kết luận (A1).

Các mục M để user quyết khi sửa Chương 1–2 theo góp ý của thầy, trước hạn 15/12.

---

## Phản hồi của agent chính (vòng 1)
**Phải sửa**
- P1: đã sửa 3.6 và Kết luận mục 1 (Compose ba dịch vụ; ứng dụng vỏ Expo nằm ngoài).
- P2: đã thêm câu so sánh giao diện (mục 2.3.4) và dòng CHỜ ở 3.5.6; Kết luận mục 2 CHỜ thêm "giao diện". Báo user bổ sung kế hoạch mục 5.
- P3: đã sửa 3.5.4, 3.6 và Kết luận mục 2 theo đề xuất ("cao hơn mục tiêu nhưng chưa kiểm chứng trên tập kiểm tra").

**Nên sửa**
- N1–N4, N6–N15, N17, N18: đã sửa theo đề xuất (thêm các dòng CHỜ tương ứng; N14 đưa cách tính phân vị vào dòng CHỜ vì nhóm chưa chốt).
- N5: thêm công thức (3.1) bằng Office Math và dòng CHỜ về điểm tổng hợp, trọng số, N, k.
- N8: thêm định nghĩa 3 chỉ số và tài liệu Ragas Documentation (khóa ragasdoc).
- N16: sửa "đã cài đặt", bỏ "cùng tin nhắn"; các chi tiết 3.3.2 agent chính đã đối chiếu ảnh a2–a8 (bộ lọc, trường tải lên, "Chia theo cấu trúc / Chia cố định (0 đoạn)"), đổi "ba mục" thành "gồm các màn hình".
- A1: Kết luận mục 2, 3 viết lại thành đoạn văn theo ba nhóm; 3.6 giữ danh sách. A2, A4, A5, A6: đã sửa. A3: giữ ở bản nháp.
- M1–M12: chuyển user quyết.
