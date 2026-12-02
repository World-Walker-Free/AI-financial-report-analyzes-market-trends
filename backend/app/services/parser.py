
import base64
import json
import re

from pathlib import Path
from urllib.parse import unquote, urlsplit

import pdfplumber
import pymupdf as fitz

from lxml import etree, html

from backend.app.services.ocr_utils import (
    recognize_image,
    recognize_pdf_page
)


MIN_PAGE_TEXT_LENGTH = 30

MIN_DOCUMENT_TEXT_LENGTH = 300

MIN_HTML_TEXT_LENGTH = 100

MAX_LOCAL_IMAGE_BYTES = 30_000_000


ANALYSIS_MARKERS = (
    "基本面",
    "供需",
    "供应",
    "需求",
    "库存",
    "产量",
    "价格",
    "期价",
    "基差",
    "现货",
    "持仓",
    "成交量",
    "操作建议",
    "策略建议",
    "参考策略",
    "每日观点",
    "日内观点",
    "中期观点",
    "核心逻辑",
    "行情分析",
    "市场分析",
    "后市展望",
    "偏多",
    "偏空",
    "做多",
    "做空",
    "震荡",
    "预计",
    "预期"
)


def normalize_text(text):
    """统一文本中的空白字符。"""

    text = str(text or "")

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")

    text = re.sub(
        r"[ \t\u3000\u00a0]+",
        " ",
        text
    )

    lines = [
        line.strip()
        for line in text.splitlines()
    ]

    text = "\n".join(lines)

    text = re.sub(
        r"\n{3,}",
        "\n\n",
        text
    )

    return text.strip()


def count_text_characters(text):
    """统计文本中的中文、英文及数字字符数量。"""

    return len(
        re.findall(
            r"[\u3400-\u9fffA-Za-z0-9]",
            text or ""
        )
    )


def count_analysis_markers(text):
    """统计正文中出现的不同市场分析特征词。"""

    text = re.sub(
        r"(?<=[\u3400-\u9fff])"
        r"[ \t]+"
        r"(?=[\u3400-\u9fff])",
        "",
        text or ""
    )

    return sum(
        marker in text
        for marker in ANALYSIS_MARKERS
    )


def unique_values(values):
    """去除重复的异常标记。"""

    return list(
        dict.fromkeys(values)
    )


def create_report(file_path, file_type):
    """创建统一的研报解析结果结构。"""

    file_path = Path(file_path)

    return {
        "filename": file_path.name,
        "file_type": file_type,
        "source_path": file_path.resolve().as_posix(),
        "page_count": 0,
        "pages": [],
        "parse_issues": [],
        "ocr_page_count": 0,
        "ocr_failed_page_count": 0
    }


def normalize_table(table):
    """转换表格单元格并保留原有行列结构。"""

    rows = []

    for row in table or []:

        if not isinstance(
            row,
            (list, tuple)
        ):
            continue

        cells = [

            str(cell).strip()
            if cell is not None
            else ""

            for cell in row

        ]

        if any(cells):
            rows.append(cells)

    return rows


def is_structured_table(table):
    """判断表格是否具有基本的有效行列结构。"""

    if not table or len(table) < 2:
        return False

    valid_rows = sum(

        sum(
            bool(str(cell or "").strip())
            for cell in row
        ) >= 2

        for row in table

    )

    return valid_rows >= 2


def extract_pdf_tables(page):
    """提取 PDF 页面中的结构化表格。"""

    tables = []

    for raw_table in page.extract_tables() or []:

        table = normalize_table(
            raw_table
        )

        if is_structured_table(table):
            tables.append(table)

    return tables


def get_image_area_ratio(page):
    """估算图片在 PDF 页面中的覆盖比例。"""

    page_area = (
        page.rect.width
        * page.rect.height
    )

    if page_area <= 0:
        return 0.0

    image_area = 0.0

    try:

        image_information = page.get_image_info()

        for item in image_information:

            bbox = item.get("bbox")

            if not bbox:
                continue

            image_rect = (
                fitz.Rect(bbox)
                & page.rect
            )

            if image_rect.is_empty:
                continue

            image_area += image_rect.get_area()

    except Exception:

        return 0.0

    return round(
        min(
            1.0,
            image_area / page_area
        ),
        4
    )


