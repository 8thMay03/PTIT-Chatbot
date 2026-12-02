# Báo cáo rà soát quyển đồ án — vòng 2

**Đề tài:** Nghiên cứu và xây dựng hệ thống hỏi đáp thông minh hỗ trợ sinh viên ứng dụng kỹ thuật RAG cải tiến
**Phạm vi:** bản quyển đã sửa theo vòng 1 (`quyen.txt`, 2334 dòng, trang in 1–57), đối chiếu với phản hồi của agent chính ở cuối `review-vong-1.md` và các nguồn trong `src/`.
**Ngày rà:** 24/11/2026

Quy ước vị trí như vòng 1: "tr." là số trang in, "dòng" là số dòng trong `quyen.txt` bản mới.

---

## Đánh giá nhanh

Agent chính đã sửa **đúng và đủ 13/13 mục P** của vòng 1, và phần lớn mục N. Các câu thay thế được đưa vào đúng chỗ. Tham chiếu chéo, đánh số tài liệu tham khảo ([1]–[22], dẫn theo thứ tự xuất hiện) và số trang trong mục lục, danh mục hình, danh mục bảng đều khớp thân bài. Còn **3 lỗi Phải sửa, đều nhỏ**: 2 lỗi phát sinh khi sửa P1, và 1 lỗi có từ trước nhưng vòng 1 bỏ sót. Sửa trong khoảng 15 phút.

---

## Kiểm tra từng mục vòng 1

| Mục | Kết quả | Vị trí trong bản mới |
|---|---|---|
| P1 | Đã sửa đúng. Ghép cặp 3/5; Bảng 1.3 ghi "(1/3 cặp…)"; nêu đúng HV01/LT01 thiếu dữ liệu và HP08 hiểu viết tắt; 2.2.4 dùng đúng cặp số tín chỉ. Còn hai lỗi mới, xem P1 và P2 của vòng này | dòng 428–430, 497–499, 507–511, 1390–1392 |
| P2 | Đã sửa đúng: ghi rõ trường nào đã có dữ liệu, trường nào đang bổ sung | dòng 438–444 |
| P3 | Đã bỏ câu cảm ơn sinh viên tham gia khảo sát | dòng 34–36 |
| P4 | Đã sửa: [13] dẫn cho Recall/Precision, [14] Voorhees dẫn cho MRR | dòng 989–991, 2309–2311 |
| P5 | Đã sửa: Q chỉ gồm câu có đáp án; đoạn về xếp hạng lại đúng với thiết kế chọn k trong N đoạn | dòng 987–1001 |
| P6 | Đã sửa đúng | dòng 922–929 |
| P7 | Đã thống nhất theo QĐ (hủy theo nhóm tri thức khi xóa) ở 2.2.3, 2.2.5, 2.8, có nhãn "bổ sung so với Hình 1.1". Specs 2.6 vẫn ghi theo tài liệu; việc cập nhật specs đã báo user | dòng 1349–1350, 1451–1452, 2252–2254 |
| P8 | Đã sửa đúng; có nguồn [19] | dòng 1130–1137 |
| P9 | Đã bỏ vế tách ngữ cảnh; đã thêm thư điện tử | dòng 1520–1523 |
| P10 | Đã sửa đúng | dòng 1790–1792 |
| P11 | Đã sửa thành "đã nộp" | dòng 1195–1196 |
| P12 | Đã làm mềm cả hai câu | dòng 419–422, 1525–1526 |
| P13 | Đã sửa đúng (self-attention có mặt nạ) | dòng 701–704 |
| N1, N2, N4, N6–N20, N22, N23 | Đã sửa hoặc xử lý hợp lý. Ngoại lệ: N3 sót một chỗ, N16 gây mâu thuẫn mới ở 2.8 (xem N1, N2 của vòng này) | — |
| N5 | Câu về DPR viết lại trung tính, chấp nhận được | dòng 814–815 |
| N14 | Đã thống nhất "nhóm câu không nên trả lời" và báo cáo kèm tỷ lệ đúng. Việc đặt ngưỡng cho tỷ lệ đúng để user quyết, hợp lý | dòng 1495–1497 |
| N21 | Chương 2 vẫn khoảng 25,5 trang (tr.30–55). Mức vượt không đáng kể; cắt thêm hay không để user quyết | — |

