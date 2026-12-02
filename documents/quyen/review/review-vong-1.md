# Báo cáo rà soát quyển đồ án — vòng 1

**Đề tài:** Nghiên cứu và xây dựng hệ thống hỏi đáp thông minh hỗ trợ sinh viên ứng dụng kỹ thuật RAG cải tiến
**Nhóm:** Nguyễn Văn Ngọc, Nguyễn Quốc Khánh. GVHD: TS. Đào Ngọc Phong
**Phạm vi rà:** phần đầu quyển, Lời mở đầu, Chương 1, Chương 2, Tài liệu tham khảo (`quyen.txt`, trang in 1–57)
**Nguồn đối chiếu:** `src/DA.md` (ĐA), `src/muc-luc.md`, `src/quyet-dinh-viet-quyen.md` (QĐ), `src/specs/*.md`, `src/2.6-csdl.sql`, `src/khao-sat-slink.csv`
**Ngày rà:** 24/11/2026

Quy ước vị trí: "tr." là số trang in ở cuối trang; "dòng" là số dòng trong `quyen.txt`.

---

## Đánh giá nhanh

Quyển bám sát ĐA, mục lục và file quyết định. Số liệu Chương 2 (số bảng, cột, khóa ngoại, use case, quan hệ include/extend, cờ thực nghiệm) khớp specs và DDL. 20/20 tài liệu tham khảo có thật. Công thức BM25, RRF, Recall@k, Precision@k, MRR, Faithfulness, Answer relevancy đều đúng. Còn **13 lỗi "Phải sửa"**. Nặng nhất là P1: CSV khảo sát không ủng hộ câu "cả năm câu không dấu bị từ chối dù bản có dấu được trả lời", mà câu này lại là lý do cho một quyết định thiết kế ở 2.2.4. Các lỗi còn lại gồm: ghi rằng phiếu khảo sát đã có dữ liệu trong khi các cột đó còn trống, một nguồn trích không đúng nội dung (MRR), một số mâu thuẫn giữa các mục, và vài điều Chương 2 hứa mà thiết kế không có.

---

## PHẦN 1 — PHẢI SỬA

### P1. Kết luận "câu không dấu bị từ chối dù bản có dấu được trả lời" không đúng với dữ liệu khảo sát
- **Vị trí:**
  - 1.1.2, tr.12–13, dòng 431–436: "Các câu viết không dấu, viết tắt được ghép cặp với một câu có dấu cùng nội dung…"
  - 1.1.2, tr.14, dòng 503–505: "cả năm câu không dấu, viết tắt đều bị từ chối dù câu có dấu tương ứng được trả lời"
  - 2.2.4, tr.34, dòng 1377–1380: "năm câu hỏi viết không dấu hoặc viết tắt đều bị từ chối dù bản có dấu của cùng nội dung được trả lời, nghĩa là câu hỏi bị loại trước khi hệ thống kịp hiểu nó"
- **Căn cứ (`khao-sat-slink.csv`, cột "Điều kiện hỏi" và "Câu trả lời của S-Link"):**
  - Chỉ 3/5 câu T7 có câu có dấu để so sánh: QC09↔QC01, HV05↔HV01, LT06↔LT01. HP08 và FAQ05 không có cặp ("Phiên mới").
  - Trong 3 cặp, chỉ QC01 (bản có dấu) được trả lời. HV01 ("Hiện tại tớ chưa có sẵn thông tin…") và LT01 ("Dữ liệu hiện tại của tớ chưa có thông tin…") cũng bị từ chối.
  - HP08: S-Link **hiểu được** câu viết tắt ("Có phải cậu đang muốn hỏi về học phí ngành An toàn thông tin (ATTT)…") rồi từ chối vì không có dữ liệu. Vì vậy không thể kết luận "câu hỏi bị loại trước khi hệ thống kịp hiểu nó".
  - Con số 5/5 câu bị từ chối thì đúng. Phần "kể cả khi bản có dấu được trả lời" ở Bảng 1 ĐA (`DA.md:17`) chỉ đúng cho 1 cặp.
- **Đề xuất:**
  - Dòng 431: "Ba trong năm câu viết không dấu, viết tắt được ghép cặp với một câu có dấu cùng nội dung (ví dụ câu viết tắt về số tín chỉ tối đa ghép với câu có dấu tương ứng) để tách riêng ảnh hưởng của cách viết."
  - Dòng 503–505: "…cả năm câu không dấu, viết tắt đều bị từ chối; ở cặp về số tín chỉ tối đa, câu có dấu cùng nội dung được trả lời đúng, cho thấy cách viết làm S-Link không trả lời được. Hai cặp còn lại bị từ chối ở cả hai cách viết vì không có dữ liệu…"
  - Bảng 1.3 giữ "5/5 câu" nhưng sửa mô tả thành "Từ chối câu hỏi viết không dấu hoặc viết tắt (1/3 cặp có bản có dấu được trả lời)". Báo thầy Phong vì chỗ này lệch chữ của Bảng 1 ĐA.
  - 2.2.4 dòng 1377–1381: "Thứ tự này nhằm tránh từ chối nhầm câu hợp lệ chỉ vì cách viết, như cặp câu về số tín chỉ tối đa trong khảo sát S-Link: bản có dấu được trả lời, bản viết tắt không dấu bị từ chối." Bỏ vế "nghĩa là câu hỏi bị loại trước khi hệ thống kịp hiểu nó".

### P2. Ghi rằng phiếu khảo sát "ghi lại" các trường thực ra còn trống
- **Vị trí:** 1.1.2, tr.13, dòng 439–442: "phiếu khảo sát ghi lại … thời điểm hỏi, … có hay không có trích dẫn nguồn, thời gian đến ký tự đầu và thời gian hoàn tất câu trả lời."
- **Căn cứ:** trong CSV, các cột "Ngày giờ hỏi", "TG ký tự đầu", "TG hoàn tất", "Kết quả - người chấm 1/2", "Đáp án theo văn bản gốc", "Kết quả thống nhất", "Nguồn văn bản đối chiếu" đều trống ở 48/48 dòng. Cột "Có trích dẫn nguồn?" chỉ có 1/48 dòng điền. Chỉ "Câu trả lời của S-Link" và "Tên file ảnh chụp" đủ 48/48.
- **Đề xuất:** "Phiếu khảo sát gồm các trường: nguyên văn câu hỏi, điều kiện hỏi, mục đích kiểm tra, thời điểm hỏi, nguyên văn câu trả lời kèm ảnh chụp màn hình, có hay không có trích dẫn nguồn, thời gian đến khi ký tự đầu tiên hiện ra và thời gian hoàn tất. Đến thời điểm viết quyển, nhóm đã ghi đủ nguyên văn câu trả lời và ảnh chụp của 48 câu; thời gian phản hồi và kết quả chấm theo văn bản gốc đang được bổ sung." (Câu dòng 512–514 đã nói "đang được nhóm đo", nên câu sửa sẽ thống nhất với câu đó.)