def is_pdf_file(file_path):
    """检查文件是否具有 PDF 文件头。"""

    with Path(file_path).open("rb") as f:

        header = f.read(1024)

    return b"%PDF-" in header


def is_html_content(file_path):
    """判断文件内容是否实际为 HTML 网页。"""

    with Path(file_path).open("rb") as f:

        header = f.read(8192).lower()

    markers = (
        b"<!doctype html",
        b"<html",
        b"<head",
        b"<body",
        b"<script"
    )

    return any(
        marker in header
        for marker in markers
    )


def is_disclaimer_text(text):
    """判断文本是否主要属于免责声明。"""

    text = normalize_text(text)

    disclaimer_markers = (
        "免责声明",
        "免责条款",
        "作者声明",
        "版权所有",
        "免责申明",
        "风险声明",
        "不构成投资建议",
        "不构成任何投资建议",
        "未经授权",
        "未经书面许可"
    )

    disclaimer_hits = sum(
        marker in text
        for marker in disclaimer_markers
    )

    return (
        disclaimer_hits >= 2
        and count_analysis_markers(text) < 2
    )


def is_ending_text(text):
    """识别仅包含致谢内容的页面。"""

    compact = re.sub(
        r"[\s!！。．,，]",
        "",
        text or ""
    ).lower()

    messages = {
        "谢谢",
        "谢谢观看",
        "谢谢聆听",
        "感谢观看",
        "感谢聆听",
        "感谢您的观看",
        "感谢您的聆听",
        "thankyou",
        "thanks"
    }

    return compact in messages


def extract_native_pdf_pages(document):
    """提取 PDF 原生文字及表格。"""

    pages = []

    for index, page in enumerate(
        document.pages,
        start=1
    ):

        page_error = None

        try:

            text = page.extract_text() or ""

        except Exception as error:

            text = ""

            page_error = str(error)

        try:

            tables = extract_pdf_tables(page)

        except Exception as error:

            tables = []

            if page_error:

                page_error += (
                    "; " + str(error)
                )

            else:

                page_error = str(error)

        text = normalize_text(text)

        pages.append({

            "page_number": index,

            "text": text,

            "native_text": text,

            "native_text_length": (
                count_text_characters(text)
            ),

            "tables": tables,

            "text_source": (
                "native" if text else "empty"
            ),

            "ocr_status": "not_needed",

            "ocr_error": None,

            "ocr_reason": None,

            "ocr_text": "",

            "page_error": page_error

        })

    return pages


def analyze_pdf_document(pages):
    """分析整篇 PDF 的原生正文完整程度。"""

    native_texts = []

    native_character_count = 0

    native_analysis_page_count = 0

    native_text_page_count = 0

    effective_table_count = 0

    for page in pages:

        text = page.get(
            "native_text",
            ""
        )

        if is_disclaimer_text(text):
            continue

        if is_ending_text(text):
            continue

        character_count = (
            count_text_characters(text)
        )

        analysis_count = (
            count_analysis_markers(text)
        )

        native_character_count += (
            character_count
        )

        if text:
            native_texts.append(text)

        if character_count >= 100:

            native_text_page_count += 1

        if (
            character_count >= 80
            and analysis_count >= 3
        ):

            native_analysis_page_count += 1

        effective_table_count += len(
            page.get("tables", [])
        )

    combined_text = "\n".join(
        native_texts
    )

    analysis_marker_count = (
        count_analysis_markers(
            combined_text
        )
    )

    # 判断原生文字是否已经包含市场研究内容
    has_native_analysis = (

        native_analysis_page_count >= 1

        or (

            native_character_count
            >= MIN_DOCUMENT_TEXT_LENGTH

            and analysis_marker_count >= 4

        )

    )

    # 具有有效策略或数据表格的报告保留原生内容
    has_native_content = (

        has_native_analysis

        or (

            native_character_count >= 800

            and native_text_page_count >= 1

        )

        or (

            effective_table_count >= 1

            and analysis_marker_count >= 2

        )

    )

    return {

        "native_character_count": (
            native_character_count
        ),

        "native_text_page_count": (
            native_text_page_count
        ),

        "native_analysis_page_count": (
            native_analysis_page_count
        ),

        "native_analysis_marker_count": (
            analysis_marker_count
        ),

        "native_table_count": (
            effective_table_count
        ),

        "has_native_analysis": (
            has_native_analysis
        ),

        "has_native_content": (
            has_native_content
        ),

        "ocr_required": (
            not has_native_content
        )

    }


