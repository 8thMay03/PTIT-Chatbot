import logging
import math
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.config import settings
from app.generation.citations import public_citations
from app.generation.confidence import assess_context, thresholds_from_settings
from app.generation.llm import answer_with_llm, finalize_prebuilt_answer
from app.generation.multi_query import VietnameseMultiQueryGenerator
from app.generation.query_corrector import QueryCorrectionResult
from app.generation.query_decomposer import (
    QueryDecompositionResult,
    VietnameseQueryDecomposer,
)
from app.generation.query_rewriter import VietnameseQueryRewriter
from app.generation.refusal import NO_CONTEXT_ANSWER, is_refusal
from app.guardrails import (
    check_scope,
    contains_prompt_injection,
    filter_safe_history,
    refusal_answer,
)
from app.retrieval import Retriever, retriever
from app.retrieval.audience import (
    AudienceTarget,
    UserContext,
    audience_first,
    build_target,
    effective_rows,
    has_mismatch,
    prioritize,
    prioritized_cut,
)
from app.retrieval.multi_query import fuse_multi_query_results, merge_decomposed_results
from app.retrieval.reranker import API_RERANK_PROVIDERS, Reranker

if TYPE_CHECKING:
    from app.graph.curriculum_answer import CurriculumAnswerer, CurriculumOutcome
    from app.graph.regulation_search import GraphExtra, RegulationSearch

logger = logging.getLogger(__name__)

DEBUG_CHUNK_FIELDS = (
    "chunk_id",
    "document_id",
    "source",
    "source_name",
    "heading",
    "section_path",
    "chunk_index",
    "parent_id",
    "parent_index",
    "child_index",
    "evidence_text",
    "matched_child_ids",
    "matched_child_count",
    "text",
    "score",
    "vector_score",
    "bm25_score",
    "bm25_norm_score",
    "bm25_folded_norm_score",
    "bm25_index",
    "rrf_score",
    "rerank_score",
    "query_hits",
    # QT4: mức khớp đối tượng (match/general/mismatch) khi lượt có đích so khớp.
    "audience_match",
    # A1: văn bản chính thức — tra được vì sao thứ tự đổi khi bật ưu tiên văn bản.
    "is_official",
)


def _debug_chunk(context: dict, rank: int) -> dict:
    """Build a JSON-safe snapshot of a retrieved chunk for persisted debugging."""
    snapshot = {"rank": rank}
    for field in DEBUG_CHUNK_FIELDS:
        value = context.get(field)
        if value is not None:
            snapshot[field] = float(value) if field.endswith("score") else value
    return snapshot


from app.llm import BaseLLMProvider, LLMBudget

# Trạng thái câu trả lời lưu ở messages.answer_status (mục 2.6, CHECK ck_messages_answer_status).
ANSWERED = "answered"
OUT_OF_SCOPE = "out_of_scope"
INJECTION = "injection"
NO_CONTEXT = "no_context"
ERROR = "error"


def blocked_answer_status(reason: str) -> str:
    """Lý do guardrail chặn → answer_status; chèn lệnh tách riêng để admin lọc được (CN09)."""
    return INJECTION if reason == "prompt_injection" else OUT_OF_SCOPE


@dataclass(frozen=True)
class CandidateSet:
    """Ứng viên của một lượt truy xuất, trước rerank.

    ``per_query_sets`` chỉ có khi câu được phân rã: mỗi truy vấn con giữ tập ứng viên riêng để
    rerank theo đúng ý của nó; câu đơn ý để ``None`` (rerank trên tập đã fuse).
    """

    contexts: list[dict]
    unsafe_context_count: int
    per_query_sets: list[list[dict]] | None = None


@dataclass(frozen=True)
class PreparedQuery:
    """Kết quả prepare_query: câu đã chuẩn hóa và viết lại, hoặc trạng thái chặn của guardrail."""

    question: str
    rewritten_query: str
    correction_fields: dict
    guardrail: dict
    # None: câu được phép truy xuất; ngược lại là out_of_scope / injection.
    answer_status: str | None
    user_context: UserContext | None = None
    # Câu nối tiếp hội thoại: câu gốc thiếu ngữ cảnh, chỉ câu đã viết lại mới đủ nghĩa.
    follow_up: bool = False

    @property
    def graph_question(self) -> str:
        """Câu để tra tên trong đồ thị. Bước sửa câu có thể đổi tên học phần ("van vat may" → "vẫn vật
        lý", "CTDL&GT" → "ctdl>"), còn đồ thị tự nhận tên viết tắt và không dấu, nên dùng câu gốc."""
        return self.rewritten_query if self.follow_up else self.question

    @property
    def allowed(self) -> bool:
        return self.answer_status is None

    def result(
        self,
        *,
        contexts: list[dict],
        retrieval_debug: dict,
        strong_context: bool,
        related_pool: list[dict] | None = None,
        prebuilt_answer: str | None = None,
    ) -> dict:
        """``prebuilt_answer``: câu trả lời hệ thống đã viết xong từ ``contexts`` (``[n]`` theo
        ``numbered_contexts``). Có thì caller phát luôn câu này thay vì gọi LLM viết."""
        if not self.allowed:
            status = self.answer_status
        else:
            # None: còn chờ LLM và bước kiểm câu trả lời quyết định (answered / no_context / error).
            status = None if strong_context else NO_CONTEXT
        return {
            "contexts": contexts,
            "related_pool": related_pool if related_pool is not None else [],
            "retrieval_debug": retrieval_debug,
            "strong_context": strong_context,
            "guardrail_allowed": self.allowed,
            "rewritten_query": self.rewritten_query,
            "answer_status": status,
            # Hồ sơ của lượt, để caller sinh câu trả lời truyền tường minh vào prompt (QT4).
            "user_context": self.user_context,
            "prebuilt_answer": prebuilt_answer if strong_context else None,
        }


