# Academic Thesis Review

## 1. Review Metadata

- **Tên đề tài:** Nghiên cứu và xây dựng hệ thống hỏi đáp thông minh hỗ trợ sinh viên ứng dụng kỹ thuật RAG cải tiến
- **Ngành:** Công nghệ thông tin (truy hồi thông tin, xử lý ngôn ngữ tự nhiên, kỹ thuật phần mềm)
- **Bậc:** Đồ án tốt nghiệp đại học (nhóm 2 sinh viên, PTIT, GVHD TS. Đào Ngọc Phong)
- **Tệp đã thẩm định:** `documents/Đồ án tốt nghiệp nhóm 5 - lần 2.docx` (bản "lần 2")
- **Phạm vi đã đọc:** Toàn bộ phần văn bản (từ bìa tới Danh mục tài liệu tham khảo), 23 bảng, 13 công thức (trích từ OMML và đối chiếu từng công thức), 12 comment Word còn sót trong tệp. Hình: đã xem trực tiếp 5/21 ảnh (Hình 1.1 phần 1, Hình 2.4 phần 1, Hình 2.5, Hình 2.6, Hình 3.5); 16 ảnh còn lại (ảnh chụp giao diện, use case, logo, trang giao nhiệm vụ) chỉ được đánh giá qua chú thích và lời văn xung quanh.
- **Đối chiếu bên ngoài:** Có một điểm (F‑004) được kiểm chứng bằng bản chuyển đổi Markdown của chính Sổ tay sinh viên khóa 2026 trong repo (`backend/storage/converted/74650b25….md`). Các tài liệu tham khảo [1]–[15] được đối chiếu với hiểu biết chuyên môn về thông tin xuất bản (tác giả, nơi đăng, số trang, DOI), không tra cứu trực tuyến.
- **Hạn chế:** Tệp DOCX không có ngắt trang đã render nên **không xác định được số trang thật**; mọi vị trí được dẫn theo mục, bảng, hình, công thức. Không xem được mã nguồn của các lượt đo, nên mọi số liệu thực nghiệm được coi là do tác giả báo cáo.
- **Ngày thẩm định:** 15/12/2026

---

## 2. Executive Summary

**Đánh giá chung.** Đây là một đồ án kỹ thuật **khối lượng lớn, mạch lạc và trung thực bất thường** so với mặt bằng đồ án đại học. Chuỗi lập luận *khảo sát S‑Link → hạn chế quan sát được → bài toán → chức năng/quy tắc (CN/QT) → thiết kế → cài đặt → đo* được xây dựng chặt, có truy vết hai chiều (Bảng 1.5, 1.6, 2.2, 2.3, 2.9). Cơ sở lý thuyết đúng: cả 13 công thức đều đúng, các ví dụ số (RRF Bảng 1.7, MRR, phân vị) tính lại đều khớp. Phần thực nghiệm có những lựa chọn phương pháp tốt hiếm gặp: gán nhãn theo phần văn bản gốc thay vì theo mã đoạn, chia tập điều chỉnh/kiểm tra để hiệu chỉnh ngưỡng, báo cáo tách tỷ lệ từ chối đúng và từ chối nhầm, phân tích theo từng câu và theo dạng câu. Các mục tiêu không đạt đều được báo cáo thẳng.

**Điểm mạnh nhất.**
1. Hệ thống hoàn chỉnh, chạy được: lõi RAG nhiều thành phần, quản lý phiên bản văn bản bằng giao dịch CSDL có xét tới tranh chấp đồng thời (`cache_epoch`, thứ tự khóa để tránh deadlock, mục 2.6.1), 2 582 ca kiểm thử tự động phía máy chủ.
2. Cải thiện truy xuất tổng hợp so với RAG cơ bản lớn và nhất quán: hit@1 0,593 → 0,867, MRR 0,702 → 0,923, không câu nào kém đi (Bảng 3.5; đã tính lại khớp với 113 câu).
3. Nhóm tự nêu rất đầy đủ các hạn chế (mục 3.6, Kết luận).

**Điểm yếu quan trọng nhất.**
1. **Phần thực nghiệm không kiểm chứng các cải tiến mà chính khảo sát dùng làm động cơ** (câu không dấu/viết tắt, câu nối tiếp, phụ thuộc khóa/ngành), và không tách đóng góp của từng kỹ thuật. Cả 6 cách kiểm chứng ở Bảng 1.6 đều chưa thực hiện như đã đặt ra (F‑001).
2. **Độ hợp lệ của bộ đánh giá còn hạn chế:** chỉ 1 tài liệu, câu hỏi do LLM sinh từ chính tài liệu, chưa đo được độ đúng của câu trả lời, các chỉ số do LLM chấm chưa được chấm tay đối chứng như thiết kế đã hứa (F‑002, F‑003).
3. **Một tuyên bố thực nghiệm bị chính kho dữ liệu bác bỏ:** "7/10 câu nằm ngoài kho" (mục 3.5.6). Ít nhất 2 câu ("Học phí học lại?", "KHMT học môn gì?") có nội dung trong Sổ tay D26, nên nhiều khả năng đây là **từ chối nhầm** (F‑004).
4. Hệ thống được mô tả ở Chương 1–2 có nhiều điểm khác với hệ thống thực sự được đo ở Chương 3, ví dụ BM25 tách từ theo khoảng trắng chứ không tách từ tiếng Việt, và ảnh Hình 3.5 mâu thuẫn với lời văn (F‑006, F‑013).

**Mức sẵn sàng.** *Có thể bảo vệ sau khi sửa có trọng tâm.* Không có lỗi nào làm mất hiệu lực đóng góp cốt lõi (hệ thống chạy được, truy xuất tốt hơn RAG cơ bản trên bộ đo). Tuy vậy, F‑004 và các mâu thuẫn mô tả/đo (F‑006, F‑013) phải được sửa trước khi nộp, và nên bổ sung ít nhất một lượt đo tách riêng từng cải tiến (ablation) vì kiến trúc đã có sẵn cờ.

**Độ tin cậy của đánh giá:** Cao với các phát hiện dựa trên văn bản. Trung bình–cao với F‑004, vì kiểm chứng trên bản chuyển đổi của cùng tài liệu nguồn, không phải trên đúng chỉ mục đã đo.

---

## 3. Scorecard

| Dimension | Weight | Score | Assessment | Evidence |
|---|---|---|---|---|
| Xác định bài toán và mục tiêu | 10 | **8,0** | Bài toán rõ, có khảo sát làm căn cứ, phạm vi tường minh, truy vết bài toán → CN/QT tốt | §1.1.2–1.1.6, Bảng 1.3–1.6. Trừ điểm: động cơ "câu không dấu bị từ chối" chỉ dựa trên 1 cặp đối chứng (F‑009); câu "khắc phục ba hạn chế của S‑Link" (§1.1.3) mơ hồ |
| Tổng quan tài liệu và định vị nghiên cứu | 10 | **5,5** | Cơ sở lý thuyết đúng, trích dẫn chuẩn, nhưng thiếu phần tổng quan các công trình liên quan và thiếu định vị đóng góp | §1.2, MỞ ĐẦU. Không có so sánh với hệ thống hỏi đáp quy chế/giáo dục tiếng Việt nào; không trích các mô hình/công cụ thực dùng (F‑010) |
| Phương pháp và tính đúng đắn lý thuyết | 15 | **12,0** | 13/13 công thức đúng; thiết kế đánh giá trên giấy tốt (nhóm bằng chứng, chia tập, ngưỡng) | §1.2.2–1.2.4, §2.6.1. Trừ điểm: tự mâu thuẫn về khả năng so sánh chỉ số theo đoạn giữa hai cách chia (F‑005) |
| Cài đặt kỹ thuật | 15 | **12,0** | Hệ thống đầy đủ, thiết kế giao dịch và bộ nhớ đệm cẩn thận, kiểm thử tự động lớn | §2.5–2.7, §3.2, §3.4. Trừ điểm: xóa cứng trái thiết kế và QT3 (F‑008); BM25 và từ điển viết tắt khác mô tả (F‑006); độ trễ bộ nhớ đệm khó giải thích (F‑007) |
| Thực nghiệm và đánh giá | 15 | **8,0** | So sánh tổng hợp có kiểm soát (cùng LLM, cùng mô hình nhúng, cùng k), không rò rỉ khi hiệu chỉnh ngưỡng; nhưng không có ablation, kho 1 tài liệu, câu hỏi do LLM sinh, thiếu độ đúng, so sánh S‑Link n=10 | §3.5.1–3.5.6 (F‑001, F‑002, F‑003, F‑005, F‑011, F‑014) |
| Kết quả, thảo luận, kết luận | 15 | **10,5** | Diễn giải thận trọng, giới hạn kết luận đúng mức, nêu rõ mục tiêu chưa đạt; nhưng có một tuyên bố bị bác bỏ, phân tích lỗi mỏng | §3.5.6 (F‑004), §3.5.7 (không có ví dụ định tính), F‑007 |
| Văn phong học thuật và cấu trúc | 8 | **6,5** | Văn rõ, thuật ngữ nhất quán, định nghĩa viết tắt ngay lần đầu | Còn 12 comment nội bộ trong tệp; số trang ghi cứng; vài lỗi nhỏ (§6) |
| Tài liệu tham khảo, tái lập, liêm chính | 7 | **4,5** | 15 tài liệu học thuật chính xác, mọi mục đều được trích; thiếu trích dẫn cho mô hình/công cụ, thiếu thông tin để tái lập | F‑010, F‑012; tài liệu web thiếu ngày truy cập |
| Đóng góp và tính nhất quán tổng thể | 5 | **3,5** | Đóng góp chính là tích hợp kỹ thuật và đánh giá hệ thống, phù hợp bậc đại học; tính nhất quán bị giảm bởi các khoảng cách giữa thiết kế và đo | Tổng hợp |
| **TOTAL** | **100** | **70,5** | **Chấp nhận được, cần sửa có trọng tâm** | |