def determine_pdf_ocr_reason(
    page,
    document_statistics,
    image_ratio
):
    """根据原生正文及图片特征判断页面 OCR 需求。"""

    native_text = page.get(
        "native_text",
        ""
    )

    native_length = (
        count_text_characters(
            native_text
        )
    )

    if is_disclaimer_text(native_text):
        return None

    if is_ending_text(native_text):
        return None

    if page.get("tables"):
        return None

    # 原生正文完整的研报不识别附属图表页面
    if document_statistics.get(
        "has_native_content"
    ):

        return None

    # 没有可靠原生正文的图片型页面需要识别
    if (
        native_length < MIN_PAGE_TEXT_LENGTH
        and image_ratio >= 0.1
    ):

        return "image_page_without_native_text"

    # 识别仅含少量原生文字的大面积扫描图片
    if (
        native_length < 120
        and image_ratio >= 0.5
    ):

        return "scanned_page_with_sparse_text"

    # 处理无法直接提取文字的非图片型页面
    if native_length == 0:

        return "page_without_extractable_text"

    return None


def merge_native_and_ocr_text(
    native_text,
    ocr_text
):
    """保留原生文字并补充 OCR 识别内容。"""

    native_text = normalize_text(
        native_text
    )

    ocr_text = normalize_text(
        ocr_text
    )

    if not native_text:
        return ocr_text

    if not ocr_text:
        return native_text

    native_compact = re.sub(
        r"\s+",
        "",
        native_text
    )

    ocr_compact = re.sub(
        r"\s+",
        "",
        ocr_text
    )

    if native_compact in ocr_compact:

        return ocr_text

    return (
        native_text
        + "\n\n"
        + ocr_text
    )


def apply_pdf_ocr(
    document,
    pages,
    document_statistics
):
    """仅对缺少有效原生文字的页面执行 OCR。"""

    for page in pages:

        index = (
            page["page_number"] - 1
        )

        if index >= len(document):
            continue

        pdf_page = document[index]

        image_ratio = (
            get_image_area_ratio(
                pdf_page
            )
        )

        page["image_area_ratio"] = (
            image_ratio
        )

        reason = determine_pdf_ocr_reason(

            page,

            document_statistics,

            image_ratio

        )

        if not reason:

            page["ocr_status"] = (
                "not_needed"
            )

            continue

        page["ocr_reason"] = reason

        try:

            ocr_text = recognize_pdf_page(

                document,

                index

            )

            ocr_text = normalize_text(
                ocr_text
            )

            if not ocr_text:

                page["ocr_status"] = (
                    "failed"
                )

                page["ocr_error"] = (
                    "OCR 未识别到文字"
                )

                continue

            page["ocr_text"] = ocr_text

            native_text = page.get(
                "native_text",
                ""
            )

            page["text"] = (
                merge_native_and_ocr_text(

                    native_text,

                    ocr_text

                )
            )

            page["ocr_status"] = (
                "recognized"
            )

            page["text_source"] = (

                "mixed"

                if native_text

                else "ocr"

            )

        except Exception as error:

            page["ocr_status"] = (
                "failed"
            )

            page["ocr_error"] = str(
                error
            )


def finalize_report(report):
    """汇总报告的页面数量及 OCR 执行状态。"""

    pages = report.get(
        "pages",
        []
    )

    report["page_count"] = len(
        pages
    )

    report["ocr_page_count"] = sum(

        page.get("ocr_status")
        == "recognized"

        for page in pages

    )

    report["ocr_failed_page_count"] = sum(

        page.get("ocr_status")
        == "failed"

        for page in pages

    )

    report["parse_issues"] = (
        unique_values(
            report.get(
                "parse_issues",
                []
            )
        )
    )

    return report


