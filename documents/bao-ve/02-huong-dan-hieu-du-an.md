# Hiểu dự án trong 20 phút (Khánh giảng cho Ngọc)

> Đọc lần lượt, mỗi phần đều theo thứ tự: ý chính, sơ đồ, giải thích, code, câu trả lời mẫu.
> Dòng có ⚠️ là chỗ code thật khác quyển hoặc slide. Đọc kỹ để không nói sai trước hội đồng.
> "Ami" là chatbot Hỏi & Đáp trên S-Link của trường.

---

## 1. Bài toán và 2 điểm tiêu biểu

**Ý chính:** Sinh viên hỏi quy chế bằng tiếng Việt đời thường, hệ thống tìm đúng đoạn văn bản rồi trả lời kèm nguồn.

```mermaid
flowchart LR
  A[Ami: 0/48 câu dẫn tới<br/>văn bản cụ thể] --> B[Tiêu biểu 1<br/>Có căn cứ, kiểm chứng được]
  C[RAG cơ bản: đúng đoạn<br/>ở vị trí đầu 59,3%] --> D[Tiêu biểu 2<br/>Tìm đúng đoạn hơn: 86,7%]
```

Bị hỏi "tóm lại có gì tiêu biểu" thì m nói đúng hai ý này:

1. **Câu trả lời kiểm chứng được.** Mỗi câu trả lời dẫn tới Điều/Khoản và bấm xem được đoạn gốc. Thiếu căn cứ thì từ chối và chỉ phòng ban.
2. **RAG cải tiến cho tiếng Việt tìm đúng đoạn hơn.** Tỷ lệ đoạn đúng đứng đầu tăng từ 59,3% lên 86,7% so với RAG cơ bản.

Ý thứ ba chỉ dùng khi thầy hỏi thêm: thay phiên bản văn bản thì bản cũ ngừng dùng và câu trả lời đã lưu bị hủy, trong cùng một giao dịch.

**Ví dụ:** hỏi bạn cùng lớp "đến muộn có được thi không", bạn đáp "hình như được". Hệ thống của mình thì đưa câu trả lời và mở luôn trang quy chế có Điều đó cho m xem.

⚠️ Hai điểm này dùng hai mốc so khác nhau. Điểm 1 so với **Ami** (khảo sát 48 câu). Điểm 2 so với **RAG cơ bản do nhóm dựng**. Đừng nói "chính xác hơn Ami 27%".

> **Thầy hỏi thì nói:** "Dạ có hai điểm: câu trả lời kiểm chứng được tới Điều, Khoản; và khâu tìm kiếm cho tiếng Việt tốt hơn RAG cơ bản, đúng ngay vị trí đầu tăng từ 59,3% lên 86,7%."

---

## 2. RAG là gì, cải tiến ở đâu

**Ý chính:** RAG là cho mô hình ngôn ngữ (LLM) "thi mở sách": tìm trang sách trước, rồi mới trả lời theo trang đó. Nhóm mình không huấn luyện LLM, nhóm cải tiến khâu tìm và khâu kiểm soát.

```mermaid
flowchart TB
  subgraph CB[RAG cơ bản]
    a1[Cắt văn bản theo độ dài] --> a2[Chỉ tìm vector] --> a3[LLM]
  end
  subgraph CT[RAG cải tiến]
    b1[Cắt theo Điều/Khoản] --> b2[Hiểu câu hỏi] --> b3[BM25 + vector] --> b4[Xếp hạng lại] --> b5[Đủ căn cứ?] --> b6[LLM] --> b7[Kiểm trích dẫn]
  end
```

LLM giống một bạn giỏi văn nhưng chưa đọc sổ tay PTIT. Hỏi chay thì bạn ấy đoán. Đưa đúng trang thì bạn ấy trả lời đúng. Vì vậy **đưa đúng trang là việc quan trọng nhất**.

**Code:** các công tắc biến hệ thống thành RAG cơ bản, `backend/scripts/demo_rag_compare.py`

```python
BASIC_OVERRIDES = {
    "normalization_enabled": False,
    ...
    "retrieval_mode": "vector",
    "reranker_enabled": False,
```

- Mỗi cải tiến là một cờ, tắt hết thì gần về RAG cơ bản.
- Script này chỉ để **minh họa**: nó vẫn dùng bộ đoạn đang có. Lượt đo trong quyển còn đổi sang bộ đoạn cắt cố định (327 đoạn, so với 1 017 đoạn theo Điều/Khoản).

> **Thầy hỏi "AI em dùng là AI nào?":** "Dạ LLM là GPT-4o-mini của OpenAI, gọi qua API. Mô hình nhúng là Qwen3-Embedding 0.6B chạy trên máy, mô hình xếp hạng lại là Qwen3-Reranker 0.6B. Nhóm không huấn luyện mô hình, phần nhóm làm là luồng RAG và phần kiểm soát quanh nó."

