
import argparse
import json
import logging
import shutil
import sys

from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from backend.app.services.parser import (
    parse_report
)

from backend.app.services.cleaner import (
    clean_report
)

from backend.app.services.normalizer import (
    calculate_file_hash,
    calculate_content_hash,
    calculate_content_dedup_key,
    normalize_report
)

from backend.app.services.quality import (
    assess_quality,
    evaluate_report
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
FAILED_LOG_PATH = LOG_DIR / "failed_reports.jsonl"
SUMMARY_PATH = LOG_DIR / "processing_summary.json"
PIPELINE_LOG_PATH = LOG_DIR / "pipeline.log"


SUPPORTED_SUFFIXES = {
    ".pdf",
    ".html",
    ".htm"
}


FINAL_STATUSES = {
    "SUCCESS",
    "PARTIAL",
    "DUPLICATE",
    "EMPTY_CONTENT",
    "QUALITY_FAILED",
    "PARSE_FAILED",
    "UNSUPPORTED",
    "INTEGRITY_FAILED"
}


HASH_INDEX_STATUSES = {
    "SUCCESS",
    "PARTIAL",
    "EMPTY_CONTENT",
    "QUALITY_FAILED"
}


QUALITY_OUTPUT_DIRS = {
    "SUCCESS": "normalized",
    "PARTIAL": "review",
    "EMPTY_CONTENT": "rejected",
    "QUALITY_FAILED": "rejected"
}


STATUS_PRIORITY = {
    "SUCCESS": 0,
    "PARTIAL": 1,
    "QUALITY_FAILED": 2,
    "EMPTY_CONTENT": 3
}


def current_time():
    """获取当前处理时间。"""

    return datetime.now().isoformat(
        timespec="seconds"
    )


def normalize_path(path):
    """统一文件路径格式。"""

    return Path(path).resolve().as_posix().casefold()


def build_output_name(file_path: Path) -> str:
    """构造研报结果文件名。"""

    file_path = Path(file_path)

    suffix = (
        file_path.suffix
        .lower()
        .lstrip(".")
    )

    return (
        f"{file_path.stem}"
        f"__{suffix}.json"
    )


def build_output_path(
    file_path: Path,
    raw_dir: Path,
    output_dir: Path
) -> Path:
    """根据原始文件相对目录构造结果路径。"""

    file_path = Path(file_path).resolve()

    raw_dir = Path(raw_dir).resolve()

    output_dir = Path(output_dir).resolve()

    relative_parent = (
        file_path.parent.relative_to(raw_dir)
    )

    return (
        output_dir
        / relative_parent
        / build_output_name(file_path)
    )


def ensure_directories(*paths):
    """确保指定目录存在。"""

    for path in paths:

        Path(path).mkdir(
            parents=True,
            exist_ok=True
        )


def setup_logging(log_path: Path):
    """初始化流程日志记录器。"""

    log_path = Path(log_path)

    log_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    logger = logging.getLogger(
        "pipeline"
    )

    logger.setLevel(
        logging.INFO
    )

    logger.propagate = False

    for handler in logger.handlers[:]:

        handler.close()

        logger.removeHandler(handler)

    handler = logging.FileHandler(
        log_path,
        encoding="utf-8"
    )

    formatter = logging.Formatter(
        "%(asctime)s "
        "[%(levelname)s] "
        "%(message)s"
    )

    handler.setFormatter(
        formatter
    )

    logger.addHandler(handler)

    return logger


def load_json(file_path: Path):
    """读取 JSON 文件。"""

    file_path = Path(file_path)

    if not file_path.is_file():
        return None

    try:

        with file_path.open(
            "r",
            encoding="utf-8-sig"
        ) as file:

            return json.load(file)

    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError
    ):

        return None


def save_json(data, file_path: Path):
    """通过临时文件安全保存 JSON 数据。"""

    file_path = Path(file_path)

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = file_path.with_name(
        file_path.name + ".tmp"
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

        temp_path.replace(
            file_path
        )

    finally:

        if temp_path.exists():
            temp_path.unlink()


def append_jsonl(
    file_path: Path,
    record: dict
):
    """向 JSONL 日志追加处理记录。"""

    file_path = Path(file_path)

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with file_path.open(
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                record,
                ensure_ascii=False
            )
            + "\n"
        )


