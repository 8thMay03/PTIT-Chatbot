from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.api.routes_quyen import router as quyen_router
from app.core.config import settings
from app.core.config_store import load_persisted_config
from app.core.model_profiles import load_selected_embedding_at_startup
from app.db import init_db
from app.embeddings import embedding_runtime
from app.graph.client import close_graph_client
from app.graph.sync import warm_up_in_background as warm_up_graph
from app.ingestion import pipeline as ingestion_pipeline_module
from app.suggestions.verifier import suggestion_verifier


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Áp cấu hình admin đã lưu trong DB lên trên .env. Chạy ở lifespan (không phải lúc
    # import) để test dùng TestClient(app) không đọc cấu hình từ DB dev.
    load_persisted_config()
    # Embedder không tạo lúc import (thiếu key không làm sập app): áp profile embedding
    # đã chọn, rồi thử tạo embedder một lần. Lỗi chỉ ghi log; /api/health báo trạng thái
    # và route cần embedding trả 503.
    load_selected_embedding_at_startup()
    embedding_runtime.warm_up()
    # Vector tạo trước khi có chữ ký embedding được coi là của mô hình vừa khởi động.
    ingestion_pipeline_module.adopt_unsigned_vectors()
    # Chạy thử câu hỏi phổ biến ở luồng nền (SUGGESTION_CHECK_INTERVAL_SECONDS = 0 thì không chạy).
    suggestion_verifier.start()
    # Cờ đồ thị tắt thì không mở kết nối nào.
    warm_up_graph()
    try:
        yield
    finally:
        suggestion_verifier.stop()
        close_graph_client()


def create_app() -> FastAPI:
    app = FastAPI(title="PTIT RAG Chatbot API", version="0.1.0", lifespan=lifespan)
    init_db()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router, prefix="/api")
    app.include_router(quyen_router, prefix="/api")
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="localhost",
        port=8000,
        reload=True,
        log_level="info",
    )