def parse_pdf(
    file_path,
    enable_ocr=True
):
    """解析本地 PDF 研报并按需识别扫描页面。"""

    file_path = Path(file_path)

    report = create_report(
        file_path,
        "pdf"
    )

    if not is_pdf_file(file_path):

        report["parse_issues"].append(
            "invalid_pdf_format"
        )

        if is_html_content(file_path):

            report["parse_issues"].append(
                "html_saved_as_pdf"
            )

        return finalize_report(
            report
        )

    # 优先提取完整的 PDF 原生文字和表格
    with pdfplumber.open(
        str(file_path)
    ) as document:

        pages = extract_native_pdf_pages(
            document
        )

        metadata = (
            document.metadata or {}
        )

        report["pdf_metadata"] = {
            str(key): str(value)
            for key, value in metadata.items()
            if value is not None
        }

    report["pages"] = pages

    document_statistics = (
        analyze_pdf_document(
            pages
        )
    )

    report["pdf_text_statistics"] = (
        document_statistics
    )

    report["ocr_enabled"] = bool(
        enable_ocr
    )

    # 整篇报告原生正文不足时才执行 OCR
    if (
        enable_ocr
        and document_statistics["ocr_required"]
    ):

        with fitz.open(
            str(file_path)
        ) as document:

            apply_pdf_ocr(

                document,

                pages,

                document_statistics

            )

    else:

        for page in pages:

            page["ocr_status"] = (
                "not_needed"
            )

    if any(
        page.get("page_error")
        for page in pages
    ):

        report["parse_issues"].append(
            "pdf_page_extraction_error"
        )

    return finalize_report(
        report
    )


def decode_html_content(raw_bytes):
    """使用常见字符编码读取本地 HTML 内容。"""

    if raw_bytes.startswith(
        (
            b"\xff\xfe",
            b"\xfe\xff"
        )
    ):

        return raw_bytes.decode(
            "utf-16"
        )

    encodings = (
        "utf-8-sig",
        "gb18030",
        "gbk",
        "big5"
    )

    # 优先使用 HTML 声明的字符编码
    encoding_match = re.search(

        rb"charset\s*=\s*"
        rb"[\"']?\s*([a-zA-Z0-9_-]+)",

        raw_bytes[:8192],

        re.IGNORECASE

    )

    if encoding_match:

        declared_encoding = (
            encoding_match.group(1)
            .decode("ascii")
        )

        encodings = (
            declared_encoding,
            *encodings
        )

    for encoding in dict.fromkeys(
        encodings
    ):

        try:

            return raw_bytes.decode(
                encoding
            )

        except (
            UnicodeDecodeError,
            LookupError
        ):

            continue

    raise UnicodeError(
        "无法识别 HTML 文件编码"
    )


def get_node_text(node):
    """提取节点中具有换行结构的文本。"""

    if node is None:
        return ""

    parts = []

    for value in node.xpath(".//text()"):

        text = str(value).strip()

        if text:
            parts.append(text)

    return normalize_text(
        "\n".join(parts)
    )


def first_xpath_text(root, expressions):
    """按优先级提取 XPath 对应的非空文本。"""

    for expression in expressions:

        values = root.xpath(
            expression
        )

        for value in values:

            if isinstance(
                value,
                etree._Element
            ):

                text = get_node_text(
                    value
                )

            else:

                text = normalize_text(
                    value
                )

            if text:
                return text

    return ""


def extract_html_metadata(root):
    """提取网页文章标题及发布时间。"""

    title_expressions = (

        '//*[@id="activity-name"]',

        '//*[contains(concat(" ", '
        'normalize-space(@class), " "), '
        '" NewsTit ")]//h1',

        '//*[contains(concat(" ", '
        'normalize-space(@class), " "), '
        '" new_tit ")]',

        '//meta[@property="og:title"]/@content',

        "//article//h1",

        "//h1",

        "//title"

    )

    date_expressions = (

        '//*[@id="publish_time"]',

        '//meta[@property="article:published_time"]'
        '/@content',

        "//time/@datetime",

        "//time"

    )

    title = first_xpath_text(

        root,

        title_expressions

    )

    publish_time = first_xpath_text(

        root,

        date_expressions

    )

    if not publish_time:

        full_text = get_node_text(
            root
        )

        match = re.search(

            r"(?:发布时间|发布日期|发表时间)"
            r"\s*[:：]?\s*"
            r"(\d{4}\s*[-./年]\s*"
            r"\d{1,2}\s*[-./月]\s*"
            r"\d{1,2}日?)",

            full_text

        )

        if match:

            publish_time = match.group(1)

    return {

        "title": title or None,

        "publish_time": (
            publish_time or None
        )

    }


