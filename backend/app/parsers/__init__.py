"""Public document parsing API shared by ingestion, uploads and previews."""

import inspect
import logging
from pathlib import Path

from app.parsers.base import DocumentParseError, DocumentParser, ProgressCallback
from app.parsers.docling import DoclingParser
from app.parsers.llamaparse import LlamaParseParser, llamaparse_available
from app.parsers.normalize import normalize_markdown
from app.parsers.registry import ParserRegistry
from app.parsers.text import TextParser

logger = logging.getLogger(__name__)


def build_registry() -> ParserRegistry:
    # Registration order sets the defaults: Docling stays the PDF/DOCX default and
    # LlamaParse is only an opt-in alternative when configured.
    parsers: list[DocumentParser] = [TextParser(), DoclingParser()]
    if llamaparse_available():
        parsers.append(LlamaParseParser())
    return ParserRegistry(parsers)


registry = build_registry()


def get_supported_extensions() -> frozenset[str]:
    return registry.supported_extensions


def get_parser_name(path: Path, parser_name: str | None = None) -> str:
    """Name of the parser that read_document_text would use for these arguments."""
    return registry.get_parser(path, parser_name=parser_name).name


def resolve_parser_name(path: Path, stored: str | None) -> str | None:
    """Return a document's stored parser while it still handles the file, else None (default)."""
    if not stored:
        return None
    try:
        registry.get_parser(path, parser_name=stored)
        return stored
    except DocumentParseError:
        pass
    logger.warning("Parser %r đã lưu cho %s không còn khả dụng; dùng parser mặc định.", stored, path.name)
    return None


def read_document_text(
    path: Path,
    *,
    convert: bool = True,
    parser_name: str | None = None,
    on_progress: ProgressCallback | None = None,
    ocr: bool | None = None,
) -> str | None:
    """Read a document to Markdown.

    ``ocr``: bật/tắt OCR cho riêng lượt này; None = theo ``DOCLING_OCR_ENABLED``. Parser không
    hỗ trợ tùy chọn này (text, LlamaParse tự OCR trên đám mây) nhận đúng tham số cũ.
    """
    parser = registry.get_parser(path, parser_name=parser_name)
    options: dict = {"convert": convert}
    if ocr is not None and _parser_accepts_ocr(parser):
        options["ocr"] = ocr
    if on_progress is not None:
        on_progress(8, "Đang đọc tài liệu")
    if on_progress is not None and _parser_accepts_progress(parser):
        text = parser.parse(path, on_progress=on_progress, **options)
    else:
        text = parser.parse(path, **options)
    if on_progress is not None:
        on_progress(92, "Đang chuẩn hóa Markdown")
    # One heading hierarchy for every parser, so chunk section paths do not depend on
    # which parser or export produced the Markdown.
    return normalize_markdown(text) if text is not None else None


def _parser_accepts_progress(parser: DocumentParser) -> bool:
    """Third-party parsers may still implement the old two-argument parse()."""
    try:
        return "on_progress" in inspect.signature(parser.parse).parameters
    except (TypeError, ValueError):
        return False


def _parser_accepts_ocr(parser: DocumentParser) -> bool:
    """Parser không dùng Docling (text, LlamaParse) không nhận tùy chọn OCR theo lượt."""
    try:
        return "ocr" in inspect.signature(parser.parse).parameters
    except (TypeError, ValueError):
        return False


def parser_supports_ocr(path: Path, parser_name: str | None = None) -> bool:
    """Parser của tệp này có nhận tùy chọn OCR theo lượt không."""
    try:
        return _parser_accepts_ocr(registry.get_parser(path, parser_name=parser_name))
    except DocumentParseError:
        return False


__all__ = [
    "DoclingParser",
    "DocumentParseError",
    "DocumentParser",
    "LlamaParseParser",
    "ParserRegistry",
    "ProgressCallback",
    "TextParser",
    "build_registry",
    "get_parser_name",
    "get_supported_extensions",
    "normalize_markdown",
    "parser_supports_ocr",
    "read_document_text",
    "registry",
    "resolve_parser_name",
]
