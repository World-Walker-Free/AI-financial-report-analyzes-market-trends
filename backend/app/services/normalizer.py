
import hashlib
import json
import re
import unicodedata

from datetime import date, datetime
from pathlib import Path


SUPPORTED_SUFFIXES = {
    ".pdf",
    ".html",
    ".htm"
}


REQUIRED_FIELDS = (
    "institution",
    "report_date"
)


OPTIONAL_FIELDS = (
    "title",
)


INSTITUTIONS = (
    "宝城期货",
    "大越期货",
    "中信期货",
    "国泰君安",
    "国投安信",
    "南华期货",
    "永安期货",
    "银河期货",
    "广发期货",
    "华泰期货",
    "光大期货",
    "东证期货",
    "方正中期",
    "中粮期货",
    "申银万国",
    "招商期货",
    "海通期货",
    "瑞达期货",
    "浙商期货",
    "弘业期货",
    "东海期货",
    "一德期货",
    "上海中期",
    "东兴期货",
    "东方汇金",
    "山金期货",
    "山西三立",
    "广州期货",
    "金瑞期货",
    "国金期货",
    "五矿期货",
    "长江期货",
    "兴业期货",
    "中金财富",
    "华融融达",
    "格林大华",
    "浙江新世纪",
    "徽商期货",
    "东吴期货",
    "金石期货",
    "和合期货",
    "中融汇信",
    "华金期货",
    "国信期货",
    "倍特期货",
    "盛达期货",
    "先锋期货",
    "国元期货"
)


TITLE_KEYWORDS = (
    "日报",
    "早报",
    "晚报",
    "晨报",
    "周报",
    "月报",
    "季报",
    "年报",
    "早评",
    "午评",
    "晚评",
    "晨评",
    "每日提示",
    "策略报告",
    "策略分析",
    "专题",
    "研报",
    "研究报告",
    "市场分析",
    "行情分析",
    "期货评论",
    "市场展望",
    "收盘评论",
    "早盘提示",
    "交易提示",
    "晨会",
    "晨会纪要",
    "观点精萃",
    "观点精粹",
    "早知道",
    "投资参考",
    "交易参考",
    "市场观察",
    "市场综述",
    "行情回顾",
    "品种分析",
    "基本面分析",
    "研究观点",
    "期货策略",
    "投资策略",
    "年度策略",
    "春季策略",
    "秋季策略",
    "市场观点"
)


INVALID_TITLES = {
    "首页",
    "网站首页",
    "研发策略",
    "研究策略",
    "研究中心",
    "研究报告",
    "研究资讯",
    "研究观点",
    "策略参考",
    "策略综述",
    "策略建议",
    "每日观点",
    "品种策略参考",
    "影响因素总结",
    "核心逻辑",
    "逻辑跟踪",
    "指数判断",
    "行情分析",
    "基本面分析",
    "市场分析",
    "操作建议",
    "交易策略",
    "风险提示",
    "免责声明",
    "免责条款",
    "作者声明",
    "联系我们",
    "会员登录",
    "用户登录",
    "404",
    "403",
    "502",
    "503",
    "404 Not Found",
    "403 Forbidden",
    "502 Bad Gateway",
    "503 Service Unavailable"
}


TITLE_EXCLUDED_KEYWORDS = (
    "免责声明",
    "免责条款",
    "版权所有",
    "风险提示",
    "投资咨询资格",
    "投资咨询业务资格",
    "从业资格证",
    "投资咨询证",
    "证监许可",
    "联系电话",
    "联系方式",
    "电子邮箱",
    "请务必",
    "仅供参考",
    "网站首页",
    "联系我们",
    "微信扫一扫",
    "关注公众号",
    "功能介绍",
    "数据来源",
    "不构成投资建议",
    "HTTP://",
    "HTTPS://"
)


DATE_PATTERNS = (

    (
        r"(?<!\d)"
        r"(\d{4})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日?"
        r"(?!\d)"
    ),

    (
        r"(?<!\d)"
        r"(\d{4})\s*[-/.]\s*"
        r"(\d{1,2})\s*[-/.]\s*"
        r"(\d{1,2})"
        r"(?!\d)"
    ),

    (
        r"(?<!\d)"
        r"(\d{4})"
        r"(\d{2})"
        r"(\d{2})"
        r"(?!\d)"
    )

)


DATE_LABEL_PATTERN = re.compile(

    r"(?:^|[\n])\s*"

    r"(?:发布时间|发布日期|"

    r"报告日期|发表日期|"

    r"研究日期|报告时间|"

    r"发布日期时间|发表时间|"

    r"撰写日期|成文日期|"

    r"发布于|日期)"

    r"[ \t]*[:：]?[ \t]*"

    r"([^\n]+)"

)