**Các khoản trừ lớn:** (i) Thực nghiệm −7: không tách đóng góp, không đo các cải tiến làm động cơ, bộ dữ liệu ít đại diện. (ii) Tổng quan −4,5: thiếu phần công trình liên quan và định vị. (iii) Kết quả −4,5: tuyên bố "7/10 ngoài kho" bị bác bỏ, các bất thường về độ trễ chưa giải thích. Mỗi vấn đề gốc chỉ bị trừ ở một tiêu chí chính; ví dụ việc thiếu ablation chỉ trừ ở *Thực nghiệm*, không trừ lại ở *Kết luận* vì phần kết luận đã tự giới hạn đúng mức.

---

## 4. Critical Findings

*Không có phát hiện mức Critical.* Không vấn đề nào làm mất hiệu lực đóng góp trung tâm hay gợi ý vi phạm liêm chính. Kết quả truy xuất tổng hợp (Bảng 3.5) nhất quán nội bộ và được hai loại chỉ số độc lập (theo nhãn và do LLM chấm) cùng ủng hộ.

---

## 5. Major and Moderate Findings

### [F-001] Thực nghiệm không kiểm chứng các cải tiến làm động cơ của đề tài và không tách đóng góp từng kỹ thuật

- **Severity:** MAJOR
- **Category:** Thiết kế thực nghiệm / căn chỉnh mục tiêu và bằng chứng
- **Location:** §1.1.3 (mục tiêu), Bảng 1.6 (§1.1.6), §1.2.2 d–e, §2.7 cuối, §2.8, §3.5.2 đoạn 3, §3.5.3, §3.6, Kết luận mục 2
- **Evidence:**
  - Bảng 1.6 đặt ra 6 cách kiểm chứng, mỗi cách cho một cải tiến: "Recall@k trên các cặp câu có dấu và không dấu…", "Recall@k trên tập câu hỏi nối tiếp…", "Recall@k trên tập câu phụ thuộc khóa, ngành: chia cố định so với chia theo Điều/Khoản…", "Recall@k, MRR… của ba cấu hình: vector, BM25, tìm kiếm lai", "Precision@k, MRR… và thời gian tăng thêm" (xếp hạng lại), "p50, p95 và TTFT, có và không có bộ nhớ đệm".
  - §3.5.2: "lượt đo chưa đo được tác dụng của gắn khóa, ngành và của viết lại câu hỏi nối tiếp… Lượt đo cũng chưa bật, tắt riêng từng cờ…, nên chênh lệch ở mục 3.5.3 là đóng góp chung."
  - §3.5.3: "Tác dụng riêng của chuẩn hóa câu không dấu chưa được đo"; "Precision@k… chưa được tính".
  - §1.1.3: mục tiêu "khắc phục ba hạn chế của S‑Link và **đo được mức cải thiện bằng số liệu**".
- **Problem:** Cả ba hiện tượng khảo sát được dùng làm động cơ chính (Bảng 1.3: không dấu 5/5, nối tiếp 2/3, phụ thuộc khóa 3/4) đều không có số đo nào ở Chương 3. Trong 6 cách kiểm chứng của Bảng 1.6, không cách nào được thực hiện như đã đặt ra. Cách thứ 6 chỉ có một lần đo tay. Cấu hình đầy đủ khác RAG cơ bản ở ít nhất 7 yếu tố cùng lúc (§3.5.2: cách chia đoạn, đoạn cha–con, BM25, nhiều truy vấn, xếp hạng lại, ưu tiên đối tượng, nội dung prompt), nên không quy được mức tăng cho kỹ thuật nào.
- **Why it matters:** Tên đề tài là "RAG cải tiến"; nội dung khoa học của đồ án là *các cải tiến nào giúp, giúp bao nhiêu*. Hiện bằng chứng chỉ cho thấy "tổ hợp các cải tiến tốt hơn RAG cơ bản". Hội đồng có thể hỏi: bỏ xếp hạng lại thì sao? Lợi ích có chủ yếu đến từ bộ đoạn khác không?
- **Impact:** Các tuyên bố về hiệu quả riêng của từng kỹ thuật (Bảng 1.6, §2.8 "có thể đo đóng góp của từng cải tiến") chưa được chứng minh. Mục tiêu §1.1.3 chỉ đạt một phần.
- **Recommended correction:**
  1. Chạy một lượt ablation tối thiểu. Kiến trúc đã có sẵn cờ (Bảng 2.10) và công cụ đo đã ghi đè được cấu hình theo phiên (§3.5.2), nên chi phí thấp. Gợi ý: (a) vector / BM25 / lai trên cùng bộ đoạn `legal`; (b) lai ± xếp hạng lại; (c) `fixed` so với `legal` với cùng chế độ truy xuất; (d) ± nhiều truy vấn. Báo cáo hit@1, hit@4, MRR, Coverage@4 và thời gian.
  2. Tạo một tập nhỏ có kiểm soát (ví dụ 20–30 cặp) bằng cách bỏ dấu hoặc viết tắt chính các câu trong tập kiểm tra, rồi đo truy xuất khi bật và tắt `NORMALIZATION_ENABLED`. Không cần kho mới.
  3. Nếu không kịp, sửa §1.1.3, Bảng 1.6 và §2.8 thành "thiết kế cho phép đo…" và chuyển các cách kiểm chứng chưa làm sang "hướng phát triển". Hiện văn bản đã làm một phần việc này.
- **Verification method:** Bảng ablation mới có ít nhất 4 dòng; mỗi dòng Bảng 1.6 có kết quả hoặc được đánh dấu rõ là chưa làm.
- **Confidence:** Cao (tác giả tự xác nhận)
- **Related findings:** F‑002, F‑005, F‑009

---

### [F-002] Bộ dữ liệu đánh giá ít đại diện: 1 tài liệu, câu hỏi do LLM sinh từ chính tài liệu

- **Severity:** MAJOR
- **Category:** Độ hợp lệ của thực nghiệm (ngoại hiệu lực)
- **Location:** §3.2.1 đoạn 2, §3.5.1, §3.6 (hạn chế thứ 5); so với §1.1.4 (Bảng 1.4) và §1.1.6 đoạn cuối
- **Evidence:**
  - §3.2.1: "Kho thực nghiệm… gồm 1 tài liệu là Sổ tay sinh viên khóa D26".
  - §3.5.1: "Câu hỏi do LLM sinh từ nội dung Sổ tay; nhóm kiểm tra bằng chứng của từng câu"; "Các bộ câu hỏi trước đây được xây trên kho cũ nên không dùng".
  - §3.6: "Câu hỏi do LLM sinh… có thể dùng lại từ ngữ của văn bản gốc nhiều hơn câu hỏi thực tế… các chỉ số truy xuất… có thể cao hơn khi áp dụng thực tế."
  - §1.1.6 hứa câu hỏi "theo các dạng sinh viên thường hỏi".
- **Problem:** (a) Câu hỏi sinh từ văn bản có độ trùng từ vựng cao với văn bản, nên thiên vị có hệ thống cho BM25 và tìm kiếm lai, tức đúng nhánh của cấu hình cải tiến. (b) Không nêu LLM nào sinh câu hỏi và dùng prompt gì. (c) Không có câu viết tắt, không dấu hay câu nối tiếp nào trong bộ đo (Bảng 3.4 không có các dạng này), trong khi đó là đặc trưng cốt lõi của bài toán (§1.1.1). (d) Với 1 tài liệu, các cơ chế phiên bản, hết hạn và đối tượng áp dụng không có tác dụng trong lượt đo. Ảnh Hình 3.5 cũng ghi "Kho chưa khai báo đối tượng thì không đổi kết quả".
- **Why it matters:** Mức cải thiện +27,4 điểm hit@1 có thể bị phóng đại so với câu hỏi thật. Tác giả đã thừa nhận, nhưng chưa định lượng.
- **Impact:** Giới hạn khả năng khái quát của mọi kết quả ở §3.5.3–3.5.4.
- **Recommended correction:** (1) Ghi rõ LLM sinh câu hỏi, prompt và quy trình lọc. (2) Bổ sung một tập nhỏ câu hỏi do người viết, ví dụ dùng lại các câu T1–T7 của bộ khảo sát 48 câu nằm trong phạm vi Sổ tay D26, hoặc câu hỏi viết lại theo văn phong sinh viên, rồi báo cáo riêng. (3) Báo cáo độ trùng từ vựng (ví dụ tỷ lệ token của câu hỏi có trong đoạn bằng chứng) để định lượng thiên lệch.
- **Verification method:** Có bảng kết quả trên tập câu hỏi do người viết; đối chiếu với Bảng 3.5.
- **Confidence:** Cao
- **Related findings:** F‑001, F‑003

---

### [F-003] Chưa đo độ đúng của câu trả lời; chỉ số do LLM chấm chưa có đối chứng chấm tay như thiết kế đã hứa

- **Severity:** MAJOR
- **Category:** Thiết kế thực nghiệm / bằng chứng cho tuyên bố "chính xác"
- **Location:** §1.2.4 (đoạn "Ở khâu sinh câu trả lời…", "Câu trả lời cuối được đo bằng tỷ lệ đúng…"), Bảng 1.10, Bảng 2.5, §3.5.4, Bảng 3.6, §3.6, MỞ ĐẦU ("nhận câu trả lời nhanh, chính xác")
- **Evidence:**
  - §1.2.4: hai chỉ số "do LLM chấm [2] **và được kiểm chứng bằng chấm tay trên một mẫu**"; "Câu trả lời cuối được đo bằng tỷ lệ đúng trên nhóm câu có đáp án".
  - Bảng 2.5: "LLM chấm…, kiểm chứng bằng chấm tay trên một mẫu".
  - §3.5.4: "Hai chỉ số Ragas… **chưa được kiểm chứng bằng chấm tay**; tỷ lệ trả lời đúng so với đáp án chuẩn cũng chưa được chấm tay"; "việc đoạn được trích có thực sự hỗ trợ nội dung câu trả lời chưa được chấm tay".
  - Bảng 3.6 báo "Tỷ lệ trả lời câu có đáp án 99,1%". Đây là tỷ lệ *có trả lời*, không phải tỷ lệ *trả lời đúng*.
