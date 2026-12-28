"""Vận hành đồ thị tri thức trong Neo4j (docs/configuration.md, mục Đồ thị tri thức).

    python -m scripts.graph rebuild             Dựng lại đồ thị chương trình đào tạo từ PostgreSQL
    python -m scripts.graph status              Đếm nút, quan hệ đang có
    python -m scripts.graph regulation-trial    Trích thử 20 đoạn quy chế, không ghi vào Neo4j
    python -m scripts.graph regulation-build    Trích phần còn thiếu và dựng lại đồ thị quy chế
    python -m scripts.graph regulation-sample   Xuất 100 quan hệ ngẫu nhiên để chấm tay
    python -m scripts.graph regulation-names    Xuất các cặp tên gần giống để duyệt bí danh

Hai lệnh đầu của phần quy chế gọi LLM của hồ sơ đã chọn ở tab Mô hình (tốn tiền); chưa chọn thì dừng.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from app.core.config import ConfigValidationError
from app.core.config_store import load_persisted_config
from app.db.repositories import invalidate_cache_for_document_groups
from app.db.session import SessionLocal
from app.graph import regulation_review as review
from app.graph import regulation_store
from app.graph.client import GraphUnavailable, close_graph_client, get_graph_client
from app.graph.curriculum_store import RebuildReport, graph_counts, rebuild
from app.graph.extraction import (
    ExtractionModel,
    ExtractionReport,
    ExtractionStopped,
    extract,
    load_chunks,
    scope_document_ids,
)
from app.graph.regulation import PROMPT_VERSION, REJECT_REASONS

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = BACKEND_DIR / "evaluation" / "reports"
MULTIHOP_CASES = BACKEND_DIR / "tests" / "fixtures" / "ptit_d26_multihop.json"


def print_rebuild_report(report: RebuildReport) -> None:
    lines = sum(d.source_lines for d in report.documents)
    relations = sum(d.relations for d in report.documents)
    print("Đồ thị chương trình đào tạo")
    print(f"  Chương trình: {len(report.documents)}")
    print(f"  Dòng học phần trong tài liệu (đếm độc lập): {lines}")
    print(f"  Quan hệ đã ghi: {relations}; đang có trong Neo4j: {report.counts.get('CO_HOC_PHAN', 0)}")
    for label in ("Nganh", "ChuyenNganh", "HocPhan", "OTuChon"):
        print(f"  {label}: {report.counts.get(label, 0)}")
    for document in report.documents:
        if document.source_lines == document.relations and not document.unparsed and not document.without_chunk:
            continue
        print(f"\n  {document.programme}: {document.relations}/{document.source_lines} dòng")
        for number, text in document.unparsed:
            print(f"    không trích được, dòng {number}: {text}")
        for text in document.without_chunk:
            print(f"    không tìm được đoạn gốc: {text}")
    for name in report.missing:
        print(f"\n  Thiếu tài liệu trong kho: {name}")
    for name in report.unknown:
        print(f"\n  Chưa khai báo trong chuong_trinh.csv: {name}")


def run_rebuild() -> int:
    client = get_graph_client()
    with SessionLocal() as session:
        report = rebuild(client, session)
        from app.graph.curriculum_store import load_sources

        sources, _ = load_sources(session)
        # Câu trả lời lưu đệm và câu trả lời đã chạy thử có thể dựa trên đồ thị cũ.
        invalidate_cache_for_document_groups(session, [source.document_id for source in sources])
        session.commit()
    print_rebuild_report(report)
    return 0


# ---------------------------------------------------------------------------
# Đồ thị quy chế
# ---------------------------------------------------------------------------
class CommandError(RuntimeError):
    pass


def _extraction_model() -> ExtractionModel:
    from app.core.model_profiles import graph_llm

    try:
        with SessionLocal() as session:
            model = graph_llm(session)
    except ConfigValidationError as exc:
        raise CommandError(f"Không dùng được hồ sơ mô hình trích quan hệ: {exc}") from exc
    if model is None:
        raise CommandError(
            "Chưa chọn mô hình trích quan hệ. Vào Cấu hình > Mô hình, chọn ở thẻ \"Mô hình trích quan hệ quy chế\". "
            "Hệ thống không tự dùng mô hình trả lời."
        )
    if not model.provider.is_configured():
        raise CommandError("Hồ sơ mô hình trích quan hệ thiếu API key hoặc địa chỉ.")
    return model


def _scope_chunks():
    with SessionLocal() as session:
        chunks = load_chunks(session, scope_document_ids(session))
    if not chunks:
        raise CommandError("Không có tài liệu nào trong GRAPH_REGULATION_DOCUMENTS còn hiệu lực trong kho.")
    return chunks


def _evidence_terms(split: str) -> list[list[str]]:
    """Cụm từ bằng chứng của bộ câu nhiều bước; image backend không có thư mục tests thì bỏ qua."""
    if not MULTIHOP_CASES.is_file():
        return []
    cases = json.loads(MULTIHOP_CASES.read_text("utf-8"))["cases"]
    return [group["terms"] for case in cases if case["split"] == split for group in case.get("evidence", [])]


def _progress(done: int, total: int) -> None:
    print(f"\r  {done}/{total} đoạn", end="", file=sys.stderr, flush=True)


def print_extraction(report: ExtractionReport) -> None:
    print(f"  Đoạn: {len(report.chunks)} (gọi LLM {report.called}, dùng kết quả đã lưu {report.cached})")
    print(f"  Quan hệ giữ lại: {report.kept}")
    for code, count in report.rejected.most_common():
        print(f"  Loại {count}: {REJECT_REASONS[code]}")
    if report.called:
        print(f"  Token lượt này (ước theo số ký tự): vào {report.input_tokens}, ra {report.output_tokens}")
    for chunk_id, error in list(report.errors.items())[:5]:
        print(f"  Lỗi ở {chunk_id}: {error}")


def run_regulation_trial(args: argparse.Namespace) -> int:
    model = _extraction_model()
    chunks = _scope_chunks()
    chosen = review.select_trial_chunks(
        chunks, args.count, preferred=_evidence_terms("dev"), avoided=_evidence_terms("test")
    )
    print(f"Trích thử bằng {model.signature}, prompt {PROMPT_VERSION}")
    report = extract(SessionLocal, model, [chunk for _, chunk in chosen], workers=args.workers, on_progress=_progress)
    print(file=sys.stderr)
    print_extraction(report)
    topics = [topic for topic, _ in chosen]
    print("  Chủ đề: " + ", ".join(f"{topic} {topics.count(topic)}" for topic in review.TOPICS))
    cost = review.estimate_cost(chunks, report)
    print(f"Ước tính cả phạm vi: {cost.chunks} đoạn, {cost.input_tokens} token vào, {cost.output_tokens} token ra")
    print("  (chưa gồm token suy luận nếu mô hình có suy luận)")
    if args.price_in is not None and args.price_out is not None:
        print(f"  Chi phí ước tính: {cost.usd(args.price_in, args.price_out):.2f} USD")
    output = args.output or REPORTS_DIR / "quy_che_trich_thu.csv"
    print(f"Đã ghi {review.write_relations(output, report.chunks)} quan hệ vào {output}")
    return 1 if report.errors else 0


def run_regulation_build(args: argparse.Namespace) -> int:
    from app.graph.regulation_search import entity_names

    model = _extraction_model()
    client = get_graph_client()
    print(f"Trích bằng {model.signature}, prompt {PROMPT_VERSION}")
    report = regulation_store.build(client, SessionLocal, model, workers=args.workers, on_progress=_progress)
    print(file=sys.stderr)
    print_extraction(report.extraction)
    with SessionLocal() as session:
        invalidate_cache_for_document_groups(session, report.documents)
        session.commit()
    entity_names.clear()
    print("Đồ thị quy chế")
    for label, count in sorted(report.counts.items()):
        print(f"  {label}: {count}")
    if report.extraction.errors:
        print("Còn đoạn lỗi nên tài liệu đó giữ bản cũ trong đồ thị. Chạy lại lệnh để trích tiếp.")
        return 1
    return 0


def _saved_extraction() -> ExtractionReport:
    """Chỉ đọc kết quả đã lưu của mô hình đang chọn; không gọi LLM."""
    model = _extraction_model()
    chunks = _scope_chunks()
    report = extract(SessionLocal, None, chunks, model_signature=model.signature)
    if not report.kept:
        raise CommandError("Chưa có kết quả trích nào của mô hình và prompt hiện tại.")
    if len(report.chunks) < len(chunks):
        print(f"Lưu ý: mới trích {len(report.chunks)}/{len(chunks)} đoạn.")
    return report


def run_regulation_sample(args: argparse.Namespace) -> int:
    sample = review.sample_relations(_saved_extraction().chunks, args.count, args.seed)
    output = args.output or REPORTS_DIR / f"quy_che_mau_cham_{args.seed}.csv"
    print(f"Đã ghi {review.write_relations(output, sample)} quan hệ vào {output}")
    print("Ghi x vào cột dung_sai cho quan hệ đúng. Cần từ 90% đúng; chưa đạt thì chấm mẫu mới bằng --seed khác.")
    return 0


def run_regulation_names(args: argparse.Namespace) -> int:
    pairs = regulation_store.near_duplicates(_saved_extraction().chunks)
    output = args.output or REPORTS_DIR / "quy_che_ten_gan_giong.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ten_1", "ten_2", "so_lan_1", "so_lan_2", "do_giong"])
        writer.writerows(pairs)
    print(f"Đã ghi {len(pairs)} cặp vào {output}. Cặp nào cùng nghĩa thì thêm vào app/graph/data/bi_danh_quy_che.csv.")
    return 0


REGULATION_COMMANDS = {
    "regulation-trial": (run_regulation_trial, "Trích thử vài đoạn quy chế, không ghi vào Neo4j"),
    "regulation-build": (run_regulation_build, "Trích phần còn thiếu và dựng lại đồ thị quy chế"),
    "regulation-sample": (run_regulation_sample, "Xuất quan hệ ngẫu nhiên để chấm tay"),
    "regulation-names": (run_regulation_names, "Xuất cặp tên gần giống để duyệt bí danh"),
}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Vận hành đồ thị tri thức trong Neo4j.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("rebuild", help="Dựng lại đồ thị chương trình đào tạo")
    commands.add_parser("status", help="Đếm nút, quan hệ đang có")
    for name, (_, help_text) in REGULATION_COMMANDS.items():
        command = commands.add_parser(name, help=help_text)
        if name != "regulation-build":
            command.add_argument("--output", type=Path, help="Tệp CSV kết quả")
        if name in ("regulation-trial", "regulation-build"):
            command.add_argument("--workers", type=int, default=4, help="Số lượt gọi LLM song song")
        if name == "regulation-trial":
            command.add_argument("--count", type=int, default=review.TRIAL_SIZE)
            command.add_argument("--price-in", type=float, help="USD cho một triệu token vào")
            command.add_argument("--price-out", type=float, help="USD cho một triệu token ra")
        if name == "regulation-sample":
            command.add_argument("--count", type=int, default=review.SAMPLE_SIZE)
            command.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    load_persisted_config()
    try:
        if args.command == "rebuild":
            return run_rebuild()
        if args.command in REGULATION_COMMANDS:
            return REGULATION_COMMANDS[args.command][0](args)
        client = get_graph_client()
        for label, count in sorted({**graph_counts(client), **regulation_store.graph_counts(client)}.items()):
            print(f"{label}: {count}")
        return 0
    except (CommandError, ExtractionStopped) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except GraphUnavailable as exc:
        print(f"Không dùng được Neo4j: {exc}", file=sys.stderr)
        return 1
    finally:
        close_graph_client()


if __name__ == "__main__":
    raise SystemExit(main())
