---
name: eval-testcase-v2
description: Soạn, mở rộng, sửa và kiểm tra bộ test case đánh giá RAG theo schema v2 của PTIT Chatbot (nhóm bằng chứng, neo Điều/Khoản, câu multi-hop/so sánh/điều kiện/tổng hợp/global, câu không có đáp án), bám sát chunk thật trong index Postgres. Dùng skill này bất cứ khi nào người dùng muốn tạo testcase, golden set, bộ câu hỏi đánh giá, thêm câu cho ptit_d26_v2 hay một tài liệu mới được index, kiểm tra hoặc sửa nhãn một bộ testcase, viết câu không có đáp án, hoặc chuẩn bị dataset cho evaluation.retrieval / evaluation.confidence / evaluation.answers / evaluation.ragas_eval — kể cả khi họ không nói "schema v2" hay "skill".
---

# Soạn test case RAG schema v2

Một test case tốt đo đúng một khả năng của hệ thống và **không thể trúng nhờ may mắn**: bằng
chứng phải nằm trong chunk thật mà retrieval có thể trả về, term phải đặc trưng cho dữ kiện, câu
hỏi không lộ đáp án. Skill này đi kèm `scripts/corpus.py` để tra kho và kiểm tra tự động trên
chính index đang chạy — đừng gắn nhãn chỉ dựa vào file PDF/Markdown, vì text đã index (LlamaParse,
có chunk `legal` và chunk `fixed`) khác bản chuyển đổi.

Đặc tả đầy đủ: `documents/rag-eval/dataset-schema-v2.md`. Loader: `backend/evaluation/dataset.py`.
Bộ mẫu đã kiểm: `backend/tests/fixtures/ptit_d26_v2.json` (Sổ tay D26, 152 câu).

## Chuẩn bị

- Postgres phải chạy (`docker compose up -d postgres`, container `ptit_chatbot_postgres`).
- Dùng Python của backend: `backend/.venv/Scripts/python` (Python hệ thống thiếu pgvector).
- Chạy từ thư mục gốc repo. Ví dụ dưới viết `PY=backend/.venv/Scripts/python`,
  `C=.claude/skills/eval-testcase-v2/scripts/corpus.py`.

## Quy trình

### 1. Hiểu kho

```bash
$PY $C --source "Sổ tay" outline            # dàn ý các mục (chunk legal), chọn phần cần đọc
$PY $C --source "Sổ tay" search "ít nhất 75%" "tín chỉ"   # chunk cha chứa đủ các term
$PY $C --source "Sổ tay" search "B+" --article "Điều 25. Thang điểm đánh giá" --full
```

`search` dựng context giống hệt retrieval (text = chunk cha, Điều/Khoản lấy từ chunk con) và
dùng đúng hàm khớp của loader, nên "search thấy" nghĩa là nhóm bằng chứng đó sẽ khớp khi đánh
giá. Mỗi term có thể viết `"a|b"` để thử nhiều cách viết.

Với tài liệu dài, đừng đọc toàn văn: dump chunk ra file tạm, lọc dòng có số liệu (`%`, ngày,
tháng, điểm, tín chỉ…) để tìm dữ kiện dày đặc, chỉ đọc kỹ các mục quan trọng với sinh viên.
Đọc `references/corpus-notes.md` trước khi làm với Sổ tay D26 — trong đó có bản đồ mục và các
bẫy đã gặp.

### 2. Lên cơ cấu bộ câu

Mục tiêu mặc định (chỉnh theo yêu cầu): ~75% câu có đáp án, ~25% không có đáp án; ~30% `dev`.
Trong câu có đáp án nên có đủ `single_hop`, `multi_hop`, `comparison`, `conditional`,
`aggregation`, `global` — các loại khó mới phân biệt được chất lượng retrieval (trên D26, BM25
đạt hit@4 ≈ 0,90 nhưng all_groups@4 của multi_hop chỉ ≈ 0,44). Rải câu theo các phần của tài
liệu thay vì dồn vào một quy chế; kiểm tra phân bố bằng mục "phủ mục" của lệnh `check`.

### 3. Viết từng câu

Một câu có đáp án:

```json
{
  "id": "d26_tc_khoi_luong_cu_nhan_ky_su",
  "query": "Số tín chỉ tối thiểu phải đăng ký mỗi học kỳ chính của sinh viên cử nhân và kỹ sư khác nhau thế nào?",
  "query_type": "comparison",
  "answerable": true,
  "split": "test",
  "ground_truth": "Cử nhân tối thiểu 15 tín chỉ, kỹ sư tối thiểu 16 tín chỉ; cả hai tối đa 25 tín chỉ.",
  "evidence": [
    {"doc_id": "Sổ tay sinh viên D26 _1_.pdf", "terms": ["khối lượng tối thiểu không thấp hơn 15 tín chỉ"]},
    {"doc_id": "Sổ tay sinh viên D26 _1_.pdf", "terms": ["khối lượng tối thiểu không thấp hơn 16 tín chỉ"]}
  ],
  "metadata": {"difficulty": "easy", "section": "IV. Quy định đào tạo theo tín chỉ", "created_by": "<người/model>"}
}
```

Quy tắc và lý do:

- **Term chép nguyên văn từ chunk** (kể cả lỗi chính tả của bản gốc như "tối ta", "Bằng điểm"),
  đủ dài để đặc trưng cho dữ kiện. Một slot là chuỗi hoặc mảng cách viết tương đương — dùng cho
  gạch nối (`–`/`-`), khoảng trắng (`50 %`/`50%`). Đừng nới term cho dễ khớp: term chung chung
  khớp chục chunk thì "trúng" mà không chứng minh gì.