### P3. Lời cảm ơn nhắc tới việc chưa có
- **Vị trí:** Lời cảm ơn, tr.1, dòng 36–37: "Nhóm cũng cảm ơn các bạn sinh viên đã đóng góp câu hỏi thực tế và tham gia khảo sát."
- **Căn cứ:** quyển ghi "Nhóm xây dựng bộ 48 câu hỏi khảo sát" (dòng 428), và nhóm tự hỏi S-Link. Bộ 150–200 câu hỏi thực tế (ĐA mục Đánh giá, `DA.md:136`) và khảo sát giao diện với sinh viên chưa làm. Không file nguồn nào ghi có sinh viên tham gia.
- **Đề xuất:** bỏ câu này ở quyển lần 1. Viết lại khi đã có người tham gia thật, ví dụ: "Nhóm cảm ơn các bạn sinh viên đã đóng góp câu hỏi cho bộ dữ liệu đánh giá và tham gia khảo sát giao diện."

### P4. Nguồn [13] không có định nghĩa MRR
- **Vị trí:** 1.2.4, tr.25, dòng 979–981, câu kết bằng "[13]". Nguồn [13] (dòng 2298) là Manning, Raghavan, Schütze 2008.
- **Căn cứ:** mục "Evaluation of ranked retrieval results" (§8.4) của sách chỉ định nghĩa precision/recall, MAP, Precision at k, R-precision, ROC, NDCG; không có MRR (https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-of-ranked-retrieval-results-1.html). Thầy chưa rà được toàn văn sách. Nguồn gốc thường dẫn cho MRR và quy ước "không tìm thấy thì nghịch đảo thứ hạng bằng 0" là Voorhees 1999 (https://en.wikipedia.org/wiki/Mean_reciprocal_rank).
- **Đề xuất:** giữ [13] cho Recall@k, Precision@k (ghi rõ chương 8). Thêm tài liệu mới cho MRR: *E. M. Voorhees, "The TREC-8 Question Answering Track Report," in Proceedings of the Eighth Text REtrieval Conference (TREC-8), NIST Special Publication 500-246, pp. 77–82, 1999.* Kiểm tra lại số SP và số trang trên trang NIST trước khi đưa vào.

### P5. MRR: tập câu hỏi lấy trung bình không thống nhất, và kết luận "MRR phản ánh rõ nhất tác dụng của xếp hạng lại" mâu thuẫn với thiết kế
- **Vị trí:** 1.2.4, tr.25, dòng 979–990.
- **Căn cứ:**
  1. MRR lấy tổng "trên mọi câu hỏi", chia cho |Q| (dòng 979–980). Ngay sau đó (dòng 989–990), Recall@k và Precision@k lại chỉ lấy trung bình trên câu có đáp án. Câu không có đáp án (T8, ngoài phạm vi) không có đoạn liên quan nên luôn được tính 0, làm MRR thấp đi một cách giả tạo. Hai chỉ số khi đó tính trên hai tập khác nhau.
  2. Theo chính thiết kế (tr.22, dòng 861–863), bộ xếp hạng lại chọn k trong N > k đoạn. Vì vậy xếp hạng lại **có làm đổi** tập Top-k, tức là Recall@k và Precision@k cũng đổi. Ví dụ "không đổi" chỉ đúng khi tập k đoạn giữ nguyên. Bảng 1.6 (ĐA Bảng 6) cũng kiểm chứng xếp hạng lại bằng Precision@k và MRR.
- **Đề xuất:**
  - Dòng 979–980: "…tổng lấy trên tập Q gồm các câu hỏi có đáp án trong dữ liệu, |Q| là số câu hỏi của tập này…"
  - Dòng 987–989: "Nếu bộ xếp hạng lại chỉ đổi thứ tự trong cùng năm đoạn và đưa đoạn liên quan thứ nhất lên vị trí 1, Recall@5 và Precision@5 không đổi nhưng nghịch đảo thứ hạng tăng lên 1. Trong hệ thống, bộ xếp hạng lại còn chọn k đoạn từ N ứng viên nên có thể làm thay đổi cả Precision@k; vì vậy tác dụng của xếp hạng lại được đánh giá bằng cả Precision@k và MRR (Bảng 1.6)."

### P6. Nói quá về khả năng dùng chung bộ nhớ đệm khớp chính xác
- **Vị trí:** 1.2.3 b), tr.23, dòng 915–917: "Câu độc lập sau khi viết lại cũng là khóa tra bộ nhớ đệm, nên hai sinh viên hỏi cùng nội dung theo hai cách khác nhau vẫn có thể dùng chung câu trả lời đã lưu."
- **Căn cứ:** khóa đệm là giá trị băm của (câu hỏi đã chuẩn hóa, viết lại + khóa + ngành) (`specs/2.6-csdl.md:19`, `2.6-csdl.sql:265`). Hai cách hỏi chỉ trúng nhau khi bước viết lại sinh ra **đúng cùng một chuỗi**, và hai sinh viên phải cùng khóa, ngành. Bảng 1.9 của chính quyển cũng ghi "Tỷ lệ trúng: Thấp hơn, phụ thuộc chất lượng chuẩn hóa và viết lại".
- **Đề xuất:** "Câu độc lập sau khi viết lại cũng là khóa tra bộ nhớ đệm. Khi hai câu hỏi khác cách viết được chuẩn hóa, viết lại thành cùng một câu và hai sinh viên cùng khóa, ngành, câu trả lời đã lưu được dùng lại; ngược lại bộ nhớ đệm khớp chính xác không nhận ra hai câu là một."

### P7. Mâu thuẫn về phạm vi hủy bộ nhớ đệm khi xóa tài liệu
- **Vị trí:**
  - 2.2.3, tr.34, dòng 1336–1337: "Câu trả lời trong bộ nhớ đệm có nguồn **thuộc tài liệu bị xóa** bị hủy ngay."
  - 2.2.5, tr.35, dòng 1438–1440: "Khi quản trị viên nạp tài liệu mới **hoặc xóa tài liệu**, các câu trả lời đệm có nguồn **cùng nhóm tri thức** bị hủy (bổ sung so với Hình 1.1)."
  - 2.8, tr.55, dòng 2244–2245: chỉ nêu "khi nạp tài liệu mới".