- **Problem:** Faithfulness đo mức *bám ngữ cảnh*, không đo *đúng sự thật*. Answer relevancy theo định nghĩa của chính báo cáo "không xét đúng sai" (§1.2.4). "Câu trả lời có trích dẫn hợp lệ 100%" chỉ kiểm tra số [n] trỏ tới đoạn thật. Như vậy, **không có chỉ số nào đo câu trả lời có đúng hay không**, dù bộ dữ liệu đã có "đáp án chuẩn" (§1.1.6).
- **Why it matters:** Mục tiêu "câu trả lời… chính xác" (MỞ ĐẦU, §1.1.3) và lập luận hậu quả của sai số học phí (§1.2.1 b, §2.3.2) chưa có bằng chứng trực tiếp.
- **Impact:** Tuyên bố về chất lượng câu trả lời chỉ được ủng hộ một phần.
- **Recommended correction:** Chấm tay độ đúng trên một mẫu, ví dụ 40–50 câu của tập kiểm tra, thang đúng/đúng một phần/sai, hai người chấm độc lập, báo cáo Cohen's κ. Đồng thời so độ đúng chấm tay với Faithfulness của Ragas trên cùng mẫu để kiểm chứng bộ chấm như đã hứa. Có thể bổ sung chỉ số Ragas `answer_correctness` hoặc `factual_correctness` vì đã có đáp án chuẩn.
- **Verification method:** Bảng 3.6 có dòng "Tỷ lệ đúng (chấm tay, n=…)" và hệ số đồng thuận.
- **Confidence:** Cao
- **Related findings:** F‑002

---

### [F-004] Tuyên bố "7/10 câu nằm ngoài kho" mâu thuẫn với nội dung Sổ tay D26; nhiều khả năng có từ chối nhầm bị phân loại sai

- **Severity:** MAJOR
- **Category:** Mâu thuẫn bằng chứng / diễn giải kết quả
- **Location:** §3.5.6, Bảng 3.8 và đoạn ngay sau; §3.6 đoạn 2 và Kết luận mục 2 ("Với câu nằm ngoài kho dữ liệu, hệ thống từ chối kèm phòng ban phụ trách…")
- **Evidence:**
  - §3.5.6: "Kho thực nghiệm chỉ có Sổ tay sinh viên D26, nên 7/10 câu nằm ngoài kho và được hệ thống từ chối…"
  - Bảng 3.8: "KHMT học môn gì? | Từ chối" và "Học phí học lại? | Từ chối".
  - Bản chuyển đổi Sổ tay sinh viên khóa 2026 trong repo (`backend/storage/converted/74650b25….md`):
    - Mục lục có "Kế hoạch và tiến trình học tập chuẩn Ngành Khoa học Máy tính (định hướng khoa học dữ liệu) …… 74", và có phần nội dung "KẾ HOẠCH VÀ TIẾN TRÌNH HỌC TẬP CHUẨN NGÀNH KHOA HỌC MÁY TÍNH" (dòng 2609). Đây chính là danh sách môn học của ngành KHMT.
    - "Điều 4. Nội dung các khoản thu và mức thu: 1. Học phí, học lại, học cải thiện: … b) Mức thu học lại, học cải thiện của người học được xác định theo mức thu học phí học lần 1 của khóa tuyển sinh mới nhất theo tỷ lệ được Học viện quy định hàng năm."
  - Câu "Quy chế tín chỉ về thi lại?" cũng có nội dung liên quan một phần trong quy chế (điểm I, thi lại khi sự cố), nên việc xếp vào "ngoài kho" cần lập luận.
- **Problem:** Ít nhất 2/7 câu bị từ chối có căn cứ trong kho. Đây là **từ chối nhầm** hoặc **lỗi truy xuất** (truy vấn viết tắt "KHMT"; cụm "học phí học lại"), chứ không phải hành vi đúng QT2. Thú vị là "KHMT" chính là loại viết tắt mà đề tài tuyên bố xử lý (§1.1.1, §3.2.3).
- **Why it matters:** (a) Diễn giải "hệ thống từ chối thay vì trả lời không có căn cứ" ở §3.5.6, §3.6 và Kết luận bị phóng đại. (b) Tỷ lệ từ chối nhầm 2,7% trên tập kiểm tra (§3.2.5) có thể không đại diện cho câu hỏi ngắn, viết tắt kiểu sinh viên. (c) Hội đồng có thể tự hỏi lại hệ thống ngay trong buổi bảo vệ.
- **Impact:** Một tuyên bố thực nghiệm bị bác bỏ; làm yếu luận điểm về độ tin cậy của cơ chế từ chối.
- **Recommended correction:** Rà lại từng câu trong 7 câu "Từ chối" đối với nội dung Sổ tay. Sửa cột "Hệ thống" thành "Từ chối đúng" hoặc "Từ chối nhầm", sửa lời văn §3.5.6, §3.6 và Kết luận. Đưa các câu từ chối nhầm vào §3.5.7 như những trường hợp lỗi có phân tích nguyên nhân: điểm xếp hạng lại dưới 0,885? từ viết tắt? truy vấn quá ngắn?
- **Verification method:** Với mỗi câu trong 7 câu, tìm trong chỉ mục `legal` đoạn chứa thông tin và ghi điểm xếp hạng lại hoặc BM25 so với ngưỡng.
- **Confidence:** Trung bình–cao. Kiểm chứng trên bản chuyển đổi của cùng tài liệu nguồn; bản thật sự được lập chỉ mục là một bản LlamaParse khác nhưng cùng tệp PDF gốc.
- **Related findings:** F‑007, F‑011

---

### [F-005] Chỉ số truy xuất theo đoạn được so giữa hai cách chia có độ hạt khác nhau, trái với lập luận của chính báo cáo

- **Severity:** MODERATE
- **Category:** Phương pháp đo / khả năng so sánh
- **Location:** §1.2.4 đoạn 4, §2.6.1 (quy tắc "đoạn liên quan"), §3.2.2, §3.5.2, Bảng 3.5
- **Evidence:**
  - §1.2.4: "Khi so hai cách chia đoạn… Recall@k tính theo đoạn **không so sánh được** giữa hai bộ đoạn."
  - Bảng 3.5 vẫn so hit@1, hit@4, MRR, các chỉ số đều tính theo đoạn, giữa bộ `fixed` (327 đoạn) và `legal` (1 017 đoạn).
  - §2.6.1: đoạn liên quan là đoạn "chứa trọn phần văn bản đã gán nhãn; nếu… bị cắt qua nhiều đoạn thì tính đoạn phủ phần lớn nhất".
  - §3.2.2: cấu hình cải tiến dùng đoạn con ≤1 024 ký tự để tìm và đoạn cha ≤2 048 ký tự đưa vào LLM. **Kích thước và độ chồng lấn của bộ `fixed` không được nêu.**
- **Problem:** Xác suất một đoạn "chứa trọn" nhãn phụ thuộc trực tiếp vào độ dài đoạn. Không rõ hit@k của cấu hình đầy đủ được tính trên đoạn con hay đoạn cha. Nếu tính trên đoạn cha (≤2 048) trong khi bộ `fixed` có đoạn ngắn hơn, phép so có lợi cho cấu hình cải tiến. Nếu ngược lại thì có lợi cho RAG cơ bản. Lượng ngữ cảnh đưa vào LLM ở hai cấu hình cũng có thể khác nhau, ảnh hưởng tới Faithfulness và Context recall.
- **Why it matters:** Mức tăng ở Bảng 3.5 có thể có một phần là hiệu ứng độ hạt, không phải chất lượng truy xuất.
- **Impact:** Giảm độ chắc chắn của kết quả chính, dù Context precision/recall do LLM chấm cũng cho cùng chiều, phần nào giảm nhẹ lo ngại này.
- **Recommended correction:** (1) Nêu kích thước và độ chồng lấn của bộ `fixed`, độ dài trung bình đoạn của mỗi bộ, và đơn vị đoạn dùng để tính hit/MRR. (2) Báo cáo tổng số ký tự ngữ cảnh đưa vào LLM ở mỗi cấu hình. (3) Hoặc thêm một chỉ số theo ký tự, ví dụ tỷ lệ ký tự nhãn nằm trong top‑k, để độc lập với độ hạt.
- **Verification method:** Bảng thống kê độ dài đoạn và kết quả theo chỉ số độc lập độ hạt.
- **Confidence:** Trung bình (thiếu thông tin để khẳng định chiều thiên lệch)
- **Related findings:** F‑001, F‑012

---

### [F-006] Hệ thống được mô tả ở Chương 1–2 khác với hệ thống thực sự được đo ở Chương 3