def find_html_article_region(root):
    """定位常见研报正文容器。"""

    expressions = (

        '//*[@id="js_content"]',

        '//*[contains(concat(" ", '
        'normalize-space(@class), " "), '
        '" InfoCon ")]',

        '//*[@id="InfoCon"]',

        '//*[contains(concat(" ", '
        'normalize-space(@class), " "), '
        '" new_content ")]',

        '//*[@id="new_content"]',

        '//*[contains(concat(" ", '
        'normalize-space(@class), " "), '
        '" article-content ")]',

        '//*[contains(concat(" ", '
        'normalize-space(@class), " "), '
        '" article_content ")]',

        "//article"

    )

    for expression in expressions:

        nodes = root.xpath(
            expression
        )

        if not nodes:
            continue

        if expression == "//article":

            if len(nodes) != 1:
                continue

        region = max(

            nodes,

            key=lambda node: len(
                get_node_text(node)
            )

        )

        return region

    return None


def detect_html_error_page(
    title,
    text
):
    """识别本地保存的 HTTP 错误响应。"""

    title = str(
        title or ""
    ).strip()

    text = str(
        text or ""
    ).strip()

    pattern = (

        r"403(?: Forbidden)?|"

        r"404(?: Not Found)?|"

        r"502(?: Bad Gateway)?|"

        r"503(?: Service Unavailable)?|"

        r"Not Found|"

        r"Bad Gateway"

    )

    if re.fullmatch(

        pattern,

        title,

        re.IGNORECASE

    ):

        return True

    if len(text) <= 1500:

        if re.search(

            r"404 Not Found|"
            r"403 Forbidden|"
            r"502 Bad Gateway|"
            r"503 Service Unavailable|"
            r"您访问的页面不存在|"
            r"找不到文件或目录",

            text,

            re.IGNORECASE

        ):

            return True

    return False


def detect_anti_crawler_page(
    source,
    text
):
    """识别缺少研报内容的访问验证页面。"""

    markers = (

        "t3_ar_guard",

        "ant_stream_"

    )

    if not any(
        marker in source
        for marker in markers
    ):

        return False

    return (

        count_text_characters(text) < 500

        and count_analysis_markers(text) < 2

    )


def detect_iframe_shell(
    root,
    article_region
):
    """判断网页是否仅保留外部正文 iframe。"""

    if article_region is not None:

        if count_text_characters(

            get_node_text(article_region)

        ) >= MIN_HTML_TEXT_LENGTH:

            return False

    frames = root.xpath(

        '//iframe[@id="PandL" '
        'or @id="PandL2" '
        'or @id="PandL3"]'

    )

    if frames:

        return True

    iframes = root.xpath(
        "//iframe[@src]"
    )

    if not iframes:
        return False

    text = get_node_text(root)

    return (

        count_analysis_markers(text) < 2

        and count_text_characters(text) < 300

    )


def extract_html_tables(region):
    """提取 HTML 正文中的结构化表格。"""

    tables = []

    for table_node in region.xpath(
        ".//table"
    ):

        raw_table = []

        for row_node in table_node.xpath(
            ".//tr"
        ):

            cells = [

                get_node_text(cell)

                for cell in row_node.xpath(
                    "./th | ./td"
                )

            ]

            if cells:
                raw_table.append(cells)

        table = normalize_table(
            raw_table
        )

        if is_structured_table(table):

            tables.append(table)

    return tables