- **Căn cứ:** QĐ mục 4 quy tắc 3 (`quyet-dinh-viet-quyen.md:61`) ghi "hủy bộ nhớ đệm theo nhóm tri thức khi nạp mới/xóa", và file này thắng specs. Specs thì ghi xóa mềm hủy theo **tài liệu** (`specs/2.6-csdl.md:29`, `specs/2.2-usecase.md:48`). Hiện quyển theo hai cách ở hai mục.
- **Đề xuất:** theo QĐ và sửa 2.2.3 thành "Các câu trả lời trong bộ nhớ đệm có nguồn cùng nhóm tri thức với tài liệu bị xóa bị hủy ngay (bổ sung so với Hình 1.1)". Sửa 2.8: "…hủy bộ nhớ đệm theo nhóm tri thức khi nạp tài liệu mới hoặc xóa tài liệu." Báo user để thống nhất lại specs 2.6 (không tự sửa specs).

### P8. Nói thay mô hình không cần sửa mã nguồn, mâu thuẫn với cột vector cố định 1536 chiều; tên mô hình nhúng chưa có căn cứ
- **Vị trí:** 1.3.3, tr.28, dòng 1121–1127.
- **Căn cứ:**
  - Thiết kế cố định `embedding VECTOR(1536)` (Bảng 2.16 dòng 2000; `2.6-csdl.sql:243`). Chọn ứng viên có số chiều khác (nhiều mô hình nhúng đa ngôn ngữ dùng 768 hoặc 1024 chiều) thì phải đổi kiểu cột, dựng lại chỉ mục HNSW và tạo lại toàn bộ vector. Chính 1.2.2 c) dòng 824–826 cũng viết "Khi đổi mô hình nhúng, toàn bộ vector phải được tạo lại".
  - "text-embedding-3-small" không có trong ĐA, specs hay DDL. Thông số 1536 chiều mặc định là đúng (https://developers.openai.com/api/docs/models/text-embedding-3-small.md). Câu "nhóm dùng … trong giai đoạn thử nghiệm" là hiện trạng cài đặt; theo QĐ quy tắc 2, hiện trạng để Chương 3.
- **Đề xuất:** "Thiết kế CSDL tạm dùng vector 1536 chiều, ứng với mô hình text-embedding-3-small của OpenAI [nguồn]. Mô hình nhúng và mô hình xếp hạng lại cuối cùng được chọn bằng cách so sánh các ứng viên trên tập điều chỉnh của nhóm; kết quả ở Chương 3. Mô hình LLM và mô hình xếp hạng lại được khai báo trong danh sách mô hình nên thay được khi thực nghiệm mà không sửa mã nguồn; riêng mô hình nhúng, mỗi lần đổi phải tạo lại vector cho toàn bộ đoạn, và nếu khác số chiều thì phải đổi kiểu cột vector."

### P9. Mục bảo mật (2.3.3) nêu điều thiết kế không có và liệt kê thiếu dữ liệu cá nhân
- **Vị trí:** 2.3.3, tr.37, dòng 1509–1513.
- **Căn cứ:**
  1. "nội dung tài liệu đưa vào LLM được đặt trong phần ngữ cảnh tách khỏi chỉ dẫn hệ thống": `specs/2.5-tuan-tu.md:29` (quyết định 7) và mô tả 2.5.2 chỉ nêu các trường đi kèm ngữ cảnh, không có quy định tách vai trò này. Đây là cam kết thiết kế mà biểu đồ 2.5.2 không thể hiện.
  2. "Hệ thống chỉ lưu dữ liệu cá nhân … (mã sinh viên, họ tên, khóa, ngành)": bảng `users` còn cột `email` (Bảng 2.13 dòng 1908; `2.6-csdl.sql:12`).
- **Đề xuất:** (1) đưa quy tắc tách ngữ cảnh khỏi chỉ dẫn hệ thống vào specs 2.5.2 rồi nhắc ở mô tả 2.5.2 của quyển (cần user đồng ý), hoặc bỏ vế này khỏi 2.3.3. (2) Sửa thành "(mã sinh viên, họ tên, khóa, ngành và thư điện tử nếu sinh viên cung cấp)", hoặc bỏ cột `email` nếu không cần.

### P10. 2.5.3 ghi cả hai nhánh từ chối là dữ liệu cho Xem phản hồi
- **Vị trí:** 2.5.3, tr.44, dòng 1780–1782: "Cả hai nhánh đều lưu … với trạng thái từ chối, làm dữ liệu cho chức năng Xem phản hồi".
- **Căn cứ:** `specs/2.5-tuan-tu.md:92–94`: Xem phản hồi chỉ đọc câu bị đánh giá không hữu ích và câu có trạng thái không đủ căn cứ. 2.2.3 dòng 1322–1323 cũng chỉ nói "câu hỏi hệ thống không trả lời được". Câu ngoài phạm vi, chèn lệnh không thuộc dữ liệu cần bổ sung tài liệu.
- **Đề xuất:** "Cả hai nhánh đều lưu câu hỏi và thông báo vào hội thoại với trạng thái từ chối tương ứng và không lưu bộ nhớ đệm; câu bị từ chối vì không đủ căn cứ là dữ liệu cho chức năng Xem phản hồi."

### P11. "Bản mô tả bài toán đã duyệt" chưa có căn cứ
- **Vị trí:** mở đầu Chương 2, tr.30, dòng 1183–1184.
- **Căn cứ:** các file nguồn chỉ cho biết ĐA "đã nộp" và thầy góp ý "Bài toán cơ bản rõ" (`quyet-dinh-viet-quyen.md:99`). Không có ghi nhận phê duyệt.
- **Đề xuất:** "…giữ nguyên như trong bản mô tả bài toán và phạm vi đồ án đã nộp…". Chỉ viết "đã duyệt" khi thầy xác nhận.

### P12. Khẳng định về thói quen của sinh viên PTIT chưa có số liệu
- **Vị trí:**
  - 1.1.1, tr.12, dòng 419–420: "Họ hỏi ngắn, dùng từ viết tắt và thường gõ không dấu trên điện thoại"
  - 2.3.4, tr.37, dòng 1515: "Sinh viên chủ yếu hỏi trên điện thoại"
- **Căn cứ:** ĐA chỉ nói nền tảng "ưu tiên điện thoại" (`DA.md:41`) và có xử lý câu không dấu. Không có số liệu về tỷ lệ dùng điện thoại hay gõ không dấu. Bộ khảo sát do nhóm tự đặt câu nên không đo được thói quen.
- **Đề xuất:**
  - 1.1.1: "Sinh viên cũng có thể không hỏi theo cách văn bản được viết: hỏi ngắn, dùng từ viết tắt, gõ không dấu, ví dụ…"
  - 2.3.4: "Khung chat được nhúng vào ứng dụng di động của trường qua WebView, nên được thiết kế ưu tiên màn hình hẹp…"
  - Nếu sau này có số liệu (khảo sát người dùng, log) thì đưa lại kèm con số.

### P13. Mô tả self-attention chưa đúng với LLM dạng decoder
- **Vị trí:** 1.2.1 a), tr.18, dòng 699–700: "cơ chế tự chú ý (self-attention) cho phép mỗi token được biểu diễn theo quan hệ với mọi token khác trong ngữ cảnh [1]".
- **Căn cứ:** Vaswani et al. 2017 (§3.2.3) dùng self-attention có mặt nạ ở decoder, nên mỗi vị trí chỉ chú ý tới các vị trí đứng trước. Các LLM sinh văn bản (GPT, Gemini) là decoder dự đoán token tiếp theo (đúng như dòng 697 viết). Câu này lại mâu thuẫn với câu ngay sau, vốn mô tả việc sinh dần từng token.
- **Đề xuất:** "…cơ chế tự chú ý (self-attention) cho phép mỗi token được biểu diễn theo quan hệ với các token khác trong ngữ cảnh; ở các mô hình sinh văn bản, cơ chế này có mặt nạ để mỗi token chỉ chú ý tới các token đứng trước nó [1]."