def normalize_text(value):
    """统一元数据中的全角字符及异常空白。"""

    if value is None:
        return ""

    text = unicodedata.normalize(
        "NFKC",
        str(value)
    )

    text = text.replace("\ufeff", "")
    text = text.replace("\u200b", "")
    text = text.replace("\u00ad", "")
    text = text.replace("\xa0", " ")

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    text = re.sub(
        r"[ \t\u3000]+",
        " ",
        text
    )

    return text.strip()


def compact_text(value):
    """移除用于文本比较的空白字符。"""

    return re.sub(
        r"\s+",
        "",
        normalize_text(value)
    )


def normalize_ocr_metadata(value):
    """清除 OCR 元数据中的中文字符间空格。"""

    text = normalize_text(value)

    text = re.sub(

        r"(?<=[\u3400-\u9fff])"
        r"[ \t]+"
        r"(?=[\u3400-\u9fff])",

        "",

        text

    )

    return text


def unique_values(values):
    """去除重复值并保持原有顺序。"""

    return list(
        dict.fromkeys(values)
    )


def safe_int(value, default=0):
    """安全转换整数字段。"""

    try:

        return int(value)

    except (
        TypeError,
        ValueError,
        OverflowError
    ):

        return default


def calculate_file_hash(file_path):
    """计算原始文件的 SHA256 哈希值。"""

    path = Path(file_path)

    sha256 = hashlib.sha256()

    with path.open("rb") as file:

        while True:

            chunk = file.read(
                1024 * 1024
            )

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()


def normalize_date(value):
    """将常见完整日期统一转换为 YYYY-MM-DD。"""

    if value is None:
        return None

    if isinstance(value, datetime):

        return value.date().isoformat()

    if isinstance(value, date):

        return value.isoformat()

    text = normalize_text(value)

    if not text:
        return None

    for pattern in DATE_PATTERNS:

        for match in re.finditer(
            pattern,
            text
        ):

            try:

                year = int(
                    match.group(1)
                )

                month = int(
                    match.group(2)
                )

                day = int(
                    match.group(3)
                )

                if not 1900 <= year <= 2100:
                    continue

                return date(

                    year,

                    month,

                    day

                ).isoformat()

            except ValueError:

                continue

    return None


def extract_date_from_directory(file_path):
    """从原始研报所属日期目录提取日期。"""

    path = Path(file_path)

    for parent in path.parents:

        folder_name = parent.name

        if folder_name.lower() in (
            "data1",
            "data2",
            "raw"
        ):

            break

        if not re.fullmatch(
            r"\d{8}",
            folder_name
        ):

            continue

        report_date = normalize_date(
            folder_name
        )

        if report_date:

            return report_date

    return None


def extract_date_from_filename(file_path):
    """提取文件名中明确存在的完整日期。"""

    filename = Path(
        file_path
    ).stem

    return normalize_date(
        filename
    )


def extract_institution_from_filename(
    file_path
):
    """根据原始文件命名规则识别研究机构。"""

    filename = normalize_text(
        Path(file_path).stem
    )

    match = re.fullmatch(

        r"(.+?)_\d+(?:_\d+)*",

        filename

    )

    if not match:
        return None

    institution = match.group(1).strip()

    if not institution:
        return None

    if len(institution) > 50:
        return None

    if not re.search(
        r"[\u3400-\u9fff]",
        institution
    ):

        return None

    return institution


def extract_institution(
    title="",
    text="",
    institution=None
):
    """从已有元数据、标题及正文识别研究机构。"""

    institution = normalize_text(
        institution
    )

    if institution:

        return institution

    title = normalize_text(
        title
    )

    text = normalize_text(
        text
    )

    institutions = sorted(

        INSTITUTIONS,

        key=len,

        reverse=True

    )

    for name in institutions:

        if name in title:

            return name

    copyright_patterns = (

        (
            r"([\u3400-\u9fff]{2,20}期货)"
            r"(?:有限公司|有限责任公司)?"
            r"(?:版权所有|拥有本报告)"
        ),

        (
            r"本报告由"
            r"([\u3400-\u9fff]{2,20}期货)"
            r"(?:有限公司|有限责任公司)?"
            r"(?:编制|发布|提供)"
        ),

        (
            r"本研究报告由"
            r"([\u3400-\u9fff]{2,20}期货)"
            r"(?:有限公司|有限责任公司)?"
            r"(?:编制|发布|提供)"
        )

    )

    for pattern in copyright_patterns:

        match = re.search(
            pattern,
            text
        )

        if match:

            return match.group(1)

    return None