> **Thầy hỏi "so với ChatGPT thì sao?":** "Dạ sản phẩm của nhóm em không thể bằng ChatGPT ạ. Mục tiêu của nhóm là một phiên bản cải tiến hơn Ami, chatbot của học viện, và nhóm em hơn Ami ở chỗ dẫn được tới Điều, Khoản và hiểu câu không dấu, viết tắt."

---

## 3. Bức tranh kiến trúc

**Ý chính:** Có ba khối: giao diện, máy chủ API chứa lõi RAG, và một CSDL PostgreSQL. LLM ở bên ngoài.

```mermaid
flowchart LR
  SV[Khung chat<br/>web / WebView] --> API[FastAPI]
  AD[Trang quản trị] --> API
  API --> RAG[Lõi RAG]
  RAG --> DB[(PostgreSQL<br/>+ pgvector)]
  RAG --> LLM[LLM, reranker<br/>qua API]
```

Giống một nhà hàng: khung chat là phục vụ, FastAPI là quầy nhận món, lõi RAG là bếp, PostgreSQL là kho, LLM là đầu bếp thuê ngoài. Đầu bếp chỉ được nấu bằng nguyên liệu bếp đưa.

**Code:** luồng một câu hỏi, `backend/app/api/routes.py:2165` (`_iter_chat_stream_events`)

```python
cached = _lookup_cached_answer(session_factory, prepared)
if cached is not None:
    yield from _stream_cached_answer(...)
    return
cache_epochs = _read_cache_epochs(session_factory)
events = rag_chain.iter_answer_context(prepared, ...)
```

- Tra bộ nhớ đệm trước, có thì trả luôn.
- Không có thì chạy truy xuất. Mỗi bước xong gửi một sự kiện nên màn hình thấy tiến trình và chữ hiện dần.

> **Thầy hỏi "sao để vector chung với PostgreSQL?":** "Dạ để tài liệu, đoạn, vector và bộ nhớ đệm nằm trong cùng một giao dịch. Đổi văn bản thì tất cả đổi cùng lúc. Quy mô một trường thì pgvector đủ dùng."

---

## 3b. Đọc bốn slide thiết kế (6, 7, 8, 9)

**Ý chính:** Bốn slide trả lời bốn câu hỏi, càng về sau càng đi sâu. Quên lời thì m cứ nhớ câu hỏi của slide đó.

```mermaid
flowchart LR
  S6[Slide 6: Use case<br/>Ai dùng, làm gì?] --> S7[Slide 7: Kiến trúc<br/>Gồm bộ phận nào?] --> S8[Slide 8: Luồng RAG<br/>Một câu hỏi đi qua đâu?] --> S9[Slide 9: CSDL<br/>Lưu lại những gì?]
```

### Slide 6: Use case

- **Hình người** là tác nhân, **hình bầu dục** là việc họ làm được. Có 3 tác nhân, 9 use case: sinh viên 6 (tính cả Đăng nhập), quản trị viên 3, cả hai cùng dùng Đăng nhập.
- **`include` là bắt buộc:** muốn Hỏi đáp thì phải Đăng nhập, vì hệ thống cần biết khóa, ngành.
- **`extend` là tùy chọn:** hỏi xong có thể xem nguồn hoặc không.
- **Dịch vụ LLM** cũng là tác nhân vì nó nằm ngoài hệ thống, nhóm chỉ gọi tới.

> **Thầy hỏi "sao truy xuất, xếp hạng lại không phải use case?":** "Dạ vì không ai trực tiếp bấm vào các việc đó, chúng là bước xử lý bên trong của Hỏi đáp ạ."

### Slide 7: Kiến trúc

Đọc từ trên xuống, như một thư viện:

| Tầng trên hình | Vai trò | Ví với thư viện |
|---|---|---|
| Giao diện | Ứng dụng vỏ, khung chat, trang quản trị | Quầy tiếp bạn đọc |
| Máy chủ API | Hỏi đáp, xác thực, quản trị | Thủ thư kiểm tra thẻ, nhận yêu cầu |
| RAG, luồng nạp (phải) | Trích xuất → chia đoạn → lập chỉ mục | Nhập sách, dán nhãn, lên kệ |
| RAG, luồng truy vấn (trái) | Hiểu câu hỏi → tìm → chấm lại → trả lời | Tìm sách, mở đúng trang |
| Dữ liệu | PostgreSQL và kho tệp gốc | Kệ sách |

- Luồng nạp chỉ chạy khi admin đưa văn bản mới. Luồng truy vấn chạy mỗi lần sinh viên hỏi.
- **Mũi tên nét đứt** nghĩa là "cần dùng tới", không phải thứ tự chạy. Thứ tự chạy nằm ở slide 8.
- **Mũi tên "hủy"** từ API quản trị tới bộ nhớ đệm: admin đổi văn bản thì câu trả lời cũ bị xóa. Nên chỉ vào mũi tên này, vì nó nối sang slide 9.