def load_processed_index(
    index_path: Path
):
    """读取断点处理索引。"""

    index_path = Path(index_path)

    if not index_path.exists():
        return {}

    data = load_json(
        index_path
    )

    if not isinstance(data, dict):

        raise ValueError(
            f"处理索引格式异常：{index_path}"
        )

    return data


def save_processed_index(
    index_path: Path,
    index_data: dict
):
    """保存断点处理索引。"""

    save_json(
        index_data,
        index_path
    )


def backup_processed_index(
    index_path: Path
):
    """备份已有的处理索引。"""

    index_path = Path(index_path)

    if not index_path.is_file():
        return None

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_path = (
        index_path.parent
        / f"processed_index_backup_{timestamp}.json"
    )

    shutil.copy2(
        index_path,
        backup_path
    )

    return backup_path


def check_file_integrity(
    file_path: Path
):
    """检查原始研报文件的完整性。"""

    file_path = Path(file_path)

    if not file_path.exists():

        return False, [
            "file_not_found"
        ]

    if not file_path.is_file():

        return False, [
            "not_a_file"
        ]

    if file_path.suffix.lower() not in SUPPORTED_SUFFIXES:

        return False, [
            "unsupported_suffix"
        ]

    try:

        file_size = (
            file_path.stat().st_size
        )

    except OSError:

        return False, [
            "stat_failed"
        ]

    if file_size <= 0:

        return False, [
            "empty_file"
        ]

    return True, []


def create_record(
    file_path: Path,
    status: str,
    stage: str,
    file_hash=None,
    issues=None,
    error_type=None,
    error_message=None,
    parsed_output=None,
    cleaned_output=None,
    normalized_output=None,
    duplicate_of=None,
    retry_count=0,
    content_hash=None,
    content_dedup_key=None,
    duplicate_type=None,
    processing_mode=None,
    quality_metrics=None
):
    """构造单份研报的处理记录。"""

    file_path = Path(file_path)

    try:

        stat = file_path.stat()

        file_size = stat.st_size

        file_mtime_ns = stat.st_mtime_ns

    except OSError:

        file_size = None

        file_mtime_ns = None

    return {

        "filename": file_path.name,

        "source_path": (
            file_path.resolve().as_posix()
        ),

        "status": status,

        "stage": stage,

        "file_hash": file_hash,

        "file_size": file_size,

        "file_mtime_ns": file_mtime_ns,

        "content_hash": content_hash,

        "content_dedup_key": (
            content_dedup_key
        ),

        "issues": issues or [],

        "error_type": error_type,

        "error_message": error_message,

        "parsed_output": (
            Path(parsed_output).as_posix()
            if parsed_output
            else None
        ),

        "cleaned_output": (
            Path(cleaned_output).as_posix()
            if cleaned_output
            else None
        ),

        "normalized_output": (
            Path(normalized_output).as_posix()
            if normalized_output
            else None
        ),

        "duplicate_of": duplicate_of,

        "duplicate_type": duplicate_type,

        "processing_mode": processing_mode,

        "quality_metrics": (
            quality_metrics or {}
        ),

        "retry_count": retry_count,

        "processed_at": current_time()

    }


def get_output_directory_map(
    normalized_dir: Path,
    review_dir: Path,
    rejected_dir: Path
):
    """构造质量状态对应的输出目录。"""

    return {

        "normalized": Path(
            normalized_dir
        ),

        "review": Path(
            review_dir
        ),

        "rejected": Path(
            rejected_dir
        )

    }


def remove_quality_outputs(
    file_path: Path,
    raw_dir: Path,
    normalized_dir: Path,
    review_dir: Path,
    rejected_dir: Path,
    keep_path=None
):
    """清理其他质量目录中的同名结果。"""

    keep_path = (
        Path(keep_path).resolve()
        if keep_path
        else None
    )

    for directory in (
        normalized_dir,
        review_dir,
        rejected_dir
    ):

        output_path = build_output_path(
            file_path,
            raw_dir,
            directory
        )

        if (
            keep_path
            and output_path.resolve()
            == keep_path
        ):
            continue

        if output_path.is_file():

            output_path.unlink()


