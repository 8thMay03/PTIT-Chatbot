# Báo cáo rà soát quyển đồ án, lần 2, vòng 3 (vòng cuối)

**Phạm vi:**
1. Kiểm tra các chỗ đã sửa theo vòng 2.
2. Rà lại Chương 3 và Phần kết luận như một thành viên hội đồng.
3. Rà các phần đã thay đổi sau lần rà 1 ở phần đầu quyển và Chương 1–2: mục lục, các danh mục, công thức (1.1)–(1.7), những chỗ đã thay gạch ngang dài, tài liệu tham khảo [1]–[23].

Các mục M của vòng 1 không nhắc lại.

**Văn bản:** `quyen.txt`, 2912 dòng, trang in 1–74.
**Quy ước vị trí:** `q:<dòng>` là dòng trong `quyen.txt`; "tr." là số trang in.
**Ngày rà:** 27/11/2026

## Đánh giá nhanh

Các lỗi của vòng 2 đã được sửa đúng. Phần đầu quyển, các danh mục, bảy công thức của Chương 1 và thứ tự tài liệu tham khảo đều đúng. Thầy không thấy câu nào bị đổi nghĩa do việc thay gạch ngang dài.

Còn **1 mục Phải sửa**. Hai chỉ số mà Chương 1–2 đã cam kết báo cáo hiện không có dòng CHỜ nào ở Chương 3. Sửa mục này chỉ cần thêm một hoặc hai dòng CHỜ.

---

## PHẦN 1. PHẢI SỬA

### P1. Chương 3 thiếu dòng CHỜ cho tỷ lệ đúng và cho việc từ chối câu ngoài phạm vi, câu chèn lệnh

**Vị trí:** 3.5.4, tr. 69, q:2733. Dòng CHỜ hiện chỉ ghi "[CHỜ: tỷ lệ từ chối đúng]".

**Căn cứ:**
- Bảng 1.10 (q:1124–1127) và 1.2.4 (q:1093–1099) cam kết báo cáo cả "tỷ lệ đúng" lẫn "tỷ lệ từ chối đúng". Hai tỷ lệ này tính trên **hai nhóm câu tách biệt**.
- Bảng 2.6 (q:1572–1574) ghi tỷ lệ từ chối đúng phải "báo cáo kèm tỷ lệ đúng trên nhóm câu có đáp án". Tỷ lệ này đo trên câu ngoài phạm vi, câu chèn lệnh và câu không có trong dữ liệu.
- Chương 3 hiện có ba điểm thiếu:
  - Không có dòng CHỜ nào cho tỷ lệ đúng. 3.5.4 đã nói rõ Answer correctness không đồng nhất với tỷ lệ đúng, vì vậy chỉ số này đang không được nhận lời ở đâu.
  - Bảng 3.3 không có ca nào kiểm tra việc từ chối câu ngoài phạm vi hoặc câu chèn lệnh. Ca 13 là câu đòi dữ liệu cá nhân, và ca này chưa đạt.
  - Bộ 56 câu trong Bảng 3.4 là câu "không có đáp án trong tài liệu", tức chỉ một trong ba loại câu không nên trả lời.
- Hội đồng gần như chắc chắn sẽ yêu cầu "demo câu ngoài phạm vi". Hiện quyển chưa có bằng chứng và cũng chưa có dòng CHỜ cho việc này. Đây là trường hợp "thiếu dữ kiện mà không ghi CHỜ".

**Đề xuất:** thay q:2733 bằng
**[CHỜ: tỷ lệ đúng trên nhóm câu có đáp án; tỷ lệ từ chối đúng trên nhóm câu không nên trả lời, tách theo ngoài phạm vi, chèn lệnh, không có trong dữ liệu (bộ 56 câu)]**

Nếu đã có kết quả chạy thử câu ngoài phạm vi và câu chèn lệnh, có thể thêm một ca vào Bảng 3.3. Việc này cần dữ kiện mới, nên phải hỏi Ngọc trước.

---

