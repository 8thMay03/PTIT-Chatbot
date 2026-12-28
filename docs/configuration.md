# Biến môi trường

`.env.example` chỉ liệt kê những biến cần đặt để chạy được hệ thống. Mọi biến khác đã có mặc định trong `backend/app/core/config.py` và được mô tả ở đây; chỉ thêm vào `.env` khi cần giá trị khác mặc định.

Thứ tự ưu tiên khi nạp cấu hình (lớp sau đè lớp trước):

1. Mặc định trong `backend/app/core/config.py` (cột **Mặc định** bên dưới).
2. Biến môi trường và file `.env` (backend đọc `.env` ở thư mục chạy và thư mục cha).
3. Giá trị admin lưu trên trang Cấu hình (bảng `app_config_overrides` trong PostgreSQL), nạp lúc khởi động. Chỉ áp dụng cho biến có cột **Admin** là tên một tab.

Cột **Admin** cho biết chỉnh biến ở đâu:

| Giá trị | Ý nghĩa |
|---|---|
| `Mô hình` | Tab Mô hình (`/admin/config/models`): hồ sơ LLM, embedding, reranker và LLM xử lý truy vấn. |
| `Chatbot` | Tab Chatbot (`/admin/config`): cờ thực nghiệm Bảng 2.25. |
| `Tham số` | Tab Tham số (`/admin/config/tuning`): tham số số của truy xuất, xếp hạng lại, confidence gate, sinh câu trả lời và hội thoại. |
| `chỉ đọc` | Hiển thị ở tab Tham số nhưng chỉ đặt được trong `.env`; áp dụng ở lần chia đoạn sau. |
| `API (cũ)` | Vẫn lưu được qua `PUT /api/config` để tương thích, không có ô trên giao diện và không còn tác dụng. |
| trống | Chỉ đặt trong `.env` (hạ tầng, secret, ranh giới bảo mật, đường dẫn, embedding, Ragas, chống lạm dụng). |

Vì lớp 3 đè `.env`, các biến có tab nên đổi trên giao diện thay vì sửa `.env`. "(trống)" nghĩa là không đặt (`None`).

### Dọn `.env` cũ

Bảng override chỉ lưu phần khác `.env` lúc khởi động: xoá một dòng `.env` có giá trị khác mặc định thì trường đó âm thầm về mặc định code. Trước khi xoá, chuyển giá trị đang có hiệu lực vào DB:

```bash
# chạy cùng môi trường với backend (trong container: docker compose exec backend ...)
python -m scripts.materialize_env_overrides            # chạy thử: bảng hành động và dòng xoá được
python -m scripts.materialize_env_overrides --apply    # ghi override vào DB
```

Script giữ lại (không liệt kê là xoá được) dòng URL mà origin của nó đang cho một URL khác lọt allowlist mặc định, kèm giá trị `LLM_BASE_URL_ALLOWLIST` đề xuất; khoá `*_API_KEY` còn làm khoá dự phòng cho hồ sơ LLM openai/gemini/azure không lưu khoá hoặc (`OPENAI_API_KEY`) cho embedding openai; secret khi thiếu `CONFIG_ENCRYPTION_KEY`. Từ lúc `--apply` tới khi restart backend, không bấm Lưu hay Khôi phục mặc định trên trang Cấu hình.

Test `backend/tests/test_configuration_doc.py` kiểm tra file này liệt kê đủ mọi biến của `Settings` và cột mặc định khớp với code.

## LLM (model chat)

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `LLM_PROVIDER` | `openai` | Mô hình | `openai` \| `gemini` \| `azure` \| `openai_compatible`. Thường chọn qua kho mô hình trên trang Mô hình. |
| `LLM_TIMEOUT` | `30.0` | Tham số | Timeout (giây) cho mỗi request LLM. |
| `LLM_MAX_RETRIES` | `2` | Tham số | Số lần thử lại khi lỗi tạm thời (mạng, timeout, 408/409/429/5xx). Chỉ có một tầng retry (SDK không tự retry): tối đa 1 + N request mỗi lời gọi. |
| `LLM_TURN_DEADLINE_SECONDS` | `60.0` | Tham số | Deadline tổng (giây, ≥ 5) cho phần LLM của một lượt chat: viết lại câu hỏi, đa truy vấn và sinh câu trả lời (tới chunk đầu tiên khi stream). Hết hạn thì trả câu dự phòng hoặc event lỗi. Giữ nhỏ hơn `proxy_read_timeout` của nginx (300s). |
| `LLM_TEMPERATURE` | `0.0` | Tham số | Temperature khi sinh câu trả lời. |
| `LLM_REASONING_STREAM_ENABLED` | `true` | Tham số | Phát token suy luận (`reasoning_content`/thought) lên `/chat/stream`. Tắt với model cũ từ chối `includeThoughts` (ví dụ Gemini 1.5). |
| `OPENAI_API_KEY` | (trống) | Mô hình | Khoá OpenAI. Cũng là khoá dự phòng cho embedding provider `openai` và Ragas. |
| `OPENAI_MODEL` | `gpt-4.1-mini` | Mô hình | Model chat khi `LLM_PROVIDER=openai`. |
| `OPENAI_BASE_URL` | (trống) | Mô hình | Base URL OpenAI; trống = `https://api.openai.com/v1`. |
| `GEMINI_API_KEY` | (trống) | Mô hình | Khoá Google Gemini (`LLM_PROVIDER=gemini`). |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Mô hình | Model Gemini. |
| `AZURE_OPENAI_API_KEY` | (trống) | Mô hình | Khoá Azure OpenAI (`LLM_PROVIDER=azure`). |
| `AZURE_OPENAI_ENDPOINT` | (trống) | Mô hình | Endpoint Azure OpenAI. |
| `AZURE_OPENAI_DEPLOYMENT_NAME` | (trống) | Mô hình | Tên deployment Azure. |
| `AZURE_OPENAI_API_VERSION` | `2024-02-15-preview` | Mô hình | API version Azure. |
| `OPENAI_COMPATIBLE_BASE_URL` | (trống) | Mô hình | Base URL máy chủ tương thích OpenAI (vLLM, Ollama, LocalAI), ví dụ `http://localhost:11434/v1`. |
| `OPENAI_COMPATIBLE_API_KEY` | (trống) | Mô hình | Khoá cho máy chủ tương thích OpenAI (Ollama chấp nhận chuỗi bất kỳ, ví dụ `ollama`). |
| `OPENAI_COMPATIBLE_MODEL` | `default` | Mô hình | Tên model trên máy chủ tương thích OpenAI, ví dụ `llama3`. |
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` |  | Máy chủ Ollama cho hồ sơ mô hình "Ollama (cục bộ)" (admin không nhập URL/khoá). `docker-compose.yml` mặc định `http://host.docker.internal:11434/v1`. |
| `LLM_PROFILE_ID` | (trống) | Mô hình | Hồ sơ LLM đang chọn trong kho mô hình; trống = dùng các biến ở trên. Chỉ đổi qua giao diện. |

