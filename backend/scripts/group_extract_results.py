"""把 extract_results.json（扁平观点列表）转成 import_opinions 可读的报告分组 JSON。

用法（backend 目录）：
    python -m scripts.group_extract_results
    python -m scripts.group_extract_results --input ../data/views/extract_results.json
    python -m scripts.group_extract_results --input ... --output ../data/views/opinions_import.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

DEFAULT_IN = Path(__file__).resolve().parents[2] / "data" / "views" / "extract_results.json"
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "data" / "views" / "opinions_import.json"

# 观点字段（其余为报告级）
OPINION_FIELDS = (
    "variety_code",
    "contract_code",
    "horizon",
    "direction",
    "raw_direction",
    "strategy",
    "reason",
    "evidence",
    "source_page",
    "extraction_method",
    "confidence",
    "review_status",
)


def group_opinions(items: list[dict]) -> list[dict]:
    """按 file_hash 把扁平观点收成报告级结构。"""

    buckets: dict[str, dict] = {}
    order: list[str] = []

    for item in items or []:
        if not isinstance(item, dict):
            continue
        file_hash = (item.get("file_hash") or "").strip()
        if not file_hash:
            # 无哈希时用机构+日期+标题兜底
            file_hash = (
                f"{item.get('institution')}|{item.get('report_date')}|{item.get('title')}"
            )
        if file_hash not in buckets:
            order.append(file_hash)
            buckets[file_hash] = {
                "institution": item.get("institution"),
                "report_date": item.get("report_date"),
                "report_no": item.get("report_no"),
                "title": item.get("title"),
                "file_path": item.get("file_path"),
                "file_hash": item.get("file_hash") or None,
                "opinions": [],
            }
        opinion = {k: item.get(k) for k in OPINION_FIELDS}
        buckets[file_hash]["opinions"].append(opinion)

    return [buckets[h] for h in order]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="分组抽取结果供入库")
    parser.add_argument("--input", type=Path, default=DEFAULT_IN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    if not args.input.is_file():
        print(f"[ERR] 输入不存在：{args.input}", flush=True)
        return 1

    with args.input.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    if isinstance(payload, dict):
        items = payload.get("opinions") or payload.get("reports") or []
        if items and "opinions" in items[0]:
            reports = items
        else:
            reports = group_opinions(payload.get("opinions") or [])
    elif isinstance(payload, list):
        if payload and isinstance(payload[0], dict) and "opinions" in payload[0]:
            reports = payload
        else:
            reports = group_opinions(payload)
    else:
        print("[ERR] 无法识别的 JSON 结构", flush=True)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(reports, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    n_op = sum(len(r.get("opinions") or []) for r in reports)
    print(f"[OK] 报告 {len(reports)} 份，观点 {n_op} 条 → {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