## PHẦN 2. NÊN SỬA

### a) Chương 3 và Phần kết luận

**N1. Mục N5 của vòng 2 chưa được sửa.**
- **Vị trí:** 3.5.4, tr. 69, q:2722: "độ tương đồng ngữ nghĩa giữa hai câu".
- **Đề xuất:** "…giữa câu trả lời và đáp án chuẩn".

**N2. Kết luận mục 2 báo "ba nhóm hạn chế" nhưng đoạn văn tách thành năm câu với năm cụm mở đầu.**
- **Vị trí:** tr. 71, q:2802–2810. Các cụm mở đầu là "Về thực nghiệm / Về quy tắc nghiệp vụ / Về kỹ thuật / Hệ thống cũng / Cuối cùng". Người đọc sẽ đếm thành năm nhóm.
- **Đề xuất:** gộp hai câu sau vào nhóm thứ ba:
  > "Về kỹ thuật và vận hành, BM25 chưa tách từ tiếng Việt, xếp hạng lại mặc định chưa dùng cross-encoder và hệ thống trả các đoạn liên quan khi Dịch vụ LLM lỗi; ngoài ra hệ thống chưa phân biệt bản scan, tài liệu dài dễ chạm hạn mức của dịch vụ nhúng, một số trạng thái chỉ đúng khi chạy một tiến trình, việc hủy bộ nhớ đệm theo nhóm tri thức và kích hoạt phiên bản trong một giao dịch chưa được cài đặt."

  Mục 3, q:2817–2826, cũng có "Tiếp theo là…" làm nhóm kỹ thuật tách đôi. Nên gộp tương tự.

**N3. Bảng 3.4 chưa nói rõ ba bộ câu hỏi hiện có lấy từ đâu.**
- **Vị trí:** tr. 68, q:2670–2678.
- **Căn cứ:** 1.1.6 (q:741) cam kết dùng "câu hỏi thực tế của sinh viên". Hội đồng sẽ hỏi bộ 100 và bộ 300 câu do ai tạo, lấy từ nguồn nào, có trùng nhau không. Dòng CHỜ "bộ dữ liệu gán nhãn" chỉ nói về bộ 150–200 câu dự kiến.
- **Đề xuất:** **[CHỜ: nguồn gốc, người tạo và quan hệ giữa ba bộ câu hỏi hiện có]**.

**N4. Chưa nêu lý do lượt đo dùng mô hình nhúng khác bản chạy thử.**
- **Vị trí:** 3.1.2 (q:2403–2404) và 3.5.4.
- **Căn cứ:** quyển ghi rõ hai cấu hình (đúng QĐ mục 8) nhưng không giải thích vì sao lượt đo dùng qwen3-embedding:0.6b. Hội đồng sẽ hỏi số đo có đại diện cho hệ thống đang demo hay không.
- **Đề xuất:** thêm vế "lý do chọn qwen3-embedding:0.6b cho lượt đo" vào dòng CHỜ ở q:2699–2700.

### b) Chương 1 (công thức và định nghĩa)

**N5. Chưa nói cách lấy Recall@k và Precision@k trên cả tập câu hỏi.**
- **Vị trí:** 1.2.4, tr. 26, q:1057–1060.
- **Căn cứ:**
  - Công thức (1.5) và (1.6) đúng định nghĩa theo từng câu hỏi trong Manning và cộng sự [13].
  - Câu dẫn hiện tại ("tổng lấy trên tập Q…") chỉ áp vào (1.7).
  - Câu "Recall@k và Precision@k được lấy trung bình trên các câu hỏi có đáp án" đã bị bỏ ở lần 1 theo đề xuất N6 của thầy. Đề xuất đó chưa xét kỹ: Q chỉ được định nghĩa cho tổng của MRR, nên sau khi bỏ câu thì không còn chỗ nào nói cách lấy hai chỉ số này trên cả tập. Lỗi này thuộc về thầy.