⚠️ Trên hình chỉ Bộ sinh câu trả lời nối tới Dịch vụ LLM, trong khi bản demo còn gọi LLM để sửa câu hỏi. Bị hỏi thì nói: "Dạ đây là bước tùy chọn, bật tắt bằng cấu hình, nên hình tổng thể chỉ vẽ luồng mặc định ạ."

> **Thầy hỏi "sao tách nhiều bộ phận thế?":** "Dạ để bật tắt, thay từng phần và so sánh được với RAG cơ bản mà không phải viết lại hệ thống ạ."

### Slide 8: Luồng RAG

Mười bước trên hình gom lại còn ba việc. Lấy câu "sv dc dk toi da bn tin chi 1 ky":

1. **Hiểu câu hỏi (bước 1–4):** viết lại cho rõ, chặn câu chèn lệnh, xem câu này đã có trong bộ nhớ đệm chưa.
2. **Tìm đúng đoạn (bước 5–6):** BM25 và vector cùng tìm, gộp lại, chấm lại, ra Điều 12 về đăng ký học tập.
3. **Kiểm soát rồi trả lời (bước 7–10):** đủ căn cứ thì LLM viết "tối đa 25 tín chỉ" kèm nguồn. Không đủ thì từ chối.

Hình có hai lối rẽ sớm: câu bị chặn thì **từ chối ngay**, câu đã có trong đệm thì **trả luôn**. Cả hai đều không cần gọi LLM để viết câu trả lời.

### Slide 9: Cơ sở dữ liệu

Đừng đọc tên từng bảng. Nhớ bốn nhóm:

| Nhóm | Bảng | Để làm gì |
|---|---|---|
| Người dùng, hội thoại | users, conversations, messages, message_sources, feedback | Ai hỏi, hỏi gì, dẫn nguồn nào, đánh giá ra sao |
| Kho tri thức | knowledge_groups, documents, chunks, audiences, suggested_questions | Văn bản, các đoạn, áp dụng cho khóa nào |
| Bộ nhớ đệm | answer_cache, answer_cache_sources | Câu đã trả lời và nguồn của nó |
| Cấu hình | app_config_overrides, model_profiles | Bật tắt cải tiến, chọn mô hình |

- **Bảng quan trọng nhất là `chunks`:** mọi thứ gặp nhau ở đây. Nó chứa nội dung đoạn, vector (`embedding`) và chữ để BM25 tìm (`tokenized_text`).
- **Đường đi của một trích dẫn:** `messages` → `message_sources` → `chunks` → `documents`. Đây là phần thiết kế đứng sau điểm tiêu biểu số 1.
- **Phiên bản:** `documents.supersedes_id` trỏ về bản cũ, `status` cho biết bản nào đang hiệu lực.
- **Ký hiệu:** đầu ba chân là "nhiều", gạch đứng là "một". Một tài liệu có nhiều đoạn.
- Hai bảng cấu hình đứng riêng, không nối với bảng nào, là chủ ý vì chúng không thuộc về người dùng hay tài liệu.

> **Thầy hỏi "sao có bảng `answer_cache_sources`?":** "Dạ để biết câu trả lời đã lưu dựa trên văn bản nào. Văn bản đổi thì tìm ra đúng những câu cần hủy ạ."

---

## 4. Nạp tài liệu và chia đoạn cha-con

**Ý chính:** Văn bản được cắt theo Điều/Khoản, không cắt theo số ký tự. Tìm bằng **đoạn con** nhỏ, đưa cho LLM **đoạn cha** lớn hơn.

```mermaid
flowchart LR
  F[PDF, DOCX, scan] --> T[Trích xuất, OCR] --> K[Admin xem, sửa] --> P[Đoạn cha<br/>≤ 2048 ký tự]
  P --> C1[Con 1<br/>≤ 1024]
  P --> C2[Con 2<br/>≤ 1024]
  C1 --> I[Vector + BM25]
  C2 --> I
```

Con nhỏ thì nghĩa tập trung, dễ tìm trúng. Nhưng con có thể thiếu điều kiện nằm ở Khoản bên cạnh, nên khi trả lời phải đưa cả cha.

**Ví dụ:** tìm "đến muộn 15 phút" trúng một Khoản, LLM nhận cả phần Điều chứa Khoản đó nên không bỏ sót ngoại lệ.

**Code:** `backend/app/retrieval/parent_child.py:19-26`

```python
item = result.copy()
child_text = str(result.get("text") or "")
item["parent_id"] = parent_id
item["text"] = str(result.get("parent_text") or child_text)
item["evidence_text"] = child_text
```

