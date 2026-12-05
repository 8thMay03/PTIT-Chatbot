"""Tra cứu kho đã index và kiểm tra dataset test case schema v2 trên chunk thật.

Chạy bằng Python của backend (cần DB Postgres đang chạy), từ thư mục gốc repo:

    backend/.venv/Scripts/python .claude/skills/eval-testcase-v2/scripts/corpus.py outline --source "Sổ tay"
    backend/.venv/Scripts/python .claude/skills/eval-testcase-v2/scripts/corpus.py search "ít nhất 75%" "thực tập"
    backend/.venv/Scripts/python .claude/skills/eval-testcase-v2/scripts/corpus.py check backend/tests/fixtures/<file>.json

Ngữ cảnh được dựng giống hệt kết quả retrieval (`collapse_parent_results`): text là văn bản chunk cha,
metadata Điều/Khoản (`legal_*`) lấy từ chunk con. Vì vậy một nhóm bằng chứng "khớp kho" ở đây
nghĩa là retrieval có thể trả về một context thỏa nhóm đó.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
BACKEND_DIR = REPO_ROOT / "backend"
# Nhóm khớp quá nhiều chunk cha thì term chưa đặc trưng: retrieval "trúng" mà không chứng minh gì.
DEFAULT_MAX_PARENTS = 6
INVOKED_FROM = Path.cwd()


def _bootstrap() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    os.chdir(BACKEND_DIR)  # app.core.config đọc .env tương đối với backend/
    sys.path.insert(0, str(BACKEND_DIR))


def load_contexts(source: str | None) -> list[dict]:
    """Mỗi chunk con → một context như retrieval trả về (text = chunk cha)."""

    from app.retrieval.bm25 import BM25Search

    contexts = []
    for row in BM25Search._load_chunks():
        if source and source.casefold() not in str(row.get("source_name") or "").casefold():
            continue
        context = dict(row)
        context["evidence_text"] = row["text"]
        context["text"] = row.get("parent_text") or row["text"]
        context["kind"] = "fixed" if "::fixed-" in str(row.get("chunk_id")) else "legal"
        contexts.append(context)
    return contexts


def _parents(contexts: list[dict]) -> dict[str, dict]:
    parents: dict[str, dict] = {}
    for context in contexts:
        parents.setdefault(context["parent_id"], context)
    return parents


def _snippet(text: str, needle: str | None, width: int) -> str:
    flat = " ".join(text.split())
    if needle:
        from scripts.eval_dataset import normalize_text

        position = normalize_text(flat).find(normalize_text(needle))
        if position >= 0:
            start = max(0, position - width // 2)
            return ("…" if start else "") + flat[start : start + width] + "…"
    return flat[:width] + ("…" if len(flat) > width else "")


def _label(context: dict) -> str:
    path = str(context.get("section_path") or context.get("heading") or "")
    article = context.get("legal_article") or ""
    clauses = ",".join(str(value) for value in context.get("legal_clauses") or [])
    legal = f" | {article}" + (f" k.{clauses}" if clauses else "") if article else ""
    return f"[{context['kind']}] {context.get('source_name', '')} > {path[-90:]}{legal}"


def cmd_outline(args: argparse.Namespace) -> int:
    parents = sorted(
        (context for context in _parents(load_contexts(args.source)).values() if context["kind"] == "legal"),
        key=lambda context: (str(context.get("source_name")), int(context.get("parent_index") or 0)),
    )
    previous = None
    for context in parents:
        path = " > ".join(str(context.get("section_path") or "").split(" > ")[: args.depth])
        key = (context.get("source_name"), path)
        if key != previous:
            print(f"P{context.get('parent_index')}\t{context.get('source_name')}\t{path[:160]}")
            previous = key
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    from scripts.eval_dataset import EvidenceGroup, article_key, clause_key

    article = title = clause = None
    if args.article:
        parsed = article_key(args.article)
        if parsed is None:
            print(f"--article không hợp lệ: {args.article!r}", file=sys.stderr)
            return 2
        article, title = parsed
    if args.clause:
        clause = clause_key(args.clause)
    slots = tuple(tuple(term.split("|")) for term in args.terms)
    group = EvidenceGroup(terms=slots, article=article, article_title=title, clause=clause)

    hits = _matching_parents(_prepare(load_contexts(args.source)), group)
    print(f"{len(hits)} chunk cha khớp {group.describe()!r}")
    for context in list(hits.values())[: args.limit]:
        print(f"- {_label(context)}")
        print(f"    {_snippet(context['text'], slots[0][0] if slots else None, args.width)}")
        if args.full:
            print(context["text"])
    return 0


def _prepare(contexts: list[dict]) -> list:
    from scripts.eval_dataset import _PreparedContext

    return [_PreparedContext(context, "text") for context in contexts]


def _matching_parents(prepared: list, group) -> dict[str, dict]:
    from scripts.eval_dataset import _match_group

    matched: dict[str, dict] = {}
    for item in prepared:
        if item.context["parent_id"] not in matched and _match_group(item, group) is not None:
            matched[item.context["parent_id"]] = item.context
    # Chunk legal (có tên mục, Điều/Khoản) dễ đọc hơn chunk fixed nên xếp trước.
    return dict(sorted(matched.items(), key=lambda pair: pair[1]["kind"] != "legal"))


def check_dataset(path: Path, contexts: list[dict], max_parents: int) -> tuple[list[str], list[str], dict]:
    from scripts.eval_dataset import DatasetError, load_cases, normalize_text

    errors: list[str] = []
    warnings: list[str] = []
    try:
        dataset = load_cases(path)
    except DatasetError as exc:
        return [str(exc)], [], {}

    prepared = _prepare(contexts)
    seen_queries: dict[str, str] = {}
    section_hits: Counter[str] = Counter()
    for case in dataset.cases:
        query_key = normalize_text(case.query)
        if query_key in seen_queries:
            warnings.append(f"{case.id}: trùng câu hỏi với {seen_queries[query_key]}")
        seen_queries.setdefault(query_key, case.id)

        if not case.answerable:
            for term in case.probe_terms:
                found = {item.context["parent_id"] for item in prepared if normalize_text(term) in item.text}
                if found:
                    warnings.append(
                        f"{case.id}: probe_term {term!r} có trong {len(found)} chunk cha — kiểm tra lại "
                        "chắc chắn kho không có đáp án"
                    )
            continue

        for index, group in enumerate(case.evidence):
            matched = _matching_parents(prepared, group)
            where = f"{case.id}.evidence[{index}] ({group.describe()})"
            if not matched:
                errors.append(f"{where}: không chunk nào trong kho thỏa nhóm")
                continue
            if len(matched) > max_parents:
                warnings.append(f"{where}: khớp {len(matched)} chunk cha (> {max_parents}) — term chưa đặc trưng")
            first = next(iter(matched.values()))
            section_hits[" > ".join(str(first.get("section_path") or "").split(" > ")[:2])] += 1
            # Mọi slot đều có sẵn trong câu hỏi: context chỉ nhắc lại câu hỏi cũng "trúng", nhóm
            # không chứng minh được context có đáp án. Nhắc tên thực thể (một slot) thì không sao.
            if group.terms and all(
                any(normalize_text(term) in query_key for term in slot) for slot in group.terms
            ):
                warnings.append(f"{where}: mọi term của nhóm đã nằm trong câu hỏi (lộ đáp án?)")

    cases = dataset.cases
    stats = {
        "cases": len(cases),
        "answerable": Counter("true" if case.answerable else "false" for case in cases),
        "query_type": Counter(case.query_type for case in cases),
        "split": Counter(case.split for case in cases),
        "groups": Counter(len(case.evidence) for case in cases if case.answerable),
        "sections": section_hits,
    }
    return errors, warnings, stats


def cmd_check(args: argparse.Namespace) -> int:
    contexts = load_contexts(args.source)
    if not contexts:
        print("Không có chunk nào (DB trống hoặc --source không khớp)", file=sys.stderr)
        return 2
    errors, warnings, stats = check_dataset(INVOKED_FROM / args.path, contexts, args.max_parents)
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "stats": stats}, ensure_ascii=False, indent=2))
    else:
        for message in errors:
            print(f"LỖI  {message}")
        for message in warnings:
            print(f"CẢNH BÁO  {message}")
        if stats:
            print(f"\n{stats['cases']} câu — answerable {dict(stats['answerable'])}")
            print(f"query_type {dict(sorted(stats['query_type'].items()))}")
            print(f"split {dict(stats['split'])}; số nhóm/câu {dict(sorted(stats['groups'].items()))}")
            print("phủ mục (nhóm bằng chứng theo mục đầu tiên khớp):")
            for section, count in stats["sections"].most_common():
                print(f"  {count:>3}  {section[:120]}")
        print(f"\n{len(errors)} lỗi, {len(warnings)} cảnh báo")
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    _bootstrap()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", help="Chỉ dùng chunk có source_name chứa chuỗi này (vd. 'Sổ tay').")
    commands = parser.add_subparsers(dest="command", required=True)

    outline = commands.add_parser("outline", help="Dàn ý các mục (chunk legal) để chọn phần cần đọc.")
    outline.add_argument("--depth", type=int, default=3)

    search = commands.add_parser("search", help="Chunk cha thỏa một nhóm bằng chứng (mọi term; 'a|b' = cách viết tương đương).")
    search.add_argument("terms", nargs="*")
    search.add_argument("--article", help='Neo Điều, vd. "Điều 12. Đăng ký học tập".')
    search.add_argument("--clause", help="Số Khoản.")
    search.add_argument("--limit", type=int, default=8)
    search.add_argument("--width", type=int, default=220)
    search.add_argument("--full", action="store_true", help="In toàn văn chunk cha.")

    check = commands.add_parser("check", help="Validate schema v2 + kiểm bằng chứng trên kho.")
    check.add_argument("path")
    check.add_argument("--max-parents", type=int, default=DEFAULT_MAX_PARENTS)
    check.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "search" and not args.terms and not args.article:
        parser.error("search cần ít nhất một term hoặc --article")
    return {"outline": cmd_outline, "search": cmd_search, "check": cmd_check}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