def get_pages(report):
    """获取研报中的页面列表。"""

    if not isinstance(report, dict):
        return []

    pages = report.get(
        "pages"
    ) or []

    if not isinstance(pages, list):
        return []

    return [

        page

        for page in pages

        if isinstance(page, dict)

    ]


def get_page_text(page):
    """获取有效页面的正文文字。"""

    if not isinstance(page, dict):
        return ""

    if page.get("excluded"):
        return ""

    for field in (

        "cleaned_text",

        "text",

        "raw_text"

    ):

        value = page.get(
            field
        )

        if isinstance(value, str):

            return value

    return ""


def get_page_native_text(page):
    """获取未经过 OCR 识别的原生文字。"""

    if not isinstance(page, dict):
        return ""

    if page.get("excluded"):
        return ""

    native_text = page.get(
        "native_text"
    )

    if isinstance(
        native_text,
        str
    ):

        return native_text

    # 兼容没有独立保存原生文字的解析结果
    if page.get("ocr_status") != "recognized":

        return get_page_text(
            page
        )

    return ""


def get_page_ocr_text(page):
    """获取独立保存的 OCR 文字。"""

    if not isinstance(page, dict):
        return ""

    if page.get("excluded"):
        return ""

    if page.get(
        "ocr_status"
    ) != "recognized":

        return ""

    ocr_text = page.get(
        "ocr_text"
    )

    if isinstance(
        ocr_text,
        str
    ) and ocr_text.strip():

        return ocr_text

    # 兼容仅保存合并文字的 OCR 结果
    return get_page_text(page)


def get_first_page_text(report):
    """获取研报首页文字。"""

    pages = get_pages(
        report
    )

    if pages:

        return get_page_text(
            pages[0]
        )

    if not isinstance(report, dict):
        return ""

    for field in (
        "cleaned_text",
        "text",
        "raw_text"
    ):

        value = report.get(
            field
        )

        if isinstance(value, str):

            return value

    return ""


def get_full_text(report):
    """获取研报有效正文。"""

    if not isinstance(
        report,
        dict
    ):

        return ""

    for field in (

        "cleaned_text",

        "text",

        "raw_text"

    ):

        value = report.get(
            field
        )

        if isinstance(value, str):

            return value

    texts = []

    for page in get_pages(report):

        text = get_page_text(
            page
        )

        if text:

            texts.append(text)

    return "\n\n".join(
        texts
    )


def get_header_texts(
    report,
    raw_report=None
):
    """获取报告首页和次页的标题候选文本。"""

    raw_report = raw_report or {}

    sources = []

    # 优先获取原生文字层中的标题信息
    for source_report in (
        raw_report,
        report
    ):

        for page in get_pages(
            source_report
        )[:2]:

            text = get_page_native_text(
                page
            )

            if text:

                sources.append({

                    "text": text,

                    "source": "native_text"

                })

    # 原生文字不足时使用已保存的 OCR 正文
    for source_report in (
        raw_report,
        report
    ):

        for page in get_pages(
            source_report
        )[:2]:

            text = get_page_ocr_text(
                page
            )

            if text:

                sources.append({

                    "text": text,

                    "source": "ocr_text"

                })

    # 兼容缺少文字来源字段的历史数据
    for source_report in (
        raw_report,
        report
    ):

        for page in get_pages(
            source_report
        )[:2]:

            text = get_page_text(
                page
            )

            if text:

                sources.append({

                    "text": text,

                    "source": "report_text"

                })

    result = []

    seen = set()

    for item in sources:

        key = (
            item["text"],
            item["source"]
        )

        if key in seen:
            continue

        seen.add(key)

        result.append(item)

    return result


def is_valid_title(value):
    """判断候选文字是否适合作为研报标题。"""

    title = normalize_text(
        value
    )

    if not 4 <= len(title) <= 150:
        return False

    compact_title = compact_text(
        title
    )

    if compact_title.lower() in {

        compact_text(item).lower()

        for item in INVALID_TITLES

    }:

        return False

    upper_title = title.upper()

    for keyword in TITLE_EXCLUDED_KEYWORDS:

        if keyword.upper() in upper_title:

            return False

    if re.fullmatch(

        r".+?_\d+(?:_\d+)*",

        title

    ):

        return False

    if re.fullmatch(

        r"[\d\s年月日./\-]+",

        title

    ):

        return False

    if title.endswith(

        ("。", "；", ";")

    ):

        return False

    if "@" in title:
        return False

    if re.match(

        r"^\d+[.、]",

        title

    ):

        return False

    if not re.search(

        r"[\u3400-\u9fff]",

        title

    ):

        return False

    # 排除作者、日期及联系方式等独立元数据行
    if re.match(

        r"^(?:作者|报告撰写人|"

        r"研究员|分析师|"

        r"报告日期|发布日期|"

        r"发布时间|日期|"

        r"联系电话|联系方式)"

        r"\s*[:：]",

        title

    ):

        return False

    return True


