import logging
import re
from collections.abc import Collection, Iterator

from app.core.config import settings
from app.generation.citations import numbered_contexts, public_citations
from app.generation.prompts import SYSTEM_PROMPT, build_context_prompt
from app.generation.refusal import CITATION_RE, NO_CONTEXT_ANSWER, is_refusal
from app.llm import (
    CONTENT_DELTA,
    BaseLLMProvider,
    LLMBudget,
    LLMStreamError,
    OpenAICompatibleProvider,
    StreamDelta,
    describe_error,
    get_llm_provider,
)
from app.llm.base import error_status_code

logger = logging.getLogger(__name__)

# Lý do trả câu trả lời dự phòng extractive (BE-12): chỉ giữ cho chế độ dev/eval chưa cấu hình LLM.
# Khi LLM đã cấu hình nhưng lỗi, trả lỗi để route chuyển answer_status=error thay vì nối đoạn thô.
FALLBACK_NOT_CONFIGURED = "not_configured"
_FALLBACK_INTROS = {
    FALLBACK_NOT_CONFIGURED: "Chưa cấu hình mô hình ngôn ngữ (LLM) nên mình trả về các đoạn liên quan nhất:",
}

# Model không hỗ trợ mức suy luận (ví dụ gpt-4.1-mini với `reasoning_effort`, Gemini
# 2.0 với `thinkingConfig`) trả 400/422: gửi lại một lần không kèm tham số đó.
_UNSUPPORTED_PARAM_STATUS = frozenset({400, 422})


def _effort_kwargs(reasoning_effort: str | None) -> dict[str, str]:
    return {"reasoning_effort": reasoning_effort} if reasoning_effort else {}


def _rejected_effort(exc: Exception, reasoning_effort: str | None) -> bool:
    if not reasoning_effort or error_status_code(exc) not in _UNSUPPORTED_PARAM_STATUS:
        return False
    logger.info(
        "LLM rejected reasoning_effort=%s (%s); retrying without it.", reasoning_effort, describe_error(exc)
    )
    return True


def _query_effort_kwargs(llm: BaseLLMProvider, reasoning_effort: str | None) -> dict:
    """Tham số mức suy luận của bước xử lý truy vấn.

    "none" với máy chủ tương thích OpenAI gửi thêm ``enable_thinking: false`` cho model thinking
    (Qwen3, GLM...) chạy sau vLLM/SGLang, vốn không đọc ``reasoning_effort``.
    """
    kwargs: dict = dict(_effort_kwargs(reasoning_effort))
    if reasoning_effort == "none" and isinstance(llm, OpenAICompatibleProvider):
        kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
    return kwargs


# (loại provider, model, mức) đã bị model từ chối ở bước xử lý truy vấn: lần sau không gửi,
# để model không hỗ trợ (ví dụ gpt-4.1-mini) không tốn thêm một request 400 mỗi bước.
_rejected_query_efforts: set[tuple[str, str, str]] = set()


def generate_query_step(
    llm: BaseLLMProvider,
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    temperature: float = 0.0,
    budget: LLMBudget | None = None,
) -> str:
    """Gọi LLM cho một bước xử lý truy vấn (sửa câu, rewrite, multi-query).

    Gửi kèm ``settings.query_llm_reasoning_effort``; model trả 400/422 vì tham số này thì gọi
    lại một lần không kèm nó (vẫn giữ ``enable_thinking: false``) và nhớ để lần sau không gửi.
    """
    effort = settings.query_llm_reasoning_effort
    key = (type(llm).__name__, str(getattr(llm, "model_name", "")), effort or "")
    kwargs = _query_effort_kwargs(llm, effort)
    if key in _rejected_query_efforts:
        kwargs.pop("reasoning_effort", None)
    try:
        return llm.generate(messages, temperature=temperature, max_tokens=max_tokens, budget=budget, **kwargs)
    except Exception as exc:
        if "reasoning_effort" not in kwargs or not _rejected_effort(exc, effort):
            raise
        _rejected_query_efforts.add(key)
    kwargs.pop("reasoning_effort")
    return llm.generate(messages, temperature=temperature, max_tokens=max_tokens, budget=budget, **kwargs)


def answer_with_llm(
    question: str,
    contexts: list[dict],
    history: list[dict[str, str]] | None = None,
    provider: BaseLLMProvider | None = None,
    budget: LLMBudget | None = None,
    reasoning_effort: str | None = None,
) -> str:
    """``reasoning_effort``: một giá trị của ``REASONING_EFFORTS``; None = model tự quyết."""
    if not contexts:
        return NO_CONTEXT_ANSWER

    llm = provider or get_llm_provider()
    if not llm.is_configured():
        return _extractive_answer(contexts, FALLBACK_NOT_CONFIGURED)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_context_prompt(question, contexts, history)},
    ]
    try:
        answer = llm.generate(
            messages, temperature=settings.llm_temperature, budget=budget, **_effort_kwargs(reasoning_effort)
        )
    except Exception as exc:
        if not _rejected_effort(exc, reasoning_effort):
            logger.warning("LLM generation failed: %s.", describe_error(exc))
            raise
        try:
            answer = llm.generate(messages, temperature=settings.llm_temperature, budget=budget)
        except Exception as retry_exc:
            logger.warning("LLM generation failed: %s.", describe_error(retry_exc))
            raise

    return _normalize_answer_citations(answer, contexts)