def remove_existing_outputs(
    file_path: Path,
    raw_dir: Path,
    parsed_dir: Path,
    cleaned_dir: Path,
    normalized_dir: Path,
    review_dir: Path,
    rejected_dir: Path
):
    """清理指定原始文件对应的所有中间结果。"""

    directories = (

        parsed_dir,

        cleaned_dir,

        normalized_dir,

        review_dir,

        rejected_dir

    )

    for directory in directories:

        output_path = build_output_path(
            file_path,
            raw_dir,
            directory
        )

        if output_path.is_file():

            output_path.unlink()


def get_quality_output_path(
    file_path: Path,
    status: str,
    raw_dir: Path,
    normalized_dir: Path,
    review_dir: Path,
    rejected_dir: Path
):
    """获取指定质量状态的结果保存路径。"""

    folder_name = QUALITY_OUTPUT_DIRS.get(
        status
    )

    if folder_name is None:
        return None

    directory_map = (
        get_output_directory_map(
            normalized_dir,
            review_dir,
            rejected_dir
        )
    )

    target_dir = directory_map[
        folder_name
    ]

    return build_output_path(
        file_path,
        raw_dir,
        target_dir
    )


def get_existing_output_path(
    record,
    field,
    default_path
):
    """获取历史记录对应的结果文件路径。"""

    if isinstance(
        record,
        dict
    ):

        value = record.get(field)

        if value:

            path = Path(value)

            if path.is_file():

                return path

    default_path = Path(
        default_path
    )

    if default_path.is_file():

        return default_path

    return None


def reconcile_output_location(
    file_path: Path,
    raw_dir: Path,
    record: dict,
    normalized_dir: Path,
    review_dir: Path,
    rejected_dir: Path
):
    """同步处理状态与质量结果所在目录。"""

    status = record.get(
        "status"
    )

    target_path = get_quality_output_path(
        file_path,
        status,
        raw_dir,
        normalized_dir,
        review_dir,
        rejected_dir
    )

    if target_path is None:

        return record

    if target_path.is_file():

        record["normalized_output"] = (
            target_path.as_posix()
        )

        return record

    candidates = []

    if record.get(
        "normalized_output"
    ):

        candidates.append(
            Path(
                record["normalized_output"]
            )
        )

    for directory in (

        normalized_dir,

        review_dir,

        rejected_dir

    ):

        candidates.append(

            build_output_path(
                file_path,
                raw_dir,
                directory
            )

        )

    for candidate in candidates:

        if not candidate.is_file():
            continue

        data = load_json(
            candidate
        )

        if not isinstance(
            data,
            dict
        ):
            continue

        data["processing_status"] = status

        data["quality_issues"] = (
            record.get("issues")
            or []
        )

        save_json(
            data,
            target_path
        )

        remove_quality_outputs(
            file_path,
            raw_dir,
            normalized_dir,
            review_dir,
            rejected_dir,
            keep_path=target_path
        )

        record["normalized_output"] = (
            target_path.as_posix()
        )

        return record

    return record


def is_unchanged(
    file_path: Path,
    old_record: dict,
    verify_hash=True
):
    """检查原始文件是否与历史记录一致。"""

    if not isinstance(
        old_record,
        dict
    ):
        return False

    expected_hash = old_record.get(
        "file_hash"
    )

    if not expected_hash:

        ok, issues = (
            check_file_integrity(
                file_path
            )
        )

        if ok:
            return False

        expected_status = (

            "UNSUPPORTED"

            if "unsupported_suffix" in issues

            else "INTEGRITY_FAILED"

        )

        return (

            old_record.get("status")
            == expected_status

            and old_record.get("issues", [])
            == issues

        )

    try:

        stat = file_path.stat()

        if not verify_hash:

            if (
                old_record.get("file_size")
                == stat.st_size

                and old_record.get(
                    "file_mtime_ns"
                )
                == stat.st_mtime_ns

            ):

                return True

        current_hash = calculate_file_hash(
            file_path
        )

        return (
            current_hash == expected_hash
        )

    except OSError:

        return False