def remove_html_noise(root):
    """删除不属于正文的网页结构。"""

    expressions = (

        "//script",

        "//style",

        "//noscript",

        "//iframe",

        "//nav",

        "//footer",

        "//form",

        "//button",

        "//input",

        "//svg",

        "//canvas",

        "//template",

        '//*[@hidden]',

        '//*[@aria-hidden="true"]'

    )

    for expression in expressions:

        for node in root.xpath(
            expression
        ):

            parent = node.getparent()

            if parent is not None:

                parent.remove(node)


def remove_html_tables(region):
    """删除已经独立提取的 HTML 表格节点。"""

    for table in region.xpath(
        ".//table"
    ):

        parent = table.getparent()

        if parent is not None:

            parent.remove(table)


def find_raw_root(file_path):
    """确定允许读取本地图片的数据目录。"""

    file_path = Path(
        file_path
    ).resolve()

    for parent in file_path.parents:

        if parent.name.lower() == "raw":

            return parent

    return file_path.parent


def read_local_image(
    source,
    file_path
):
    """仅读取数据目录中的本地图片或内嵌图片。"""

    source = str(
        source or ""
    ).strip()

    if not source:
        return None

    # 读取 HTML 中内嵌的 Base64 图片
    if source.lower().startswith(
        "data:image/"
    ):

        header, separator, content = (
            source.partition(",")
        )

        if (
            not separator
            or ";base64" not in header.lower()
        ):

            return None

        if len(content) > MAX_LOCAL_IMAGE_BYTES * 2:

            return None

        image_bytes = base64.b64decode(
            content,
            validate=True
        )

        if len(image_bytes) > MAX_LOCAL_IMAGE_BYTES:

            return None

        return image_bytes

    # 不读取任何远程 URL
    parsed = urlsplit(source)

    if (
        parsed.scheme
        or parsed.netloc
        or source.startswith("//")
        or source.startswith("/")
        or source.startswith("\\")
    ):

        return None

    source_path = unquote(
        parsed.path
    )

    if not source_path:
        return None

    raw_root = find_raw_root(
        file_path
    )

    image_path = (

        Path(file_path).resolve().parent

        / source_path

    ).resolve()

    # 限制图片读取范围
    try:

        image_path.relative_to(
            raw_root
        )

    except ValueError:

        return None

    if not image_path.is_file():

        return None

    if (
        image_path.stat().st_size
        > MAX_LOCAL_IMAGE_BYTES
    ):

        return None

    return image_path.read_bytes()


def collect_html_image_sources(region):
    """收集正文图片的本地地址或内嵌数据。"""

    sources = []

    for node in region.xpath(
        ".//img"
    ):

        source = (

            node.get("data-src")

            or node.get("data-original")

            or node.get("src")

            or ""

        ).strip()

        if source:

            sources.append(source)

    return unique_values(
        sources
    )


def recognize_html_images(
    sources,
    file_path
):
    """识别网页中实际存在的本地图片。"""

    texts = []

    errors = []

    recognized_count = 0

    local_image_count = 0

    for index, source in enumerate(
        sources,
        start=1
    ):

        try:

            image_bytes = read_local_image(

                source,

                file_path

            )

            if not image_bytes:
                continue

            local_image_count += 1

            text = recognize_image(

                image_bytes,

                min_size=200

            )

            text = normalize_text(text)

            if text:

                texts.append(text)

                recognized_count += 1

        except Exception as error:

            errors.append({

                "image_index": index,

                "error": str(error)

            })

    return {

        "text": "\n\n".join(texts),

        "local_image_count": (
            local_image_count
        ),

        "recognized_count": (
            recognized_count
        ),

        "errors": errors

    }


def collect_attachment_count(region):
    """统计正文中的文档附件链接数量。"""

    count = 0

    for href in region.xpath(
        ".//a/@href"
    ):

        value = str(
            href or ""
        )

        try:

            path = urlsplit(
                value
            ).path

        except ValueError:

            continue

        if re.search(

            r"\.(?:pdf|docx?|xlsx?|zip|rar)$",

            path,

            re.IGNORECASE

        ):

            count += 1

    return count