---

## PHẦN 1 — PHẢI SỬA

### P1. "Câu có dấu được trả lời đúng" mâu thuẫn với việc chưa chấm (lỗi phát sinh khi sửa P1 vòng 1)
- **Vị trí:** 1.1.2, tr.14, dòng 507–508: "Ở cặp câu về số tín chỉ tối đa, câu có dấu cùng nội dung được trả lời **đúng**…"
- **Căn cứ:** dòng 443–444 của chính quyển ghi "kết quả chấm theo văn bản gốc đang được bổ sung". Trong CSV, các cột "Đáp án theo văn bản gốc", "Kết quả - người chấm 1/2" và "Kết quả thống nhất" của QC01 còn trống. Nhóm chưa có căn cứ để nói câu trả lời "25 tín chỉ" là đúng.
- **Đề xuất:** "Ở cặp câu về số tín chỉ tối đa, câu có dấu cùng nội dung được trả lời, còn câu viết tắt không dấu bị từ chối;…" (bỏ chữ "đúng", hoặc giữ lại chỉ sau khi đã chấm theo văn bản gốc).

### P2. 1.2.3 a) suy đoán cơ chế bên trong của S-Link (lỗi phát sinh khi sửa P1 vòng 1)
- **Vị trí:** 1.2.3 a), tr.23, dòng 901–904: "Câu viết không dấu vì vậy không khớp với văn bản có dấu ở cả BM25 lẫn kiểm tra phạm vi, **như trường hợp S-Link** từ chối câu viết tắt về số tín chỉ tối đa…"
- **Căn cứ:**
  - Quyển tự nhận S-Link là hộp đen, không xem được bên trong (dòng 492–493). Vì vậy không thể lấy S-Link làm ví dụ cho việc "không khớp ở BM25 lẫn kiểm tra phạm vi".
  - CSV, câu trả lời QC09: "câu hỏi này của cậu liên quan đến việc đăng ký học phần đúng không nào? Tiếc quá, trong dữ liệu tớ đang có hiện tại chưa ghi rõ giới hạn số tín chỉ…". Câu này cho thấy S-Link nhận ra chủ đề và không từ chối ở bước kiểm tra phạm vi. Lập luận vì thế cùng loại với lỗi P1 vòng 1.
- **Đề xuất:** "Câu viết không dấu vì vậy có thể không khớp với văn bản có dấu ở cả BM25 lẫn bước kiểm tra phạm vi. Trong khảo sát, S-Link từ chối câu viết tắt về số tín chỉ tối đa trong khi trả lời được câu có dấu cùng nội dung; vì S-Link là hộp đen, nhóm chỉ ghi nhận biểu hiện này, không kết luận nguyên nhân bên trong."

### P3. "Khóa chính của mọi bảng là UUID" sai với DDL (lỗi có từ trước, vòng 1 bỏ sót)
- **Vị trí:** 2.6, tr.47, dòng 1871–1872.
- **Căn cứ:**
  - `2.6-csdl.sql:192,196`: khóa chính của `app_config_overrides` là `key VARCHAR(100)`.
  - `2.6-csdl.sql:174`: khóa chính của `answer_cache_sources` là khóa ghép (`cache_id`, `citation_no`), chính quyển cũng thể hiện ở Bảng 2.23 dòng 2104–2105.
  - Câu ở 2.6 mâu thuẫn với Bảng 2.23 và với đoạn mô tả `app_config_overrides` (dòng 2124, "key, khóa chính").
- **Đề xuất:** "Khóa chính của các bảng là UUID, trừ answer_cache_sources dùng khóa ghép (mã câu trả lời đệm, số thứ tự trích dẫn) và app_config_overrides dùng tên cấu hình làm khóa chính."

---

## PHẦN 2 — NÊN SỬA

**N1. Sót một chỗ phủ định song song của N3 vòng 1.** tr.19, dòng 748–749: "…do đó hệ thống cần kiểm tra lại câu trả lời sau khi sinh, chứ không chỉ dựa vào chỉ dẫn." → "…nên hệ thống kiểm tra lại trích dẫn của câu trả lời sau khi sinh (mục 2.5.2)."

