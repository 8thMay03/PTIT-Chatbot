# Báo cáo rà soát quyển đồ án, lần 2, vòng 2

**Phạm vi:** Chương 3 và Phần kết luận trong `quyen.txt` mới (2913 dòng, trang in 1–74). Thầy đối chiếu với các mục của vòng 1 (`review-lan2-vong-1.md`) và phản hồi của agent chính ở cuối file đó. Các mục M không nhắc lại.
**Quy ước vị trí:** `q:<dòng>` là dòng trong `quyen.txt`, "tr." là số trang in.
**Ngày rà:** 27/11/2026

## Đánh giá nhanh

P1–P3 đã được sửa đúng. Phần lớn các mục N đã sửa đúng đề xuất. Lượt sửa này phát sinh **1 lỗi Phải sửa**: một mã trường nguồn chưa được thay, nằm ngay trong một dòng CHỜ. Thầy không thấy câu nào vượt khỏi kế hoạch, và không có số liệu mới.

Thầy kiểm tra tự động cả 162 dòng của mục lục, danh mục hình và danh mục bảng: số trang đều khớp thân bài. Chương 3 nay ở tr. 57–70, Phần kết luận ở tr. 71–72, Tài liệu tham khảo ở tr. 73–74.

---

## PHẦN 1. PHẢI SỬA

### P1 (mới). Mã trường `{B:bodulieu}` chưa được thay
- **Vị trí:** 3.5.4, tr. 68, q:2699: "[CHỜ: bộ câu hỏi dùng trong lượt đo ({B:bodulieu}); …]".
- **Căn cứ:** đây là mã tham chiếu nội bộ của bộ sinh tài liệu, chưa được thay bằng số bảng. Nó in nguyên dạng ra bản PDF. Cả Chương 3 và Phần kết luận chỉ có duy nhất chỗ này chứa dấu `{`.
- **Đề xuất:** thay bằng "(Bảng 3.4)". Sau đó dò lại toàn bộ tệp `.docx` xem còn mã `{B:` hoặc `{H:` nào khác không.

---

## PHẦN 2. NÊN SỬA

**N1. Dòng CHỜ của N4 vòng 1 còn thiếu ý chính.**
- **Vị trí:** 3.2.5, tr. 59, q:2459: "[CHỜ: giá trị hai ngưỡng (căn cứ, chọn nhóm) và bộ câu hỏi dùng để hiệu chỉnh]".
- **Căn cứ:** vòng 1 (N4) đề xuất thêm vế "xác nhận bộ này không trùng bộ dùng ở 3.5.4". Vế này đã bị bỏ, trong khi đó chính là câu hội đồng sẽ hỏi: ngưỡng có được chỉnh trên bộ câu dùng để báo cáo không?
- **Đề xuất:** "[CHỜ: giá trị hai ngưỡng (căn cứ, chọn nhóm), bộ câu hỏi dùng để hiệu chỉnh và xác nhận bộ này không trùng bộ dùng ở mục 3.5.4]".

**N2. Công thức (3.1): đặt tên chưa nhất quán và có một câu lặp ý.**
- **Vị trí:** 3.2.4, tr. 59, q:2435–2443.
- **Nhận xét:**
  - Về nội dung, công thức đúng với KH:31: trọng số/(60 + thứ hạng), và w_BM25 = 1 − w_vector. Đánh số (3.1) đúng thứ tự và được dẫn trong văn bản.
  - Vế trái viết "score(d)" bằng tiếng Anh, trong khi (1.4) viết "RRF(d)" và R được định nghĩa ở 1.2.2 d) là tập các danh sách xếp hạng.
  - Câu ở q:2443 "Trọng số nhánh vector đặt được, mặc định 0,65; nhánh BM25 nhận phần còn lại" lặp lại vế w_BM25 = 1 − w_vector của công thức.
  - Bản trích văn bản hiện "wr", "w BM 25". Có thể đây chỉ là lỗi khi trích Office Math ra văn bản, nên nhóm cần nhìn lại bản PDF để chắc chỉ số dưới hiển thị đúng.
