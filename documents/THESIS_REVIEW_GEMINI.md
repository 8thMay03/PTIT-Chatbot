# Academic Thesis Review

## 1. Review Metadata

- **Report title:** Nghiên cứu và xây dựng hệ thống hỏi đáp thông minh hỗ trợ sinh viên ứng dụng kỹ thuật RAG cải tiến *(Đồ án tốt nghiệp đại học — Học viện Công nghệ Bưu chính Viễn thông, Khoa Công nghệ thông tin 1; Nhóm thực hiện: Nguyễn Văn Ngọc, Nguyễn Quốc Khánh; GVHD: TS. Đào Ngọc Phong)*
- **Discipline:** Công nghệ thông tin / Hệ thống thông tin & Xử lý ngôn ngữ tự nhiên ứng dụng (Applied NLP / RAG Systems)
- **Academic level:** Đồ án tốt nghiệp đại học (Undergraduate Graduation Thesis)
- **Files reviewed:** `documents/Đồ án tốt nghiệp nhóm 5 - lần 2.docx` *(tệp báo cáo chính; các tệp nháp/đặc tả cũ hơn trong thư mục `documents/` không được trộn lẫn vào kết quả đánh giá để tránh sai lệch phiên bản)*
- **Review coverage:** Toàn bộ 100% nội dung tệp `.docx` đã được trích xuất và kiểm tra trực tiếp từ cấu trúc XML (607 đoạn văn, 33 bảng biểu, 13 công thức OMML, 13 header/footer, 12 bình luận Word nhúng trong tệp, và kiểm tra trực quan 20/21 hình ảnh nhúng gồm toàn bộ biểu đồ UML, lược đồ CSDL, kiến trúc, phiếu giao đề tài và ảnh chụp giao diện; trừ `image2.png` là logo Học viện ở trang bìa).
- **Review limitations:**
  - Tệp `.docx` không chứa thẻ ngắt trang kết xuất (`w:lastRenderedPageBreak`, dấu hiệu tệp được xuất từ Google Docs/trình soạn thảo trực tuyến), do đó không thể xác nhận độc lập số trang in thực tế; mọi dẫn chiếu vị trí sử dụng số mục/tiểu mục, số Bảng, số Hình, số Công thức và số trang **theo Mục lục** của tài liệu.
  - Phản biện được thực hiện độc lập dựa trên nội dung báo cáo (`Đồ án tốt nghiệp nhóm 5 - lần 2.docx`), không chấm thay bằng mã nguồn repository để đảm bảo đánh giá đúng những gì báo cáo chứng minh được; các điểm cần đối chiếu thêm với mã nguồn/dữ liệu gốc được phân loại rõ là mục cần kiểm chứng.
  - Không thực hiện kiểm tra trùng lặp văn bản tự động (Turnitin/plagiarism check) và không chạy lại thực nghiệm.
- **Review date:** 15/12/2026

---

## 2. Executive Summary

- **Overall quality assessment:** Đây là một đồ án tốt nghiệp đại học có **nền tảng kỹ thuật phần mềm khá tốt, văn phong học thuật rõ ràng, chặt chẽ và đặc biệt đáng ghi nhận ở tính trung thực khoa học** (nhóm công khai báo cáo đầy đủ các chỉ tiêu chưa đạt, hạn chế dữ liệu và thiên lệch của câu hỏi do LLM sinh thay vì che giấu). Tuy nhiên, báo cáo hiện tồn tại **khoảng cách nghiêm trọng giữa mục tiêu nghiên cứu–thực nghiệm đặt ra ở Chương 1–2 với bằng chứng thực nghiệm thực tế ở Chương 3**, đồng thời còn nhiều điểm mất đồng bộ giữa thiết kế–cài đặt–hình minh họa và các lỗi vệ sinh tài liệu trước khi nộp.
- **Strongest aspects:**
  1. **Truy vết yêu cầu rõ ràng và có hệ thống:** Mạch lập luận từ khảo sát thực tế 48 câu hỏi trên PTIT S-Link (Mục 1.1.2) → 6 bài toán (Mục 1.1.5) → 14 chức năng `CN01–CN14` và 7 quy tắc nghiệp vụ `QT1–QT7` → thiết kế UML, biểu đồ tuần tự 46 bước và CSDL 14 bảng (Chương 2) rất mạch lạc.
  2. **Thiết kế kỹ thuật có chiều sâu ở cấp độ đại học:** Cơ chế chống tranh chấp ghi/hủy bộ nhớ đệm bằng `cache_epoch` kết hợp khóa chia sẻ theo thứ tự cố định chống deadlock (Mục 2.6.1), định nghĩa `Coverage@k` theo nhóm bằng chứng để so sánh công bằng giữa hai chiến lược chia đoạn (Mục 1.2.4), sử dụng bộ chấm khác họ mô hình (`deepseek-v4.1-flash` chấm `gpt-4o-mini`, Mục 3.5.4), và hệ thống kiểm thử tự động quy mô lớn (2.582 ca backend, 327 ca frontend).
  3. **Tính trung thực và trích dẫn sạch:** 23/23 tài liệu tham khảo khớp hoàn toàn 1-1 giữa trích dẫn trong văn bản và danh mục cuối quyển; các công thức (1.1)–(1.12) và (3.1) chính xác về toán học; không có dấu hiệu thổi phồng số liệu.
- **Most important weaknesses:**
  1. **Thực nghiệm không chứng minh được phần lớn cải tiến cốt lõi đã đề ra (`F-001` — CRITICAL):** Kho thực nghiệm chỉ có **01 tài liệu duy nhất** (`Sổ tay sinh viên khóa D26`), toàn bộ 152 câu hỏi do LLM tự sinh (không có câu hỏi thực của sinh viên), không chạy thực nghiệm cắt bỏ (ablation) dù đã thiết kế 11–12 cờ cấu hình, **tắt tách từ tiếng Việt khi chạy BM25** trái với cơ sở lý thuyết Chương 1, 4/6 cải tiến trọng tâm (không dấu/viết tắt, hỏi nối tiếp, lọc khóa–ngành–phiên bản, tách từ tiếng Việt) hoàn toàn chưa được đo lường, và không có đánh giá thủ công (human evaluation) cho tỷ lệ trả lời đúng hay kiểm chứng độ trung thực.
  2. **Không đạt hầu hết chỉ tiêu phi chức năng tự đề ra và thiết kế phép đo tốc độ/so sánh S-Link bị nhiễu (`F-002` — MAJOR):** 4/5 chỉ tiêu định lượng tại Bảng 2.4–2.5 không đạt hoặc chưa đo (`TTFT p50 = 3,04 s > 2 s`; `Cache hit = 2,8 s > 1 s` không có giải thích nguyên nhân; `Faithfulness = 0,893 < 0,9`; `Tỷ lệ từ chối đúng = 69,6% < 90%`). Bảng 3.8 so sánh S-Link trên 10 câu nhưng 7/10 câu bị hệ thống của nhóm từ chối (trên 3 câu trả lời thật, hệ thống chậm hơn S-Link ở TTFT: trung vị 3,97 s so với 3,55 s); Bảng 3.9 ghi "Chưa khảo sát" 4/7 tiêu chí giao diện S-Link dù nhóm đã có 48 ảnh chụp và dữ liệu TTFT/Tổng thời gian của S-Link.
  3. **Nhiều mâu thuẫn giữa thiết kế, cài đặt và ảnh minh họa (`F-003` — MAJOR):** CSDL (Hình 2.5) thiếu cột quan hệ đoạn cha–đoạn con dù Chương 1 và Chương 3 mô tả parent-child chunking; chức năng xóa tài liệu là xóa cứng (`Ca 7 Chưa đạt`), phá vỡ thiết kế xóa mềm và gây tự kích hoạt lại bản cũ; Hình 3.3b hiển thị `988 / 339` đoạn trong khi văn bản ngay dưới ghi `1.017 / 327` đoạn; Hình 3.5 hiển thị 12 cờ (Bảng 2.10 chỉ có 11) và ghi rõ `CHUNK_STRATEGY: "Chưa có tác dụng, đang chờ bộ đoạn chia cố định"`; kiến trúc (Hình 2.6) không thể hiện API Reranker bên ngoài và dịch vụ Ollama cục bộ.
  4. **Thiếu thông số tái lập và còn 12 bình luận nháp trong tệp `.docx` (`F-004`, `F-006`):** Thiếu prompt hệ thống, kích thước chia đoạn cố định, cơ chế phát hiện ngoài phạm vi/chèn lệnh, công thức chuẩn hóa BM25, phụ lục dữ liệu; còn sót 12 bình luận trao đổi nội bộ trong tệp Word và nghi vấn sai lệch Mã SV `B21DCCN456` với lớp `D22CNPM06` ở chân trang.
- **Readiness for submission:** **Chưa sẵn sàng nộp bản chính thức — Cần chỉnh sửa thực chất (Substantial Revision Recommended).** Với nền tảng mã nguồn và các cờ cấu hình đã có sẵn, nhóm hoàn toàn có thể nâng đồ án lên mức Tốt (80–85+) nếu thực hiện đúng lộ trình P0–P1 trước khi nộp và bảo vệ.
- **Confidence in assessment:** **Cao (High)** đối với toàn bộ lỗi nội tại của báo cáo, nhất quán liên chương, phương pháp thực nghiệm và hình vẽ/bảng biểu; **Trung bình (Medium)** đối với một số chi tiết cần đối chiếu mã nguồn/hành chính (đã gắn nhãn mục cần kiểm chứng).

---

## 3. Scorecard

| Dimension | Weight | Score | Assessment | Evidence |
|---|---:|---:|---|---|
| Problem formulation and objectives | 10 | 8.5 | Tốt; bài toán thực tế, bám khảo sát 48 câu trên S-Link, phạm vi rõ ràng. Trừ điểm nhẹ do mục tiêu đặt rộng (6 nhóm tri thức, đa khóa) nhưng Chương 3 thu hẹp mạnh và còn dẫn chiếu "bản mô tả bài toán" ngoài quyển. | Mục 1.1.1–1.1.6; Bảng 1.1–1.5; Mở đầu |
| Literature review and research positioning | 10 | 6.5 | Cơ sở lý thuyết nền tảng chính xác, trích dẫn [1]–[15] uy tín. Trừ điểm do thiếu mục tổng quan công trình liên quan (chatbot học vụ/tiếng Việt/RAG chuyên ngành), trình bày thiên về giáo trình hơn là so sánh phê phán các phương án, và lệch giữa tài liệu trích dẫn với công cụ thực dùng. | Mở đầu; Mục 1.2.1–1.2.4; Tài liệu tham khảo [1]–[23] |
| Methodology and theoretical correctness | 15 | 11.5 | 13 công thức toán học đúng; thiết kế `cache_epoch`, `Coverage@k`, hai ngưỡng từ chối hợp lý. Trừ điểm do bỏ tách từ tiếng Việt khi thực nghiệm BM25 (ngược Mục 1.2.2b), chưa mô tả thuật toán kiểm soát phạm vi/chèn lệnh, chuẩn hóa BM25 và luật multi-query; đệm số 0 vector chưa tối ưu; lệch nhẹ công thức (1.12) với cách tính trung vị ở 3.5.5. | Mục 1.2.2–1.2.4; Công thức (1.1)–(1.12), (3.1); Mục 2.6.1, 3.2.3–3.2.5 |
| Technical implementation or research execution | 15 | 11.0 | Xây dựng được hệ thống hoàn chỉnh (FastAPI, PostgreSQL+pgvector, React/TS, Expo WebView, Docker) với 2.582 + 327 ca test tự động. Trừ điểm do lỗi xóa cứng (`Ca 7`), thiếu cột cha–con trong Hình 2.5, Hình 3.5 còn ghi `CHUNK_STRATEGY` chưa có tác dụng, sai lệch số đoạn Hình 3.3b (`988/339` vs `1.017/327`), thiếu Reranker API/Ollama ở Hình 2.6, 2 ca test tự động lỗi và thiếu ca kiểm thử `UC04`. | Chương 2 (Hình 2.1–2.6, Bảng 2.9–2.10); Chương 3 (Mục 3.1–3.4, Hình 3.1–3.5, Bảng 3.3) |
| Experiments and evaluation | 15 | 7.5 | Có tư duy chia tập điều chỉnh/kiểm tra tránh rò rỉ dữ liệu ngưỡng và dùng LLM chấm khác họ. Trừ điểm nặng do kho chỉ có 1 tài liệu, 152 câu đều do LLM sinh, không chạy ablation, 4/6 cải tiến chưa được đo, không chấm tay độ chính xác/trung thực, không đo `Precision@k`/kiểm định thống kê, phép đo tốc độ/S-Link bị nhiễu (7/10 từ chối) và Bảng 3.9 thiếu 4/7 tiêu chí S-Link. | Mục 3.5.1–3.5.6; Bảng 3.4–3.9 |
| Results, discussion, and conclusions | 15 | 10.0 | Rất trung thực khi báo cáo các chỉ tiêu không đạt và tránh kết luận quá đà về S-Link. Trừ điểm do 4/5 chỉ tiêu Bảng 2.4–2.5 không đạt/chưa kiểm chứng; Mục 3.5.7 phân tích lỗi quá sơ sài (1 đoạn, không có ví dụ thực tế); không lý giải nguyên nhân cache hit chậm 2,8 s hay 30,4% câu không đáp án lọt ngưỡng; chưa bàn về định tuyến nhầm phòng ban ở Hình 3.2d. | Mục 3.5.3–3.5.7, 3.6; Kết luận; Hình 3.2d |
| Academic writing and structure | 8 | 6.5 | Bố cục 3 chương hợp lý, diễn đạt tiếng Việt rõ ràng, súc tích, không gãy tham chiếu mục. Trừ điểm do còn sót 12 bình luận Word trao đổi nội bộ, văn phong còn dấu vết bản đề cương/nháp, và một số lỗi hình vẽ/chú thích (Hình 2.1 đè mũi tên, Hình 3.4 thiếu ảnh danh sách sau cập nhật). | Toàn văn; `word/comments.xml`; Hình 1.1, 2.1, 3.1b, 3.4 |
| References, reproducibility, and integrity | 7 | 4.5 | Trích dẫn 100% khớp danh mục [1]–[23], trung thực học thuật tốt. Trừ điểm do khó tái lập (thiếu prompt, thiếu kích thước chia cố định, thiếu nhà cung cấp/phiên bản mô hình và siêu tham số HNSW/BM25, thiếu phụ lục dữ liệu); thiếu ngày truy cập website [16]–[23]; lỗi hành chính cần kiểm chứng (Mã SV `B21DCCN456` vs `D22CNPM06`, thiếu phiếu giao đề tài của SV thứ 2, để trống ngày ký). | Trang bìa; `image15.png`, `image4.png`; Footers; Mục 3.1–3.2, 3.5; Tài liệu tham khảo |
| Contribution and overall coherence | 5 | 3.5 | Có giá trị ứng dụng thực tế tại PTIT và đóng gói sản phẩm tốt ở mức đồ án kỹ sư/cử nhân. Trừ điểm do độ vênh lớn giữa phạm vi–đóng góp hứa hẹn ở Chương 1–2 và mức độ chứng minh thực nghiệm ở Chương 3. | Mở đầu; Bảng 1.6; Mục 3.5–3.6; Kết luận |
| **TOTAL** | **100** | **69.0** | **Mức 60–69 (Significant weaknesses; substantial revision recommended)** — Gần ngưỡng Chấp nhận (70), cần khắc phục dứt điểm phần thực nghiệm, đồng bộ thiết kế–cài đặt và vệ sinh bản thảo trước khi nộp. | Tổng hợp F-001 đến F-007 và M-01 đến M-08 |