- `text` là đoạn cha, để LLM đọc.
- `evidence_text` là đoạn con, giữ làm bằng chứng để tô trích dẫn.
- Cắt đoạn nằm ở `backend/app/ingestion/chunker.py:193` (`split_parent_child`): cha không bao giờ vượt qua ranh giới một Điều/mục.

⚠️ Điều dài hơn 2 048 ký tự được chia thành nhiều cha. Nói "LLM nhận đoạn cha chứa nó", đừng nói "luôn nhận trọn cả Điều".

> **Thầy hỏi thì nói:** "Dạ văn bản quy chế có sẵn cấu trúc Điều, Khoản nên nhóm cắt theo đó để không đứt ý. Đoạn con để tìm cho chính xác, đoạn cha để trả lời cho đủ ngữ cảnh."

---

## 5. Hiểu câu hỏi: viết tắt, không dấu, nối tiếp

**Ý chính:** Ba kiểu câu có ba cách xử lý riêng, mặc định chạy bằng luật. Bản demo bật thêm một bước dùng LLM để sửa câu hỏi.

```mermaid
flowchart LR
  Q[Câu gốc] --> G1{Chèn lệnh, đòi điểm cá nhân,<br/>nhờ viết code?}
  G1 -- có --> X[Từ chối]
  G1 -- không --> R[Mở viết tắt<br/>ghép câu nối tiếp] --> G2{Kiểm tra lại}
  G2 -- không đạt --> X
  G2 -- đạt --> S[Đi tìm]
```

- **Viết tắt:** tra từ điển 32 mục, "sv" thành "sinh viên". "hp" và "tc" cố ý không mở vì nhiều nghĩa.
- **Không dấu** có hai cách, dùng cùng nhau được:
  - **LLM sửa câu** (`query_corrector.py`, cờ `QUERY_CORRECTION_ENABLED`, mặc định tắt): thêm dấu, sửa lỗi gõ trước khi tìm kiếm. "hoc phi mot tin chi" thành "học phí một tín chỉ". Câu sửa lệch câu gốc quá nhiều thì bị bỏ, dùng lại câu gốc. Lượt đo trong quyển **tắt** bước này.
  - **Chỉ mục BM25 bỏ dấu:** câu còn thiếu dấu thì tìm bằng chỉ mục đã bỏ dấu, nên không có LLM vẫn tìm được.
- **Nối tiếp:** câu bắt đầu bằng "còn", "thế còn", "vậy"... được ghép với câu hỏi trước. "Học phí D24?" rồi "còn khóa D22?" thành "học phí d24 còn khóa d22".

**Code viết tắt và nối tiếp:** `backend/app/generation/query_rewriter.py:127` và `:137`

```python
for abbreviation, expansion in ABBREVIATIONS.items():
    rewritten = re.sub(rf"\b{re.escape(abbreviation)}\b", expansion, rewritten)
...
follow_up_pattern = r"^(?:còn|thế còn|vậy|trường hợp (?:này|đó)|...|nó)\b"
...
return f"{previous_query} {query}"[:500]
```

**Code nhận ra câu không dấu:** `backend/app/retrieval/bm25.py:287`

```python
return any(
    term not in accented_vocabulary and term in folded_vocabulary and strip_accents(term) == term
    for term in query_terms
)
```

Từ "hoc" không có trong kho có dấu nhưng có trong kho bỏ dấu, vậy là người dùng gõ thiếu dấu.

⚠️ **Thứ tự trong code:** kiểm tra chặn chạy trên **câu gốc trước** (`rag_chain.py:328`), rồi viết lại, rồi **kiểm lại câu đã viết** (`:369`). Quyển và slide vẽ chuẩn hóa trước, kiểm tra sau. Câu không dấu vẫn không bị chặn oan vì bước kiểm tra tự so khớp cả dạng bỏ dấu.

⚠️ **Giới hạn khi demo:** mẫu nối tiếp chỉ nhận chữ **có dấu**. Gõ "con khoa d22 thi sao" sẽ không được ghép. Khi demo câu nối tiếp thì gõ có dấu và bắt đầu bằng "Còn".

⚠️ **Số liệu:** quyển ghi tác dụng của chuẩn hóa không dấu **chưa đo riêng**. Repo có một lượt đo nội bộ cũ (`documents/rag-eval/unaccented-query/`): tập 300 câu bỏ dấu, tìm trúng trong 4 đoạn tăng từ 50 lên 236 câu. Lượt đó dùng mô hình nhúng và cấu hình khác quyển, tắt xếp hạng lại. Chỉ nhắc khi bị hỏi sâu và phải nói rõ là số sơ bộ ngoài quyển.

> **Thầy hỏi thì nói:** "Dạ trước khi tìm kiếm, nhóm dùng một mô hình ngôn ngữ sửa câu hỏi cho đủ dấu. Nếu bước đó lỗi thì vẫn còn chỉ mục bỏ dấu để tìm ạ."

---

## 6. Truy xuất lai: BM25 + vector + RRF