class RagChain:
    def __init__(
        self,
        retriever_: Retriever | None = None,
        query_rewriter: VietnameseQueryRewriter | None = None,
        multi_query_generator: VietnameseMultiQueryGenerator | None = None,
        reranker: Reranker | None = None,
        llm_provider: BaseLLMProvider | None = None,
        query_decomposer: VietnameseQueryDecomposer | None = None,
        context_info_loader: Callable[[list[dict]], dict[str, dict]] | None = None,
        curriculum_answerer: "CurriculumAnswerer | None" = None,
        regulation_search: "RegulationSearch | None" = None,
    ) -> None:
        self._regulation_search = regulation_search
        self.retriever = retriever_ or retriever
        self.query_rewriter = query_rewriter or VietnameseQueryRewriter()
        self.multi_query_generator = multi_query_generator or VietnameseMultiQueryGenerator()
        self.reranker = reranker or Reranker()
        self.llm_provider = llm_provider
        self.query_decomposer = query_decomposer or VietnameseQueryDecomposer()
        # QT4: tên văn bản, ngày ban hành và đối tượng áp dụng của từng đoạn, nạp một lần cho cả
        # lượt. Mặc định mượn session của kho vector (như ``make_audience_loader``); bộ truy xuất
        # giả trong test không có session nên không truy vấn DB.
        self.context_info_loader = context_info_loader or _default_context_info_loader(self.retriever)
        self._curriculum_answerer = curriculum_answerer

    def answer(
        self,
        question: str,
        top_k: int = 4,
        history: list[dict[str, str]] | None = None,
        llm_provider: BaseLLMProvider | None = None,
        dataset_ids: list[str] | None = None,
        budget: LLMBudget | None = None,
        reasoning_effort: str | None = None,
        user_context: UserContext | None = None,
    ) -> dict:
        """``budget``: deadline chung cho mọi lời gọi LLM của lượt (None = không giới hạn).

        ``reasoning_effort`` chỉ áp dụng cho bước sinh câu trả lời, không cho rewrite/multi-query.
        """
        safe_history = filter_safe_history(history)
        result = self.retrieve_context(
            question,
            top_k=top_k,
            history=safe_history,
            dataset_ids=dataset_ids,
            budget=budget,
            user_context=user_context,
        )
        base = {
            "retrieval_debug": result["retrieval_debug"],
            "rewritten_query": result["rewritten_query"],
            "related_pool": result.get("related_pool") or [],
        }
        if not result["guardrail_allowed"]:
            # QT7: câu đòi dữ liệu cá nhân/giao dịch nhận câu từ chối riêng, chỉ đúng kênh.
            reason = (result["retrieval_debug"].get("guardrail") or {}).get("reason")
            return {
                "answer": refusal_answer(reason),
                "sources": [],
                "contexts": [],
                "answer_status": result["answer_status"],
                **base,
            }
        if not result["strong_context"]:
            return {"answer": NO_CONTEXT_ANSWER, "sources": [], "contexts": [], "answer_status": NO_CONTEXT, **base}

        prebuilt = result.get("prebuilt_answer")
        if prebuilt:
            answer = finalize_prebuilt_answer(prebuilt, result["contexts"])
        else:
            answer = answer_with_llm(
                question,
                result["contexts"],
                history=safe_history,
                provider=llm_provider or self.llm_provider,
                budget=budget,
                reasoning_effort=reasoning_effort,
                user_context=user_context,
            )
        # Câu từ chối không kèm nguồn: khối "nguồn" dưới câu từ chối là trích dẫn giả.
        refused = is_refusal(answer)
        return {
            "answer": answer,
            "sources": [] if refused else public_citations(result["contexts"]),
            "contexts": result["contexts"],
            "answer_status": NO_CONTEXT if refused else ANSWERED,
            **base,
        }

    def retrieve_context(
        self,
        question: str,
        top_k: int = 4,
        history: list[dict[str, str]] | None = None,
        dataset_ids: list[str] | None = None,
        budget: LLMBudget | None = None,
        user_context: UserContext | None = None,
    ) -> dict:
        """Run retrieval independently so callers can stream generation."""
        for event in self.iter_retrieve_context(
            question,
            top_k=top_k,
            history=history,
            dataset_ids=dataset_ids,
            budget=budget,
            user_context=user_context,
        ):
            if "result" in event:
                return event["result"]
        # iter_retrieve_context luôn kết thúc bằng event result nên không tới đây.
        raise RuntimeError("iter_retrieve_context ended without a result event.")

    def iter_retrieve_context(
        self,
        question: str,
        top_k: int = 4,
        history: list[dict[str, str]] | None = None,
        dataset_ids: list[str] | None = None,
        budget: LLMBudget | None = None,
        user_context: UserContext | None = None,
        trace: bool = False,
    ) -> Iterator[dict]:
        """Yield progress events for each retrieval stage, then the result.

        Mỗi event bước có dạng ``{"step": str, "detail": dict, "elapsed_ms": int}``
        (elapsed_ms là thời gian của chính bước đó). Event cuối cùng mang key
        ``"result"`` với đúng shape của :meth:`retrieve_context` để caller lấy
        kết quả mà không phải chạy lại retrieval. Gộp :meth:`iter_prepare_query`
        và :meth:`iter_answer_context` cho caller không dùng bộ nhớ đệm.
        """
        prepared: PreparedQuery | None = None
        for event in self.iter_prepare_query(question, history=history, budget=budget, user_context=user_context):
            if "prepared" in event:
                prepared = event["prepared"]
            else:
                yield event
        assert prepared is not None  # iter_prepare_query luôn kết thúc bằng event prepared
        yield from self.iter_answer_context(prepared, top_k=top_k, dataset_ids=dataset_ids, budget=budget, trace=trace)

    def prepare_query(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
        budget: LLMBudget | None = None,
        user_context: UserContext | None = None,
    ) -> PreparedQuery:
        """Chuẩn hóa → kiểm tra phạm vi/chèn lệnh → viết lại; chạy trước khi tra bộ nhớ đệm (CN13)."""
        for event in self.iter_prepare_query(question, history=history, budget=budget, user_context=user_context):
            if "prepared" in event:
                return event["prepared"]
        raise RuntimeError("iter_prepare_query ended without a prepared event.")

    def iter_prepare_query(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
        budget: LLMBudget | None = None,
        user_context: UserContext | None = None,
    ) -> Iterator[dict]:
        """Phát event ``guardrail`` và ``query_rewrite``, kết thúc bằng ``{"prepared": PreparedQuery}``."""
        timer = _StepTimer()

        def blocked(reason: str, correction_fields: dict | None = None, stage: str | None = None) -> dict:
            guardrail = {"allowed": False, "reason": reason}
            if stage:
                guardrail["stage"] = stage
            return {
                "prepared": PreparedQuery(
                    question=question,
                    rewritten_query="",
                    correction_fields=correction_fields or {},
                    guardrail=guardrail,
                    answer_status=blocked_answer_status(reason),
                    user_context=user_context,
                )
            }

        scope_allowed = True
        scope_reason = "disabled"
        if settings.guardrail_scope_enabled:
            scope = check_scope(question)
            scope_allowed = scope.allowed
            scope_reason = scope.reason
        yield timer.event("guardrail", {"allowed": scope_allowed, "reason": scope_reason})
        if not scope_allowed:
            yield blocked(scope_reason)
            return

        normalize = settings.normalization_enabled
        correction = (
            self.query_rewriter.correct(question, budget=budget)
            if normalize
            else QueryCorrectionResult(text=question, corrected=False, reason="disabled")
        )
        correction_fields = {
            "query_corrected": correction.corrected,
            "corrected_query": correction.text if correction.corrected else "",
            "correction_reason": correction.reason,
        }
        # Câu do LLM sửa là đầu vào mới của truy xuất: kiểm lại guardrail (Q-3 Chương 2).
        # Không phát event guardrail thứ hai; lý do chặn nằm ở retrieval_debug.guardrail.
        if settings.guardrail_scope_enabled and correction.corrected:
            corrected_scope = check_scope(correction.text)
            if not corrected_scope.allowed:
                yield timer.event("query_rewrite", {"rewritten_query": "", **correction_fields})
                yield blocked(corrected_scope.reason, correction_fields, stage="corrected")
                return

        # Chỉ truyền normalize khi tắt chuẩn hóa: rewriter tùy biến (test, thực nghiệm) giữ chữ ký cũ.
        rewrite_options = {} if normalize else {"normalize": False}
        rewritten_query = self.query_rewriter.rewrite(
            question,
            history=history if settings.follow_up_rewrite_enabled else None,
            budget=budget,
            correction=correction,
            **rewrite_options,
        )
        # Bộ viết lại mở rộng từ viết tắt ("đrl của em" → "điểm rèn luyện của em"), nên câu đi
        # truy xuất có thể chứa đối tượng cá nhân mà câu gốc chưa bộc lộ. Kiểm lại để không có
        # đường vòng: mở rộng viết tắt không được biến câu phải từ chối thành câu trả lời được.
        if settings.guardrail_scope_enabled and rewritten_query and rewritten_query != question:
            rewritten_scope = check_scope(rewritten_query)
            if not rewritten_scope.allowed:
                yield timer.event("query_rewrite", {"rewritten_query": "", **correction_fields})
                yield blocked(rewritten_scope.reason, correction_fields, stage="rewritten")
                return
        yield timer.event("query_rewrite", {"rewritten_query": rewritten_query, **correction_fields})
        yield {
            "prepared": PreparedQuery(
                question=question,
                rewritten_query=rewritten_query,
                correction_fields=correction_fields,
                guardrail={"allowed": True, "reason": scope_reason},
                answer_status=None,
                user_context=user_context,
                follow_up=bool(history) and settings.follow_up_rewrite_enabled,
            )
        }

    def iter_answer_context(
        self,
        prepared: PreparedQuery,
        top_k: int = 4,
        dataset_ids: list[str] | None = None,
        budget: LLMBudget | None = None,
        trace: bool = False,
    ) -> Iterator[dict]:
        """Truy xuất → xếp hạng lại → kiểm tra căn cứ cho câu đã chuẩn bị; kết thúc bằng ``{"result": ...}``.

        ``trace``: event ``retrieve``/``rerank`` mang thêm danh sách đoạn trước/sau xếp hạng lại để
        màn Thử câu hỏi hiện dần từng bước; chat không bật nên event gửi cho sinh viên vẫn gọn.
        """
        question = prepared.question
        if not prepared.allowed:
            retrieval_debug = {
                "original_query": question,
                "rewritten_query": "",
                **prepared.correction_fields,
                "retrieval_queries": [],
                "requested_top_k": top_k,
                "candidate_count": 0,
                "retrieved_chunks": [],
                "selected_chunks": [],
                "strong_context": False,
                "guardrail": prepared.guardrail,
            }
            yield {"result": prepared.result(contexts=[], retrieval_debug=retrieval_debug, strong_context=False)}
            return

        timer = _StepTimer()
        rewritten_query = prepared.rewritten_query

        # Khớp đồ thị: câu về chương trình đào tạo được trả lời bằng danh sách đầy đủ lấy từ Neo4j,
        # không xét ngưỡng căn cứ. Không khớp hoặc đồ thị lỗi thì đi tiếp luồng thường bên dưới.
        graph_debug: dict = {}
        if settings.graph_curriculum_enabled:
            outcome = self._try_curriculum(prepared, dataset_ids, budget)
            graph_debug["curriculum"] = {**outcome.debug, "matched": outcome.answer is not None}
            if trace:
                # Danh sách quan hệ có thể dài vài trăm dòng: chỉ gửi cho màn Thử câu hỏi, không lưu
                # vào hội thoại.
                graph_debug["curriculum"]["relations"] = outcome.relations
            step = timer.event("graph_curriculum", graph_debug["curriculum"])
            if trace:
                yield step
            if outcome.answer is not None:
                yield {"result": self._curriculum_result(prepared, outcome, top_k, dataset_ids, graph_debug)}
                return

        elif trace:
            yield timer.event("graph_curriculum", {"matched": False, "reason": "disabled"})

        decomposition = QueryDecompositionResult(sub_queries=[rewritten_query])
        if settings.query_decomposition_enabled:
            decomposition = self.query_decomposer.decompose(rewritten_query, budget=budget)
            yield timer.event(
                "query_decomposition",
                {
                    "decomposed": decomposition.decomposed,
                    "sub_queries": decomposition.sub_queries if decomposition.decomposed else [],
                    "reason": decomposition.reason,
                },
            )

        candidate_count = (
            max(top_k, top_k * settings.reranker_candidate_multiplier)
            if settings.reranker_enabled
            else top_k
        )
        # QT4: một đích so khớp cho nhánh đa truy vấn (câu đã viết lại), một đích mỗi ý cho
        # nhánh phân rã (ý "học phí K20" dùng K20, ý "lịch thi của tôi" dùng hồ sơ).
        target = _audience_target(prepared.user_context, rewritten_query)
        targets: list[AudienceTarget | None] = [target]
        if decomposition.decomposed:
            queries = decomposition.sub_queries
            # Giữ step "multi_query" trong chuỗi event: consumer (UI, log) kỳ vọng bước này.
            yield timer.event(
                "multi_query",
                {"queries": queries, "skipped_by_decomposition": True},
            )
            targets = [_audience_target(prepared.user_context, query) for query in queries]
            candidates = self._collect_decomposed(
                queries,
                candidate_count=candidate_count,
                top_k=top_k,
                dataset_ids=dataset_ids,
                targets=targets,
            )
        else:
            queries = self.multi_query_generator.generate(rewritten_query, budget=budget)
            yield timer.event("multi_query", {"queries": queries})
            candidates = self._collect_multi_query(queries, candidate_count, dataset_ids, target)

        contexts = candidates.contexts
        retrieved_chunks = [
            _debug_chunk(context, rank)
            for rank, context in enumerate(contexts, start=1)
        ]
        retrieve_detail = {
            "candidate_count": len(contexts),
            "queries": queries,
            "sources": _hit_sources(contexts)[:3],
            "unsafe_contexts_removed": candidates.unsafe_context_count,
        }
        if trace:
            retrieve_detail["retrieved_chunks"] = retrieved_chunks
        yield timer.event("retrieve", retrieve_detail)
        if not settings.reranker_enabled:
            # D-06.4: chỉ đối tượng áp dụng được kéo đoạn ngoài top_k vào; văn bản chính thức chỉ
            # đổi thứ tự trong top_k đã chọn. Tắt reranker thì tập để bốc = contexts (chỉ có top_k).
            contexts = prioritized_cut(contexts, top_k)
            related_pool = contexts
        elif candidates.per_query_sets is None:
            contexts, related_pool = self._rerank_single(rewritten_query, contexts, top_k)
        else:
            # Mỗi ý xếp hạng trên tập ứng viên của chính nó, rồi trộn round-robin vào top_k.
            reranked_sets = self._rerank_sub_queries(queries, candidates.per_query_sets)
            contexts = _merge_prioritized(reranked_sets, top_k)
            related_pool = _merge_prioritized(reranked_sets, settings.related_pool_size)

        selected_chunks = [
            _debug_chunk(context, rank)
            for rank, context in enumerate(contexts, start=1)
        ]
        rerank_detail: dict = {"selected_count": len(contexts), "enabled": settings.reranker_enabled}
        if trace:
            rerank_detail["selected_chunks"] = selected_chunks
        yield timer.event("rerank", rerank_detail)
        # QT4: gắn tên văn bản, ngày ban hành và dòng đối tượng áp dụng có hiệu lực lên từng đoạn
        # đem đi sinh câu trả lời (một truy vấn cho cả lượt, không phụ thuộc đích so khớp). Tập để
        # bốc câu hỏi liên quan cũng được gắn thông tin; đoạn đã có trong contexts chỉ nạp một lần.
        annotation_targets = [*contexts]
        annotated_ids = {id(context) for context in annotation_targets}
        for context in related_pool:
            if id(context) not in annotated_ids:
                annotation_targets.append(context)
                annotated_ids.add(id(context))
        _annotate_context_info(annotation_targets, self.context_info_loader)
        thresholds = thresholds_from_settings()
        decision = assess_context(contexts, thresholds)
        strong_context = decision.strong
        if settings.graph_regulation_enabled or settings.graph_aggregate_enabled:
            # Ngưỡng căn cứ đã quyết ở trên, chỉ từ đoạn cũ: đoạn đồ thị không cứu được câu thiếu
            # căn cứ. Đoạn cũ giữ nguyên thứ tự, đoạn mới nối vào sau.
            extra = self._extend_with_graph(
                prepared.graph_question,
                contexts,
                strong_context,
                related_pool or candidates.contexts,
                targets,
                dataset_ids,
            )
            graph_debug["regulation"] = dict(extra.debug)
            if trace:
                graph_debug["regulation"]["paths"] = extra.paths
            added: list[dict] = []
            if extra.contexts:
                _annotate_context_info(extra.contexts, self.context_info_loader)
                added = [
                    {**_debug_chunk(context, rank), "from_graph": True}
                    for rank, context in enumerate(extra.contexts, start=len(contexts) + 1)
                ]
                contexts = [*contexts, *extra.contexts]
                selected_chunks = [*selected_chunks, *added]
            step = timer.event("graph_regulation", {**graph_debug["regulation"], "added_chunks": added})
            if trace:
                yield step
        elif trace:
            yield timer.event("graph_regulation", {"added": 0, "reason": "disabled"})
        retrieval_debug = {
            "original_query": question,
            "rewritten_query": rewritten_query,
            **prepared.correction_fields,
            "retrieval_queries": queries,
            "requested_top_k": top_k,
            "candidate_count": candidate_count,
            "dataset_ids": dataset_ids,
            "retrieved_chunks": retrieved_chunks,
            "selected_chunks": selected_chunks,
            "strong_context": strong_context,
            "confidence": {
                "reason": decision.reason,
                "signals": decision.signals,
                "thresholds": thresholds.as_dict(),
            },
            "guardrail": prepared.guardrail,
            "unsafe_contexts_removed": candidates.unsafe_context_count,
            "query_decomposed": decomposition.decomposed,
            "sub_queries": decomposition.sub_queries if decomposition.decomposed else [],
            "decomposition_reason": decomposition.reason,
        }
        if graph_debug:
            retrieval_debug["graph"] = graph_debug
        if prepared.user_context is not None:
            retrieval_debug["user_context"] = prepared.user_context.as_dict()
        if any(item is not None for item in targets):
            # AC-07: khóa/ngành thực dùng của lượt (một phần tử, hoặc mỗi sub_query khi phân rã).
            # Nhánh đa truy vấn dựng đích từ câu đã viết lại, không phải từ biến thể đầu tiên
            # (`queries[0]` có thể đã bỏ khóa, và danh sách biến thể có thể rỗng).
            target_queries = queries if decomposition.decomposed else [rewritten_query]
            retrieval_debug["audience_targets"] = [
                item.as_dict(query) for item, query in zip(targets, target_queries) if item is not None
            ]
        yield {
            "result": prepared.result(
                contexts=contexts,
                retrieval_debug=retrieval_debug,
                strong_context=strong_context,
                related_pool=related_pool,
            )
        }

    def curriculum_answerer(self) -> "CurriculumAnswerer | None":
        """Tạo khi cần; bộ truy xuất giả trong test không có session thì không có đồ thị."""
        if self._curriculum_answerer is None:
            factory = getattr(getattr(self.retriever, "vector_store", None), "session_factory", None)
            if factory is None:
                return None
            from app.graph.curriculum_answer import CurriculumAnswerer

            self._curriculum_answerer = CurriculumAnswerer(factory)
        return self._curriculum_answerer

    def regulation_search(self) -> "RegulationSearch | None":
        if self._regulation_search is None:
            factory = getattr(getattr(self.retriever, "vector_store", None), "session_factory", None)
            if factory is None:
                return None
            from app.graph.regulation_search import RegulationSearch

            self._regulation_search = RegulationSearch(
                factory, audience_loader=getattr(self.retriever, "audience_loader", None)
            )
        return self._regulation_search

    def _extend_with_graph(
        self,
        question: str,
        contexts: list[dict],
        strong_context: bool,
        pool: list[dict],
        targets: list[AudienceTarget | None],
        dataset_ids: list[str] | None,
    ) -> "GraphExtra":
        """Câu tổng hợp thì gom theo thực thể (pha 3), còn lại thêm vài đoạn liên quan (pha 2)."""
        from app.graph.regulation_search import GraphExtra

        search = self.regulation_search()
        if search is None or not strong_context:
            reason = "no_session" if search is None else "weak_context"
            return GraphExtra(reason, debug={"reason": reason, "added": 0})
        options = {"pool": pool, "targets": targets, "dataset_ids": dataset_ids}
        if settings.graph_aggregate_enabled:
            room = settings.graph_aggregate_max_chunks - len(contexts)
            extra = search.gather(question, contexts, limit=room, **options)
            extra.debug["mode"] = "gather"
            if extra.contexts or not settings.graph_regulation_enabled:
                return extra
            not_gathered = extra.reason
        else:
            not_gathered = None
        extra = search.extend(question, contexts, limit=settings.graph_max_extra_chunks, **options)
        extra.debug["mode"] = "extend"
        if not_gathered is not None:
            extra.debug["gather_reason"] = not_gathered
        return extra

    def _try_curriculum(
        self, prepared: PreparedQuery, dataset_ids: list[str] | None, budget: LLMBudget | None
    ) -> "CurriculumOutcome":
        from app.graph.curriculum_answer import CurriculumOutcome

        answerer = self.curriculum_answerer()
        if answerer is None:
            return CurriculumOutcome("no_session", debug={"reason": "no_session"})
        return answerer.try_answer(
            prepared.graph_question,
            profile_cohort=prepared.user_context.cohort if prepared.user_context else None,
            dataset_ids=dataset_ids,
            budget=budget,
        )

    def _curriculum_result(
        self,
        prepared: PreparedQuery,
        outcome: "CurriculumOutcome",
        top_k: int,
        dataset_ids: list[str] | None,
        graph_debug: dict,
    ) -> dict:
        contexts = outcome.contexts
        _annotate_context_info(contexts, self.context_info_loader)
        selected = [_debug_chunk(context, rank) for rank, context in enumerate(contexts, start=1)]
        retrieval_debug = {
            "original_query": prepared.question,
            "rewritten_query": prepared.rewritten_query,
            **prepared.correction_fields,
            "retrieval_queries": [],
            "requested_top_k": top_k,
            "candidate_count": len(contexts),
            "dataset_ids": dataset_ids,
            "retrieved_chunks": selected,
            "selected_chunks": selected,
            "strong_context": True,
            "confidence": {"reason": "graph_match", "signals": {}, "thresholds": {}},
            "guardrail": prepared.guardrail,
            "graph": graph_debug,
        }
        if prepared.user_context is not None:
            retrieval_debug["user_context"] = prepared.user_context.as_dict()
        return prepared.result(
            contexts=contexts,
            retrieval_debug=retrieval_debug,
            strong_context=True,
            related_pool=contexts[: settings.related_pool_size],
            prebuilt_answer=outcome.answer,
        )

    def _collect_decomposed(
        self,
        queries: list[str],
        *,
        candidate_count: int,
        top_k: int,
        dataset_ids: list[str] | None,
        targets: list[AudienceTarget | None] | None = None,
    ) -> "CandidateSet":
        """Truy xuất ứng viên thu gọn cho từng truy vấn con, trả về cả tập theo từng ý.

        Mỗi ý cần phần ứng viên riêng, nhưng không ít hơn ``2 * top_k`` để reranker còn chỗ cứu
        đoạn đúng ở hạng ngoài top-k (tách 3 ý với mặc định chỉ còn 4 = top_k).
        """
        per_query_candidates = (
            max(2 * top_k, math.ceil(candidate_count / len(queries)))
            if settings.reranker_enabled
            else top_k
        )
        per_query_sets: list[list[dict]] = []
        # Đếm theo chunk distinct: một đoạn độc bị nhiều ý truy xuất chỉ tính một lần,
        # như nhánh thường đếm sau khi đã fuse.
        unsafe_chunk_keys: set[str] = set()
        for index, query in enumerate(queries):
            target = targets[index] if targets else None
            candidates = self.retriever.retrieve(
                query, top_k=per_query_candidates, dataset_ids=dataset_ids, **_audience_option(target)
            )
            safe = []
            for context in candidates:
                if contains_prompt_injection(str(context.get("text", ""))):
                    unsafe_chunk_keys.add(_chunk_key(context))
                else:
                    safe.append(context)
            # D-06.5: tắt reranker thì ưu tiên đối tượng trong từng ý ngay tại đây; bật reranker
            # thì ưu tiên sau khi xếp hạng lại (``_rerank_sub_queries``) để đoạn phù hợp của một ý
            # không bị đoạn sai đối tượng của chính ý đó chiếm suất round-robin. Khi reranker bật,
            # giữ nguyên tập đưa vào reranker như cũ (AC-05). Văn bản chính thức chỉ áp sau khi
            # trộn và cắt, nếu không nó quyết định đoạn nào còn suất round-robin.
            per_query_sets.append(safe if settings.reranker_enabled else audience_first(safe))
        return CandidateSet(
            contexts=_merge_prioritized(per_query_sets, candidate_count),
            unsafe_context_count=len(unsafe_chunk_keys),
            per_query_sets=per_query_sets,
        )

    def _collect_multi_query(
        self,
        queries: list[str],
        candidate_count: int,
        dataset_ids: list[str] | None,
        target: AudienceTarget | None = None,
    ) -> "CandidateSet":
        """Hợp nhất biến thể đa truy vấn bằng RRF rồi lọc prompt injection (nhánh hiện có)."""
        options = _audience_option(target)
        result_sets = [
            self.retriever.retrieve(query, top_k=candidate_count, dataset_ids=dataset_ids, **options)
            for query in queries
        ]
        contexts = _fuse_prioritized(result_sets, candidate_count)
        unsafe_context_count = sum(
            contains_prompt_injection(str(context.get("text", "")))
            for context in contexts
        )
        contexts = [
            context
            for context in contexts
            if not contains_prompt_injection(str(context.get("text", "")))
        ]
        return CandidateSet(contexts=contexts, unsafe_context_count=unsafe_context_count)

    def _rerank_single(self, query: str, contexts: list[dict], top_k: int) -> tuple[list[dict], list[dict]]:
        """Rerank tập đã fuse rồi ưu tiên → cắt top_k; trả thêm tập để bốc câu hỏi liên quan.

        Có đoạn sai đối tượng thì lấy trọn tập để ưu tiên đối tượng còn kéo được đoạn đúng
        khóa/ngành từ hạng ngoài top_k vào; không có thì chỉ ưu tiên trên ``top_k`` đã chọn. Cả
        hai trường hợp, văn bản chính thức chỉ đổi thứ tự mà không đổi tập đoạn (ticket 09: cả ba
        nhánh đều phải ưu tiên). Reranker được gọi đủ rộng cho tập để bốc (``RELATED_POOL_SIZE``).
        """
        pool_size = settings.related_pool_size
        if not has_mismatch(contexts):
            rerank_top_k = min(max(top_k, pool_size), len(contexts))
            reranked = self.reranker.rerank(query, contexts, top_k=rerank_top_k)
            return prioritize(reranked[:top_k]), prioritize(reranked[:pool_size])
        reranked = self.reranker.rerank(query, contexts, top_k=len(contexts))
        return prioritized_cut(reranked, top_k), prioritized_cut(reranked, pool_size)

    def _rerank_sub_queries(
        self,
        queries: list[str],
        filtered_sets: list[list[dict]],
    ) -> list[list[dict]]:
        """Rerank riêng từng truy vấn con trên tập ứng viên của chính nó.

        Reranker API (``rerank_api``, Cohere, Jina, Voyage, Pinecone, TEI, Qwen) chỉ gọi
        ``httpx.post`` nên chạy song song được: độ trễ mạng gần như không tăng khi tách 2–3 ý.
        ``heuristic`` và ``cross-encoder`` chạy tuần tự: ``CrossEncoder`` nạp model lazy nên
        chạy song song dễ race ở lần nạp đầu.
        """

        # Giữ trọn tập ứng viên của từng ý: rerank rồi mới cắt top_k khi trộn.
        indexed = [
            (index, query, contexts)
            for index, (query, contexts) in enumerate(zip(queries, filtered_sets))
            if contexts
        ]
        if not indexed:
            return [[] for _ in queries]

        if settings.reranker_provider in API_RERANK_PROVIDERS and len(indexed) > 1:
            with ThreadPoolExecutor(max_workers=len(indexed)) as executor:
                futures = {
                    index: executor.submit(self.reranker.rerank, query, contexts, len(contexts))
                    for index, query, contexts in indexed
                }
                results = {index: future.result() for index, future in futures.items()}
        else:
            results = {
                index: self.reranker.rerank(query, contexts, len(contexts))
                for index, query, contexts in indexed
            }
        # D-06.5: ưu tiên đối tượng trong từng ý sau khi xếp hạng lại, trước khi trộn round-robin;
        # văn bản chính thức để tới sau khi trộn và cắt (``_merge_prioritized``).
        return [audience_first(results.get(index, [])) for index in range(len(queries))]


