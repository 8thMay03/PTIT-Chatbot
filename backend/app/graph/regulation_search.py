"""Tìm thêm đoạn quy chế qua đồ thị, sau bước xếp hạng lại của luồng thường.

- :meth:`RegulationSearch.extend` (pha 2): từ thực thể của các đoạn đứng đầu sang đoạn khác nhắc cùng
  thực thể, thêm tối đa ``graph_max_extra_chunks`` đoạn.
- :meth:`RegulationSearch.gather` (pha 3): câu tổng hợp nhắc tới một thực thể thì gom các đoạn nối với
  thực thể đó, tổng cộng tối đa ``graph_aggregate_max_chunks`` đoạn.

Cả hai chỉ thêm đoạn, không đổi đoạn cũ, không gọi LLM và không bao giờ ném lỗi.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.graph.client import GraphClient, GraphUnavailable, TurnReader, get_graph_client
from app.graph.evidence import load_evidence_chunks
from app.graph.names import folded_key, name_key
from app.graph.regulation import RELATION_TYPES
from app.graph.regulation_store import ENTITY, RELATION_PATTERN
from app.guardrails import contains_prompt_injection
from app.guardrails.normalization import strip_accents
from app.retrieval.audience import MISMATCH, AudienceTarget, classify
from app.retrieval.parent_child import collapse_parent_results

logger = logging.getLogger(__name__)

# Thực thể nối với nhiều đoạn hơn mức này ("Học viện", "Phòng Giáo vụ") không nói lên hai đoạn liên quan.
HUB_CHUNKS = 12
# Đoạn đã nằm trong tập ứng viên của lượt được hai nguồn độc lập cùng chọn.
POOL_BONUS = 1.5
# Số ứng viên đọc lại từ PostgreSQL, dư ra để bù đoạn bị lọc.
CANDIDATE_FACTOR = 4
NAMES_TTL_SECONDS = 60.0
MAX_ENTITIES = 3
WARM_UP_SECONDS = 15.0

_ROW = """RETURN e.khoa AS khoa, e.ten AS ten, startNode(r) = e AS xuoi, type(r) AS quan_he, o.ten AS dau_kia,
       r.trich AS trich, r.chunk_id AS chunk_id, r.chunk_hash AS chunk_hash, r.doan_cha AS doan_cha
