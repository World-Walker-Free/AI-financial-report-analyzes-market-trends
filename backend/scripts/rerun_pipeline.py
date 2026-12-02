
import argparse
import json
import shutil
import sys

from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from backend.app.services.parser import parse_report
from backend.app.services.cleaner import clean_report

from backend.app.services.normalizer import (
    calculate_file_hash,
    normalize_report
)

from backend.app.services.quality import (
    assess_quality,
    build_quality_metrics
)

from backend.app.services.ocr_utils import check_ocr


DATA_DIR = PROJECT_ROOT / "data"

RAW_DIR = DATA_DIR / "raw"
PARSED_DIR = DATA_DIR / "parsed"
CLEANED_DIR = DATA_DIR / "cleaned"
NORMALIZED_DIR = DATA_DIR / "normalized"
REVIEW_DIR = DATA_DIR / "review"
REJECTED_DIR = DATA_DIR / "rejected"

LOG_DIR = PROJECT_ROOT / "logs"

INDEX_PATH = LOG_DIR / "processed_index.json"

SUMMARY_PATH = (
    LOG_DIR / "incremental_summary.json"
)

ERROR_PATH = (
    LOG_DIR / "incremental_errors.jsonl"
)

SUSPECTS_PATH = (
    LOG_DIR / "success_suspects.csv"
)


SUPPORTED_SUFFIXES = {
    ".pdf",
    ".html",
    ".htm"
}


TARGET_STATUSES = {
    "SUCCESS",
    "PARTIAL",
    "EMPTY_CONTENT",
    "QUALITY_FAILED",
    "PARSE_FAILED"
}


QUALITY_OUTPUT_DIRS = {
    "SUCCESS": NORMALIZED_DIR,
    "PARTIAL": REVIEW_DIR,
    "EMPTY_CONTENT": REJECTED_DIR,
    "QUALITY_FAILED": REJECTED_DIR
}


OUTPUT_DIRECTORIES = (
    NORMALIZED_DIR,
    REVIEW_DIR,
    REJECTED_DIR
)


PROCESSING_DIRECTORIES = (
    PARSED_DIR,
    CLEANED_DIR,
    NORMALIZED_DIR,
    REVIEW_DIR,
    REJECTED_DIR
)


STATUS_PRIORITY = {
    "EMPTY_CONTENT": 0,
    "QUALITY_FAILED": 1,
    "PARSE_FAILED": 2,
    "PARTIAL": 3,
    "SUCCESS": 4
}


def current_time():
    """获取当前时间。"""

    return datetime.now().isoformat(
        timespec="seconds"
    )


def normalize_path(path):
    """统一文件路径格式。"""

    return (
        Path(path)
        .resolve()
        .as_posix()
        .casefold()
    )


def load_json(file_path):
    """读取已有 JSON 文件。"""

    path = Path(file_path)

    if not path.is_file():
        return None

    with path.open(
        "r",
        encoding="utf-8-sig"
    ) as file:

        return json.load(file)


def save_json(data, file_path):
    """使用临时文件安全保存 JSON 数据。"""

    path = Path(file_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = path.with_name(
        path.name + ".tmp"
    )

    try:

        with temp_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=4
            )

        temp_path.replace(path)

    finally:

        if temp_path.exists():
            temp_path.unlink()


def append_jsonl(data, file_path):
    """向 JSONL 文件追加日志记录。"""

    path = Path(file_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with path.open(
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                data,
                ensure_ascii=False
            ) + "\n"
        )


def build_output_name(file_path):
    """构造研报处理结果的文件名称。"""

    path = Path(file_path)

    suffix = (
        path.suffix
        .lower()
        .lstrip(".")
    )

    return f"{path.stem}__{suffix}.json"


def build_output_path(
    file_path,
    output_dir
):
    """按照原始研报目录构造结果文件路径。"""

    path = Path(file_path).resolve()

    relative_parent = (
        path.parent.relative_to(
            RAW_DIR.resolve()
        )
    )

    return (
        Path(output_dir)
        / relative_parent
        / build_output_name(path)
    )


def collect_raw_files():
    """获取正式研报目录中的本地文件。"""

    files = {}

    for folder in (
        "data1",
        "data2"
    ):

        directory = RAW_DIR / folder

        if not directory.is_dir():
            continue

        for path in directory.rglob("*"):

            if not path.is_file():
                continue

            if (
                path.suffix.lower()
                not in SUPPORTED_SUFFIXES
            ):
                continue

            files[
                normalize_path(path)
            ] = path.resolve()

    return files


