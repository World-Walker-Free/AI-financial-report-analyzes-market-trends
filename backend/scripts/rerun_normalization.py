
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


from backend.app.services.normalizer import (
    calculate_file_hash,
    normalize_report
)

from backend.app.services.quality import (
    assess_quality,
    build_quality_metrics
)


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
    LOG_DIR / "normalization_summary.json"
)

ERROR_PATH = (
    LOG_DIR / "normalization_errors.jsonl"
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
    "QUALITY_FAILED"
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


STATUS_PRIORITY = {
    "PARTIAL": 0,
    "SUCCESS": 1,
    "EMPTY_CONTENT": 2,
    "QUALITY_FAILED": 3
}


def current_time():
    """获取当前时间字符串。"""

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
    """读取 JSON 文件。"""

    path = Path(file_path)

    with path.open(
        "r",
        encoding="utf-8-sig"
    ) as file:

        return json.load(file)


def save_json(data, file_path):
    """通过临时文件安全保存 JSON 数据。"""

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
    """向 JSONL 文件追加处理记录。"""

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
    """根据原始文件名称构造 JSON 文件名。"""

    path = Path(file_path)

    suffix = path.suffix.lower().lstrip(".")

    return f"{path.stem}__{suffix}.json"


def build_output_path(
    file_path,
    raw_dir,
    output_dir
):
    """根据原始文件目录构造处理结果路径。"""

    file_path = Path(file_path).resolve()

    raw_dir = Path(raw_dir).resolve()

    relative_parent = (
        file_path.parent.relative_to(raw_dir)
    )

    return (
        Path(output_dir)
        / relative_parent
        / build_output_name(file_path)
    )


def collect_raw_files():
    """获取正式研报目录中的原始文件。"""

    files = {}

    for folder in ("data1", "data2"):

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


def get_input_path(
    record,
    field,
    default_path
):
    """查找历史处理结果对应的 JSON 文件。"""

    candidates = [
        default_path
    ]

    recorded_path = record.get(field)

    if recorded_path:

        path = Path(recorded_path)

        if not path.is_absolute():
            path = PROJECT_ROOT / path

        candidates.append(path)

    for candidate in candidates:

        path = Path(candidate).resolve()

        if not path.is_relative_to(
            DATA_DIR.resolve()
        ):
            continue

        if path.is_file():
            return path

    raise FileNotFoundError(
        f"未找到结果文件：{default_path}"
    )


def get_existing_output(file_path):
    """获取已经生成的标准化结果。"""

    for directory in OUTPUT_DIRECTORIES:

        output_path = build_output_path(
            file_path,
            RAW_DIR,
            directory
        )

        if output_path.is_file():

            result = load_json(
                output_path
            )

            if isinstance(result, dict):
                return result

    return {}


def create_backup_directory():
    """创建用于保存处理结果的备份目录。"""

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_dir = (
        LOG_DIR
        / "backups"
        / f"normalization_{timestamp}"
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
    """按照项目相对路径备份已有文件。"""

    path = Path(file_path).resolve()

    if not path.is_file():
        return None

    relative_path = path.relative_to(
        PROJECT_ROOT
    )

    backup_path = (
        backup_dir
        / relative_path
    )

    backup_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if not backup_path.exists():

        shutil.copy2(
            path,
            backup_path
        )

    return backup_path


def backup_existing_outputs(
    file_path,
    backup_dir
):
    """备份研报在各质量目录中的已有结果。"""

    backups = []

    for directory in OUTPUT_DIRECTORIES:

        output_path = build_output_path(
            file_path,
            RAW_DIR,
            directory
        )

        backup_path = backup_file(
            output_path,
            backup_dir
        )

        if backup_path:

            backups.append(
                (
                    output_path,
                    backup_path
                )
            )

    return backups


def remove_old_outputs(
    file_path,
    current_path
):
    """清理其他质量分类目录中的旧结果。"""

    current_path = Path(
        current_path
    ).resolve()

    for directory in OUTPUT_DIRECTORIES:

        old_path = build_output_path(
            file_path,
            RAW_DIR,
            directory
        ).resolve()

        if old_path == current_path:
            continue

        if old_path.is_file():
            old_path.unlink()


def restore_outputs(
    file_path,
    backups
):
    """恢复处理失败前的标准化结果。"""

    original_paths = {

        Path(output_path).resolve()

        for output_path, _ in backups

    }

    for directory in OUTPUT_DIRECTORIES:

        output_path = build_output_path(
            file_path,
            RAW_DIR,
            directory
        ).resolve()

        if (
            output_path not in original_paths
            and output_path.is_file()
        ):

            output_path.unlink()

    for output_path, backup_path in backups:

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            backup_path,
            output_path
        )


def preserve_original_date(
    cleaned,
    existing
):
    """保留历史标准化结果中的原文日期信息。"""

    original_date = existing.get(
        "original_report_date"
    )

    original_source = existing.get(
        "original_report_date_source"
    )

    if not original_date:

        previous_source = existing.get(
            "report_date_source"
        )

        if previous_source in {
            "report_text",
            "report_title",
            "report_header",
            "original_metadata"
        }:

            original_date = existing.get(
                "report_date"
            )

            original_source = (
                previous_source
            )

    if original_date:

        cleaned["original_report_date"] = (
            original_date
        )

        cleaned["original_report_date_source"] = (
            original_source
        )


def verify_source_hash(
    file_path,
    record
):
    """检查原始文件是否与历史解析结果对应。"""

    current_hash = calculate_file_hash(
        file_path
    )

    previous_hash = record.get(
        "file_hash"
    )

    if not previous_hash:

        raise ValueError(
            "历史记录缺少原始文件哈希"
        )

    if current_hash != previous_hash:

        raise ValueError(
            "原始文件发生变化，需要重新解析"
        )

    return current_hash


def process_record(
    file_path,
    record
):
    """复用解析和清洗结果执行标准化及质量检查。"""

    parsed_path = get_input_path(

        record,

        "parsed_output",

        build_output_path(
            file_path,
            RAW_DIR,
            PARSED_DIR
        )

    )

    cleaned_path = get_input_path(

        record,

        "cleaned_output",

        build_output_path(
            file_path,
            RAW_DIR,
            CLEANED_DIR
        )

    )

    parsed = load_json(
        parsed_path
    )

    cleaned = load_json(
        cleaned_path
    )

    if not isinstance(parsed, dict):

        raise ValueError(
            "解析结果格式异常"
        )

    if not isinstance(cleaned, dict):

        raise ValueError(
            "清洗结果格式异常"
        )

    file_hash = verify_source_hash(
        file_path,
        record
    )

    existing = get_existing_output(
        file_path
    )

    preserve_original_date(
        cleaned,
        existing
    )

    normalized = normalize_report(

        cleaned,

        file_path,

        parsed,

        file_hash=file_hash

    )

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

    output_path = build_output_path(
        file_path,
        RAW_DIR,
        output_dir
    )

    result_record = dict(record)

    result_record.update({

        "filename": file_path.name,

        "source_path": file_path.as_posix(),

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
            output_path.as_posix()
        ),

        "duplicate_of": None,

        "error_type": None,

        "error_message": None,

        "normalized_at": current_time()

    })

    return (
        normalized,
        result_record,
        output_path
    )