ORDER BY khoa, doan_cha, chunk_id, quan_he, dau_kia"""
ROWS_BY_CHUNK = f"""MATCH (e:{ENTITY})-[r:{RELATION_PATTERN}]-(o:{ENTITY}) WHERE r.doan_cha IN $doan
{_ROW}"""
ROWS_BY_ENTITY = f"""MATCH (e:{ENTITY})-[r:{RELATION_PATTERN}]-(o:{ENTITY}) WHERE e.khoa IN $khoa
{_ROW} LIMIT 3000"""
NAMES_QUERY = f"MATCH (e:{ENTITY}) RETURN e.khoa AS khoa ORDER BY khoa"

_AGGREGATE_RE = re.compile(
    r"\b(?:tong hop|liet ke|tom tat|ke ten|tat ca|toan bo|day du cac|nhung gi"
    r"|(?:cac|moi|nhung) (?:truong hop|hinh thuc|quy dinh|dieu kien|quyen loi|hanh vi|loai|muc))\b"
)


@dataclass
class GraphExtra:
    reason: str
    contexts: list[dict] = field(default_factory=list)
    # Đường đi tới từng đoạn được thêm, cho trace của quản trị viên.
    paths: list[dict] = field(default_factory=list)
    debug: dict = field(default_factory=dict)


@dataclass
class _Candidate:
    parent: str
    score: float = 0.0
    # (điểm, dòng tìm thấy, dòng ở đoạn gốc)
    links: list[tuple[float, dict, dict | None]] = field(default_factory=list)


def parent_key(context: dict) -> str:
    return str(context.get("parent_id") or context.get("chunk_id") or "")


def _words(text: str) -> set[str]:
    return set(strip_accents(name_key(text)).split())


class RegulationSearch:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        client_factory: Callable[[], GraphClient] = get_graph_client,
        audience_loader: Callable[[list[dict]], dict[str, list[dict]]] | None = None,
        names: EntityNames | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._client_factory = client_factory
        self._audience_loader = audience_loader
        self._names = names or entity_names

    def extend(
        self,
        question: str,
        contexts: list[dict],
        *,
        limit: int,
        pool: list[dict] = (),
        targets: list[AudienceTarget | None] = (),
        dataset_ids: list[str] | None = None,
    ) -> GraphExtra:
        def find(reader: TurnReader, debug: dict) -> list[_Candidate]:
            parents = [parent_key(context) for context in contexts]
            seeds = reader(ROWS_BY_CHUNK, {"doan": parents})
            if not seeds:
                raise _Nothing("no_entity")
            related = reader(ROWS_BY_ENTITY, {"khoa": sorted({row["khoa"] for row in seeds})})
            debug["entities"] = len({row["khoa"] for row in seeds})
            return rank_related(question, parents, seeds, related, {parent_key(context) for context in pool})

        return self._run(find, contexts, limit, targets, dataset_ids)

    def gather(
        self,
        question: str,
        contexts: list[dict],
        *,
        limit: int,
        pool: list[dict] = (),
        targets: list[AudienceTarget | None] = (),
        dataset_ids: list[str] | None = None,
    ) -> GraphExtra:
        if not is_aggregate_question(question):
            return GraphExtra("not_aggregate", debug={"reason": "not_aggregate"})

        def find(reader: TurnReader, debug: dict) -> list[_Candidate]:
            entities = self._names.mentioned(question, reader)
            if not entities:
                raise _Nothing("no_known_name")
            debug["entities"] = sorted({entity for group in entities for entity in group})
            rows = reader(ROWS_BY_ENTITY, {"khoa": debug["entities"]})
            return rank_gathered(
                question, entities, rows, {parent_key(c) for c in contexts}, {parent_key(c) for c in pool}
            )

        return self._run(find, contexts, limit, targets, dataset_ids)

    def _run(self, find, contexts, limit, targets, dataset_ids) -> GraphExtra:
        debug: dict = {}
        reader: TurnReader | None = None
        extra = GraphExtra("matched", debug=debug)
        try:
            if limit <= 0 or not contexts:
                raise _Nothing("no_room")
            reader = TurnReader(self._client_factory())
            candidates = find(reader, debug)
            debug["candidates"] = len(candidates)
            extra.contexts, extra.paths = self._load(candidates, contexts, limit, targets, dataset_ids, debug)
            if not extra.contexts:
                raise _Nothing("no_related_chunk")
        except (_Nothing, GraphUnavailable) as exc:
            extra.reason = exc.reason
        except Exception as exc:
            logger.exception("Lỗi khi tìm thêm đoạn qua đồ thị quy chế")
            extra = GraphExtra("internal_error", debug={**debug, "error": type(exc).__name__})
        extra.debug["reason"] = extra.reason
        extra.debug["added"] = len(extra.contexts)
        if reader is not None:
            extra.debug["graph_ms"] = reader.elapsed_ms
        return extra

    def _load(self, candidates, contexts, limit, targets, dataset_ids, debug) -> tuple[list[dict], list[dict]]:
        """Đọc lại đoạn từ PostgreSQL, bỏ đoạn không dùng được hoặc sai đối tượng, lấy ``limit`` đoạn."""
        shortlist = candidates[: max(limit * CANDIDATE_FACTOR, 8)]
        references = {(row["chunk_id"], row["chunk_hash"]) for item in shortlist for _, row, _ in item.links}
        with self._session_factory() as session:
            chunks = load_evidence_chunks(session, references, dataset_ids)
        wanted = [target for target in targets if target is not None]
        rows_by_document = self._audiences(list(chunks.values())) if wanted and chunks else {}
        seen_text = {_shown_text(context) for context in contexts}
        chosen: list[dict] = []
        paths: list[dict] = []
        dropped: defaultdict[str, int] = defaultdict(int)
        for candidate in shortlist:
            if len(chosen) >= limit:
                break
            usable = [link for link in candidate.links if link[1]["chunk_id"] in chunks]
            if not usable:
                dropped["unusable"] += 1
                continue
            _, row, seed = max(usable, key=lambda link: (link[0], link[1]["chunk_id"]))
            # Hiện và gửi LLM cả đoạn cha, đúng như đoạn của luồng thường.
            context = collapse_parent_results([chunks[row["chunk_id"]]], top_k=1)[0]
            if contains_prompt_injection(context["text"]):
                dropped["unusable"] += 1
                continue
            if wanted:
                audience_rows = rows_by_document.get(str(context.get("document_id")), [])
                # Câu có nhiều ý thì đoạn chỉ cần không sai với một ý.
                if all(classify(context, audience_rows, target) == MISMATCH for target in wanted):
                    dropped["audience"] += 1
                    continue
            text = _shown_text(context)
            if text in seen_text:
                dropped["duplicate"] += 1  # sổ tay có trang bị parser lặp lại
                continue
            seen_text.add(text)
            context["from_graph"] = True
            chosen.append(context)
            paths.append(_path(candidate, row, seed))
        if dropped:
            debug["dropped"] = dict(dropped)
        return chosen, paths

    def _audiences(self, contexts: list[dict]) -> dict[str, list[dict]]:
        # Không đọc được đối tượng thì ném lỗi để bỏ cả bước: thà thiếu đoạn còn hơn thêm đoạn sai khóa.
        return self._audience_loader(contexts) if self._audience_loader is not None else {}


class _Nothing(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _shown_text(context: dict) -> str:
    return " ".join(str(context.get("text") or "").split())


def _path(candidate: _Candidate, row: dict, seed: dict | None) -> dict:
    def step(item: dict | None) -> dict | None:
        if item is None:
            return None
        relation = RELATION_TYPES.get(item["quan_he"].lower())
        head, tail = (item["ten"], item["dau_kia"]) if item["xuoi"] else (item["dau_kia"], item["ten"])
        return {
            "source": head,
            "relation": relation.label if relation else item["quan_he"],
            "target": tail,
            "quote": item["trich"],
            "chunk_id": item["chunk_id"],
        }

    return {
        "chunk_id": row["chunk_id"],
        "entity": row["ten"],
        "score": round(candidate.score, 4),
        "from": step(seed),
        "to": step(row),
    }


def rank_related(
    question: str, parents: list[str], seeds: list[dict], related: list[dict], pool: set[str]
) -> list[_Candidate]:
    """Xếp hạng đoạn nối với các đoạn đứng đầu qua một thực thể chung.

    Mỗi thực thể chung cộng điểm cho đoạn: đoạn gốc đứng càng cao, thực thể càng hiếm và quan hệ càng
    nhắc tới từ trong câu hỏi thì càng nhiều. Mỗi thực thể chỉ tính một lần cho một đoạn, để bảng có
    chục dòng cùng một thực thể không lấn át.
    """
    rank = {parent: index for index, parent in reversed(list(enumerate(parents)))}
    best_seed: dict[str, dict] = {}
    for row in seeds:
        current = best_seed.get(row["khoa"])
        if current is None or rank.get(row["doan_cha"], 99) < rank.get(current["doan_cha"], 99):
            best_seed[row["khoa"]] = row
    spread: defaultdict[str, set[str]] = defaultdict(set)
    for row in related:
        spread[row["khoa"]].add(row["doan_cha"])
    asked = _words(question)
    candidates: dict[str, _Candidate] = {}
    for row in related:
        entity, parent = row["khoa"], row["doan_cha"]
        if parent in rank or entity not in best_seed or len(spread[entity]) > HUB_CHUNKS:
            continue
        words = _words(row["ten"]) | _words(row["dau_kia"])
        overlap = len(words & asked) / len(words) if words else 0.0
        seed = best_seed[entity]
        # spread gồm cả đoạn gốc nên thực thể nối đúng hai đoạn có trọng số cao nhất (1/1).
        weight = (0.25 + overlap) / (1 + rank.get(seed["doan_cha"], 0)) ** 0.5 / max(1, len(spread[entity]) - 1) ** 0.5
        candidates.setdefault(parent, _Candidate(parent)).links.append((weight, row, seed))
    return _score(candidates, pool)


def rank_gathered(
    question: str, entities: list[list[str]], rows: list[dict], existing: set[str], pool: set[str]
) -> list[_Candidate]:
    """Xếp hạng đoạn nhắc tới thực thể trong câu tổng hợp: nối nhiều thực thể, hợp câu hỏi thì trước."""
    weight_of = {entity: 1.0 if index == 0 else 0.6 for group in entities for index, entity in enumerate(group)}
    asked = _words(question)
    candidates: dict[str, _Candidate] = {}
    for row in rows:
        if row["doan_cha"] in existing:
            continue
        words = _words(row["dau_kia"])
        overlap = len(words & asked) / len(words) if words else 0.0
        weight = weight_of.get(row["khoa"], 0.6) * (1 + overlap)
        candidates.setdefault(row["doan_cha"], _Candidate(row["doan_cha"])).links.append((weight, row, None))
    return _score(candidates, pool)


def _score(candidates: dict[str, _Candidate], pool: set[str]) -> list[_Candidate]:
    for candidate in candidates.values():
        per_entity: dict[str, float] = {}
        for weight, row, _ in candidate.links:
            per_entity[row["khoa"]] = max(per_entity.get(row["khoa"], 0.0), weight)
        candidate.score = sum(per_entity.values()) * (POOL_BONUS if candidate.parent in pool else 1.0)
    return sorted(candidates.values(), key=lambda item: (-item.score, item.parent))


# ---------------------------------------------------------------------------
# Nhận câu tổng hợp (pha 3)
# ---------------------------------------------------------------------------
def is_aggregate_question(question: str) -> bool:
    return bool(_AGGREGATE_RE.search(" ".join(strip_accents(question).casefold().split())))


class EntityNames:
    """Tên thực thể trong đồ thị quy chế, giữ ``NAMES_TTL_SECONDS`` để không đọc lại mỗi lượt."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: list[str] = []
        self._expires = 0.0

    def mentioned(self, question: str, read: Callable[..., list[dict]]) -> list[list[str]]:
        """Mỗi thực thể câu nhắc tới là một nhóm: chính nó, rồi các tên dài hơn chứa nó.

        "buộc thôi học" kéo theo "buộc thôi học do nợ học phí". Tên một từ không được xét vì khớp quá dễ.
        """
        keys = self._load(read)
        text = f" {name_key(question)} "
        plain = text.isascii()
        spelled = {key: f" {folded_key(key) if plain else key} " for key in keys if " " in key}
        found = sorted((key for key, value in spelled.items() if value in text), key=lambda key: (-len(key), key))
        kept: list[str] = []
        for key in found:
            if not any(spelled[key] in spelled[longer] for longer in kept):
                kept.append(key)
        groups = []
        for key in kept[:MAX_ENTITIES]:
            groups.append([key, *(other for other in keys if other != key and f" {key} " in f" {other} ")])
        return groups

    def _load(self, read: Callable[..., list[dict]]) -> list[str]:
        with self._lock:
            if time.monotonic() < self._expires:
                return self._keys
        keys = [row["khoa"] for row in read(NAMES_QUERY)]
        with self._lock:
            self._keys, self._expires = keys, time.monotonic() + NAMES_TTL_SECONDS
        return keys

    def warm_up(self, client: GraphClient) -> None:
        """Mở kết nối trước: lần kết nối đầu lâu hơn thời gian cho phép của một lượt hỏi."""
        self._load(lambda query: client.read(query, {}, timeout=WARM_UP_SECONDS))

    def clear(self) -> None:
        with self._lock:
            self._expires = 0.0


entity_names = EntityNames()