- **Severity:** MODERATE
- **Category:** Nhất quán giữa các chương / mô tả kỹ thuật
- **Location:** §1.2.2 b, §1.3.4, Bảng 1.11, Bảng 2.2 (CN12) so với §3.2.4; §1.2.2 d–e so với §3.2.4, §3.5.2; §2.7 cuối so với §3.5.2; §1.1.1, §1.2.3 a so với §3.2.3
- **Evidence:**
  - **Tách từ BM25.** §1.2.2 b viết "trong hệ thống, BM25 chạy trên văn bản đã được tách từ tiếng Việt"; §1.3.4 viết "văn bản phải được tách từ tiếng Việt trước… Thư viện tách từ tiếng Việt cụ thể được trình bày ở Chương 3". §3.2.4 lại viết "lượt đo ở mục 3.5 **tách từ theo khoảng trắng**", và Chương 3 không nêu tên thư viện tách từ nào.
  - **Tham số truy xuất.** §1.2.2 d–e viết "k và số đoạn lấy từ mỗi nhánh… N và k được chọn trên tập điều chỉnh". §3.2.4 và §3.5.2 viết "giá trị mặc định, chưa được dò".
  - **Máy chủ thực nghiệm.** §2.7 viết "dự kiến chạy thực nghiệm trên một máy chủ riêng dùng bản sao CSDL"; §3.5.2 viết "không dùng máy chủ riêng".
  - **Viết tắt.** Các ví dụ minh họa chính "dkhp toi da bao nhieu **tc** 1 ky", "**hp** nganh attt…" (§1.1.1, Bảng 1.2) và "tc (tín chỉ), hp (học phí)" (§1.2.3 a) đều dùng đúng các từ mà §3.2.3 nói **không** đưa vào từ điển.
  - **Không dấu.** §1.2.3 a mô tả bỏ dấu "cho cả câu hỏi và văn bản khi so khớp từ khóa", nhưng §3.2.3 chỉ nói "được so khớp phạm vi trên dạng đã bỏ dấu". Không rõ BM25 có so khớp ở dạng không dấu hay không.
- **Problem:** Người đọc Chương 1–2 sẽ tin rằng hệ thống được đo có tách từ tiếng Việt, tham số đã dò, xử lý được các câu ví dụ, nhưng thực tế không như vậy. Các sai khác chỉ được nêu rải rác bằng một mệnh đề ở Chương 3.
- **Why it matters:** Lập luận lý thuyết dài ở §1.2.2 b về sự cần thiết của tách từ trở thành chưa được kiểm chứng, và có thể khiến hội đồng hỏi vì sao kết quả vẫn tốt khi không tách từ.
- **Impact:** Giảm tính nhất quán và khả năng tái lập.
- **Recommended correction:** Thêm một bảng ngắn ở §3.5.2: *"Cấu hình được đo so với thiết kế"* liệt kê các điểm khác (tách từ, tham số, máy chủ, từ điển viết tắt, phạm vi chuẩn hóa không dấu). Sửa câu ở §1.3.4 hứa nêu thư viện. Ở §1.2.2 b, viết lại "trong hệ thống" thành "hệ thống hỗ trợ… (lượt đo dùng tách theo khoảng trắng, mục 3.2.4)". Chọn ví dụ minh họa không mâu thuẫn với cài đặt, hoặc giải thích vì sao "hp", "tc" đa nghĩa.
- **Verification method:** Đọc chéo: mọi mệnh đề "trong hệ thống…" ở Chương 1–2 đều khớp với §3.2 hoặc có chú thích ngoại lệ.
- **Confidence:** Cao
- **Related findings:** F‑013, F‑001

---

### [F-007] Các bất thường về độ trễ chưa được giải thích, đặc biệt là độ trễ khi trúng bộ nhớ đệm

- **Severity:** MODERATE
- **Category:** Phân tích kết quả / nhất quán thiết kế và đo
- **Location:** §3.4 (đoạn sau Bảng 3.3), §3.5.5, Bảng 3.7, Bảng 3.8; so với Bảng 1.9, §1.2.3 c, Bảng 2.4
- **Evidence:**
  - Thiết kế: bộ nhớ đệm khớp chính xác là "một phép tra theo giá trị băm" (Bảng 1.9); mục tiêu p95 ≤ 1 s (Bảng 2.4).
  - Đo: "câu trả lời từ bộ nhớ đệm hiển thị sau **2,8 s**, so với **13,9 s** ở lần hỏi đầu" (§3.4, §3.5.5). Con số này là một lần đo duy nhất.
  - Bảng 3.8: các câu bị từ chối có TTFT 2,61–3,60 s. Câu chào "Xin chào, bạn là ai?" mất 3,60 s.
  - Bảng 3.7: tổng p50 các giai đoạn truy xuất, xếp hạng lại và TTFT của LLM ≈ 0,65 + 0,78 + 0,73 ≈ 2,15 s.
- **Problem:** (a) Nếu tra bộ nhớ đệm là phép tra băm, 2,8 s nghĩa là các bước trước bước (4) như chuẩn hóa, viết lại, kiểm tra phạm vi, hoặc tầng giao diện tốn khoảng 2,8 s. Điều này chưa được giải thích và trái với hình dung ở §1.2.3 c ("trả lời ngay"). (b) Lần hỏi đầu 13,9 s cao hơn rất nhiều so với mọi giá trị ở Bảng 3.8 (tối đa 7,99 s) mà không có lời giải thích (khởi động nguội? mô hình nhúng tải lần đầu?). (c) Câu bị từ chối ở bước (3) lẽ ra không phải chạy truy xuất, nhưng vẫn mất gần 3 s.
- **Why it matters:** Bộ nhớ đệm là một trong các cải tiến chính (Bảng 1.6). Hiện bằng chứng cho thấy nó gần như không cải thiện cảm nhận tốc độ so với một câu trả lời đầy đủ (~3 s).
- **Impact:** Phần "giảm thời gian phản hồi" (bài toán 5, §1.1.5) gần như không có bằng chứng thuận.
- **Recommended correction:** Phân rã thời gian của một lượt trúng đệm theo các bước (2)–(4) và (9). Đo trúng đệm trên nhiều câu, ví dụ hỏi lại 30–50 câu của tập kiểm tra, để có p50/p95. Giải thích hoặc loại số 13,9 s (ghi rõ nếu là lần chạy nguội). Phân rã thời gian của các câu bị từ chối.
- **Verification method:** Bảng phân rã thời gian của nhánh trúng đệm và nhánh từ chối với n ≥ 30.
- **Confidence:** Cao (dựa trên số liệu trong báo cáo)
- **Related findings:** F‑004

---

### [F-008] Lỗi xóa cứng tài liệu vi phạm thiết kế và QT3, nhưng mức rủi ro chưa được đánh giá đúng

- **Severity:** MODERATE
- **Category:** Cài đặt / tính đúng đắn nghiệp vụ
- **Location:** §2.2.3 cuối, §2.6.1, Bảng 3.3 ca 7, §3.4 đoạn sau bảng, §3.6
- **Evidence:**
  - Thiết kế §2.2.3: "Xóa tài liệu là xóa mềm… các đoạn của nó vẫn được giữ để sinh viên mở lại hội thoại cũ vẫn xem được nguồn trích dẫn."
  - §3.4: "thao tác xóa đang xóa hẳn tài liệu, các đoạn và tệp nguồn khỏi CSDL… **khi xóa bản mới nhất, bản trước tự hiệu lực lại**. Phần còn lại của ca đạt."
- **Problem:** Lỗi này có hai hệ quả mà báo cáo chưa nêu: (1) trích dẫn trong các hội thoại cũ trỏ tới đoạn đã bị xóa, trái với QT1 ở chiều lịch sử và với lý do thiết kế xóa mềm; (2) một văn bản đã bị thay thế **tự hiệu lực lại** mà quản trị viên không chủ động kích hoạt, trái trực tiếp với QT3. Câu "Phần còn lại của ca đạt" làm nhẹ vấn đề.
- **Why it matters:** QT3 là quy tắc nghiệp vụ trọng tâm của đề tài (Bảng 2.5: "0 trường hợp").
- **Impact:** Mục tiêu "Không dùng văn bản hết hạn, bị thay thế: 0 trường hợp" (Bảng 2.5) có thể bị vi phạm trong vận hành.
- **Recommended correction:** Sửa mã để dùng `status = deleted` như thiết kế, hoặc nếu chưa kịp thì nêu rõ hai hệ quả trên ở §3.4 và §3.6, đồng thời xác định khi xóa bản mới nhất thì bản cũ có nên được khôi phục hay không, và nếu có thì phải qua thao tác có chủ đích của quản trị viên.
- **Verification method:** Chạy lại ca 7 và thêm một ca kiểm tra hội thoại cũ vẫn mở được nguồn sau khi xóa.
- **Confidence:** Cao
- **Related findings:** —

---

### [F-009] Khảo sát S‑Link: cỡ mẫu nhóm con rất nhỏ, phần chấm độc lập chưa được báo cáo, và một cam kết không được thực hiện

- **Severity:** MODERATE
- **Category:** Phương pháp khảo sát / nhất quán giữa các chương
- **Location:** MỞ ĐẦU đoạn 1, §1.1.2, Bảng 1.3, Bảng 1.6 cột 1; §3.5.6 câu cuối
- **Evidence:**
  - Bảng 1.3: "5/5 câu" từ chối không dấu, nhưng "(1/3 cặp có bản có dấu cùng nội dung được trả lời)". §1.1.2 nói hai cặp còn lại "bị từ chối ở cả hai cách viết vì không có dữ liệu", còn câu "hp nganh attt bn 1 tin" thì "S‑Link hiểu được từ viết tắt nhưng vẫn từ chối vì thiếu dữ liệu".
  - MỞ ĐẦU: "chatbot từ chối cả năm câu viết không dấu hoặc viết tắt".
  - §1.1.2: phần chấm "được thiết kế để hai người chấm độc lập rồi thống nhất"; Bảng 1.3 có tên "Kết quả khảo sát **sơ bộ**".
  - §1.1.2: "hệ thống của nhóm **được hỏi đúng các câu này và chấm theo cùng tiêu chí**" ở Chương 3. Nhưng §3.5.6 viết: "Khảo sát 48 câu… **không dùng làm phép đo độ chính xác** của S‑Link", và chỉ 10 câu được đo trên cả hai hệ thống.