**Ý chính:** Vector tìm theo **nghĩa**, BM25 tìm theo **đúng chữ**. Dùng cả hai rồi gộp theo thứ hạng bằng RRF.

```mermaid
flowchart LR
  Q[Câu hỏi] --> V[Vector<br/>theo nghĩa]
  Q --> B[BM25<br/>theo chữ]
  V --> R[RRF gộp hạng]
  B --> R
  R --> T[12 đoạn vào xếp hạng lại]
```

"Bị đuổi học khi nào" và "buộc thôi học" khác chữ, vector bắt được. "Điều 15", "D22", "TOEIC 450" cần đúng chữ, BM25 bắt tốt hơn.

Điểm vector và điểm BM25 khác thang nên không cộng thẳng được. RRF bỏ điểm, chỉ dùng **hạng**: `trọng số / (60 + hạng)`.

**Tính tay, trọng số mỗi bên 0,5:**

| Đoạn | Hạng vector | Hạng BM25 | Điểm RRF | Kết quả |
|---|---:|---:|---|---|
| A | 1 | 5 | 0,5/61 + 0,5/65 = 0,01589 | hạng 2 |
| B | 3 | 1 | 0,5/63 + 0,5/61 = 0,01613 | **hạng 1** |
| C | 2 | không có | 0,5/62 = 0,00806 | hạng 3 |

B thắng vì **cả hai bên đều thấy tốt**. C chỉ một bên thấy nên tụt lại.

**Code:** `backend/app/retrieval/hybrid.py:15-33`

```python
keyword_weight = 1.0 - vector_weight
for label, results, weight in (
    ("vector", vector_results, vector_weight),
    ("keyword", keyword_results, keyword_weight),
):
    for rank, result in enumerate(results, start=1):
        ...
        entry["score"] += weight / (rank_constant + rank)
```

Với câu gõ không dấu, trọng số vector mặc định giảm còn 0,3 (`retriever.py:151`), vì vector hay sai khi mất dấu.

⚠️ **Con số 16 ứng viên:** quyển và kịch bản demo ghi mỗi nhánh lấy 16. Trong code, khi bật xếp hạng lại thì số đoạn yêu cầu là 12 (`rag_chain.py:431`) rồi nhân tiếp 4 (`retriever.py:55`), tức **48 mỗi nhánh cho mỗi truy vấn**. 16 chỉ đúng khi tắt xếp hạng lại. Khi thuyết trình nên nói "lấy dư ứng viên ở hai nhánh, gộp còn 12, giữ lại 4".

⚠️ BM25 có hỗ trợ tách từ tiếng Việt, nhưng **lượt đo trong quyển tách theo khoảng trắng**. Đừng nói số 86,7% là nhờ tách từ.

> **Thầy hỏi thì nói:** "Dạ hai cách tìm bù cho nhau, một bên theo nghĩa, một bên theo đúng thuật ngữ. Nhóm gộp bằng thứ hạng vì hai thang điểm khác nhau. Trọng số 0,5 là mặc định, chưa dò tối ưu."

---

## 7. Xếp hạng lại (reranker)

**Ý chính:** Tìm lai lọc nhanh ra 12 đoạn. Reranker đọc kỹ từng cặp (câu hỏi, đoạn) và giữ 4 đoạn tốt nhất.

```mermaid
flowchart LR
  A[Cả kho<br/>1 017 đoạn] -->|lọc nhanh| B[12 đoạn] -->|đọc kỹ| C[4 đoạn] --> D[LLM]
```

Giống tuyển dụng: vòng hồ sơ lọc nhanh, vòng phỏng vấn mới hỏi kỹ từng người. Phỏng vấn cả nghìn người thì không kịp, nên cần hai vòng.

Vector mã hóa câu hỏi và đoạn **riêng** rồi so khoảng cách, nên nhanh nhưng thô. Reranker đọc **cùng lúc** cả hai, nên chính xác hơn nhưng chậm.

**Code:** `backend/app/retrieval/reranker.py:116`

```python
pairs = [(query, rerank_document(context)) for context in contexts]
scores = self._cross_encoder.predict(pairs)
```

- Mỗi cặp ra một điểm, sắp giảm dần.
- Đoạn trên là nhánh chạy cục bộ. Cấu hình đo gọi Qwen3-Reranker qua API (`_api_rerank`, dòng 84).
- API lỗi hoặc quá 8 giây thì tự chuyển sang cách chấm đơn giản theo luật, không sập lượt hỏi.

**Cái giá:** thêm khoảng 0,78 giây (trung vị). Cả khâu truy xuất tăng từ 0,27 lên 1,45 giây.

> **Thầy hỏi "đóng góp của riêng reranker là bao nhiêu?":** "Dạ nhóm chưa đo tách riêng từng cải tiến, con số 27,4 điểm phần trăm là đóng góp chung. Mỗi cải tiến đã có cờ bật tắt nên đo tách riêng là việc làm tiếp."