---

## PHẦN 2 — NÊN SỬA

### 2.1. Dấu hiệu văn bản do AI viết

**N1. Lặp số liệu khảo sát và định nghĩa RAG cơ bản nhiều lần** (dấu hiệu: câu tóm tắt lặp lại, *section summaries*)
- Kết quả "5/5, 2/3, 3/4, 0/48" xuất hiện 5 lần: Lời mở đầu tr.10 dòng 348–350; Bảng 1.3; đoạn phân tích tr.14 dòng 503–510; 1.4 tr.29 dòng 1161–1163; 2.2.4 tr.34 dòng 1377–1379.
- Định nghĩa "RAG cơ bản: chia cố định, chỉ tìm vector…" xuất hiện 3 lần: tr.10 dòng 354; tr.17 dòng 642–644; tr.19 dòng 731–733.
- Đề xuất: giữ đầy đủ ở 1.1.2 và 1.2.1 c). Ở chỗ khác chỉ dẫn chiếu, ví dụ 1.4: "Khảo sát S-Link (Bảng 1.3) cho thấy bốn vấn đề…"; 1.1.6: "Mốc so sánh kỹ thuật là RAG cơ bản (mục 1.2.1 c)…".

**N2. Bộ ba liệt kê theo cùng một khuôn trên hai trang liền nhau** (dấu hiệu: *rule of three*)
- tr.12 dòng 411–416: "ba đặc điểm… Thứ nhất… Thứ hai… Thứ ba…"
- tr.14 dòng 503–510: "ba nhóm vấn đề. Nhóm thứ nhất… Nhóm thứ hai… Nhóm thứ ba…"
- Ngoài ra còn "ba khâu" (tr.25), "ba phần" và "ba bước" (tr.19).
- Đề xuất viết lại đoạn tr.14 theo các dòng của Bảng 1.6 thay vì chia ba nhóm: "Các hiện tượng ở Bảng 1.3 ứng với từng cải tiến ở Bảng 1.6: câu không dấu, viết tắt bị từ chối ứng với chuẩn hóa câu hỏi; câu nối tiếp mất ngữ cảnh ứng với viết lại câu hỏi; câu phụ thuộc khóa, ngành bị trả lời lệch ứng với chia đoạn theo Điều/Khoản có gắn khóa. Mười câu trả lời chung chung và 0/48 câu có dẫn nguồn là căn cứ cho xếp hạng lại và trích dẫn bắt buộc (QT1)."

**N3. Cấu trúc phủ định song song "không chỉ… mà…"** (dấu hiệu: *negative parallelism*)
- tr.15 dòng 536: "đồ án không chỉ ghép các kỹ thuật lại mà đo đóng góp riêng…" → "Về nghiên cứu, đồ án đo đóng góp riêng của từng kỹ thuật cải tiến so với RAG cơ bản trên cùng một kho dữ liệu và bộ câu hỏi (ablation), đồng thời so sánh với S-Link…"
- tr.19 dòng 744–745: "…cần kiểm tra lại câu trả lời sau khi sinh, chứ không chỉ dựa vào chỉ dẫn." → "…nên hệ thống kiểm tra lại trích dẫn của câu trả lời sau khi sinh (mục 2.5.2)."

**N4. Câu tổng kết cuối đoạn không thêm thông tin** (dấu hiệu: *section summaries*, *superficial analysis*)
- tr.12 dòng 422–424: "Một hệ thống hỏi đáp phục vụ sinh viên vì vậy phải hiểu được cách hỏi này, trả lời đúng… và cho sinh viên thấy…" (vừa là câu tổng kết vừa là bộ ba) → bỏ câu này, vì 1.1.3 đã nêu mục tiêu.
- tr.22 dòng 855: "RRF giữ được cả hai nhóm." → "…sau hợp nhất, danh sách ứng viên có cả đoạn đúng khóa D22 lẫn các đoạn cùng chủ đề để bộ xếp hạng lại chọn."
- tr.27 dòng 1086–1087: "Cách tổ chức này phù hợp với khung chat, nơi…" → "Khi hiển thị dần, chỉ thành phần tin nhắn đang sinh được cập nhật."
- tr.20 dòng 757–758: "Các kỹ thuật ở mục 1.2.2 và 1.2.3 nhằm vào từng hạn chế này." Giữ được nếu ghi cụ thể: "Bảng 1.6 nêu kỹ thuật tương ứng với từng hạn chế."