- **Problem:** Bằng chứng rằng *cách viết* gây từ chối chỉ là **1 cặp câu**; 4/5 câu bị từ chối vì thiếu dữ liệu hoặc không rõ nguyên nhân. MỞ ĐẦU trình bày như một hạn chế được xác lập. Việc chấm độc lập chưa được báo cáo là đã thực hiện. Cam kết dùng lại 48 câu cho hệ thống của nhóm ở Chương 3 không được thực hiện mà cũng không giải thích.
- **Why it matters:** Khảo sát là nền móng động cơ của đề tài. Hội đồng dễ đặt câu hỏi về độ vững của "5/5", "2/3", "3/4".
- **Impact:** Động cơ của cải tiến chuẩn hóa câu hỏi bị yếu; có mâu thuẫn giữa Chương 1 và Chương 3.
- **Recommended correction:** (1) Viết lại MỞ ĐẦU theo đúng bằng chứng, ví dụ "5 câu không dấu, viết tắt đều bị từ chối; ở cặp đối chứng duy nhất có dữ liệu, bản có dấu được trả lời". (2) Ghi rõ việc chấm hai người đã làm hay chưa; nếu đã làm thì báo cáo mức đồng thuận. (3) Hoặc chạy 48 câu trên hệ thống như đã cam kết (bộ phiếu khảo sát đã sẵn), hoặc sửa câu ở §1.1.2.
- **Verification method:** Đọc chéo MỞ ĐẦU, §1.1.2 và §3.5.6 không còn mâu thuẫn.
- **Confidence:** Cao
- **Related findings:** F‑001, F‑004

---

### [F-010] Thiếu tổng quan công trình liên quan và định vị đóng góp; mô hình và công cụ thực dùng không được trích dẫn

- **Severity:** MODERATE
- **Category:** Tổng quan tài liệu / tài liệu tham khảo
- **Location:** MỞ ĐẦU đoạn "Về tình hình nghiên cứu", §1.2, §1.3.3, §3.1.2, §3.5.3–3.5.4, Danh mục tài liệu tham khảo
- **Evidence:**
  - "Tình hình nghiên cứu" chỉ gồm 4 câu nhắc [6], [3], [1], [10] và S‑Link. Không có mục nào so sánh với các hệ thống hỏi đáp quy chế hoặc học vụ đã có, kể cả trong nước, hay các nghiên cứu truy hồi văn bản pháp quy tiếng Việt.
  - Các mô hình và công cụ quyết định kết quả không có trích dẫn: Qwen3‑Embedding‑0.6B, Qwen3‑Reranker‑0.6B, GPT‑4o‑mini, deepseek‑v4.1‑flash (bộ chấm), cohere/embed‑5‑fast, Docling, LlamaParse, Ollama.
  - [20] (text‑embedding‑3‑small) được trích cho một mô hình *không dùng*, chỉ để biện minh cho 1 536 chiều.
  - Danh mục có tiêu đề "Tiếng Anh:" nhưng không có tài liệu tiếng Việt; tài liệu web [16]–[23] thiếu ngày truy cập.
- **Problem:** Đề tài có tên "Nghiên cứu…" nhưng không chỉ ra khoảng trống so với các công trình tương tự. Đóng góp (tích hợp có đo đạc cho văn bản quy chế tiếng Việt) vì thế không được định vị. Các lựa chọn thay thế hiển nhiên như embedding hoặc reranker chuyên cho tiếng Việt, semantic chunking, HyDE, contextual retrieval hay semantic cache có ngưỡng không được thảo luận.
- **Why it matters:** Tiêu chí "Tổng quan tài liệu và định vị" là điểm hội đồng hay hỏi: "Đã có ai làm việc này cho trường đại học Việt Nam chưa? Nhóm khác gì?"
- **Impact:** Giảm điểm định vị; khó bảo vệ phần "nghiên cứu".
- **Recommended correction:** Thêm mục 1.2.5 "Các nghiên cứu và hệ thống liên quan" (1–2 trang): (a) chatbot hỏi đáp học vụ/RAG cho trường đại học; (b) truy hồi văn bản pháp quy tiếng Việt; (c) mô hình nhúng và reranker đa ngôn ngữ cho tiếng Việt; kết thúc bằng một đoạn nêu khoảng trống. Bổ sung trích dẫn cho mọi mô hình và công cụ ở §3.1.2 và §3.5.4. Thêm ngày truy cập cho tài liệu web. *Không bịa tài liệu: chỉ đưa vào những nguồn nhóm đã đọc.*
- **Verification method:** Mọi tên mô hình và công cụ ở Chương 3 đều có số trích dẫn; có mục công trình liên quan với bảng so sánh.
- **Confidence:** Cao
- **Related findings:** —

---

### [F-011] Cơ chế kiểm soát phạm vi và chèn lệnh chưa được mô tả; tỷ lệ từ chối chưa được phân tách theo loại

- **Severity:** MODERATE
- **Category:** Mô tả cài đặt / đánh giá
- **Location:** Bảng 2.2 (CN14), Bảng 2.3 (QT7), §3.2.5, Bảng 3.4, §3.5.4, §3.5.7
- **Evidence:**
  - §3.2.5 chỉ nói "Bộ kiểm soát từ chối câu ngoài phạm vi, câu chèn lệnh…", không mô tả cách nhận diện: luật, từ khóa, bộ phân loại hay LLM.
  - Bảng 3.4 có 3 loại câu không có đáp án (15 không có trong tài liệu, 12 gần nghĩa, 8 ngoài phạm vi), nhưng §3.2.5 và Bảng 3.6 chỉ báo một con số gộp "16/23".
  - Câu chào "Xin chào, bạn là ai?" bị từ chối (Bảng 3.8).
- **Problem:** Không biết hệ thống thất bại ở loại nào. Câu gần nghĩa nhưng không có đáp án là loại khó nhất và quan trọng nhất cho QT2. Khả năng chống chèn lệnh, một yêu cầu bảo mật ở §2.3.3, không có số đo nào.
- **Why it matters:** Tỷ lệ từ chối đúng 69,6% là một trong hai mục tiêu độ tin cậy chưa đạt. Muốn cải thiện phải biết lỗi nằm ở đâu.
- **Impact:** Thiếu thông tin để tái lập và để biện minh cho hướng cải tiến.
- **Recommended correction:** Mô tả cơ chế phát hiện phạm vi và chèn lệnh (luật, danh sách mẫu, ngưỡng). Báo cáo tỷ lệ từ chối đúng theo 3 loại. Thêm một bộ nhỏ câu chèn lệnh, ví dụ 10–20 biến thể, và báo cáo tỷ lệ chặn. Cân nhắc xử lý riêng câu chào hỏi.
- **Verification method:** Bảng 3.6 có thêm 3 dòng theo loại câu.
- **Confidence:** Cao
- **Related findings:** F‑004

---

### [F-012] Thiếu chi tiết để tái lập thực nghiệm

- **Severity:** MODERATE
- **Category:** Khả năng tái lập
- **Location:** §3.2.2–3.2.6, §3.5.1–3.5.5
- **Evidence (các thông tin còn thiếu):**
  - Kích thước và độ chồng lấn của bộ đoạn `fixed`.
  - LLM và prompt sinh câu hỏi đánh giá.
  - Nội dung từ điển 32 mục viết tắt.
  - Luật sinh biến thể của "nhiều truy vấn".
  - Mẫu prompt sinh câu trả lời.
  - Cấu hình Ragas: số câu hỏi sinh ngược N của Answer relevancy.
  - Bảng 3.7 đo trên bao nhiêu câu; con số "152 câu" chỉ xuất hiện ở §3.5.6.
  - Bộ dữ liệu 152 câu không có trong phụ lục.
  - Định nghĩa "điểm BM25 chuẩn hóa 0,32" (§3.2.5): chuẩn hóa theo cách nào?
- **Problem:** Người khác không dựng lại được cấu hình đo.
- **Why it matters:** Tái lập là tiêu chí cơ bản của phần thực nghiệm.
- **Impact:** Trung bình; đây là các thông tin có sẵn trong repo nên dễ bổ sung.
- **Recommended correction:** Thêm Phụ lục A (cấu hình đo đầy đủ: bảng tham số, prompt), Phụ lục B (trích 10–15 câu mẫu của bộ dữ liệu kèm nhãn) và Phụ lục C (từ điển viết tắt). Ghi đường dẫn repo hoặc mã commit đã dùng để đo.
- **Verification method:** Một người ngoài nhóm đọc phụ lục là liệt kê được mọi tham số của Bảng 3.5.
- **Confidence:** Cao
- **Related findings:** F‑005

---

### [F-013] Hình 3.5 và lược đồ CSDL mâu thuẫn với lời văn

- **Severity:** MODERATE
- **Category:** Nhất quán hình và lời văn
- **Location:** Hình 3.5 so với §3.2.2, §3.3.2, Bảng 2.10; Hình 2.5 so với §3.2.2; Hình 2.6, Hình 1.1 so với §3.2.4
- **Evidence (đã xem ảnh trực tiếp):**
  - Hình 3.5, thẻ "Cách chia đoạn – CHUNK_STRATEGY": **"Chưa có tác dụng, đang chờ bộ đoạn chia cố định"**. Trong khi đó, §3.2.2 viết "Bộ đoạn chia độ dài cố định… đã được tạo… gồm 327 đoạn" và §3.3.2 nói màn hình đã hiển thị hai cách chia (Hình 3.3b).
  - Hình 3.5 có 12 cờ, gồm `MULTI_QUERY_USE_LLM` ("Tạo nhiều truy vấn bằng LLM"), nhưng Bảng 2.10 chỉ liệt kê 11 cờ và không có cờ này.
  - Hình 2.5 (lược đồ CSDL): bảng `chunks` không có cột hay khóa ngoại nào biểu diễn quan hệ đoạn cha–đoạn con, trong khi §1.2.2 a và §3.2.2 dựa vào cơ chế "Khi một đoạn con được truy xuất, LLM nhận đoạn cha chứa nó".
  - Hình 2.6 và Hình 1.1 ghi "Bộ xếp hạng lại (cross‑encoder)", nhưng mô hình thực dùng là Qwen3‑Reranker, một reranker dựa trên LLM (§3.2.4 đã giải thích một phần).