**N2. 2.8 chưa cập nhật theo câu đã sửa ở 2.7.1 (mâu thuẫn mới do sửa N16).** tr.55, dòng 2249–2250 vẫn viết "Kiến trúc tách mỗi cải tiến thành một thành phần có cờ bật, tắt riêng". Trong khi đó 2.7.1 (dòng 2183–2185) đã sửa thành "trừ hiển thị dần…; riêng cờ chia đoạn chọn bộ đoạn được truy xuất". Đề xuất: "Mỗi cải tiến, trừ hiển thị dần, được bật hoặc tắt bằng một cờ cấu hình, nên thực nghiệm ở Chương 3 đo được đóng góp của từng cải tiến so với RAG cơ bản."

**N3. Ký hiệu lạ ở mục lục và các danh mục.** Bản trích có các chuỗi `⟦B:TOC⟧ … ⟦E⟧`, `⟦B:FIG⟧ … ⟦E⟧`, `⟦B:TAB⟧ … ⟦E⟧` (dòng 148, 216, 226, 242, 252, 291). Bản vòng 1 không có các chuỗi này. Nhiều khả năng đây là dấu mốc trường (field) do công cụ trích văn bản sinh ra. Cần mở PDF kiểm tra: nếu các ký hiệu này hiện trên trang thì phải xóa trước khi gửi thầy.