def load_suspect_paths():
    """读取疑似异常研报清单。"""

    import csv

    paths = set()

    if not SUSPECTS_PATH.is_file():
        return paths

    with SUSPECTS_PATH.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            source_path = row.get(
                "SourcePath"
            )

            if source_path:

                paths.add(
                    normalize_path(source_path)
                )

    return paths


def get_existing_json(
    record,
    field,
    default_path
):
    """获取历史记录对应的中间处理结果。"""

    candidates = [
        Path(default_path)
    ]

    recorded_path = record.get(field)

    if recorded_path:

        path = Path(recorded_path)

        if not path.is_absolute():

            path = PROJECT_ROOT / path

        candidates.append(path)

    for candidate in candidates:

        candidate = candidate.resolve()

        if not candidate.is_relative_to(
            DATA_DIR.resolve()
        ):
            continue

        if not candidate.is_file():
            continue

        result = load_json(candidate)

        if isinstance(result, dict):

            return result

    return None


def get_existing_normalized(file_path):
    """读取已生成的标准化研报结果。"""

    for directory in OUTPUT_DIRECTORIES:

        path = build_output_path(
            file_path,
            directory
        )

        if not path.is_file():
            continue

        result = load_json(path)

        if isinstance(result, dict):
            return result

    return {}


def create_backup_directory():
    """创建本轮增量处理的备份目录。"""

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_dir = (
        LOG_DIR
        / "backups"
        / f"incremental_{timestamp}"
    )

    backup_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    return backup_dir


def backup_file(
    file_path,
    backup_dir
):
    """按照项目目录结构备份文件。"""

    path = Path(file_path).resolve()

    if not path.is_file():
        return None

    relative_path = path.relative_to(
        PROJECT_ROOT
    )

    target_path = (
        backup_dir
        / relative_path
    )

    target_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if not target_path.exists():

        shutil.copy2(
            path,
            target_path
        )

    return target_path


def backup_report_outputs(
    file_path,
    backup_dir
):
    """备份单份研报的全部已有处理结果。"""

    backups = []

    for directory in PROCESSING_DIRECTORIES:

        path = build_output_path(
            file_path,
            directory
        )

        backup_path = backup_file(
            path,
            backup_dir
        )

        if backup_path:

            backups.append(
                (path, backup_path)
            )

    return backups


def restore_report_outputs(
    file_path,
    backups
):
    """恢复单份研报处理前的结果文件。"""

    original_paths = {

        path.resolve()

        for path, _ in backups

    }

    for directory in PROCESSING_DIRECTORIES:

        path = build_output_path(
            file_path,
            directory
        ).resolve()

        if (
            path not in original_paths
            and path.is_file()
        ):

            path.unlink()

    for path, backup_path in backups:

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            backup_path,
            path
        )


def remove_old_outputs(
    file_path,
    current_path=None
):
    """移除其他质量目录中的历史结果。"""

    if current_path is not None:

        current_path = (
            Path(current_path).resolve()
        )

    for directory in OUTPUT_DIRECTORIES:

        path = build_output_path(
            file_path,
            directory
        ).resolve()

        if path == current_path:
            continue

        if path.is_file():
            path.unlink()


def preserve_original_date(
    cleaned,
    existing
):
    """保留历史研报识别出的原文日期。"""

    original_date = existing.get(
        "original_report_date"
    )

    original_source = existing.get(
        "original_report_date_source"
    )

    if not original_date:

        source = existing.get(
            "report_date_source"
        )

        if source in {

            "report_text",
            "report_title",
            "report_header",
            "original_metadata"

        }:

            original_date = existing.get(
                "report_date"
            )

            original_source = source

    if original_date:

        cleaned["original_report_date"] = (
            original_date
        )

        cleaned["original_report_date_source"] = (
            original_source
        )


def count_page_characters(page):
    """统计页面正文的非空白字符数量。"""

    text = str(
        page.get("text")
        or ""
    )

    return sum(
        not character.isspace()
        for character in text
    )