- **Problem:** Ảnh chụp màn hình là bằng chứng cài đặt; khi ảnh nói chức năng chưa có tác dụng, hội đồng sẽ nghi ngờ lời văn.
- **Why it matters:** Ảnh hưởng trực tiếp tới độ tin cậy của phép so sánh `fixed` và `legal`.
- **Impact:** Trung bình; sửa nhanh được.
- **Recommended correction:** Chụp lại Hình 3.5 sau khi đã có bộ `fixed`. Đồng bộ Bảng 2.10 với giao diện: thêm `MULTI_QUERY_USE_LLM` hoặc gỡ cờ này. Bổ sung lên lược đồ cách lưu quan hệ cha–con (cột `parent_id`, hoặc giải thích nếu suy ra từ offset). Ghi chú "cross‑encoder hoặc reranker tương đương" trên hình.
- **Verification method:** Đối chiếu từng cờ trên ảnh với Bảng 2.10; ảnh không còn dòng "chưa có tác dụng".
- **Confidence:** Cao
- **Related findings:** F‑006

---

### [F-014] Không có kiểm định thống kê hay khoảng tin cậy dù dữ liệu ghép cặp đủ để làm

- **Severity:** MODERATE
- **Category:** Phân tích thống kê
- **Location:** §3.5.3 cuối, Bảng 3.5, Bảng 3.6
- **Evidence:** "chênh lệch giữa hai cấu hình cũng chưa được kiểm định ý nghĩa thống kê" (§3.5.3).
- **Problem:** Với 113 câu ghép cặp và hit@1 tăng từ 67 lên 98 câu, kiểm định McNemar hoặc bootstrap là việc nhỏ và gần như chắc chắn cho kết quả có ý nghĩa. Bỏ qua làm yếu một kết quả vốn mạnh. Chênh lệch Faithfulness 0,064 thì cần khoảng tin cậy hơn, vì nhỏ.
- **Why it matters:** Củng cố tuyên bố chính với chi phí rất thấp.
- **Impact:** Thấp–trung bình.
- **Recommended correction:** Thêm McNemar cho hit@1 và hit@4, và bootstrap 95% CI cho MRR, Coverage@4, Faithfulness.
- **Verification method:** Bảng 3.5 và 3.6 có cột CI hoặc p‑value.
- **Confidence:** Cao
- **Related findings:** F‑001

---

## 6. Minor Findings

1. **Còn 12 comment nội bộ trong tệp DOCX**, ví dụ "lệch thế", "m tính ngắt dòng thế nào =)))", "cho 2 dòng này sang trang đc ko", "cái này cách đầu dòng có ý đồ j ko em". Comment trên `MULTI_QUERY_ENABLED` viết "thấy 2 cái này hơi trùng, khả năng bỏ bớt 1 cái, **sửa cả code luôn**". Phải xóa hết trước khi nộp. Nếu sửa mã thật thì cấu hình đo ở §3.5.2 ("nhiều truy vấn theo luật") phải còn tái lập được.
2. **Ghi cứng số trang** trong lời văn: "trang 37 và trang 38" (§2.5.1), "trang 42" (§2.6.2), "trang 45" (§2.7). Dễ sai khi dàn trang lại; nên dùng tham chiếu chéo của Word hoặc bỏ số trang.
3. **Phương pháp tính trung vị không nhất quán:** (1.12) định nghĩa phân vị theo hạng gần nhất, nhưng §3.5.5 lại viết "Trung vị trên 10 câu lấy bằng trung bình hai giá trị ở giữa". Nên nêu rõ đây là ngoại lệ cho p50.
4. **Bảng 3.5:** Context recall 0,963 − 0,832 = 0,131, nhưng bảng ghi "+13,2" (có thể do làm tròn; nên tính từ số đã làm tròn hoặc chú thích). Đơn vị "điểm %" không hợp với MRR, vốn không phải tỷ lệ phần trăm.
5. **Bảng 3.6:** dòng "Tỷ lệ trả lời câu có đáp án 99,1% (116/117)" được đo trong lượt "không áp ngưỡng căn cứ" (§3.5.4), nên không rõ vì sao vẫn có 1 câu không được trả lời. Cần ghi chú.
6. **Chia tập 51/101** gồm 38+12+1 và 75+23+3 (câu toàn cục). Phép cộng đúng, nhưng con số 1 và 3 không được nêu ra; nên thêm một dòng giải thích.
7. **Trùng ký hiệu "CN":** vừa là "Chức năng (CN01–CN14)" (danh mục viết tắt), vừa là "ngành CN" (§3.4). Nên viết "ngành CNTT".
8. **Mục lục** bắt đầu từ "LỜI CẢM ƠN – i", không có "LỜI CAM ĐOAN"; cần kiểm tra theo mẫu của Khoa.
9. **Danh mục tài liệu tham khảo:** tiêu đề "Tiếng Anh:" nhưng không có phần tiếng Việt; tài liệu web thiếu "truy cập ngày …". Tên "S‑Link" chưa có nguồn hay URL nào.
10. **§3.5.1** viết "dạng câu chỉ áp dụng cho 117 câu có đáp án", trong khi các số đo theo dạng câu ở §3.5.3 dùng 113 câu (bỏ 4 câu toàn cục). Nên ghi rõ.
11. **Bảng 3.8** chỉ ghi tóm tắt câu hỏi ("Học phí ngành CNTT?"). Nên đưa nguyên văn câu đã hỏi vào phụ lục để đối chiếu.
12. **§1.3.3:** "Thiết kế CSDL tạm dùng vector 1536 chiều" cộng với zero‑padding. Lời giải thích đúng (cosine không đổi), nhưng nên nêu cái giá: lưu trữ và chỉ mục HNSW tốn thêm khoảng 50%.

---

## 7. Cross-Chapter Consistency Matrix

| Topic | Location A | Location B | Assessment | Evidence |
|---|---|---|---|---|
| Tách từ tiếng Việt cho BM25 | §1.2.2 b, §1.3.4, Bảng 2.2 | §3.2.4 | **Mâu thuẫn** (F‑006) | "trong hệ thống, BM25 chạy trên văn bản đã được tách từ" và "lượt đo… tách từ theo khoảng trắng" |
| Dò tham số trên tập điều chỉnh | §1.1.6, §1.2.2 d–e | §3.2.4, §3.5.2 | **Mâu thuẫn**, có thừa nhận | "được chọn trên tập điều chỉnh" và "giá trị mặc định, chưa được dò" |
| Kiểm chứng từng cải tiến | Bảng 1.6, §2.8 | §3.5.2–3.5.5 | **Chưa thực hiện** (F‑001) | 0/6 cách kiểm chứng được thực hiện như đã đặt ra |
| Chấm tay đối chứng LLM | §1.2.4, Bảng 2.5 | §3.5.4 | **Mâu thuẫn** (F‑003) | "được kiểm chứng bằng chấm tay" và "chưa được kiểm chứng bằng chấm tay" |
| Dùng lại 48 câu khảo sát cho hệ thống | §1.1.2 | §3.5.6 câu cuối | **Mâu thuẫn** (F‑009) | "hệ thống của nhóm được hỏi đúng các câu này" và "không dùng làm phép đo độ chính xác" |
| Xử lý viết tắt "hp", "tc" | §1.1.1, Bảng 1.2, §1.2.3 a | §3.2.3 | **Mâu thuẫn** (F‑006) | Ví dụ minh họa dùng đúng các từ không có trong từ điển |
| Bộ đoạn cố định đã có | §3.2.2, §3.3.2 | Hình 3.5 | **Mâu thuẫn** (F‑013) | "327 đoạn" và ảnh ghi "Chưa có tác dụng, đang chờ bộ đoạn chia cố định" |
| Danh sách cờ | Bảng 2.10 (11 cờ) | Hình 3.5 (12 cờ) | **Không khớp** (F‑013) | `MULTI_QUERY_USE_LLM` chỉ có trên ảnh |
| Đoạn cha–con | §1.2.2 a, §3.2.2 | Hình 2.5, §2.6.1 | **Thiếu trong thiết kế CSDL** | Lược đồ không có quan hệ cha–con |
| Xóa mềm | §2.2.3, §2.6.1 | §3.4 ca 7 | **Cài đặt sai thiết kế** (F‑008) | "đang xóa hẳn…; bản trước tự hiệu lực lại" |
| Máy chủ thực nghiệm riêng | §2.7 cuối | §3.5.2 | Khác, có thừa nhận | "dự kiến… máy chủ riêng" và "không dùng máy chủ riêng" |
| "7/10 câu nằm ngoài kho" | §3.5.6 | Nội dung Sổ tay D26 (repo) | **Bị bác bỏ một phần** (F‑004) | KHMT và học phí học lại đều có trong Sổ tay |
| Bộ nhớ đệm "trả lời ngay" | §1.1.3, Bảng 1.9, Bảng 2.4 | §3.4, §3.5.5 | **Không đạt, chưa giải thích** (F‑007) | Tra băm nhưng mất 2,8 s |
| Câu hỏi "theo dạng sinh viên thường hỏi" | §1.1.6 | §3.5.1 | **Khác** (F‑002) | LLM sinh từ nội dung Sổ tay |
| Mã CN/QT | Bảng 1.5 | Bảng 2.2, 2.3, 2.9 | **Nhất quán** | Truy vết đầy đủ |
| Số bảng CSDL, khóa ngoại | §2.6 (14 bảng, 15 FK) | Hình 2.5 | **Nhất quán** (đã đếm trên hình) | 14 bảng, 15 FK |
| 18 thành phần kiến trúc | §2.7 | Hình 2.6 | **Nhất quán** (đã đếm) | 3+3+6+3+2 = 17, cộng Dịch vụ LLM |
| Số liệu Bảng 3.5, 3.8 | §3.5.3, §3.5.6 | Tính lại | **Nhất quán** | hit@1 67→98/113; hit@4 95→112/113; trung vị Bảng 3.8 khớp |
| TTFT S‑Link 4,14 s | Bảng 1.6 | Bảng 3.8 | **Nhất quán** | |
| Ngưỡng căn cứ chỉ hiệu chỉnh trên tập điều chỉnh | §3.2.5 | §3.5.2 | **Nhất quán** | 38+12 điều chỉnh, 75+23 kiểm tra |