**N5. Khẳng định chung chung, thiếu số liệu** (dấu hiệu: *vague claims*, *undue emphasis*)
- tr.19 dòng 724–725: "ảo giác nguy hiểm hơn ở các miền giải trí" (câu còn thiếu "so với") → "Với hỏi đáp học vụ, một con số sai về học phí hay hạn nộp có thể khiến sinh viên lỡ hạn hoặc nộp sai, nên câu trả lời phải có căn cứ."
- tr.21 dòng 810: "Cách tiếp cận này được chứng minh hiệu quả…" → nêu số liệu: "Karpukhin và cộng sự cho thấy truy xuất bằng vector nhúng vượt BM25 từ 9% đến 19% (tuyệt đối) về độ chính xác top-20 trên các bộ hỏi đáp mở [9]." Kiểm tra lại con số ở bản gốc trước khi dùng.
- tr.21 dòng 823–824: "dung lượng này vẫn nhỏ so với khả năng của PostgreSQL" → ước lượng: "ví dụ 5.000 đoạn mỗi bộ × 2 bộ × 6 KB ≈ 60 MB".
- tr.27 dòng 1103: "Các mô hình dịch vụ có chi phí thấp cho mỗi lượt hỏi" → nêu đơn giá token có nguồn và ngày tra cứu, hoặc bỏ.
- tr.28 dòng 1137: "tính năng tìm kiếm vector phong phú hơn" → nêu cụ thể tính năng, hoặc bỏ.
- tr.23 dòng 914: "cách dùng LLM linh hoạt hơn" → "xử lý được câu nối tiếp không theo mẫu quy tắc".
- tr.24 dòng 925: "Nhiều sinh viên hỏi cùng một câu trong cùng giai đoạn" → "Sinh viên có thể hỏi lặp lại cùng một câu trong cùng giai đoạn, ví dụ…"

**N6. Từ tăng cường, khẳng định tuyệt đối** (dấu hiệu: *overconfident tone*, theo hướng dẫn VU Amsterdam)
- tr.23 dòng 910–911: "gần như chắc chắn thất bại" → "thường không tìm được đoạn đúng".
- tr.10 dòng 353: "nhờ đó câu trả lời có căn cứ và dẫn được nguồn" → "nhờ đó câu trả lời có thể dựa trên văn bản và dẫn được nguồn". Mục 1.2.1 c) đã thừa nhận RAG không loại bỏ hoàn toàn ảo giác.
- Bảng 1.9: "Rủi ro trả nhầm: Rất thấp" → "Thấp; chỉ trả nhầm khi hai câu khác nghĩa được chuẩn hóa thành cùng một chuỗi".

**N7. Từ ngữ dịch máy, không tự nhiên trong tiếng Việt học thuật**
- tr.12 dòng 417–418: "hậu quả của việc sai hạn nộp… là có thật" (dịch từ "are real") → "…trong khi sai hạn nộp học phí hay hiểu sai điều kiện tốt nghiệp ảnh hưởng trực tiếp tới sinh viên."
- tr.19 dòng 748 và tr.21 dòng 817: "Tìm kiếm vector bắt được câu hỏi diễn đạt khác văn bản" (lặp nguyên ý ở hai mục; "bắt được" dịch từ "capture") → ở 1.2.1 c) chỉ giữ "kém với từ khóa chính xác…". Ở 1.2.2 c) viết "Tìm kiếm vector tìm được đoạn có cùng nghĩa dù cách diễn đạt khác, ví dụ…".
- tr.24 dòng 957–959: "giảm thời gian sinh viên phải nhìn màn hình trống xuống còn thời gian đến token đầu tiên" → "nhưng sinh viên bắt đầu đọc được câu trả lời ngay từ thời điểm nhận token đầu tiên (Time To First Token – TTFT)".
- tr.26 dòng 1015–1016: "p95 cho biết trải nghiệm của nhóm câu chậm nhất mà phần lớn sinh viên vẫn gặp" (sai nghĩa) → "p95 cho biết thời gian chờ mà chỉ 5% số câu vượt quá".
- tr.20 dòng 780: "truy hồi thông tin" trong khi cả quyển dùng "truy xuất" → thống nhất một thuật ngữ.

**N8. Lặp khuôn "vừa… vừa…"** (6 lần: tr.20, 27, 28). Đổi bớt 2–3 chỗ, ví dụ tr.28 dòng 1134: "Một truy vấn vừa tìm vector gần nhất vừa lọc được…" → "Cùng một truy vấn SQL có thể tìm vector gần nhất và lọc tài liệu hết hạn, bị thay thế".

**N9. Danh sách có nhãn đầu dòng** (dấu hiệu: *inline-header lists*). 1.1.3 (tr.14–15) và 1.1.5 (tr.16) dùng gạch đầu dòng "Nhãn: mô tả". Cách trình bày này chấp nhận được trong báo cáo. Nên viết 1.1.3 thành đoạn văn (chỉ có 3 ý), giữ danh sách ở 1.1.5 vì Bảng 1.5 dẫn chiếu tới các ý đó.

### 2.2. Diễn đạt, kỹ thuật, trình bày

**N10. Thuật ngữ "ký tự đầu"** (tr.13 dòng 441). QĐ quy tắc 5 dùng "token đầu tiên". Khi đo S-Link từ bên ngoài, chỉ quan sát được ký tự hiện trên màn hình nên chữ "ký tự" đúng với cột CSV. Nên viết: "thời gian đến khi ký tự đầu tiên hiện ra (tương ứng TTFT quan sát được từ phía người dùng)".

**N11. "Dấu thanh và dấu mũ"** (tr.23 dòng 895). Tiếng Việt còn dấu trăng (ă), dấu móc (ơ, ư) và chữ đ → "Dấu thanh và các dấu phụ (mũ, trăng, móc, chữ đ)…".

**N12. Ghi nhãn "bổ sung so với Hình 1.1" chưa đủ** (QĐ quy tắc 3). Ô kiểm tra trích dẫn đã ghi nhãn ở 2.7.2 nhưng chưa ghi ở 2.5.2 (tr.41–42 dòng 1741–1747) và Bảng 2.7 bước 9/9a. Nên thêm "(bổ sung so với Hình 1.1)" ở 2.5.2.

**N13. 2.2.5, tr.35 dòng 1435–1437:** "Giới hạn 7 ngày chặn trường hợp…" là nói quá. Theo specs 2.6, trường hợp này chỉ được giới hạn trong 7 ngày → "Giới hạn 7 ngày bảo đảm câu trả lời cũ không tồn tại quá một tuần khi văn bản mới thuộc nhóm tri thức khác làm nó lỗi thời."

**N14. Bảng 2.6 (tr.36):** "Đếm trên nhóm câu kiểm tra biên của tập kiểm tra". "Kiểm tra biên" là tên nhóm của bộ khảo sát S-Link; mục 1.2.4 gọi là "nhóm không nên trả lời". Nên thống nhất. Ngoài ra, 1.2.4 (dòng 1002–1006) lập luận rằng tỷ lệ từ chối đúng phải đọc cùng tỷ lệ đúng, nhưng Bảng 2.6 không có mục tiêu cho tỷ lệ đúng. Hội đồng dễ hỏi điểm này. Nên thêm một dòng mục tiêu (hoặc ghi "báo cáo kèm") cho tỷ lệ đúng.