def has_existing_ocr(parsed):
    """Check whether saved OCR results are available."""

    if not isinstance(parsed, dict):
        return False

    if parsed.get("ocr_page_count", 0):
        return True

    for page in parsed.get("pages", []) or []:

        if not isinstance(page, dict):
            continue

        if page.get("ocr_status") == "recognized":
            return True

        if str(page.get("ocr_text") or "").strip():
            return True

    return False


def needs_pdf_ocr(parsed):
    """Check whether a PDF still requires OCR."""

    if not isinstance(parsed, dict):
        return True

    if has_existing_ocr(parsed):
        return False

    pages = [
        page
        for page in parsed.get("pages", []) or []
        if isinstance(page, dict)
        and not page.get("excluded")
    ]

    if not pages:
        return False

    if any(page.get("tables") for page in pages):
        return False

    total_length = sum(
        count_page_characters(page)
        for page in pages
    )

    if total_length >= 300:
        return False

    return any(
        count_page_characters(page) < 30
        for page in pages
    )


def verify_source_hash(
    file_path,
    record
):
    """校验原始文件及历史解析结果的对应关系。"""

    current_hash = calculate_file_hash(
        file_path
    )

    previous_hash = record.get(
        "file_hash"
    )

    unchanged = bool(

        previous_hash

        and previous_hash == current_hash

    )

    return (
        current_hash,
        unchanged
    )


def choose_processing_stage(
    file_path,
    record,
    parsed,
    cleaned,
    unchanged,
    suspect_paths,
    args
):
    """Select the incremental processing stage."""

    suffix = file_path.suffix.lower()

    status = record.get("status")

    is_pdf = suffix == ".pdf"

    is_html = suffix in (
        ".html",
        ".htm"
    )

    if not unchanged:
        return (
            "parse",
            "source_changed_or_unverified"
        )

    if not isinstance(parsed, dict):
        return (
            "parse",
            "missing_parsed_result"
        )

    if has_existing_ocr(parsed):
        return (
            "clean",
            "reuse_existing_ocr"
        )

    if status == "PARSE_FAILED":
        return (
            "parse",
            "previous_parse_failed"
        )

    if (
        is_pdf
        and args.ocr_only
        and status in {
            "EMPTY_CONTENT",
            "QUALITY_FAILED",
            "PARTIAL"
        }
        and needs_pdf_ocr(parsed)
    ):
        return (
            "parse",
            "pdf_ocr_required"
        )

    if is_html:

        old_issues = set(
            parsed.get("parse_issues") or []
        )

        if (
            normalize_path(file_path)
            in suspect_paths
            and "html_article_region" not in parsed
        ):
            return (
                "parse",
                "suspected_html_content"
            )

        if status in {
            "EMPTY_CONTENT",
            "QUALITY_FAILED"
        }:

            if (
                "html_article_region" not in parsed
                or (
                    args.retry_ocr
                    and "ocr_failed" in old_issues
                )
            ):
                return (
                    "parse",
                    "html_body_recovery"
                )

    return (
        "clean",
        "reuse_parsed_result"
    )


def collect_tasks(
    index,
    raw_files,
    target_statuses
):
    """从断点索引中筛选增量处理任务。"""

    tasks = []

    for key, record in index.items():

        if not isinstance(record, dict):
            continue

        status = record.get(
            "status"
        )

        if status not in target_statuses:
            continue

        source_path = (

            record.get("source_path")

            or key

        )

        file_path = raw_files.get(
            normalize_path(source_path)
        )

        if file_path is None:
            continue

        tasks.append(
            (
                key,
                file_path,
                record
            )
        )

    tasks.sort(

        key=lambda item: (

            STATUS_PRIORITY.get(
                item[2].get("status"),
                99
            ),

            item[1].as_posix().casefold()

        )

    )

    return tasks


def prepare_task(
    file_path,
    record,
    suspect_paths,
    args
):
    """读取中间结果并确定增量处理路径。"""

    parsed = get_existing_json(

        record,

        "parsed_output",

        build_output_path(
            file_path,
            PARSED_DIR
        )

    )

    cleaned = get_existing_json(

        record,

        "cleaned_output",

        build_output_path(
            file_path,
            CLEANED_DIR
        )

    )

    file_hash, unchanged = verify_source_hash(
        file_path,
        record
    )

    stage, reason = choose_processing_stage(

        file_path,

        record,

        parsed,

        cleaned,

        unchanged,

        suspect_paths,

        args

    )

    return {

        "parsed": parsed,

        "cleaned": cleaned,

        "file_hash": file_hash,

        "unchanged": unchanged,

        "stage": stage,

        "reason": reason,

        "enable_ocr": bool(
            args.apply
            and (
                (
                    args.ocr_only
                    and reason == "pdf_ocr_required"
                )
                or (
                    args.retry_ocr
                    and file_path.suffix.lower()
                    in {".html", ".htm"}
                )
            )
        )

    }