def build_hash_index(
    processed_index: dict
):
    """构造原始文件哈希去重索引。"""

    hash_index = {}

    records = sorted(

        processed_index.values(),

        key=lambda record: (

            STATUS_PRIORITY.get(
                record.get("status"),
                99
            ),

            record.get(
                "source_path",
                ""
            )

        )

    )

    for record in records:

        status = record.get(
            "status"
        )

        file_hash = record.get(
            "file_hash"
        )

        source_path = record.get(
            "source_path"
        )

        if status not in HASH_INDEX_STATUSES:
            continue

        if not file_hash or not source_path:
            continue

        if not Path(source_path).is_file():
            continue

        hash_index.setdefault(
            file_hash,
            source_path
        )

    return hash_index


def build_content_index(
    processed_index: dict
):
    """构造有效研报的内容去重索引。"""

    content_index = {}

    records = sorted(

        processed_index.values(),

        key=lambda record: (
            record.get("source_path")
            or ""
        )

    )

    for record in records:

        if record.get("status") != "SUCCESS":
            continue

        source_path = record.get(
            "source_path"
        )

        if not source_path:
            continue

        if not Path(source_path).is_file():
            continue

        content_key = record.get(
            "content_dedup_key"
        )

        if not content_key:

            normalized_output = record.get(
                "normalized_output"
            )

            if not normalized_output:
                continue

            normalized = load_json(
                Path(normalized_output)
            )

            if not isinstance(
                normalized,
                dict
            ):
                continue

            content_key = normalized.get(
                "content_dedup_key"
            )

            if not content_key:

                content_hash = (
                    calculate_content_hash(
                        normalized.get(
                            "cleaned_text",
                            ""
                        ),
                        normalized.get(
                            "pages",
                            []
                        )
                        or []
                    )
                )

                content_key = (
                    calculate_content_dedup_key(
                        normalized.get(
                            "institution"
                        ),
                        normalized.get(
                            "report_date"
                        ),
                        content_hash
                    )
                )

        if not content_key:
            continue

        content_index.setdefault(
            content_key,
            source_path
        )

    return content_index


def remove_source_from_index(
    index: dict,
    source_path
):
    """移除指定文件对应的去重索引项。"""

    if not source_path:
        return

    source_key = normalize_path(
        source_path
    )

    remove_keys = [

        key

        for key, value in index.items()

        if normalize_path(value)
        == source_key

    ]

    for key in remove_keys:

        index.pop(
            key,
            None
        )


def update_dedup_indexes(
    record,
    hash_index,
    content_index
):
    """根据处理结果维护文件及内容去重索引。"""

    source_path = record.get(
        "source_path"
    )

    if not source_path:
        return

    status = record.get(
        "status"
    )

    file_hash = record.get(
        "file_hash"
    )

    content_key = record.get(
        "content_dedup_key"
    )

    if (
        file_hash

        and status in HASH_INDEX_STATUSES
    ):

        hash_index.setdefault(
            file_hash,
            source_path
        )

    if (
        content_key

        and status == "SUCCESS"
    ):

        content_index.setdefault(
            content_key,
            source_path
        )


def collect_raw_files(
    raw_dir: Path = RAW_DIR,
    formal_only=False
):
    """递归收集原始文件。"""

    raw_dir = Path(raw_dir)

    if formal_only:

        roots = [

            raw_dir / "data1",

            raw_dir / "data2"

        ]

    else:

        roots = [
            raw_dir
        ]

    files = []

    for root in roots:

        if not root.is_dir():
            continue

        for path in root.rglob("*"):

            if path.is_file():

                files.append(
                    path.resolve()
                )

    return sorted(

        set(files),

        key=lambda path: (
            path.relative_to(raw_dir)
            .as_posix()
            .casefold()
        )

    )


def prepare_normalized_report(
    parsed,
    cleaned,
    file_path,
    file_hash=None
):
    """执行研报标准化及质量检查。"""

    normalized = normalize_report(
        cleaned,
        file_path,
        parsed,
        file_hash=file_hash
    )

   