def compose_html_text(
    title,
    publish_time,
    body_text
):
    """组合 HTML 标题、日期及正文内容。"""

    parts = []

    body_text = normalize_text(
        body_text
    )

    if title:

        if title not in body_text[:500]:

            parts.append(title)

    if publish_time:

        if publish_time not in body_text[:500]:

            parts.append(

                "发布时间："

                + publish_time

            )

    if body_text:

        parts.append(body_text)

    return normalize_text(

        "\n\n".join(parts)

    )


def parse_html(
    file_path,
    enable_ocr=True
):
    """解析本地 HTML 研报并按需识别本地图片。"""

    file_path = Path(
        file_path
    )

    report = create_report(

        file_path,

        "html"

    )

    source = decode_html_content(

        file_path.read_bytes()

    )

    # 禁止 HTML 解析器读取网络资源
    html_parser = html.HTMLParser(

        recover=True,

        no_network=True

    )

    root = html.fromstring(

        source,

        parser=html_parser

    )

    metadata = extract_html_metadata(
        root
    )

    title = metadata.get("title")

    publish_time = metadata.get(
        "publish_time"
    )

    article_region = (
        find_html_article_region(
            root
        )
    )

    has_article_region = (
        article_region is not None
    )

    iframe_shell = detect_iframe_shell(

        root,

        article_region

    )

    if article_region is None:

        body_nodes = root.xpath(
            "//body"
        )

        article_region = (

            body_nodes[0]

            if body_nodes

            else root

        )

    image_sources = (
        collect_html_image_sources(
            article_region
        )
    )

    attachment_count = (
        collect_attachment_count(
            article_region
        )
    )

    raw_body_text = get_node_text(
        article_region
    )

    remove_html_noise(root)

    tables = extract_html_tables(
        article_region
    )

    remove_html_tables(
        article_region
    )

    body_text = get_node_text(
        article_region
    )

    report.update({

        "html_metadata": metadata,

        "html_title": title,

        "html_publish_time": (
            publish_time
        ),

        "html_article_region": (
            has_article_region
        ),

        "html_body_text": body_text,

        "html_raw_body_text": (
            raw_body_text
        ),

        "html_image_count": len(
            image_sources
        ),

        "html_attachment_count": (
            attachment_count
        ),

        "ocr_enabled": bool(
            enable_ocr
        )

    })

    if detect_html_error_page(

        title,

        body_text

    ):

        report["parse_issues"].append(
            "http_error_page"
        )

    if detect_anti_crawler_page(

        source,

        body_text

    ):

        report["parse_issues"].append(
            "anti_crawler_page"
        )

    if iframe_shell:

        report["parse_issues"].append(
            "iframe_shell_only"
        )

    native_text = compose_html_text(

        title,

        publish_time,

        body_text

    )

    native_body_length = (
        count_text_characters(
            body_text
        )
    )

    native_analysis_count = (
        count_analysis_markers(
            body_text
        )
    )

    invalid_page = bool(

        set(report["parse_issues"])

        & {

            "http_error_page",

            "anti_crawler_page",

            "iframe_shell_only"

        }

    )

    ocr_status = "not_needed"

    ocr_error = None

    ocr_text = ""

    ocr_results = {

        "text": "",

        "local_image_count": 0,

        "recognized_count": 0,

        "errors": []

    }

    # 正文不足时尝试识别本地图片
    if (

        enable_ocr

        and not invalid_page

        and image_sources

        and not tables

        and native_body_length < 300

        and native_analysis_count < 4

    ):

        ocr_results = recognize_html_images(

            image_sources,

            file_path

        )

        ocr_text = ocr_results.get(
            "text",
            ""
        )

        if ocr_text:

            ocr_status = "recognized"

            body_text = (

                merge_native_and_ocr_text(

                    body_text,

                    ocr_text

                )

            )

        elif ocr_results["errors"]:

            ocr_status = "failed"

            ocr_error = "; ".join(

                item["error"]

                for item in ocr_results["errors"]

            )

            report["parse_issues"].append(
                "ocr_failed"
            )

    # 判断是否只有标题、图片占位或附件入口
    effective_body_length = (
        count_text_characters(
            body_text
        )
    )

    if title:

        effective_body_length -= (
            count_text_characters(title)
            if title in body_text
            else 0
        )

    if publish_time:

        effective_body_length -= (
            count_text_characters(publish_time)
            if publish_time in body_text
            else 0
        )

    effective_body_length = max(

        0,

        effective_body_length

    )

    has_missing_body = (

        not tables

        and effective_body_length < 50

    )

    if (

        image_sources

        and has_missing_body

        and not ocr_text

    ):

        report["parse_issues"].append(
            "image_only_html"
        )

    if (

        attachment_count > 0

        and has_missing_body

        and not ocr_text

    ):

        report["parse_issues"].append(
            "attachment_only_html"
        )

    if (

        has_missing_body

        and not invalid_page

    ):

        report["parse_issues"].append(
            "missing_report_body"
        )

    text = compose_html_text(

        title,

        publish_time,

        body_text

    )

    report["html_body_text"] = (
        body_text
    )

    report["ocr_results"] = (
        ocr_results
    )

    report["ocr_errors"] = (
        ocr_results["errors"]
    )

    report["pages"] = [

        {

            "page_number": 1,

            "text": text,

            "raw_text": raw_body_text,

            "native_text": native_text,

            "native_text_length": (
                count_text_characters(
                    native_text
                )
            ),

            "tables": tables,

            "text_source": (

                "mixed"

                if ocr_text

                else "native"

            ),

            "ocr_text": ocr_text,

            "ocr_status": ocr_status,

            "ocr_error": ocr_error,

            "ocr_reason": (

                "local_html_image"

                if ocr_status != "not_needed"

                else None

            )

        }

    ]

    return finalize_report(
        report
    )