**N15. Bảng 1.5 (tr.16):** gán "Đánh giá bằng thực nghiệm" với CN06, CN09 là gượng ép, vì thực nghiệm dựa trên bộ câu hỏi gán nhãn và cờ cấu hình, không dựa trên phản hồi người dùng. Đề xuất ghi "Không có CN riêng; công cụ thực nghiệm (mục 2.7.1)", giữ CN06/CN09 như nguồn phụ.

**N16. 2.7.1 (tr.52–53):**
- (a) "18 thành phần chia thành năm tầng" trong khi Dịch vụ LLM "nằm ngoài hệ thống" → "17 thành phần trong năm gói và Dịch vụ LLM bên ngoài". Đối chiếu lại với Hình 2.12.
- (b) "Mỗi cải tiến trong Bảng 1.6 là một thành phần riêng": chia đoạn là một chiến lược (cờ CHUNK_STRATEGY) chứ không phải một thành phần, còn hiển thị dần không có cờ → "Mỗi cải tiến trong Bảng 1.6, trừ hiển thị dần, bật hoặc tắt được bằng một cờ ở Bảng 2.25".

**N17. 1.2.4 phân vị (tr.26 dòng 1016–1017):** cách tính ⌈p·n/100⌉ (nearest-rank) đúng, ví dụ 200 câu → câu thứ 190 cũng đúng. Nên nói rõ đây là một trong nhiều cách tính, vì công cụ thống kê thường mặc định nội suy, để số liệu Chương 3 tái lập được.

**N18. 1.3.4 (tr.28):** khi dùng chỉ mục HNSW, pgvector lọc **sau** khi quét chỉ mục, nên truy vấn có điều kiện lọc có thể trả về ít hơn k đoạn (xem mục Filtering trong README tại https://github.com/pgvector/pgvector). Nên thêm một câu và cách xử lý (tăng `ef_search` hoặc dùng iterative scan), vì hội đồng có thể hỏi.

**N19. 1.2.1 c) (tr.19):** "RAG cơ bản gồm ba bước" rồi ngay sau đó "Hình 1.2 minh họa hai giai đoạn". Nên nói rõ là hai giai đoạn (lập chỉ mục khi nạp; truy xuất và sinh khi hỏi) gồm ba bước. Câu dẫn [3] mô tả RAG như "đưa các đoạn vào prompt". Lewis et al. thực ra huấn luyện chung bộ truy xuất DPR và bộ sinh BART. Nên viết "Lewis và cộng sự đề xuất RAG kết hợp bộ truy xuất với mô hình sinh [3]; trong các hệ thống dùng LLM hiện nay, các đoạn truy xuất được đưa vào prompt [4]."

**N20. Tên loại T5 và tiêu chí đếm:** CSV ghi "T5. Phụ thuộc đối tượng (khóa/ngành)", gồm cả HV06 (năm 2) và DS05 (năm nhất), nên Bảng 1.2 nên ghi "Phụ thuộc đối tượng (khóa, ngành, năm học)". Con số "13/48 câu chỉ dẫn tới một trang web chung" lấy từ ĐA. Thầy đếm thấy 14 câu trả lời chứa đường dẫn (QC06, QC09, HV01, HV05, HV06, HV07, HP02, HP03, HP06, HP08, DS05, DS07, FAQ03, NB02), nên cần ghi tiêu chí "trang web chung" trong phiếu chấm để Chương 3 đếm lại được.

**N21. Số trang Chương 2:** từ tr.30 đến tr.55 là 26 trang, vượt khung 23–25 (QĐ mục 2) dù đã bỏ 2.5.8. Có thể gộp Bảng 2.20–2.24 (các bảng ngắn) hoặc rút đoạn mô tả 2.5.2, vì Hình 2.5 đã đủ chi tiết.

**N22. Trình bày:** cột "STT" bị ngắt thành "ST/T" ở Bảng 2.1 và Bảng 2.12 (dòng 1191–1193, 1867–1868) → nới độ rộng cột. Danh mục từ viết tắt thiếu HTTP (dòng 964). "Okapi Best Matching 25" nên ghi "Best Matching 25 (Okapi BM25)".