def extract_title_from_line(
    line,
    institution=None
):
    """识别具有研报标题特征的单行文字。"""

    line = normalize_text(
        line
    )

    if not line:
        return None

    line = re.sub(

        r"^[■□◆◇◼●▪]+\s*",

        "",

        line

    )

    if not is_valid_title(line):
        return None

    compact_line = compact_text(
        line
    )

    if institution:

        compact_institution = compact_text(
            institution
        )

        if compact_line in {

            compact_institution,

            compact_institution + "有限公司",

            compact_institution + "研究所",

            compact_institution + "研究院"

        }:

            return None

    title_keyword_count = sum(

        keyword in compact_line

        for keyword in TITLE_KEYWORDS

    )

    if title_keyword_count >= 1:

        return line

    # 识别包含完整日期和品种名称的报告标题
    report_date = normalize_date(
        line
    )

    if report_date:

        if len(compact_line) <= 70:

            if any(

                marker in compact_line

                for marker in (

                    "期货",

                    "策略",

                    "观点",

                    "早盘",

                    "晚盘",

                    "市场",

                    "股指"

                )

            ):

                return line

    return None


def score_title_candidate(
    title,
    line_index,
    institution=None
):
    """根据标题位置及内容特征计算候选分值。"""

    compact_title = compact_text(
        title
    )

    score = 0

    keyword_count = sum(

        keyword in compact_title

        for keyword in TITLE_KEYWORDS

    )

    score += min(
        3,
        keyword_count
    ) * 12

    if normalize_date(title):

        score += 15

    if institution:

        if compact_text(
            institution
        ) in compact_title:

            score += 5

    if 8 <= len(compact_title) <= 65:

        score += 8

    if len(compact_title) > 100:

        score -= 15

    score += max(

        0,

        20 - line_index

    )

    return score


def find_title_in_text(
    text,
    institution=None,
    is_ocr=False
):
    """从报告首页文字中选择最合适的标题。"""

    if not text:
        return None

    if is_ocr:

        text = normalize_ocr_metadata(
            text
        )

    lines = [

        normalize_text(line)

        for line in text.splitlines()

        if normalize_text(line)

    ]

    candidates = []

    for index, line in enumerate(
        lines[:30]
    ):

        title = extract_title_from_line(

            line,

            institution=institution

        )

        if not title:
            continue

        score = score_title_candidate(

            title,

            index,

            institution=institution

        )

        candidates.append({

            "title": title,

            "score": score,

            "index": index

        })

    if not candidates:
        return None

    candidates.sort(

        key=lambda item: (

            -item["score"],

            item["index"]

        )

    )

    return candidates[0]["title"]


def extract_metadata_title(
    report,
    raw_report=None
):
    """从 HTML 结构化元数据提取文章标题。"""

    raw_report = raw_report or {}

    for source in (
        raw_report,
        report
    ):

        metadata = source.get(
            "html_metadata"
        )

        if isinstance(
            metadata,
            dict
        ):

            title = normalize_text(

                metadata.get("title")

            )

            if is_valid_title(title):

                return title

        title = normalize_text(

            source.get("html_title")

        )

        if is_valid_title(title):

            return title

    return None


def extract_title_with_source(
    report,
    raw_report=None,
    institution=None
):
    """提取报告标题并记录标题来源。"""

    raw_report = raw_report or {}

    title = extract_metadata_title(

        report,

        raw_report

    )

    if title:

        return title, "html_metadata"

    header_texts = get_header_texts(

        report,

        raw_report

    )

    # 优先从原生文字中提取标题
    for item in header_texts:

        if item["source"] != "native_text":
            continue

        title = find_title_in_text(

            item["text"],

            institution=institution,

            is_ocr=False

        )

        if title:

            return title, "native_text"

    # 原生文字不足时再使用 OCR 标题
    for item in header_texts:

        if item["source"] != "ocr_text":
            continue

        title = find_title_in_text(

            item["text"],

            institution=institution,

            is_ocr=True

        )

        if title:

            return title, "ocr_text"

    # 兼容历史解析结果中的普通正文
    for item in header_texts:

        if item["source"] != "report_text":
            continue

        title = find_title_in_text(

            item["text"],

            institution=institution

        )

        if title:

            return title, "report_text"

    # 使用已有标题作为最后的辅助来源
    for source in (
        raw_report,
        report
    ):

        for field in (

            "raw_title",

            "title"

        ):

            title = normalize_text(

                source.get(field)

            )

            if is_valid_title(title):

                return (

                    title,

                    "original_metadata"

                )

    return None, None