*Ghi chú chấm điểm:* Không có tiêu chí nào thuộc diện `N/A`. Để tránh trừ điểm kép cùng một nguyên nhân gốc, điểm trừ về thiết kế thực nghiệm (`F-001`, `F-002`) tập trung chủ yếu ở chiều *Experiments and evaluation* (7,5/15), trong khi chiều *Results, discussion, and conclusions* (10,0/15) đánh giá chất lượng diễn giải kết quả, phân tích lỗi và tính trung thực.

---

## 4. Critical Findings

### [F-001] Thực nghiệm chưa chứng minh được các cải tiến cốt lõi của đề tài (kho 1 tài liệu, 100% câu hỏi do LLM sinh, thiếu ablation, tắt tách từ tiếng Việt và thiếu đánh giá thủ công)

- **Severity:** CRITICAL
- **Category:** Experimental Design / Claim-Evidence Alignment / Methodology
- **Location:** Mở đầu (trang 1–2 theo Mục lục); Mục 1.1.3, 1.1.6 (Bảng 1.6); Mục 1.2.2b, 1.2.4; Mục 3.2.1, 3.2.4; Mục 3.5.1–3.5.4 (Bảng 3.4–3.6); Mục 3.6; Kết luận.
- **Evidence:**
  - Mục 1.1.3 khẳng định mục tiêu: *"xây dựng hệ thống hỏi đáp ứng dụng kỹ thuật... RAG khắc phục ba hạn chế của S-Link và đo được mức cải thiện bằng số liệu... hiểu được câu không dấu, viết tắt, câu hỏi nối tiếp, trả lời theo văn bản đang có hiệu lực và đúng khóa, ngành"*. Bảng 1.6 đặt kế hoạch kiểm chứng riêng cho 6 cải tiến.
  - Thực tế Chương 3 (Mục 3.2.1 & 3.5.2): *"Kho thực nghiệm dùng cho mọi số đo ở mục 3.5 gồm 1 tài liệu là Sổ tay sinh viên khóa D26"*; *"Kho thực nghiệm chỉ có một tài liệu, nên lượt đo chưa đo được tác dụng của gắn khóa, ngành và của viết lại câu hỏi nối tiếp"*; *"Lượt đo cũng chưa bật, tắt riêng từng cờ ở Bảng 2.10"*.
  - Mục 3.5.1: *"Câu hỏi do LLM sinh từ nội dung Sổ tay"* (toàn bộ 152 câu, không có câu hỏi thực của sinh viên, không có nhóm câu không dấu/viết tắt hay câu nối tiếp).
  - Mục 3.2.4: *"BM25 hỗ trợ tách từ tiếng Việt trước khi tính điểm như mô tả ở mục 1.2.2, nhưng lượt đo ở mục 3.5 tách từ theo khoảng trắng."* (Trực tiếp mâu thuẫn với lập luận ở Mục 1.2.2b và Mục 1.3.4 vốn nhấn mạnh tách từ tiếng Việt là thiết yếu cho BM25).
  - Mục 3.5.3 & 3.5.4: *"Precision@k theo nhãn văn bản gốc (công thức (1.6)) chưa được tính"*; *"chênh lệch giữa hai cấu hình cũng chưa được kiểm định ý nghĩa thống kê"*; *"Hai chỉ số Ragas do LLM chấm và chưa được kiểm chứng bằng chấm tay; tỷ lệ trả lời đúng so với đáp án chuẩn cũng chưa được chấm tay"*; *"việc đoạn được trích có thực sự hỗ trợ nội dung câu trả lời chưa được chấm tay."*
- **Problem:** Có sự đứt gãy nghiêm trọng giữa đóng góp trung tâm mà đề tài tuyên bố (RAG cải tiến xử lý 6 bài toán đặc thù tiếng Việt và đa văn bản/đa khóa của PTIT) với bằng chứng thực nghiệm thực tế:
  1. **4/6 cải tiến cốt lõi hoàn toàn không được kiểm chứng thực nghiệm** (chuẩn hóa không dấu/viết tắt, viết lại câu nối tiếp, ưu tiên khóa/ngành & quản lý phiên bản/hết hạn, tách từ tiếng Việt cho BM25).
  2. **Không có thực nghiệm cắt bỏ (ablation study):** Do bật đồng thời tất cả cải tiến còn lại (chia đoạn cha–con theo Điều/Khoản + BM25 + multi-query + reranker), không thể biết kỹ thuật nào thực sự tạo ra mức tăng `hit@1` (+27,4 điểm %) và `MRR` (+22,1 điểm %) — đặc biệt liệu chỉ cần chia đoạn theo cấu trúc hay reranker đã đủ hay chưa.
  3. **Thiên lệch dữ liệu đánh giá (synthetic & single-document bias):** Câu hỏi do LLM sinh trực tiếp từ văn bản thường giữ sát từ vựng và cấu trúc câu của tài liệu gốc, tạo lợi thế nhân tạo cho BM25 và chia đoạn cấu trúc so với câu hỏi tự nhiên của sinh viên; ngoài ra, kho 1 tài liệu loại bỏ hoàn toàn thách thức nhiễu liên văn bản (cross-document confusion giữa các khóa D21–D26 hoặc giữa các năm học).
  4. **Thiếu ground-truth chất lượng câu trả lời:** Việc không chấm tay một mẫu tối thiểu (ví dụ 30–50 câu) cho cả *Tỷ lệ trả lời đúng* và *Độ trung thực / chất lượng trích dẫn* khiến toàn bộ kết quả ở Bảng 3.6 phụ thuộc hoàn toàn vào một LLM judge chưa hiệu chuẩn (`deepseek-v4.1-flash`).