- **Đề xuất:** thêm vế "Recall@k và Precision@k báo cáo cho cả tập là trung bình của (1.5), (1.6) trên Q." Đây là một vế ở Chương 1. User đã quyết không sửa Chương 1 ở lượt này, nên nếu giữ quyết định đó thì có thể để đến đợt sửa theo góp ý của thầy.

**N6. Ký hiệu k được dùng cho hai đại lượng khác nhau.**
- **Vị trí:** k là hằng số làm mềm của RRF ở (1.4), q:911–913. k cũng là số đoạn đưa vào LLM ở (1.5)–(1.6) và 1.2.2 e). Ngoài ra k₁ là tham số của BM25.
- **Căn cứ:** cách đặt tên này đúng theo bài gốc của Cormack và cộng sự [11]. Chương 3 đã tránh nhầm bằng cách viết số 60 trong (3.1). Tuy vậy câu "Hằng số k và số đoạn lấy từ mỗi nhánh" ở q:919 dễ bị hiểu nhầm.
- **Đề xuất:** ở đợt sửa Chương 1, đổi hằng số RRF thành k_RRF hoặc c. Việc này không gấp.

**N7. Kiểm tra cách Word hiển thị dấu thập phân trong công thức (1.2).**
- **Vị trí:** tr. 22, q:861–863. Bản trích văn bản cho "0 ,5".
- **Căn cứ:** trong công thức Word, dấu phẩy thường được hiểu là dấu phân cách và tự chèn khoảng trắng phía sau, nên "0,5" có thể hiện thành "0, 5".
- **Đề xuất:** xem bản PDF. Nếu thấy "0, 5" thì nhập dấu phẩy ở chế độ văn bản thường trong công thức, hoặc đặt "0,5" trong khối văn bản.

---

## PHẦN 3. CÂU HỘI ĐỒNG SẼ HỎI

Ký hiệu cột cuối: **CHỜ** là quyển đã có dòng CHỜ; **Có** là quyển đã trả lời; **Thiếu** là quyển chưa có, cần chuẩn bị câu trả lời miệng hoặc bổ sung.

| # | Câu hỏi | Quyển hiện có | Tình trạng |
|---|---|---|---|
| H1 | "RAG cải tiến hơn RAG cơ bản bao nhiêu? Bảng ablation ở đâu?" | 3.5.2, 3.5.3: chưa có bộ đoạn chia cố định và bộ nhãn | CHỜ |
| H2 | "92 câu được trả lời trên tổng bao nhiêu câu? Các câu còn lại bị từ chối đúng hay sai?" | q:2731 | CHỜ |
| H3 | "Answer correctness 0,699 có nghĩa là hệ thống đúng 70% không?" | 3.5.4 nói rõ là không; chưa có tỷ lệ đúng | Thiếu (P1) |
| H4 | "Demo cho tôi một câu ngoài phạm vi và một câu chèn lệnh." | Không có ca kiểm thử nào | Thiếu (P1) |
| H5 | "LLM chấm (gpt-4.1-mini) và LLM sinh có cùng họ mô hình không? Có thiên vị không?" | Có dòng CHỜ cho LLM sinh và cho chấm tay | CHỜ |
| H6 | "Bộ 100 và bộ 300 câu do ai tạo? Có phải câu hỏi thật của sinh viên không?" | Không có | Thiếu (N3) |
| H7 | "Ngưỡng căn cứ được chỉnh trên bộ nào? Có trùng bộ dùng để báo cáo không?" | q:2459–2460 | CHỜ |
| H8 | "Vì sao trọng số vector mặc định là 0,65 mà lượt đo lại dùng 0,5?" | q:2449–2450 | CHỜ |
| H9 | "Từ điển viết tắt chỉ có 7 mục, gồm những gì? Viết lại câu nối tiếp 'theo luật' là luật nào?" | Không có danh sách và không mô tả luật | Thiếu. Nên chuẩn bị bảng 7 mục và 1–2 ví dụ luật để trả lời miệng. Nếu đưa vào quyển thì cần dữ kiện từ Khánh. |
| H10 | "Kho chỉ có sổ tay D21, D26 và hướng dẫn thủ tục. Câu học phí, lịch thi lấy dữ liệu ở đâu?" | q:2415 | CHỜ |
| H11 | "Khi LLM lỗi, hệ thống trả các đoạn liên quan. Như vậy có vi phạm QT1 không?" | Đã ghi là hạn chế ở 3.6 | Có |
| H12 | "Chi phí LLM mỗi tháng nếu cả trường dùng là bao nhiêu?" | Kế hoạch không có | Thiếu. Nằm ngoài kế hoạch nên không đưa vào quyển; chỉ chuẩn bị câu trả lời miệng. |
| H13 | "Số đo dùng qwen3 có đại diện cho bản demo dùng Gemini không?" | Ghi riêng hai cấu hình, chưa có lý do | Thiếu (N4) |
| H14 | "Hệ thống có nhanh hơn S-Link không? Giao diện tốt hơn ở điểm nào?" | 3.5.5, 3.5.6 | CHỜ |