def stream_answer_deltas_with_llm(
    question: str,
    contexts: list[dict],
    history: list[dict[str, str]] | None = None,
    provider: BaseLLMProvider | None = None,
    budget: LLMBudget | None = None,
    reasoning_effort: str | None = None,
) -> Iterator[StreamDelta]:
    """Yield typed answer deltas (content + reasoning) as they arrive.

    ``reasoning_effort`` như ở ``answer_with_llm``; model từ chối tham số này trước
    token đầu tiên thì stream lại không kèm nó.

    - Lỗi (trước hay sau token đầu tiên): raise :class:`LLMStreamError` để caller
      (ví dụ ``/chat/stream``) lưu trạng thái lỗi và phát event báo lỗi.
    """
    if not contexts:
        yield StreamDelta(kind=CONTENT_DELTA, text=NO_CONTEXT_ANSWER)
        return

    llm = provider or get_llm_provider()
    if not llm.is_configured():
        yield StreamDelta(kind=CONTENT_DELTA, text=_extractive_answer(contexts, FALLBACK_NOT_CONFIGURED))
        return

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_context_prompt(question, contexts, history)},
    ]
    emitted = 0
    try:
        try:
            for delta in llm.generate_stream_deltas(
                messages, temperature=settings.llm_temperature, budget=budget, **_effort_kwargs(reasoning_effort)
            ):
                emitted += 1
                yield delta
        except Exception as exc:
            if emitted or not _rejected_effort(exc, reasoning_effort):
                raise
            for delta in llm.generate_stream_deltas(messages, temperature=settings.llm_temperature, budget=budget):
                emitted += 1
                yield delta
    except Exception as exc:
        if emitted == 0:
            logger.warning("LLM streaming failed before first token: %s.", describe_error(exc))
        else:
            logger.warning("LLM streaming failed after %d token(s): %s.", emitted, describe_error(exc))
        # Không nhét thông điệp của provider vào lỗi: chỉ tên lớp + mã HTTP.
        status = error_status_code(exc)
        raise LLMStreamError(
            f"LLM streaming failed: {type(exc).__name__}" + (f" (HTTP {status})" if status is not None else ""),
            status_code=status,
        ) from exc


def stream_answer_with_llm(
    question: str,
    contexts: list[dict],
    history: list[dict[str, str]] | None = None,
    provider: BaseLLMProvider | None = None,
    budget: LLMBudget | None = None,
    reasoning_effort: str | None = None,
) -> Iterator[str]:
    """Yield answer text deltas only (reasoning deltas are filtered out)."""
    for delta in stream_answer_deltas_with_llm(
        question, contexts, history=history, provider=provider, budget=budget, reasoning_effort=reasoning_effort
    ):
        if delta.kind == CONTENT_DELTA:
            yield delta.text


_MD_LINE_PREFIX_RE = re.compile(r"^\s{0,3}(?:#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)")


def is_extractive_fallback(answer: str) -> bool:
    """True nếu câu trả lời là đoạn trích dự phòng khi chưa cấu hình LLM."""
    return bool(answer) and answer.startswith(_FALLBACK_INTROS[FALLBACK_NOT_CONFIGURED])


def _clean_extractive_lines(raw: str) -> str:
    cleaned: list[str] = []
    for line in raw.splitlines():
        current = line.strip()
        while current:
            stripped = _MD_LINE_PREFIX_RE.sub("", current, count=1).strip()
            if stripped == current:
                break
            current = stripped
        if current:
            cleaned.append(current)
    return " ".join(cleaned)


def _extractive_answer(contexts: list[dict], reason: str = FALLBACK_NOT_CONFIGURED) -> str:
    excerpts = []
    for item, (citation_id, _) in zip(contexts[:3], numbered_contexts(contexts)[:3]):
        text = _clean_extractive_lines(item["text"])
        excerpts.append(f"- {text[:700]} [{citation_id}]")

    return _FALLBACK_INTROS[reason] + "\n" + "\n".join(excerpts)


def _normalize_answer_citations(answer: str, contexts: list[dict]) -> str:
    """Remove invented citation numbers; never add one (RAG-22).

    Câu từ chối mất mọi ``[n]``. Câu trả lời không có ``[n]`` được giữ nguyên: số
    citation tự gắn (trước đây là ``[1]``) trỏ vào nguồn không hỗ trợ câu đó.
    """
    valid_ids = {citation["citation_id"] for citation in public_citations(contexts)}
    if is_refusal(answer, valid_ids):
        return _strip_citations(answer, keep_ids=())
    return _strip_citations(answer, keep_ids=valid_ids)


def _strip_citations(answer: str, keep_ids: Collection[int]) -> str:
    def replace(match: re.Match[str]) -> str:
        return match.group(0) if int(match.group(2)) in keep_ids else ""

    # Xóa cả khoảng trắng ngay trước [n] để không để lại "tài liệu ." sau khi bỏ số.
    return re.sub(rf"([ \t]*){CITATION_RE.pattern}", replace, answer).strip()