def _audience_target(user_context: UserContext | None, query: str) -> AudienceTarget | None:
    """Đích so khớp của lượt khi cờ QT4 bật; None = không ưu tiên đối tượng."""
    if not settings.audience_priority_enabled:
        return None
    return build_target(user_context, query)


def _audience_option(target: AudienceTarget | None) -> dict:
    """Tham số ``retrieve`` chỉ thêm khi có đích, để fake retriever trong test cũ không phải sửa."""
    return {"audience": target} if target is not None else {}


def _default_context_info_loader(retriever_: object) -> Callable[[list[dict]], dict[str, dict]] | None:
    """Bộ nạp thông tin văn bản dùng session của kho vector (giống ``audience_loader``).

    Bộ truy xuất giả trong test không có session → ``None``, và prompt chỉ thiếu dòng đối tượng.
    """
    factory = getattr(getattr(retriever_, "vector_store", None), "session_factory", None)
    if factory is None:
        return None

    def loader(contexts: list[dict]) -> dict[str, dict]:
        if not any(context.get("document_id") for context in contexts):
            return {}
        from app.db.repositories import load_context_info

        with factory() as session:  # type: ignore[operator]
            return load_context_info(session, contexts)

    return loader


def _annotate_context_info(
    contexts: list[dict], loader: Callable[[list[dict]], dict[str, dict]] | None
) -> None:
    """Gắn tên văn bản, ngày ban hành và dòng đối tượng áp dụng **có hiệu lực** lên từng đoạn (QT4).

    Lỗi đọc bảng không làm hỏng lượt hỏi: prompt vẫn dựng được, chỉ thiếu dòng đối tượng áp
    dụng. Đoạn đã được ``annotate`` ở bước truy xuất (lượt có đích so khớp) giữ nguyên nhãn để
    không truy vấn lặp.
    """
    if not contexts or loader is None:
        return
    try:
        info = loader(contexts) or {}
    except Exception as exc:  # noqa: BLE001 - lượt hỏi vẫn phải chạy khi bảng audiences lỗi
        logger.warning("Không đọc được thông tin văn bản cho ngữ cảnh: %s", type(exc).__name__)
        return
    for context in contexts:
        details = info.get(str(context.get("document_id") or "")) or {}
        if details.get("document_title"):
            context["document_title"] = details["document_title"]
        if details.get("issued_date"):
            context["issued_date"] = details["issued_date"]
        if "audiences" in context:
            continue
        rows = details.get("audiences") or []
        context["audiences"] = [
            {
                "cohort": row.get("cohort"),
                "major": row.get("major"),
                "level": "chunk" if row.get("chunk_id") else "document",
            }
            for row in effective_rows(context, rows)
        ]