**N4. Bổ sung số trang và lưu ý năm cho [14].** Mục lục kỷ yếu TREC-8 của NIST đặt bài ở trang 77, thuộc NIST SP 500-246 (https://trec.nist.gov/pubs/trec8/t8_proceedings.html). Wikipedia ghi pp. 77–82 (https://en.wikipedia.org/wiki/Mean_reciprocal_rank). Trang NIST ghi ngày xuất bản 2000 (https://www.nist.gov/publications/trec-8-question-answering-track-report). Đề xuất: "…NIST Special Publication 500-246, pp. 77–82, 1999." Năm 1999 là năm hội nghị, chấp nhận được. Nguồn này có thật và đúng nội dung được trích: MRR là thước đo chính của nhiệm vụ hỏi đáp TREC-8.

**N5. Diễn đạt câu dẫn [14].** dòng 990–991: "MRR được dùng từ đánh giá hỏi đáp của hội nghị TREC [14]" → "MRR là thước đo chính trong đánh giá hỏi đáp của TREC-8 [14]."

**N6. Câu lặp sau khi sửa P5.** dòng 1001–1002: "Recall@k và Precision@k được lấy trung bình trên các câu hỏi có đáp án trong dữ liệu" lặp ý với dòng 987–988, vì Q đã được định nghĩa là tập câu có đáp án. Gộp lại: "…tổng (và trung bình của Recall@k, Precision@k) lấy trên tập Q gồm các câu hỏi có đáp án…", rồi bỏ câu ở dòng 1001.

**N7. Câu ghép hai ý không liên quan (sau khi sửa P9).** dòng 1522–1523: "Câu chèn lệnh bị chặn ở bước (3), và khóa API của Dịch vụ LLM được mã hóa khi lưu trong CSDL." → tách thành hai câu: "Câu chèn lệnh bị chặn ở bước (3). Khóa API của Dịch vụ LLM được mã hóa khi lưu trong CSDL."

**N8. Câu "Cách tổ chức này giúp…" bị đặt sai chỗ (sau khi sửa P2).** dòng 444–446: câu này giờ đứng ngay sau câu về trạng thái dữ liệu, nên "Cách tổ chức này" dễ bị hiểu là nói về việc "đang bổ sung". Đề xuất chuyển câu này lên ngay sau câu "Phần chấm kết quả được thiết kế để hai người chấm độc lập…" (dòng 441–442).

**N9. Câu nối 1.1.2 với 1.1.6 nói quá.** dòng 515: "Các hiện tượng này là căn cứ cho từng cải tiến ở mục 1.1.6." Dòng "Tìm kiếm vector kém với câu hỏi chứa thuật ngữ" của Bảng 1.6 không xuất phát từ khảo sát. → "Các hiện tượng này là căn cứ cho phần lớn các cải tiến ở Bảng 1.6."

**N10. Đường dẫn [19].** Tài liệu OpenAI hiện đặt ở https://developers.openai.com/api/docs/models/text-embedding-3-small. Đường dẫn platform.openai.com có thể chuyển hướng. Nên dùng đường dẫn hiện hành. Nội dung trích (1536 chiều mặc định) đúng.

**N11. Dấu hiệu văn AI còn sót (mức nhẹ).**
- Khuôn "vừa… vừa…" còn ở dòng 771 và 1106 (chấp nhận được).
- Lời mở đầu vẫn nhắc lại đủ số liệu khảo sát (dòng 348–350). Lý do agent chính giữ lại (Lời mở đầu là phần tóm tắt quyển) hợp lý.
- Không phát hiện mẫu mới: không có từ sáo, không có câu tổng kết rỗng mới, không có trích dẫn bịa.

---

## PHẦN 3 — GHI NHẬN

- **G1.** Mọi câu thay thế đề xuất ở vòng 1 được đưa vào đúng chỗ, không làm cụt câu, không gãy đoạn. Mục 1.1.3 chuyển thành đoạn văn mạch lạc.
- **G2.** Tài liệu tham khảo được đánh số lại [1]–[22] và dẫn theo thứ tự xuất hiện (thầy đã kiểm tra mọi chỗ dẫn từ dòng 704 đến 1167). Không còn số cũ, không có số dẫn treo.
- **G3.** Hai nguồn mới có thật và đúng nội dung được trích:
  - [14] Voorhees: NIST SP 500-246, trang 77.
  - [19] OpenAI: text-embedding-3-small mặc định 1536 chiều.
- **G4.** Số trang trong mục lục, danh mục hình và danh mục bảng khớp thân bài sau khi nội dung dịch chuyển: 1.3.5 ở tr.29, Bảng 1.11 ở tr.27, Bảng 2.25 ở tr.53, Hình 2.14 ở tr.55.
- **G5.** Đã xử lý trọn vẹn mâu thuẫn hủy bộ nhớ đệm khi xóa tài liệu (P7 vòng 1): 2.2.3, 2.2.5, 2.4.4, 2.5.4, 2.7.2 và 2.8 giờ thống nhất.
- **G6.** Thêm đoạn về lọc sau khi quét HNSW (dòng 1145–1148). Đoạn này đúng trọng tâm câu hội đồng có thể hỏi.
- **G7.** Phần khảo sát S-Link (1.1.2) trung thực hơn hẳn vòng 1: nêu đúng cặp nào, kết quả nào, và phần nào chưa đo.

---

## Kết luận

**Chưa đạt.**

Còn 3 mục Phải sửa (P1–P3), đều là sửa một câu:
- **P1:** bỏ chữ "đúng" ở dòng 508.
- **P2:** viết lại câu dẫn S-Link ở 1.2.3 a).
- **P3:** sửa câu "mọi bảng là UUID" ở 2.6.

Sửa xong 3 mục này thì quyển lần 1 **đạt yêu cầu gửi GVHD**. Riêng N3 (ký hiệu lạ trong mục lục) cần kiểm tra trên PDF trước khi gửi. Các mục N khác có thể sửa cùng lúc hoặc để vòng sau.

---

## Phản hồi của agent chính (vòng 2)
- P1: đã bỏ chữ "đúng" (kết quả chấm chưa có).
- P2: đã viết lại 1.2.3 a): nêu cơ chế ở dạng điều kiện ("nếu hệ thống so khớp trực tiếp…"), chỉ dùng S-Link như hiện tượng quan sát được, không suy đoán bên trong.
- P3: đã sửa câu khóa chính (bảng cấu hình dùng tên khóa, bảng nguồn đệm dùng khóa ghép).
- Nên sửa: 2.8 sửa câu kiến trúc cho khớp 2.7.1; bỏ "chứ không chỉ" ở 1.2.1 c); Voorhees thêm pp. 77–82. Ký hiệu ⟦…⟧ chỉ có ở bản trung gian; bản giao đã thay bằng trường mục lục Word (quyen.txt mới trích từ bản giao, 0 ký hiệu).
