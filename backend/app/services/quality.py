
import re
import math


INVALID_PARSE_ISSUES = {
    "invalid_pdf_format",
    "html_saved_as_pdf",
    "http_error_page",
    "anti_crawler_page",
    "iframe_shell_only"
}


MIN_EFFECTIVE_TEXT_LENGTH = 50

MIN_OCR_CHINESE_RATIO = 0.55

MAX_OCR_ENGLISH_RATIO = 0.45

MAX_OCR_REPLACEMENT_RATIO = 0.01

MIN_OCR_ANALYSIS_MARKERS = 3

MIN_OCR_ANALYSIS_SENTENCES = 2

MIN_NATIVE_ANALYSIS_LENGTH = 300

MIN_NATIVE_ANALYSIS_MARKERS = 4

MIN_NATIVE_ANALYSIS_SENTENCES = 3


ANALYSIS_MARKERS = (
    "基本面",
    "供需",
    "供应",
    "需求",
    "库存",
    "产量",
    "开工率",
    "成交量",
    "持仓",
    "现货",
    "期价",
    "价格",
    "基差",
    "升水",
    "贴水",
    "利润",
    "进口",
    "出口",
    "成本",
    "宏观",
    "通胀",
    "利率",
    "美联储",
    "经济",
    "政策",
    "资金",
    "市场",
    "期货",
    "股指",
    "支撑位",
    "压力位",
    "震荡",
    "上涨",
    "下跌",
    "偏强",
    "偏弱",
    "偏多",
    "偏空",
    "看多",
    "看空",
    "做多",
    "做空",
    "观望",
    "逢低",
    "逢高",
    "回调",
    "反弹",
    "减仓",
    "增仓",
    "止损",
    "套利",
    "操作建议",
    "交易策略",
    "策略建议",
    "参考策略",
    "日内观点",
    "中期观点",
    "核心逻辑",
    "后市展望"
)


NAVIGATION_MARKERS = (
    "关于中融",
    "公司介绍",
    "领导致辞",
    "信息公示",
    "分支机构",
    "公司动态",
    "诚聘英才",
    "联系我们",
    "会员登录",
    "用户登录",
    "忘记密码",
    "快速注册",
    "软件下载",
    "表格下载",
    "网上开户",
    "快速通道",
    "我们的业务",
    "模拟交易账户申请",
    "监控中心账单查询",
    "返回顶部",
    "华融融达微信",
    "华融融达微博",
    "场外期权报价",
    "CTP专栏",
    "适当性系统"
)


PLACEHOLDER_MARKERS = (
    "点击阅读完整版报告",
    "点击查看完整报告",
    "点击查看完整版",
    "点击阅读原文",
    "扫描二维码获取",
    "扫码查看完整报告",
    "扫描二维码查看",
    "更多投研资讯",
    "更多研究资讯",
    "关注该公众号",
    "本文由壹伴",
    "本文由“壹伴",
    "预览时标签不可点",
    "轻点两下取消赞",
    "轻点两下取消在看"
)


TABLE_DATA_MARKERS = (
    "品种",
    "合约",
    "短期",
    "中期",
    "日内",
    "策略",
    "核心逻辑",
    "收盘",
    "结算",
    "涨跌",
    "持仓",
    "成交",
    "库存",
    "价格",
    "基差",
    "供需",
    "产量",
    "需求",
    "供应",
    "单位",
    "开盘",
    "最高",
    "最低",
    "观点",
    "多空",
    "方向",
    "偏多",
    "偏空",
    "震荡"
)


DISCLAIMER_PATTERN = re.compile(
    r"本报告仅供|"
    r"本报告中的信息|"
    r"本报告所载|"
    r"不构成投资建议|"
    r"不构成任何投资建议|"
    r"投资有风险|"
    r"期市有风险|"
    r"入市需谨慎|"
    r"未经授权不得|"
    r"未经书面许可|"
    r"本公司不承担|"
    r"本公司对.*不承担|"
    r"版权归.*所有|"
    r"投资者应独立判断"
)


MARKET_SENTENCE_PATTERN = re.compile(
    r"预计|预期|判断|建议|"
    r"有望|或将|可能|仍将|"
    r"维持|继续|倾向于|关注|"
    r"上涨|下跌|增加|减少|"
    r"回升|回落|走强|走弱|"
    r"偏强|偏弱|偏多|偏空|"
    r"做多|做空|观望|"
    r"震荡|反弹|回调|"
    r"承压|支撑|宽松|紧张|"
    r"改善|恢复|下降|上升|"
    r"增长|放缓|收窄|扩大"
)


NON_RESEARCH_TITLE_PATTERN = re.compile(
    r"实盘交易大赛|"
    r"交易比赛报名|"
    r"交易大赛报名|"
    r"招聘公告|"
    r"招聘启事|"
    r"放假通知|"
    r"节假日安排|"
    r"系统维护通知|"
    r"系统升级通知|"
    r"开户指南|"
    r"软件下载指南|"
    r"客户满意度调查"
)