def _fuse_prioritized(result_sets: list[list[dict]], top_k: int) -> list[dict]:
    """RRF các biến thể; có đoạn sai đối tượng thì giữ trọn tập, ưu tiên đối tượng rồi mới cắt.

    Không có đoạn sai đối tượng (kho chưa có ``audiences``) thì cắt ``top_k`` trước rồi mới ưu
    tiên: cùng tập đoạn, chỉ đổi thứ tự để văn bản chính thức lên trước (ticket 09).
    """
    if not any(has_mismatch(results) for results in result_sets):
        return prioritize(fuse_multi_query_results(result_sets, top_k=top_k))
    total = sum(len(results) for results in result_sets)
    fused = fuse_multi_query_results(result_sets, top_k=max(total, top_k))
    return prioritized_cut(fused, top_k)


def _merge_prioritized(result_sets: list[list[dict]], top_k: int) -> list[dict]:
    """Trộn round-robin các tập đã ưu tiên đối tượng; có đoạn sai đối tượng thì ưu tiên lại rồi cắt.

    Không có đoạn sai đối tượng thì cắt ``top_k`` trước rồi mới ưu tiên, để ưu tiên văn bản chính
    thức vẫn đổi thứ tự mà không đổi tập đoạn (ticket 09).
    """
    if not any(has_mismatch(results) for results in result_sets):
        return prioritize(merge_decomposed_results(result_sets, top_k=top_k))
    total = sum(len(results) for results in result_sets)
    merged = merge_decomposed_results(result_sets, top_k=max(total, top_k))
    return prioritized_cut(merged, top_k)


def _chunk_key(context: dict) -> str:
    """Khóa nhận diện chunk, khớp khóa khử trùng lặp của ``merge_decomposed_results``."""
    return str(
        context.get("parent_id")
        or context.get("chunk_id")
        or f"{context.get('document_id', '')}:{context.get('chunk_index', '')}"
    )


def _hit_sources(contexts: list[dict]) -> list[str]:
    """Tên tài liệu distinct (giữ thứ tự xuất hiện) để UI gợi ý kho đang hit."""
    sources: list[str] = []
    for context in contexts:
        name = context.get("source_name") or context.get("source")
        if name and name not in sources:
            sources.append(str(name))
    return sources


class _StepTimer:
    """Đo thời gian từng bước; mỗi event mang elapsed_ms của chính bước đó."""

    def __init__(self) -> None:
        self._started = time.perf_counter()

    def event(self, step: str, detail: dict | None = None) -> dict:
        elapsed_ms = round((time.perf_counter() - self._started) * 1000)
        self._started = time.perf_counter()
        return {"step": step, "detail": detail or {}, "elapsed_ms": elapsed_ms}


rag_chain = RagChain()