def extract_title(
    text="",
    report=None,
    raw_report=None
):
    """兼容标题提取接口。"""

    report = report or {}

    title, _ = extract_title_with_source(

        report,

        raw_report

    )

    if title:
        return title

    return find_title_in_text(
        text
    )


def extract_labeled_date(text):
    """从明确标注报告日期的文字行提取完整日期。"""

    if not text:
        return None

    text = normalize_ocr_metadata(
        text
    )

    for match in DATE_LABEL_PATTERN.finditer(
        text
    ):

        value = match.group(1)

        report_date = normalize_date(
            value
        )

        if report_date:

            return report_date

    return None


def extract_html_publish_date(
    report,
    raw_report=None
):
    """从 HTML 文章发布时间元数据提取日期。"""

    raw_report = raw_report or {}

    for source in (
        raw_report,
        report
    ):

        metadata = source.get(
            "html_metadata"
        )

        if isinstance(
            metadata,
            dict
        ):

            for field in (

                "publish_time",

                "publish_date",

                "published_time"

            ):

                value = metadata.get(
                    field
                )

                report_date = normalize_date(
                    value
                )

                if report_date:

                    return report_date

        for field in (

            "html_publish_time",

            "html_publish_date",

            "publish_time",

            "publish_date"

        ):

            report_date = normalize_date(

                source.get(field)

            )

            if report_date:

                return report_date

    return None


def extract_date_from_header_lines(
    text
):
    """从标题附近的独立日期行提取报告日期。"""

    if not text:
        return None

    lines = [

        normalize_ocr_metadata(line)

        for line in text.splitlines()

        if normalize_text(line)

    ]

    for line in lines[:12]:

        # 仅接受单独出现的完整日期
        if re.fullmatch(

            r"[\s【】\[\]()（）]*"

            r"\d{4}\s*年\s*"

            r"\d{1,2}\s*月\s*"

            r"\d{1,2}\s*日?"

            r"[\s【】\[\]()（）]*",

            line

        ):

            report_date = normalize_date(
                line
            )

            if report_date:

                return report_date

        if re.fullmatch(

            r"[\s【】\[\]()（）]*"

            r"\d{4}\s*[-/.]\s*"

            r"\d{1,2}\s*[-/.]\s*"

            r"\d{1,2}"

            r"[\s【】\[\]()（）]*",

            line

        ):

            report_date = normalize_date(
                line
            )

            if report_date:

                return report_date

        if re.fullmatch(

            r"\d{8}",

            line

        ):

            report_date = normalize_date(
                line
            )

            if report_date:

                return report_date

    return None


def extract_original_report_date(
    report,
    raw_report=None,
    title=None,
    title_source=None
):
    """识别研报原文中明确存在的完整发布日期。"""

    raw_report = raw_report or {}

    report_date = extract_html_publish_date(

        report,

        raw_report

    )

    if report_date:

        return (

            report_date,

            "html_metadata"

        )

    header_texts = get_header_texts(

        report,

        raw_report

    )

    # 优先检查原生文字中明确标注的报告日期
    for item in header_texts:

        if item["source"] != "native_text":
            continue

        report_date = extract_labeled_date(

            item["text"]

        )

        if report_date:

            return (

                report_date,

                "native_date_label"

            )

    # 检查原生标题或 HTML 标题中包含的完整日期
    if title_source != "ocr_text":

        report_date = normalize_date(
            title
        )

        if report_date:

            return (

                report_date,

                "title"

            )

    # 检查原生首页中的独立日期行
    for item in header_texts:

        if item["source"] != "native_text":
            continue

        report_date = extract_date_from_header_lines(

            item["text"]

        )

        if report_date:

            return (

                report_date,

                "native_header_date"

            )

    # 原生日期不足时使用 OCR 日期
    for item in header_texts:

        if item["source"] != "ocr_text":
            continue

        report_date = extract_labeled_date(

            item["text"]

        )

        if report_date:

            return (

                report_date,

                "ocr_date_label"

            )

    if title_source == "ocr_text":

        report_date = normalize_date(
            title
        )

        if report_date:

            return (

                report_date,

                "ocr_title"

            )

    for item in header_texts:

        if item["source"] != "ocr_text":
            continue

        report_date = extract_date_from_header_lines(

            item["text"]

        )

        if report_date:

            return (

                report_date,

                "ocr_header_date"

            )

    # 兼容历史解析结果中的日期字段
    for item in header_texts:

        if item["source"] != "report_text":
            continue

        report_date = extract_labeled_date(

            item["text"]

        )

        if report_date:

            return (

                report_date,

                "report_date_label"

            )

        report_date = extract_date_from_header_lines(

            item["text"]

        )

        if report_date:

            return (

                report_date,

                "report_header_date"

            )

    # 保留已有的原文日期信息
    for source in (
        report,
        raw_report
    ):

        report_date = normalize_date(

            source.get("original_report_date")

        )

        if report_date:

            date_source = (

                source.get(
                    "original_report_date_source"
                )

                or "existing_original_date"

            )

            return (

                report_date,

                date_source

            )

    # 兼容明确来源于原文的历史日期字段
    original_date_sources = {

        "original_metadata",

        "original_metadata_or_text",

        "report_text",

        "html_metadata",

        "title",

        "native_date_label",

        "native_header_date",

        "ocr_date_label",

        "ocr_title",

        "ocr_header_date"

    }

    for source in (
        report,
        raw_report
    ):

        date_source = source.get(
            "report_date_source"
        )

        if date_source not in original_date_sources:

            continue

        report_date = normalize_date(

            source.get("report_date")

        )

        if report_date:

            return (

                report_date,

                date_source

            )

    return None, None


