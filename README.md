# PTIT RAG Chatbot

PTIT RAG Chatbot là hệ thống hỏi đáp tiếng Việt dành cho sinh viên Học viện Công nghệ Bưu chính Viễn thông (PTIT). Hệ thống sử dụng kiến trúc Retrieval-Augmented Generation (RAG) để tìm kiếm thông tin trong tài liệu nội bộ, chọn các đoạn bằng chứng phù hợp và tạo câu trả lời có trích dẫn nguồn.

Thay vì để mô hình trả lời hoàn toàn từ kiến thức có sẵn, chatbot chỉ sinh câu trả lời dựa trên context được truy xuất từ kho tài liệu. Cách tiếp cận này giúp giảm hallucination, tăng khả năng kiểm chứng và phù hợp với các câu hỏi về quy chế, học phí, học phần, thi cử, thủ tục sinh viên và tốt nghiệp.

## Tính năng chính

- Hỏi đáp tiếng Việt trong phạm vi tài liệu PTIT.
- Nạp tài liệu Markdown và TXT, chia nhỏ theo cấu trúc tiêu đề.
- Parent-child chunking để vừa tìm kiếm chính xác vừa giữ đủ ngữ cảnh.
- Hybrid retrieval kết hợp vector search và BM25.
- Multi-query, Reciprocal Rank Fusion và reranking kết quả.
- Guardrail đầu vào chặn prompt injection và tác vụ cấm (viết code, sáng tác, dịch/tóm tắt, giải bài tập), nhận diện cả câu viết không dấu; câu ngoài phạm vi tài liệu do confidence gate và LLM từ chối.
- Confidence gate từ chối trả lời khi không tìm thấy bằng chứng đủ mạnh.
- Câu trả lời có citation tới tài liệu, mục, Điều, Khoản hoặc Điểm.
- Streaming câu trả lời trên giao diện web.
- Trang chat cho sinh viên (`/chat`, đăng nhập bằng mã sinh viên hoặc qua ứng dụng vỏ) và trang quản trị riêng (`/admin`) để quản lý tài liệu và cấu hình.
- Quản lý tài liệu trên trang quản trị: tải lên, xem trước, tải xuống và xóa.
- Parse tài liệu chạy nền: tải lên hoặc parse lại trả job ngay, có thanh tiến trình theo trang/pha và người dùng tiếp tục làm việc khác trong lúc chờ.
- Lưu lịch sử hội thoại theo tài khoản (xem trên mọi thiết bị) hoặc theo trình duyệt khi chưa đăng nhập, kèm thông tin debug retrieval.
- Đánh giá chất lượng bằng Ragas.

## Tech stack

| Thành phần | Công nghệ |
|---|---|
| Frontend | React 18, Vite 5, Lucide React |
| Backend API | Python 3.10+, FastAPI, Uvicorn, Pydantic |
| LLM | Đa provider: OpenAI (`gpt-4.1-mini`), Google Gemini, Azure OpenAI, Ollama cục bộ, OpenAI-Compatible (vLLM…) |
| Embedding | OpenAI `text-embedding-3-small`; hỗ trợ Voyage AI, Cohere, Google Gemini, Jina AI, máy chủ tương thích OpenAI (Mistral, Ollama, vLLM, HF TEI), Sentence Transformers hoặc hash embedding. Mô hình ít hơn 1536 chiều được đệm 0 cho vừa cột vector |
| Vector database | **`pgvector`** (Tích hợp trực tiếp trong PostgreSQL 16 với HNSW Index) |
| Keyword retrieval | BM25 với `rank-bm25` |
| Data storage & Migration | PostgreSQL 16 với `pgvector` (Production) / SQLite (Dev), SQLAlchemy 2.0, Alembic, Psycopg 3 |
| Reranking | Heuristic, CrossEncoder hoặc rerank API (Cohere, Jina, Voyage, Pinecone, Qwen DashScope, HF TEI, chuẩn Cohere `/rerank`) |
| Evaluation | Ragas, pytest |
| Deployment | Docker, Docker Compose, Nginx |

## Kiến trúc hệ thống

### Luồng nạp dữ liệu

```mermaid
flowchart LR
    A["Tài liệu PTIT<br/>Markdown / TXT"] --> B["Loader & Cleaner"]
    B --> C["Parent-child Chunking"]
    C --> D["Embedding"]
    D --> E[("PostgreSQL 16<br/>All-in-One: Metadata + pgvector HNSW")]
    C --> F["BM25 Index"]
```

- Tài liệu trong thư mục `data/` được đọc và làm sạch.
- Nội dung được chia thành parent chunk và child chunk, giữ metadata về tiêu đề và vị trí.
- Child chunk được embedding và lưu trực tiếp vào cột `embedding` (kiểu `vector(1536)`) trên bảng `chunks` trong PostgreSQL.
- Toàn bộ tài liệu, metadata, trích dẫn và vector embeddings được ghi trong một **transaction duy nhất** của PostgreSQL (đồng bộ tuyệt đối).

### Luồng xử lý câu hỏi

```mermaid
flowchart TD
    U["Người dùng"] --> UI["React Chat UI"]
    UI --> API["FastAPI"]
    API --> GR{"Security<br/>Guardrail"}

    GR -->|"Chèn lệnh / tác vụ cấm"| REFUSE["Câu từ chối cố định"]
    GR -->|"Hợp lệ"| QC["Sửa chính tả & dấu bằng LLM<br/>(tùy chọn)"]
    QC -->|"Câu đã sửa có chèn lệnh / tác vụ cấm"| REFUSE
    QC --> QR["Query Rewrite & Multi-query"]

    QR --> VS["Vector Search (pgvector HNSW)"]
    QR --> BM["BM25 Search"]
    VS --> RRF["Reciprocal Rank Fusion"]
    BM --> RRF
    RRF --> RR["Reranker"]
    RR --> PC["Khôi phục Parent Context"]
    PC --> CF{"Confidence Gate"}

    CF -->|"Context yếu"| NOCTX["Không tìm thấy thông tin"]
    CF -->|"Context đủ mạnh"| LLM["LLM sinh câu trả lời<br/>theo System Prompt"]
    LLM --> CIT["Chuẩn hóa Citation"]
    CIT --> API
    API -->|"NDJSON Streaming"| UI

    API --> DB[("PostgreSQL<br/>Hội thoại, Tin nhắn, Trích dẫn")]
```

Quy trình chính:

