"""Kết nối Neo4j: tạo driver khi cần, giới hạn thời gian đọc, ngắt mạch khi máy chủ lỗi.

Đồ thị là bản sao tùy chọn (ADR 0003) nên mọi lỗi ở đây chỉ được làm lượt hỏi bỏ qua đồ thị:
:class:`GraphUnavailable` mang ``reason`` để ghi vào thông tin gỡ lỗi. Import ``neo4j`` nằm trong
hàm tạo driver, tắt các cờ đồ thị thì module này không mở kết nối nào.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import contextmanager
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

REASON_NOT_CONFIGURED = "not_configured"
REASON_TIMEOUT = "timeout"
REASON_ERROR = "graph_error"
REASON_COOLDOWN = "graph_cooldown"
# Vừa lỗi thì các lượt sau bỏ qua đồ thị ngay trong khoảng này, không chờ hết thời gian lần nữa.
COOLDOWN_SECONDS = 30.0
WRITE_TIMEOUT_SECONDS = 120.0


class GraphUnavailable(RuntimeError):
    """Không dùng được đồ thị trong lượt này; ``reason`` là mã ngắn, không chứa chi tiết kết nối."""

    def __init__(self, reason: str, message: str = "") -> None:
        super().__init__(message or reason)
        self.reason = reason


def is_configured() -> bool:
    return bool(settings.neo4j_uri and settings.neo4j_password)


def _create_driver() -> Any:
    from neo4j import GraphDatabase

    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
        connection_timeout=2.0,
        connection_acquisition_timeout=2.0,
        max_transaction_retry_time=5.0,
        notifications_min_severity="OFF",
    )


@contextmanager
def _translate_errors() -> Iterator[None]:
    """Đổi lỗi kết nối/xác thực của driver thành GraphUnavailable; lỗi Cypher giữ nguyên để sửa mã."""
    from neo4j.exceptions import AuthError, DriverError, TransientError

    try:
        yield
    except AuthError as exc:
        raise GraphUnavailable(REASON_ERROR, "Neo4j từ chối tài khoản hoặc mật khẩu.") from exc
    except (DriverError, TransientError) as exc:
        raise GraphUnavailable(REASON_ERROR, "Không kết nối được Neo4j hoặc máy chủ đang bận.") from exc


class GraphClient:
    def __init__(self, driver_factory: Callable[[], Any] = _create_driver) -> None:
        self._driver_factory = driver_factory
        self._driver: Any = None
        self._lock = threading.Lock()
        self._down_until = 0.0
        # Đọc chạy ở luồng phụ để hết giờ là trả về ngay, kể cả khi socket còn treo.
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="graph-read")

    def _get_driver(self) -> Any:
        with self._lock:
            if self._driver is None:
                self._driver = self._driver_factory()
            return self._driver

    def read(self, query: str, params: dict | None = None, *, timeout: float) -> list[dict]:
        """Chạy một truy vấn chỉ đọc; quá ``timeout`` giây hoặc lỗi thì ném GraphUnavailable."""
        if time.monotonic() < self._down_until:
            raise GraphUnavailable(REASON_COOLDOWN)
        if timeout <= 0:
            raise GraphUnavailable(REASON_TIMEOUT)
        future = self._executor.submit(self._read, query, params or {}, timeout)
        try:
            return future.result(timeout=timeout)
        except FutureTimeout as exc:
            future.cancel()
            self._trip(REASON_TIMEOUT, exc)
            raise GraphUnavailable(REASON_TIMEOUT) from exc
        except Exception as exc:
            self._trip(REASON_ERROR, exc)
            raise GraphUnavailable(REASON_ERROR) from exc

    def _read(self, query: str, params: dict, timeout: float) -> list[dict]:
        from neo4j import READ_ACCESS, Query

        with self._get_driver().session(default_access_mode=READ_ACCESS) as session:
            return session.run(Query(query, timeout=timeout), params).data()

    def write(self, work: Callable[[Any], Any]) -> Any:
        """Chạy ``work(tx)`` trong một giao dịch ghi (lệnh dựng, tác vụ nền)."""
        from neo4j import unit_of_work

        with _translate_errors(), self._get_driver().session() as session:
            return session.execute_write(unit_of_work(timeout=WRITE_TIMEOUT_SECONDS)(work))

    def schema(self, statements: list[str]) -> None:
        with _translate_errors(), self._get_driver().session() as session:
            for statement in statements:
                session.run(statement).consume()

    def close(self) -> None:
        with self._lock:
            driver, self._driver = self._driver, None
        if driver is not None:
            driver.close()

    def _trip(self, reason: str, exc: BaseException) -> None:
        self._down_until = time.monotonic() + COOLDOWN_SECONDS
        # Không ghi thông điệp của driver: có thể chứa địa chỉ và tài khoản.
        logger.warning("Bỏ qua đồ thị tri thức trong %.0f giây (%s: %s)", COOLDOWN_SECONDS, reason, type(exc).__name__)


class TurnReader:
    """Đọc đồ thị cho một lượt hỏi, mọi truy vấn chung ``GRAPH_QUERY_TIMEOUT_MS``."""

    def __init__(self, client: GraphClient, budget_ms: int | None = None) -> None:
        self._client = client
        self._remaining = (budget_ms if budget_ms is not None else settings.graph_query_timeout_ms) / 1000
        self.elapsed_ms = 0

    def __call__(self, query: str, params: dict | None = None) -> list[dict]:
        started = time.perf_counter()
        try:
            return self._client.read(query, params, timeout=self._remaining)
        finally:
            spent = time.perf_counter() - started
            self._remaining -= spent
            self.elapsed_ms += round(spent * 1000)


_client: GraphClient | None = None
_client_config: tuple | None = None
_client_lock = threading.Lock()


def get_graph_client() -> GraphClient:
    """Client dùng chung theo cấu hình hiện tại; chưa đặt mật khẩu thì ném GraphUnavailable."""
    global _client, _client_config
    if not is_configured():
        raise GraphUnavailable(REASON_NOT_CONFIGURED, "Chưa đặt NEO4J_PASSWORD.")
    config = (settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
    with _client_lock:
        if _client is None or _client_config != config:
            if _client is not None:
                _client.close()
            _client, _client_config = GraphClient(), config
        return _client


def close_graph_client() -> None:
    global _client, _client_config
    with _client_lock:
        if _client is not None:
            _client.close()
        _client, _client_config = None, None