def process_task(
    file_path,
    record,
    task
):
    """执行指定阶段的研报处理任务。"""

    parsed = task["parsed"]

    cleaned = task["cleaned"]

    stage = task["stage"]

    file_hash = task["file_hash"]

    existing = get_existing_normalized(
        file_path
    )

    # 重新解析需要恢复正文的原始文件
    if stage == "parse":

        parsed = parse_report(
            file_path,
            enable_ocr=task.get(
                "enable_ocr",
                False
            )
        )

        cleaned = clean_report(
            parsed
        )

    # 复用已有解析结果重新清洗
    elif stage == "clean":

        cleaned = clean_report(
            parsed
        )

    # 仅重新执行标准化
    elif stage == "normalize":

        if not isinstance(
            cleaned,
            dict
        ):

            raise ValueError(
                "缺少可用的清洗结果"
            )

        cleaned = dict(cleaned)

    else:

        raise ValueError(
            f"未知处理阶段：{stage}"
        )

    # 原始文件未变化时保留历史原文日期
    if task["unchanged"]:

        preserve_original_date(
            cleaned,
            existing
        )

    # 执行研报标准化
    normalized = normalize_report(

        cleaned,

        file_path,

        parsed,

        file_hash=file_hash

    )

    # 执行统一质量检查
    status, issues = assess_quality(
        cleaned,
        normalized
    )

    metrics = build_quality_metrics(
        cleaned,
        normalized
    )

    normalized["processing_status"] = (
        status
    )

    normalized["quality_issues"] = (
        issues
    )

    normalized["quality_metrics"] = (
        metrics
    )

    output_dir = QUALITY_OUTPUT_DIRS.get(
        status
    )

    if output_dir is None:

        raise ValueError(
            f"未知质量状态：{status}"
        )

    parsed_path = build_output_path(
        file_path,
        PARSED_DIR
    )

    cleaned_path = build_output_path(
        file_path,
        CLEANED_DIR
    )

    normalized_path = build_output_path(
        file_path,
        output_dir
    )

    result_record = dict(record)

    result_record.update({

        "filename": file_path.name,

        "source_path": (
            file_path.as_posix()
        ),

        "status": status,

        "stage": (

            "done"

            if status == "SUCCESS"

            else "quality_check"

        ),

        "file_hash": file_hash,

        "content_hash": normalized.get(
            "content_hash"
        ),

        "content_dedup_key": normalized.get(
            "content_dedup_key"
        ),

        "issues": issues,

        "parsed_output": (
            parsed_path.as_posix()
        ),

        "cleaned_output": (
            cleaned_path.as_posix()
        ),

        "normalized_output": (
            normalized_path.as_posix()
        ),

        "duplicate_of": None,

        "error_type": None,

        "error_message": None,

        "processed_at": current_time(),

        "incremental_stage": stage,

        "incremental_reason": task["reason"]

    })

    return {

        "record": result_record,

        "parsed": parsed,

        "cleaned": cleaned,

        "normalized": normalized,

        "parsed_path": parsed_path,

        "cleaned_path": cleaned_path,

        "normalized_path": normalized_path,

        "stage": stage

    }


def apply_result(
    file_path,
    result,
    backup_dir
):
    """保存增量处理结果并同步质量分类目录。"""

    backups = backup_report_outputs(
        file_path,
        backup_dir
    )

    try:

        stage = result["stage"]

        # 保存重新生成的解析结果
        if stage == "parse":

            save_json(

                result["parsed"],

                result["parsed_path"]

            )

        # 保存重新生成的清洗结果
        if stage in (
            "parse",
            "clean"
        ):

            save_json(

                result["cleaned"],

                result["cleaned_path"]

            )

        # 保存标准化及质量检查结果
        save_json(

            result["normalized"],

            result["normalized_path"]

        )

        remove_old_outputs(

            file_path,

            result["normalized_path"]

        )

    except BaseException:

        restore_report_outputs(

            file_path,

            backups

        )

        raise