- **Đề xuất:**
  - Đổi vế trái thành "RRF_w(d)".
  - Viết câu dẫn: "…theo công thức (3.1), trong đó R gồm hai danh sách của nhánh vector và nhánh BM25, wᵣ là trọng số của nhánh r."
  - Rút câu q:2443 còn: "Trọng số w_vector đặt được, mặc định 0,65."

**N3. Kết luận mục 3 lặp cụm "viết lại câu hỏi nối tiếp bằng LLM" hai lần trong một câu.**
- **Vị trí:** tr. 72, q:2827–2829.
- **Dấu hiệu:** lặp từ, câu dài.
- **Đề xuất:** "Ngoài ra, có thể phát triển tiếp phương án viết lại câu hỏi nối tiếp bằng LLM nêu ở mục 1.2.3 b), thay cho cách viết lại theo luật, cùng các nội dung Chương 1 đã xếp ngoài phạm vi (mục 1.1.4): tích hợp trực tiếp vào ứng dụng S-Link, tự động thu thập thông báo mới từ website của Học viện và tra cứu dữ liệu cá nhân của sinh viên khi được kết nối với hệ thống quản lý đào tạo."

**N4. Câu "Về kỹ thuật" trong Kết luận mục 2 và mục 3 liệt kê tám ý trong một câu.**
- **Vị trí:** mục 2 tr. 71, q:2806–2810; mục 3 tr. 71–72, q:2817–2826.
- **Dấu hiệu:**
  - Hai câu dài, mỗi câu nối 7–8 vế bằng dấu phẩy.
  - Mục 3 vẫn đối ứng một-một với mục 2, chỉ đổi "chưa X" thành "cần X". Nhẹ hơn vòng 1 nhưng vẫn còn.
- **Đề xuất:**
  - Mục 2 tách thành hai câu: "Về truy xuất, BM25 chưa tách từ tiếng Việt và xếp hạng lại mặc định chưa dùng cross-encoder. Về vận hành, hệ thống trả các đoạn liên quan khi Dịch vụ LLM lỗi, chưa phân biệt bản scan, tài liệu dài dễ chạm hạn mức của dịch vụ nhúng, một số trạng thái chỉ đúng khi chạy một tiến trình, và việc hủy bộ nhớ đệm, kích hoạt phiên bản chưa đúng thiết kế."
  - Mục 3 gom lại: "Về kỹ thuật, cần hoàn thiện khâu truy xuất (tách từ tiếng Việt, cross-encoder) và các điểm vận hành đã nêu ở mục 3.6."

**N5. Chữ "hai câu" trong định nghĩa Answer correctness chưa rõ nghĩa.**
- **Vị trí:** 3.5.4, tr. 69, q:2722: "độ tương đồng ngữ nghĩa giữa hai câu".
- **Đề xuất:** "…độ tương đồng ngữ nghĩa giữa câu trả lời và đáp án chuẩn…".

**N6. Nhắc lại A3 (đã chủ ý giữ ở bản nháp).** Câu "Những phần chưa có số liệu được ghi rõ là đang chờ" (q:2343) phải xóa khi lấp xong các dòng CHỜ.

---

## PHẦN 3. GHI NHẬN

**G1. Kết quả sửa các mục Phải sửa của vòng 1**

| Mục vòng 1 | Kết quả | Vị trí |
|---|---|---|
| P1 Docker Compose và ứng dụng vỏ | Đã sửa, khớp Bảng 3.1 | q:2757–2759, q:2789–2790 |
| P2 so sánh giao diện | Đã thêm câu dẫn 2.3.4 và dòng CHỜ; Kết luận đã có CHỜ "giao diện" | q:2742–2743, q:2749, q:2800 |
| P3 "đạt mục tiêu" | Đã thêm điều kiện ở 3.5.4, 3.6 và Kết luận | q:2726–2728, q:2762–2763, q:2796–2797 |

**G2. Kết quả sửa các mục Nên sửa và dấu hiệu AI của vòng 1**