---

## 8. Claim-Evidence Matrix

| Claim | Location | Evidence | Status | Required Improvement |
|---|---|---|---|---|
| Cấu hình cải tiến truy xuất tốt hơn RAG cơ bản (hit@1 59,3% → 86,7%, MRR 0,702 → 0,923) | §3.5.3, §3.6, KL | Bảng 3.5, so sánh từng câu, chỉ số Ragas cùng chiều | **Supported** (trên bộ đo này) | Kiểm định thống kê (F‑014); làm rõ độ hạt (F‑005) |
| Không câu nào kém hơn RAG cơ bản | §3.5.3 | Số đếm 95 → 112 khớp | **Supported** | — |
| Từng kỹ thuật (lai, xếp hạng lại, chia theo Điều) đóng góp cải thiện | Bảng 1.6, §2.8 | Không có ablation | **Unsupported** | Ablation (F‑001) |
| Hệ thống hiểu câu không dấu, viết tắt | §1.1.3, §1.1.5 | Không có số đo; "hp", "tc" không được xử lý; "KHMT" bị từ chối | **Unsupported / contradicted một phần** | Tập cặp có dấu/không dấu (F‑001, F‑004, F‑006) |
| Hệ thống xử lý câu hỏi nối tiếp | §1.1.3 | Chỉ có cài đặt (§3.2.3), không có số đo | **Not verifiable** | Tập câu nối tiếp nhỏ |
| Trả lời đúng khóa, ngành | §1.1.3, QT4 | Kho 1 tài liệu; Hình 3.5 ghi "không đổi kết quả" | **Unsupported** (tác giả thừa nhận) | Kho nhiều khóa |
| Câu trả lời chính xác | MỞ ĐẦU, §1.1.3 | Chỉ có Faithfulness 0,893, relevancy 0,913 do LLM chấm | **Partially supported** | Chấm tay độ đúng (F‑003) |
| Mọi câu trả lời có nội dung đều có trích dẫn hợp lệ | §3.5.4, KL | Kiểm tra tự động [n] trỏ tới đoạn thật | **Supported** (theo định nghĩa hình thức) | Chấm tay mức hỗ trợ thật của trích dẫn |
| Với câu ngoài kho, hệ thống từ chối kèm phòng ban | §3.5.6, §3.6, KL | 7/10 bị từ chối, nhưng ≥2 câu có trong kho | **Contradicted một phần** | F‑004 |
| Trung vị TTFT 3,04 s, thấp hơn S‑Link 4,14 s | §3.5.6 | Bảng 3.8; tác giả tự giới hạn ("chủ yếu nhờ các câu bị từ chối") | **Supported nhưng diễn giải đúng mức** | Giữ nguyên lời tự giới hạn |
| Bộ nhớ đệm giúp trả lời nhanh câu hỏi lặp lại | §1.1.3, Bảng 1.6 | 1 lần đo: 2,8 s so với 13,9 s | **Partially supported, n=1** | F‑007 |
| Văn bản bị thay thế không được dùng (QT3) | Bảng 2.5 | Ca kiểm thử 8 đạt; ca 7 cho thấy bản cũ tự hiệu lực lại | **Partially supported / contradicted trong nhánh xóa** | F‑008 |
| Từ chối đúng 69,6%, từ chối nhầm 2,7% | §3.2.5 | Tập kiểm tra 98 câu, ngưỡng hiệu chỉnh riêng | **Supported** (trên tập kiểm tra) | Phân tách theo loại (F‑011) |
| pgvector phù hợp hơn CSDL vector riêng cho QT3 | §1.3.4 | Lập luận định tính, hợp lý | **Supported (lập luận)** | — |
| Zero‑padding không đổi cosine | §1.3.3, §3.5.4 | Đúng về toán học | **Supported** | — |
| 2 582 ca kiểm thử tự động đạt | §3.4 | Tác giả báo cáo | **Not verifiable từ báo cáo** | Có thể đưa lệnh chạy và tóm tắt vào phụ lục |

---

## 9. Defense Questions

1. **"Nếu chỉ giữ một cải tiến, nhóm chọn cái nào, và số liệu nào chứng minh?"**
   - *Vì sao hỏi:* F‑001; Bảng 3.5 là đóng góp gộp.
   - *Bằng chứng liên quan:* §3.5.2 đoạn 3.
   - *Trả lời vững cần:* kết quả ablation, hoặc ít nhất là so sánh vector, BM25 và lai trên bộ `legal`.

2. **"Hệ thống từ chối 'KHMT học môn gì?' và 'Học phí học lại?' trong khi Sổ tay D26 có kế hoạch học tập ngành KHMT và Điều 4 về mức thu học lại. Vì sao lại xếp đó là 'ngoài kho'?"**
   - *Vì sao hỏi:* F‑004; hội đồng có thể hỏi trực tiếp hệ thống ngay tại buổi bảo vệ.
   - *Trả lời vững cần:* đã rà lại, nêu nguyên nhân (viết tắt KHMT không có trong từ điển? điểm xếp hạng lại dưới 0,885?) và hướng sửa.

3. **"Câu hỏi do LLM sinh từ chính Sổ tay. Làm sao biết +27 điểm hit@1 không phải do câu hỏi lặp lại từ ngữ của văn bản, thứ BM25 rất giỏi bắt?"**
   - *Vì sao hỏi:* F‑002.
   - *Trả lời vững cần:* kết quả trên câu hỏi do người viết, hoặc số đo độ trùng từ vựng.

4. **"Bảng 3.5 so hit@k theo đoạn giữa đoạn cố định và đoạn cha–con, trong khi mục 1.2.4 nói Recall theo đoạn không so được giữa hai bộ đoạn. Đoạn cố định dài bao nhiêu? hit tính trên đoạn con hay đoạn cha?"**
   - *Vì sao hỏi:* F‑005.
   - *Trả lời vững cần:* số liệu độ dài đoạn và lý giải vì sao hit hoặc Coverage không thiên lệch, hoặc một chỉ số theo ký tự.

5. **"Bộ nhớ đệm là phép tra băm, vậy vì sao trúng đệm vẫn mất 2,8 s? Lần hỏi đầu 13,9 s là do đâu?"**
   - *Vì sao hỏi:* F‑007.
   - *Trả lời vững cần:* phân rã thời gian các bước (2)–(4) và (9), giải thích lần chạy nguội.

6. **"Faithfulness 0,893 cho biết câu trả lời bám ngữ cảnh. Nhóm có số liệu nào cho biết câu trả lời *đúng* không?"**
   - *Vì sao hỏi:* F‑003.
   - *Trả lời vững cần:* kết quả chấm tay trên một mẫu, kèm mức đồng thuận giữa người chấm.

7. **"Chương 1 lập luận BM25 phải chạy trên văn bản đã tách từ, nhưng lượt đo tách theo khoảng trắng. Vậy lập luận ở Chương 1 có đúng không, và vì sao không đo cả hai?"**
   - *Vì sao hỏi:* F‑006.
   - *Trả lời vững cần:* lý do thực tế (thời gian, công cụ) và cam kết hoặc kết quả đo so sánh.

8. **"Động cơ 'S‑Link từ chối câu không dấu' dựa trên bao nhiêu cặp đối chứng thực sự?"**
   - *Vì sao hỏi:* F‑009.
   - *Trả lời vững cần:* thừa nhận chỉ có 1 cặp, và trình bày lại động cơ dựa trên lập luận kỹ thuật (BM25 không khớp khi thiếu dấu) thay vì số liệu khảo sát.

9. **"Tỷ lệ từ chối đúng 69,6%: hệ thống thất bại ở loại câu nào — không có trong tài liệu, gần nghĩa hay ngoài phạm vi? Bộ kiểm soát nhận diện chèn lệnh bằng cách nào?"**
   - *Vì sao hỏi:* F‑011.
   - *Trả lời vững cần:* bảng phân tách theo loại và mô tả cơ chế phát hiện.

10. **"Xóa bản mới nhất thì bản cũ tự hiệu lực lại. Điều này có vi phạm QT3 không? Hội thoại cũ còn mở được nguồn không?"**
    - *Vì sao hỏi:* F‑008.
    - *Trả lời vững cần:* thừa nhận, đánh giá rủi ro, có bản sửa hoặc kế hoạch sửa.

11. **"Mô hình xếp hạng lại 0,6B gọi qua API 'do giới hạn phần cứng', nhưng máy có RTX 3060 và đang chạy mô hình nhúng 0,6B cục bộ. Vì sao không chạy reranker cục bộ để bỏ khoảng 0,8 s?"**
    - *Vì sao hỏi:* §3.1.2 và §3.5.5; đây là nguyên nhân chính khiến mục tiêu TTFT không đạt.
    - *Trả lời vững cần:* số đo về bộ nhớ hoặc thời gian khi chạy cục bộ, hoặc lý do khác.

12. **"Ngưỡng 0,885 được chọn trên 50 câu điều chỉnh. Kết quả có ổn định không nếu đổi cách chia tập?"**
    - *Vì sao hỏi:* §3.2.5; tập điều chỉnh rất nhỏ.
    - *Trả lời vững cần:* kiểm định chéo hoặc đường cong đánh đổi giữa từ chối đúng và từ chối nhầm theo ngưỡng.

13. **"Câu 'Xin chào, bạn là ai?' bị từ chối. Từ chối chào hỏi có hợp với mục tiêu 'công cụ sinh viên dùng được' không?"**
    - *Vì sao hỏi:* Bảng 3.8; QT7 được áp dụng quá rộng.
    - *Trả lời vững cần:* lý do thiết kế, hoặc kế hoạch thêm nhánh chào hỏi riêng.