---

## 8. Ba lớp chống bịa

**Ý chính:** Chặn trước khi gọi LLM, ràng buộc trong lúc sinh, kiểm tra sau khi sinh.

```mermaid
flowchart LR
  A[4 đoạn] --> L1{Lớp 1<br/>Đủ căn cứ?}
  L1 -- không --> N[Từ chối + phòng ban]
  L1 -- đủ --> L2[Lớp 2<br/>Prompt: chỉ dùng 4 đoạn] --> L3{Lớp 3<br/>Có trích dẫn hợp lệ?}
  L3 -- không --> N
  L3 -- có --> O[Hiện nguồn, lưu]
```

**Ví dụ:** "Điểm chuẩn CNTT năm 2030?" vẫn tìm ra vài đoạn na ná, nhưng điểm thấp hơn ngưỡng nên từ chối luôn, không gọi LLM để trả lời.

**Lớp 1:** `backend/app/generation/confidence.py:157-167`

```python
checks = (
    ("bm25_norm", None if folded_path else thresholds.min_bm25_norm_score),
    ("vector", None if folded_path else thresholds.min_vector_score),
    ("rerank", thresholds.min_rerank_score),
)
for name, minimum in checks:
    ...
    if value is None or value < minimum:
        return ConfidenceDecision(False, f"below_{name}", signals)
```

Trượt một tín hiệu đang dùng là từ chối. Cấu hình trong quyển: điểm xếp hạng lại 0,885 và BM25 0,32, không dùng ngưỡng vector.

**Lớp 2:** `backend/app/generation/prompts.py:11` và `:33`: "chỉ sử dụng dữ kiện được nêu rõ trong ngữ cảnh tài liệu", "không tự tạo nguồn hoặc số citation".

**Lớp 3:** `backend/app/generation/answer_control.py:108`

```python
cited = {int(match.group(1)) for match in CITATION_RE.finditer(answer)}
if not cited & valid_ids:
    return NO_CONTEXT, True
return ANSWERED, False
```

Không có số [n] nào trỏ tới đoạn thật thì **thay cả câu trả lời** bằng thông báo không đủ căn cứ.

⚠️ **"100% có trích dẫn hợp lệ" không có nghĩa là 100% đúng.** Lớp 3 chỉ kiểm số [n] có trỏ tới đoạn thật, không kiểm nội dung câu có khớp đoạn. Độ khớp nội dung đo bằng faithfulness, đang là 0,893.

⚠️ **Câu ngoài kho bị chặn bởi lớp 1**, không phải bởi bước kiểm tra phạm vi. Bước phạm vi (`guardrails/scope.py`) chỉ chặn chèn lệnh, đòi dữ liệu cá nhân, giao dịch, nhờ viết code hoặc làm thơ.

⚠️ Từ chối đúng mới đạt **69,6% (16/23)**, chưa đạt mục tiêu 90%. Đừng nói "không bao giờ bịa".

> **Thầy hỏi "sao từ chối đúng thấp vậy?":** "Dạ ngưỡng được chọn với ràng buộc từ chối nhầm câu có đáp án không quá 5%, thực tế là 2,7%. Phần lọt qua vẫn còn prompt và kiểm trích dẫn phía sau. Hướng tới là hiệu chỉnh lại trên tập lớn hơn."

---

## 9. Bộ nhớ đệm, phiên bản và cache_epoch

**Ý chính:** Câu hỏi lặp lại được trả từ bộ nhớ đệm. Khi văn bản đổi, đệm bị hủy cùng lúc nên không trả câu cũ.

```mermaid
sequenceDiagram
  participant SV as Lượt hỏi của SV
  participant DB as CSDL
  participant AD as Admin
  SV->>DB: Đọc epoch = 5
  SV->>SV: Truy xuất, LLM sinh theo bản cũ
  AD->>DB: Bản mới hiệu lực, xóa đệm, epoch = 6
  SV->>DB: Định ghi đệm, thấy 5 khác 6
  DB-->>SV: Bỏ qua, không ghi
```

`cache_epoch` giống **số phiên bản của thực đơn**. M ghi món theo thực đơn số 5, đến lúc nộp thì quán đã đổi sang số 6, nên phiếu đó không được lưu lại dùng cho khách sau.

**Khóa đệm:** `backend/app/cache/answer_cache.py:34`

```python
raw = f"{normalized}\x1f{cohort.strip().upper()}\x1f{major.strip().upper()}"
return hashlib.sha256(raw.encode("utf-8")).hexdigest()
```

Khóa gồm câu hỏi, khóa học, ngành. Sinh viên D22 và D24 hỏi cùng câu học phí sẽ không dùng chung đệm.

**Đổi phiên bản:** `backend/app/db/repositories.py:579-600`, một lần commit ở `ingestion/pipeline.py:598`