### Model cho các bước xử lý truy vấn

Sửa câu, viết lại, phân rã và đa truy vấn bằng LLM có thể dùng một hồ sơ riêng (trang Mô hình); trống = dùng model chat. Các trường `QUERY_LLM_*` được sao chép từ hồ sơ khi admin chọn, không cần đặt trong `.env`.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `QUERY_LLM_PROFILE_ID` | (trống) | Mô hình | Hồ sơ LLM cho các bước xử lý truy vấn. |
| `QUERY_LLM_PROVIDER` | (trống) | Mô hình | Provider của hồ sơ trên. |
| `QUERY_LLM_MODEL` | (trống) | Mô hình | Model của hồ sơ trên. |
| `QUERY_LLM_BASE_URL` | (trống) | Mô hình | Base URL của hồ sơ trên. |
| `QUERY_LLM_API_KEY` | (trống) | Mô hình | Khoá của hồ sơ trên. |
| `QUERY_LLM_ENDPOINT` | (trống) | Mô hình | Endpoint Azure của hồ sơ trên. |
| `QUERY_LLM_DEPLOYMENT_NAME` | (trống) | Mô hình | Deployment Azure của hồ sơ trên. |
| `QUERY_LLM_API_VERSION` | (trống) | Mô hình | API version Azure của hồ sơ trên. |
| `QUERY_LLM_REASONING_EFFORT` | `none` | Mô hình | `none` \| `low` \| `medium` \| `high`; trống = không gửi. Mặc định `none` vì model suy luận dùng hết `max_tokens` nhỏ của các bước này rồi trả rỗng. Model từ chối tham số thì được gọi lại không kèm. |

## Embedding

Mô hình nhúng được tạo ở lần dùng đầu rồi ghim lại: đổi các biến dưới đây khi đang chạy cần restart. Chọn hồ sơ embedding trên trang Mô hình thì thay mô hình ngay; đoạn có vector của mô hình cũ được đánh dấu cần nhúng lại (bấm **Nhúng**). Chưa có khoá thì app vẫn chạy, lưu khoá/chọn hồ sơ xong là dùng được, không cần restart.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `EMBEDDING_PROVIDER` | `openai` |  | `openai` \| `sentence-transformers` \| `voyage` \| `cohere` \| `gemini` \| `jina` \| `openai_compatible` \| `hash`. `hash` chỉ dùng cho test (vector băm, không có nghĩa); không còn tự quay về `hash` khi provider lỗi. |
| `EMBEDDING_MODEL` | `text-embedding-3-small` |  | Tên model nhúng. |
| `EMBEDDING_INPUT_FIELD` | `text` |  | Trường chunk đưa vào embedding: `text` hoặc `search_text` (kèm header ngữ cảnh). Header tĩnh làm vector tụt trên golden set nên mặc định `text`; BM25 luôn dùng `search_text`. |
| `EMBEDDING_API_KEY` | (trống) |  | Bắt buộc với `voyage`/`cohere`/`gemini`/`jina`. Provider `openai` dự phòng bằng `OPENAI_API_KEY`. Thiếu khoá thì app vẫn chạy: `/api/health` báo `not_configured`, chat trả 503. |
| `EMBEDDING_BASE_URL` | (trống) |  | Chỉ cho `openai_compatible`: URL tới trước `/embeddings`, origin phải nằm trong `LLM_BASE_URL_ALLOWLIST`. |
| `EMBEDDING_DIMENSION` | (trống) |  | Số chiều model trả về; trống = `VECTOR_DIM`. Nhỏ hơn thì vector được đệm 0 (cosine không đổi), ví dụ voyage-4 hay bge-m3 = 1024. |
| `EMBEDDING_BATCH_SIZE` | (trống) |  | Số đoạn mỗi request nhúng; trống = mặc định theo provider. Ollama CPU: thử `8`. |
| `EMBEDDING_DOCUMENT_TIMEOUT_SECONDS` | `60.0` |  | Timeout (giây) mỗi request nhúng tài liệu. Ollama CPU: thử `180`. |
| `EMBEDDING_PROFILE_ID` | (trống) | Mô hình | Hồ sơ embedding đang chọn trong kho mô hình; chỉ đổi qua giao diện. |
| `VECTOR_DIM` | `1536` |  | Số chiều cột vector trong DB. Phải khớp schema. |