- **Mỗi bước suy luận một nhóm**; các slot trong một nhóm phải cùng nằm trong *một* context.
  Đáp án gồm hai dữ kiện ở hai nơi → hai nhóm.
- **Ghi `doc_id` cho mọi nhóm** khi index có nhiều tài liệu, để tài liệu khác chứa cùng cụm từ
  không được tính là trúng.
- **Neo Điều/Khoản (`anchor`) dùng hạn chế.** Chunk `fixed` không mang Điều/Khoản nên anchor làm
  chúng luôn trượt dù chứa đáp án; nhiều quy chế đánh số Điều lại từ 1 nên phải ghi kèm tên Điều.
  Chỉ neo khi term thực sự trùng ở nhiều nơi khác nghĩa.
- **Không lộ đáp án**: câu hỏi không chứa sẵn con số/cụm đáp án. `check` cảnh báo khi mọi slot
  của một nhóm đã có trong câu hỏi (nhắc tên thực thể như "Khoa CNTT 1" thì không sao).
- **`ground_truth` đầy đủ, tự đứng được**, nêu cả điều kiện/ngoại lệ quan trọng — LLM judge và
  Ragas chấm theo nó.
- **multi_hop**: các nhóm phải rơi vào *chunk khác nhau* (kiểm bằng `search` từng nhóm). Hai nhóm
  cùng một chunk là câu một bước bị gắn nhãn sai — đổi sang `conditional`/`aggregation`.
- **comparison**: ≥ 2 nhóm, mỗi vế một nhóm. So sánh hai quy định mâu thuẫn nhau (ví dụ thời hạn
  khiếu nại 10 ngày vs phúc khảo 03 ngày làm việc) là loại câu rất có giá trị.
- **conditional**: tình huống cụ thể cần áp quy tắc ("ĐTBCTL 3,25 xếp loại gì?").
- **aggregation**: liệt kê/tính toán; thêm `required_claims` cho từng ý bắt buộc.
- **global**: tổng hợp toàn tài liệu, không có `evidence`, chỉ chấm bằng `ground_truth` +
  `required_claims` (retrieval tự bỏ qua).
- **Không có đáp án**: `answerable: false`, `unanswerable.category` là `in_domain_missing`
  (hỏi đúng chủ đề nhưng tài liệu không có), `near_miss` (tài liệu có thông tin sát bên nhưng
  không trả lời đúng câu — ví dụ có công thức nhưng không có số tiền), `out_of_domain`.
  `probe_terms` là cụm *sẽ xuất hiện nếu đáp án tồn tại*; `check` báo khi probe có trong kho —
  khi đó đọc chunk đó: nếu kho thực ra trả lời được thì bỏ câu, nếu chỉ sát bên thì chuyển sang
  `near_miss` và ghi rõ `reason`.

Bộ > 20 câu: viết bằng script dựng (`scripts/build_template.py` — các hàm `g()`, `case()`,
`na()`, chia split phân tầng) thay vì gõ JSON tay; giữ script ngoài repo (scratchpad) hoặc kèm
PR nếu muốn tái tạo.

### 4. Kiểm tra

```bash
$PY $C check backend/tests/fixtures/<file>.json                  # mọi tài liệu trong index
$PY $C --source "Sổ tay" check backend/tests/fixtures/<file>.json   # chỉ tài liệu đích
cd backend && .venv/Scripts/python -m evaluation.dataset validate tests/fixtures/<file>.json
```

Yêu cầu: **0 lỗi** (lỗi = nhóm không khớp chunk nào, hoặc sai schema). Mỗi cảnh báo phải được
xử lý hoặc có lý do ghi lại: nhóm khớp > 6 chunk cha (term chưa đặc trưng — trừ khi nhiều quy
định cùng nói một điều), lộ đáp án, probe có trong kho, câu trùng.

Sau đó rà thủ công từng nhóm khớp *mục nào* (in mục của chunk `legal` đầu tiên khớp) — một term
có thể tình cờ rơi vào bảng kế hoạch học tập thay vì quy chế. Cuối cùng chạy thử retrieval không
tốn API để chắc bộ câu đo được gì:

```bash
cd backend && .venv/Scripts/python -m evaluation.retrieval --mode bm25 --dataset tests/fixtures/<file>.json --output <tạm>.json
```

### 5. Bàn giao

- File đặt tại `backend/tests/fixtures/<tên>.json`, header có `corpus` (tài liệu, `content_hash`,
  `fingerprint` từ `evaluation.retrieval.snapshot_corpus()`, ngày gắn nhãn) để biết nhãn ứng
  với bản index nào.
- Thêm test offline giữ bất biến (xem `backend/tests/test_d26_testset.py`).
- `metadata.created_by` ghi người/model soạn. Theo đặc tả, câu do model soạn chỉ coi là held-out
  thật sau khi người kiểm và ghi `metadata.reviewed_by` — nói rõ điều này khi bàn giao.
- Báo lại: số câu theo loại/split, số đo BM25 nền, cảnh báo còn lại và lý do.

## Khi index thay đổi

Re-parse/re-chunk làm text đổi: chạy lại `check`. Nhóm lỗi thường do term bị tách dòng, đổi dấu
gạch hoặc mất bảng — tìm cách viết mới bằng `search`, thêm vào slot dưới dạng cách viết tương
đương thay vì xóa cách cũ, rồi cập nhật `corpus.fingerprint`.