```python
invalidate_cache_for_document_groups(session, [document.id])
...
    document.status = "active"
    ...
        if replaced is not None and replaced.status == "active":
            replaced.status = "superseded"
```

Hủy đệm, bật bản mới, tắt bản cũ cùng thành công hoặc cùng hoàn tác. Trong lúc bản mới đang xử lý, bản cũ vẫn phục vụ.

⚠️ Câu hỏi trong hội thoại **đã có lịch sử thì không đọc và không ghi đệm** (`routes.py:1883`). Muốn demo trúng đệm phải mở hội thoại mới và hỏi lại đúng câu.

⚠️ Quyển ghi lúc ghi đệm có khóa dòng ở chế độ chia sẻ. Trong code **chỉ có so sánh epoch**, không thấy lệnh khóa (`FOR SHARE`). Đừng nhắc tới khóa dòng nếu thầy không hỏi. Nếu bị hỏi thì nói thật.

⚠️ Trúng đệm mới đo một lượt: 2,8 giây so với 13,9 giây lần đầu, chưa đạt mục tiêu 1 giây.

> **Thầy hỏi "sao không dùng Redis?":** "Dạ vì nhóm cần hủy đệm trong cùng giao dịch với việc đổi văn bản. Đệm nằm cùng CSDL thì làm được điều đó. Tách ra Redis phải ghi hai nơi, dễ lệch."

---

## 10. CSDL và đăng nhập từ ứng dụng vỏ

**Ý chính:** Lần theo một câu trả lời sẽ ra tới văn bản gốc. Ứng dụng vỏ gửi danh tính **có chữ ký**, không gửi mã sinh viên trần.

```mermaid
flowchart LR
  U[users] --> C[conversations] --> M[messages] --> S[message_sources] --> K[chunks] --> D[documents] --> G[knowledge_groups]
  D -. supersedes_id .-> D
```

Đọc từ trái sang: ai hỏi, hỏi gì, dẫn đoạn nào, thuộc văn bản nào, phòng ban nào phụ trách. `supersedes_id` trỏ về bản cũ, tạo chuỗi phiên bản.

**Code chữ ký:** `backend/app/core/student_identity.py:33`

```python
payload = f"{normalize_student_code(student_code)}|{full_name.strip()}|{int(timestamp)}|{nonce}"
return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
```

Giống giấy có dấu mộc: sửa tên thì dấu không khớp. `timestamp` chống giấy quá hạn, `nonce` là mã dùng một lần để chống gửi lại. Khóa và ngành suy ra từ mã SV: `B21DCCN567` thành D21, CN.

⚠️ Quyển và slide ghi 14 bảng. Code hiện có thêm bảng `suggestion_answers` (câu trả lời chạy thử cho câu gợi ý), tức **15 bảng**. Bị hỏi thì nói "14 bảng theo thiết kế, thêm một bảng phụ cho câu gợi ý khi cài đặt".

⚠️ Bấm **câu hỏi gợi ý** có thể ra câu trả lời đã chạy thử sẵn, nên hiện rất nhanh. Đừng dùng nó để khoe tốc độ sinh.

> **Thầy hỏi "gõ mã SV người khác thì sao?":** "Dạ không vào được vì không có chữ ký hợp lệ. Đây là ứng dụng mô phỏng, khi tích hợp thật sẽ dùng cơ chế xác thực của trường."

---

## 11. Đọc các con số

**Ý chính:** hit và MRR chấm khâu **tìm**, faithfulness chấm khâu **trả lời**.

```mermaid
flowchart LR
  Q[Câu hỏi] --> R[Tìm đoạn] --> A[Trả lời]
  R -.- H[hit@1, hit@4, MRR]
  A -.- F[faithfulness<br/>relevancy]
```

- **hit@1:** 100 câu thì bao nhiêu câu có đoạn đúng đứng **đầu tiên**.
- **hit@4:** đoạn đúng nằm trong 4 đoạn đầu, tức LLM có cơ hội nhìn thấy.
- **MRR:** trung bình của 1/hạng. Ba câu có đoạn đúng ở hạng 1, 2, 4 thì MRR = (1 + 0,5 + 0,25) / 3 = 0,583. Càng gần 1 càng tốt.
- **Faithfulness:** các ý trong câu trả lời có được đoạn nguồn chứng minh không. Nó đo "bám nguồn", không đo "đúng tuyệt đối".
- **TTFT:** thời gian tới khi chữ đầu tiên hiện ra.

| Chỉ số | RAG cơ bản | Hệ thống | Ghi chú |
|---|---:|---:|---|
| hit@1 | 59,3% | **86,7%** | 113 câu có nhãn bằng chứng |
| hit@4 | 84,1% | 99,1% | không câu nào kém đi |
| MRR | 0,702 | 0,923 | |
| Faithfulness | 0,829 | 0,893 | 117 câu, mục tiêu 0,9 chưa đạt |
| Từ chối đúng | không đo | 69,6% | 23 câu, mục tiêu 90% chưa đạt |