---

## PHẦN 4. GHI NHẬN

**G1. Các sửa của vòng 2 đều đúng.**
- Mã `{B:bodulieu}` đã được thay bằng "(Bảng 3.4)" (q:2699). Thầy quét toàn văn bản trích bằng mã ký tự: không còn dấu `{`, `}`, U+2013 hay U+2014.
- Dòng CHỜ về ngưỡng đã có vế "xác nhận bộ này không trùng bộ dùng ở mục 3.5.4" (q:2459–2460).
- (3.1) nay ghi "RRF(d) = Σ_{r∈R} w_r / (60 + rank_r(d))", có định nghĩa R ngay trong câu dẫn. Ký hiệu thống nhất với (1.4), và đúng công thức có trọng số của KH:31. Phần w_BM25 = 1 − w_vector được nêu bằng lời ở câu sau, không lặp lại.
- Kết luận mục 3 không còn lặp cụm "viết lại câu hỏi nối tiếp bằng LLM". Câu "Về kỹ thuật" dài đã được tách.
- Còn sót: N5 của vòng 2 (xem N1 ở trên).

**G2. Mục lục và các danh mục khớp thân bài.**
- Thầy kiểm tra tự động 162/162 dòng của mục lục, danh mục hình và danh mục bảng: số trang khớp thân bài.
- 68 chú thích trong thân bài (27 hình, 41 bảng) khớp đúng số dòng ở hai danh mục.
- Phần kết luận ở tr. 71, Tài liệu tham khảo ở tr. 73.

**G3. Danh mục từ viết tắt đầy đủ.**
- 23 mục, xếp theo thứ tự chữ cái. GPU, HTTP, SQL đã có, và đều được dùng trong thân bài (q:1196, q:1047, q:1221).
- Thầy đã quét toàn bộ từ viết hoa trong thân bài. Mọi từ viết tắt dùng từ hai lần trở lên đều có trong danh mục. PK, FK, UQ được giải thích ngay tại 2.6 (q:1986). CPU và RAM chỉ xuất hiện trong một dòng CHỜ. TREC, GPT là tên riêng, KB và MB là đơn vị.

**G4. Các công thức (1.1)–(1.7) đúng định nghĩa gốc.**

| Công thức | Kết quả đối chiếu |
|---|---|
| (1.1) BM25 | Đúng dạng của Robertson và Zaragoza [6]: Σ IDF(qᵢ)·f·(k₁+1) / (f + k₁·(1 − b + b·\|D\|/avgdl)). Khoảng k₁ 1,2–2,0 và b = 0,75 là giá trị thường dùng mà [6] nêu. |
| (1.2) IDF | Đúng dạng ln((N − n + 0,5)/(n + 0,5)) của [6]. Nhận xét IDF âm khi n > N/2 và việc đặt giá trị sàn là đúng. |
| (1.3) cosine | Đúng: q·d / (‖q‖·‖d‖). |
| (1.4) RRF | Đúng công thức Σ 1/(k + rank) của Cormack và cộng sự [11]; k = 60 đúng giá trị của bài gốc. |
| (1.5)–(1.7) | Đúng định nghĩa Recall@k, Precision@k [13] và MRR [14]. Quy ước câu hỏi không tìm thấy đoạn liên quan có nghịch đảo thứ hạng bằng 0 là đúng. Ví dụ số ở q:1075–1078 tính đúng. |