def collect_content_groups(
    index,
    raw_files
):
    """收集同机构、同日期及同内容的有效研报。"""

    groups = {}

    for key, record in index.items():

        if not isinstance(record, dict):
            continue

        if record.get("status") != "SUCCESS":
            continue

        source_path = (

            record.get("source_path")

            or key

        )

        file_path = raw_files.get(
            normalize_path(source_path)
        )

        if file_path is None:
            continue

        dedup_key = record.get(
            "content_dedup_key"
        )

        if not dedup_key:
            continue

        groups.setdefault(
            dedup_key,
            []
        ).append(
            (
                key,
                file_path,
                record
            )
        )

    return groups


def deduplicate_content(
    index,
    raw_files,
    apply_changes=False,
    backup_dir=None
):
    """识别有效研报中的内容重复文件。"""

    groups = collect_content_groups(
        index,
        raw_files
    )

    duplicate_count = 0

    for group in groups.values():

        if len(group) < 2:
            continue

        group.sort(

            key=lambda item: (
                item[1].as_posix().casefold()
            )

        )

        keeper_key, keeper_path, keeper = (
            group[0]
        )

        keeper_output = build_output_path(
            keeper_path,
            NORMALIZED_DIR
        )

        if (
            apply_changes
            and not keeper_output.is_file()
        ):
            continue

        for key, file_path, record in group[1:]:

            if key == keeper_key:
                continue

            duplicate_count += 1

            print(

                f"内容重复：{file_path.name}"

                f" -> {keeper_path.name}"

            )

            new_record = dict(record)

            new_record.update({

                "status": "DUPLICATE",

                "stage": "content_deduplicate",

                "duplicate_of": (
                    keeper_path.as_posix()
                ),

                "duplicate_type": "content",

                "issues": [
                    "duplicate_report_content"
                ],

                "normalized_output": None,

                "processed_at": (
                    current_time()
                )

            })

            if apply_changes:

                backups = backup_report_outputs(
                    file_path,
                    backup_dir
                )

                try:

                    remove_old_outputs(
                        file_path
                    )

                    index[key] = new_record

                except BaseException:

                    restore_report_outputs(

                        file_path,

                        backups

                    )

                    raise

            else:

                index[key] = new_record

    return duplicate_count


def synchronize_duplicate_records(index):
    """同步重复文件及其对应原文件的状态。"""

    source_records = {}

    for key, record in index.items():

        if not isinstance(record, dict):
            continue

        source_path = (

            record.get("source_path")

            or key

        )

        source_records[
            normalize_path(source_path)
        ] = record

    counts = Counter()

    for record in index.values():

        if not isinstance(record, dict):
            continue

        if record.get("status") != "DUPLICATE":
            continue

        duplicate_of = record.get(
            "duplicate_of"
        )

        visited = set()

        original = None

        while duplicate_of:

            source_key = normalize_path(
                duplicate_of
            )

            if source_key in visited:

                original = None

                break

            visited.add(
                source_key
            )

            original = source_records.get(
                source_key
            )

            if not original:
                break

            if original.get("status") != "DUPLICATE":
                break

            duplicate_of = original.get(
                "duplicate_of"
            )

        if not original:

            record["duplicate_source_status"] = (
                "MISSING"
            )

            counts["MISSING"] += 1

            continue

        original_status = original.get(
            "status",
            "UNKNOWN"
        )

        record["duplicate_source_status"] = (
            original_status
        )

        if original_status != "DUPLICATE":

            record["duplicate_of"] = (
                original.get("source_path")
                or record.get("duplicate_of")
            )

        counts[
            original_status
        ] += 1

    return counts


def count_formal_statuses(
    index,
    raw_files
):
    """统计正式原始研报对应的处理状态。"""

    counts = Counter()

    for key, record in index.items():

        if not isinstance(record, dict):
            continue

        source_path = (

            record.get("source_path")

            or key

        )

        if normalize_path(
            source_path
        ) not in raw_files:

            continue

        counts[
            record.get(
                "status",
                "UNKNOWN"
            )
        ] += 1

    return counts