1. Guardrail chặn prompt injection và tác vụ cấm theo danh sách mẫu (so khớp cả bản không dấu khi câu hỏi viết không dấu). Guardrail không lọc theo từ khóa chủ đề.
2. Câu hỏi hợp lệ được chuẩn hóa và tạo nhiều truy vấn tìm kiếm. Khi bật `QUERY_CORRECTION_ENABLED`, câu hỏi được LLM sửa chính tả và dấu trước (xem [Sửa chính tả câu hỏi bằng LLM](#sửa-chính-tả-câu-hỏi-bằng-llm)); câu đã sửa phải qua guardrail lần nữa. Khi bật `QUERY_DECOMPOSITION_ENABLED`, câu nhiều ý được tách thành các truy vấn con (xem [Tách câu hỏi nhiều ý](#tách-câu-hỏi-nhiều-ý)).
3. Vector search và BM25 chạy song song trên kho tài liệu.
4. Kết quả được hợp nhất bằng RRF và sắp xếp lại bằng reranker.
5. Confidence gate kiểm tra độ mạnh của context; câu ngoài phạm vi tài liệu dừng ở đây với câu "không tìm thấy thông tin".
6. LLM chỉ sử dụng context được cung cấp để trả lời.
7. Citation được kiểm tra, chuẩn hóa và trả về giao diện theo dạng streaming.

### Sửa chính tả câu hỏi bằng LLM

Kho tài liệu viết tiếng Việt có dấu, còn sinh viên hay gõ không dấu, sai dấu thanh, sót phím Telex (`hocj phis`), gõ nhầm ký tự hoặc dính chữ (`hocphi`). BM25 và vector nhận nguyên câu sai nên confidence gate từ chối gần hết các câu này. Bước sửa câu (`backend/app/generation/query_corrector.py`) chạy trước rewrite theo luật:

- Cờ `QUERY_CORRECTION_ENABLED` (mặc định `false`; đổi ở tab "Chatbot" của màn Cấu hình, lưu trong `app_config_overrides`). Khi bật, **mọi câu có chữ cái** được gửi LLM đúng một lần, không có luật đoán câu nào sai; câu đã đúng thì LLM trả nguyên văn. Chuỗi chỉ có số/ký hiệu không gọi LLM.
- Prompt chỉ cho sửa chính tả, dấu thanh, dấu câu, lỗi gõ; giữ nguyên ý, thứ tự từ, số, mã môn, tên riêng, từ viết tắt; coi câu hỏi là dữ liệu. `temperature=0`, `max_tokens` theo độ dài câu; mức suy luận theo [mô hình xử lý truy vấn](#mô-hình-xử-lý-truy-vấn).
- **Kiểm tra đầu ra**: đầu ra LLM chỉ được dùng khi đủ cả ba điều kiện, không thì giữ câu gốc:
  1. Khoảng cách Levenshtein giữa hai khóa so sánh (NFC, viết thường, bỏ dấu, bỏ dấu câu và khoảng trắng) ≤ `max(3, 20% độ dài khóa câu gốc)`;
  2. Chữ có chữ số hoặc viết hoa toàn bộ từ 2 ký tự (`INT1340`, `QLDT`, `K2024`) còn nguyên văn;
  3. Đầu ra khác rỗng, một dòng, không dài quá 2 lần câu gốc.
  Nhờ vậy LLM sửa được lỗi gõ nhưng không viết lại câu, trả lời thay, chèn chỉ dẫn hay mở rộng viết tắt trong câu ngắn (`ktx o dau` → `ký túc xá ở đâu` bị bỏ).
- **Guardrail hai lần**: câu đã sửa đi qua `check_scope` lần nữa; bị chặn thì trả câu từ chối cố định như câu gốc bị chặn (`retrieval_debug.guardrail.stage = "corrected"`).
- Câu đã sửa chỉ dùng cho truy xuất; câu trả lời vẫn sinh từ câu hỏi gốc. Sự kiện stream `query_rewrite` và `retrieval_debug` có thêm `query_corrected`, `corrected_query`, `correction_reason`.
- **Đường dự phòng**: LLM chưa cấu hình, lỗi, hết budget thời gian của lượt (`LLMBudget.optional_step`) hoặc đầu ra không đạt kiểm tra → dùng câu gốc như khi tắt cờ (câu sai vẫn có thể bị gate từ chối).
- Đánh đổi: khi bật, mọi câu thêm một lần gọi LLM. Số đo trên bộ có dấu, bỏ dấu và lỗi gõ ở `documents/rag-eval/query-correction/`; đo lại bằng `python -m evaluation.confidence --set query_correction_enabled=true --perturb typo --seed 20261121` (từ `backend/`).

### Tách câu hỏi nhiều ý

Câu ghép nhiều ý (so sánh hai thứ, multi-hop, "điều kiện X thì hệ quả Y là gì") làm hỏng truy xuất: đa truy vấn chỉ diễn đạt lại cả câu theo một ý, và reranker chấm trên câu ghép nên một ý chiếm hết `top_k`. Bộ phân rã (`backend/app/generation/query_decomposer.py`) tách câu thành tối đa `QUERY_DECOMPOSITION_MAX_QUERIES` truy vấn con để mỗi ý được tìm và xếp hạng riêng.

- Cờ `QUERY_DECOMPOSITION_ENABLED` (mặc định `false`; công tắc "Tách câu hỏi nhiều ý" ở tab "Chatbot", lưu trong `app_config_overrides`). Tắt cờ thì pipeline và chuỗi 5 bước (`guardrail`, `query_rewrite`, `multi_query`, `retrieve`, `rerank`) giữ nguyên như trước.
- `QUERY_DECOMPOSITION_MAX_QUERIES` (mặc định `3`, chỉnh `2..5`) chỉnh ở thẻ "Truy vấn" của tab "Tham số" (cùng `MULTI_QUERY_COUNT`), tức khối `retrieval` của `/api/config`.
- Dùng chung [mô hình xử lý truy vấn](#mô-hình-xử-lý-truy-vấn) và mức suy luận; là bước tùy chọn nên tôn trọng `LLMBudget.optional_step`.
- **Câu đơn ý không tách**: đầu ra phải có ít nhất hai truy vấn con khác câu gốc, nếu không trả `decomposed=false` với `reason="single_intent"` và chạy đa truy vấn như thường. LLM lỗi, chưa cấu hình, hết budget hay trả đầu ra quá dài/cụt thì dùng nguyên câu (`llm_error`, `not_configured`, `skipped_budget`, `invalid_output`).
- **Khi câu được tách** (`decomposed=true`, từ 2 ý trở lên): bỏ qua đa truy vấn cho lượt đó; mỗi truy vấn con truy xuất ứng viên thu gọn `max(top_k, ceil(candidate_count / N))`, lọc prompt injection, rerank riêng bằng chính truy vấn con đó (chạy song song khi reranker là API) rồi trộn round-robin khử trùng lặp vào `top_k`. Chunk trùng nhiều ý giữ giá trị `max` của mọi loại điểm để confidence gate không bị hạ thấp giả tạo.
- Stream có thêm sự kiện `query_decomposition` (`{"decomposed", "sub_queries", "reason"}`); bước `multi_query` vẫn phát kèm `skipped_by_decomposition: true`. `retrieval_debug` ghi `query_decomposed`, `sub_queries`, `decomposition_reason`. Chat UI chỉ hiện "Chia thành N ý tìm kiếm" khi câu thực sự được tách.
- **Đánh giá**: `evaluation.benchmark` đo độ trễ riêng bước `query_decomposition` và tổng hợp số câu được tách; `evaluation.retrieval --mode full` chạy cùng pipeline phân rã; `config` trong báo cáo ghi hai cờ. Đo trên `ptit_d26_v2` (152 câu): `python -m evaluation.benchmark retrieval --set query_decomposition_enabled=true` (từ `backend/`) rồi so với lần chạy tắt cờ — `all_groups@4` của `multi_hop`/`aggregation` là chỉ số chính. Đánh đổi: mỗi câu thêm một lần gọi LLM và rerank nhiều truy vấn con.

### Mô hình xử lý truy vấn

Các bước LLM trước truy xuất (sửa câu `QUERY_CORRECTION_ENABLED`, viết lại truy vấn `QUERY_REWRITE_USE_LLM`, phân rã câu hỏi `QUERY_DECOMPOSITION_ENABLED`, multi-query `MULTI_QUERY_USE_LLM`) dùng chung một "mô hình xử lý truy vấn", tách khỏi model sinh câu trả lời. Bật/tắt từng bước (cùng `MULTI_QUERY_ENABLED`) ở tab "Chatbot" của màn Cấu hình, tức khối `experiment` của `PUT /api/config`; khối `retrieval` vẫn nhận các khoá này để tương thích.

- **Chọn mô hình**: trang admin "Mô hình", thẻ "Mô hình xử lý truy vấn", chọn một hồ sơ LLM có sẵn. Không chọn thì dùng model chat. Nên chọn model nhỏ, nhanh, không suy luận: các bước này ngắn và đặt `max_tokens` thấp (rewrite 100, multi-query 180, phân rã 220). Trường của hồ sơ được chép vào `settings.query_llm_*` và lưu trong `app_config_overrides` (khoá mã hoá); sửa hồ sơ thì áp lại ngay, hồ sơ đang được chọn không xoá được. API: `POST /api/model-profiles/query-llm` với `{"profile_id": ..., "reasoning_effort": ...}`.
- **Mức suy luận**: `QUERY_LLM_REASONING_EFFORT` (mặc định `none`; đổi trên cùng thẻ) áp cho mọi bước truy vấn, dù dùng model riêng hay model chat. Model suy luận như `qwen3.8-27b` dùng hết `max_tokens` cho phần suy luận thì trả rỗng và bước đó lặng lẽ về rule-based; `none` tránh lỗi này. Với provider OpenAI-compatible, `none` gửi thêm `chat_template_kwargs.enable_thinking=false` cho model chạy sau vLLM/SGLang; Gemini 2.5 dùng `thinkingBudget=0`. Model trả 400/422 vì tham số này thì gọi lại không kèm nó, và lần sau không gửi nữa.
- Báo cáo evaluation ghi `query_llm_profile_id`, `query_llm_provider`, `query_llm_model`, `query_llm_reasoning_effort` trong `config` (provider/model trống = model chat).

## Cấu trúc dự án

```text
PTIT Chatbot/
├── backend/
│   ├── alembic/          # Alembic schema migrations
│   │   ├── versions/     # Các revision migration (0001_initial_schema...)
│   │   └── env.py        # Cấu hình dynamic DB URL và metadata
│   ├── alembic.ini       # File cấu hình Alembic
│   ├── app/
│   │   ├── api/          # API routes và request/response schema
│   │   ├── core/         # Cấu hình hệ thống & connection pooling
│   │   ├── db/           # PostgreSQL/SQLAlchemy models, repositories, session
│   │   ├── embeddings/   # Các embedding provider
│   │   ├── generation/   # RAG chain, prompt, LLM và citation
│   │   ├── guardrails/   # Danh sách chặn prompt injection và tác vụ cấm
│   │   ├── ingestion/    # Đọc, làm sạch và chia tài liệu
│   │   ├── parsers/      # Interface, registry, text, Docling và LlamaParse parser
│   │   ├── retrieval/    # BM25, hybrid retrieval, RRF và reranker
│   │   └── vectordb/     # ChromaDB adapter
│   ├── evaluation/       # Đánh giá retrieval, confidence, Ragas, benchmark
│   ├── scripts/          # Ingest, data migration và script vận hành
│   └── tests/            # Unit test, integration test và evaluation dataset
├── data/                 # Tài liệu PTIT
├── frontend/             # React/Vite web application
├── docker-compose.yml    # Compose orchestration (PostgreSQL, Backend, Frontend)
├── .env.example          # Biến môi trường cần đặt để chạy (đầy đủ: docs/configuration.md)
└── README.md
```

## Cách chạy dự án

### Yêu cầu

- Python 3.10 trở lên.
- Node.js 18 trở lên.
- npm.
- API key của nhà cung cấp LLM/embedding (nhập trên trang quản trị), và OpenAI API key nếu chạy đánh giá Ragas mặc định.
- Docker Desktop nếu chạy bằng Docker Compose.

### 1. Cấu hình môi trường

Tại thư mục gốc:

```powershell
Copy-Item .env.example .env
```

Điền trong `.env` tối thiểu `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_SESSION_SECRET`, `USER_SESSION_SECRET` và `CONFIG_ENCRYPTION_KEY` (lệnh sinh khoá có sẵn trong file). Sau khi chạy hệ thống, đăng nhập `/admin` và chọn LLM, mô hình nhúng, reranker cùng API key ở trang **Mô hình**; khoá được mã hoá bằng `CONFIG_ENCRYPTION_KEY` và lưu trong PostgreSQL. Khi chưa cấu hình LLM, câu trả lời chỉ trích các đoạn tìm được.

Không dùng trang quản trị thì có thể đặt LLM bằng biến môi trường, ví dụ:

```env
LLM_PROVIDER=openai            # openai | gemini | azure | openai_compatible
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-4.1-mini
```

Biến cho Gemini, Azure, máy chủ tương thích OpenAI (Ollama, vLLM, LocalAI) và `OLLAMA_BASE_URL` của hồ sơ "Ollama (cục bộ)" nằm trong [`docs/configuration.md`](docs/configuration.md#llm-model-chat).

`.env.example` chỉ giữ biến cần đặt để chạy. Mọi biến khác (retrieval, reranker, chunking, parser, giới hạn chat, Ragas, …) đã có mặc định trong `backend/app/core/config.py` và được mô tả trong [`docs/configuration.md`](docs/configuration.md); giá trị admin lưu trên trang Cấu hình đè lên `.env`. Tham số số của RAG (số đoạn, trọng số hybrid, reranker, ngưỡng confidence gate, thời hạn LLM, lịch sử hội thoại, …) chỉnh ở tab "Tham số" (`/admin/config/tuning`); cột **Admin** của `docs/configuration.md` ghi tab của từng biến. Dọn `.env` cũ bằng `python -m scripts.materialize_env_overrides` (xem [Dọn `.env` cũ](docs/configuration.md#dọn-env-cũ)).

### 2. Chạy backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,docling]"
python -m scripts.ingest
uvicorn app.main:app --reload --port 8000
```

Tài liệu hỗ trợ: `.md`, `.txt`, `.pdf`, `.docx`. File PDF/DOCX được [Docling](https://github.com/docling-project/docling) chuyển sang Markdown (giữ heading và bảng), kết quả cache tại `backend/storage/converted/` theo hash nội dung file, nên chỉ chuyển đổi lại khi file thay đổi. Lần chạy đầu Docling sẽ tải model layout/bảng từ HuggingFace. PDF scan không có lớp text cần bật `DOCLING_OCR_ENABLED=true`. File `.doc` (Word 97-2003) chưa được hỗ trợ, hãy lưu lại dưới dạng `.docx`.

#### Hai bước: parse và chia đoạn

Ingest tách thành hai bước để có thể kiểm tra, sửa Markdown và chia đoạn lại mà không phải parse lại:

1. **Parse**: parser (+ chuẩn hóa heading) tạo Markdown và lưu vào `documents.parsed_text`; tài liệu chuyển trạng thái `parsed`. Các đoạn cũ (nếu có) vẫn phục vụ hỏi đáp cho tới khi chia đoạn lại. Parse lại ra đúng nội dung cũ thì tài liệu giữ `active`.
2. **Chia đoạn**: đọc `parsed_text`, chia đoạn, tạo embeddings rồi thay toàn bộ đoạn của tài liệu trong một transaction; trạng thái chuyển `active`. Bước này không đọc file gốc hay gọi parser. Nếu Markdown bị parse lại/sửa trong lúc đang chia đoạn, API trả 409 và giữ nguyên các đoạn cũ.

Mỗi vector được lưu kèm chữ ký mô hình đã tạo nó (`chunks.embedding_signature` = `provider:model:số chiều`, thêm `@base_url` với máy chủ tương thích OpenAI). Chọn mô hình nhúng khác trong **Cài đặt → Mô hình** có hiệu lực ngay. Sau đó các đoạn có vector của mô hình cũ, hoặc chưa có vector, được tính là **cần nhúng lại**. Chúng bị bỏ khỏi tìm kiếm vector (vẫn tìm được bằng BM25) cho tới khi admin bấm **Nhúng**. Có nút nhúng cho cả dataset, cho từng tài liệu và **Nhúng lại toàn bộ** ở danh sách dataset hoặc trang Mô hình. Bước nhúng chỉ tạo lại vector cho đoạn hiện có, không parse hay chia đoạn lại. Nó chạy thành job nền `kind=embed` (cùng `GET /api/parse-jobs`) và ghi từng lô 64 đoạn. Đoạn bị chia đoạn lại trong lúc job chạy được bỏ qua. Lần khởi động đầu sau migration `0009`, vector cũ chưa có chữ ký được gán chữ ký của mô hình đang chạy.

Upload (`POST /api/documents`) **chỉ parse** và dừng ở `parsed`: mở tài liệu, kiểm tra bản Markdown rồi bấm **Chia đoạn**. Upload được kiểm tra định dạng/dung lượng và ghi vào vùng tạm ngoài `DOCUMENTS_PATH` trước khi trả response; sau đó parse chạy nền. File nguồn chỉ được publish vào kho và ghi DB khi parse thành công; nếu conversion hoặc transaction PostgreSQL thất bại, file cũ và dữ liệu đã lưu được giữ nguyên.

Parse lại (`POST /api/documents/{id}/parse`) và parse upload đều chạy trong **một worker nền tuần tự**. API trả `202` kèm job ngay thay vì chờ Docling/LlamaParse, nên giao diện không bị khóa khi PDF lớn đang xử lý. Trạng thái job được đọc qua `GET /api/parse-jobs`; giao diện poll khi còn job `queued`/`running`, hiển thị banner và spinner riêng cho tài liệu đang parse, tự tải lại danh sách/chi tiết khi xong. Chỉ thao tác ghi trên đúng tài liệu đang parse bị khóa; tài liệu khác vẫn xem, parse, chia đoạn hoặc sửa Markdown được. Job trả thêm `progress` (0–100) và `progress_message`: Docling báo theo số trang đã xử lý, LlamaParse báo theo pha/thời gian chờ (cloud không trả bộ đếm trang), parser text báo theo pha. Giao diện hiển thị thanh tiến trình ở banner job nền, cột trạng thái của bảng và màn chi tiết. Job state nằm trong bộ nhớ process: restart backend làm mất báo cáo tiến độ (job đang chạy không tiếp tục), nhưng `parsed_text`/chunk đã commit vẫn còn. Cấu hình hiện tại chạy một uvicorn worker; nếu chạy nhiều worker, mỗi process có hàng đợi riêng và client phải đọc trạng thái từ process đã nhận job. Bước chia đoạn và nạp lại toàn bộ vẫn chạy đồng bộ.

Khi parser đọc sai, nút **Sửa Markdown** (ở từng dòng trong danh sách tài liệu và trên trang chi tiết) mở màn ba cột để đối chiếu: **bản gốc** (PDF/DOCX/MD/TXT, cuộn riêng), **Markdown thô** (nơi sửa) và **bản render** (cuộn đồng bộ với Markdown thô); có thể bật/tắt từng cột. Lưu chỉ ghi `parsed_text` (đánh dấu `metadata.markdown_edited`) và đưa tài liệu về `parsed`; kho tri thức dùng bản mới sau khi bấm Chia đoạn. **Nạp lại toàn bộ** và `--stage parse` giữ nguyên bản sửa tay; **Parse lại** một tài liệu thì ghi đè bản sửa tay (giao diện cảnh báo trước).

| API | Bước |
| --- | --- |
| `POST /api/documents` (form: `file`, `dataset_id`, `parser_name?`) | Tải lên vào dataset chỉ định (bắt buộc; thiếu → 422, không tồn tại → 404) + đưa parse vào hàng đợi; trả `202` kèm job (`ParseJobItem.dataset_id`) |
| `POST /api/documents/{id}/parse?parser_name=` | Đưa parse lại một tài liệu vào hàng đợi; trả `202` kèm job |
| `GET /api/parse-jobs?document_id=&dataset_id=&active_only=&limit=` | Danh sách job, mới nhất trước |
| `GET /api/parse-jobs/{job_id}` | Trạng thái, `progress`/`progress_message`, thời điểm, lỗi/kết quả của một job |
| `GET` / `PUT /api/documents/{id}/markdown` | Đọc / lưu Markdown sửa tay (`PUT` nhận `base_hash` để tránh ghi đè thay đổi của người khác, lệch thì 409) |
| `POST /api/documents/{id}/chunk` | Chia đoạn + embed một tài liệu |
| `GET /api/documents?dataset_id=` | Danh sách (lọc theo dataset khi có tham số; không tham số trả mọi tài liệu như cũ); `DocumentItem.dataset_id` |
| `POST /api/documents/move` (`{document_ids[1..500], dataset_id}`) | Chuyển tài liệu sang dataset khác, giữ nguyên id/chunk/embedding; trùng tên ở đích → 409 |
| `GET /api/datasets` | Danh sách dataset kèm thống kê (`document_count`, `chunk_count`, `pending_count`, `stale_document_count`, `stale_chunk_count`, `size_bytes`), sắp theo tên |
| `POST /api/datasets` (`{name[1..100], description?}`) | Tạo dataset; trùng tên (không phân biệt hoa/thường) → 409 |
| `GET /api/datasets/{id}` | Chi tiết dataset kèm thống kê |
| `PATCH /api/datasets/{id}` (`{name?, description?, enabled?, clear_description?}`) | Sửa tên/mô tả/bật-tắt; trùng tên → 409 |
| `DELETE /api/datasets/{id}` | Xóa dataset + tài liệu/chunk/file nguồn; còn job parse → 409 |
| `POST /api/datasets/{id}/chunk` | Chia đoạn lại toàn bộ dataset |
| `POST /api/datasets/{id}/parse` | Parse lại toàn bộ dataset (job nền, bỏ qua Markdown sửa tay) |
| `POST /api/datasets/{id}/embed?all=` | Nhúng lại vector của dataset (job nền `embed`); mặc định chỉ đoạn cần nhúng, `all=true` nhúng mọi đoạn |
| `POST /api/documents/{id}/embed?all=` | Nhúng lại vector của một tài liệu (job nền); tài liệu chưa có đoạn → 409 |
| `POST /api/embeddings/reembed?all=` | Nhúng lại toàn kho (job nền); embedder chưa sẵn sàng → 503, trùng phạm vi đang chạy → 409 |
| `GET /api/embeddings/status` | Mô hình nhúng đang chạy và `total_chunks`, `stale_chunks`, `stale_documents` (đoạn/tài liệu cần nhúng lại) |
| `POST /api/retrieval/test` (`{query, top_k, dataset_ids?}`) | Thử retrieval, lọc theo dataset khi có `dataset_ids` |
| `POST /api/ingest/chunk` | Chia đoạn lại mọi tài liệu từ Markdown đã lưu, ví dụ sau khi đổi `CHUNK_SIZE`; trả thêm `skipped` |
| `POST /api/ingest` | Nạp lại toàn bộ: parse + chia đoạn mọi file trong `DOCUMENTS_PATH` (đồng bộ, giữ `dataset_id` + `id`) |

Màn **Dataset** của admin gồm hai cấp: `#documents` liệt kê các dataset (thẻ có tên, mô tả, thống kê, trạng thái bật/tắt, cảnh báo chờ chia đoạn) và `#documents/<datasetId>` hiển thị tài liệu trong dataset đó. File tải lên mới nằm ở `DOCUMENTS_PATH/datasets/<dataset_id>/<tên>` (cùng tên ở hai dataset khác nhau cùng tồn tại; cùng tên trong cùng dataset thay thế bản cũ). Không có dataset mặc định: DB mới không có dataset nào, admin phải tạo dataset trước khi tải tài liệu lên, và mọi dataset đều đổi tên/tắt/xóa được (dòng `default` “Mặc định” từ bản cũ, nếu còn, cũng chỉ là dataset thường). Khi nạp lại toàn kho (`POST /api/ingest`, `scripts.ingest`), tài liệu đã có trong DB giữ dataset của nó (kể cả file cũ ở gốc `data/`, `data/raw`, `data/processed`); file mới chỉ được nhận khi nằm dưới `datasets/<dataset_id>/` của một dataset đang tồn tại, còn lại bị bỏ qua và ghi log. Chỉ chunk thuộc dataset đang bật được dùng khi trả lời; tắt hết thì chatbot báo không có nguồn. ID tài liệu mới là uuid (không suy từ đường dẫn) và ID chunk suy từ `document_id`, nên chuyển dataset không phải parse/nhúng lại.

Tài liệu được index trước migration `0004_document_parsed_text` chưa có `parsed_text`: vẫn xem và hỏi đáp bình thường, nhưng phải parse lại (hoặc Nạp lại toàn bộ một lần) trước khi chia đoạn riêng hoặc sửa Markdown; `POST /api/ingest/chunk` bỏ qua và báo số tài liệu này.

Rebuild toàn bộ chỉ thay knowledge base sau khi mọi tài liệu có định dạng hỗ trợ đã đọc thành công và có nội dung. Nếu một file lỗi hoặc rỗng, rebuild dừng và giữ nguyên dữ liệu đã index; `POST /api/ingest` trả HTTP 422 kèm tên file cần xử lý. Chuẩn hóa bảng chỉ rút gọn khoảng trắng, giữ nguyên các ô có giá trị giống nhau.

Parser nằm riêng trong `backend/app/parsers/`: `base.py` định nghĩa interface `DocumentParser` và lỗi `DocumentParseError`, `registry.py` chọn implementation theo định dạng hoặc tên, `text.py` đọc MD/TXT, `docling.py` parse PDF/DOCX và quản lý cache. Bước parse chỉ gọi `read_document_text()` để nhận text/Markdown và lưu vào `documents.parsed_text`; bước chia đoạn đọc lại bản đã lưu để chunking, embedding và lưu dữ liệu.

Để thêm parser, implement `name`, `extensions` (các suffix chữ thường dạng `.pdf`) và `parse(path, *, convert=True) -> str | None`, rồi đăng ký instance trong `app/parsers/__init__.py`. Loader và upload lấy danh sách định dạng từ registry; các định dạng binary mới được parser tự kiểm tra nội dung. Với `convert=False`, parser chỉ đọc trực tiếp hoặc dùng cache, không chạy conversion nặng.

```python
from app.parsers import read_document_text, registry

registry.register(MyPdfParser())  # Giữ parser mặc định hiện có cho các suffix trùng.
text = read_document_text(path, parser_name="my_pdf")
# Khi đăng ký, thêm default=True nếu muốn parser mới trở thành mặc định.
```

Upload dùng parser mặc định theo định dạng (hoặc parser chọn trong modal khi có nhiều lựa chọn); sau đó có thể parse lại một tài liệu bằng parser khác trong giao diện quản lý tài liệu (`GET /api/documents/{id}/parsers`, `POST /api/documents/{id}/parse?parser_name=...`). Parser đã dùng được lưu trong `documents.metadata.parser`, nên màn xem tài liệu, preview và rebuild toàn bộ tiếp tục đọc tài liệu đó bằng đúng parser này; nếu parser không còn được đăng ký thì dùng parser mặc định và ghi cảnh báo. `app.ingestion.converters` giữ các public import cũ để tương thích, còn parser mới được triển khai trong `app.parsers`.

Docling chạy nhanh hơn nhiều trên GPU NVIDIA. `pip install` mặc định có thể kéo torch bản CPU, khi đó cài lại torch bản CUDA (chọn bản cu khớp driver, xem `nvidia-smi`), rồi kiểm tra bằng `python -c "import torch; print(torch.cuda.is_available())"`:

```powershell
pip install --force-reinstall --no-deps torch torchvision --index-url https://download.pytorch.org/whl/cu130
```

`DOCLING_DEVICE=auto` (mặc định) tự dùng GPU khi có; đặt `cpu` để ép chạy CPU.

### LlamaParse (tùy chọn)

[LlamaParse](https://developers.llamaindex.ai/llamaparse/) là parser PDF/DOCX chạy trên cloud của LlamaIndex, dùng **bên cạnh** Docling cho các file Docling xử lý chưa tốt (file scan, bảng phức tạp, watermark). Docling vẫn là parser mặc định; LlamaParse chỉ xuất hiện trong danh sách parser khi được bật:

```powershell
pip install -e ".[llamaparse]"
```

```env
LLAMAPARSE_ENABLED=true
LLAMA_CLOUD_API_KEY=llx-...
LLAMAPARSE_TIER=cost_effective   # tier mặc định: fast | cost_effective | agentic | agentic_plus
```

- Mở tài liệu trong giao diện, chọn parse lại bằng **LlamaParse** rồi chọn một trong bốn chế độ (tier) `fast`, `cost_effective`, `agentic`, `agentic_plus`; `LLAMAPARSE_TIER` chỉ là lựa chọn mặc định. File được tải lên LlamaCloud và tính credit theo trang (tham khảo bảng giá: fast 1, cost_effective 3, agentic 10, agentic_plus 45 credit/trang).
- Tier đã chọn được lưu cùng parser của tài liệu dưới dạng `llamaparse:<tier>` (API nhận cùng định dạng ở `parser_name`), nên xem lại, rebuild và parse lại hàng loạt dùng đúng tier đó. Giá trị `llamaparse` không kèm tier đi theo `LLAMAPARSE_TIER`.
- Markdown được cache tại `backend/storage/converted/llamaparse/` theo hash file + tier + version + ngôn ngữ; xem lại tài liệu hoặc rebuild không gọi API lại trừ khi file hoặc cấu hình đổi.
- Lỗi key (401), hết credit (402), giới hạn tần suất (429), timeout (`LLAMAPARSE_TIMEOUT_SECONDS`, mặc định 900 giây) được ghi vào job `failed` với thông báo rõ ràng; tài liệu cũ không bị thay đổi. SDK tự retry lỗi tạm thời (`LLAMAPARSE_MAX_RETRIES`).
- Dùng region EU: đặt `LLAMAPARSE_BASE_URL` theo hướng dẫn của LlamaCloud.

Backend:

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/health`

Có thể nạp tài liệu mới trực tiếp trên màn **Dataset** của trang quản trị (`/admin`), hoặc khi file trong `data/` thay đổi thì chạy lại:

```powershell
cd backend
python -m scripts.ingest                 # parse + chia đoạn toàn bộ (mặc định, --stage all)
python -m scripts.ingest --stage parse   # chỉ parse và lưu Markdown, giữ nguyên các đoạn hiện có
python -m scripts.ingest --stage chunk   # chia đoạn lại từ Markdown đã lưu, không parse lại
```

### 3. Chạy frontend

Mở terminal mới:

```powershell
cd frontend
npm install
npm run dev
```

Giao diện chạy tại `http://localhost:5173`:

| Đường dẫn | Trang |
|---|---|
| `/` | Trang giới thiệu (landing): tính năng, cách hoạt động, lưu ý giới hạn, nút vào chat/đăng nhập/đăng ký |
| `/chat` | Trang chat; khách dùng được ngay, đã đăng nhập thì lịch sử theo tài khoản |
| `/login`, `/register` | Đăng nhập (chung cho sinh viên và quản trị), đăng ký tài khoản người dùng (nhận `?next=/duong-dan-noi-bo`, mặc định `/chat`) — xem mục 4, 5 |
| `/admin` | Trang quản trị — xem mục 4 |

Trang landing và trang chat có chuyển động, tự viết, không thêm thư viện. Landing: tiêu đề hiện theo từng từ, thẻ tính năng lật 3D khi cuộn và nghiêng theo chuột, vòng chủ đề xoay theo cuộn, thanh điều hướng thu gọn/ẩn khi cuộn. Chat: các khối xuất hiện so le khi vào trang, thẻ gợi ý nghiêng theo chuột, câu hỏi/câu trả lời trượt vào, nguồn trích dẫn hiện lần lượt, avatar và viền khung nhập chạy sáng khi đang trả lời. Chuyển giữa các trang qua pixel transition (lưới ô phủ dần rồi tan ở trang đích). Mã nằm ở `frontend/src/lib/motion/` (dùng chung), `frontend/src/landing/motion/`, `frontend/src/styles/{motion,landing-motion,chat-motion}.css`. Trình duyệt bật "giảm chuyển động" (`prefers-reduced-motion`) thì trang hiển thị tĩnh và chuyển trang ngay.

Đường dẫn lạ mở trang landing. Link cũ của app chat ở `/` (`/#chat`, `/#settings/appearance`) tự chuyển sang `/chat`; link cũ `#documents`, `#config`, `#models`, `#settings/...` chuyển sang `/admin`. Mỗi trang là một chunk tải riêng: landing và trang tài khoản không tải mã chat (render Markdown) hay mã quản trị. Khi tự triển khai sau web server khác, cấu hình fallback SPA cho mọi đường dẫn trên về `index.html` (như `try_files` trong `frontend/nginx.conf`).

Frontend gọi API qua đường dẫn tương đối `/api`; proxy của Vite chuyển tiếp tới `http://localhost:8000` (đổi đích bằng biến `VITE_PROXY_TARGET`). Nhờ cùng origin, trình duyệt luôn gửi cookie phiên chat và phiên admin. Chỉ đặt `VITE_API_BASE_URL` trong `frontend/.env.local` khi buộc phải gọi thẳng backend ở địa chỉ khác; khi đó frontend và backend phải cùng site (ví dụ cùng `localhost`, không trộn `localhost` với `127.0.0.1`) và origin của frontend phải có trong `CORS_ORIGINS`, nếu không đăng nhập admin và lịch sử chat sẽ không hoạt động.

Kiểm tra JS tải ban đầu của từng trang (build lại `dist/`, liệt kê chunk và tổng gzip): landing/đăng nhập/đăng ký không chứa mã chat (`ChatView`, `markdown-it`, `dompurify`) hay mã quản trị; trang chat không chứa mã quản trị và không vượt mức gzip đo sau FE-06:

```powershell
npm run check:bundle
```

### 4. Tài khoản quản trị (`/admin`)

Trang chat (`/chat`) chỉ có chat, lịch sử hội thoại, khối tài khoản người dùng và bộ chọn giao diện. Dataset và Settings nằm ở trang quản trị `/admin`; trang chat không có liên kết tới `/admin`. Admin đăng nhập ở cùng trang `/login` với sinh viên bằng `ADMIN_EMAIL` + `ADMIN_PASSWORD`: backend nhận diện email quản trị, cấp phiên admin và chuyển vào `/admin` (hoặc đúng màn quản trị trong `?next=`). Mở `/admin` khi chưa có phiên sẽ chuyển sang `/login?next=/admin...`. Admin **không** nằm trong bảng tài khoản người dùng: tài khoản sinh viên (mục 5) không mở được bất kỳ API quản trị nào, và không đăng ký được tài khoản sinh viên trùng `ADMIN_EMAIL`.

Đặt trong `.env` rồi khởi động lại backend:

```env
ADMIN_EMAIL=<email quản trị, đúng định dạng email>
ADMIN_PASSWORD=<mật khẩu dài, không dùng lại>
ADMIN_SESSION_SECRET=<chuỗi ngẫu nhiên>
ADMIN_SESSION_TTL_HOURS=12
COOKIE_SECURE=false
```

- Sinh `ADMIN_SESSION_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- `ADMIN_EMAIL` hoặc `ADMIN_PASSWORD` để trống (hoặc `ADMIN_EMAIL` sai định dạng): không đăng nhập quản trị được (`POST /api/admin/login` trả `503`), mọi API quản trị trả `401` (fail closed); `/admin` hiện thông báo cần cấu hình.
- `ADMIN_SESSION_SECRET` để trống: backend sinh khóa tạm lúc khởi động và ghi cảnh báo; mọi phiên admin mất khi restart. Đổi `ADMIN_PASSWORD` cũng làm mọi phiên cũ mất hiệu lực.
- Phiên admin nằm trong cookie `ptit_admin` (`HttpOnly`, `SameSite=Strict`, `Path=/api`) ký HMAC-SHA256, hết hạn sau `ADMIN_SESSION_TTL_HOURS` giờ; server không lưu phiên, đăng xuất chỉ xóa cookie. Phiên hết hạn khi đang sửa thì trang hiện lớp phủ đăng nhập (email + mật khẩu, qua `POST /api/admin/login`) mà không mất nội dung đang sửa.
- `COOKIE_SECURE=true` khi chạy sau HTTPS (áp dụng cho `ptit_admin` và `ptit_user`). Giữ `false` khi chạy dev qua HTTP, vì trình duyệt không lưu cookie `Secure` trên HTTP.
- Đăng nhập sai quá 5 lần trong 5 phút từ một IP bị chặn tạm (`429`) — chỉ IP đó, client khác vẫn đăng nhập được. Bộ đếm nằm trong bộ nhớ tiến trình nên chỉ chính xác khi chạy một worker uvicorn.
- IP thật sau reverse proxy: backend chỉ đọc `X-Forwarded-For` khi request tới từ địa chỉ trong `TRUSTED_PROXY_IPS` (IP hoặc CIDR, phân tách bằng dấu phẩy). Để trống thì dùng IP kết nối trực tiếp — sau proxy mà không đặt biến này thì mọi người dùng chung một IP (của proxy). Docker Compose đặt mặc định các dải mạng riêng (`172.16.0.0/12,10.0.0.0/8,192.168.0.0/16`) vì backend chỉ thấy IP container proxy; nginx (`frontend/nginx.conf`) và proxy Vite (`xfwd`) đều gửi `X-Forwarded-For`. Không đưa dải mạng mà client có thể gọi thẳng cổng backend vào danh sách này, nếu không client tự khai được IP.
- Route công khai: `GET /api/health`, `POST /api/chat`, `POST /api/chat/stream`, `GET|PATCH|DELETE /api/conversations*`, `POST /api/admin/login`, `POST /api/admin/logout`, `GET /api/admin/session`, `POST /api/auth/student-login`, `POST /api/auth/shell`, `POST /api/auth/logout`, `GET /api/auth/me`. Mọi route khác dưới `/api` (cấu hình, tài liệu, parse, ingest, retrieval test, `/api/admin/conversations*`) cần phiên admin. Route mới phải gắn `require_admin` hoặc được thêm có chủ đích vào `PUBLIC_API_ROUTES` (`backend/app/api/routes.py`); test `backend/tests/test_admin_auth.py` quét toàn bộ route để bắt trường hợp quên.

Hội thoại gắn với tài khoản sinh viên đang đăng nhập (mục 5); chưa đăng nhập thì chat và lịch sử trả `401`. Mỗi tài khoản chỉ thấy, đổi tên, xóa và nối tiếp hội thoại của mình; `user_id` client gửi lên bị bỏ qua. Admin xem mọi hội thoại qua `GET /api/admin/conversations` (lọc tùy chọn `owner`, `limit`, `offset`) và `GET /api/admin/conversations/{id}`.

#### Allowlist `base_url` của LLM

`PUT /api/config` (trường `openai_base_url`, `openai_compatible_base_url`, `base_url`, `azure_openai_endpoint`) và `POST /api/config/test-llm` (`base_url`, `endpoint`) chỉ nhận URL có origin trong allowlist, kể cả với admin, để API key đang lưu không bị gửi tới host lạ. Vi phạm trả `422` và cấu hình giữ nguyên.

```env
# Origin scheme://host[:port], phân tách bằng dấu phẩy; host có thể dùng wildcard *.
LLM_BASE_URL_ALLOWLIST=https://api.openai.com,http://localhost:11434,https://*.openai.azure.com
```

- Để trống: allowlist gồm `https://api.openai.com`, các dịch vụ rerank công khai `https://api.cohere.com`, `https://api.cohere.ai`, `https://api.jina.ai` và origin của `OPENAI_BASE_URL`, `OPENAI_COMPATIBLE_BASE_URL`, `OLLAMA_BASE_URL`, `AZURE_OPENAI_ENDPOINT`, `RERANKER_BASE_URL` đọc từ env lúc khởi động.
- Đặt giá trị thì chỉ danh sách đó được dùng (mặc định ở trên bị thay thế); khi đó tự thêm origin Cohere/Jina nếu cần.
- Chỉ nhận `http`/`https`, không chứa `user:pass@`; cổng phải khớp (mục không ghi cổng chỉ khớp cổng mặc định 80/443). Giá trị rỗng được phép (dùng mặc định của SDK).

### 5. Phiên sinh viên (mã sinh viên, ứng dụng vỏ)

Sinh viên vào bằng mã sinh viên + mật khẩu (`POST /api/auth/student-login`) hoặc qua ứng dụng vỏ (`POST /api/auth/shell`). Không có đăng ký bằng email và không có chat ẩn danh: chưa đăng nhập thì chat và lịch sử hội thoại trả `401`.

```env
USER_SESSION_SECRET=<chuỗi ngẫu nhiên, khác ADMIN_SESSION_SECRET>
USER_SESSION_TTL_DAYS=30
USER_AUTH_MAX_FAILURES=5
USER_AUTH_WINDOW_SECONDS=300
SHELL_SHARED_SECRET=<khóa HMAC dùng chung với ứng dụng vỏ>
SHELL_TOKEN_MAX_AGE_SECONDS=60
```

- `USER_SESSION_SECRET`: khóa ký cookie `ptit_user`. Sinh bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Để trống thì backend sinh khóa tạm lúc khởi động và ghi cảnh báo — mọi người dùng bị đăng xuất khi restart.
- `USER_SESSION_TTL_DAYS`: thời hạn phiên (mặc định 30 ngày). Cookie `ptit_user` là `HttpOnly`, `SameSite=Lax`, `Path=/api`, `Secure` theo `COOKIE_SECURE`; ký HMAC-SHA256, server không lưu phiên (đăng xuất chỉ xóa cookie trên trình duyệt đó, không có "đăng xuất mọi thiết bị"). Mỗi request vẫn kiểm tài khoản còn tồn tại.
- `USER_AUTH_MAX_FAILURES` / `USER_AUTH_WINDOW_SECONDS`: ngưỡng chặn dò. Đăng nhập sai quá ngưỡng trong cửa sổ theo cặp IP + mã sinh viên → `429` cho cặp đó (tài khoản khác và client ở IP khác không bị khóa). IP thật đọc theo `TRUSTED_PROXY_IPS` (mục 4); bộ đếm trong bộ nhớ, chỉ chính xác với một worker uvicorn.
- `SHELL_SHARED_SECRET` / `SHELL_TOKEN_MAX_AGE_SECONDS`: ứng dụng vỏ ký `mã SV|họ tên|thời điểm|nonce` bằng HMAC-SHA256. Danh tính cũ hơn 60 giây hoặc nonce đã dùng bị từ chối (`401`). Danh sách nonce đã dùng nằm trong bộ nhớ tiến trình nên chỉ chính xác với một worker uvicorn; máy chủ ứng dụng vỏ và backend cần đồng hồ lệch nhau dưới 60 giây.

API (prefix `/api`, đều công khai):

| Route | Kết quả |
|---|---|
| `POST /auth/student-login` `{student_code, password}` | `200` + cookie `ptit_user`; sai mã **hoặc** mật khẩu cùng `401`; dò quá ngưỡng `429` |
| `POST /auth/shell` `{student_code, full_name, timestamp, nonce, signature}` | `200` + cookie; chữ ký sai, quá hạn hoặc nonce đã dùng `401` |
| `POST /auth/logout` | `200`, xóa `ptit_user` |
| `GET /auth/me` | `200 {authenticated, user}`; cookie sai/hết hạn/tài khoản đã xóa = chưa đăng nhập, không bao giờ `401` |

- Mật khẩu 1–128 ký tự, băm bằng `hashlib.scrypt` (salt ngẫu nhiên 16 byte, tham số lưu trong chuỗi hash), không lưu hay ghi log mật khẩu gốc. Mã sinh viên không tồn tại vẫn băm một mật khẩu giả để thời gian phản hồi không lộ mã nào có tài khoản.
- Tài khoản sinh viên không có quyền quản trị; admin dùng `ADMIN_EMAIL` + `ADMIN_PASSWORD` riêng, đăng nhập ở trang quản trị `/admin` (mục 4).

### Chạy bằng Docker Compose (PostgreSQL Production Ready)

Hệ thống đi kèm cấu hình Docker Compose đầy đủ bao gồm **PostgreSQL 16**, **FastAPI Backend** (tự động chạy Alembic migrations khi khởi động), và **React Frontend**:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Đặt `ADMIN_EMAIL`, `ADMIN_PASSWORD` (và `ADMIN_SESSION_SECRET`) trong `.env` trước khi chạy nếu cần trang quản trị, và `USER_SESSION_SECRET` để người dùng không bị đăng xuất khi restart; backend đọc toàn bộ `.env` qua `env_file`. `TRUSTED_PROXY_IPS` mặc định là các dải mạng riêng trong compose (đặt trong `.env` để đổi).

Sau khi các service khởi động thành công (PostgreSQL đạt trạng thái `healthy` trước khi backend khởi chạy):

- Frontend: `http://localhost:5173/chat` (trang chat), `/admin` (trang quản trị)
- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Health check (bao gồm trạng thái kết nối DB): `http://localhost:8000/api/health`

Nạp lại tài liệu khi có thay đổi (thêm `--stage parse` hoặc `--stage chunk` để chạy riêng từng bước):

```powershell
docker compose exec backend python -m scripts.ingest
```

Backend dev mount trực tiếp `backend/app` và `backend/alembic`, nên khi code có migration mới mà container không khởi động lại thì chạy `docker compose exec backend python -m alembic upgrade head`.

Dừng hệ thống:

```powershell
docker compose down
```

Xóa toàn bộ dữ liệu (PostgreSQL volume `postgres_data` và ChromaDB storage):

```powershell
docker compose down -v
```

---

## Quản lý Database & Migrations (Alembic)

Dự án sử dụng **Alembic** để quản lý phiên bản cơ sở dữ liệu (schema migrations).

### 1. Áp dụng migrations (Upgrade)

Chạy migration lên phiên bản mới nhất:

```powershell
cd backend
alembic upgrade head
```

Hoặc qua Docker:

```powershell
docker compose exec backend alembic upgrade head
```

### 2. Tạo migration mới (Autogenerate)

Khi chỉnh sửa SQLAlchemy models trong `backend/app/db/models.py`:

```powershell
cd backend
alembic revision --autogenerate -m "ten_migration_mo_ta"
```

### 3. Kiểm tra trạng thái và lịch sử migration

```powershell
cd backend
alembic current
alembic history --verbose
```

---

## Chuyển dữ liệu từ SQLite sang PostgreSQL

Nếu bạn đã có dữ liệu lịch sử hội thoại, tin nhắn hoặc tài liệu trong SQLite (`backend/storage/ptit_chatbot.db`) và muốn chuyển sang PostgreSQL:

```powershell
cd backend
# 1. Quét thử và thống kê dữ liệu nguồn (Dry-run):
python -m scripts.migrate_sqlite_to_postgres --dry-run

# 2. Thực hiện chuyển dữ liệu thực tế:
python -m scripts.migrate_sqlite_to_postgres `
  --sqlite-path storage/ptit_chatbot.db `
  --postgres-url postgresql+psycopg://ptit_user:ptit_password@localhost:5432/ptit_chatbot
```

Tham số tùy chọn:
- `--truncate-target`: Xóa trắng các bảng target trên PostgreSQL trước khi insert.
- `--dry-run`: Chỉ quét và in số lượng bản ghi mà không ghi vào PostgreSQL.

---

## Hướng dẫn Backup & Restore PostgreSQL

### 1. Sao lưu cơ sở dữ liệu (Backup)

**Cách 1: Sao lưu qua Docker Compose (Khuyên dùng)**

```powershell
# Tạo bản backup nhị phân nén (custom format .dump)
docker compose exec -T postgres pg_dump -U ptit_user -d ptit_chatbot -F c -b -v > backup_ptit_chatbot.dump

# Hoặc tạo bản backup dạng Plain SQL text (.sql)
docker compose exec -T postgres pg_dump -U ptit_user -d ptit_chatbot --clean --if-exists > backup_ptit_chatbot.sql
```

**Cách 2: Sao lưu trực tiếp bằng CLI (khi có pg_dump cục bộ)**

```powershell
pg_dump -h localhost -p 5432 -U ptit_user -d ptit_chatbot -F c -b -v -f backup_ptit_chatbot.dump
```

### 2. Phục hồi cơ sở dữ liệu (Restore)

**Cách 1: Phục hồi từ file .dump qua Docker Compose**

```powershell
# Phục hồi từ bản dump nén (.dump)
cat backup_ptit_chatbot.dump | docker compose exec -T postgres pg_restore -U ptit_user -d ptit_chatbot --clean --if-exists --no-owner --no-privileges
```

**Cách 2: Phục hồi từ file Plain SQL (.sql)**

```powershell
cat backup_ptit_chatbot.sql | docker compose exec -T postgres psql -U ptit_user -d ptit_chatbot
```


## Kiểm thử

Chạy toàn bộ unit test:

```powershell
cd backend
pytest
```

Chạy riêng các test liên quan đến guardrail và generation:

```powershell
pytest tests/test_guardrails.py tests/test_rag_chain.py tests/test_prompts.py
```

Test xác thực admin, allowlist `base_url` và tách hội thoại theo phiên:

```powershell
pytest tests/test_admin_auth.py tests/test_llm_url_allowlist.py tests/test_conversation_sessions.py
```

Test tài khoản người dùng (đăng ký/đăng nhập, chặn dò, hội thoại theo tài khoản):

```powershell
pytest tests/test_user_auth.py tests/test_user_conversations.py
```

Frontend:

```powershell
cd frontend
npm test
npm run build
npm run check:bundle
```

## Đánh giá bằng Ragas

Cài dependency đánh giá:

```powershell
cd backend
pip install -e ".[eval]"
```

Chạy evaluation:

```powershell
python -m evaluation.ragas_eval
```

Mặc định:

- Dataset: `backend/tests/fixtures/eval_schema_v2_example.json` (schema v2, xem `documents/rag-eval/dataset-schema-v2.md`; câu `answerable: false` được bỏ qua)
- Số context lấy về: `top_k=4`
- Judge model: giá trị `RAGAS_JUDGE_MODEL` trong `.env`
- Embedding model: giá trị `RAGAS_EMBEDDING_MODEL` trong `.env`
- Báo cáo chi tiết: `backend/evaluation/reports/ragas_report.json`

Đánh giá trên dataset khác (phải là file schema v2):

```powershell
python -m evaluation.ragas_eval `
  --dataset tests/fixtures/<dataset-v2>.json `
  --top-k 4 `
  --output report-100.json
```

Bộ test chuyên biệt trên Sổ tay D26 (cùng index với `ptit_d26_v2`), dùng với `--dataset` của `evaluation.benchmark`, `evaluation.retrieval` hoặc `evaluation.ragas_eval`:

- `tests/fixtures/ptit_d26_multihop.json`: 34 câu multi-hop (2–3 nhóm bằng chứng ở các chunk khác nhau) và 4 câu near_miss; chỉ số chính là `all_groups@k`. BM25 nền: `all_groups@4` 0,29, `all_groups@10` 0,44.
- `tests/fixtures/ptit_d26_global.json`: 21 câu global, mỗi câu có 5–9 nhóm bằng chứng (một nhóm cho mỗi ý chính) và `required_claims`; so `coverage@k` giữa các `--top-k`, `all_groups@k` gần như luôn bằng 0 ở top-k nhỏ. BM25 nền: `coverage@4` 0,24, `coverage@10` 0,44.

## Kết quả metrics

Benchmark ngày 2026-12-12 trên `ptit_d26_v2` (152 câu: 117 có đáp án, 35 không có đáp án). Retrieval và generation được đo riêng bằng `evaluation.benchmark`: generation phát lại đúng context của lượt retrieval nên điểm generation không lẫn lỗi truy xuất. Số liệu chỉ có ý nghĩa với cấu hình bên dưới; đổi mô hình, chunk hoặc tham số retrieval thì phải đo lại.

### Cấu hình đã chạy

| Thành phần | Giá trị |
|---|---|
| Dataset | `backend/tests/fixtures/ptit_d26_v2.json`, sha256 `4e1587cc…2fe6114`, chạy cả `dev` và `test` |
| Kho tài liệu | Sổ tay sinh viên D26 (1 tài liệu), chunk `legal`, 1017 chunk, fingerprint `246cd917…9bf3b` |
| Chia đoạn | Parent–child: cha 2048 / overlap 256, con 1024 / overlap 128, con tối thiểu 120 ký tự |
| Embedding | `qwen3-embedding:0.6b` qua Ollama (1024 chiều, đệm lên cột 1536) |
| Truy xuất | Hybrid vector + BM25, `HYBRID_VECTOR_WEIGHT=0.5`, `HYBRID_CANDIDATE_MULTIPLIER=4`, `HYBRID_RRF_K=60`; BM25 tách theo khoảng trắng (container không có `underthesea`) |
| Xử lý câu hỏi | Multi-query theo luật (3 truy vấn); tắt sửa chính tả, rewrite bằng LLM, multi-query bằng LLM và tách câu hỏi |
| Reranker | `rerank_api` · `qwen/qwen3-reranker-0.6b` qua OpenRouter, `RERANKER_CANDIDATE_MULTIPLIER=3`, `top_k=4`; 0 câu rơi về heuristic |
| Cờ QT | Ưu tiên đối tượng, ngữ cảnh đối tượng, ưu tiên văn bản chính thức, khuyến cáo đối chiếu: bật |
| LLM sinh câu trả lời | `openai` · `gpt-4o-mini`, temperature 0, stream; phát lại mọi câu có context (không áp gate) |
| Ragas | Judge `deepseek/deepseek-v4.1-flash-1017`, embedding `cohere/embed-5-fast` (qua OpenRouter), temperature 0, `max_tokens` 8192, ragas 0.4.3 |
| Phần cứng | Backend trong Docker Desktop trên Windows 11, Intel i5-13400F, 32 GB RAM; Ollama chạy embedding trên RTX 3060 |
| Code | `dev` @ `4068b74` |

### Retrieval

Trên 113 câu có nhóm bằng chứng (4 câu `global` không có nhóm bằng chứng nên chỉ được chấm Ragas):

| hit@1 | hit@3 | hit@4 | MRR | coverage@4 | all_groups@4 | Context Precision | Context Recall |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.867 | 0.965 | 0.991 | 0.923 | 0.978 | 0.965 | 0.915 | 0.963 |

`multi_hop` (all_groups@4 0.667) và `global` (Context Recall 0.361) là hai nhóm yếu nhất. Ragas chấm 117 câu có đáp án; 1 câu thiếu `context_recall`.

### Generation

| Faithfulness | Answer Relevancy | Answer Correctness | Trả lời (câu có đáp án) | Citation hợp lệ | Từ chối đúng (câu không có đáp án) |
|---:|---:|---:|---:|---:|---:|
| 0.893 | 0.913 | 0.660 | 0.991 | 1.000 | 0.771 |

Ragas chấm 117 câu có đáp án; 1 câu thiếu metric. Answer Correctness bị kéo xuống vì câu trả lời nêu đối tượng áp dụng ("áp dụng cho mọi khóa, ngành") theo QT4, trong khi `ground_truth` không có ý này nên judge tính là ý thừa.

### Độ trễ (ms)

| Bước | mean | p50 | p95 |
|---|---:|---:|---:|
| Retrieval (tổng) | 1546 | 1445 | 2101 |
| · Truy xuất hybrid | 683 | 649 | 1032 |
| · Rerank (OpenRouter) | 861 | 777 | 1434 |
| LLM: token đầu tiên | 755 | 726 | 965 |
| LLM: xong câu trả lời | 1238 | 1218 | 1838 |

Ước lượng một lượt hỏi: khoảng 2.3 s tới token đầu tiên và 2.8 s tới khi xong câu trả lời. Hai giai đoạn đo riêng rồi cộng lại nên chưa gồm HTTP, cache và bước sinh câu hỏi gợi ý.

### Confidence gate

Ngưỡng hiệu chỉnh bằng `evaluation.confidence --sweep` trên split `dev` với cùng embedding và reranker, ràng buộc từ chối nhầm ≤ 5%: `RETRIEVAL_MIN_RERANK_SCORE=0.885`, `RETRIEVAL_MIN_BM25_NORM_SCORE=0.32`, không dùng ngưỡng vector. Đã lưu trong cấu hình admin.

| Split | Từ chối nhầm (câu có đáp án) | Từ chối đúng (câu không có đáp án) |
|---|---:|---:|
| `dev` (hiệu chỉnh) | 2.6% (1/38) | 75.0% (9/12) |
| `test` (kiểm chứng) | 2.7% (2/75) | 69.6% (16/23) |

Các số ở mục Retrieval và Generation đo trước khi có ngưỡng này nên không phản ánh gate.

### Chạy lại

Từ thư mục gốc; dataset phải chép vào container vì `backend/tests/` không được mount. Bước `score` chạy trên host vì container không cài `ragas`.

```powershell
docker compose cp backend/tests/fixtures/ptit_d26_v2.json backend:/tmp/ptit_d26_v2.json
docker compose exec backend python -m evaluation.benchmark retrieval --dataset /tmp/ptit_d26_v2.json --output evaluation/reports/retrieval_d26.json
docker compose exec backend python -m evaluation.benchmark generation --dataset /tmp/ptit_d26_v2.json --contexts evaluation/reports/retrieval_d26.json --output evaluation/reports/generation_d26.json
cd backend
python -m evaluation.benchmark score evaluation/reports/generation_d26.json --judge-model deepseek/deepseek-v4.1-flash-1017 --judge-base-url https://openrouter.ai/api/v1 --embedding-model cohere/embed-5-fast --embedding-base-url https://openrouter.ai/api/v1
```

Bước `score` cần `RAGAS_JUDGE_API_KEY` và `RAGAS_EMBEDDING_API_KEY` (khóa OpenRouter), `RAGAS_JUDGE_TEMPERATURE=0` và `RAGAS_JUDGE_MAX_TOKENS=8192`, vì judge DeepSeek có sinh token suy luận.

Kết quả Ragas cũ (2026-06-25, 50 câu) không ghi lại cấu hình đã chạy nên đã bỏ khỏi đây; xem lịch sử git (`ab4b980`).