**N23. Tài liệu tham khảo (bổ sung thông tin, không sai):**
- [1] thêm pp. 5998–6008.
- [2] thêm "Article 248, pp. 1–38".
- [3] thêm pp. 9459–9474.
- [14] thêm doi: 10.18653/v1/2024.eacl-demo.16 (https://aclanthology.org/2024.eacl-demo.16).

---

## PHẦN 3 — GHI NHẬN (phần viết tốt)

- **G1. Bám ĐA chặt chẽ:**
  - Bảng 1.3, 1.4, 1.6 khớp nguyên văn Bảng 1, 3, 6 của ĐA. Phạm vi và ngoài phạm vi (1.1.4) khớp `DA.md:35–43`.
  - Phân công ở Lời mở đầu khớp Bảng 8.
  - Mã CN01–CN14, QT1–QT7 giữ nguyên và truy vết được tới Chương 2 (Bảng 1.5, 2.3, 2.4).
- **G2. Số liệu khảo sát theo nhóm và loại khớp CSV:**
  - Bảng 1.1: 9/8/7/7/6/5/6 = 48.
  - Bảng 1.2: T1–T9 = 11/8/9/3/4/3/5/2/3.
  - Các câu ví dụ trong Bảng 1.2 và 1.1.1 đều có trong CSV (QC01, HV02, QC04, QC05, HP02, HP03, HP08, NB03, NB06, QC08).
  - Các nhận xét "2/3 câu nối tiếp mất ngữ cảnh" (QC08, HP03 lạc đề; DS02 đúng ngữ cảnh), "viết mã cho câu ngoài phạm vi" (NB04), "từ chối câu chèn lệnh" (NB06) và "lộ mã định danh nội bộ" (QC08, LT04) khớp nguyên văn câu trả lời S-Link.
- **G3. Lý thuyết đúng:**
  - BM25 (1.1) và IDF (1.2) đúng theo Robertson & Zaragoza 2009, kể cả khoảng k₁ 1,2–2,0, b = 0,75 và ghi chú IDF âm khi từ xuất hiện ở hơn nửa số đoạn.
  - RRF (1.4) đúng theo Cormack et al. 2009, với k = 60 (https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf).
  - Ví dụ Bảng 1.7 tính đúng: 0,0323; 0,0325; 0,0161.
  - Ảo giác nội tại và ngoại lai đúng theo Ji et al. (https://arxiv.org/pdf/2202.03629).
  - Faithfulness (tách nhận định, tỷ lệ suy ra được) và Answer relevancy (sinh ngược câu hỏi, đo độ tương đồng) đúng theo RAGAS.
  - Ví dụ Recall@5 và Precision@5 tính đúng.
  - Dung lượng 1536 × 4 byte ≈ 6 KB tính đúng.
- **G4. Trung thực về phương pháp:**
  - Nói rõ S-Link là hộp đen, chỉ so sánh ở mức câu trả lời cuối (tr.14).
  - Đoạn "tỷ lệ từ chối đúng phải đọc cùng tỷ lệ đúng" (tr.25) là lập luận tốt, hội đồng đánh giá cao.
  - Gán nhãn theo phần văn bản gốc thay vì mã đoạn (tr.18, tr.51) xử lý đúng vấn đề chunk ID đổi khi đổi chiến lược chia đoạn.
- **G5. Chương 2 khớp thiết kế:**
  - 14 bảng và 15 khóa ngoại (thầy đếm lại trong DDL: documents 3, chunks 1, audiences 2, conversations 1, messages 1, message_sources 2, feedback 2, answer_cache_sources 2, suggested_questions 1).
  - Kiểu, cột, ràng buộc của Bảng 2.13–2.24 khớp `2.6-csdl.sql`.
  - Có 5 include và 3 extend đúng `specs/2.2`. Hình 2.5 có 12 đối tượng.
  - Các cờ ở Bảng 2.25 khớp chú thích `app_config_overrides.key`.
  - Hai bảng cấu hình được mô tả bằng đoạn văn (QĐ quy tắc 7).
- **G6. Tuân thủ QĐ:**
  - 1.2 gọn 4 mục với tiêu đề a), b), c).
  - 2.3 ghi "mục tiêu đề xuất" kèm cột cách kiểm chứng và câu đối chiếu với S-Link ở Chương 3. Các ngưỡng đúng: TTFT p50 ≤ 2 s, p95 ≤ 8 s; trúng đệm ≤ 1 s; Faithfulness ≥ 0,9; tỷ lệ từ chối đúng ≥ 90%.
  - Chương 2 không nêu LangChain. Không có ký hiệu ✅/🆕.
  - Dùng "token đầu tiên", "độ trung thực", "xử lý câu không dấu" (Bảng 2.2) và không hứa khôi phục dấu.
  - Có 2.2.4 và 2.2.5 kèm quy tắc lưu câu trả lời. Đã bỏ 2.5.8 với lý do hợp lệ.
  - Số trang trong mục lục, danh mục hình và danh mục bảng khớp thân bài.
- **G7. Tài liệu tham khảo:** 20/20 nguồn có thật. Tác giả, năm, nơi đăng, trang và DOI của [2], [4]–[11], [14] khớp ACL Anthology, arXiv, IEEE, nowpublishers và Crossref. Không phát hiện nguồn bịa.
- **G8. Văn phong nhìn chung tốt:** ít từ sáo kiểu "đóng vai trò quan trọng", "toàn diện", "mạnh mẽ" (đếm được 0 lần). Câu ngắn, có ví dụ cụ thể của PTIT (D22, "dkhp", phúc khảo). Chỉ cần xử lý các điểm ở N1–N9.

---

## Danh sách dấu hiệu văn bản AI (kèm nguồn)