**Code:** ghi TTFT ở chữ đầu tiên, trong `_iter_chat_stream_events`, `backend/app/api/routes.py`

```python
if ttft_ms is None:
    ttft_ms = turn.elapsed_ms()
```

⚠️ **Không nói "nhanh hơn Ami".** 3,04 giây so với 4,14 giây là trung vị trên 10 câu, trong đó 7 câu hệ thống mình **từ chối** nên nhanh. Ở 3 câu trả lời thật, mình chậm hơn ở 2 câu.

⚠️ Slide 10 ghi "152 câu" và "+27,4%". Nói đúng là: bộ 152 câu, chỉ số tìm kiếm tính trên **113 câu**; tăng 27,4 **điểm phần trăm**. "0 câu suy giảm" là xét ở hit@4.

⚠️ Mới đo trên **một tài liệu** (Sổ tay D26), câu hỏi do LLM sinh rồi nhóm kiểm bằng chứng. **Chưa đo:** đóng góp riêng từng cải tiến, tác dụng của gắn khóa/ngành, của câu nối tiếp, và chấm tay tỷ lệ đúng.

> **Thầy hỏi "số liệu này có đáng tin không?":** "Dạ hai cấu hình chạy cùng bộ câu hỏi, cùng mô hình nhúng, cùng LLM nên so sánh là công bằng. Giới hạn là mới một tài liệu và câu hỏi do LLM sinh, nên áp dụng thực tế có thể thấp hơn."

---

## Bảng thuật ngữ

| Từ | Hiểu một dòng |
|---|---|
| LLM | Mô hình viết câu trả lời, ở đây là GPT-4o-mini |
| RAG | Tìm tài liệu trước, trả lời theo tài liệu sau |
| Chunk (đoạn) | Mẩu văn bản nhỏ dùng để tìm |
| Embedding (nhúng) | Biến câu chữ thành dãy số biểu diễn nghĩa |
| Vector search | Tìm đoạn gần nghĩa nhất |
| HNSW | Chỉ mục giúp tìm vector nhanh, không phải so hết cả kho |
| BM25 | Chấm điểm theo từ trùng, từ hiếm được điểm cao |
| RRF | Gộp hai bảng xếp hạng theo thứ hạng |
| Cross-encoder / reranker | Mô hình đọc cùng lúc câu hỏi và đoạn để chấm lại |
| Parent-child | Tìm bằng đoạn con, trả lời bằng đoạn cha |
| Ngưỡng căn cứ | Điểm tối thiểu để được phép trả lời |
| Prompt injection | Câu cố lừa chatbot bỏ quy tắc |
| Ảo giác | LLM bịa thông tin nghe hợp lý |
| Cache epoch | Số đếm tăng mỗi lần hủy đệm của một nhóm tri thức |
| HMAC | Chữ ký tạo từ nội dung và khóa bí mật |
| Streaming | Chữ hiện dần thay vì chờ xong cả câu |
| WebView | Khung trình duyệt nằm trong ứng dụng di động |
| Ragas | Bộ công cụ dùng LLM để chấm chất lượng RAG |

---

## 10 câu tự kiểm tra

Che đáp án, nói thành tiếng, mỗi câu dưới 20 giây.

1. **Hai điểm tiêu biểu là gì?** Kiểm chứng được tới Điều/Khoản, thiếu căn cứ thì từ chối. Tìm đúng đoạn hơn RAG cơ bản, 59,3% lên 86,7%.
2. **Nhóm có huấn luyện AI không?** Không. Dùng mô hình có sẵn, nhóm làm luồng RAG và phần kiểm soát.
3. **Vì sao cần cả BM25 và vector?** Một bên bắt đúng chữ, một bên bắt đúng nghĩa.
4. **Vì sao gộp bằng hạng mà không cộng điểm?** Hai thang điểm khác nhau.
5. **Đoạn con và đoạn cha để làm gì?** Con để tìm, cha để trả lời.
6. **Câu không dấu xử lý thế nào?** LLM thêm dấu trước khi tìm kiếm (khi bật), dự phòng bằng chỉ mục BM25 bỏ dấu.
7. **Ba lớp chống bịa?** Ngưỡng căn cứ, prompt, kiểm trích dẫn.
8. **100% trích dẫn hợp lệ có phải 100% đúng?** Không. Nguồn có thật, còn độ bám nguồn là 0,893.
9. **Có nhanh hơn Ami không?** Chưa đủ căn cứ để kết luận, vì 7/10 câu đo là câu từ chối.
10. **Đổi văn bản mới thì câu trả lời cũ ra sao?** Hủy đệm, bật bản mới, tắt bản cũ trong một giao dịch.
