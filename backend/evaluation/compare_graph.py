"""So hai báo cáo ``evaluation.benchmark retrieval``: không đồ thị và có đồ thị quy chế.

    python -m evaluation.compare_graph <không đồ thị>.json <có đồ thị>.json [--output so_sanh.json]

Mốc công bằng là báo cáo không đồ thị có ``top_k`` bằng số đoạn sau khi thêm (6 cho câu nhiều bước,
12 cho câu tổng hợp), không phải ``top_k`` = 4. In số đo theo cả bộ, ``dev`` và ``test``, rồi liệt kê
từng câu đổi kết quả kèm việc đồ thị đã làm ở câu đó.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evaluation.benchmark import mean_or_none, percentile, rate

SPLITS = ("tất cả", "dev", "test")


def case_coverage(case: dict) -> float:
    coverage = case.get("coverage") or {}
    # Báo cáo cũ chưa có coverage_all; khi đó mọi đoạn đều nằm trong top_k nên hai số bằng nhau.
    return coverage.get("coverage_all", next(iter(coverage.values()), 0.0))


def measure(cases: list[dict]) -> dict:
    scored = [case for case in cases if case.get("evidence_groups")]
    unanswerable = [case for case in cases if not case["answerable"]]
    totals = [case["latency_ms"]["total"] for case in cases if case["latency_ms"].get("total") is not None]
    return {
        "cases": len(cases),
        "scored": len(scored),
        "all_groups": rate([case["all_groups_rank"] is not None for case in scored]),
        "coverage": mean_or_none([case_coverage(case) for case in scored]),
        "refused": rate([not case["strong_context"] for case in unanswerable]),
        "contexts": mean_or_none([float(len(case["contexts"])) for case in cases]),
        "p95_ms": percentile(totals, 0.95),
        "errors": sum(case.get("error") is not None for case in cases),
    }


def regulation(case: dict) -> dict:
    return (case.get("graph") or {}).get("regulation") or {}


def change_of(before: dict, after: dict) -> str | None:
    """"tốt lên"/"xấu đi" theo số nhóm bằng chứng tìm được, rồi theo việc cho qua ngưỡng căn cứ."""
    if before["strong_context"] != after["strong_context"]:
        better = after["strong_context"] == bool(after["answerable"])
        return "tốt lên" if better else "xấu đi"
    old, new = case_coverage(before), case_coverage(after)
    if old == new:
        return None
    return "tốt lên" if new > old else "xấu đi"


def compare(before: dict, after: dict) -> dict:
    old = {case["id"]: case for case in before["cases"]}
    new = {case["id"]: case for case in after["cases"]}
    if old.keys() != new.keys():
        raise SystemExit("Hai báo cáo không cùng bộ câu hỏi.")
    changed = []
    for case_id, case in new.items():
        change = change_of(old[case_id], case)
        if change is None:
            continue
        changed.append(
            {
                "id": case_id,
                "split": case.get("split"),
                "question": case["question"],
                "change": change,
                "coverage": [case_coverage(old[case_id]), case_coverage(case)],
                "all_groups": [old[case_id]["all_groups_rank"] is not None, case["all_groups_rank"] is not None],
                "strong_context": [old[case_id]["strong_context"], case["strong_context"]],
                "graph": {key: regulation(case).get(key) for key in ("mode", "reason", "added")},
            }
        )
    return {
        "top_k": [report["eval"]["top_k"] for report in (before, after)],
        "splits": {
            split: [
                measure([case for case in group.values() if split == SPLITS[0] or case.get("split") == split])
                for group in (old, new)
            ]
            for split in SPLITS
        },
        "graph": {
            "added": sum(bool(regulation(case).get("added")) for case in new.values()),
            "gathered": sum(
                regulation(case).get("mode") == "gather" and bool(regulation(case).get("added")) for case in new.values()
            ),
        },
        "changed": sorted(changed, key=lambda item: (item["change"], item["id"])),
    }


def config_differences(before: dict, after: dict) -> list[str]:
    """Trường cấu hình khác nhau ngoài cờ đồ thị: có thì chênh lệch không chỉ do đồ thị."""
    old, new = before.get("config") or {}, after.get("config") or {}
    return sorted(
        key for key in old.keys() & new.keys() if old[key] != new[key] and not key.startswith("graph_")
    )


def print_comparison(result: dict) -> None:
    print(f"Không đồ thị top_k={result['top_k'][0]}; có đồ thị top_k={result['top_k'][1]}")
    if result["config_differences"]:
        print(f"CẢNH BÁO: cấu hình khác nhau ở {', '.join(result['config_differences'])}")
    labels = {
        "all_groups": "đủ mọi nhóm bằng chứng",
        "coverage": "độ phủ bằng chứng",
        "refused": "chặn câu không có đáp án",
        "contexts": "số đoạn trung bình",
        "p95_ms": "p95 truy xuất (ms)",
        "errors": "câu lỗi",
    }
    for split, (old, new) in result["splits"].items():
        if not new["cases"]:
            continue
        print(f"\n{split}: {new['cases']} câu, {new['scored']} câu có bằng chứng")
        for key, label in labels.items():
            if old[key] is None or new[key] is None:
                continue
            percent = key in ("all_groups", "coverage", "refused")
            scale, digits, unit = (100, 1, "%") if percent else (1, 1, "")
            delta = (new[key] - old[key]) * scale
            print(f"  {label:<26} {old[key] * scale:.{digits}f}{unit} -> {new[key] * scale:.{digits}f}{unit} ({delta:+.{digits}f})")
    print(f"\nĐồ thị thêm đoạn ở {result['graph']['added']} câu, trong đó {result['graph']['gathered']} câu gom theo thực thể.")
    print(f"Câu đổi kết quả: {len(result['changed'])}")
    for item in result["changed"]:
        old, new = item["coverage"]
        graph = item["graph"]
        print(
            f"  [{item['change']}] {item['id']} ({item['split']}): phủ {old:.0%} -> {new:.0%}, "
            f"đồ thị {graph['mode'] or '-'}/{graph['reason'] or '-'}, thêm {graph['added'] or 0} đoạn. {item['question']}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("before", type=Path, help="Báo cáo không đồ thị.")
    parser.add_argument("after", type=Path, help="Báo cáo có đồ thị.")
    parser.add_argument("--output", type=Path, help="Ghi thêm kết quả so sánh ra JSON.")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    before, after = (json.loads(path.read_text(encoding="utf-8")) for path in (args.before, args.after))
    result = {**compare(before, after), "config_differences": config_differences(before, after)}
    print_comparison(result)
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