- **Why it matters:** Dù nhóm rất trung thực khi liệt kê các hạn chế này ở Mục 3.6 và Kết luận, việc thừa nhận thiếu bằng chứng không thể thay thế cho chính bằng chứng đó. Tại hội đồng bảo vệ, kết luận về hiệu quả của "RAG cải tiến" sẽ rất khó đứng vững nếu không tách được đóng góp của từng kỹ thuật và không kiểm chứng trên câu hỏi sát thực tế hơn.
- **Impact:** Làm suy yếu trực tiếp tính thuyết phục của đóng góp nghiên cứu cốt lõi trong tiêu đề đồ án.
- **Recommended correction:**
  1. **Chạy thực nghiệm cắt bỏ (Ablation study) ngay trên bộ dữ liệu hiện có** (hệ thống đã có sẵn các cờ ở Bảng 2.10!): tối thiểu 5 cấu hình lũy tiến: (i) Naive RAG (Fixed + Vector), (ii) Legal/Parent-Child + Vector, (iii) + BM25 Hybrid (kèm thử bật tách từ tiếng Việt vs tách khoảng trắng), (iv) + Multi-query, (v) + Reranker; báo cáo kèm `Precision@4`, độ trễ tăng thêm và kiểm định ý nghĩa thống kê ghép cặp (paired bootstrap hoặc McNemar/Wilcoxon test).
  2. **Mở rộng tối thiểu 2–3 tài liệu thực khác khóa/chủ đề** (nhóm đã nhắc ở Mục 3.2.1 có "kho chạy thử gồm sổ tay sinh viên các khóa và các hướng dẫn thủ tục") và bổ sung một tập kiểm tra nhỏ có chủ đích (ví dụ 20–30 câu không dấu/viết tắt + 15–20 câu nối tiếp + 15–20 câu phụ thuộc khóa/ngành) để đo thực chất các cải tiến trong Bảng 1.6.
  3. **Chấm tay độc lập (2 thành viên chấm rồi tính độ đồng thuận Cohen's kappa)** trên một mẫu đại diện (tối thiểu 40–50 câu trong tập kiểm tra) để báo cáo *Tỷ lệ trả lời đúng*, kiểm chứng độ tương quan với Ragas Faithfulness và xác minh trích dẫn thực sự hỗ trợ ý trả lời.
- **Verification method:** Bảng ablation đầy đủ + bảng đối chiếu chấm tay và kiểm định thống kê trong Mục 3.5; mọi cải tiến trong Bảng 1.6 đều có số đo tương ứng hoặc được thu hẹp phạm vi tuyên bố rõ ràng từ Chương 1.
- **Confidence:** High
- **Related findings:** F-002, F-004

---

## 5. Major and Moderate Findings

### [F-002] Không đạt hầu hết chỉ tiêu hiệu năng/độ tin cậy tự đề ra, phép đo tốc độ & so sánh S-Link bị nhiễu và thiếu lý giải bất thường cache 2,8 s

- **Severity:** MAJOR
- **Category:** Experimental Design / Results and Analysis
- **Location:** Mục 2.3.1–2.3.2 (Bảng 2.4–2.5); Mục 3.2.5; Mục 3.4; Mục 3.5.4–3.5.6 (Bảng 3.6–3.9).
- **Evidence:**
  - **Không đạt mục tiêu định lượng (Bảng 2.4, 2.5 vs Bảng 3.6, Mục 3.5.5):**
    - `Faithfulness`: `0,893` (Mục tiêu `≥ 0,9` → Chưa đạt).
    - `Tỷ lệ từ chối đúng`: `69,6%` (`16/23`, Mục tiêu `≥ 90%` → Chưa đạt nghiêm trọng, thấp hơn 20,4 điểm %).
    - `TTFT p50` khi truy xuất và sinh: báo cáo `3,04 s` (Mục tiêu `≤ 2 s` → Chưa đạt); `TTFT p95 ≤ 8 s` chưa đo trên tập kiểm tra.
    - `Cache hit p95 ≤ 1 s`: đo 1 lần duy nhất ở Ca 3 đạt **`2,8 s`** (chậm gấp 2,8 lần mục tiêu, chưa đo `p95`).
  - **Nhiễu trong Bảng 3.8 và vi phạm điều kiện đo Bảng 2.4:** Trong 10 câu hỏi của Bảng 3.8, **7/10 câu bị hệ thống của nhóm từ chối** (không gọi LLM sinh câu trả lời). Trung vị `TTFT = 3,04 s` và `Tổng = 3,05 s` bị kéo thấp bởi 7 câu từ chối (`2,61–3,60 s`). Trên **3 câu hệ thống thực sự trả lời** (*Học phí ngành CNTT?*, *Học bổng loại A?*, *Xin giấy xác nhận SV?*), TTFT của hệ thống là `[5,90; 3,97; 3,37] s` (trung vị **`3,97 s`**) — **chậm hơn S-Link** (`[3,55; 2,56; 4,75] s`, trung vị **`3,55 s`**), và tổng thời gian là `[7,99; 6,43; 5,41] s` (trung vị **`6,43 s`** vs S-Link **`6,42 s`**). Dù nhóm có lưu ý ở Mục 3.5.6 rằng chưa đủ căn cứ kết luận nhanh hơn S-Link, Mục 3.5.5 vẫn lấy con số `3,04 s` từ 10 câu hỗn hợp này để đối chiếu với Bảng 2.4 (vốn yêu cầu đo trên tập kiểm tra khi *phải truy xuất và sinh*).
  - **Bất thường chưa được giải thích ở bộ nhớ đệm (`2,8 s`):** Mục 3.4 (`Ca 3`) và Mục 3.5.5 ghi nhận trả lời từ bộ nhớ đệm mất `2,8 s` (so với `13,9 s` lần đầu) nhưng **không hề phân tích nguyên nhân** vì sao một phép tra cứu giá trị băm chính xác trong PostgreSQL cục bộ (Bảng 1.9: *"Một phép tra theo giá trị băm"*) lại tốn gần 3 giây.
  - **Bảng 3.9 mâu thuẫn với dữ liệu chính nhóm đã thu thập:** Bảng 3.9 ghi `"Chưa khảo sát"` cho 4/7 tiêu chí giao diện của S-Link (*Câu hỏi gợi ý dạng nút bấm*, *Lịch sử hội thoại*, *Hiển thị dần câu trả lời*, *Trạng thái riêng khi đang tải/lỗi*), trong khi Mục 1.1.2 nêu rõ nhóm đã có **48 ảnh chụp màn hình S-Link**, và ngay tại **Bảng 3.8**, nhiều câu trên S-Link có chênh lệch lớn giữa `TTFT` và `Tổng` (ví dụ *Học bổng loại A?*: `2,56 s` vs `6,83 s`; *KHMT học môn gì?*: `3,19 s` vs `8,86 s`), cho thấy trực tiếp hành vi hiển thị dần (streaming) của S-Link!
- **Problem:** Quy trình đánh giá hiệu năng và đối chứng với S-Link thiếu nhất quán với tiêu chí nghiệm thu ở Chương 2; đồng thời nhóm bỏ qua việc chẩn đoán một nút cổ chai kỹ thuật rất bất thường (cache hit tốn 2,8 s) và bỏ trống các tiêu chí quan sát được của S-Link trong Bảng 3.9.
- **Why it matters:** "Tối ưu tốc độ phản hồi" và "khắc phục 3 hạn chế của S-Link" là trụ cột mục tiêu của đồ án (Mục 1.1.3 & Phiếu giao đề tài `image15.png`). Nếu câu trả lời có cache vẫn mất 2,8 s và câu trả lời đầy đủ chậm hơn S-Link, lợi thế tốc độ của hệ thống không được chứng minh.
- **Impact:** Làm suy yếu trực tiếp đánh giá về chất lượng thực nghiệm và giá trị thực tiễn của hệ thống.
- **Recommended correction:**
  1. Đo lại `TTFT` và tổng thời gian (`p50`, `p95`) tách bạch trên tập kiểm tra (tối thiểu 30–50 câu **thực sự được trả lời** khi cache rỗng, và đo lại cùng tập khi **trúng cache**).
  2. Hồ sơ hóa (profile) luồng cache hit để giải thích và khắc phục nguyên nhân mất `2,8 s` (kiểm tra xem có gọi LLM ở bước chuẩn hóa/viết lại/kiểm tra phạm vi trước bước tra cache hay không, hoặc độ trễ từ bước SSE/rendering).
  3. So sánh S-Link (Bảng 3.8) bằng tập câu hỏi mà **cả hai hệ thống đều có dữ liệu trả lời** (hoặc tách rõ 2 nhóm trả lời/từ chối), và điền đầy đủ Bảng 3.9 dựa trên 48 ảnh chụp màn hình và quan sát trực tiếp ứng dụng S-Link.
- **Verification method:** Bảng phân rã thời gian tách biệt cho luồng *answered (cache miss)* và *cache hit* kèm `p50/p95`; giải thích kỹ thuật rõ ràng cho độ trễ cache; Bảng 3.9 không còn các ô "Chưa khảo sát" cho tiêu chí quan sát trực quan được.
- **Confidence:** High
- **Related findings:** F-001, F-004

---

### [F-003] Nhiều mâu thuẫn giữa thiết kế (Chương 2), cài đặt thực tế (Chương 3) và hình ảnh minh họa

- **Severity:** MAJOR
- **Category:** Cross-Chapter Consistency / Technical Implementation / System Design
- **Location:** Hình 1.1 (phần 1); Mục 1.2.2a, 1.3.4; Mục 2.1 (Bảng 2.1), 2.2.3, 2.3.3, 2.6.1–2.6.2 (Hình 2.5), 2.7 (Bảng 2.10, Hình 2.6); Mục 3.1.1–3.1.2, 3.2.2, 3.3.2 (Hình 3.3b, Hình 3.5), 3.4 (Bảng 3.3), 3.5.2.
- **Evidence:**
  1. **Thiếu cấu trúc đoạn cha–đoạn con trong Lược đồ CSDL:** Mục 1.2.2a, 3.2.2 và 3.5.2 mô tả cơ chế `parent-child chunking` (*"mỗi đoạn con trỏ tới đoạn cha dài hơn chứa nó. Khi một đoạn con được chọn, đoạn cha được đưa vào LLM"*), nhưng trong **Hình 2.5 (Lược đồ CSDL)** và Mục 2.6.1, bảng `chunks` chỉ có các cột `(id, document_id, chunk_strategy, chunk_index, start_offset, end_offset, section_path, content, tokenized_text, embedding, academic_year, expiry_date)` — hoàn toàn **không có cột `parent_id`, `chunk_level` hay `parent_content`**.
  2. **Thiết kế xóa mềm vs. cài đặt xóa cứng (`Ca 7 Chưa đạt`):** Mục 1.3.4, 2.2.3 và 2.6.1 nhấn mạnh xóa tài liệu phải là **xóa mềm** (`status = deleted`) để sinh viên mở lại hội thoại cũ vẫn xem được nguồn trích dẫn (`UC03`, `QT1`). Thực tế Mục 3.4 ghi nhận: *"Ca 7 chưa đạt: thao tác xóa đang xóa hẳn tài liệu, các đoạn và tệp nguồn khỏi CSDL... khi xóa bản mới nhất, bản trước tự hiệu lực lại."* Hành vi tự kích hoạt lại bản cũ đã bị thay thế còn có nguy cơ **vi phạm trực tiếp quy tắc `QT3`** (dùng lại văn bản đã lỗi thời).
  3. **Sai lệch số đoạn giữa văn bản và ảnh chụp giao diện (Hình 3.3b):** Mục 3.2.1, 3.2.2, 3.3.2 và 3.5.2 đều báo cáo Sổ tay sinh viên D26 có **`1.017` đoạn theo Điều/Khoản** và **`327` đoạn chia cố định**, nhưng ảnh chụp màn hình **Hình 3.3b** (`image6.png`) ngay tại Mục 3.3.2 hiển thị rõ hai thẻ: **`Theo Điều, Khoản (988)`** và **`Chia cố định (339)`** — và không có một câu giải thích nào cho sự chênh lệch này.
  4. **Mâu thuẫn cờ cấu hình và trạng thái chưa hoàn thiện trên giao diện (Hình 3.5 vs Bảng 2.10):** **Bảng 2.10** liệt kê **11 cờ**, trong khi **Hình 3.5** (`image8.png`) hiển thị **12 cờ** (có thêm `MULTI_QUERY_USE_LLM` — *"Tạo nhiều truy vấn bằng LLM"*). Nghiêm trọng hơn, ngay trên **Hình 3.5**, mục `Cách chia đoạn (CHUNK_STRATEGY)` hiển thị dòng trạng thái: **`"Chưa có tác dụng, đang chờ bộ đoạn chia cố định"`**, mâu thuẫn trực tiếp với khẳng định ở Mục 3.2.2 và 3.3.2 rằng bộ đoạn chia cố định đã được tạo và hoạt động.
  5. **Kiến trúc tổng thể thiếu hai dịch vụ mô hình thực tế:** **Bảng 2.1**, **Hình 2.4** và **Hình 2.6** chỉ mô hình hóa duy nhất `Dịch vụ LLM` ở bên ngoài, trong khi Mục 3.1.1–3.1.2 cho thấy hệ thống thực tế gọi thêm **API Reranker bên ngoài** (`Qwen3-Reranker-0.6B`, nguyên nhân chính gây trễ 0,78–0,86 s) và chạy **dịch vụ Ollama cục bộ trên máy chủ GPU** (`qwen3-embedding:0.6b`, không nằm trong 3 container Docker Compose ở Bảng 3.1).
  6. **Mâu thuẫn bảo mật ở Hình 1.1 (phần 1):** Bước `(1)` trong Hình 1.1 (phần 1, `image12.png`) ghi *"Sinh viên gửi câu hỏi (kèm lịch sử hội thoại)"*, trái ngược với yêu cầu bảo mật tại Mục 2.3.3: *"Khung chat chỉ gửi câu hỏi kèm mã hội thoại, máy chủ tự đọc lịch sử... nên khung chat không sửa được lịch sử."*
  7. **Tồn đọng lỗi kiểm thử:** Bộ kiểm thử tự động phía máy chủ còn **2 ca lỗi** (do sai khác đầu ra trích xuất trên Sổ tay D26) và 1 ca bỏ qua; use case `UC04` (*Chọn câu hỏi gợi ý*) không có ca kiểm thử nào trong Bảng 3.3.
- **Problem:** Báo cáo và hệ thống bị lệch pha giữa nhiều phiên bản phát triển: một số sơ đồ/ảnh chụp cũ chưa được cập nhật lại sau khi sửa mã nguồn, một số thay đổi trong mã nguồn (parent-child, thêm cờ, tách dịch vụ reranker/Ollama) chưa được phản ánh vào thiết kế Chương 2, và lỗi xóa cứng (`Ca 7`) vẫn để nguyên đến lúc nộp báo cáo.
- **Why it matters:** Trong một đồ án kỹ thuật phần mềm, sự thống nhất giữa Thiết kế (Chương 2) – Cài đặt (Chương 3) – Hình minh họa là thước đo trực tiếp độ tin cậy kỹ thuật. Một hội đồng tinh ý nhìn vào Hình 3.5 thấy dòng *"Chưa có tác dụng, đang chờ bộ đoạn chia cố định"* hoặc thấy `988/339` đối lập `1.017/327` sẽ lập tức đặt nghi vấn về tính xác thực và độ hoàn thiện của hệ thống.
- **Impact:** Giảm mạnh điểm thiết kế–cài đặt và tạo nhiều điểm yếu chí mạng khi vấn đáp bảo vệ.
- **Recommended correction:**
  1. Sửa dứt điểm lỗi xóa cứng thành **xóa mềm** (`Ca 7`) đúng thiết kế Mục 2.6 (và không tự kích hoạt lại bản `superseded`), xử lý 2 ca test tự động lỗi, và bổ sung ca kiểm thử cho `UC04`.
  2. Cập nhật **Hình 2.5** và Mục 2.6.1 để phản ánh đúng cách lưu quan hệ đoạn cha–đoạn con trong CSDL.
  3. Cập nhật **Bảng 2.10** (đồng bộ 12 cờ với giao diện hoặc lược bỏ cờ dư thừa), **Hình 2.6 & Bảng 3.1** (thể hiện rõ dịch vụ Ollama cục bộ và API Reranker bên ngoài), và **Hình 1.1 phần 1** (sửa bước `(1)` thành *"kèm mã hội thoại"*).
  4. Chụp lại **Hình 3.3b** (khớp số đoạn `1.017 / 327` hoặc giải thích rõ nếu là hai phiên bản trích xuất khác nhau) và **Hình 3.5** sau khi loại bỏ dòng *"Chưa có tác dụng..."*.
- **Verification method:** Đối chiếu 1-1 toàn bộ Bảng 2.10 ↔ Hình 3.5, Bảng 2.9/Hình 2.5 ↔ Mục 3.2.2, Hình 2.6 ↔ Mục 3.1.1–3.1.2, và Bảng 3.3 đạt 100% ca kiểm thử.
- **Confidence:** High
- **Related findings:** F-004, F-006

---

### [F-004] Thiếu thông số kỹ thuật và tài liệu tái lập ở Chương 3 cho các mô-đun RAG cốt lõi

- **Severity:** MAJOR
- **Category:** Reproducibility / Methodology / Implementation Details
- **Location:** Mục 3.1.2, Mục 3.2.1–3.2.7, Mục 3.5.1–3.5.4.
- **Evidence:**
  - **Trích xuất và chia đoạn (`Mục 3.1.2, 3.2.1–3.2.2`):** Liệt kê cả `Docling` và `LlamaParse` nhưng không nêu rõ công cụ nào được dùng để trích xuất `Sổ tay sinh viên D26`, công cụ OCR cụ thể cho bản scan là gì, và **hoàn toàn không nêu kích thước đoạn và độ chồng lấn của bộ chia độ dài cố định** (327 đoạn) làm mốc RAG cơ bản. Ngoài ra, quan sát trực quan **Hình 3.3b** (`image6.png`) cho thấy **Mục lục (`MỤC LỤC`) của file PDF cũng bị chia thành chunk**, nhưng báo cáo không đề cập có lọc nhiễu mục lục hay không.
  - **Chuẩn hóa, viết lại, multi-query và ưu tiên đối tượng (`Mục 3.2.3–3.2.4`):** Không trình bày quy tắc viết lại câu hỏi nối tiếp theo luật, không có bảng hoặc phụ lục 32 từ viết tắt, không nêu quy tắc sinh nhiều truy vấn (multi-query theo luật là luật gì, sinh bao nhiêu biến thể?), và không có công thức/hệ số cộng điểm cho cơ chế *"ưu tiên đoạn đúng khóa, ngành và văn bản chính thức"*.
  - **Kiểm soát câu hỏi và ngưỡng căn cứ (`Mục 3.2.5`):** Không mô tả kỹ thuật phát hiện câu ngoài phạm vi, câu chèn lệnh và câu đòi dữ liệu cá nhân (dùng từ khóa/regex, bộ phân loại riêng hay gọi LLM? — chi tiết này cực kỳ quan trọng để đánh giá độ trễ và độ chính xác từ chối); không nêu công thức chuẩn hóa điểm BM25 (từ miền $[0, +\infty)$ về thang `0,32`), cũng như không nêu logic kết hợp `AND` hay `OR` giữa ngưỡng reranker `0,885` và ngưỡng BM25 chuẩn hóa `0,32`.
  - **Siêu tham số và phiên bản mô hình (`Mục 3.1.2, 3.5.3–3.5.4`):** Không ghi nhà cung cấp API của `Qwen3-Reranker-0.6B`, phiên bản cụ thể (snapshot) của `gpt-4o-mini` và `deepseek-v4.1-flash`, tham số chỉ mục HNSW (`m`, `ef_construction`, `ef_search`), tham số BM25 (`k1`, `b`), cũng như **không có phụ lục chứa System Prompt sinh câu trả lời và Prompt sinh bộ câu hỏi đánh giá**.
- **Problem:** Một người đọc hoặc nhà nghiên cứu độc lập không thể tái lập lại mốc RAG cơ bản (không biết chunk size/overlap cố định), không thể tái lập bộ truy xuất lai + ngưỡng từ chối (không biết cách chuẩn hóa BM25, luật multi-query, logic kết hợp ngưỡng), và không thể kiểm tra chất lượng prompt phòng chống ảo giác hay prompt sinh dữ liệu đánh giá.
- **Why it matters:** Tính tái lập (reproducibility) là tiêu chuẩn cơ bản của một báo cáo khoa học–kỹ thuật. Đặc biệt khi mốc so sánh (RAG cơ bản) không công bố kích thước đoạn cố định, hội đồng không thể kiểm chứng mốc so sánh có công bằng hay không (ví dụ chia cố định quá lớn hay quá nhỏ làm bất lợi cho baseline).
- **Impact:** Giảm độ tin cậy khoa học của phép so sánh với RAG cơ bản và gây khó khăn khi giải trình cơ chế bên trong các mô-đun tại buổi bảo vệ.
- **Recommended correction:**
  1. Bổ sung 01 bảng tóm tắt đầy đủ cấu hình thực nghiệm (công cụ trích xuất thực dùng cho Sổ tay D26, kích thước/overlap của fixed chunking, tham số HNSW và BM25, phiên bản & nhà cung cấp từng mô hình).
  2. Trình bày ngắn gọn nhưng chính xác: (a) cơ chế phân loại ngoài phạm vi/chèn lệnh ở Mục 3.2.5, (b) công thức chuẩn hóa BM25 và điều kiện logic kết hợp hai ngưỡng `0,885` và `0,32`, (c) nguyên lý luật viết lại câu nối tiếp, luật multi-query và cách tính điểm ưu tiên khóa/ngành.
  3. Bổ sung Phụ lục gồm: System Prompt sinh câu trả lời (thể hiện `QT1, QT4, QT5`), Prompt sinh câu hỏi đánh giá, danh sách 32 từ viết tắt và mẫu tiêu biểu của bộ 48 câu khảo sát S-Link / 152 câu đánh giá.
- **Verification method:** Kiểm tra chéo Chương 3 + Phụ lục để xác nhận mọi thành phần tạo nên con số ở Bảng 3.5–3.7 đều có tham số tường minh.
- **Confidence:** High
- **Related findings:** F-001, F-002, F-003

---

### [F-005] Phần tổng quan nghiên cứu còn mỏng, thiên về trình bày lý thuyết sách giáo khoa hơn là đối chiếu phê phán các công trình và phương án thay thế

- **Severity:** MODERATE
- **Category:** Literature Review / References
- **Location:** Mở đầu (trang 1–2 theo Mục lục); Mục 1.2 (trang 11–20 theo Mục lục); Danh mục tài liệu tham khảo (trang 67 theo Mục lục).
- **Evidence:**
  - Phần tình hình nghiên cứu trong Mở đầu chỉ dài **02 câu** (dẫn [1], [3], [6], [10] và S-Link); Chương 1 không có mục *Các nghiên cứu liên quan (Related Work)* về hệ thống hỏi đáp giáo dục/học vụ, hỏi đáp văn bản quy phạm tiếng Việt hoặc các kiến trúc RAG nâng cao hiện đại.
  - Mục 1.2 giải thích khái niệm cơ bản của từng thành phần (LLM, hallucination, Naive RAG, chunking, BM25, embedding, RRF, cross-encoder, caching, streaming) nhưng thiếu phân tích so sánh có căn cứ để giải thích lựa chọn công nghệ: vì sao chọn `qwen3-embedding:0.6b` thay vì các mô hình đa ngôn ngữ phổ biến cho tiếng Việt (như BGE-M3, Multilingual-E5, Vietnamese-Bi-Encoder), vì sao không thử nghiệm chiến lược hỗ trợ câu hỏi toàn cục/tổng hợp (như mở rộng $k$, tóm tắt phân cấp hoặc truy xuất theo mục lục) khi chính hệ thống đạt `Context recall = 0,361` ở câu toàn cục.
  - Tài liệu tham khảo trích dẫn `[15]` (VnCoreNLP) và `[20]` (OpenAI `text-embedding-3-small`) — hai công cụ **không được sử dụng trong thực nghiệm Chương 3**, trong khi lại thiếu nguồn trích dẫn chính thức cho các mô hình và thư viện thực sự chạy ở Chương 3 (`Qwen3-Embedding`, `Qwen3-Reranker`, `GPT-4o-mini`, `DeepSeek`, `Cohere Embed`, `Docling`, `LlamaParse`, `rank_bm25`, `Ollama`, `Expo`). Toàn bộ tài liệu website `[16]`–`[23]` thiếu ngày truy cập.
- **Problem:** Tính định vị nghiên cứu (research positioning) chưa rõ nét; báo cáo giống một tài liệu đặc tả kỹ thuật kèm phần giới thiệu khái niệm hơn là một tổng quan nghiên cứu có phê phán phù hợp với chữ "Nghiên cứu" trong tên đề tài.
- **Why it matters:** Dù ở bậc đại học không đòi hỏi tính mới mức thạc sĩ/tiến sĩ, đề tài vẫn cần chứng minh nhóm hiểu bối cảnh các giải pháp tương tự (chatbot đại học/quy chế tiếng Việt) và có cơ sở hợp lý khi chọn mô hình/kỹ thuật.
- **Impact:** Giảm điểm phần Tổng quan tài liệu và dễ bị hội đồng hỏi về lý do chọn mô hình (`Qwen3-0.6B`, `GPT-4o-mini`, `Docling/LlamaParse`) so với các phương án khác.
- **Recommended correction:**
  1. Bổ sung một tiểu mục ngắn (khoảng 1–1,5 trang) trong Chương 1 tổng quan và so sánh 3–5 hệ thống/nghiên cứu gần nhất về chatbot hỏi đáp sinh viên hoặc RAG tiếng Việt (kèm bảng so sánh với S-Link và hệ thống đề xuất).
  2. Bổ sung lý do kỹ thuật rõ hơn cho lựa chọn mô hình nhúng/xếp hạng lại và bổ sung nguồn tham khảo tương ứng (cũng như ngày truy cập cho các website `[16]`–`[23]`).
- **Verification method:** Kiểm tra Chương 1 có mục đối chiếu công trình liên quan và Danh mục tài liệu tham khảo bao phủ các công cụ/mô hình thực dùng ở Chương 3.
- **Confidence:** High
- **Related findings:** F-001, F-004

---

### [F-006] Còn sót bình luận nháp nội bộ trong tệp Word, dấu vết văn phong đề cương và bất nhất thông tin hành chính cần kiểm chứng

- **Severity:** MODERATE
- **Category:** Academic Writing / Presentation / Document Integrity
- **Location:** Trang bìa; Phần Phê duyệt, giao nhiệm vụ đề tài (`image15.png`, `image4.png`); Lời cảm ơn; Chân trang (`footer3.xml`–`footer13.xml`); `word/comments.xml`; Mục 1.1.2, 1.1.5, 1.3.3, 2.2.5, 2.3, 2.8.
- **Evidence:**
  - **12 bình luận Word nội bộ chưa xóa** nằm trong `word/comments.xml` (ngày 15/12/2026), chứa lời trao đổi suồng sã như: *"lệch thế"*, *"m tính ngắt dòng thế nào =)))"*, *"cho 2 dòng này sang trang đc ko"*, *"cái này cách đầu dòng có ý đồ j ko em"*, và bình luận kỹ thuật dang dở gắn tại `MULTI_QUERY_ENABLED` (Bảng 2.10): *"thấy 2 cái này hơi trùng, khả năng bỏ bớt 1 cái, sửa cả code luôn"* → *"liên quan tới core thì e edit đi"*.
  - **Bất nhất thông tin hành chính (Cần kiểm chứng):**
    - Trang bìa ghi `Mã SV: B21DCCN456 — Họ và tên: Nguyễn Quốc Khánh`, nhưng toàn bộ chân trang (`footer3`–`footer13`) ghi `Nguyễn Quốc Khánh, D22CNPM06` (sinh viên lớp khóa `D22` thông thường có mã `B22...`; cần xác minh xem `B21DCCN456` có phải lỗi đánh máy/placeholder chưa sửa hay không).
    - Phần *Phê duyệt, giao nhiệm vụ đề tài* (`image15.png`, `image4.png`) chỉ đính kèm phiếu của `Nguyễn Văn Ngọc` (`B21DCCN567`), thiếu phiếu giao đề tài của thành viên thứ hai (`Nguyễn Quốc Khánh`), và chưa có ngày/chữ ký xác nhận; tương tự `Lời cảm ơn` còn để trống `Hà Nội, ngày …… tháng …… năm 2026`.
    - Phiếu giao đề tài gốc (`image15.png`) ghi `RAG Framework: LangChain/LlamaIndex`, trong khi Chương 1 và Chương 3 cài đặt lớp kết nối tự viết mà không giải thích ngắn lý do điều chỉnh so với phiếu giao đề tài.
  - **Văn phong nháp/đề cương còn sót:** Dẫn chiếu lặp lại tới một tài liệu bên ngoài không đính kèm là *"bản mô tả bài toán và phạm vi đồ án đã nộp"* (6 vị trí: Mục 1.1.5, 1.3.3, mở Chương 2, 2.2.5, 2.8), dùng thì tương lai cho phần đã làm (*"Chúng sẽ được đối chiếu... ở Chương 3"* tại Mục 2.3; *"Thiết kế CSDL tạm dùng vector 1536 chiều"* tại Mục 1.3.3; *"Đến thời điểm viết quyển"* tại Mục 1.1.2).
- **Problem:** Bản thảo vẫn mang dấu hiệu rõ rệt của tài liệu đang chỉnh sửa nội bộ, chưa qua bước rà soát hoàn thiện để nộp chính thức cho khoa/hội đồng.
- **Why it matters:** Bình luận suồng sã trong tệp nộp, sai mã sinh viên hoặc thiếu phiếu giao nhiệm vụ là lỗi tối kỵ về chuẩn mực hành chính–học thuật khi nộp đồ án tốt nghiệp.
- **Impact:** Tạo ấn tượng thiếu chuyên nghiệp ngay từ những trang đầu và có nguy cơ bị trả hồ sơ/trừ điểm trình bày.
- **Recommended correction:**
  1. Xóa toàn bộ 12 bình luận Word (`Review → Delete All Comments in Document`) trước khi xuất bản nộp/PDF.
  2. Kiểm tra và chỉnh xác thực **Mã SV** của Nguyễn Quốc Khánh (đối chiếu với lớp `D22CNPM06`), bổ sung phiếu giao đề tài của thành viên thứ hai (nếu quy định khoa yêu cầu theo cá nhân), và điền ngày tháng trước khi in ký.
  3. Biên tập lại các câu còn dấu vết bản đề cương (*"bản mô tả bài toán đã nộp"*, *"tạm dùng"*, *"sẽ được đối chiếu"*) sang văn phong hoàn chỉnh của báo cáo cuối kỳ; thêm 1–2 câu giải thích ngắn lý do thay LangChain/LlamaIndex bằng lớp kết nối tự viết (đã có ý ở Mục 3.1.2, chỉ cần nối rõ với kế hoạch ban đầu).
- **Verification method:** Kiểm tra `word/comments.xml` rỗng; kiểm tra khớp 100% thông tin bìa – chân trang – phiếu giao đề tài; tìm kiếm toàn văn các cụm *"bản mô tả bài toán"*, *"tạm dùng"*, *"sẽ được"*.
- **Confidence:** High (với bình luận & văn phong); Verification required (với tính chính xác thực tế của mã SV `B21DCCN456`).
- **Related findings:** F-003

---

### [F-007] Phân tích lỗi còn quá sơ sài và một số hạn chế kiến trúc–vận hành chưa được thảo luận thấu đáo

- **Severity:** MODERATE
- **Category:** Discussion and Limitations / Technical Implementation
- **Location:** Mục 1.2.2c, 1.3.3; Mục 3.5.4, 3.5.7; Mục 3.6; Hình 3.2d (`image7.png`).
- **Evidence:**
  - **Phân tích lỗi quá ngắn (`Mục 3.5.7`):** Toàn bộ mục *Phân tích các trường hợp trả lời sai* chỉ gồm **01 đoạn văn (6 dòng)** liệt kê lại vài con số tổng hợp (`66,7%` câu nhiều bước đủ nhóm bằng chứng, `0,361` Context recall câu toàn cục, `8/35` câu không đáp án vẫn được trả lời khi bỏ ngưỡng, `2/75` từ chối nhầm), **không đưa ra một ví dụ cụ thể nào** (câu hỏi → đoạn truy xuất → câu trả lời sai → nguyên nhân gốc) và không phân tích vì sao **7/23 (30,4%) câu không có đáp án vẫn vượt qua ngưỡng căn cứ `0,885` / `0,32`**.
  - **Lỗi định tuyến phòng ban mặc định của `QT2` lộ rõ trên giao diện (`Hình 3.2d`):** Trong ảnh chụp Hình 3.2d, sinh viên hỏi *"Phí gửi xe máy theo tháng ở cơ sở Hà Đông là bao nhiêu?"* và hệ thống trả lời *"Chưa đủ căn cứ... Bạn nên hỏi trực tiếp phòng phụ trách: **Phòng Giáo vụ**"* — rõ ràng Phòng Giáo vụ không phụ trách phí gửi xe máy! Điều này bộc lộ điểm yếu thiết kế của cơ chế rơi về nhóm mặc định (fallback) khi câu hỏi ngoài miền học vụ nhưng chưa bị chặn ở bước `(3)`, song không được thảo luận ở Mục 3.5.7.
  - **Đệm số 0 vector (`Zero-padding 1024 → 1536`) chưa tối ưu:** Mục 1.3.3 và 3.5.4 đệm thêm 512 chiều bằng `0` cho vector 1.024 chiều của `qwen3-embedding:0.6b` để vừa cột 1.536 chiều thiết kế cho `text-embedding-3-small`. Về toán học, cosine similarity không đổi, nhưng cách làm này lãng phí **33% dung lượng lưu trữ/RAM và phép tính khoảng cách HNSW** cho 512 số 0 vô nghĩa dù hệ thống đã có sẵn Alembic để chuyển kiểu cột sang `vector(1024)`.
  - **Hạn chế mở rộng đa tiến trình và chỉ mục BM25:** Mục 3.6 mới nêu ngắn gọn *"một số trạng thái, kể cả mã dùng một lần của ứng dụng vỏ, lưu trong bộ nhớ máy chủ nên chỉ đúng khi chạy một tiến trình"*, nhưng chưa phân tích tác động tương tự đối với chỉ mục `rank_bm25` trong bộ nhớ (cách nạp lại/đồng bộ khi quản trị viên cập nhật tài liệu hoặc khi chạy nhiều worker).
- **Problem:** Phần thảo luận lỗi và phân tích đánh đổi kiến trúc chưa đủ sâu để cho thấy nhóm làm chủ được nguyên nhân gốc các thất bại thực nghiệm (đặc biệt là tỷ lệ từ chối đúng mới đạt 69,6% và điểm yếu ở câu hỏi toàn cục/tổng hợp).
- **Why it matters:** Trong đánh giá học thuật, một phân tích lỗi định tính sắc bén (error taxonomy + ví dụ thật) thường có giá trị tương đương số liệu định lượng và là cơ sở khoa học trực tiếp cho phần *Hướng phát triển*.
- **Impact:** Giảm chiều sâu phân tích ở Chương 3 và dễ bị hội đồng xoáy vào câu hỏi *"Tại sao 30% câu không có đáp án vẫn lọt ngưỡng?"* hay *"Tại sao gửi xe máy lại chỉ lên Phòng Giáo vụ?"*.
- **Recommended correction:**
  1. Mở rộng Mục 3.5.7 thành bảng phân tích lỗi có cấu trúc với **4–6 ví dụ thực tế** (ít nhất 1 ví dụ cho mỗi nhóm: câu nhiều bước thiếu ý, câu toàn cục Context recall thấp, câu không có đáp án nhưng vượt ngưỡng từ chối — phân tích riêng nhóm *"gần nghĩa nhưng không có đáp án"*, và trường hợp từ chối nhầm).
  2. Thảo luận rõ hạn chế fallback phòng ban mặc định (như trường hợp Hình 3.2d) và đề xuất giải pháp (không hiển thị tên phòng ban cụ thể nếu điểm chọn nhóm dưới ngưỡng `0,36`, thay bằng thông báo chung).
  3. Giải thích ngắn đánh đổi giữa giữ cố định cột `vector(1536)` để đổi nhanh mô hình khi thực nghiệm so với migrate đúng số chiều khi triển khai thật, và nêu rõ cách cập nhật chỉ mục `rank_bm25` trong bộ nhớ.
- **Verification method:** Mục 3.5.7 có bảng ví dụ lỗi định tính gắn trực tiếp với từng nguyên nhân gốc và đề xuất cải tiến ở phần Kết luận.
- **Confidence:** High
- **Related findings:** F-002, F-004

---

## 6. Minor Findings

- **[M-01] Làm tròn chênh lệch tại Bảng 3.5:** Dòng *Context recall* ghi `RAG cơ bản = 0,832`, `Cấu hình đầy đủ = 0,963`, hiệu số hiển thị là `0,963 − 0,832 = 0,131` (+13,1 điểm %), trong khi cột *Chênh lệch* ghi `+13,2`. Nếu tính từ giá trị chưa làm tròn, nên thêm ghi chú ngắn bên dưới bảng để tránh bị hiểu nhầm là tính sai.
- **[M-02] Lệch nhẹ định nghĩa phân vị trung vị giữa Công thức (1.12) và Mục 3.5.5:** Công thức (1.12) định nghĩa $P_p = t(\lceil p \cdot n / 100 \rceil)$ (với $n=10, p=50$ cho phần tử thứ 5), trong khi Mục 3.5.5 tính trung vị 10 câu ở Bảng 3.8 bằng trung bình hai giá trị ở giữa (nhóm đã ghi chú cách tính này — rất minh bạch, chỉ cần đồng bộ diễn đạt với (1.12) cho chặt chẽ).
- **[M-03] Dùng trùng ký hiệu $N$ ở Hình 1.3 so với Mục 1.2.2e và 3.2.4:** Hình 1.3 ghi mỗi nhánh BM25 và vector lấy `N đoạn` (sau RRF có thể lên tới `2N` đoạn), trong khi Mục 1.2.2e định nghĩa `N` là tổng số đoạn ứng viên đưa vào cross-encoder, còn Mục 3.2.4 thực tế lấy 16 đoạn mỗi nhánh → giữ 12 đoạn sau RRF → giữ $k=4$ sau rerank. Nên phân biệt rõ ký hiệu $N_{\text{branch}}$ (hoặc $M$) và $N_{\text{rerank}}$.
- **[M-04] Ký hiệu toán học ở Công thức (1.11):** Công thức viết $\cos(g_i, q)$ trên câu hỏi sinh ngược $g_i$ và câu hỏi gốc $q$ thay vì trên vector nhúng $\vec{e}(g_i), \vec{e}(q)$ (phần lời đã giải thích là cosine giữa hai vector; nên thống nhất ký hiệu).
- **[M-05] Các lỗi nhỏ về hình vẽ và chú thích:**
  - **Hình 2.1 (`image18.png`):** Đường mũi tên `«include»` từ *Quản lý tài liệu tri thức* đến *Đăng nhập* chạy xuyên qua hình bầu dục *Cập nhật phiên bản tài liệu*, dễ gây nhầm lẫn trực quan; nên chỉnh lại bố cục đường nối.
  - **Hình 1.1 phần 2 (`image10.png`) và Hình 3.3a (`image5.png`):** Chỉ ghi hỗ trợ `PDF, DOCX, bản scan`, thiếu `MD, TXT` dù văn bản Mục 1.1.5, 2.2.4, 2.4.2, 3.2.1 đều khẳng định hỗ trợ `MD, TXT`.
  - **Hình 3.4 (`image1.png`) vs Mục 3.3.2:** Văn bản mô tả *"Sau khi cập nhật, danh sách tài liệu hiển thị bản cũ ở trạng thái đã bị thay thế và bản mới ở trạng thái đang hiệu lực..."*, nhưng Hình 3.4 chỉ chụp hộp thoại tải bản mới, thiếu ảnh chụp danh sách tài liệu sau cập nhật.
  - **Hình 3.1b (`image20.png`) vs Bảng 1.4:** Câu *"Làm giấy xác nhận sinh viên ở đâu?"* được gắn thẻ `ĐỜI SỐNG SINH VIÊN` (Bảng 1.4 xếp vào `Học vụ`) và *"Khi nào bị cảnh báo học tập?"* gắn thẻ `HỌC VỤ` (Bảng 1.4 xếp vào `Quy chế đào tạo`).
- **[M-06] Danh mục chữ viết tắt và Bảng 1.6:** Các từ viết tắt xuất hiện nhiều lần như `GPT`, `KB`, `STT` chưa có trong Danh mục chữ viết tắt (hoặc cần giải thích đầy đủ lần đầu); Bảng 1.6 vẫn liệt kê `Recall@k` và `Precision@k` dù Chương 3 thay `Recall@k` bằng `Coverage@4` và chưa tính `Precision@k`.
- **[M-07] Thiếu thang điểm ở ghi chú bảng tự đánh giá:** Tại phần *Nhóm thực hiện tự đánh giá*, dòng ghi chú cho `Kỹ năng hợp tác` thiếu đoạn `(từ 0: ... đến 5: ...)` như 4 tiêu chí còn lại.
- **[M-08] Thiếu Phụ lục:** Các dữ liệu kiểm chứng quan trọng (bộ 48 câu khảo sát S-Link, mẫu bộ 152 câu đánh giá, từ điển 32 từ viết tắt, prompt) chưa được đưa vào Phụ lục cuối báo cáo.

---

## 7. Cross-Chapter Consistency Matrix

| Topic | Location A | Location B | Assessment | Evidence |
|---|---|---|---|---|
| Tách từ tiếng Việt cho BM25 | Mục 1.2.2b, 1.3.4, Bảng 1.6, Bảng 2.2 (CN12) | Mục 3.2.4 | **Contradicted** | Ch. 1–2 khẳng định BM25 chạy trên văn bản đã tách từ tiếng Việt (dẫn VnCoreNLP [15]); Mục 3.2.4 thừa nhận *"lượt đo ở mục 3.5 tách từ theo khoảng trắng"*. |
| Mô hình đoạn cha–đoạn con (Parent-Child) | Mục 1.2.2a, 3.2.2, 3.5.2 | Mục 2.6.1, Hình 2.5 (Lược đồ CSDL) | **Inconsistent** | Ch. 1 & 3 mô tả đoạn con trỏ tới đoạn cha, nhưng bảng `chunks` trên Hình 2.5 hoàn toàn không có cột `parent_id` hay `chunk_level`. |
| Số đoạn của Sổ tay sinh viên D26 | Mục 3.2.1, 3.2.2, 3.3.2, 3.5.2 | Hình 3.3b (`image6.png`) | **Contradicted** | Văn bản nêu `1.017` đoạn Điều/Khoản và `327` đoạn cố định; Hình 3.3b ngay tại Mục 3.3.2 hiển thị `988` và `339`. |
| Cờ cấu hình thực nghiệm & `CHUNK_STRATEGY` | Bảng 2.10 (Mục 2.7), Mục 3.2.2, 3.3.2 | Hình 3.5 (`image8.png`) | **Contradicted** | Bảng 2.10 có 11 cờ; Hình 3.5 có 12 cờ (thêm `MULTI_QUERY_USE_LLM`) và ghi dưới `CHUNK_STRATEGY`: *"Chưa có tác dụng, đang chờ bộ đoạn chia cố định"*. |
| Xóa mềm tài liệu (`UC07`, `QT1`, `QT3`) | Mục 1.3.4, 2.2.3, 2.6.1 | Mục 3.4 (`Ca 7`, Bảng 3.3) | **Contradicted** | Thiết kế yêu cầu xóa mềm để giữ nguồn trích dẫn hội thoại cũ; cài đặt thực tế xóa cứng và tự kích hoạt lại bản cũ. |
| Dịch vụ mô hình bên ngoài / cục bộ | Bảng 2.1, Hình 2.4, Hình 2.6, Bảng 3.1 | Mục 3.1.1–3.1.2, 3.5.5 | **Inconsistent** | Kiến trúc Ch. 2 chỉ có `Dịch vụ LLM` bên ngoài; Ch. 3 dùng thêm API Reranker bên ngoài (`Qwen3-Reranker-0.6B`) và Ollama cục bộ (`qwen3-embedding:0.6b`). |
| Gửi lịch sử hội thoại từ client | Hình 1.1 phần 1, bước `(1)` (`image12.png`) | Mục 2.3.3 (Bảo mật) | **Contradicted** | Hình 1.1 ghi *"Sinh viên gửi câu hỏi (kèm lịch sử hội thoại)"*; Mục 2.3.3 quy định *"Khung chat chỉ gửi câu hỏi kèm mã hội thoại, máy chủ tự đọc lịch sử"*. |
| Phạm vi kho dữ liệu & kiểm chứng cải tiến | Mục 1.1.3–1.1.6 (Bảng 1.4, 1.6) | Mục 3.2.1, 3.5.1–3.5.2 | **Scope Drift** | Ch. 1 đặt 6 nhóm tri thức, đa khóa và kế hoạch đo từng cải tiến; Ch. 3 chỉ đo trên 1 tệp PDF (`Sổ tay D26`) không tách cải tiến. |
| Tiêu chí hiển thị dần (streaming) của S-Link | Bảng 3.8 (Mục 3.5.6) | Bảng 3.9 (Mục 3.5.6) | **Inconsistent** | Bảng 3.8 ghi nhận chênh lệch rõ giữa TTFT và tổng thời gian của S-Link (VD `2,56 s` vs `6,83 s`), nhưng Bảng 3.9 ghi `"Chưa khảo sát"` cho tiêu chí hiển thị dần. |
| Mã sinh viên vs Lớp của thành viên 2 | Trang bìa | Chân trang (`footer3`–`footer13`), Phiếu giao đề tài | **Needs Verification** | Bìa ghi `Nguyễn Quốc Khánh — B21DCCN456`, chân trang ghi `D22CNPM06`; phần phê duyệt thiếu phiếu giao đề tài của thành viên này. |
| Framework RAG trong phiếu giao đề tài vs thực tế | Phiếu giao đề tài (`image15.png`) | Mục 1.3.3, 3.1.2 | **Unexplained Deviation** | Phiếu giao đề tài ghi `LangChain/LlamaIndex`; báo cáo dùng lớp kết nối tự viết mà không giải thích sự thay đổi so với đề cương đã duyệt. |
| Định dạng tệp đầu vào hỗ trợ | Mục 1.1.5, 2.2.4, 2.4.2, 3.2.1 | Hình 1.1 phần 2 (`image10.png`), Hình 3.3a (`image5.png`) | **Minor Inconsistency** | Văn bản hỗ trợ `PDF, DOCX, MD, TXT, bản scan`; hai hình chỉ liệt kê `PDF, DOCX, bản scan`. |

---

## 8. Claim-Evidence Matrix

| Claim | Location | Evidence | Status | Required Improvement |
|---|---|---|---|---|
| Cấu hình đầy đủ cải thiện rõ rệt truy xuất so với RAG cơ bản (`hit@1`: 59,3%→86,7%; `MRR`: 0,702→0,923; không câu nào kém hơn ở `hit@4`) | Mục 3.5.3 (Bảng 3.5), 3.6, Kết luận | Bảng 3.5 trên 113/117 câu hỏi về Sổ tay D26; số liệu nội tại nhất quán (trừ làm tròn +13,1 vs +13,2 ở Context recall). Tuy nhiên câu hỏi do LLM sinh từ 1 tài liệu duy nhất, chưa kiểm định thống kê và chưa có ablation. | **Partially supported** | Chạy ablation study, kiểm định ý nghĩa thống kê ghép cặp và bổ sung tập câu hỏi tự nhiên/đa tài liệu. |
| Hệ thống khắc phục được các hạn chế của S-Link: câu không dấu/viết tắt, hỏi nối tiếp, trả lời đúng khóa/ngành | Mở đầu, Mục 1.1.3, Bảng 1.6 | Có cài đặt thành phần (Mục 3.2.3–3.2.4), nhưng **không có bất kỳ số đo thực nghiệm nào** cho 3 năng lực này ở Mục 3.5 (chính nhóm xác nhận ở Mục 3.5.2, 3.5.3, 3.6). | **Unsupported** | Bổ sung tập kiểm tra có chủ đích cho câu không dấu/viết tắt, hội thoại nối tiếp và tài liệu đa khóa/đa ngành, hoặc hạ mức tuyên bố ở Mở đầu/Mục 1.1.3 xuống mức "thiết kế và cài đặt, chưa đánh giá định lượng". |
| Mọi câu trả lời có nội dung đều kèm trích dẫn hợp lệ (100%, đáp ứng QT1) | Mục 3.5.4 (Bảng 3.6), 3.6, Kết luận | Kiểm tra tự động trên 116/117 câu trả lời có con trỏ nguồn trỏ tới đoạn thật trong CSDL; Hình 3.2a–c minh họa trực quan. Tuy nhiên chưa kiểm chứng thủ công đoạn trích có thực sự chứng minh được nội dung câu trả lời hay không. | **Partially supported** | Chấm tay xác minh độ chính xác ngữ nghĩa của trích dẫn (citation precision/support) trên mẫu tối thiểu 40–50 câu. |
| Hệ thống không suy đoán và từ chối đúng câu không có dữ liệu/ngoài phạm vi kèm phòng ban phụ trách (`QT2`, `QT7`) | Mục 1.1.3, 2.2.5, 3.5.4, 3.6, Kết luận | Tỷ lệ từ chối đúng trên tập kiểm tra chỉ đạt **69,6% (16/23)** — thấp hơn nhiều so với mục tiêu ≥ 90% (Bảng 2.5); Hình 3.2d định tuyến nhầm câu hỏi phí gửi xe về Phòng Giáo vụ. | **Partially supported** | Phân tích 7 ca lọt ngưỡng, tinh chỉnh cơ chế từ chối/ngưỡng và sửa cơ chế fallback phòng ban mặc định. |
| Bộ nhớ đệm và hiển thị dần giúp trả lời nhanh (mục tiêu `TTFT p50 ≤ 2 s`, `Cache p95 ≤ 1 s`) và tối ưu tốc độ so với S-Link | Mở đầu, Mục 1.1.3, 2.3.1 (Bảng 2.4), Phiếu giao đề tài | `TTFT p50 = 3,04 s` (và `3,97 s` trên 3 câu trả lời thật vs S-Link `3,55 s`); `Cache hit = 2,8 s` trên 1 lần đo; `p95` chưa đo. | **Contradicted** | Khắc phục nút cổ chai cache hit `2,8 s`, chạy reranker cục bộ hoặc tối ưu độ trễ API, và đo lại `p50/p95` tách riêng luồng trả lời thật và cache hit. |
| Hệ thống đã cài đặt đầy đủ các chức năng thiết kế (bao gồm xóa mềm tài liệu và 2 bộ đoạn chuyển đổi bằng cờ cấu hình) | Mục 2.2.3, 2.6.1, 3.2.2, 3.3.2, 3.6 | 12/13 ca kiểm thử chức năng đạt và 2.582+327 ca test tự động đạt; nhưng `Ca 7` (xóa mềm) **Chưa đạt**, `UC04` chưa kiểm thử, 2 ca test tự động lỗi, và Hình 3.5 ghi `CHUNK_STRATEGY` *"Chưa có tác dụng"*. | **Partially supported** | Sửa xóa mềm, hoàn thiện cờ `CHUNK_STRATEGY` trên giao diện, sửa 2 ca test lỗi và chạy lại toàn bộ Bảng 3.3 kèm `UC04`. |
| So sánh giao diện hệ thống vượt trội S-Link trên 7 tiêu chí | Mục 3.5.6 (Bảng 3.9) | Chỉ chứng minh được 1 tiêu chí vượt trội rõ rệt (*Nguồn trích dẫn bấm xem đoạn gốc*); 4/7 tiêu chí phía S-Link để `"Chưa khảo sát"`. | **Not verifiable from available materials** | Hoàn thiện khảo sát 4 tiêu chí còn thiếu của S-Link từ 48 ảnh chụp/phiên khảo sát đã có. |

---

## 9. Defense Questions

1. **Về phạm vi thực nghiệm 1 tài liệu và câu hỏi do LLM sinh (`F-001` — Ưu tiên cao nhất):**
   - *Câu hỏi:* Đề tài đặt bài toán giải quyết 6 nhóm tri thức, đa khóa, đa phiên bản và câu hỏi tự nhiên của sinh viên, nhưng toàn bộ thực nghiệm Chương 3 chỉ chạy trên đúng 01 tệp Sổ tay sinh viên D26 với 152 câu hỏi do LLM tự sinh. Làm thế nào nhóm chứng minh kết quả `hit@1 = 86,7%` và `MRR = 0,923` không bị thổi phồng do LLM sinh câu hỏi bám sát từ ngữ văn bản gốc, và hệ thống sẽ suy giảm ra sao khi nạp đồng thời Sổ tay của 4–5 khóa khác nhau?
   - *Vì sao hội đồng hỏi:* Đây là lỗ hổng lớn nhất về tính khái quát hóa (external validity) của thực nghiệm.
   - *Bằng chứng liên quan:* Mục 1.1.4 (Bảng 1.4), Mục 3.2.1, Mục 3.5.1–3.5.2, Mục 3.6.
   - *Câu trả lời thuyết phục cần có:* Số liệu đối chiếu bổ sung trên tập câu hỏi do người thật/sinh viên đặt (hoặc ít nhất kết quả chạy lại khi nạp thêm tài liệu của khóa D21–D25 gây nhiễu) và phân tích định lượng mức độ trùng lặp từ vựng giữa câu hỏi LLM sinh với văn bản gốc.

2. **Về việc thiếu thực nghiệm cắt bỏ (Ablation study) (`F-001`):**
   - *Câu hỏi:* Nhóm thiết kế tới 11–12 cờ cấu hình ở Bảng 2.10 để đo riêng từng kỹ thuật (Bảng 1.6), nhưng Chương 3 chỉ so sánh đúng hai cực: RAG cơ bản và cấu hình đầy đủ. Nếu hội đồng cho rằng phần lớn mức tăng `+27,4 điểm %` ở `hit@1` chỉ đến từ Reranker (`Qwen3-Reranker-0.6B`) còn chia đoạn cha–con, BM25 và multi-query đóng góp không đáng kể, nhóm lấy bằng chứng nào để phản bác?
   - *Vì sao hội đồng hỏi:* Không có ablation thì không chứng minh được tính cần thiết của độ phức tạp hệ thống (đặc biệt khi thời gian truy xuất tăng gấp 5,4 lần từ 0,27 s lên 1,45 s).
   - *Bằng chứng liên quan:* Bảng 1.6, Bảng 2.10, Mục 3.5.2–3.5.3.
   - *Câu trả lời thuyết phục cần có:* Bảng kết quả ablation từng bước (thêm dần từng thành phần) kèm chi phí độ trễ tương ứng.

3. **Về mâu thuẫn tách từ tiếng Việt trong BM25 (`F-001`, `F-003`):**
   - *Câu hỏi:* Mục 1.2.2b phân tích rất kỹ rằng tách theo khoảng trắng sẽ làm BM25 mất khả năng phân biệt từ ghép tiếng Việt (*"học phí"* vs *"phí học"*), nhưng Mục 3.2.4 lại nói thực nghiệm ở Mục 3.5 chỉ tách từ theo khoảng trắng. Vì sao nhóm không bật tách từ tiếng Việt khi thực nghiệm, và điều đó ảnh hưởng thế nào tới nhánh BM25?
   - *Vì sao hội đồng hỏi:* Kiểm tra tính nhất quán giữa cơ sở lý thuyết Chương 1 và cài đặt Chương 3.
   - *Bằng chứng liên quan:* Mục 1.2.2b, Mục 1.3.4, Mục 3.2.4.
   - *Câu trả lời thuyết phục cần có:* Giải thích nguyên nhân kỹ thuật thực tế (ví dụ tốc độ, độ phức tạp cài đặt thư viện/JVM cho VnCoreNLP hay underthesea/pyvi) kèm số liệu đo so sánh BM25 có và không có tách từ tiếng Việt.

4. **Về độ trễ bất thường 2,8 giây khi trúng bộ nhớ đệm (`F-002`):**
   - *Câu hỏi:* Bảng 1.9 khẳng định bộ nhớ đệm khớp chính xác chỉ tốn *"một phép tra theo giá trị băm"*, nhưng Mục 3.4 và 3.5.5 ghi nhận trả lời từ bộ nhớ đệm mất tới **2,8 giây** (vượt xa mục tiêu `≤ 1 s`). Trong 2,8 giây đó, hệ thống đã tiêu tốn thời gian vào bước nào?
   - *Vì sao hội đồng hỏi:* Bất thường hiệu năng rõ ràng cho thấy có thể có bước gọi LLM ẩn trước khi tra cache hoặc nút cổ chai kiến trúc chưa được kiểm soát.
   - *Bằng chứng liên quan:* Bảng 1.9, Bảng 2.4, Mục 3.4 (`Ca 3`), Mục 3.5.5.
   - *Câu trả lời thuyết phục cần có:* Bảng phân rã (breakdown) từng mili-giây của luồng cache hit (xác thực, chuẩn hóa/viết lại, kiểm tra phạm vi, truy vấn DB, SSE/render) và phương án kéo xuống dưới 0,3–0,5 s.

5. **Về so sánh tốc độ với S-Link và việc 7/10 câu bị từ chối (`F-002`):**
   - *Câu hỏi:* Trong Bảng 3.8, hệ thống của nhóm chỉ trả lời 3/10 câu và trên cả 3 câu đó, TTFT trung vị là 3,97 s — chậm hơn S-Link (3,55 s). Vậy mục tiêu *"tối ưu tốc độ phản hồi so với hệ thống hiện tại"* trong phiếu giao đề tài có thực sự đạt được không, và phương án khả thi nhất để giảm TTFT xuống dưới 2 giây là gì?
   - *Vì sao hội đồng hỏi:* Đánh giá trực tiếp mức độ hoàn thành mục tiêu hiệu năng của đồ án.
   - *Bằng chứng liên quan:* Phiếu giao đề tài (`image15.png`), Bảng 2.4, Mục 3.5.5–3.5.6 (Bảng 3.7, 3.8).
   - *Câu trả lời thuyết phục cần có:* Thừa nhận thẳng thắn nút cổ chai do gọi API Reranker bên ngoài (0,78–0,86 s) + mạng tới LLM; chứng minh bằng tính toán/thử nghiệm nếu triển khai Reranker cục bộ trên GPU RTX 3060 (hoặc giảm ứng viên rerank từ 12 xuống 6–8) thì TTFT thực tế giảm về bao nhiêu.

6. **Về tỷ lệ từ chối đúng thấp (69,6%) và cơ chế ngưỡng căn cứ (`F-002`, `F-004`, `F-007`):**
   - *Câu hỏi:* Nhóm đặt ưu tiên *"độ tin cậy hơn tỷ lệ trả lời"* (Mục 2.3.2) với mục tiêu từ chối đúng `≥ 90%`, nhưng thực tế chỉ đạt `69,6%` (7/23 câu không có đáp án vẫn được trả lời) do ràng buộc từ chối nhầm `≤ 5%`. Hai ngưỡng `0,885` (reranker) và `0,32` (BM25 chuẩn hóa) kết hợp theo logic `AND` hay `OR`? 7 câu lọt ngưỡng chủ yếu thuộc nhóm *"gần nghĩa nhưng không có đáp án"* phải không, và tại sao LLM không tự từ chối khi nhận ngữ cảnh không liên quan?
   - *Vì sao hội đồng hỏi:* Xoáy sâu vào bài toán chống ảo giác cốt lõi (`QT2`) và sự đánh đổi precision/recall của bộ kiểm soát.
   - *Bằng chứng liên quan:* Mục 2.3.2 (Bảng 2.5), Mục 3.2.5, Mục 3.5.1 (Bảng 3.4), Mục 3.5.4 (Bảng 3.6).
   - *Câu trả lời thuyết phục cần có:* Nêu rõ công thức chuẩn hóa BM25, biểu thức logic kết hợp ngưỡng, đường cong đánh đổi (precision-recall / ROC) trên tập điều chỉnh, và phân tích cụ thể các câu *"gần nghĩa nhưng không có đáp án"* mà cross-encoder vẫn chấm điểm cao.

7. **Về lỗi xóa cứng ở Ca 7 và rủi ro vi phạm QT1, QT3 (`F-003`):**
   - *Câu hỏi:* Ở Ca 7 (Mục 3.4), thao tác xóa tài liệu đang xóa cứng toàn bộ dữ liệu và tệp nguồn, đồng thời tự kích hoạt lại phiên bản cũ. Điều này làm gãy liên kết nguồn trích dẫn của các hội thoại cũ (`QT1`, `UC03`) và đưa văn bản lỗi thời quay lại phục vụ sinh viên (`QT3`). Tại sao lỗi nghiêm trọng này không được sửa trước khi hoàn thiện đồ án?
   - *Vì sao hội đồng hỏi:* Kiểm tra kỷ luật kỹ thuật phần mềm và hiểu biết về tính toàn vẹn dữ liệu.
   - *Bằng chứng liên quan:* Mục 2.2.3, Mục 2.6.1, Mục 3.4 (Bảng 3.3).
   - *Câu trả lời thuyết phục cần có:* Trình bày rõ bản sửa đã/sẽ thực hiện (chuyển `status = 'deleted'`, giữ `chunks` với điều kiện lọc `status = 'active'` khi truy xuất, không tự khôi phục bản `superseded`) và minh chứng chạy lại Ca 7 đạt.

8. **Về sự vắng mặt của cột Parent-Child trong Hình 2.5 và sai lệch Hình 3.3b, Hình 3.5 (`F-003`):**
   - *Câu hỏi:* Chương 3 nói hệ thống dùng chia đoạn cha–con và có 1.017 đoạn Điều/Khoản cùng 327 đoạn cố định, nhưng Lược đồ CSDL Hình 2.5 không có cột `parent_id`, Hình 3.3b lại hiện `988` và `339`, còn Hình 3.5 ghi `CHUNK_STRATEGY` *"Chưa có tác dụng, đang chờ bộ đoạn chia cố định"*. Đâu mới là trạng thái thực tế của mã nguồn hiện tại?
   - *Vì sao hội đồng hỏi:* Thẩm định xem báo cáo và ảnh chụp có phản ánh đúng hệ thống thực tế hay được ghép từ các mốc phát triển cũ.
   - *Bằng chứng liên quan:* Hình 2.5, Mục 3.2.2, Hình 3.3b, Hình 3.5.
   - *Câu trả lời thuyết phục cần có:* Giải thích rành mạch cơ chế lưu đoạn cha–con trong mã nguồn thực tế, nguồn gốc chênh lệch `988/339` vs `1.017/327` (do phiên bản parser khác nhau) và cập nhật đồng bộ toàn bộ sơ đồ/ảnh chụp trước khi bảo vệ.

9. **Về tính công bằng của mốc so sánh RAG cơ bản và công thức đánh giá (`F-004`):**
   - *Câu hỏi:* Mục 3.2.2 không nêu kích thước đoạn và độ chồng lấn của bộ chia cố định (327 đoạn). Làm sao hội đồng biết mốc RAG cơ bản được cấu hình hợp lý chứ không bị chọn kích thước bất lợi so với bộ 1.017 đoạn cha–con? Ngoài ra, khi bộ cấu hình đầy đủ trả về 4 **đoạn cha** (tối đa 2.048 ký tự/đoạn), tổng lượng ngữ cảnh đưa vào LLM có lớn hơn nhiều so với 4 đoạn chia cố định của RAG cơ bản không?
   - *Vì sao hội đồng hỏi:* Một câu hỏi phản biện cực kỳ sắc bén về tính công bằng (apples-to-apples comparison) giữa hai hệ thống: nếu 4 đoạn cha dài gấp đôi 4 đoạn cố định, lợi thế `Context recall` và `Faithfulness` một phần có thể chỉ đến từ ngân sách token ngữ cảnh lớn hơn!
   - *Bằng chứng liên quan:* Mục 1.2.2a, Mục 3.2.2, Mục 3.5.2–3.5.4.
   - *Câu trả lời thuyết phục cần có:* Công bố chính xác `chunk_size`, `chunk_overlap` của bộ cố định và so sánh độ dài trung bình (ký tự/token) của ngữ cảnh 4 đoạn đưa vào LLM ở cả hai cấu hình.

10. **Về độ tin cậy của bộ chấm tự động Ragas và thiếu chấm tay (`F-001`, `F-002`):**
    - *Câu hỏi:* Bảng 3.6 chỉ báo cáo `Faithfulness` (0,893) và `Answer relevancy` (0,913) do LLM `deepseek-v4.1-flash` chấm, không có tỷ lệ trả lời đúng (`Accuracy`) do người chấm. Một câu trả lời có thể đạt `Faithfulness = 1,0` và `Answer relevancy` cao nhưng vẫn **trả lời sai hoặc thiếu điều kiện quan trọng** so với đáp án chuẩn không?
    - *Vì sao hội đồng hỏi:* Kiểm tra hiểu biết thực chất về giới hạn của các chỉ số LLM-as-a-judge (Ragas).
    - *Bằng chứng liên quan:* Mục 1.2.4, Bảng 2.5, Mục 3.5.4 (Bảng 3.6).
    - *Câu trả lời thuyết phục cần có:* Thừa nhận chính xác rằng `Faithfulness` chỉ đo bám sát ngữ cảnh truy xuất (nếu truy xuất thiếu đoạn thì câu trả lời trung thực vẫn có thể thiếu/sai), `Answer relevancy` không xét đúng–sai; trình bày kết quả chấm tay đối chiếu đáp án chuẩn trên một mẫu tập kiểm tra.

11. **Về xử lý câu hỏi toàn cục (`Context recall = 0,361`) và giới hạn $k = 4$ (`F-007`):**
    - *Câu hỏi:* Ở Mục 3.5.7, câu hỏi toàn cục chỉ đạt `Context recall = 0,361` và câu nhiều bước chỉ 66,7% đủ nhóm bằng chứng với $k=4$. Hệ thống có cờ `QUERY_DECOMPOSITION_ENABLED` (tách câu nhiều ý) trong Bảng 2.10 nhưng lại tắt khi đo (Mục 3.5.2). Tại sao nhóm không thử bật cờ này hoặc tăng $k$ cho các dạng câu phức tạp?
    - *Vì sao hội đồng hỏi:* Đánh giá khả năng dùng phân tích lỗi để cải tiến thiết kế.
    - *Bằng chứng liên quan:* Bảng 2.10, Mục 3.5.2, Mục 3.5.3, Mục 3.5.7.
    - *Câu trả lời thuyết phục cần có:* Phân tích đánh đổi độ trễ/chi phí token của `QUERY_DECOMPOSITION_ENABLED` và tăng $k$ (kèm vấn đề *Lost in the Middle* [7]), đồng thời trình bày giải pháp định tuyến truy vấn (chỉ tách câu hoặc tăng $k$ khi phát hiện câu ghép/toàn cục).

12. **Về cơ chế phòng chống chèn lệnh (Prompt Injection) và lỗi định tuyến phòng ban ở Hình 3.2d (`F-004`, `F-007`):**
    - *Câu hỏi:* Mục 3.2.5 chỉ nói chung chung *"Bộ kiểm soát từ chối câu ngoài phạm vi, câu chèn lệnh..."* mà không nêu cách cài đặt cụ thể. Hệ thống chặn chèn lệnh bằng luật regex hay bằng LLM, tỷ lệ chặn thành công là bao nhiêu? Và tại sao trong Hình 3.2d câu hỏi *"Phí gửi xe máy..."* lại chỉ sinh viên hỏi **Phòng Giáo vụ**?
    - *Vì sao hội đồng hỏi:* Kiểm tra tính thực chất của quy tắc an toàn `QT7` và logic nghiệp vụ `QT2`.
    - *Bằng chứng liên quan:* Mục 2.2.5 (Bảng 2.3), Mục 3.2.5, Hình 3.2d.
    - *Câu trả lời thuyết phục cần có:* Trình bày cơ chế phát hiện `QT7` cụ thể, kết quả kiểm thử trên các câu `T9`/chèn lệnh, và đề xuất bỏ chỉ định phòng ban khi độ liên quan tới mọi nhóm tri thức đều thấp hơn ngưỡng `0,36`.

13. **Về chiến lược `zero-padding` vector 1.024 → 1.536 chiều và kiến trúc đa tiến trình (`F-007`):**
    - *Câu hỏi:* Tại sao nhóm chọn đệm 512 số 0 vào vector `qwen3-embedding:0.6b` thay vì dùng Alembic đổi cột sang `vector(1024)`? Ngoài ra, nếu triển khai thật cho hàng nghìn sinh viên PTIT truy cập cùng lúc vào mùa đăng ký tín chỉ, kiến trúc hiện tại (mã xác thực WebView và chỉ mục `rank_bm25` lưu trong RAM một tiến trình) sẽ gặp điểm nghẽn ở đâu?
    - *Vì sao hội đồng hỏi:* Kiểm tra tư duy kỹ thuật hệ thống (systems engineering) và khả năng đưa sản phẩm vào vận hành thực tế.
    - *Bằng chứng liên quan:* Mục 1.3.3, Mục 3.5.4, Mục 3.6.
    - *Câu trả lời thuyết phục cần có:* Phân tích rõ đánh đổi giữa linh hoạt thay mô hình khi thí nghiệm vs tối ưu lưu trữ/HNSW khi production; đề xuất chuyển trạng thái xác thực/nonce sang Redis (hoặc bảng PostgreSQL có TTL) và thay `rank_bm25` in-memory bằng chỉ mục toàn văn dùng chung (PostgreSQL `pg_search`/BM25 extension hoặc OpenSearch/Elasticsearch) khi mở rộng nhiều worker.

14. **Về rủi ro bảo mật và xác thực của ứng dụng vỏ WebView (`Mục 2.3.3, 3.1.1, 3.6`):**
    - *Câu hỏi:* Mục 3.1.1 mô tả ứng dụng vỏ ký danh tính sinh viên bằng khóa bí mật dùng chung (`shared secret`) qua một máy chủ mô phỏng. Trong kịch bản tích hợp thật vào S-Link, giao thức trao đổi danh tính (ví dụ OAuth2/OIDC hoặc JWT ký bằng khóa bất đối xứng RS256 có thời hạn ngắn + chống phát lại) cần thay đổi những gì so với thiết kế hiện tại?
    - *Vì sao hội đồng hỏi:* Kiểm tra hiểu biết an toàn thông tin của cơ chế nhúng WebView (CN01).
    - *Bằng chứng liên quan:* Mục 2.3.3, Mục 3.1.1, Bảng 3.3 (`Ca 11`), Mục 3.6.
    - *Câu trả lời thuyết phục cần có:* Trình bày cơ chế xác thực bất đối xứng (JWKS/OIDC của trường), lưu `jti`/one-time code ở bộ nhớ dùng chung (Redis/DB) để chống replay attack trên môi trường đa tiến trình, và kiểm soát nguồn gốc (`origin`/CSP) của WebView.

---

## 10. Revision Roadmap

### P0 — Must fix before submission (Bắt buộc sửa trước khi nộp)

1. **Tác vụ P0-1 — Xử lý vệ sinh bản thảo và xác minh thông tin hành chính**
   - **Finding IDs:** `F-006`, `M-07`
   - **Concrete task:** Xóa toàn bộ 12 bình luận Word trong tệp `.docx`; xác minh và chỉnh đúng `Mã SV` của Nguyễn Quốc Khánh (đối chiếu với `D22CNPM06`); bổ sung phiếu giao đề tài của thành viên thứ hai và điền đầy đủ ngày tháng ký; loại bỏ các cụm văn phong đề cương (*"bản mô tả bài toán đã nộp"*, *"tạm dùng"*, *"sẽ được đối chiếu"*).
   - **Expected outcome:** Tệp nộp sạch, hợp lệ về mặt hành chính và nhất quán thông tin cá nhân/đề tài từ bìa đến chân trang.
   - **Dependencies:** Không có.
   - **Verification criteria:** Không còn bình luận nào trong `word/comments.xml`; bìa, chân trang và phiếu giao đề tài khớp 100%.

2. **Tác vụ P0-2 — Đồng bộ hóa thiết kế, cài đặt, ảnh chụp và sửa lỗi xóa mềm**
   - **Finding IDs:** `F-003`, `M-05`
   - **Concrete task:** (a) Sửa xóa tài liệu thành xóa mềm (`Ca 7`) không tự khôi phục bản cũ, sửa 2 ca test tự động lỗi, thêm ca kiểm thử `UC04`; (b) cập nhật Hình 2.5 (bổ sung cột quan hệ cha–con), Bảng 2.10 (đồng bộ 12 cờ với giao diện), Hình 2.6 & Bảng 3.1 (bổ sung API Reranker và Ollama), Hình 1.1 phần 1 bước `(1)` (*kèm mã hội thoại*), Hình 2.1 (tránh mũi tên đè oval); (c) chụp lại Hình 3.3b (khớp `1.017/327` hoặc chú thích rõ), Hình 3.5 (bỏ dòng *"Chưa có tác dụng"*), và bổ sung ảnh danh sách sau cập nhật cho Hình 3.4.
   - **Expected outcome:** 13/13 (+UC04) ca kiểm thử đạt; không còn bất kỳ mâu thuẫn nào giữa văn bản, sơ đồ thiết kế và ảnh giao diện.
   - **Dependencies:** Sửa xong mã nguồn xóa mềm và hiển thị trạng thái cờ `CHUNK_STRATEGY` trước khi chụp lại ảnh.
   - **Verification criteria:** Kiểm tra chéo bảng ma trận nhất quán (Mục 7) không còn dòng `Contradicted`.

3. **Tác vụ P0-3 — Chạy thực nghiệm cắt bỏ (Ablation), kiểm chứng chấm tay và điều tra độ trễ Cache 2,8 s**
   - **Finding IDs:** `F-001`, `F-002`
   - **Concrete task:** (a) Chạy ablation 5 cấu hình lũy tiến trên bộ 113/117 câu (kèm thử bật tách từ tiếng Việt cho BM25, tính đủ `Precision@4` và kiểm định thống kê ghép cặp); (b) 2 thành viên chấm tay độc lập 40–50 câu mẫu để báo cáo *Tỷ lệ trả lời đúng*, kiểm chứng Ragas Faithfulness và chất lượng ngữ nghĩa của trích dẫn; (c) đo tách riêng `p50/p95` cho luồng *trả lời đầy đủ (cache miss)* và *cache hit* (tối thiểu 30 câu), đồng thời tìm và xử lý nguyên nhân cache hit tốn 2,8 s; (d) hoàn thiện 4 tiêu chí `"Chưa khảo sát"` của S-Link trong Bảng 3.9.
   - **Expected outcome:** Chứng minh định lượng được đóng góp riêng của từng kỹ thuật, có ground-truth chấm tay cho độ chính xác câu trả lời và loại bỏ nghịch lý tốc độ cache/Bảng 3.8–3.9.
   - **Dependencies:** P0-2 (đảm bảo cấu hình cờ hoạt động ổn định).
   - **Verification criteria:** Mục 3.5 có bảng ablation, bảng đối chiếu chấm tay, bảng latency `p50/p95` tách rõ answered vs cached, và Bảng 3.9 điền đủ.

### P1 — Important improvements (Cải thiện quan trọng nâng chất lượng đồ án)

4. **Tác vụ P1-1 — Mở rộng kiểm chứng cho các cải tiến chưa đo (đa tài liệu, không dấu/viết tắt, hỏi nối tiếp)**
   - **Finding IDs:** `F-001`
   - **Concrete task:** Nạp thêm 2–3 tài liệu thực từ kho phát triển (khác khóa/chủ đề như học phí, quy chế khóa khác) và đánh giá một tập kiểm tra mục tiêu (tối thiểu 20 câu không dấu/viết tắt ghép cặp, 15 câu nối tiếp, 15 câu phụ thuộc khóa/ngành) để đo thực chất các cải tiến trong Bảng 1.6. *(Nếu không kịp thời gian mở rộng kho, bắt buộc điều chỉnh câu chữ Mục 1.1.3 & Mở đầu để thu hẹp rõ phạm vi kiểm chứng định lượng thay vì giữ tuyên bố rộng.)*
   - **Expected outcome:** Đóng kín khoảng trống giữa Bảng 1.6 và Chương 3.
   - **Dependencies:** P0-3.
   - **Verification criteria:** Mọi dòng trong Bảng 1.6 có số đo tương ứng ở Mục 3.5 hoặc được giới hạn phạm vi tường minh ngay từ Chương 1.

5. **Tác vụ P1-2 — Bổ sung chi tiết tái lập, Phụ lục và mở rộng Mục 3.5.7 phân tích lỗi**
   - **Finding IDs:** `F-004`, `F-007`, `M-08`
   - **Concrete task:** Bổ sung bảng siêu tham số đầy đủ (kích thước/overlap fixed chunking, công cụ trích xuất Sổ tay D26, phiên bản/nhà cung cấp mô hình, tham số HNSW/BM25); mô tả rõ cơ chế `QT7`, công thức chuẩn hóa BM25, logic kết hợp ngưỡng `0,885` & `0,32`, luật multi-query/ưu tiên đối tượng; mở rộng Mục 3.5.7 với 4–6 ví dụ lỗi thực tế (bao gồm 7 câu không đáp án lọt ngưỡng và lỗi fallback Hình 3.2d); thêm Phụ lục chứa System Prompt, Prompt sinh bộ đánh giá, từ điển 32 từ viết tắt và mẫu dữ liệu khảo sát/đánh giá.
   - **Expected outcome:** Báo cáo có tính tái lập cao và phân tích lỗi sâu sắc, sẵn sàng cho câu hỏi kỹ thuật của hội đồng.
   - **Dependencies:** P0-3.
   - **Verification criteria:** Độc giả kỹ thuật có thể tái dựng pipeline và hiểu rõ nguyên nhân từng nhóm lỗi chỉ từ báo cáo + Phụ lục.

6. **Tác vụ P1-3 — Bổ sung tiểu mục Công trình liên quan và đồng bộ Tài liệu tham khảo**
   - **Finding IDs:** `F-005`
   - **Concrete task:** Viết thêm 1–1,5 trang tổng quan các nghiên cứu/hệ thống RAG học vụ hoặc tiếng Việt kèm bảng so sánh; giải thích ngắn lý do chọn `Qwen3-Embedding/Reranker` so với các phương án khác và lý do chuyển từ LangChain/LlamaIndex sang lớp kết nối tự viết; bổ sung tài liệu tham khảo cho các mô hình/thư viện thực dùng ở Chương 3 và thêm ngày truy cập cho mục `[16]`–`[23]`.
   - **Expected outcome:** Chương 1 mang đúng tầm vóc nghiên cứu–kỹ thuật và danh mục tham khảo đồng nhất với hệ thống cài đặt.
   - **Dependencies:** Không có.
   - **Verification criteria:** Có mục đối chiếu công trình liên quan; mọi mô hình/thư viện chính ở Chương 3 đều có nguồn tham khảo chuẩn.

### P2 — Polish (Hoàn thiện chi tiết trình bày)

7. **Tác vụ P2-1 — Rà soát ký hiệu toán học, bảng biểu và chữ viết tắt**
   - **Finding IDs:** `M-01`, `M-02`, `M-03`, `M-04`, `M-05`, `M-06`
   - **Concrete task:** Thống nhất làm tròn `+13,1` hoặc ghi chú ở Bảng 3.5; chuẩn hóa diễn đạt trung vị so với Công thức (1.12); tách ký hiệu `N` ở Hình 1.3; chỉnh ký hiệu vector ở Công thức (1.11); đồng bộ danh sách định dạng tệp (`MD, TXT`) ở Hình 1.1 & 3.3a; cập nhật danh mục chữ viết tắt và sửa nhẹ nhãn nhóm câu hỏi gợi ý ở Hình 3.1b.
   - **Expected outcome:** Văn bản, công thức và hình vẽ đạt độ chỉn chu cao khi in đóng quyển.
   - **Dependencies:** P0-2, P1-2.
   - **Verification criteria:** Toàn bộ mục `M-01` đến `M-07` đã được giải quyết khi rà soát bản PDF cuối cùng.

---

## 11. Final Verdict

- **Final score:** **69 / 100**
- **Readiness classification:** **Chưa sẵn sàng nộp ngay — Cần chỉnh sửa thực chất (Substantial Revision Recommended before Submission)**
- **Strongest demonstrated contribution:** Xây dựng thành công một hệ thống hỏi đáp RAG hoàn chỉnh, có kiến trúc mô-đun rõ ràng (FastAPI + PostgreSQL/pgvector + React/TS + Expo WebView), thiết kế cơ sở dữ liệu và đồng bộ bộ nhớ đệm chặt chẽ (`cache_epoch`), độ phủ kiểm thử tự động ấn tượng (2.582 + 327 ca), và bước đầu chứng minh cải thiện truy xuất rõ rệt so với RAG cơ bản trên Sổ tay sinh viên D26 (`hit@1` từ 59,3% lên 86,7%, `MRR` từ 0,702 lên 0,923) với tinh thần báo cáo trung thực.
- **Biggest remaining risk:** Nếu giữ nguyên bản thảo hiện tại ra hội đồng bảo vệ, nhóm đối mặt rủi ro rất cao bị chất vấn và trừ điểm nặng ở hai điểm: (1) phần thực nghiệm quá hẹp (1 tài liệu, 100% câu hỏi LLM sinh, không ablation, tắt tách từ tiếng Việt, không chấm tay độ chính xác) không đủ chứng minh các cải tiến cốt lõi đã tuyên bố; và (2) các lỗi nhất quán đập vào mắt trên bản in (12 bình luận Word chưa xóa, Hình 3.5 ghi `CHUNK_STRATEGY` chưa có tác dụng, Hình 3.3b lệch số đoạn, Ca 7 xóa cứng chưa sửa).
- **Recommended next step:** Tập trung thực hiện trọn gói **P0-1, P0-2 và P0-3** trong 2–3 ngày (ưu tiên cao nhất: chạy ablation từ các cờ sẵn có, chấm tay mẫu 40–50 câu, tìm nguyên nhân cache 2,8 s, sửa lỗi xóa mềm, chụp lại Hình 3.3b/3.5 và xóa sạch 12 bình luận Word). Sau khi hoàn tất P0 và các mục chính của P1, đồ án sẽ đủ độ vững chắc để nộp và bảo vệ tốt.
- **Confidence and review limitations:** Độ tin cậy đánh giá **Cao** (100% văn bản, bảng, công thức, bình luận và 20/21 hình ảnh trong `.docx` đã được kiểm tra trực tiếp). Hạn chế chính là không thể xác định số trang in vật lý từ XML tệp `.docx` (do thiếu thẻ ngắt trang kết xuất) và không đối chiếu trực tiếp mã nguồn trong repository ngoài nội dung báo cáo.