def extract_report_date(
    title="",
    text="",
    file_path=None
):
    """根据目录、明确日期标签及标题提取报告日期。"""

    if file_path is not None:

        directory_date = extract_date_from_directory(

            file_path

        )

        if directory_date:

            return directory_date

    report_date = extract_labeled_date(
        text
    )

    if report_date:

        return report_date

    report_date = normalize_date(
        title
    )

    if report_date:

        return report_date

    report_date = extract_date_from_header_lines(
        text
    )

    if report_date:

        return report_date

    if file_path is not None:

        return extract_date_from_filename(
            file_path
        )

    return None


def select_report_date(
    directory_date,
    original_report_date,
    original_report_date_source,
    file_path
):
    """按照目录优先规则选择标准化报告日期。"""

    if directory_date:

        return (

            directory_date,

            "directory"

        )

    if original_report_date:

        return (

            original_report_date,

            original_report_date_source
            or "report_text"

        )

    filename_date = extract_date_from_filename(

        file_path

    )

    if filename_date:

        return (

            filename_date,

            "filename"

        )

    return None, None


def calculate_date_difference(
    original_report_date,
    directory_date
):
    """计算原文日期与目录日期之间的天数差。"""

    if not original_report_date:

        return None

    if not directory_date:

        return None

    try:

        original_date = date.fromisoformat(

            original_report_date

        )

        folder_date = date.fromisoformat(

            directory_date

        )

        return (

            original_date - folder_date

        ).days

    except (
        TypeError,
        ValueError
    ):

        return None


def normalize_content_text(text):
    """统一用于正文重复判断的文本格式。"""

    text = unicodedata.normalize(

        "NFKC",

        str(text or "")

    )

    text = text.replace("\ufeff", "")
    text = text.replace("\u200b", "")
    text = text.replace("\u00ad", "")

    text = re.sub(

        r"\s+",

        "",

        text

    )

    return text


def get_content_tables(report):
    """提取参与正文哈希计算的有效表格。"""

    tables = []

    for page in get_pages(
        report
    ):

        if page.get("excluded"):
            continue

        for table in page.get(
            "tables",
            []
        ) or []:

            if not isinstance(
                table,
                list
            ):

                continue

            normalized_rows = []

            for row in table:

                if not isinstance(

                    row,

                    (list, tuple)

                ):

                    continue

                normalized_row = [

                    normalize_content_text(cell)

                    if cell is not None

                    else ""

                    for cell in row

                ]

                if any(normalized_row):

                    normalized_rows.append(

                        normalized_row

                    )

            if normalized_rows:

                tables.append(
                    normalized_rows
                )

    return tables


def calculate_content_hash(
    report
):
    """根据清洗正文和结构化表格生成内容哈希。"""

    text = normalize_content_text(

        get_full_text(report)

    )

    tables = get_content_tables(
        report
    )

    if not text and not tables:

        return None

    content = {

        "text": text,

        "tables": tables

    }

    serialized = json.dumps(

        content,

        ensure_ascii=False,

        sort_keys=True,

        separators=(",", ":")

    )

    return hashlib.sha256(

        serialized.encode("utf-8")

    ).hexdigest()


def build_content_dedup_key(
    institution,
    report_date,
    content_hash
):
    """生成同机构、同日期、同正文的内容去重键。"""

    if not all((

        institution,

        report_date,

        content_hash

    )):

        return None

    values = [

        normalize_content_text(
            institution
        ),

        report_date,

        content_hash

    ]

    serialized = json.dumps(

        values,

        ensure_ascii=False,

        separators=(",", ":")

    )

    return hashlib.sha256(

        serialized.encode("utf-8")

    ).hexdigest()
def calculate_content_dedup_key(
    institution,
    report_date,
    content_hash
):
    """生成研报内容去重键。"""

    return build_content_dedup_key(
        institution,
        report_date,
        content_hash
    )