def parse_report(
    file_path,
    enable_ocr=True
):
    """根据文件后缀选择研报解析方式。"""

    file_path = Path(
        file_path
    )

    if not file_path.is_file():

        raise FileNotFoundError(

            f"研报文件不存在：{file_path}"

        )

    suffix = file_path.suffix.lower()

    if suffix == ".pdf":

        return parse_pdf(

            file_path,

            enable_ocr=enable_ocr

        )

    if suffix in (
        ".html",
        ".htm"
    ):

        return parse_html(

            file_path,

            enable_ocr=enable_ocr

        )

    raise ValueError(

        f"不支持的文件类型：{suffix}"

    )


def save_json(
    data,
    output_path
):
    """将解析结果保存到 JSON 文件。"""

    output_path = Path(
        output_path
    )

    output_path.parent.mkdir(

        parents=True,

        exist_ok=True

    )

    with output_path.open(

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            data,

            f,

            ensure_ascii=False,

            indent=4

        )

    return output_path.resolve()


def print_parse_result(
    result,
    output_path
):
    """输出研报解析统计结果。"""

    print("研报解析完成")

    print(
        "文件名称：",
        result["filename"]
    )

    print(
        "文件类型：",
        result["file_type"]
    )

    print(
        "原始页数：",
        result["page_count"]
    )

    print(
        "OCR 成功页数：",
        result["ocr_page_count"]
    )

    print(
        "OCR 失败页数：",
        result["ocr_failed_page_count"]
    )

    print(
        "解析问题：",
        result["parse_issues"]
    )

    print(
        "保存位置：",
        output_path
    )


if __name__ == "__main__":

    import argparse

    argument_parser = (
        argparse.ArgumentParser(
            description="本地研报解析"
        )
    )

    argument_parser.add_argument(

        "file",

        help="原始研报文件路径"

    )

    argument_parser.add_argument(

        "--no-ocr",

        action="store_true",

        help="禁用 OCR 识别"

    )

    argument_parser.add_argument(

        "--output",

        default=None,

        help="JSON 输出路径"

    )

    args = argument_parser.parse_args()

    file_path = Path(
        args.file
    )

    result = parse_report(

        file_path,

        enable_ocr=not args.no_ocr

    )

    output_path = (

        Path(args.output)

        if args.output

        else (

            Path("data/parsed")

            / (

                file_path.stem

                + "__"

                + file_path.suffix.lower().lstrip(".")

                + ".json"

            )

        )

    )

    saved_path = save_json(

        result,

        output_path

    )

    print_parse_result(

        result,

        saved_path

    )