def print_summary(summary):
    """输出增量处理统计信息。"""

    print("\n" + "=" * 60)

    print("研报增量处理完成")

    print("=" * 60)

    for name, key in (

        ("运行模式", "mode"),

        ("任务数量", "total_tasks"),

        ("实际处理", "processed_count"),

        ("处理异常", "error_count"),

        ("跳过数量", "skipped_count"),

        ("新增内容重复", "content_duplicate_count"),

        ("阶段统计", "stage_counts"),

        ("阶段原因统计", "reason_counts"),

        ("状态变化", "status_transitions"),

        ("质量问题统计", "quality_issue_counts"),

        ("处理前状态", "before_counts"),

        ("处理后状态", "after_counts"),

        ("重复文件来源状态", "duplicate_source_counts")

    ):

        print(
            name + "：",
            summary.get(key)
        )

    if summary.get("backup_directory"):

        print(

            "备份目录：",

            summary["backup_directory"]

        )

    if summary.get("interrupted"):

        print("任务已被中断。")

    if summary["mode"] == "preview":

        print("预览模式未修改原有数据。")

    print("=" * 60)


def main():
    """执行已有研报的增量处理任务。"""

    parser = argparse.ArgumentParser(

        description=(
            "复用已有研报处理结果，"
            "按需重新解析、清洗及标准化"
        )

    )

    parser.add_argument(

        "--apply",

        action="store_true",

        help="正式保存增量处理结果"

    )

    parser.add_argument(

        "--limit",

        type=int,

        default=0,

        help="限制本轮处理文件数量"

    )

    parser.add_argument(

        "--status",

        nargs="+",

        choices=sorted(
            TARGET_STATUSES
        ),

        default=None,

        help="指定历史处理状态"

    )

    parser.add_argument(

        "--ocr-only",

        action="store_true",

        help="仅处理需要 OCR 的 PDF 文件"

    )

    parser.add_argument(

        "--retry-ocr",

        action="store_true",

        help="重试符合条件的 HTML 正文恢复"

    )

    parser.add_argument(

        "--skip-dedup",

        action="store_true",

        help="跳过内容级重复检查"

    )

    parser.add_argument(

        "--checkpoint",

        type=int,

        default=50,

        help="断点索引保存间隔"

    )

    args = parser.parse_args()

    if args.limit < 0:

        parser.error(
            "任务数量不能小于 0"
        )

    if args.checkpoint <= 0:

        parser.error(
            "索引保存间隔必须大于 0"
        )

    index = load_json(
        INDEX_PATH
    )

    if not isinstance(index, dict):

        raise ValueError(
            "断点索引不存在或格式异常"
        )

    raw_files = collect_raw_files()

    suspect_paths = load_suspect_paths()

    target_statuses = (

        set(args.status)

        if args.status

        else TARGET_STATUSES

    )

    tasks = collect_tasks(

        index,

        raw_files,

        target_statuses

    )

    if args.ocr_only:

        tasks = [

            task

            for task in tasks

            if (

                task[1].suffix.lower() == ".pdf"

                and task[2].get("status") in {

                    "EMPTY_CONTENT",

                    "QUALITY_FAILED",

                    "PARTIAL",

                    "PARSE_FAILED"

                }

            )

        ]

    before_counts = count_formal_statuses(
        index,
        raw_files
    )

    total_tasks = len(tasks)

    stage_counts = Counter()
    reason_counts = Counter()
    transitions = Counter()
    issue_counts = Counter()

    processed_count = 0
    error_count = 0
    skipped_count = 0
    pending_changes = 0

    content_duplicate_count = 0

    interrupted = False

    backup_dir = None

    if args.apply:

        if args.ocr_only or args.retry_ocr:

            executable, languages = check_ocr()

            print("OCR engine:", executable)

            print("OCR languages:", languages)

        else:

            print("OCR disabled; reuse saved results.")

        backup_dir = create_backup_directory()

        backup_file(
            INDEX_PATH,
            backup_dir
        )

        backup_file(
            SUMMARY_PATH,
            backup_dir
        )

    print(

        "运行模式：",

        "正式执行"

        if args.apply

        else "预览"

    )

    print(
        "正式原始文件数量：",
        len(raw_files)
    )

    print(
        "疑似异常 HTML 数量：",
        len(suspect_paths)
    )

    print(
        "候选任务数量：",
        total_tasks
    )

    try:

        for position, item in enumerate(
            tasks,
            start=1
        ):

            if (
                args.limit > 0
                and processed_count + error_count
                >= args.limit
            ):

                break

            key, file_path, record = item

            old_status = record.get(
                "status",
                "UNKNOWN"
            )

            try:

                task = prepare_task(

                    file_path,

                    record,

                    suspect_paths,

                    args

                )

                stage = task["stage"]

                reason = task["reason"]

                if args.ocr_only:

                    if (
                        stage != "parse"
                        or reason != "pdf_ocr_required"
                    ):

                        skipped_count += 1

                        continue

                stage_counts[
                    stage
                ] += 1

                reason_counts[
                    reason
                ] += 1

                # 预览模式不执行原始文件解析及 OCR
                if not args.apply and stage == "parse":

                    processed_count += 1

                    print(

                        f"[{position}/{total_tasks}] "

                        f"{file_path.name} | "

                        f"待重新解析 | {reason}"

                    )

                    continue

                result = process_task(

                    file_path,

                    record,

                    task

                )

                result_record = result[
                    "record"
                ]

                new_status = result_record[
                    "status"
                ]

                if args.apply:

                    apply_result(

                        file_path,

                        result,

                        backup_dir

                    )

                    pending_changes += 1

                index[key] = result_record

                transitions[

                    f"{old_status} -> {new_status}"

                ] += 1

                for issue in result_record.get(
                    "issues",
                    []
                ):

                    issue_counts[
                        issue
                    ] += 1

                processed_count += 1

                if (

                    old_status != new_status

                    or stage == "parse"

                    or position % 100 == 0

                ):

                    print(

                        f"[{position}/{total_tasks}] "

                        f"{file_path.name} | "

                        f"{stage} | "

                        f"{old_status} -> {new_status}"

                    )

            except Exception as error:

                error_count += 1

                error_record = {

                    "filename": file_path.name,

                    "source_path": (
                        file_path.as_posix()
                    ),

                    "previous_status": (
                        old_status
                    ),

                    "error_type": (
                        type(error).__name__
                    ),

                    "error_message": str(error),

                    "processed_at": (
                        current_time()
                    )

                }

                print(

                    f"[{position}/{total_tasks}] "

                    f"处理失败：{file_path.name} | "

                    f"{error}"

                )

                if args.apply:

                    append_jsonl(

                        error_record,

                        ERROR_PATH

                    )

            # 定期保存断点处理索引
            if (

                args.apply

                and pending_changes
                >= args.checkpoint

            ):

                save_json(
                    index,
                    INDEX_PATH
                )

                pending_changes = 0

        # 完整处理后执行全局内容级去重
        if (

            args.apply

            and not args.skip_dedup

            and not args.ocr_only

            and args.limit == 0

            and args.status is None

            and error_count == 0

        ):

            content_duplicate_count = (
                deduplicate_content(

                    index,

                    raw_files,

                    apply_changes=args.apply,

                    backup_dir=backup_dir

                )
            )

        duplicate_source_counts = (
            synchronize_duplicate_records(
                index
            )
        )

    except KeyboardInterrupt:

        interrupted = True

        print(
            "\n任务已中断。"
        )

        duplicate_source_counts = Counter()

    finally:

        if args.apply:

            save_json(
                index,
                INDEX_PATH
            )

    after_counts = count_formal_statuses(

        index,

        raw_files

    )

    summary = {

        "mode": (

            "apply"

            if args.apply

            else "preview"

        ),

        "processed_at": current_time(),

        "total_tasks": total_tasks,

        "processed_count": processed_count,

        "error_count": error_count,

        "skipped_count": skipped_count,

        "interrupted": interrupted,

        "stage_counts": dict(
            stage_counts
        ),

        "reason_counts": dict(
            reason_counts
        ),

        "status_transitions": dict(
            transitions
        ),

        "quality_issue_counts": dict(
            issue_counts
        ),

        "content_duplicate_count": (
            content_duplicate_count
        ),

        "duplicate_source_counts": dict(
            duplicate_source_counts
        ),

        "before_counts": dict(
            before_counts
        ),

        "after_counts": dict(
            after_counts
        ),

        "backup_directory": (

            backup_dir.as_posix()

            if backup_dir

            else None

        )

    }

    if args.apply:

        save_json(
            summary,
            SUMMARY_PATH
        )

    print_summary(summary)


if __name__ == "__main__":

    main()