Đã sửa đúng:
- N1: chú thích Hình 3.2(a), cả ở thân bài và danh mục hình.
- N2: câu giải thích ca 9, 10, 12.
- N3: dẫn "mục 2.2 và… 2.4".
- N5: công thức và dòng CHỜ.
- N6, N7: các dòng CHỜ, và vế "phải tạo lại vector".
- N8: định nghĩa ba chỉ số, kèm [23].
- N9: "hai giá trị".
- N10: "đã cài đặt" và dòng CHỜ ở 3.5.3.
- N11: bước (C).
- N12: CHỜ quy mô kho.
- N13: dẫn 1.2.3 b).
- N14: cách tính phân vị trong CHỜ.
- N15: hai lý do.
- N16: "đã cài đặt", bỏ "cùng tin nhắn", sửa "gồm các màn hình".
- N17: cột "Công nghệ, vai trò".
- N18: bỏ tên riêng trong thân bài.
- A2, A4, A5, A6, A7: đã sửa.

Sửa chưa đủ: N4 (xem N1 ở trên).

**G3. Định nghĩa Ragas mới ở 3.5.4 đúng với tài liệu chính thức.**
- Context precision là trung bình Precision@k có trọng số theo vị trí đoạn liên quan, nên nhạy với thứ tự.
- Context recall là tỷ lệ nhận định của đáp án chuẩn suy ra được từ các đoạn truy xuất.
- Answer correctness kết hợp có trọng số độ đúng theo nhận định với độ tương đồng ngữ nghĩa.

Nguồn: [Context precision](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/context_precision/), [Context recall](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/context_recall/), [Answer correctness](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/answer_correctness/).

Câu "không đồng nhất với tỷ lệ đúng ở Bảng 1.10" đúng và cần có.

**G4. Nguồn [23] hợp lệ.**
- Đường dẫn đúng trang danh mục chỉ số của Ragas. Có ghi tháng truy cập, cùng định dạng với [16]–[22].
- [23] được dẫn lần đầu ở 3.5.4, sau mọi nguồn [1]–[22], nên thứ tự đánh số đúng.
- Khoảng trắng giãn trong dòng tiêu đề chỉ là do căn đều hai bên, giống [19].

**G5. Không có câu nào vượt khỏi kế hoạch.**
- Mọi câu mới thêm hoặc lấy từ KH, hoặc lấy từ Chương 1–2, hoặc là dòng CHỜ.
- Phần định nghĩa Ragas lấy từ tài liệu Ragas và có dẫn nguồn.
- Tám hạn chế ở 3.6 vẫn khớp KH:105–112.
- Hướng phát triển chỉ gồm khắc phục các hạn chế đó và bốn ý được phép.

**G6. Hình thức.**
- Không có gạch ngang dài (U+2013, U+2014) trong Chương 3, Phần kết luận và [23].
- Không có câu cụt. Dòng CHỜ ở 3.5.6 bị tách qua trang (q:2744 / q:2749), không ảnh hưởng nội dung.
- Danh mục hình đã cập nhật chú thích mới của Hình 3.2.

---

## Kết luận

**Chưa đạt.** Lý do duy nhất là mã `{B:bodulieu}` ở q:2699 (P1). Chỉ cần thay mã này bằng "Bảng 3.4", không cần một vòng rà nữa, là đạt.

Năm mục Nên sửa (N1–N5) nên làm cùng lúc, vì sửa nhanh. Mục N1 là mục hội đồng dễ hỏi nhất. N6 là lời nhắc cho bản cuối.

---
## Phản hồi của agent chính (vòng 2)
- Phải sửa: mã {B:bodulieu} trong dòng CHỜ đã được thay (dòng CHỜ nay xử lý tham chiếu), hiện "Bảng 3.4"; kiểm tra PDF không còn mã {B:/{H:/{R: nào.
- N4: đã thêm vế "xác nhận bộ này không trùng bộ dùng ở mục 3.5.4".
- Công thức (3.1): vế trái đổi thành RRF(d) như (1.4); định nghĩa R trong câu dẫn; bỏ vế w_BM25 = 1 − w_vector (đã nói bằng lời); đã xem PDF, chỉ số dưới hiển thị đúng.
- Văn AI: Kết luận mục 3 bỏ lặp cụm "viết lại câu hỏi nối tiếp bằng LLM"; hai câu "Về kỹ thuật" tách thành ba câu ngắn.
- Theo kết luận vòng 2 (sửa xong lỗi trên là đạt), không chạy thêm vòng 3.