def collect_report_issues(
    report,
    raw_report,
    field
):
    """汇总清洗和解析过程中的异常标记。"""

    issues = []

    for source in (

        raw_report,

        report

    ):

        values = source.get(

            field,

            []

        ) or []

        if isinstance(
            values,
            list
        ):

            issues.extend(

                value

                for value in values

                if isinstance(
                    value,
                    str
                )

            )

    return unique_values(
        issues
    )


def normalize_report(
    report,
    file_path,
    raw_report=None,
    file_hash=None
):
    """统一研报元数据、内容哈希及页面统计结构。"""

    if not isinstance(
        report,
        dict
    ):

        raise TypeError(
            "研报清洗结果必须为字典"
        )

    if raw_report is None:

        raw_report = {}

    if not isinstance(

        raw_report,

        dict

    ):

        raise TypeError(
            "研报解析结果必须为字典"
        )

    path = Path(
        file_path
    ).resolve()

    if not path.is_file():

        raise FileNotFoundError(

            f"原始研报不存在：{path}"

        )

    suffix = path.suffix.lower()

    if suffix not in SUPPORTED_SUFFIXES:

        raise ValueError(

            f"不支持的文件类型：{suffix}"

        )

    normalized = report.copy()

    pages = get_pages(
        report
    )

    cleaned_text = get_full_text(
        report
    )

    raw_text = get_full_text(
        raw_report
    )

    # 优先根据原始文件名称识别研究机构
    institution = extract_institution_from_filename(

        path

    )

    institution_source = (

        "filename"

        if institution

        else None

    )

    # 优先从 HTML 元数据或原生文字识别标题
    title, title_source = extract_title_with_source(

        report,

        raw_report,

        institution=institution

    )

    if not institution:

        institution = extract_institution(

            title or "",

            raw_text or cleaned_text,

            report.get("institution")

            or raw_report.get("institution")

        )

        if institution:

            institution_source = (

                "original_metadata_or_text"

            )

    directory_date = extract_date_from_directory(

        path

    )

    # 单独保留报告原文日期
    (
        original_report_date,
        original_report_date_source
    ) = extract_original_report_date(

        report,

        raw_report,

        title=title,

        title_source=title_source

    )

    # 目录日期作为标准化报告日期的优先来源
    (
        report_date,
        report_date_source
    ) = select_report_date(

        directory_date,

        original_report_date,

        original_report_date_source,

        path

    )

    date_conflict = bool(

        directory_date

        and original_report_date

        and directory_date != original_report_date

    )

    date_difference_days = calculate_date_difference(

        original_report_date,

        directory_date

    )

    # 使用已经验证的文件哈希避免重复计算
    if not file_hash:

        file_hash = calculate_file_hash(
            path
        )

    page_count = safe_int(

        report.get("page_count"),

        len(pages)

    )

    valid_page_count = sum(

        1

        for page in pages

        if (

            not page.get("excluded")

            and (

                get_page_text(page).strip()

                or page.get("tables")

            )

        )

    )

    table_count = sum(

        len(page.get("tables") or [])

        for page in pages

        if not page.get("excluded")

    )

    excluded_page_count = sum(

        bool(page.get("excluded"))

        for page in pages

    )

    ocr_page_count = sum(

        page.get("ocr_status") == "recognized"

        and not page.get("excluded")

        for page in pages

    )

    ocr_failed_page_count = sum(

        page.get("ocr_status") == "failed"

        and not page.get("excluded")

        for page in pages

    )

    parse_issues = collect_report_issues(

        report,

        raw_report,

        "parse_issues"

    )

    cleaning_issues = collect_report_issues(

        report,

        raw_report,

        "cleaning_issues"

    )

    content_hash = calculate_content_hash(
        report
    )

    content_dedup_key = build_content_dedup_key(

        institution,

        report_date,

        content_hash

    )

    raw_title = (

        raw_report.get("html_title")

        or raw_report.get("raw_title")

        or report.get("raw_title")

        or raw_report.get("title")

        or title

    )

    # 更新统一的研报字段
    normalized.update({

        "filename": path.name,

        "file_type": (

            "pdf"

            if suffix == ".pdf"

            else "html"

        ),

        "source_path": path.as_posix(),

        "file_size": path.stat().st_size,

        "file_hash": file_hash,

        "content_hash": content_hash,

        "content_dedup_key": content_dedup_key,

        "institution": institution,

        "institution_source": institution_source,

        "title": title,

        "raw_title": raw_title,

        "title_source": title_source,

        "report_date": report_date,

        "report_date_source": report_date_source,

        "directory_date": directory_date,

        "original_report_date": original_report_date,

        "original_report_date_source": (

            original_report_date_source

        ),

        "date_conflict": date_conflict,

        "date_difference_days": date_difference_days,

        "page_count": page_count,

        "valid_page_count": valid_page_count,

        "excluded_page_count": excluded_page_count,

        "table_count": table_count,

        "ocr_page_count": ocr_page_count,

        "ocr_failed_page_count": ocr_failed_page_count,

        "cleaned_text": cleaned_text,

        "cleaned_text_length": len(
            cleaned_text
        ),

        "pages": pages,

        "parse_issues": parse_issues,

        "cleaning_issues": cleaning_issues

    })

    # 检查标准化必填元数据
    missing_fields = [

        field

        for field in REQUIRED_FIELDS

        if not normalized.get(field)

    ]

    missing_optional_fields = [

        field

        for field in OPTIONAL_FIELDS

        if not normalized.get(field)

    ]

    metadata_warnings = [

        f"missing_{field}"

        for field in missing_optional_fields

    ]

    # 日期冲突仅保留为元数据警告
    if date_conflict:

        metadata_warnings.append(

            "report_date_directory_conflict"

        )

    if title_source == "ocr_text":

        metadata_warnings.append(

            "title_from_ocr"

        )

    if str(

        original_report_date_source or ""

    ).startswith("ocr_"):

        metadata_warnings.append(

            "original_date_from_ocr"

        )

    normalized["missing_fields"] = (

        missing_fields

    )

    normalized["missing_optional_fields"] = (

        missing_optional_fields

    )

    normalized["metadata_complete"] = (

        not missing_fields

    )

    normalized["metadata_warnings"] = (

        unique_values(metadata_warnings)

    )

    return normalized