Bản trích văn bản làm vỡ bố cục công thức. Thầy đối chiếu theo cấu trúc ký hiệu; phần hiển thị chỉ còn điểm cần xem ở N7.

**G5. Việc thay gạch ngang dài không làm đổi nghĩa câu nào.**
- Thầy quét các mẫu dấu dễ sinh ra khi thay thế: dấu cách trước dấu phẩy, ",,", ";,", gạch nối có khoảng trắng hai bên trong câu, ngoặc thừa. Không có kết quả trong thân bài.
- Các khoảng "CN01-CN14", "150-200", "2021 - 2026" dùng gạch nối đúng.
- Lưu ý về giới hạn: thầy không có bản trước khi thay để so từng câu. Đây là kiểm tra theo mẫu, không phải so sánh trực tiếp hai phiên bản.

**G6. Tài liệu tham khảo đánh số đúng thứ tự xuất hiện.**
- Lần dẫn đầu tiên của các nguồn theo đúng thứ tự [1] (q:756) → [2] → … → [22] (q:1243) → [15] được dẫn lại ở 3.5.4 → [23] (q:2717).
- Mọi nguồn đều được dẫn ít nhất một lần, và không có số nào được dẫn mà thiếu trong danh mục.
- [15] và [23] đã được kiểm chứng ở vòng 1 và vòng 2.

**G7. Chương 3 và Phần kết luận không có câu nào vượt khỏi kế hoạch.**
- Hạn chế khớp đúng KH:105–112.
- Hướng phát triển gồm khắc phục các hạn chế đó và bốn ý được phép.
- Không có số mới; ảnh s4 và s9b không bị mô tả nội dung câu trả lời.

---

## Kết luận

**Chưa đạt.**

Lý do duy nhất là P1: cần thêm dòng CHỜ cho tỷ lệ đúng và cho tỷ lệ từ chối đúng tách theo ba loại câu. Sửa xong P1 là **Đạt**, không cần rà thêm vòng nào.

Nên làm cùng lúc N1–N4 vì đều là sửa vài chữ hoặc thêm dòng CHỜ. N5–N7 thuộc Chương 1 hoặc chỉ là việc kiểm tra hiển thị, có thể để đến đợt sửa theo góp ý của thầy, trước hạn 15/12.

Phần 3 là danh sách để nhóm luyện bảo vệ. Các mục "Thiếu" ở H9 và H12 nằm ngoài kế hoạch, nên chỉ chuẩn bị câu trả lời miệng, không đưa vào quyển.

---
## Phản hồi của agent chính (vòng 3)
- P1: đã thay dòng CHỜ ở 3.5.4 theo đề xuất (tỷ lệ đúng; tỷ lệ từ chối đúng tách theo ba loại). Không thêm ca kiểm thử vào Bảng 3.3 vì chưa có dữ kiện; báo user.
- N1: đã sửa "giữa câu trả lời và đáp án chuẩn".
- N2: Kết luận mục 2 và 3 gộp nhóm thứ ba thành một câu "Về kỹ thuật và vận hành".
- N3, N4: đã thêm vào dòng CHỜ.
- N5, N6: thuộc Chương 1, user đã chốt không sửa Chương 1 lượt này; chuyển user.
- N7: đã kiểm tra PDF, "0,5" hiện thành "0 ,5". Đã sửa ở bước hậu xử lý: số thập phân trong công thức chạy ở chế độ chữ thường (m:nor); PDF nay hiện "0,5". Chỉ đổi cách hiển thị, không đổi nội dung Chương 1.
- Đây là vòng cuối (tối đa 3 vòng).
