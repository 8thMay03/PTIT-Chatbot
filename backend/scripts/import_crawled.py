"""Import crawled PTIT documents into PostgreSQL knowledge groups, parse & index them.

Parser policy (per user specification):
- Scanned PDFs: ``llamaparse:agentic``
- Text-layer PDFs & DOCX: ``llamaparse:cost_effective``
- Markdown / TXT: ``text``

Idempotent & resumable:
- Reuses existing knowledge groups by name and skips files already ``active`` in the group.
- Pre-warms LlamaParse cache in parallel (4 workers) before sequential DB parse + chunk + embed.
- Skips ``quy-che-quy-dinh-old`` (kept only for manual versioning demos).

Usage (from ``backend/``):
    python -m scripts.import_crawled --dry-run
    python -m scripts.import_crawled
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.core.config_store import load_persisted_config
from app.core.model_profiles import load_selected_embedding_at_startup
from app.db.models import Dataset, Document
from app.db.repositories import create_dataset, get_dataset_by_name_ci
from app.db.session import SessionLocal, init_db
from app.embeddings import embedding_runtime
from app.ingestion import ingestion_pipeline
from app.ingestion.pipeline import dataset_dir
from app.parsers import LlamaParseParser, registry
from app.parsers.llamaparse import llamaparse_available
from app.parsers.scanned import detect_scanned_pdf


@dataclass(frozen=True)
class GroupSpec:
    folder: str
    name: str
    description: str
    department: str
    contact: str | None = None


GROUP_SPECS: dict[str, GroupSpec] = {
    "quy-che-quy-dinh": GroupSpec(
        folder="quy-che-quy-dinh",
        name="Quy chế - Quy định",
        description="Quy chế, quy định đào tạo, công tác sinh viên, học bổng và hành chính của Học viện.",
        department="Phòng Giáo vụ",
        contact="(024) 38 547 797 — giaovu@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "thong-bao-hoc-vu": GroupSpec(
        folder="thong-bao-hoc-vu",
        name="Thông báo học vụ",
        description="Thông báo học vụ, đăng ký học phần, thực tập, tốt nghiệp, tiếng Anh và biểu mẫu.",
        department="Phòng Giáo vụ",
        contact="(024) 38 547 797 — giaovu@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "chuong-trinh-dao-tao": GroupSpec(
        folder="chuong-trinh-dao-tao",
        name="Chương trình đào tạo",
        description="Chương trình đào tạo đại học chính quy theo ngành và chuyên ngành.",
        department="Phòng Đào tạo",
        contact="(024) 3351 2252 — daotao@ptit.edu.vn — Tầng 2 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "so-tay-sinh-vien": GroupSpec(
        folder="so-tay-sinh-vien",
        name="Sổ tay sinh viên",
        description="Sổ tay sinh viên PTIT theo từng khóa.",
        department="Phòng Chính trị và Công tác sinh viên",
        contact="(024) 38 547 795 — ctsv@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "hoc-phi": GroupSpec(
        folder="hoc-phi",
        name="Học phí",
        description="Quyết định mức thu học phí, kế hoạch thu học phí/học lại, xử lý nợ và miễn giảm học phí.",
        department="Phòng Tài chính kế toán",
        contact="(024) 38 547 796 — tckt@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "lich-thi-khao-thi": GroupSpec(
        folder="lich-thi-khao-thi",
        name="Lịch thi & Khảo thí",
        description="Kế hoạch thi kết thúc học phần, phúc khảo bài thi, điều kiện dự thi và thi CĐR tiếng Anh.",
        department="Trung tâm Khảo thí và Đảm bảo chất lượng giáo dục",
        contact="(024) 3854 3664 — khaothi@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "doi-song-sinh-vien": GroupSpec(
        folder="doi-song-sinh-vien",
        name="Đời sống sinh viên",
        description="Học bổng, điểm rèn luyện, BHYT, câu lạc bộ, thư viện, email PTIT, phòng ban và giới thiệu Học viện.",
        department="Phòng Chính trị và Công tác sinh viên",
        contact="(024) 38 547 795 — ctsv@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "faq": GroupSpec(
        folder="faq",
        name="Câu hỏi thường gặp (FAQ)",
        description="Các câu hỏi thường gặp chính thức của Học viện.",
        department="Phòng Giáo vụ",
        contact="(024) 38 547 797 — giaovu@ptit.edu.vn — Tầng 1 nhà A1, 96A Trần Phú, Hà Đông",
    ),
    "tuyen-sinh": GroupSpec(
        folder="tuyen-sinh",
        name="Tuyển sinh",
        description="Thông tin tuyển sinh ĐHCQ, phương thức xét tuyển, điểm chuẩn, nhập học và học bổng đầu vào.",
        department="Phòng Đào tạo",
        contact="(024) 3351 2252 — daotao@ptit.edu.vn — Tầng 2 nhà A1, 96A Trần Phú, Hà Đông",
    ),
}


@dataclass
class ImportItem:
    dataset_folder: str
    file_path: Path
    title: str
    source_url: str
    issued_date: date
    expiry_date: date | None
    is_scanned: bool
    parser_name: str


def parse_iso_date(val: str | None, fallback: date) -> date:
    if not val:
        return fallback
    try:
        return date.fromisoformat(val[:10])
    except ValueError:
        return fallback


def choose_parser(path: Path, rel_posix: str, scan_map: dict[str, bool]) -> tuple[bool, str]:
    ext = path.suffix.lower()
    if ext in {".md", ".txt"}:
        return False, "text"
    if ext == ".pdf":
        detected = detect_scanned_pdf(path)
        if detected is None and rel_posix in scan_map:
            detected = scan_map[rel_posix]
        is_sc = bool(detected)
        return is_sc, ("llamaparse:agentic" if is_sc else "llamaparse:cost_effective")
    if ext == ".docx":
        return False, "llamaparse:cost_effective"
    return False, "docling"


def build_title(base_title: str, file_path: Path, total_files: int) -> str:
    if total_files <= 1:
        return base_title[:500]
    ext = file_path.suffix.lower().lstrip(".").upper()
    stem = file_path.stem
    # Extract trailing attachment tag if present (e.g., "...-1-qd1192-thong-tin-tsdhcq-1")
    parts = stem.split("-")
    tag = ""
    if file_path.suffix.lower() in {".pdf", ".docx"} and len(parts) > 3:
        tag = f" ({ext}: {file_path.name[:60]})"
    elif file_path.suffix.lower() == ".md":
        tag = " (Nội dung thông báo)"
    return f"{base_title}{tag}"[:500]


def collect_items(crawled_root: Path) -> list[ImportItem]:
    manifest = json.loads((crawled_root / "manifest.json").read_text(encoding="utf-8"))
    scan_map_path = crawled_root / "scan_map.json"
    scan_map: dict[str, bool] = (
        json.loads(scan_map_path.read_text(encoding="utf-8")) if scan_map_path.is_file() else {}
    )
    fallback_date = date(2026, 12, 16)
    items: list[ImportItem] = []
    seen_paths: set[Path] = set()

    for rec in manifest.get("records", []):
        ds_folder = rec.get("dataset") or ""
        if ds_folder not in GROUP_SPECS:
            continue
        files = rec.get("files") or []
        issued = parse_iso_date(rec.get("published_date"), fallback_date)
        expiry_raw = rec.get("expiry_date")
        expiry = parse_iso_date(expiry_raw, issued) if expiry_raw else None
        if expiry is not None and expiry < issued:
            expiry = None

        for rel in files:
            if "version-demo-old" in rel:
                continue
            fp = (crawled_root / rel).resolve()
            if not fp.is_file() or fp in seen_paths:
                continue
            seen_paths.add(fp)
            is_sc, parser_name = choose_parser(fp, rel, scan_map)
            items.append(
                ImportItem(
                    dataset_folder=ds_folder,
                    file_path=fp,
                    title=build_title(rec.get("title") or fp.stem, fp, len(files)),
                    source_url=rec.get("source_url") or "",
                    issued_date=issued,
                    expiry_date=expiry,
                    is_scanned=is_sc,
                    parser_name=parser_name,
                )
            )
    return items


def ensure_runtime_ready() -> None:
    init_db()
    load_persisted_config()
    load_selected_embedding_at_startup()
    embedding_runtime.warm_up()
    # Ensure LlamaParse is registered in case persisted config enabled it after import
    if llamaparse_available():
        try:
            registry.get_parser(Path("dummy.pdf"), parser_name="llamaparse")
        except Exception:
            registry.register(LlamaParseParser())


def ensure_datasets(dry_run: bool) -> dict[str, str]:
    mapping: dict[str, str] = {}
    with SessionLocal() as session:
        for folder, spec in GROUP_SPECS.items():
            existing = get_dataset_by_name_ci(session, spec.name)
            if existing is not None:
                mapping[folder] = existing.id
                print(f"  [EXIST] {spec.name} ({existing.id})")
            elif dry_run:
                mapping[folder] = f"<new:{folder}>"
                print(f"  [WOULD CREATE] {spec.name} | dept={spec.department}")
            else:
                created = create_dataset(
                    session,
                    name=spec.name,
                    description=spec.description,
                    department=spec.department,
                    contact=spec.contact,
                    enabled=True,
                )
                session.commit()
                mapping[folder] = created.id
                print(f"  [CREATED] {spec.name} ({created.id}) | dept={spec.department}")
    return mapping


def prewarm_llamaparse(tasks: list[tuple[Path, str]], workers: int) -> dict[Path, str]:
    """Run remote LlamaParse conversions in parallel; returns {path: error_msg} for failures."""
    failures: dict[Path, str] = {}
    if not tasks:
        return failures
    print(f"\nPre-warming LlamaParse for {len(tasks)} PDF/DOCX file(s) with {workers} workers...")
    done = 0

    def _run_one(path: Path, parser_name: str) -> tuple[Path, str | None, float]:
        t0 = time.monotonic()
        tier = parser_name.split(":", 1)[1] if ":" in parser_name else None
        try:
            parser = LlamaParseParser(tier)
            parser.parse(path)
            return path, None, time.monotonic() - t0
        except Exception as exc:
            return path, str(exc), time.monotonic() - t0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run_one, p, pn) for p, pn in tasks]
        for fut in as_completed(futs):
            path, err, dt = fut.result()
            done += 1
            if err:
                failures[path] = err
                print(f"  [{done}/{len(tasks)}] [ERR] {path.name} ({dt:.1f}s): {err}")
            else:
                print(f"  [{done}/{len(tasks)}] [OK]  {path.name} ({dt:.1f}s)")
    return failures


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Import, parse and index crawled PTIT documents")
    default_crawled = settings.documents_path / "crawled"
    parser.add_argument("--crawled-dir", type=Path, default=default_crawled)
    parser.add_argument("--workers", type=int, default=4, help="Parallel LlamaParse workers")
    parser.add_argument("--dry-run", action="store_true", help="Inspect plan without writing DB or calling LlamaParse")
    args = parser.parse_args()

    ensure_runtime_ready()
    emb_ready = embedding_runtime.is_ready()
    emb_sig = embedding_runtime.signature() if emb_ready else None
    print(f"Database:       {settings.database_url.split('@')[-1] if '@' in settings.database_url else settings.database_url}")
    print(f"Crawled dir:    {args.crawled_dir}")
    print(f"LlamaParse:     available={llamaparse_available()} default_tier={settings.llamaparse_tier}")
    print(f"Embedding:      ready={emb_ready} signature={emb_sig}")

    if not llamaparse_available():
        print("ERROR: LlamaParse is not available (check LLAMAPARSE_ENABLED & LLAMA_CLOUD_API_KEY).")
        return 1
    if not emb_ready:
        print(f"ERROR: Embedding runtime is not ready: {getattr(embedding_runtime, 'last_error', 'unknown')}")
        return 1

    print("\n1/4 Ensuring knowledge groups...")
    ds_map = ensure_datasets(dry_run=args.dry_run)

    items = collect_items(args.crawled_dir.resolve())

    # Map existing documents in DB by (dataset_id, file_name)
    existing_docs: dict[tuple[str, str], tuple[str, str, str]] = {}
    with SessionLocal() as session:
        for doc in session.scalars(select(Document)).all():
            existing_docs[(doc.dataset_id, doc.file_name)] = (doc.id, doc.status, doc.source_path)

    pending: list[tuple[ImportItem, str, str | None]] = []
    skipped_active = 0
    for it in items:
        ds_id = ds_map[it.dataset_folder]
        ex = existing_docs.get((ds_id, it.file_path.name))
        if ex is not None:
            doc_id, status, _ = ex
            if status == "active":
                skipped_active += 1
                continue
            pending.append((it, ds_id, doc_id))
        else:
            pending.append((it, ds_id, None))

    by_parser = Counter(it.parser_name for it, _, _ in pending)
    by_group = Counter(GROUP_SPECS[it.dataset_folder].name for it, _, _ in pending)
    print(f"\nPlan summary: {len(pending)} document(s) to process, {skipped_active} already active (skipped).")
    print("  By parser:", dict(by_parser))
    print("  By group: ", dict(by_group))

    if args.dry_run:
        return 0

    # 2/4 Store uploads for any document not yet in DB
    print(f"\n2/4 Storing {sum(1 for _, _, did in pending if did is None)} new file(s) into system...")
    to_extract: list[tuple[ImportItem, str, Path]] = []
    store_errors: list[str] = []
    for it, ds_id, existing_doc_id in pending:
        if existing_doc_id is not None:
            stored_path = dataset_dir(ds_id) / it.file_path.name
            to_extract.append((it, existing_doc_id, stored_path))
            continue
        try:
            payload = ingestion_pipeline.store_upload(
                it.file_path.name,
                it.file_path.read_bytes(),
                dataset_id=ds_id,
                title=it.title,
                issued_date=it.issued_date,
                source=it.source_url,
                is_official=True,
                expiry_date=it.expiry_date,
                is_scanned=it.is_scanned,
            )
            doc_id = payload["id"]
            stored_path = dataset_dir(ds_id) / it.file_path.name
            to_extract.append((it, doc_id, stored_path))
        except Exception as exc:
            msg = f"store_upload {it.file_path.name}: {exc}"
            store_errors.append(msg)
            print(f"  [ERR] {msg}")

    print(f"  Stored/queued {len(to_extract)} document(s) ({len(store_errors)} error(s)).")

    # 3/4 Pre-warm LlamaParse in parallel
    lp_tasks = [(sp, it.parser_name) for it, _, sp in to_extract if it.parser_name.startswith("llamaparse")]
    lp_failures = prewarm_llamaparse(lp_tasks, workers=max(1, args.workers))

    # 4/4 Extract (parse from cache/text -> chunk -> embed -> active)
    print(f"\n4/4 Parsing, chunking & embedding {len(to_extract)} document(s)...")
    ok_count = 0
    total_chunks = 0
    extract_errors: list[str] = []
    for idx, (it, doc_id, sp) in enumerate(to_extract, start=1):
        if sp in lp_failures:
            msg = f"{it.file_path.name} ({it.parser_name}): {lp_failures[sp]}"
            extract_errors.append(msg)
            print(f"  [{idx}/{len(to_extract)}] [SKIP] {msg}")
            continue
        t0 = time.monotonic()
        try:
            res = ingestion_pipeline.extract_document(
                sp,
                document_id=doc_id,
                parser_name=it.parser_name,
            )
            ok_count += 1
            ch = int(res.get("chunk_count") or 0)
            total_chunks += ch
            print(f"  [{idx}/{len(to_extract)}] [ACTIVE] {it.file_path.name} ({it.parser_name}) -> {ch} chunks ({time.monotonic() - t0:.1f}s)")
        except Exception as exc:
            msg = f"{it.file_path.name} ({it.parser_name}): {exc}"
            extract_errors.append(msg)
            print(f"  [{idx}/{len(to_extract)}] [ERR] {msg}")

    print("\n" + "=" * 70)
    print(f"IMPORT COMPLETE: {ok_count}/{len(to_extract)} active (+{total_chunks} chunks), {skipped_active} pre-existing active.")
    if store_errors or extract_errors:
        print(f"Errors ({len(store_errors) + len(extract_errors)}):")
        for e in store_errors + extract_errors:
            print("  -", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