def save_json(
    data,
    output_path
):
    """通过临时文件安全保存标准化 JSON。"""

    path = Path(
        output_path
    )

    path.parent.mkdir(

        parents=True,

        exist_ok=True

    )

    temp_path = path.with_suffix(

        path.suffix + ".tmp"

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
            path
        )

    finally:

        if temp_path.exists():

            temp_path.unlink()

    return path.resolve()


def print_normalize_result(
    result,
    saved_path
):
    """输出标准化研报的元数据和统计结果。"""

    print("研报标准化完成")

    print(
        "文件名称：",
        result.get("filename")
    )

    print(
        "报告标题：",
        result.get("title")
    )

    print(
        "标题来源：",
        result.get("title_source")
    )

    print(
        "报告机构：",
        result.get("institution")
    )

    print(
        "报告日期：",
        result.get("report_date")
    )

    print(
        "日期来源：",
        result.get("report_date_source")
    )

    print(
        "原文日期：",
        result.get("original_report_date")
    )

    print(
        "原文日期来源：",
        result.get("original_report_date_source")
    )

    print(
        "目录日期：",
        result.get("directory_date")
    )

    print(
        "日期冲突：",
        result.get("date_conflict")
    )

    print(
        "日期差值：",
        result.get("date_difference_days")
    )

    print(
        "有效页数：",
        result.get("valid_page_count")
    )

    print(
        "有效表格数量：",
        result.get("table_count")
    )

    print(
        "OCR 页数：",
        result.get("ocr_page_count")
    )

    print(
        "元数据警告：",
        result.get("metadata_warnings")
    )

    print(
        "保存位置：",
        saved_path
    )

    print("-" * 60)


if __name__ == "__main__":

    import argparse

    argument_parser = argparse.ArgumentParser(

        description="本地研报标准化"

    )

    argument_parser.add_argument(

        "cleaned",

        help="清洗结果 JSON 路径"

    )

    argument_parser.add_argument(

        "--raw",

        required=True,

        help="原始研报路径"

    )

    argument_parser.add_argument(

        "--parsed",

        default=None,

        help="解析结果 JSON 路径"

    )

    argument_parser.add_argument(

        "--output",

        default=None,

        help="标准化结果保存路径"

    )

    args = argument_parser.parse_args()

    cleaned_path = Path(
        args.cleaned
    )

    with cleaned_path.open(

        "r",

        encoding="utf-8-sig"

    ) as file:

        cleaned_report = json.load(
            file
        )

    raw_report = {}

    if args.parsed:

        parsed_path = Path(
            args.parsed
        )

        with parsed_path.open(

            "r",

            encoding="utf-8-sig"

        ) as file:

            raw_report = json.load(
                file
            )

    result = normalize_report(

        cleaned_report,

        args.raw,

        raw_report

    )

    output_path = (

        Path(args.output)

        if args.output

        else (

            Path("data/normalized")

            / cleaned_path.name

        )

    )

    saved_path = save_json(

        result,

        output_path

    )

    print_normalize_result(

        result,

        saved_path

    )