## Cơ sở dữ liệu

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://ptit_user:ptit_password@127.0.0.1:5433/ptit_chatbot` |  | Chuỗi kết nối khi chạy backend trên máy host. Trong Docker, `docker-compose.yml` tự dựng từ `POSTGRES_*`. |
| `DB_POOL_SIZE` | `10` |  | Số kết nối giữ trong pool. |
| `DB_MAX_OVERFLOW` | `20` |  | Số kết nối vượt pool tối đa. |
| `DB_POOL_TIMEOUT` | `30.0` |  | Thời gian chờ (giây) lấy kết nối từ pool. |
| `DB_POOL_RECYCLE` | `1800` |  | Tạo lại kết nối sau số giây này. |
| `DB_ECHO` | `false` |  | In mọi câu SQL ra log (chỉ để debug). |

Các biến chỉ `docker-compose.yml` đọc (không thuộc `Settings`):

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `POSTGRES_DB` | `ptit_chatbot` | Tên database của container Postgres. |
| `POSTGRES_USER` | `ptit_user` | User Postgres. |
| `POSTGRES_PASSWORD` | `ptit_password` | Mật khẩu Postgres; đổi khi triển khai thật. |
| `POSTGRES_PORT` | `5433` | Cổng Postgres mở ra máy host. |
| `PTIT_AUTO_INGEST` | `true` | `backend/docker-entrypoint.sh` tự nạp tài liệu trong `data/` khi khởi động container. |

## Đồ thị tri thức (Neo4j)

Tính năng tùy chọn (ADR 0003): đồ thị là bản sao suy ra từ PostgreSQL, xóa đi dựng lại được. Ba cờ độc lập, mặc định tắt; tắt hết thì backend không mở kết nối Neo4j.