14. **"Kho chỉ có một tài liệu. Cơ chế phiên bản, hết hạn và ưu tiên khóa/ngành, phần chiếm nhiều trang thiết kế nhất, có được kiểm chứng ngoài các ca kiểm thử 8–9 không?"**
    - *Vì sao hỏi:* F‑002; Hình 3.5 ghi "không đổi kết quả".
    - *Trả lời vững cần:* thừa nhận phạm vi của bằng chứng, hoặc một lượt đo trên kho hai phiên bản.

15. **"Bộ chấm deepseek khác họ với gpt‑4o‑mini. Nhóm đã kiểm tra thiên lệch của bộ chấm như thế nào? Câu khuyến cáo QT5 có làm giảm Faithfulness không?"**
    - *Vì sao hỏi:* §3.5.4; câu khuyến cáo không có trong ngữ cảnh nên có thể bị chấm là nhận định không có căn cứ.
    - *Trả lời vững cần:* phân tích các nhận định bị chấm "không có căn cứ" trên một mẫu.

---

## 10. Revision Roadmap

### P0 — Must fix before submission

| # | Finding IDs | Concrete task | Expected outcome | Dependencies | Verification criteria |
|---|---|---|---|---|---|
| P0‑1 | Minor 1 | Xóa toàn bộ 12 comment trong DOCX (Review → Delete All Comments). Không sửa mã liên quan tới cờ nhiều truy vấn trước khi các số đo đã chốt | Tệp sạch | — | `word/comments.xml` không còn tồn tại hoặc rỗng |
| P0‑2 | F‑004 | Rà lại 7 câu "Từ chối" ở Bảng 3.8 với Sổ tay D26; tách "từ chối đúng" và "từ chối nhầm"; sửa §3.5.6, §3.6, KL; đưa các trường hợp nhầm vào §3.5.7 | Tuyên bố khớp với dữ liệu | Truy cập chỉ mục | Mỗi câu có ghi chú có hay không có trong kho kèm vị trí |
| P0‑3 | F‑013 | Chụp lại Hình 3.5; đồng bộ Bảng 2.10 với giao diện; bổ sung quan hệ cha–con vào Hình 2.5 hoặc giải thích | Hình khớp lời văn | — | Không còn dòng "Chưa có tác dụng"; số cờ trên ảnh bằng số dòng trong bảng |
| P0‑4 | F‑006 | Thêm bảng "Cấu hình được đo so với thiết kế" ở §3.5.2; sửa §1.2.2 b, §1.3.4 (lời hứa nêu thư viện tách từ), ví dụ "hp", "tc" | Người đọc biết chính xác hệ thống nào đã được đo | — | Mọi mệnh đề "trong hệ thống…" ở Chương 1–2 khớp với §3.2 |
| P0‑5 | F‑009, F‑003 | Sửa các câu hứa nhưng không làm: MỞ ĐẦU ("từ chối cả năm câu"), §1.1.2 ("được hỏi đúng các câu này"), §1.2.4 và Bảng 2.5 ("kiểm chứng bằng chấm tay"). Hoặc thực hiện, hoặc sửa thành "dự kiến" | Hết mâu thuẫn giữa các chương | — | Ma trận nhất quán (§7) không còn dòng "Mâu thuẫn" chưa được giải thích |
| P0‑6 | F‑001 | **Khuyến nghị mạnh:** chạy ablation tối thiểu (vector/BM25/lai trên `legal`; lai ± xếp hạng lại; `fixed` so với `legal` cùng chế độ truy xuất) bằng công cụ đo có sẵn | Có bằng chứng về đóng góp riêng | Công cụ đo §3.5.2; khoảng 1 ngày chạy | Bảng ablation ≥4 dòng với hit@1, hit@4, MRR, Coverage@4, thời gian |

### P1 — Important improvements

| # | Finding IDs | Concrete task | Expected outcome | Dependencies | Verification criteria |
|---|---|---|---|---|---|
| P1‑1 | F‑003 | Chấm tay độ đúng trên 40–50 câu, 2 người chấm, báo cáo κ; so với Faithfulness | Có số đo độ đúng | Đáp án chuẩn có sẵn | Bảng 3.6 có dòng "Tỷ lệ đúng (chấm tay)" |
| P1‑2 | F‑001, F‑002 | Tạo tập cặp có dấu/không dấu và viết tắt từ tập kiểm tra (20–30 cặp) và tập câu nối tiếp nhỏ; đo ± chuẩn hóa và ± viết lại | Kiểm chứng 2 cải tiến làm động cơ | P0‑6 dùng chung công cụ | Có kết quả cho dòng 1–2 của Bảng 1.6 |
| P1‑3 | F‑007 | Phân rã thời gian của nhánh trúng đệm và nhánh từ chối; đo trúng đệm trên ≥30 câu; giải thích số 13,9 s | Phần tốc độ có bằng chứng | — | p50/p95 cho nhánh trúng đệm |
| P1‑4 | F‑005, F‑012 | Nêu kích thước, độ chồng lấn của bộ `fixed`, độ dài trung bình đoạn mỗi bộ, đơn vị tính hit; thêm phụ lục cấu hình, prompt, từ điển, câu mẫu | Tái lập được | — | Người ngoài liệt kê được mọi tham số |
| P1‑5 | F‑010 | Thêm mục "Các nghiên cứu và hệ thống liên quan" kèm bảng so sánh; trích dẫn mọi mô hình và công cụ; thêm ngày truy cập | Có định vị đóng góp | Đọc tài liệu thật | Mọi mô hình ở §3.1.2 và §3.5.4 có số trích dẫn |
| P1‑6 | F‑011 | Mô tả cơ chế kiểm soát; báo cáo từ chối đúng theo 3 loại; thêm bộ câu chèn lệnh nhỏ | Biết hệ thống yếu ở loại nào | — | Bảng 3.6 có thêm 3 dòng |
| P1‑7 | F‑008 | Sửa xóa mềm, hoặc nêu đầy đủ hệ quả với QT1 và QT3 ở §3.4, §3.6 | Rủi ro được đánh giá đúng | — | Ca 7 đạt, hoặc §3.6 nêu đủ hai hệ quả |
| P1‑8 | F‑014 | McNemar cho hit@1, hit@4; bootstrap CI cho MRR, Coverage@4, Faithfulness | Tuyên bố có cơ sở thống kê | — | Bảng có CI hoặc p‑value |
| P1‑9 | F‑002 | Ghi rõ LLM, prompt sinh câu hỏi; bổ sung 15–30 câu do người viết (có thể lấy từ bộ khảo sát 48 câu) và báo cáo riêng | Định lượng thiên lệch do câu hỏi sinh tự động | — | Có bảng so sánh câu do LLM sinh và câu do người viết |

### P2 — Polish

| # | Finding IDs | Concrete task | Expected outcome | Verification criteria |
|---|---|---|---|---|
| P2‑1 | Minor 2 | Thay số trang ghi cứng bằng tham chiếu chéo hoặc bỏ | Không sai khi dàn trang lại | Không còn "trang NN" trong lời văn |
| P2‑2 | Minor 3, 4, 5, 6, 10 | Chuẩn hóa cách tính trung vị; sửa "+13,2" và đơn vị MRR; chú thích 116/117, phép chia 51/101 và 113/117 | Số liệu tự giải thích được | Đọc lại các bảng 3.4–3.6 |
| P2‑3 | Minor 7, 8, 9, 11 | Đổi "ngành CN" thành "ngành CNTT"; kiểm tra mục lục theo mẫu Khoa; danh mục tài liệu có phần tiếng Việt hoặc bỏ tiêu đề; đưa nguyên văn 10 câu Bảng 3.8 vào phụ lục | Hình thức chuẩn | Đối chiếu mẫu trình bày của Khoa |
| P2‑4 | F‑013 | Ghi "reranker (cross‑encoder hoặc tương đương)" trên Hình 1.1 và Hình 2.6 | Hình khớp mô hình thực dùng | — |

---

## 11. Final Verdict

- **Điểm cuối cùng:** **70,5/100**
- **Mức sẵn sàng:** *Chấp nhận được, cần sửa có trọng tâm.* Có thể bảo vệ sau khi hoàn thành nhóm P0. Hoàn thành thêm P1‑1 đến P1‑3 có thể đưa điểm lên khoảng 78–82.
- **Đóng góp được chứng minh rõ nhất:** Một hệ thống RAG hoàn chỉnh cho văn bản quy chế tiếng Việt, có quản lý hiệu lực văn bản bằng giao dịch CSDL, kiểm soát trích dẫn sau khi sinh, và **cải thiện truy xuất tổng hợp lớn, nhất quán so với RAG cơ bản** (hit@1 +27,4 điểm, MRR +0,22, không câu nào kém đi) trên một bộ đo có tách tập điều chỉnh và tập kiểm tra.
- **Rủi ro lớn nhất còn lại:** Hội đồng đặt câu hỏi *"cải tiến nào thực sự có tác dụng?"* và *"vì sao hệ thống từ chối những câu có trong tài liệu?"*. Hiện báo cáo chưa có số liệu để trả lời câu thứ nhất (F‑001) và đang phân loại sai câu thứ hai (F‑004).
- **Bước tiếp theo đề xuất:** Làm P0‑1 đến P0‑5 (chủ yếu là sửa văn bản, khoảng 1–2 ngày), sau đó dùng công cụ đo sẵn có để chạy ablation P0‑6 và tập cặp không dấu P1‑2. Đây là hai bổ sung có tỷ lệ giá trị trên công sức cao nhất.
- **Độ tin cậy và giới hạn của đánh giá:** Cao với các phát hiện dựa trên văn bản (đã đọc toàn bộ nội dung, kiểm lại mọi công thức và phép tính trong Bảng 1.7, 3.5, 3.8). F‑004 dựa trên bản chuyển đổi Markdown của cùng Sổ tay trong repo, không phải đúng chỉ mục đã đo. 16/21 hình chưa được xem trực tiếp. Số trang không xác định được từ DOCX. Các số liệu thực nghiệm và kiểm thử tự động được coi là đúng như tác giả báo cáo.
