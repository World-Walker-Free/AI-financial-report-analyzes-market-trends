"""观点批量抽取脚本（全品种 / 全日期 / MySQL）。

用法（在 backend 目录下）：
    # 全品种、全日期、仅规则
    python -m scripts.run_extract --variety ALL --start 2024-03-01 --end 2024-03-31 --no-ai

    # 指定品种与日期
    python -m scripts.run_extract --variety RB --start 2024-03-25 --end 2024-03-29

    # 写入 MySQL（需 DATABASE_URL 指向企业库）
    python -m scripts.run_extract --variety ALL --no-ai --use-db --limit 50

    # 只统计候选
    python -m scripts.run_extract --count-only --variety ALL

输出：
    data/views/extract_results.json
    data/views/extract_failures.json
    data/views/extract_summary.json
进度：
    扫描总数 → 处理进度 n/total → 汇总 JSON（不用 tqdm）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.extractor import extract_report  # noqa: E402
from app.services.rule_extractor import (  # noqa: E402
    contains_variety,
    contains_variety_any,
    detect_varieties,
)

DEFAULT_DATA_DIR = Path(
    r"C:\Users\akr\OneDrive\桌面\生产实习\期货研报标准化数据集_V1.0\V1.0\data"
)
DEFAULT_OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "views"

# 数据集实际覆盖：2024-03-01 ~ 2024-03-31
DEFAULT_START = "2024-03-01"
DEFAULT_END = "2024-03-31"
ALL_VARIETIES = "ALL"

BATCH_PRESETS = {
    1: {"limit": 5, "use_ai": True, "desc": "第一批：5份验证结构"},
    2: {"limit": 20, "use_ai": False, "desc": "第二批：20份验证规则与溯源"},
    3: {"limit": 100, "use_ai": True, "desc": "第三批：50-100份评估"},
}


def _is_all(variety_code: str | None) -> bool:
    return variety_code is None or str(variety_code).upper() in ("ALL", "*", "")


def _match_variety(text: str, variety_code: str | None) -> bool:
    if _is_all(variety_code):
        return contains_variety_any(text)
    return contains_variety(text, str(variety_code).upper())


def iter_reports(
    data_dir: Path,
    start_date: str = DEFAULT_START,
    end_date: str = DEFAULT_END,
    variety_code: str | None = ALL_VARIETIES,
    limit: int | None = None,
):
    """按日期与处理状态读取标准化研报；品种过滤支持 ALL。"""

    data_dir = Path(data_dir)
    count = 0

    for folder in ("data1", "data2"):
        folder_path = data_dir / folder
        if not folder_path.is_dir():
            continue

        for file_path in sorted(folder_path.rglob("*.json")):
            try:
                with file_path.open("r", encoding="utf-8") as f:
                    report = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue

            if report.get("processing_status") != "SUCCESS":
                continue

            report_date = report.get("report_date")
            if not report_date:
                continue
            if start_date and end_date and not (start_date <= report_date <= end_date):
                continue

            text = report.get("cleaned_text") or ""
            if not _match_variety(text, variety_code):
                continue

            try:
                rel = file_path.resolve().relative_to(
                    Path(__file__).resolve().parents[2]
                )
                report["relative_path"] = str(rel).replace("\\", "/")
            except ValueError:
                report["relative_path"] = str(file_path.name)

            yield report
            count += 1
            if limit is not None and count >= limit:
                return


def count_candidates(
    data_dir: Path,
    start_date: str,
    end_date: str,
    variety_code: str | None,
) -> dict:
    """统计候选研报数量，可附带品种分布。"""

    n = 0
    variety_hit: Counter = Counter()
    data_dir = Path(data_dir)
    for folder in ("data1", "data2"):
        folder_path = data_dir / folder
        if not folder_path.is_dir():
            continue
        for file_path in folder_path.rglob("*.json"):
            try:
                with file_path.open("r", encoding="utf-8") as f:
                    report = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            if report.get("processing_status") != "SUCCESS":
                continue
            rd = report.get("report_date")
            if not rd or not (start_date <= rd <= end_date):
                continue
            text = report.get("cleaned_text") or ""
            if not _match_variety(text, variety_code):
                continue
            n += 1
            if _is_all(variety_code):
                for code in detect_varieties(text):
                    variety_hit[code] += 1
    result = {"candidates": n}
    if variety_hit:
        result["by_variety_reports"] = dict(variety_hit.most_common())
    return result


def _process_one(report: dict, variety_code: str | None, use_ai: bool) -> dict:
    result = extract_report(report, variety_code=variety_code, use_ai=use_ai)
    return {
        "file_hash": report.get("file_hash"),
        "filename": report.get("filename"),
        "institution": report.get("institution"),
        "report_date": report.get("report_date"),
        "title": report.get("title"),
        "relative_path": report.get("relative_path"),
        "used_ai": result.used_ai,
        "rule_hit": result.rule_hit,
        "elapsed_ms": result.elapsed_ms,
        "opinions": [o.model_dump() for o in result.opinions],
        "failures": [f.model_dump() for f in result.failures],
    }


def _log(msg: str) -> None:
    """进度与提示：stdout，保证终端直接可见。"""

    print(msg, flush=True)


def run_batch(
    data_dir: Path,
    out_dir: Path,
    start_date: str,
    end_date: str,
    variety_code: str | None = ALL_VARIETIES,
    limit: int | None = None,
    use_ai: bool = True,
    workers: int = 3,
    use_db: bool = False,
) -> dict:
    """执行一批抽取并落盘；可选写入 MySQL。"""

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scope = variety_code or ALL_VARIETIES
    _log(f"[1/4] 扫描候选研报：variety={scope}  {start_date} ~ {end_date} ...")
    t_scan = time.perf_counter()
    reports = list(
        iter_reports(data_dir, start_date, end_date, variety_code, limit)
    )
    total = len(reports)
    scan_s = round(time.perf_counter() - t_scan, 2)
    _log(f"[2/4] 扫描完成：一共 {total} 份（{scan_s}s）")
    if total == 0:
        _log("[WARN] 没有符合条件的研报，请检查日期/品种/数据目录")
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "data_dir": str(data_dir),
            "start_date": start_date,
            "end_date": end_date,
            "variety_code": scope,
            "use_ai": use_ai,
            "batch_reports": 0,
            "rule_hit_reports": 0,
            "ai_used_reports": 0,
            "no_opinion_reports": 0,
            "total_opinions": 0,
            "valid_opinions": 0,
            "low_confidence_opinions": 0,
            "failure_records": 0,
            "by_method": {"RULE": 0, "AI": 0},
            "by_direction": {d: 0 for d in ("BULL", "BEAR", "NEUTRAL", "UNKNOWN")},
            "by_variety": {},
            "avg_process_ms": 0,
            "max_process_ms": 0,
            "db_written": 0,
            "db_error": None,
            "db_target": None,
            "use_db": use_db,
        }

    mode = "规则+AI" if use_ai else "仅规则"
    _log(f"[3/4] 开始抽取（{mode}，workers={max(1, min(workers, 5))}）...")

    all_opinions: list = []
    all_failures: list = []
    per_report: list = []
    used_ai_count = 0
    rule_hit_count = 0
    no_opinion_count = 0
    elapsed_list: list[int] = []
    opinion_running = 0
    fail_running = 0
    done = 0
    t_proc = time.perf_counter()
    # 每 N 份打一行进度；总数很小时每份都打
    step = 1 if total <= 50 else max(1, total // 20)

    workers = max(1, min(workers, 5))

    def _on_done(item: dict) -> None:
        nonlocal done, opinion_running, fail_running, rule_hit_count, used_ai_count, no_opinion_count
        per_report.append(item)
        elapsed_list.append(item.get("elapsed_ms") or 0)
        if item.get("used_ai"):
            used_ai_count += 1
        if item.get("rule_hit"):
            rule_hit_count += 1
        ops = item.get("opinions") or []
        fails = item.get("failures") or []
        if not ops:
            no_opinion_count += 1
        all_opinions.extend(ops)
        all_failures.extend(fails)
        opinion_running += len(ops)
        fail_running += len(fails)
        done += 1
        if done % step == 0 or done == total:
            elapsed = time.perf_counter() - t_proc
            speed = done / elapsed if elapsed > 0 else 0
            remain = (total - done) / speed if speed > 0 else 0
            _log(
                f"  进度 {done}/{total}  "
                f"({done * 100 // total}%)  "
                f"观点 {opinion_running}  失败 {fail_running}  "
                f"耗时 {elapsed:.1f}s  预计剩余 {remain:.0f}s"
            )

    if workers == 1:
        for r in reports:
            try:
                item = _process_one(r, variety_code, use_ai)
            except Exception as exc:
                item = {
                    "file_hash": r.get("file_hash"),
                    "filename": r.get("filename"),
                    "used_ai": False,
                    "rule_hit": False,
                    "elapsed_ms": 0,
                    "opinions": [],
                    "failures": [
                        {
                            "file_hash": r.get("file_hash"),
                            "filename": r.get("filename"),
                            "stage": "process",
                            "error_type": "PROCESS_ERROR",
                            "message": str(exc)[:300],
                        }
                    ],
                }
            _on_done(item)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(_process_one, r, variety_code, use_ai)
                for r in reports
            ]
            for fut in as_completed(futures):
                try:
                    item = fut.result()
                except Exception as exc:
                    # as_completed 不保证对应关系，用异常信息补一条失败
                    item = {
                        "file_hash": "",
                        "filename": None,
                        "used_ai": False,
                        "rule_hit": False,
                        "elapsed_ms": 0,
                        "opinions": [],
                        "failures": [
                            {
                                "file_hash": "",
                                "stage": "process",
                                "error_type": "PROCESS_ERROR",
                                "message": str(exc)[:300],
                            }
                        ],
                    }
                _on_done(item)

    # 保持输入顺序
    order = {r.get("file_hash"): i for i, r in enumerate(reports)}
    per_report.sort(key=lambda x: order.get(x.get("file_hash"), 10**9))

    proc_s = round(time.perf_counter() - t_proc, 2)
    _log(
        f"[4/4] 抽取完成：处理 {done}/{total} 份，"
        f"观点 {len(all_opinions)} 条，失败记录 {len(all_failures)} 条，"
        f"耗时 {proc_s}s"
    )

    # 可选入库（MySQL / 配置的 DATABASE_URL）
    db_written = 0
    db_error = None
    db_target = None
    if use_db:
        _log("[DB] 开始写入数据库 ...")
        try:
            from app.config import DATABASE_URL
            from app.database import SessionLocal
            from app.repositories.import_service import import_report
            from app.services.variety_dict import ensure_variety_rows

            db_target = DATABASE_URL.split("@")[-1] if "@" in DATABASE_URL else DATABASE_URL
            db = SessionLocal()
            try:
                ensure_variety_rows(db)
                for item in per_report:
                    if not item.get("opinions"):
                        continue
                    meta = {
                        "institution": item.get("institution"),
                        "report_date": item.get("report_date"),
                        "title": item.get("title"),
                        "file_path": item.get("relative_path"),
                        "file_hash": item.get("file_hash"),
                    }
                    try:
                        db_written += import_report(db, meta, item["opinions"])
                    except Exception as exc:
                        db.rollback()
                        all_failures.append(
                            {
                                "file_hash": item.get("file_hash"),
                                "stage": "db",
                                "error_type": "DB_IMPORT_ERROR",
                                "message": str(exc)[:300],
                            }
                        )
            finally:
                db.close()
            _log(f"[DB] 写入完成：新增观点 {db_written} 条")
        except Exception as exc:
            db_error = str(exc)[:400]
            _log(f"[DB] 写入失败：{db_error}")


    valid_opinions = [
        o for o in all_opinions if o.get("direction") != "UNKNOWN"
    ]
    low_conf = [
        o for o in all_opinions if float(o.get("confidence") or 0) < 0.6
    ]
    by_method = {
        "RULE": sum(1 for o in all_opinions if o.get("extraction_method") == "RULE"),
        "AI": sum(1 for o in all_opinions if o.get("extraction_method") == "AI"),
    }
    by_direction = {d: 0 for d in ("BULL", "BEAR", "NEUTRAL", "UNKNOWN")}
    by_variety: Counter = Counter()
    for o in all_opinions:
        d = o.get("direction")
        if d in by_direction:
            by_direction[d] += 1
        by_variety[str(o.get("variety_code") or "")] += 1

    avg_ms = round(sum(elapsed_list) / len(elapsed_list), 1) if elapsed_list else 0
    max_ms = max(elapsed_list) if elapsed_list else 0

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "start_date": start_date,
        "end_date": end_date,
        "variety_code": variety_code or ALL_VARIETIES,
        "use_ai": use_ai,
        "use_db": use_db,
        "db_target": db_target,
        "batch_reports": len(reports),
        "rule_hit_reports": rule_hit_count,
        "ai_used_reports": used_ai_count,
        "no_opinion_reports": no_opinion_count,
        "total_opinions": len(all_opinions),
        "valid_opinions": len(valid_opinions),
        "low_confidence_opinions": len(low_conf),
        "failure_records": len(all_failures),
        "by_method": by_method,
        "by_direction": by_direction,
        "by_variety": dict(by_variety.most_common()),
        "avg_process_ms": avg_ms,
        "max_process_ms": max_ms,
        "db_written": db_written,
        "db_error": db_error,
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    (out_dir / "extract_results.json").write_text(
        json.dumps(all_opinions, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "extract_failures.json").write_text(
        json.dumps(all_failures, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "extract_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / f"extract_results_{stamp}.json").write_text(
        json.dumps(all_opinions, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _log(f"[OUT] 结果目录：{out_dir}")
    _log(
        f"[OUT] 观点 {len(all_opinions)} 条 → extract_results.json；"
        f"失败 {len(all_failures)} 条 → extract_failures.json"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="全品种观点批量抽取")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--start", default=DEFAULT_START, help="开始日期，含")
    parser.add_argument("--end", default=DEFAULT_END, help="结束日期，含")
    parser.add_argument(
        "--variety",
        default=ALL_VARIETIES,
        help="品种代码或 ALL（默认全部品种）",
    )
    parser.add_argument("--limit", type=int, default=None, help="最多处理份数")
    parser.add_argument("--batch", type=int, choices=(1, 2, 3), default=None)
    parser.add_argument("--no-ai", action="store_true", help="关闭 AI 兜底")
    parser.add_argument("--use-ai", action="store_true", help="强制开启 AI 兜底")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--use-db", action="store_true", help="抽取后写入数据库")
    parser.add_argument("--count-only", action="store_true", help="只统计候选数量")
    args = parser.parse_args(argv)

    variety = ALL_VARIETIES if _is_all(args.variety) else args.variety.upper()

    use_ai = True
    limit = args.limit
    if args.batch:
        preset = BATCH_PRESETS[args.batch]
        if limit is None:
            limit = preset["limit"]
        if not args.use_ai and not args.no_ai:
            use_ai = preset["use_ai"]
    if args.no_ai:
        use_ai = False
    if args.use_ai:
        use_ai = True

    if args.count_only:
        _log("[COUNT] 统计候选研报 ...")
        stats = count_candidates(args.data_dir, args.start, args.end, variety)
        _log(f"[COUNT] 候选一共 {stats.get('candidates', 0)} 份")
        print(json.dumps(stats, ensure_ascii=False, indent=2), flush=True)
        return 0

    t0 = time.perf_counter()
    summary = run_batch(
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        start_date=args.start,
        end_date=args.end,
        variety_code=variety,
        limit=limit,
        use_ai=use_ai,
        workers=args.workers,
        use_db=args.use_db,
    )
    summary["wall_seconds"] = round(time.perf_counter() - t0, 2)
    _log("[DONE] 全部结束，摘要如下：")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