def apply_result(
    file_path,
    normalized,
    output_path,
    backup_dir
):
    """保存标准化结果并清理旧质量分类文件。"""

    backups = backup_existing_outputs(
        file_path,
        backup_dir
    )

    try:

        save_json(
            normalized,
            output_path
        )

        remove_old_outputs(
            file_path,
            output_path
        )

    except Exception:

        restore_outputs(
            file_path,
            backups
        )

        raise


def collect_tasks(
    index,
    raw_files,
    target_statuses
):
    """根据断点索引获取需要处理的研报。"""

    tasks = []

    for key, record in index.items():

        if not isinstance(
            record,
            dict
        ):
            continue

        status = record.get(
            "status",
            "UNKNOWN"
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


def count_formal_statuses(
    index,
    raw_files
):
    """统计正式研报的处理状态。"""

    counts = Counter()

    for key, record in index.items():

        if not isinstance(
            record,
            dict
        ):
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


def build_summary(
    args,
    total_tasks,
    processed_count,
    before_counts,
    after_counts,
    transitions,
    issue_counts,
    missing_counts,
    date_sources,
    date_conflict_count,
    upgraded_count,
    downgraded_count,
    error_count,
    backup_dir
):
    """生成本轮标准化处理统计报告。"""

    return {

        "mode": (
            "apply"
            if args.apply
            else "preview"
        ),

        "processed_at": current_time(),

        "total_tasks": total_tasks,

        "processed_count": processed_count,

        "before_counts": dict(
            before_counts
        ),

        "after_counts": dict(
            after_counts
        ),

        "status_transitions": dict(
            transitions
        ),

        "quality_issue_counts": dict(
            issue_counts
        ),

        "missing_field_counts": dict(
            missing_counts
        ),

        "date_source_counts": dict(
            date_sources
        ),

        "date_conflict_count": (
            date_conflict_count
        ),

        "upgraded_count": upgraded_count,

        "downgraded_count": (
            downgraded_count
        ),

        "error_count": error_count,

        "backup_directory": (

            backup_dir.as_posix()

            if backup_dir

            else None

        )

    }


def print_summary(summary):
    """输出重新标准化处理统计信息。"""

    print("\n" + "=" * 60)

    print("重新标准化处理完成")

    print("=" * 60)

    print(
        "运行模式：",
        summary["mode"]
    )

    print(
        "任务数量：",
        summary["total_tasks"]
    )

    print(
        "实际完成：",
        summary["processed_count"]
    )

    print(
        "处理异常：",
        summary["error_count"]
    )

    print(
        "状态升级：",
        summary["upgraded_count"]
    )

    print(
        "状态降级：",
        summary["downgraded_count"]
    )

    print(
        "原文日期与目录日期冲突：",
        summary["date_conflict_count"]
    )

    print(
        "处理前状态分布：",
        summary["before_counts"]
    )

    print(
        "处理后状态分布：",
        summary["after_counts"]
    )

    print(
        "状态变化：",
        summary["status_transitions"]
    )

    print(
        "质量问题统计：",
        summary["quality_issue_counts"]
    )

    print(
        "缺失字段统计：",
        summary["missing_field_counts"]
    )

    print(
        "日期来源统计：",
        summary["date_source_counts"]
    )

    if summary["backup_directory"]:

        print(
            "备份目录：",
            summary["backup_directory"]
        )

    if summary["mode"] == "preview":

        print(
            "预览模式未修改原有数据。"
        )

    print("=" * 60)


def main():
    """执行已有研报的批量重新标准化任务。"""

    parser = argparse.ArgumentParser(

        description=(
            "复用已有解析和清洗结果，"
            "重新执行研报标准化及质量检查"
        )

    )

    parser.add_argument(

        "--apply",

        action="store_true",

        help="保存处理结果并更新断点索引"

    )

    parser.add_argument(

        "--limit",

        type=int,

        default=0,

        help="限制本次处理文件数量"

    )

    parser.add_argument(

        "--status",

        nargs="+",

        choices=sorted(
            TARGET_STATUSES
        ),

        default=None,

        help="指定需要处理的历史状态"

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
            "处理数量不能小于 0"
        )

    if args.checkpoint <= 0:

        parser.error(
            "断点保存间隔必须大于 0"
        )

    if not INDEX_PATH.is_file():

        raise FileNotFoundError(
            f"未找到断点索引：{INDEX_PATH}"
        )

    index = load_json(
        INDEX_PATH
    )

    if not isinstance(index, dict):

        raise ValueError(
            "断点索引格式异常"
        )

    raw_files = collect_raw_files()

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

    if args.limit > 0:

        tasks = tasks[
            :args.limit
        ]

    before_counts = count_formal_statuses(
        index,
        raw_files
    )

    after_counts = Counter(
        before_counts
    )

    transitions = Counter()
    issue_counts = Counter()
    missing_counts = Counter()
    date_sources = Counter()

    date_conflict_count = 0
    upgraded_count = 0
    downgraded_count = 0
    processed_count = 0
    error_count = 0

    pending_changes = 0

    backup_dir = None

    if args.apply and tasks:

        LOG_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        backup_dir = create_backup_directory()

        backup_file(
            INDEX_PATH,
            backup_dir
        )

        backup_file(
            SUMMARY_PATH,
            backup_dir
        )

    total_tasks = len(tasks)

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
        "本轮任务数量：",
        total_tasks
    )

    try:

        for position, task in enumerate(
            tasks,
            start=1
        ):

            key, file_path, record = task

            old_status = record.get(
                "status",
                "UNKNOWN"
            )

            try:

                (
                    normalized,
                    result_record,
                    output_path

                ) = process_record(
                    file_path,
                    record
                )

                new_status = (
                    result_record["status"]
                )

                if args.apply:

                    apply_result(

                        file_path,

                        normalized,

                        output_path,

                        backup_dir

                    )

                    index[key] = (
                        result_record
                    )

                    pending_changes += 1

                # 统计处理前后的状态变化
                after_counts[
                    old_status
                ] -= 1

                after_counts[
                    new_status
                ] += 1

                transitions[
                    f"{old_status} -> {new_status}"
                ] += 1

                if (
                    old_status != "SUCCESS"
                    and new_status == "SUCCESS"
                ):

                    upgraded_count += 1

                if (
                    old_status == "SUCCESS"
                    and new_status != "SUCCESS"
                ):

                    downgraded_count += 1

                # 统计质量问题
                for issue in result_record.get(
                    "issues",
                    []
                ):

                    issue_counts[
                        issue
                    ] += 1

                # 统计缺失元数据
                for field in normalized.get(
                    "missing_fields",
                    []
                ):

                    missing_counts[
                        field
                    ] += 1

                # 统计日期来源和日期冲突
                date_source = normalized.get(
                    "report_date_source"
                ) or "unknown"

                date_sources[
                    date_source
                ] += 1

                if normalized.get(
                    "date_conflict"
                ):

                    date_conflict_count += 1

                processed_count += 1

                if (
                    old_status != new_status
                    or position % 100 == 0
                    or position == total_tasks
                ):

                    print(

                        f"[{position}/{total_tasks}] "

                        f"{file_path.name} | "

                        f"{old_status} -> {new_status}"

                    )

            except Exception as error:

                error_count += 1

                error_record = {

                    "filename": file_path.name,

                    "source_path": (
                        file_path.as_posix()
                    ),

                    "status": old_status,

                    "error_type": (
                        type(error).__name__
                    ),

                    "error_message": str(error),

                    "processed_at": current_time()

                }

                print(

                    f"[{position}/{total_tasks}] "

                    f"处理异常：{file_path.name} | "

                    f"{error}"

                )

                if args.apply:

                    append_jsonl(
                        error_record,
                        ERROR_PATH
                    )

            # 定期保存断点索引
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

    except KeyboardInterrupt:

        print(
            "\n任务已中断，保存已完成的处理记录。"
        )

    finally:

        if (
            args.apply
            and pending_changes > 0
        ):

            save_json(
                index,
                INDEX_PATH
            )

    after_counts = Counter({

        status: count

        for status, count in after_counts.items()

        if count > 0

    })

    summary = build_summary(

        args,

        total_tasks,

        processed_count,

        before_counts,

        after_counts,

        transitions,

        issue_counts,

        missing_counts,

        date_sources,

        date_conflict_count,

        upgraded_count,

        downgraded_count,

        error_count,

        backup_dir

    )

    if args.apply:

        save_json(
            summary,
            SUMMARY_PATH
        )

    print_summary(summary)


if __name__ == "__main__":

    main()