1. Đặt `NEO4J_PASSWORD` trong `.env` (ít nhất 8 ký tự).
2. `docker compose --profile graph up -d` để chạy thêm Neo4j (giao diện tại http://localhost:7474).
3. `docker compose exec backend python -m scripts.graph rebuild` để dựng đồ thị chương trình đào tạo.
4. Bật cờ ở trang Cấu hình, tab Chatbot.

Đồ thị quy chế (hai cờ `GRAPH_REGULATION_ENABLED`, `GRAPH_AGGREGATE_ENABLED`) dựng riêng, vì phải gọi LLM đọc từng đoạn của Sổ tay sinh viên:

1. Chọn hồ sơ ở thẻ "Mô hình trích quan hệ quy chế", tab Mô hình. Chưa chọn thì mọi lệnh trích dừng ngay, không dùng thay mô hình trả lời.
2. `python -m scripts.graph regulation-trial --price-in <USD/1M token> --price-out <USD/1M token>` trích thử 20 đoạn, in tỷ lệ bị loại và chi phí ước tính cho cả sổ tay, ghi bảng để xem tay. Chưa ghi gì vào Neo4j.
3. `python -m scripts.graph regulation-build` trích phần còn thiếu rồi ghi vào Neo4j. Kết quả trích lưu trong PostgreSQL theo nội dung đoạn, mô hình và phiên bản prompt, nên chạy lại hoặc bị ngắt giữa chừng không phải trả tiền lại.
4. `python -m scripts.graph regulation-sample` xuất 100 quan hệ ngẫu nhiên để chấm tay (điền cột `dung_sai`); `regulation-names` xuất các cặp tên gần giống để duyệt vào `backend/app/graph/data/bi_danh_quy_che.csv`, sửa xong chạy lại `regulation-build`.

Bảng xuất ra nằm ở `backend/evaluation/reports/`.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `GRAPH_CURRICULUM_ENABLED` | `false` | Chatbot | Trả lời câu hỏi về chương trình đào tạo bằng đồ thị; câu trả lời do hệ thống dựng, không qua LLM viết. |
| `GRAPH_REGULATION_ENABLED` | `false` | Chatbot | Thêm đoạn liên quan qua đồ thị quy chế cho câu hỏi nhiều bước. |
| `GRAPH_AGGREGATE_ENABLED` | `false` | Chatbot | Gom đoạn qua đồ thị quy chế cho câu hỏi tổng hợp. |
| `NEO4J_URI` | `bolt://127.0.0.1:7687` |  | Địa chỉ Neo4j khi chạy backend trên máy host. Trong Docker, `docker-compose.yml` tự đặt thành `bolt://neo4j:7687`. |
| `NEO4J_USER` | `neo4j` |  | Tài khoản Neo4j. |
| `NEO4J_PASSWORD` | (trống) |  | Mật khẩu Neo4j; trống thì đồ thị coi như chưa cấu hình. |
| `GRAPH_QUERY_TIMEOUT_MS` | `500` |  | Thời gian tối đa (50..10000 ms) cho phần đồ thị của một lượt hỏi; quá thì đi luồng thường. |
| `GRAPH_MAX_EXTRA_CHUNKS` | `2` |  | Số đoạn tối đa đồ thị quy chế thêm vào câu hỏi nhiều bước (0..8). |
| `GRAPH_AGGREGATE_MAX_CHUNKS` | `12` |  | Tổng số đoạn tối đa của câu tổng hợp (4..30). |
| `GRAPH_REGULATION_DOCUMENTS` | `Sổ tay sinh viên D26.pdf` |  | Tên tệp các tài liệu được trích vào đồ thị quy chế, ngăn cách bằng dấu `;`. |
| `GRAPH_LLM_PROFILE_ID` | (trống) | Mô hình | Id cấu hình LLM dùng để trích xuất đồ thị quy chế. Trống thì việc trích xuất dừng và báo, không tự dùng model chat. |

Các biến chỉ `docker-compose.yml` đọc: `NEO4J_HTTP_PORT` (mặc định `7474`) và `NEO4J_BOLT_PORT` (mặc định `7687`), cổng mở ra máy host.

## Tài liệu và phân tích (parser)

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `DOCUMENTS_PATH` | `data` |  | Thư mục tài liệu nguồn (đường dẫn tương đối tính từ gốc repo). |
| `CONVERTED_DOCUMENTS_PATH` | `backend/storage/converted` |  | Nơi cache Markdown chuyển từ PDF/DOCX. |
| `DOCLING_OCR_ENABLED` | `false` |  | Bật OCR của Docling, chỉ cho PDF scan không có lớp chữ; chậm hơn nhiều. |
| `DOCLING_DEVICE` | `auto` |  | `auto` \| `cpu` \| `cuda` \| `cuda:N`. `auto` dùng GPU khi torch có CUDA. |
| `LLAMAPARSE_ENABLED` | `false` |  | Bật parser LlamaParse (`pip install -e ".[llamaparse]"`); admin chọn theo từng tài liệu, Docling vẫn là mặc định. File được tải lên LlamaCloud và tốn credit theo trang. |
| `LLAMA_CLOUD_API_KEY` | (trống) |  | Khoá LlamaCloud. |
| `LLAMAPARSE_BASE_URL` | (trống) |  | Trống = vùng mặc định; vùng EU: `https://api.cloud.eu.llamaindex.ai`. |
| `LLAMAPARSE_TIER` | `cost_effective` |  | `fast` \| `cost_effective` \| `agentic` \| `agentic_plus` (1 / 3 / 10 / 45 credit mỗi trang). |
| `LLAMAPARSE_VERSION` | `latest` |  | Phiên bản parser LlamaParse. |
| `LLAMAPARSE_LANGUAGE` | `vi` |  | Ngôn ngữ tài liệu. |
| `LLAMAPARSE_TIMEOUT_SECONDS` | `900.0` |  | Timeout (giây) cho request và vòng chờ kết quả. |
| `LLAMAPARSE_MAX_RETRIES` | `2` |  | Số lần thử lại khi LlamaParse lỗi tạm thời. |

## Chia đoạn (chunking)

Đổi các giá trị này phải chia đoạn lại (`POST /api/ingest/chunk`) và chỉ so báo cáo eval đo trên cùng kích thước.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `CHUNK_STRATEGY` | `legal` | Tham số | `legal` (theo Chương/Điều/Khoản) \| `fixed` (cửa sổ cố định). Chỉ nhận `fixed` khi bật `FIXED_CHUNKS_ENABLED`; khởi động với `fixed` mà cờ tắt thì dùng `legal` và ghi cảnh báo. |
| `FIXED_CHUNKS_ENABLED` | `false` | Tham số | Bộ đoạn chia cố định, đường cơ sở thực nghiệm (ADR 0002). Tắt: nạp, trích xuất lại và chia lại đoạn chỉ sinh, nhúng bộ `legal`; chia lại một tài liệu thì xóa bộ `fixed` cũ của nó. Bật: sinh cả hai bộ như trước. Bật cờ không tự tạo đoạn: chạy `python -m scripts.backfill_chunks --apply` (tắt cờ thì script xóa mọi đoạn `fixed`, không nhúng lại `legal`) hoặc chia lại đoạn toàn kho, rồi khởi động lại backend. |
| `CHUNK_SIZE` | `2048` | chỉ đọc | Kích thước đoạn cha (ký tự). Kích thước của index và các bộ eval D26. |
| `CHUNK_OVERLAP` | `256` | chỉ đọc | Chồng lấp giữa các đoạn cha. |
| `PARENT_CHILD_CHUNKING_ENABLED` | `true` | chỉ đọc | Tách đoạn cha thành đoạn con để truy xuất, trả đoạn cha làm ngữ cảnh. |
| `CHILD_CHUNK_SIZE` | `1024` | chỉ đọc | Kích thước đoạn con. |
| `CHILD_CHUNK_OVERLAP` | `128` | chỉ đọc | Chồng lấp giữa các đoạn con. |
| `MIN_CHILD_CHUNK_CHARS` | `120` | chỉ đọc | Độ dài tối thiểu (ký tự) của mỗi mảnh khi cắt đoạn cha/con, tránh sinh mảnh vụn. |
| `SCAN_DETECTION_ENABLED` | `true` | Tham số | A1: trước khi parse một PDF, đọc lớp chữ (pypdf); trung bình dưới 30 ký tự/trang ở 5 trang đầu thì đánh dấu tài liệu là bản scan và bật OCR cho riêng lượt parse đó. Cờ đặt tay ở form tải lên/trang chi tiết thắng kết quả tự nhận diện. Tắt = không dò, tài liệu giữ cờ đang có và parse theo `DOCLING_OCR_ENABLED` như trước A1. Áp dụng ở lần parse sau. |

## Truy xuất (retrieval)

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `RETRIEVAL_MODE` | `hybrid` | Chatbot | `vector` \| `bm25` \| `hybrid`. |
| `RETRIEVAL_DEFAULT_TOP_K` | `4` | Tham số | Số đoạn đưa vào ngữ cảnh. |
| `RETRIEVAL_MAX_TOP_K` | `10` |  | Giới hạn trên của `top_k` mà API nhận. |
| `HYBRID_VECTOR_WEIGHT` | `0.5` | Tham số | Trọng số nhánh vector trong RRF (BM25 = 1 − giá trị này). |
| `HYBRID_FOLDED_VECTOR_WEIGHT` | `0.3` | Tham số | Trọng số vector khi BM25 xếp theo chỉ mục bỏ dấu (câu gõ thiếu dấu, embedding kém); trống = `HYBRID_VECTOR_WEIGHT`. |
| `HYBRID_CANDIDATE_MULTIPLIER` | `4` | Tham số | Mỗi nhánh lấy `top_k × hệ số` ứng viên trước khi trộn. |
| `HYBRID_RRF_K` | `60` | Tham số | Hằng số `k` của Reciprocal Rank Fusion. |
| `BM25_SEGMENTATION_ENABLED` | `true` | Tham số | Tách từ tiếng Việt (underthesea) cho chỉ mục từ khoá: từ ghép được cộng điểm như một token và cả âm tiết của nó, nên "học phần" không bị coi là hai từ rời. Tắt = tách theo khoảng trắng như RAG cơ bản. Đổi cờ cần dựng lại chỉ mục BM25 (lần tìm kế tiếp tự dựng). |
| `OFFICIAL_PRIORITY_ENABLED` | `true` | Chatbot | Sau xếp hạng lại và ưu tiên đối tượng áp dụng, sắp xếp ổn định để đoạn từ văn bản chính thức đứng trước đoạn không chính thức. Không phải bộ lọc: đoạn không chính thức vẫn còn trong danh sách. Tắt = bỏ bước ưu tiên. |
| `AUDIENCE_CONTEXT_ENABLED` | `true` | Chatbot | A1 (QT4): prompt sinh câu trả lời nêu tên văn bản, ngày ban hành và đối tượng áp dụng của từng đoạn, thêm dòng hồ sơ sinh viên và yêu cầu trình bày theo từng trường hợp khi khóa/ngành khác nhau. Tắt = prompt cũ (không có ba dòng đó, không có hồ sơ), phần citation/an toàn/câu từ chối giữ nguyên; dùng để đo "RAG cơ bản" so với "có nêu đối tượng áp dụng". |
| `QUERY_REWRITE_USE_LLM` | `false` | Chatbot | Viết lại câu hỏi bằng LLM (ngoài luật). |
| `QUERY_CORRECTION_ENABLED` | `false` | Chatbot | Sửa chính tả/dấu bằng một lời gọi LLM trước bước viết lại; chỉ dùng kết quả khi gần câu gốc. |
| `MULTI_QUERY_ENABLED` | `true` | Chatbot | Sinh nhiều biến thể truy vấn rồi trộn kết quả. |
| `MULTI_QUERY_USE_LLM` | `false` | Chatbot | Sinh biến thể bằng LLM thay vì luật. |
| `MULTI_QUERY_COUNT` | `3` | Tham số | Số biến thể truy vấn (1..8). |
| `QUERY_DECOMPOSITION_ENABLED` | `false` | Chatbot | Tách câu nhiều ý (so sánh, multi-hop, điều kiện + hệ quả) thành câu con, truy xuất và rerank riêng rồi trộn xen kẽ. Khi đã tách, bỏ multi-query lượt đó. |
| `QUERY_DECOMPOSITION_MAX_QUERIES` | `3` | Tham số | Số câu con tối đa (2..5); thêm một lời gọi LLM mỗi câu hỏi. |
| `CONVERSATION_MEMORY_ENABLED` | `true` | Tham số | Dùng lịch sử hội thoại để hiểu câu hỏi nối tiếp. |
| `CONVERSATION_MEMORY_MAX_MESSAGES` | `6` | Tham số | Số tin nhắn gần nhất đưa vào. |
| `CONVERSATION_MEMORY_MAX_CHARS` | `6000` | Tham số | Giới hạn ký tự của lịch sử. |

## Reranker

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `RERANKER_ENABLED` | `true` | Chatbot | Bật bước xếp hạng lại. |
| `RERANKER_PROVIDER` | `cross-encoder` | Mô hình | `cross-encoder` (mặc định, đúng CN12) \| `heuristic` \| `rerank_api` (chuẩn Cohere, `POST {RERANKER_BASE_URL}/rerank`) \| `cohere` \| `jina` \| `voyage` \| `pinecone` (URL cố định, cần `RERANKER_API_KEY`) \| `tei` (Hugging Face TEI) \| `qwen` (DashScope). Thường chọn qua kho mô hình. Cross-encoder là thứ giúp gate từ chối > 80% câu không có đáp án (RAG-18). |
| `RERANKER_MODEL` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | Mô hình | Model reranker. |
| `RERANKER_BASE_URL` | (trống) | Mô hình | `rerank_api`/`tei`: URL tới trước `/rerank`; `qwen`: URL tới `/api/v1`. Origin phải nằm trong `LLM_BASE_URL_ALLOWLIST`. |
| `RERANKER_API_KEY` | (trống) | Mô hình | Khoá reranker API (gửi dạng `Authorization: Bearer`); bắt buộc với `cohere`/`jina`/`voyage`/`pinecone`/`qwen`. Khoá `qwen` chỉ dùng được ở vùng tạo ra nó. |
| `RERANKER_CANDIDATE_MULTIPLIER` | `3` | Tham số | Số ứng viên đưa vào reranker = `top_k × hệ số`. |
| `RERANKER_PROFILE_ID` | (trống) | Mô hình | Hồ sơ reranker đang chọn trong kho mô hình. |
| `RERANKER_VECTOR_WEIGHT` | `0.45` | Tham số | Chỉ reranker `heuristic` (và khi cross-encoder/API lỗi phải quay về heuristic): trọng số điểm vector. |
| `RERANKER_BM25_WEIGHT` | `0.35` | Tham số | Như trên: trọng số điểm BM25. |
| `RERANKER_LEXICAL_WEIGHT` | `0.2` | Tham số | Như trên: trọng số độ phủ từ của câu hỏi. |

## Confidence gate và guardrail

LLM chỉ được gọi khi mọi tín hiệu đã hiệu chỉnh vượt ngưỡng (RAG-18). Chạy lại `python -m evaluation.confidence --sweep` sau khi kho tài liệu thay đổi lớn.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `GUARDRAIL_SCOPE_ENABLED` | `true` | Tham số | Từ chối câu hỏi ngoài phạm vi trước khi truy xuất. |
| `RETRIEVAL_MIN_BM25_NORM_SCORE` | `0.25` | Tham số | Ngưỡng BM25 chuẩn hoá [0, 1], luôn dùng. |
| `RETRIEVAL_MIN_BM25_FOLDED_NORM_SCORE` | `0.4` | Tham số | Ngưỡng BM25 trên chỉ mục bỏ dấu, chỉ có với câu gõ thiếu dấu; vượt ngưỡng thì qua kiểm tra từ khoá và bỏ ngưỡng cosine. Trống = tắt tín hiệu này. |
| `RETRIEVAL_MIN_VECTOR_SCORE` | (trống) | Tham số | Ngưỡng cosine; trống = bảng hiệu chỉnh theo model trong `app/generation/confidence.py` (`text-embedding-3-small`: 0.37). Model chưa hiệu chỉnh thì bỏ tín hiệu vector kèm cảnh báo. Giá trị cũ `0.30` được coi là chưa đặt. |
| `RETRIEVAL_MIN_RERANK_SCORE` | (trống) | Tham số | Ngưỡng logit cross-encoder; trống = bảng hiệu chỉnh (`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`: −1.65). Reranker API chỉ dùng giá trị đặt tường minh; điểm `heuristic` là tương đối nên không bao giờ dùng ngưỡng. |
| `RETRIEVAL_MIN_GROUP_VECTOR_SCORE` | `0.36` | Tham số | QT2: ngưỡng **chọn nhóm** cho câu không đủ căn cứ, áp lên điểm cosine của đoạn đứng đầu trong danh sách **đã xếp hạng lại**. Đoạn đạt ngưỡng thì câu trả lời chỉ phòng ban của nhóm chứa đoạn đó; dưới ngưỡng, thiếu điểm vector hoặc không có đoạn nào thì chỉ phòng ban của nhóm mặc định (`is_default`). Giá trị mặc định luôn **thấp hơn** ngưỡng căn cứ ở trên (ngưỡng hiệu chỉnh `text-embedding-3-small`: 0.37), có test khoá lại; đặt cao hơn qua `PUT /config` thì nhánh đoán nhóm gần như không chạy. |
| `RETRIEVAL_MIN_BM25_SCORE` | `2.0` | API (cũ) | Đã ngừng dùng: BM25 thô phụ thuộc kích thước kho, gate không còn đọc. |

## Cờ thực nghiệm và tính năng chat

Cờ thực nghiệm (Bảng 2.25 của luận văn) bật/tắt từng cải tiến để so với RAG cơ bản.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `NORMALIZATION_ENABLED` | `true` | Chatbot | Chuẩn hoá câu hỏi trước khi truy xuất (sửa câu nếu bật `QUERY_CORRECTION_ENABLED`, mở rộng viết tắt theo luật); tắt = truy xuất bằng câu gốc. |
| `FOLLOW_UP_REWRITE_ENABLED` | `true` | Chatbot | Viết lại câu hỏi nối tiếp thành câu độc lập theo lịch sử. |
| `CACHE_ENABLED` | `true` | Chatbot | Cache câu trả lời (CN13), chỉ cho sinh viên đã đăng nhập có khoá và ngành. |
| `AUDIENCE_PRIORITY_ENABLED` | `true` | Chatbot | QT4: sau khi hợp nhất kết quả, ưu tiên đoạn đúng khoá, ngành của sinh viên (đoạn khớp hoặc áp dụng chung đứng trước đoạn của khoá/ngành khác, không bỏ đoạn nào). Tắt = bỏ bước ưu tiên này. Kho chưa có dữ liệu `audiences` thì cờ không đổi kết quả. |
| `CACHE_TTL_DAYS` | `7` | Tham số | Thời hạn cache (1..90 ngày). |
| `RELATED_QUESTIONS_COUNT` | `3` | Tham số | Số câu hỏi liên quan sinh sau mỗi câu trả lời có căn cứ (CN04); 0 = tắt. |
| `RELATED_POOL_SIZE` | `10` |  | Số đoạn sau xếp hạng lại giữ lại làm tập để bốc câu hỏi liên quan (1..50). Chỉ cấu hình qua biến môi trường, không lưu trong `config_store` hay hiện trên trang Cấu hình; không đổi số đoạn đưa vào câu trả lời (`RETRIEVAL_DEFAULT_TOP_K`). |
| `RELATED_CHECK_ENABLED` | `true` | Tham số | Chạy thử từng câu hỏi liên quan (đủ luồng, cùng hồ sơ và lịch sử hội thoại) sau khi câu trả lời đã hiện; chỉ câu đạt trạng thái đã trả lời mới được hiện. Mỗi lượt tốn thêm tối đa `RELATED_QUESTIONS_COUNT` lần chạy. Tắt = không hiện câu hỏi liên quan nào (không hiện câu chưa chạy thử). |
| `RELATED_CHECK_DEADLINE_SECONDS` | `20` |  | Hạn thời gian chung (1..120 giây) cho lượt chạy thử các câu hỏi liên quan của một câu trả lời; câu chưa chạy xong bị bỏ. |
| `SUGGESTION_CHECK_INTERVAL_SECONDS` | `60` |  | Chu kỳ (giây) luồng nền quét và chạy thử câu hỏi phổ biến với hồ sơ trống và mọi khóa/ngành của sinh viên thật; quản trị viên lưu câu thì quét ngay. 0 = không chạy luồng nền (câu mới nằm ở trạng thái đang kiểm tra cho tới khi chạy script seed hoặc bật lại). |
| `ADVISORY_ENABLED` | `true` | Tham số | QT5: nối câu khuyến cáo đối chiếu văn bản gốc khi câu hỏi hoặc các đoạn đã dùng chạm chủ đề quan trọng (học phí, lệ phí, hạn nộp, thời hạn, điều kiện tốt nghiệp). Khuyến cáo do code nối sau khi câu trả lời được phân loại là đã trả lời; câu không đủ căn cứ và câu bị từ chối không kèm. Tắt = không nối. |

## Đánh giá (Ragas)

Chỉ dùng khi chạy `evaluation.ragas_eval`.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `RAGAS_JUDGE_MODEL` | `gpt-4.1-mini` |  | Model chấm điểm. |
| `RAGAS_JUDGE_BASE_URL` | (trống) |  | Provider tương thích OpenAI cho model chấm, ví dụ `https://openrouter.ai/api/v1`; trống = OpenAI + `OPENAI_API_KEY`. |
| `RAGAS_JUDGE_API_KEY` | (trống) |  | Khoá cho provider trên. |
| `RAGAS_JUDGE_TEMPERATURE` | (trống) |  | Ghi đè temperature (model suy luận cố định temperature, ví dụ `1.0`). |
| `RAGAS_JUDGE_TOP_P` | (trống) |  | Ghi đè top_p. |
| `RAGAS_JUDGE_MAX_TOKENS` | (trống) |  | Ghi đè max_tokens. |
| `RAGAS_EMBEDDING_MODEL` | `text-embedding-3-small` |  | Model nhúng của Ragas. |
| `RAGAS_EMBEDDING_BASE_URL` | (trống) |  | Provider tương thích OpenAI cho embedding Ragas; trống = OpenAI + `OPENAI_API_KEY`. |
| `RAGAS_EMBEDDING_API_KEY` | (trống) |  | Khoá cho provider trên. |

## Triển khai và bảo mật

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` |  | Origin frontend được gọi API, phân tách bằng dấu phẩy. |
| `COOKIE_SECURE` | `false` |  | Đặt `true` khi chạy HTTPS (áp dụng cookie `ptit_admin`, `ptit_user`). |
| `TRUSTED_PROXY_IPS` | (trống) |  | Reverse proxy (IP/CIDR, phân tách bằng dấu phẩy) được tin `X-Forwarded-For` để lấy IP thật cho giới hạn đăng nhập/chat. Trống = IP kết nối trực tiếp (sau proxy thì mọi người dùng chung IP proxy). `docker-compose.yml` mặc định các dải private. |
| `LLM_BASE_URL_ALLOWLIST` | (trống) |  | Origin (`scheme://host[:port]`, phân tách bằng dấu phẩy, cho phép host wildcard như `https://*.openai.azure.com`) được dùng làm base URL LLM/embedding/reranker đặt từ giao diện. Trống = `https://api.openai.com`, các rerank API công khai (Cohere, Jina, các vùng Qwen/DashScope) và origin của `OPENAI_BASE_URL`, `OPENAI_COMPATIBLE_BASE_URL`, `AZURE_OPENAI_ENDPOINT`, `RERANKER_BASE_URL`. Giá trị khác rỗng thay toàn bộ danh sách này. |
| `CONFIG_ENCRYPTION_KEY` | (trống) |  | Khoá Fernet mã hoá API key admin lưu từ giao diện. Trống/sai thì từ chối lưu API key (cài đặt khác vẫn lưu). Xoay khoá: đặt khoá mới trước, phân tách bằng dấu phẩy với khoá cũ; lần lưu sau mã hoá lại. Mất khoá thì không đọc được key đã lưu (backend quay về key trong `.env`). |

### Tài khoản admin

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `ADMIN_EMAIL` | (trống) |  | Email đăng nhập admin trên trang `/login` chung. Thiếu email hoặc mật khẩu thì tắt đăng nhập admin, mọi API admin trả 401. |
| `ADMIN_PASSWORD` | (trống) |  | Mật khẩu admin (dài, không dùng lại). |
| `ADMIN_SESSION_SECRET` | (trống) |  | Khoá ký cookie `ptit_admin`. Trống = sinh khoá tạm lúc khởi động, mọi phiên admin mất khi restart. |
| `ADMIN_SESSION_TTL_HOURS` | `12.0` |  | Thời hạn phiên admin (giờ). |

### Tài khoản sinh viên

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `USER_SESSION_SECRET` | (trống) |  | Khoá ký cookie `ptit_user`, phải khác `ADMIN_SESSION_SECRET`. Trống = sinh khoá tạm, mọi người dùng bị đăng xuất khi restart. |
| `USER_SESSION_TTL_DAYS` | `30.0` |  | Thời hạn phiên sinh viên (ngày). |
| `USER_AUTH_MAX_FAILURES` | `5` |  | Quá N lần thất bại trong cửa sổ thì trả 429 (đăng nhập theo IP + mã sinh viên). |
| `USER_AUTH_WINDOW_SECONDS` | `300.0` |  | Cửa sổ đếm thất bại (giây). |
| `SHELL_SHARED_SECRET` | (trống) |  | Khoá HMAC chung với ứng dụng vỏ (WebView), ký `student_code\|full_name\|timestamp`. Trống = `POST /api/auth/shell` trả 503. |
| `SHELL_TOKEN_MAX_AGE_SECONDS` | `60` |  | Danh tính đã ký cũ hơn số giây này bị từ chối; mỗi danh tính kèm nonce chỉ dùng được một lần. |

Các biến chỉ máy chủ giả lập app trường (`shell/school-server`) đọc, dùng khi demo:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SCHOOL_SERVER_PORT` | `8787` | Cổng máy chủ giả lập. |
| `SHELL_DEMO_STUDENT_CODE` | `B24DCCN001` | Mã sinh viên đang đăng nhập app trường. |
| `SHELL_DEMO_FULL_NAME` | (trống) | Họ tên sinh viên; trống = tên mẫu trong `server.mjs`. |

### Chống lạm dụng chat (`/api/chat`, `/api/chat/stream`)

Bộ đếm nằm trong bộ nhớ tiến trình backend (một worker uvicorn) và reset khi restart; nhiều worker/instance thì mỗi cái đếm riêng.

| Biến | Mặc định | Admin | Ý nghĩa |
|---|---|---|---|
| `CHAT_MESSAGE_MAX_CHARS` | `2000` |  | Độ dài câu hỏi tối đa (ký tự, tính cả khoảng trắng); dài hơn trả 422. |
| `CHAT_RATE_LIMIT_ENABLED` | `true` |  | `false` thì bỏ hạn mức theo người dùng/IP và khoá một-lượt-một-lúc (vẫn kiểm tra độ dài). |
| `CHAT_RATE_OWNER_PER_MINUTE` | `10` |  | Số câu mỗi phút cho một người dùng (tài khoản sinh viên); vượt trả 429 + `Retry-After`. Giá trị ≤ 0 tắt riêng hạn mức này. Admin đã đăng nhập bỏ qua hạn mức. |
| `CHAT_RATE_OWNER_PER_DAY` | `200` |  | Số câu mỗi ngày cho một người dùng. |
| `CHAT_RATE_IP_PER_MINUTE` | `60` |  | Số câu mỗi phút cho một IP (chặn xoá cookie để reset). Đặt cao hơn hạn mức người dùng vì nhiều sinh viên có thể chung IP (wifi trường, NAT). IP lấy theo `TRUSTED_PROXY_IPS`. |
| `CHAT_RATE_IP_PER_DAY` | `2000` |  | Số câu mỗi ngày cho một IP. |
| `CHAT_ACTIVE_SLOT_TTL_SECONDS` | `600.0` |  | Mỗi người dùng chỉ một câu trả lời cùng lúc; khoá tự hết hạn sau số giây này nếu không được nhả. |
| `CHAT_RATE_LIMIT_MAX_KEYS` | `100000` |  | Số người dùng/IP tối đa theo dõi mỗi hạn mức; vượt thì bỏ mục ít dùng nhất. |