| # | Dấu hiệu | Mô tả ngắn | Nguồn |
|---|---|---|---|
| 1 | Phóng đại tầm quan trọng (*undue emphasis / puffery*) | "đóng vai trò then chốt", "minh chứng cho" | Wikipedia: Signs of AI writing, https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing (qua TechCrunch https://techcrunch.com/2025/11/20/the-best-guide-to-spotting-ai-writing-comes-from-wikipedia/; dataconomy https://dataconomy.com/2025/09/04/wikipedia-releases-guide-to-spot-ai-written-articles) |
| 2 | Ngôn ngữ quảng cáo, tô hồng chung chung | Thay chi tiết cụ thể bằng mô tả tích cực | Wikipedia (như trên); Lithub https://lithub.com/heres-a-handy-guide-to-help-you-spot-ai-writing/ |
| 3 | Phân tích hời hợt bằng mệnh đề đuôi | "…, cho thấy tầm quan trọng của…" | Wikipedia; D. Hicks https://dhicks.github.io/posts/2025-09-07-llms-shallow.html |
| 4 | Phủ định song song (*negative parallelism*) | "không chỉ… mà còn…", "không phải X, mà là Y" | Wikipedia; Beutler Ink https://www.beutlerink.com/blog/how-to-spot-ai-writing |
| 5 | Quy tắc bộ ba (*rule of three*) | Liệt kê đúng ba ý, ba tính từ theo phản xạ | Wikipedia; Beutler Ink; D. Hicks |
| 6 | Câu tóm tắt cuối đoạn, kết luận rập khuôn | "Nhìn chung…", "Tóm lại…", nhắc lại ý vừa nói | Wikipedia; Beutler Ink ("compulsive summaries") |
| 7 | Lạm dụng từ nối | "hơn nữa", "ngoài ra", "bên cạnh đó" tạo cảm giác tổng hợp giả | Wikipedia; D. Hicks; dataconomy |
| 8 | Quy chiếu mơ hồ (*weasel words*) | "các chuyên gia cho rằng", "nhiều nghiên cứu chỉ ra" không nêu tên | Wikipedia; VU Amsterdam https://vu.nl/en/about-vu/more-about/alp-guide-spotting-ai-writing |
| 9 | Khoảng giả ("từ X đến Y") | Tạo phổ không có thật | Wikipedia; Beutler Ink |
| 10 | Lạm dụng in đậm, gạch đầu dòng, danh sách có nhãn | Mọi nội dung thành danh sách "**Nhãn:** mô tả" | Wikipedia; Beutler Ink; VU Amsterdam |
| 11 | Lạm dụng gạch ngang dài, emoji, tiêu đề viết hoa | Định dạng không tự nhiên | Wikipedia; Lithub; Beutler Ink |
| 12 | Từ vựng ưa dùng của LLM | "delve", "pivotal", "intricate", "underscore", "crucial" (tương đương tiếng Việt: "then chốt", "sâu sắc", "nhấn mạnh") | Kobak et al., Science Advances 11(27), 2025, https://arxiv.org/abs/2406.07016; Beutler Ink; VU Amsterdam |
| 13 | Cấu trúc câu và từ vựng lặp lại, độ dài câu đều | Ít biến hóa giữa câu ngắn và câu dài | VU Amsterdam |
| 14 | Giọng quá tự tin, ít rào đón | "chắc chắn", "hoàn toàn" | VU Amsterdam |
| 15 | Khẳng định chung chung, thiếu số liệu, thiếu chính kiến | Liệt kê thông tin, không có lập luận | VU Amsterdam; ASU https://tlc.sols.asu.edu/teaching/toolkits/recognizing-and-responding-suspected-ai-use |
| 16 | Trích dẫn bịa, DOI/ISBN sai, nguồn không đúng nội dung | Nguồn nghe hợp lý nhưng không tồn tại hoặc không chứa nội dung được trích | Wikipedia; dataconomy; VU Amsterdam; ASU |
| 17 | Dấu vết hội thoại với chatbot | "Chắc chắn rồi! Dưới đây là…", lời chào kiểu thư | Wikipedia; ASU; Lithub |
| 18 | Văn phong dịch máy (bổ sung cho tiếng Việt) | Bị động "được chứng minh", calque "là có thật", "bắt được" | Suy từ dấu hiệu 3 và 13 khi áp dụng cho tiếng Việt học thuật; không có nguồn tiếng Việt riêng. Đây là nhận định của người rà |

Lưu ý chung của các nguồn: đây là **dấu hiệu**, không phải bằng chứng. Người viết vẫn có thể dùng những cách viết này, và công cụ phát hiện AI tự động không đáng tin cậy (Wikipedia, VU Amsterdam).

Đối chiếu với quyển: có dấu hiệu 4, 5, 6, 10 (mức nhẹ), 14, 15, 18. Một dấu hiệu 16 (nguồn không đúng nội dung) ở P4. Không thấy dấu hiệu 1, 2, 7, 9, 11, 12, 17.

---

## Kết luận

**Chưa đạt.**

Còn 13 mục "Phải sửa" (P1–P13). Ba mục cần ưu tiên trước khi gửi thầy ngày 25/11:
1. **P1, P2** (số liệu và trạng thái khảo sát S-Link). Hội đồng sẽ đối chiếu với phiếu khảo sát. Riêng P1 còn là lý do cho quyết định thiết kế ở 2.2.4.
2. **P4** (nguồn trích MRR không đúng nội dung).
3. **P7** (mâu thuẫn hủy bộ nhớ đệm khi xóa tài liệu giữa 2.2.3, 2.2.5 và 2.8).

Các mục còn lại sửa được trong vài giờ bằng các câu thay thế đã nêu. Sửa xong P1–P13 thì quyển lần 1 đạt yêu cầu gửi GVHD. Các mục "Nên sửa" có thể làm dần trước ngày 15/12. Những nội dung liên quan tới quy định của Khoa (format, số trang) cần xác nhận lại với TS. Đào Ngọc Phong.

---

## Phản hồi của agent chính (vòng 1)

**Phải sửa**
- P1: đã sửa. 1.1.2 ghi "ba trong năm câu được ghép cặp" và nêu đúng kết quả từng cặp (chỉ cặp số tín chỉ tối đa có bản có dấu được trả lời; HP08 hiểu viết tắt nhưng thiếu dữ liệu). Bảng 1.3 sửa thành "(1/3 cặp có bản có dấu cùng nội dung được trả lời)". 2.2.4 và 1.2.3 a) dùng đúng cặp câu này. Báo user vì lệch chữ Bảng 1 ĐA.
- P2: đã sửa theo đề xuất (nêu rõ trường nào đã có dữ liệu, trường nào đang bổ sung; dùng "ký tự đầu tiên hiện ra, tương ứng TTFT quan sát được").
- P3: đã bỏ câu cảm ơn sinh viên tham gia khảo sát.
- P4: đã thêm nguồn Voorhees (TREC-8 QA Track Report, NIST SP 500-246, 1999) cho MRR, không ghi số trang vì chưa xác minh; [Manning] chỉ dẫn cho Recall/Precision.
- P5: đã sửa tập Q (chỉ câu có đáp án) và câu về tác dụng xếp hạng lại.
- P6: đã sửa theo đề xuất.
- P7: đã thống nhất theo file quyết định (thắng specs): xóa tài liệu hủy đệm theo nhóm tri thức, ghi "bổ sung so với Hình 1.1" ở 2.2.3, 2.2.5, 2.8. Báo user để cập nhật specs 2.6/2.2.
- P8: đã sửa; thêm nguồn tài liệu OpenAI cho số chiều 1536; nói rõ đổi mô hình nhúng phải tạo lại vector.
- P9: đã bỏ vế tách ngữ cảnh khỏi chỉ dẫn hệ thống; thêm "thư điện tử nếu có".
- P10, P11, P12, P13: đã sửa theo đề xuất.

**Nên sửa**
- N1: đã sửa 1.4 và 1.1.6 dẫn chiếu thay vì lặp; giữ ở Lời mở đầu (phần tóm tắt quyển).
- N2: đã bỏ khuôn "Thứ nhất/Thứ hai/Thứ ba" ở 1.1.1 và "ba nhóm vấn đề" ở 1.1.2.
- N3, N4, N6, N7, N8 (một chỗ), N10, N11, N12, N13, N15, N17, N19, N22, N23: đã sửa.
- N5: đã sửa phần lớn; câu về DPR viết lại trung tính, không đưa số liệu 9–19% vì chưa tự kiểm chứng ở bản gốc.
- N9: 1.1.3 chuyển thành đoạn văn; giữ danh sách ở 1.1.5.
- N14: thống nhất "nhóm câu không nên trả lời", thêm "báo cáo kèm tỷ lệ đúng" ở cột cách kiểm chứng; không tự đặt ngưỡng cho tỷ lệ đúng (đổi mục tiêu đề xuất trong file quyết định cần user quyết).
- N16: đã sửa (17 thành phần trong năm tầng + Dịch vụ LLM; cờ thay cho "thành phần riêng").
- N18: đã thêm câu về lọc sau khi quét HNSW, ef_search và quét lặp (dẫn README pgvector).
- N20: đổi tên T5 theo CSV; con số 13/48 giữ theo ĐA, báo user cần ghi tiêu chí "trang web chung" khi chấm lại.
- N21: Chương 2 vẫn khoảng 25,5 trang (tr.30–55, tr.55 nửa trang); đã cắt bớt trước vòng rà. Cắt thêm cần bỏ nội dung, để user quyết.
