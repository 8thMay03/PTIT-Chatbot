"""Chạy thử câu hỏi gợi ý: câu hỏi phổ biến (luồng nền) và câu hỏi liên quan (theo lượt chat).

**Câu hỏi phổ biến** phải trả lời được với mọi sinh viên: hồ sơ trống và từng cặp khóa/ngành của
người dùng đang hoạt động. Luồng nền quét định kỳ (``SUGGESTION_CHECK_INTERVAL_SECONDS``) và được
đánh thức khi quản trị viên lưu câu; mỗi lượt quét chỉ chạy thử phần thiếu hoặc đã cũ rồi gộp
thành ``check_status`` (``pending`` đang kiểm tra / ``passed`` / ``auto_hidden`` tự ẩn).

Lượt chạy thử không ghi tin nhắn, không vào thống kê; chỉ ghi ``suggestion_answers``.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import SuggestedQuestion, SuggestionAnswer, User
from app.db.repositories import limit_history
from app.generation.rag_chain import UserContext
from app.guardrails import filter_safe_history
from app.llm import LLMBudget
from app.suggestions import store
from app.suggestions.answering import (
    CHECK_ANSWERED,
    CHECK_ERROR,
    CHECK_NO_CONTEXT,
    CHECK_REJECTED,
    AnswerOutcome,
    answer_once,
)
from app.suggestions.store import BLANK_PROFILE, KIND_POPULAR, KIND_RELATED, Profile

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_PASSED = "passed"
STATUS_AUTO_HIDDEN = "auto_hidden"

# Khóa advisory lock Postgres: chỉ một tiến trình backend quét tại một thời điểm.
_SWEEP_LOCK_KEY = 0x50_54_49_54_53_51  # "PTITSQ"
# Thời gian chờ thử lại sau lỗi kỹ thuật giãn dần theo số lần lỗi, tối đa một giờ.
_MAX_RETRY_DELAY = timedelta(hours=1)

_STATUS_LABELS = {
    CHECK_NO_CONTEXT: "không đủ căn cứ",
    CHECK_REJECTED: "ngoài phạm vi",
}

# (câu hỏi, history, hồ sơ, budget) -> AnswerOutcome; ném lỗi khi rag chain/LLM lỗi.
AnswerFn = Callable[[str, list[dict[str, str]], UserContext | None, LLMBudget | None], AnswerOutcome]


def user_context_for(profile: Profile) -> UserContext | None:
    cohort, major = profile
    if not cohort and not major:
        return None
    return UserContext(cohort=cohort, major=major)


def profile_of(user_context: UserContext | None) -> Profile:
    if user_context is None:
        return BLANK_PROFILE
    return (user_context.cohort, user_context.major)


def list_profiles(session: Session) -> list[Profile]:
    """Hồ sơ trống + mọi cặp (khóa, ngành) khác nhau của sinh viên đang hoạt động."""
    rows = session.execute(
        select(User.cohort, User.major)
        .where(User.is_active.is_(True))
        .where((User.cohort.is_not(None)) | (User.major.is_not(None)))
        .distinct()
    ).all()
    profiles = sorted({(cohort, major) for cohort, major in rows}, key=lambda p: (p[0] or "", p[1] or ""))
    return [BLANK_PROFILE, *profiles]


def aggregate(previous: str, results: dict[Profile, str | None]) -> tuple[str, str | None]:
    """Gộp kết quả chạy thử theo hồ sơ thành trạng thái câu hỏi phổ biến (hàm thuần).

    ``results``: mỗi hồ sơ cần đạt → trạng thái dòng chưa cũ, hoặc ``None`` khi thiếu/đã cũ.
    Có hồ sơ không trả lời được → tự ẩn; mọi hồ sơ trả lời được → đạt; còn lại (lỗi kỹ thuật,
    chưa chạy) giữ trạng thái trước để một lần sập dịch vụ không làm trống màn hình.
    """
    failed = [
        (profile, status) for profile, status in results.items() if status in {CHECK_NO_CONTEXT, CHECK_REJECTED}
    ]
    if failed:
        details = "; ".join(f"{store.profile_label(p)} ({_STATUS_LABELS[s]})" for p, s in failed)
        return STATUS_AUTO_HIDDEN, f"Không trả lời được với: {details}."
    if results and all(status == CHECK_ANSWERED for status in results.values()):
        return STATUS_PASSED, None
    if previous == STATUS_AUTO_HIDDEN:
        # Dòng làm câu bị ẩn đã cũ/đang chạy lại: chưa có kết quả mới thì vẫn ẩn.
        return STATUS_AUTO_HIDDEN, None
    return previous, None


def default_answer_fn(
    question: str,
    history: list[dict[str, str]],
    user_context: UserContext | None,
    budget: LLMBudget | None,
) -> AnswerOutcome:
    from app.db import get_session_factory
    from app.generation.rag_chain import rag_chain

    return answer_once(
        question,
        chain=rag_chain,
        session_factory=get_session_factory(),
        history=history,
        user_context=user_context,
        budget=budget,
    )


def _run(answer_fn: AnswerFn, question: str, history: list[dict[str, str]], profile: Profile) -> tuple[AnswerOutcome | None, str | None]:
    try:
        budget = LLMBudget(settings.llm_turn_deadline_seconds)
        return answer_fn(question, history, user_context_for(profile), budget), None
    except Exception as exc:  # noqa: BLE001 - lỗi kỹ thuật không phải "không trả lời được"
        logger.warning("Chạy thử câu hỏi gợi ý lỗi (%s): %s", store.profile_label(profile), type(exc).__name__)
        return None, type(exc).__name__


@dataclass
class SweepReport:
    runs: int = 0
    questions: int = 0
    statuses: dict[str, str] | None = None


class SuggestionVerifier:
    """Bộ chạy thử câu hỏi phổ biến; ``sweep`` chạy đồng bộ, ``start`` mở luồng nền."""

    def __init__(
        self,
        session_factory: Callable[[], Session] | None = None,
        answer_fn: AnswerFn | None = None,
    ) -> None:
        self._session_factory = session_factory
        self.answer_fn = answer_fn or default_answer_fn
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sweep_lock = threading.Lock()

    @property
    def session_factory(self) -> Callable[[], Session]:
        if self._session_factory is None:
            from app.db import get_session_factory

            return get_session_factory()
        return self._session_factory

    # ---- luồng nền ---------------------------------------------------------
    def start(self) -> bool:
        interval = settings.suggestion_check_interval_seconds
        if interval <= 0 or (self._thread is not None and self._thread.is_alive()):
            return False
        self._stop.clear()
        self._wake.set()  # quét ngay lần đầu
        self._thread = threading.Thread(target=self._loop, name="suggestion-verifier", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def wake(self) -> None:
        """Quản trị viên vừa lưu/sửa câu: quét ngay (không làm gì nếu luồng nền không chạy)."""
        self._wake.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(timeout=max(1, settings.suggestion_check_interval_seconds))
            self._wake.clear()
            if self._stop.is_set():
                break
            try:
                self.sweep()
            except Exception:
                logger.exception("Lượt quét chạy thử câu hỏi phổ biến lỗi")

    # ---- quét --------------------------------------------------------------
    def sweep(self, question_ids: Iterable[str] | None = None) -> SweepReport:
        """Chạy thử phần thiếu/đã cũ của các câu đang bật rồi cập nhật trạng thái.

        ``question_ids`` giới hạn lượt quét (script seed); None = mọi câu đang bật.
        """
        if not self._sweep_lock.acquire(blocking=question_ids is not None):
            return SweepReport()
        try:
            with self.session_factory() as lock_session:
                if not _try_db_lock(lock_session):
                    return SweepReport()
                try:
                    return self._sweep(set(question_ids) if question_ids is not None else None)
                finally:
                    _release_db_lock(lock_session)
        finally:
            self._sweep_lock.release()

    def _sweep(self, only: set[str] | None) -> SweepReport:
        report = SweepReport(statuses={})
        with self.session_factory() as session:
            profiles = list_profiles(session)
            query = select(SuggestedQuestion).where(SuggestedQuestion.is_active.is_(True))
            if only is not None:
                query = query.where(SuggestedQuestion.id.in_(only))
            questions = [(q.id, q.question) for q in session.scalars(query)]

        now = datetime.now(timezone.utc)
        for question_id, question in questions:
            report.questions += 1
            for profile in profiles:
                if not self._needs_run(question_id, question, profile, now):
                    continue
                outcome, error = _run(self.answer_fn, question, [], profile)
                report.runs += 1
                with self.session_factory() as session:
                    store.save_result(
                        session,
                        kind=KIND_POPULAR,
                        key=store.content_key(KIND_POPULAR, question, profile),
                        question=question,
                        profile=profile,
                        outcome=outcome,
                        suggested_question_id=question_id,
                        error=error,
                        related_pool=outcome.related_pool if outcome is not None else None,
                    )
                    session.commit()
            report.statuses[question_id] = self._refresh_status(question_id, question, profiles)

        with self.session_factory() as session:
            store.cleanup_related(session, settings.cache_ttl_days)
            session.commit()
        return report

    def _needs_run(self, question_id: str, question: str, profile: Profile, now: datetime) -> bool:
        with self.session_factory() as session:
            row = session.scalar(
                select(SuggestionAnswer).where(
                    SuggestionAnswer.content_key == store.content_key(KIND_POPULAR, question, profile)
                )
            )
            if row is None or row.suggested_question_id != question_id:
                return True
            if row.status == CHECK_ERROR:
                delay = timedelta(seconds=max(1, settings.suggestion_check_interval_seconds)) * (2 ** max(0, row.attempts - 1))
                return now - store._as_aware(row.created_at) >= min(delay, _MAX_RETRY_DELAY)
            return store.is_stale(row, store.current_epochs(session))

    def _refresh_status(self, question_id: str, question: str, profiles: list[Profile]) -> str:
        with self.session_factory() as session:
            item = session.get(SuggestedQuestion, question_id)
            if item is None:
                return STATUS_PENDING
            epochs = store.current_epochs(session)
            results: dict[Profile, str | None] = {}
            for profile in profiles:
                row = session.scalar(
                    select(SuggestionAnswer).where(
                        SuggestionAnswer.content_key == store.content_key(KIND_POPULAR, question, profile)
                    )
                )
                results[profile] = None if row is None or store.is_stale(row, epochs) else row.status
            status, reason = aggregate(item.check_status, results)
            if status != item.check_status:
                logger.info("Câu hỏi phổ biến %s: %s → %s", question_id, item.check_status, status)
            item.check_status = status
            if status != STATUS_AUTO_HIDDEN:
                item.check_reason = None
            elif reason:
                item.check_reason = reason
            item.checked_at = datetime.now(timezone.utc)
            session.commit()
            return status


def popular_profile_results(session: Session, item: SuggestedQuestion) -> list[dict]:
    """Kết quả chạy thử theo hồ sơ của một câu hỏi phổ biến (cho API quản trị)."""
    epochs = store.current_epochs(session)
    results = []
    for profile in list_profiles(session):
        row = session.scalar(
            select(SuggestionAnswer).where(
                SuggestionAnswer.content_key == store.content_key(KIND_POPULAR, item.question, profile)
            )
        )
        stale = row is not None and store.is_stale(row, epochs)
        results.append(
            {
                "cohort": profile[0],
                "major": profile[1],
                "status": None if row is None else ("stale" if stale else row.status),
                "checked_at": None if row is None else row.created_at,
            }
        )
    return results


def related_history(history: list[dict[str, str]], question: str, answer: str) -> list[dict[str, str]]:
    """History mà lượt hỏi kế tiếp sẽ thấy: history hiện tại + lượt vừa trả lời, cắt như khi đọc DB."""
    if not settings.conversation_memory_enabled:
        return []
    combined = [*history, {"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    limited = limit_history(
        combined,
        max_messages=settings.conversation_memory_max_messages,
        max_chars=settings.conversation_memory_max_chars,
    )
    return filter_safe_history(limited)


def check_related(
    candidates: list[str],
    *,
    history: list[dict[str, str]],
    user_context: UserContext | None,
    answer_fn: AnswerFn,
    session_factory: Callable[[], Session],
    deadline_seconds: float,
) -> list[str]:
    """Chạy thử song song các câu hỏi liên quan như câu kế tiếp; trả câu đạt, giữ thứ tự gốc.

    ``history`` là history của lượt kế tiếp (``related_history``). Dòng chưa cũ thì dùng lại;
    câu quá hạn bị bỏ và không ghi gì (luồng còn chạy dở không được ghi kết quả).
    """
    profile = profile_of(user_context)
    parent = store.related_parent(history)
    keys = {question: store.content_key(KIND_RELATED, question, profile, parent) for question in candidates}
    known: dict[str, str] = {}
    with session_factory() as session:
        for question, key in keys.items():
            row = store.find_fresh(session, key)
            if row is not None:
                known[question] = row.status
    pending = [question for question in candidates if question not in known]
    if pending:
        executor = ThreadPoolExecutor(max_workers=len(pending), thread_name_prefix="related-check")
        try:
            futures = {
                executor.submit(_run, answer_fn, question, history, profile): question for question in pending
            }
            done, _ = wait(futures, timeout=deadline_seconds)
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
        with session_factory() as session:
            for future in done:
                question = futures[future]
                outcome, error = future.result()
                row = store.save_result(
                    session,
                    kind=KIND_RELATED,
                    key=keys[question],
                    question=question,
                    profile=profile,
                    outcome=outcome,
                    error=error,
                    related_pool=outcome.related_pool if outcome is not None else None,
                )
                known[question] = row.status
            session.commit()
    return [question for question in candidates if known.get(question) == CHECK_ANSWERED]


def find_served_answer(
    session: Session,
    message: str,
    history: list[dict[str, str]],
    user_context: UserContext | None,
) -> SuggestionAnswer | None:
    """Câu trả lời đã chạy thử để phát khi sinh viên bấm (hoặc gõ trùng) một câu hỏi gợi ý."""
    profile = profile_of(user_context)
    question = store.normalize_question(message)
    if not question:
        return None
    if not history:
        item = session.scalar(
            select(SuggestedQuestion).where(
                SuggestedQuestion.is_active.is_(True),
                SuggestedQuestion.check_status == STATUS_PASSED,
                SuggestedQuestion.question == question,
            )
        )
        if item is None:
            return None
        row = store.find_fresh(session, store.content_key(KIND_POPULAR, question, profile))
    else:
        parent = store.related_parent(history)
        if parent is None:
            return None
        row = store.find_fresh(session, store.content_key(KIND_RELATED, question, profile, parent))
    if row is None or row.status != CHECK_ANSWERED:
        return None
    return row


def _try_db_lock(session: Session) -> bool:
    if session.get_bind().dialect.name != "postgresql":
        return True
    return bool(session.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": _SWEEP_LOCK_KEY}).scalar())


def _release_db_lock(session: Session) -> None:
    if session.get_bind().dialect.name != "postgresql":
        return
    session.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _SWEEP_LOCK_KEY})
    session.commit()


suggestion_verifier = SuggestionVerifier()