NON_RESEARCH_BODY_PATTERN = re.compile(
    r"参赛报名|"
    r"报名方式|"
    r"报名时间|"
    r"参赛账户|"
    r"参赛规则|"
    r"赛事服务|"
    r"奖项设置|"
    r"招聘岗位|"
    r"岗位要求|"
    r"投递简历|"
    r"维护时间|"
    r"开户流程"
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


def safe_float(value, default=0.0):
    """安全转换浮点数字段。"""

    try:

        result = float(value)

        if not math.isfinite(result):
            return default

        return result

    except (
        TypeError,
        ValueError,
        OverflowError
    ):
        return default


def unique_issues(issues):
    """去除重复异常标记。"""

    return list(
        dict.fromkeys(issues)
    )


def compact_text(text):
    """移除用于质量统计的空白字符。"""

    return re.sub(
        r"[\s\u200b\ufeff]+",
        "",
        str(text or "")
    )


def normalize_analysis_text(text):
    """统一用于市场分析特征匹配的文本格式。"""

    text = str(text or "")

    text = re.sub(
        r"(?<=[\u3400-\u9fff])"
        r"[ \t\u3000\u00a0]+"
        r"(?=[\u3400-\u9fff])",
        "",
        text
    )

    return text


def count_marker_hits(text, markers):
    """统计文本中出现的不同特征词数量。"""

    text = normalize_analysis_text(
        text
    )

    return sum(
        marker in text
        for marker in markers
    )


def count_content_characters(text):
    """统计中文、字母及数字字符数量。"""

    return len(
        re.findall(
            r"[\u3400-\u9fffA-Za-z0-9]",
            str(text or "")
        )
    )


def get_pages(report):
    """获取有效的页面数据列表。"""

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
    """获取页面清洗后的正文。"""

    if page.get("excluded"):
        return ""

    for field in (
        "cleaned_text",
        "text"
    ):

        value = page.get(field)

        if isinstance(value, str):
            return value

    return ""


def get_page_native_text(page):
    """获取页面未经 OCR 识别的原生文字。"""

    if page.get("excluded"):
        return ""

    native_text = page.get(
        "native_text"
    )

    if isinstance(native_text, str):
        return native_text

    # 兼容未单独保存原生文字的历史解析结果
    if page.get("ocr_status") != "recognized":

        return get_page_text(
            page
        )

    return ""


def get_page_ocr_text(page):
    """获取页面独立保存的 OCR 文字。"""

    if page.get("excluded"):
        return ""

    if page.get(
        "ocr_status"
    ) != "recognized":

        return ""

    ocr_text = page.get(
        "ocr_text"
    )

    if (
        isinstance(ocr_text, str)
        and ocr_text.strip()
    ):

        return ocr_text

    # 兼容仅保存合并文字的历史解析结果
    return get_page_text(page)


def get_report_text(
    cleaned,
    normalized
):
    """获取报告的有效正文。"""

    text = cleaned.get(
        "cleaned_text"
    )

    if isinstance(text, str):
        return text.strip()

    text = normalized.get(
        "cleaned_text"
    )

    if isinstance(text, str):
        return text.strip()

    return "\n\n".join(
        get_page_text(page)
        for page in get_pages(cleaned)
        if not page.get("excluded")
    ).strip()


def is_metadata_line(
    line,
    title="",
    institution=""
):
    """判断文本行是否仅包含报告元数据。"""

    line = str(
        line or ""
    ).strip()

    value = compact_text(line)

    if not value:
        return True

    if title and value == compact_text(title):
        return True

    if institution:

        institution_names = {

            compact_text(institution),

            compact_text(
                institution + "研究院"
            ),

            compact_text(
                institution + "研究所"
            ),

            compact_text(
                institution + "研究中心"
            ),

            compact_text(
                institution + "有限公司"
            )

        }

        if value in institution_names:
            return True

    if re.match(
        r"^(?:发布时间|发布日期|报告日期|"
        r"发表日期|浏览次数|点击次数|"
        r"阅读量|作者|编辑|审核|来源|"
        r"微信号|责任编辑|联系方式|"
        r"报告撰写人|从业资格号|"
        r"投资咨询号|投资咨询证号|"
        r"日期|联系电话|电子邮箱)"
        r"\s*[:：]",
        line
    ):
        return True

    if re.fullmatch(
        r"\d{4}\s*年\s*"
        r"\d{1,2}\s*月\s*"
        r"\d{1,2}\s*日?",
        line
    ):
        return True

    if re.fullmatch(
        r"\d{4}\s*[-./]\s*"
        r"\d{1,2}\s*[-./]\s*"
        r"\d{1,2}"
        r"(?:\s+\d{1,2}:\d{2}"
        r"(?::\d{2})?)?",
        line
    ):
        return True

    if re.fullmatch(
        r"[\d\s.,，。:：/\\\-]+",
        line
    ):
        return True

    if re.fullmatch(
        r"[\w.-]+\.(?:pdf|docx?|xlsx?)",
        line,
        re.IGNORECASE
    ):
        return True

    return False


def extract_effective_text(
    text,
    title="",
    institution=""
):
    """提取用于正文质量判断的有效文字。"""

    if not text:
        return ""

    text = normalize_analysis_text(
        text
    )

    effective_lines = []

    for raw_line in text.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        if is_metadata_line(
            line,
            title,
            institution
        ):
            continue

        if line in NAVIGATION_MARKERS:
            continue

        if line in PLACEHOLDER_MARKERS:
            continue

        if DISCLAIMER_PATTERN.search(line):
            continue

        line = re.sub(
            r"预览时标签不可点|"
            r"轻点两下取消赞|"
            r"轻点两下取消在看",
            "",
            line
        ).strip()

        if line:

            effective_lines.append(
                line
            )

    return "\n".join(
        effective_lines
    )


def is_effective_table(table):
    """判断表格是否包含实际研报数据。"""

    if not isinstance(table, list):
        return False

    valid_rows = []

    for row in table:

        if not isinstance(
            row,
            (list, tuple)
        ):
            continue

        cells = [

            str(cell).strip()

            for cell in row

            if cell is not None
            and str(cell).strip()

        ]

        if len(cells) >= 2:

            valid_rows.append(cells)

    if len(valid_rows) < 2:
        return False

    cells = [
        cell
        for row in valid_rows
        for cell in row
    ]

    table_text = "\n".join(
        cells
    )

    navigation_hits = count_marker_hits(
        table_text,
        NAVIGATION_MARKERS
    )

    if navigation_hits >= 3:
        return False

    data_hits = count_marker_hits(
        table_text,
        TABLE_DATA_MARKERS
    )

    numeric_cells = sum(

        bool(
            re.fullmatch(
                r"[-+−]?\d[\d,]*"
                r"(?:\.\d+)?"
                r"(?:%|％|元|吨|手|万)?",
                cell
            )
        )

        for cell in cells

    )

    analysis_hits = count_marker_hits(
        table_text,
        ANALYSIS_MARKERS
    )

    if data_hits >= 2:
        return True

    if (
        numeric_cells >= 3
        and data_hits >= 1
    ):
        return True

    if (
        analysis_hits >= 2
        and len(cells) >= 6
    ):
        return True

    return False


def count_effective_tables(report):
    """统计研报有效页面中的数据表格。"""

    table_count = 0

    for page in get_pages(report):

        if page.get("excluded"):
            continue

        for table in page.get(
            "tables"
        ) or []:

            if is_effective_table(table):

                table_count += 1

    return table_count


def count_analysis_sentences(text):
    """统计具有市场分析特征的语句数量。"""

    if not text:
        return 0

    text = normalize_analysis_text(
        text
    )

    sentences = re.split(
        r"[。！？；\n]+",
        text
    )

    count = 0

    for sentence in sentences:

        sentence = sentence.strip()

        if count_content_characters(
            sentence
        ) < 12:

            continue

        if DISCLAIMER_PATTERN.search(
            sentence
        ):

            continue

        if not MARKET_SENTENCE_PATTERN.search(
            sentence
        ):

            continue

        analysis_hits = count_marker_hits(
            sentence,
            ANALYSIS_MARKERS
        )

        if analysis_hits >= 1:

            count += 1

    return count


def is_non_research_article(
    title,
    text,
    analysis_sentences
):
    """识别与研报无关的通知及宣传文章。"""

    if not NON_RESEARCH_TITLE_PATTERN.search(
        title or ""
    ):

        return False

    body_hits = len(

        set(
            NON_RESEARCH_BODY_PATTERN.findall(
                text or ""
            )
        )

    )

    if body_hits >= 2:
        return True

    if analysis_sentences == 0:
        return True

    return False


def detect_error_page(
    text,
    title=""
):
    """识别本地保存的网络错误响应。"""

    title = str(
        title or ""
    ).strip()

    text = str(
        text or ""
    ).strip()

    error_pattern = (
        r"403(?: Forbidden)?|"
        r"404(?: Not Found)?|"
        r"502(?: Bad Gateway)?|"
        r"503(?: Service Unavailable)?|"
        r"Not Found|"
        r"Bad Gateway|"
        r"404\s*[-–]\s*"
        r"找不到文件或目录[。.]?"
    )

    if re.fullmatch(
        error_pattern,
        title,
        re.IGNORECASE
    ):

        return True

    if count_content_characters(
        text
    ) <= 500:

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


def detect_navigation_shell(
    text,
    analysis_sentences,
    effective_tables
):
    """识别只有网站导航和登录信息的网页。"""

    if effective_tables > 0:
        return False

    if analysis_sentences > 0:
        return False

    navigation_hits = count_marker_hits(
        text,
        NAVIGATION_MARKERS
    )

    has_login_marker = any(

        marker in text

        for marker in (
            "忘记密码",
            "会员登录",
            "用户登录",
            "快速注册"
        )

    )

    if (
        has_login_marker
        and navigation_hits >= 5
    ):

        return True

    if navigation_hits >= 8:

        return True

    return False


def detect_placeholder_article(
    text,
    effective_length,
    analysis_sentences,
    effective_tables
):
    """识别仅包含阅读提示或正文占位的文章。"""

    if effective_tables > 0:
        return False

    if analysis_sentences > 0:
        return False

    placeholder_hits = count_marker_hits(
        text,
        PLACEHOLDER_MARKERS
    )

    if (
        placeholder_hits >= 2
        and effective_length < 500
    ):

        return True

    if (
        placeholder_hits >= 1
        and effective_length < 100
    ):

        return True

    return False


def collect_parse_issues(
    cleaned,
    normalized
):
    """汇总解析过程中保留的异常标记。"""

    issues = []

    for report in (
        cleaned,
        normalized
    ):

        values = report.get(
            "parse_issues"
        ) or []

        if isinstance(values, list):

            issues.extend(

                value

                for value in values

                if isinstance(value, str)

            )

    return unique_issues(
        issues
    )


def collect_original_text(report):
    """获取清洗前保留的原始页面文字。"""

    texts = []

    for field in (
        "raw_report_text",
        "html_raw_body_text"
    ):

        value = report.get(
            field
        )

        if isinstance(value, str):

            texts.append(value)

    for page in get_pages(report):

        for field in (
            "raw_text",
            "native_text",
            "text"
        ):

            value = page.get(
                field
            )

            if isinstance(value, str):

                texts.append(value)

    return "\n".join(
        texts
    )


def calculate_character_statistics(text):
    """统计中文、英文及异常字符比例。"""

    compact = compact_text(
        text
    )

    chinese_count = len(
        re.findall(
            r"[\u3400-\u9fff]",
            compact
        )
    )

    english_count = len(
        re.findall(
            r"[A-Za-z]",
            compact
        )
    )

    digit_count = len(
        re.findall(
            r"[0-9]",
            compact
        )
    )

    replacement_count = compact.count(
        "\ufffd"
    )

    total_count = len(
        compact
    )

    language_count = (
        chinese_count
        + english_count
    )

    return {

        "character_count": total_count,

        "chinese_character_count": (
            chinese_count
        ),

        "english_character_count": (
            english_count
        ),

        "digit_count": digit_count,

        "replacement_character_count": (
            replacement_count
        ),

        "chinese_ratio": (

            round(
                chinese_count / language_count,
                4
            )

            if language_count

            else 0.0

        ),

        "english_ratio": (

            round(
                english_count / language_count,
                4
            )

            if language_count

            else 0.0

        ),

        "replacement_ratio": (

            round(
                replacement_count / total_count,
                4
            )

            if total_count

            else 0.0

        )

    }


def collect_native_text(report):
    """汇总未经过 OCR 的有效原生正文。"""

    texts = []

    for page in get_pages(report):

        text = get_page_native_text(
            page
        ).strip()

        if text:

            texts.append(text)

    return "\n\n".join(
        texts
    )


def collect_ocr_pages(report):
    """获取已识别且未被排除的 OCR 页面。"""

    return [

        page

        for page in get_pages(report)

        if (

            not page.get("excluded")

            and page.get("ocr_status")
            == "recognized"

        )

    ]


def collect_ocr_text(report):
    """汇总有效 OCR 页面中的识别文字。"""

    texts = []

    for page in collect_ocr_pages(
        report
    ):

        text = get_page_ocr_text(
            page
        ).strip()

        if text:

            texts.append(text)

    return "\n\n".join(
        texts
    )


def collect_ocr_failed_pages(report):
    """获取尚未成功识别的有效页面编号。"""

    return [

        page.get("page_number")

        for page in get_pages(report)

        if (

            not page.get("excluded")

            and page.get("ocr_status")
            == "failed"

        )

    ]


def calculate_ocr_text_ratio(report):
    """计算 OCR 正文在来源文字中的估算比例。"""

    native_length = count_content_characters(

        collect_native_text(
            report
        )

    )

    ocr_length = count_content_characters(

        collect_ocr_text(
            report
        )

    )

    total_length = (
        native_length
        + ocr_length
    )

    if total_length <= 0:
        return 0.0

    return round(

        ocr_length / total_length,

        4

    )


def build_native_metrics(
    cleaned,
    normalized
):
    """统计原生文字中的研究内容特征。"""

    native_text = collect_native_text(
        cleaned
    )

    title = normalized.get(
        "title"
    ) or ""

    institution = normalized.get(
        "institution"
    ) or ""

    effective_native_text = (
        extract_effective_text(

            native_text,

            title,

            institution

        )
    )

    native_length = (
        count_content_characters(
            effective_native_text
        )
    )

    analysis_hits = count_marker_hits(

        effective_native_text,

        ANALYSIS_MARKERS

    )

    analysis_sentences = (
        count_analysis_sentences(
            effective_native_text
        )
    )

    native_page_count = sum(

        count_content_characters(

            get_page_native_text(page)

        ) >= 50

        for page in get_pages(cleaned)

        if not page.get("excluded")

    )

    # 判断原生文字是否具备独立的市场分析内容
    has_sufficient_native_analysis = (

        native_length >= MIN_NATIVE_ANALYSIS_LENGTH

        and analysis_hits >= MIN_NATIVE_ANALYSIS_MARKERS

        and analysis_sentences >= MIN_NATIVE_ANALYSIS_SENTENCES

    )

    return {

        "native_effective_text_length": (
            native_length
        ),

        "native_analysis_marker_count": (
            analysis_hits
        ),

        "native_analysis_sentence_count": (
            analysis_sentences
        ),

        "native_text_page_count": (
            native_page_count
        ),

        "has_sufficient_native_analysis": (
            has_sufficient_native_analysis
        )

    }


def assess_ocr_page(page):
    """检查单个 OCR 页面的语言和正文特征。"""

    text = get_page_ocr_text(
        page
    )

    effective_text = (
        extract_effective_text(
            text
        )
    )

    statistics = (
        calculate_character_statistics(
            effective_text
        )
    )

    effective_length = (
        count_content_characters(
            effective_text
        )
    )

    analysis_hits = count_marker_hits(

        effective_text,

        ANALYSIS_MARKERS

    )

    analysis_sentences = (
        count_analysis_sentences(
            effective_text
        )
    )

    issues = []

    if effective_length == 0:

        issues.append(
            "ocr_empty_page"
        )

    elif (
        effective_length
        < MIN_EFFECTIVE_TEXT_LENGTH
    ):

        issues.append(
            "ocr_short_page"
        )

    if effective_length >= 100:

        if (
            statistics["chinese_ratio"]
            < MIN_OCR_CHINESE_RATIO
        ):

            issues.append(
                "ocr_low_chinese_ratio"
            )

        if (
            statistics["english_ratio"]
            > MAX_OCR_ENGLISH_RATIO
        ):

            issues.append(
                "ocr_high_english_ratio"
            )

    if (
        statistics["replacement_ratio"]
        > MAX_OCR_REPLACEMENT_RATIO
    ):

        issues.append(
            "ocr_excessive_replacement_characters"
        )

    native_text = (
        get_page_native_text(
            page
        )
    )

    native_analysis_sentences = (
        count_analysis_sentences(
            native_text
        )
    )

    # 记录可能包含独立研究内容的 OCR 页面
    contains_analysis = (

        analysis_hits >= MIN_OCR_ANALYSIS_MARKERS

        and analysis_sentences >= 1

    )

    return {

        "page_number": page.get(
            "page_number"
        ),

        "effective_text_length": (
            effective_length
        ),

        "analysis_marker_count": (
            analysis_hits
        ),

        "analysis_sentence_count": (
            analysis_sentences
        ),

        "native_text_length": (
            count_content_characters(
                native_text
            )
        ),

        "native_analysis_sentence_count": (
            native_analysis_sentences
        ),

        "contains_analysis": (
            contains_analysis
        ),

        "statistics": statistics,

        "issues": unique_issues(
            issues
        )

    }


def build_ocr_metrics(
    cleaned,
    normalized
):
    """汇总 OCR 识别结果及页面质量信息。"""

    ocr_pages = collect_ocr_pages(
        cleaned
    )

    ocr_text = collect_ocr_text(
        cleaned
    )

    title = normalized.get(
        "title"
    ) or ""

    institution = normalized.get(
        "institution"
    ) or ""

    effective_ocr_text = (
        extract_effective_text(

            ocr_text,

            title,

            institution

        )
    )

    statistics = (
        calculate_character_statistics(
            effective_ocr_text
        )
    )

    page_results = [

        assess_ocr_page(page)

        for page in ocr_pages

    ]

    suspicious_pages = [

        result["page_number"]

        for result in page_results

        if result["issues"]

    ]

    suspicious_analysis_pages = [

        result["page_number"]

        for result in page_results

        if (

            result["issues"]

            and result["contains_analysis"]

            and result[
                "native_analysis_sentence_count"
            ] == 0

        )

    ]

    ocr_failed_pages = (
        collect_ocr_failed_pages(
            cleaned
        )
    )

    return {

        "ocr_page_count": len(
            ocr_pages
        ),

        "ocr_failed_page_count": len(
            ocr_failed_pages
        ),

        "ocr_failed_pages": (
            ocr_failed_pages
        ),

        "ocr_effective_text_length": (
            count_content_characters(
                effective_ocr_text
            )
        ),

        "ocr_text_ratio": (
            calculate_ocr_text_ratio(
                cleaned
            )
        ),

        "ocr_chinese_ratio": (
            statistics["chinese_ratio"]
        ),

        "ocr_english_ratio": (
            statistics["english_ratio"]
        ),

        "ocr_replacement_ratio": (
            statistics["replacement_ratio"]
        ),

        "ocr_analysis_marker_count": (
            count_marker_hits(

                effective_ocr_text,

                ANALYSIS_MARKERS

            )
        ),

        "ocr_analysis_sentence_count": (
            count_analysis_sentences(
                effective_ocr_text
            )
        ),

        "ocr_suspicious_page_count": len(
            suspicious_pages
        ),

        "ocr_suspicious_pages": (
            suspicious_pages
        ),

        "ocr_suspicious_analysis_pages": (
            suspicious_analysis_pages
        ),

        "ocr_page_quality": (
            page_results
        )

    }


def determine_document_content_mode(
    metrics
):
    """根据文字来源判断研报正文的主要构成。"""

    ocr_page_count = safe_int(

        metrics.get(
            "ocr_page_count"
        )

    )

    ocr_failed_count = safe_int(

        metrics.get(
            "ocr_failed_page_count"
        )

    )

    has_native_analysis = bool(

        metrics.get(
            "has_sufficient_native_analysis"
        )

    )

    native_length = safe_int(

        metrics.get(
            "native_effective_text_length"
        )

    )

    if (
        ocr_page_count == 0
        and ocr_failed_count == 0
    ):

        return "native_only"

    if has_native_analysis:

        return "native_dominant"

    if (
        native_length == 0
        and ocr_page_count > 0
    ):

        return "ocr_only"

    return "ocr_dependent"


def assess_ocr_quality(metrics):
    """根据正文来源判断 OCR 质量问题。"""

    ocr_page_count = safe_int(

        metrics.get(
            "ocr_page_count"
        )

    )

    if ocr_page_count == 0:
        return []

    issues = []

    ocr_length = safe_int(

        metrics.get(
            "ocr_effective_text_length"
        )

    )

    chinese_ratio = safe_float(

        metrics.get(
            "ocr_chinese_ratio"
        )

    )

    english_ratio = safe_float(

        metrics.get(
            "ocr_english_ratio"
        )

    )

    replacement_ratio = safe_float(

        metrics.get(
            "ocr_replacement_ratio"
        )

    )

    analysis_hits = safe_int(

        metrics.get(
            "ocr_analysis_marker_count"
        )

    )

    analysis_sentences = safe_int(

        metrics.get(
            "ocr_analysis_sentence_count"
        )

    )

    suspicious_page_count = safe_int(

        metrics.get(
            "ocr_suspicious_page_count"
        )

    )

    content_mode = (
        determine_document_content_mode(
            metrics
        )
    )

    # 原生正文完整时不因附属图表质量直接降级
    if content_mode == "native_dominant":

        if metrics.get(
            "ocr_suspicious_analysis_pages"
        ):

            issues.append(
                "ocr_suspicious_analysis_pages"
            )

        if (
            replacement_ratio
            > MAX_OCR_REPLACEMENT_RATIO

            and analysis_sentences >= 1
        ):

            issues.append(
                "ocr_excessive_replacement_characters"
            )

        return unique_issues(
            issues
        )

    # 对依赖 OCR 的报告执行完整质量检查
    if (
        ocr_length
        < MIN_EFFECTIVE_TEXT_LENGTH
    ):

        issues.append(
            "ocr_insufficient_text"
        )

    if ocr_length >= 100:

        if (
            chinese_ratio
            < MIN_OCR_CHINESE_RATIO
        ):

            issues.append(
                "ocr_low_chinese_ratio"
            )

        if (
            english_ratio
            > MAX_OCR_ENGLISH_RATIO
        ):

            issues.append(
                "ocr_high_english_ratio"
            )

    if (
        replacement_ratio
        > MAX_OCR_REPLACEMENT_RATIO
    ):

        issues.append(
            "ocr_excessive_replacement_characters"
        )

    if (
        analysis_hits
        < MIN_OCR_ANALYSIS_MARKERS
    ):

        issues.append(
            "ocr_insufficient_analysis_markers"
        )

    if (
        analysis_sentences
        < MIN_OCR_ANALYSIS_SENTENCES
    ):

        issues.append(
            "ocr_insufficient_analysis_sentences"
        )

    if suspicious_page_count > 0:

        issues.append(
            "ocr_suspicious_pages"
        )

    return unique_issues(
        issues
    )


def build_quality_metrics(
    cleaned,
    normalized
):
    """统计正文、表格及文字来源的质量特征。"""

    text = get_report_text(

        cleaned,

        normalized

    )

    title = str(

        normalized.get("title")

        or ""

    )

    institution = str(

        normalized.get("institution")

        or ""

    )

    file_type = str(

        normalized.get("file_type")

        or cleaned.get("file_type")

        or ""

    ).lower()

    html_body_text = cleaned.get(
        "html_body_text"
    )

    # HTML 优先检查独立提取的文章主体
    if (

        file_type in ("html", "htm")

        and isinstance(
            html_body_text,
            str
        )

    ):

        body_text = html_body_text

    else:

        body_text = text

    effective_text = (
        extract_effective_text(

            body_text,

            title,

            institution

        )
    )

    effective_length = (
        count_content_characters(
            effective_text
        )
    )

    effective_tables = (
        count_effective_tables(
            cleaned
        )
    )

    analysis_hits = count_marker_hits(

        effective_text,

        ANALYSIS_MARKERS

    )

    analysis_sentences = (
        count_analysis_sentences(
            effective_text
        )
    )

    original_text = (

        text

        + "\n"

        + collect_original_text(
            cleaned
        )

    )

    navigation_hits = count_marker_hits(

        original_text,

        NAVIGATION_MARKERS

    )

    placeholder_hits = count_marker_hits(

        original_text,

        PLACEHOLDER_MARKERS

    )

    metrics = {

        "text_length": len(text),

        "effective_text_length": (
            effective_length
        ),

        "effective_table_count": (
            effective_tables
        ),

        "analysis_marker_count": (
            analysis_hits
        ),

        "analysis_sentence_count": (
            analysis_sentences
        ),

        "navigation_marker_count": (
            navigation_hits
        ),

        "placeholder_marker_count": (
            placeholder_hits
        )

    }

    metrics.update(

        build_native_metrics(

            cleaned,

            normalized

        )

    )

    metrics.update(

        build_ocr_metrics(

            cleaned,

            normalized

        )

    )

    metrics["document_content_mode"] = (

        determine_document_content_mode(
            metrics
        )

    )

    return metrics


def build_quality_warnings(
    cleaned,
    normalized,
    metrics
):
    """生成不直接影响质量状态的辅助警告。"""

    warnings = []

    content_mode = metrics.get(
        "document_content_mode"
    )

    if content_mode == "native_dominant":

        if metrics.get(
            "ocr_suspicious_page_count",
            0
        ) > 0:

            warnings.append(
                "supplementary_ocr_pages_need_review"
            )

        if metrics.get(
            "ocr_failed_page_count",
            0
        ) > 0:

            warnings.append(
                "supplementary_ocr_recognition_failed"
            )

    if normalized.get(
        "date_conflict"
    ):

        warnings.append(
            "report_date_directory_conflict"
        )

    if normalized.get(
        "title_source"
    ) == "ocr_text":

        warnings.append(
            "title_from_ocr"
        )

    if not normalized.get(
        "title"
    ):

        warnings.append(
            "missing_title"
        )

    return unique_issues(
        warnings
    )


def assess_quality(
    cleaned: dict,
    normalized: dict,
    metrics=None
):
    """根据正文、表格和元数据判断研报质量。"""

    text = get_report_text(

        cleaned,

        normalized

    )

    title = str(

        normalized.get("title")

        or ""

    )

    file_type = str(

        normalized.get("file_type")

        or cleaned.get("file_type")

        or ""

    ).lower()

    parse_issues = collect_parse_issues(

        cleaned,

        normalized

    )

    if metrics is None:

        metrics = build_quality_metrics(

            cleaned,

            normalized

        )

    effective_length = metrics[
        "effective_text_length"
    ]

    effective_tables = metrics[
        "effective_table_count"
    ]

    analysis_hits = metrics[
        "analysis_marker_count"
    ]

    analysis_sentences = metrics[
        "analysis_sentence_count"
    ]

    content_mode = metrics[
        "document_content_mode"
    ]

    has_native_analysis = bool(

        metrics.get(
            "has_sufficient_native_analysis"
        )

    )

    valid_page_count = safe_int(

        normalized.get(

            "valid_page_count",

            cleaned.get(
                "valid_page_count",
                0
            )

        )

    )

    ocr_failed_pages = max(

        safe_int(

            metrics.get(
                "ocr_failed_page_count"
            )

        ),

        safe_int(

            normalized.get(

                "ocr_failed_page_count",

                cleaned.get(
                    "ocr_failed_page_count",
                    0
                )

            )

        )

    )

    issues = []

    # 排除无法作为研报使用的原始文件
    invalid_issues = [

        issue

        for issue in parse_issues

        if issue in INVALID_PARSE_ISSUES

    ]

    if invalid_issues:

        return (

            "QUALITY_FAILED",

            unique_issues(
                invalid_issues
            )

        )

    # 检查网络错误页面
    if detect_error_page(

        text,

        title

    ):

        return (

            "QUALITY_FAILED",

            ["http_error_page"]

        )

    # 检查与研报无关的通知及宣传内容
    if is_non_research_article(

        title,

        text,

        analysis_sentences

    ):

        return (

            "QUALITY_FAILED",

            ["non_research_article"]

        )

    # 检查 HTML 正文缺失及网页模板问题
    if file_type in (
        "html",
        "htm"
    ):

        original_text = (

            text

            + "\n"

            + collect_original_text(
                cleaned
            )

        )

        if (

            "attachment_only_html" in parse_issues

            and effective_tables == 0

            and effective_length < 50

        ):

            return (

                "QUALITY_FAILED",

                ["attachment_only_html"]

            )

        if (

            "image_only_html" in parse_issues

            and effective_tables == 0

            and effective_length < 50

            and metrics.get(
                "ocr_page_count",
                0
            ) == 0

        ):

            if (

                "ocr_failed" in parse_issues

                or ocr_failed_pages > 0

            ):

                return (

                    "PARTIAL",

                    ["ocr_recognition_failed"]

                )

            return (

                "QUALITY_FAILED",

                unique_issues([

                    issue

                    for issue in parse_issues

                    if issue in {

                        "image_only_html",

                        "missing_report_body"

                    }

                ])

            )

        if (

            "missing_report_body" in parse_issues

            and effective_tables == 0

            and effective_length == 0

        ):

            missing_issues = [

                issue

                for issue in parse_issues

                if issue in {

                    "missing_report_body",

                    "image_only_html",

                    "ocr_failed"

                }

            ]

            if "ocr_failed" in missing_issues:

                return (

                    "PARTIAL",

                    unique_issues(
                        missing_issues
                    )

                )

            return (

                "QUALITY_FAILED",

                unique_issues(
                    missing_issues
                )

            )

        if detect_navigation_shell(

            original_text,

            analysis_sentences,

            effective_tables

        ):

            return (

                "QUALITY_FAILED",

                ["navigation_shell_only"]

            )

        if detect_placeholder_article(

            original_text,

            effective_length,

            analysis_sentences,

            effective_tables

        ):

            return (

                "QUALITY_FAILED",

                ["placeholder_article"]

            )

    # 保留 OCR 识别失败文件的复核入口
    if (

        ocr_failed_pages > 0

        and effective_length
        < MIN_EFFECTIVE_TEXT_LENGTH

        and effective_tables == 0

    ):

        return (

            "PARTIAL",

            ["ocr_recognition_failed"]

        )

    # 检查是否完全缺少有效内容
    if (

        not text

        and effective_tables == 0

    ):

        return (

            "EMPTY_CONTENT",

            ["empty_content"]

        )

    if (

        effective_length == 0

        and effective_tables == 0

    ):

        return (

            "QUALITY_FAILED",

            ["missing_effective_body"]

        )

    # 检查短篇研报是否保留分析内容
    if (

        effective_length
        < MIN_EFFECTIVE_TEXT_LENGTH

        and effective_tables == 0

    ):

        if metrics.get(
            "ocr_page_count",
            0
        ) > 0:

            issues.append(
                "ocr_insufficient_text"
            )

        elif (

            analysis_hits >= 2

            and analysis_sentences >= 1

        ):

            issues.append(
                "short_analysis_text"
            )

        else:

            return (

                "QUALITY_FAILED",

                ["text_too_short"]

            )

    # 检查 HTML 正文的市场研究特征
    if (

        file_type in ("html", "htm")

        and effective_tables == 0

    ):

        if (

            effective_length < 300

            and analysis_sentences == 0

        ):

            issues.append(
                "suspected_missing_report_body"
            )

        elif (

            analysis_hits == 0

            and effective_length < 1000

        ):

            issues.append(
                "insufficient_analysis_content"
            )

        if (

            metrics[
                "navigation_marker_count"
            ] >= 5

            and analysis_sentences < 2

        ):

            issues.append(
                "suspected_navigation_content"
            )

    # 检查 OCR 识别文字的质量
    issues.extend(

        assess_ocr_quality(
            metrics
        )

    )

    # 对主要依赖 OCR 的报告保留识别失败标记
    if ocr_failed_pages > 0:

        if not has_native_analysis:

            issues.append(
                "ocr_page_recognition_failed"
            )

    if "ocr_failed" in parse_issues:

        if content_mode != "native_dominant":

            issues.append(
                "ocr_recognition_failed"
            )

    # 页面解析异常可能造成正文或表格遗漏
    if "pdf_page_extraction_error" in parse_issues:

        issues.append(
            "pdf_page_extraction_error"
        )

    # 检查有效页面数量
    if valid_page_count <= 0:

        issues.append(
            "no_valid_page"
        )

    # 检查标准化必填元数据
    for field in (

        "institution",

        "report_date"

    ):

        if not normalized.get(
            field
        ):

            issues.append(
                f"missing_{field}"
            )

    missing_fields = normalized.get(
        "missing_fields"
    ) or []

    if not normalized.get(
        "metadata_complete",
        True
    ):

        for field in missing_fields:

            if field in {

                "institution",

                "report_date"

            }:

                issues.append(
                    f"missing_{field}"
                )

    issues = unique_issues(
        issues
    )

    if issues:

        return (

            "PARTIAL",

            issues

        )

    return "SUCCESS", []


def evaluate_report(
    cleaned: dict,
    normalized: dict
):
    """生成完整的研报质量检查结果。"""

    metrics = build_quality_metrics(

        cleaned,

        normalized

    )

    status, issues = assess_quality(

        cleaned,

        normalized,

        metrics=metrics

    )

    warnings = build_quality_warnings(

        cleaned,

        normalized,

        metrics

    )

    return {

        "status": status,

        "issues": issues,

        "warnings": warnings,

        "metrics": metrics

    }
