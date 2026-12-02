
import json
import re

from pathlib import Path


DISCLAIMER_TITLES = (
    "免责声明",
    "免责申明",
    "免责条款",
    "免责说明",
    "作者声明",
    "分析师声明",
    "风险声明",
    "法律声明",
    "重要声明",
    "特别声明",
    "业务资格和免责声明"
)


DISCLAIMER_MARKERS = (
    "本报告仅供",
    "本报告中的信息",
    "本报告所载",
    "本报告所包含",
    "本报告版权",
    "本报告著作权",
    "本报告仅代表",
    "本报告信息均来源",
    "不构成投资建议",
    "不构成任何投资建议",
    "不构成对任何人的投资建议",
    "不构成任何投资依据",
    "不作为投资依据",
    "不承担任何责任",
    "不承担法律责任",
    "投资者应独立判断",
    "未经书面许可",
    "未经本公司许可",
    "未经授权",
    "版权所有",
    "版权归",
    "保留一切权利",
    "保留所有权利",
    "信息的准确性",
    "信息的完整性",
    "准确性和完整性",
    "准确性、完整性",
    "投资有风险",
    "期市有风险",
    "入市需谨慎"
)


RESEARCH_MARKERS = (
    "品种：",
    "品种:",
    "日内观点",
    "中期观点",
    "短期观点",
    "每日观点",
    "核心逻辑",
    "参考策略",
    "策略建议",
    "操作建议",
    "交易策略",
    "行情分析",
    "市场分析",
    "供需分析",
    "后市展望",
    "基本面",
    "影响因素总结",
    "指数判断",
    "逻辑跟踪"
)


DIRECTION_MARKERS = (
    "偏多",
    "偏空",
    "看多",
    "看空",
    "做多",
    "做空",
    "逢低",
    "逢高",
    "震荡偏强",
    "震荡偏弱",
    "多单持有",
    "空单持有",
    "预计上涨",
    "预计下跌",
    "建议观望"
)


NAVIGATION_LINES = {
    "首页",
    "网站首页",
    "公司介绍",
    "领导致辞",
    "信息公示",
    "分支机构",
    "子公司",
    "公司动态",
    "诚聘英才",
    "联系我们",
    "会员登录",
    "用户登录",
    "会员注册",
    "登录",
    "注册",
    "快速注册",
    "快速注册>",
    "忘记密码",
    "忘记密码？",
    "返回顶部",
    "返回首页",
    "返回",
    "关闭窗口",
    "软件下载",
    "表格下载",
    "网上开户",
    "在线开户",
    "我们的业务",
    "快速通道",
    "华融融达微信",
    "华融融达微博",
    "适当性系统",
    "场外期权报价",
    "CTP专栏",
    "模拟交易账户申请",
    "监控中心账单查询",
    "微信",
    "微博",
    "APP",
    "分享：",
    "分享:"
}


ENDING_MESSAGES = (
    "谢谢",
    "谢谢观看",
    "谢谢聆听",
    "谢谢大家",
    "感谢观看",
    "感谢聆听",
    "感谢关注",
    "感谢您的观看",
    "感谢您的聆听",
    "感谢您的关注",
    "thankyou",
    "thanks",
    "thanksforwatching",
    "thanksforlistening"
)


def unique_values(values):
    """去除重复值并保持原有顺序。"""

    return list(
        dict.fromkeys(values)
    )


def compact_text(text):
    """移除用于文本特征比较的空白字符。"""

    return re.sub(
        r"[\s\u200b\ufeff]+",
        "",
        str(text or "")
    )


def count_marker_hits(text, markers):
    """统计文本中出现的不同特征词数量。"""

    text = compact_text(text)

    return sum(
        marker in text
        for marker in markers
    )


def count_content_characters(text):
    """统计中文、字母及数字字符数量。"""

    return len(
        re.findall(
            r"[\u3400-\u9fffA-Za-z0-9]",
            text or ""
        )
    )


def clean_text(text: str) -> str:
    """清洗正文中的页眉、页脚及异常空白字符。"""

    if not text:
        return ""

    text = str(text)

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")
    text = text.replace("\u00ad", "")

    text = re.sub(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",
        "",
        text
    )

    patterns = [
        r"(?m)^投资咨询业务资格：证监许可[^\n]*$",
        r"(?m)^策略参考[ \t]*$",
        r"(?m)^专业研究[·•]创造价值[^\n]*$",
        r"(?m)^请务必阅读文末免责条款[ \t]*$",
        r"(?m)^请务必阅读正文之后的免责声明[ \t]*$",
        r"(?m)^请务必阅读正文后的免责声明[ \t]*$",
        r"(?m)^请务必阅读最后一页免责声明[ \t]*$",
        r"(?m)^仅供参考，不构成投资建议[ \t]*$",
        r"(?m)^[ \t]*<\s*END\s*>[ \t]*$"
    ]

    for pattern in patterns:

        text = re.sub(
            pattern,
            "",
            text
        )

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


def clean_ocr_text(text: str) -> str:
    """清洗 OCR 识别产生的异常空白及控制字符。"""

    if not text:
        return ""

    text = clean_text(text)

    # 合并同一行内中文字符之间的空格
    text = re.sub(
        r"(?<=[\u3400-\u9fff])"
        r"[ \t\u3000\u00a0]+"
        r"(?=[\u3400-\u9fff])",
        "",
        text
    )

    # 清除中文标点符号之前的空格
    text = re.sub(
        r"[ \t]+(?=[，。；：！？、）》】])",
        "",
        text
    )

    # 清除中文左括号之后的空格
    text = re.sub(
        r"(?<=[（《【])[ \t]+",
        "",
        text
    )

    # 合并数值与百分号之间的空格
    text = re.sub(
        r"(?<=\d)[ \t]+(?=[%％])",
        "",
        text
    )

    # 清除小数点两侧的异常空格
    text = re.sub(
        r"(?<=\d)[ \t]+\.(?=\d)",
        ".",
        text
    )

    text = re.sub(
        r"(?<=\d\.)[ \t]+(?=\d)",
        "",
        text
    )

    return clean_text(text)


def clean_wechat_text(text: str) -> str:
    """清除微信公众号文章中的界面文字。"""

    if not text:
        return ""

    footer_pattern = (
        r"(?m)^预览时标签不可点[ \t]*$"
    )

    footer_match = re.search(
        footer_pattern,
        text
    )

    if footer_match:

        text = text[:footer_match.start()]

    account_pattern = (
        r"(?m)^微信号[ \t]*\n+"
        r"[^\n]+\n+"
        r"功能介绍[ \t]*\n+"
        r"[^\n]+"
    )

    text = re.sub(
        account_pattern,
        "",
        text
    )

    interface_patterns = [
        r"(?m)^微信扫一扫[ \t]*$",
        r"(?m)^微信扫一扫关注该公众号[ \t]*$",
        r"(?m)^关注该公众号[ \t]*$",
        r"(?m)^继续滑动看下一个[ \t]*$",
        r"(?m)^向上滑动看下一个[ \t]*$",
        r"(?m)^轻点两下取消赞[ \t]*$",
        r"(?m)^轻点两下取消在看[ \t]*$",
        r"(?m)^，轻点两下取消赞[ \t]*$",
        r"(?m)^，轻点两下取消在看[ \t]*$",
        r"(?m)^微信号[ \t]*$",
        r"(?m)^功能介绍[ \t]*$",
        r"(?m)^阅读原文[ \t]*$",
        r"(?m)^已关注[ \t]*$",
        r"(?m)^取消关注[ \t]*$",
        r"(?m)^分享[ \t]*$",
        r"(?m)^收藏[ \t]*$",
        r"(?m)^点赞[ \t]*$",
        r"(?m)^在看[ \t]*$",
        r"(?m)^留言[ \t]*$"
    ]

    for pattern in interface_patterns:

        text = re.sub(
            pattern,
            "",
            text
        )

    return clean_text(text)


def clean_navigation_text(text: str) -> str:
    """清除网站导航及登录注册信息。"""

    if not text:
        return ""

    lines = []

    for line in text.splitlines():

        value = line.strip()

        if value in NAVIGATION_LINES:
            continue

        if re.match(
            r"^忘记密码请联系",
            value
        ):
            continue

        lines.append(value)

    return clean_text(
        "\n".join(lines)
    )


def is_disclaimer_heading(line):
    """判断文本行是否为独立的免责声明标题。"""

    line = compact_text(line)

    line = re.sub(
        r"^[一二三四五六七八九十\d]+[、.．]",
        "",
        line
    )

    line = line.strip(
        "【】[]（）():："
    )

    return line in DISCLAIMER_TITLES


def is_footer_reminder(line):
    """识别提示阅读免责声明的常规页脚。"""

    line = compact_text(line)

    patterns = (
        r"^请务必阅读.*免责",
        r"^请仔细阅读.*免责",
        r"^请阅读.*免责",
        r"^敬请参阅.*免责",
        r"^请参阅.*免责",
        r"^详见.*免责"
    )

    return any(
        re.search(pattern, line)
        for pattern in patterns
    )


def remove_footer_reminders(text):
    """删除正文中的重复免责声明阅读提示。"""

    if not text:
        return ""

    lines = []

    for line in text.splitlines():

        if is_footer_reminder(line):
            continue

        lines.append(line)

    return clean_text(
        "\n".join(lines)
    )


def contains_research_content(text):
    """判断文本中是否保留实际市场研究内容。"""

    if not text:
        return False

    research_hits = count_marker_hits(
        text,
        RESEARCH_MARKERS
    )

    direction_hits = count_marker_hits(
        text,
        DIRECTION_MARKERS
    )

    if (
        research_hits >= 2
        and count_content_characters(text) >= 80
    ):
        return True

    if (
        research_hits >= 1
        and direction_hits >= 1
    ):
        return True

    if direction_hits >= 2:
        return True

    return False


def is_disclaimer_section(text):
    """根据免责声明标题和法律声明用语识别声明文本。"""

    if not text:
        return False

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    heading_exists = any(
        is_disclaimer_heading(line)
        for line in lines
    )

    disclaimer_hits = count_marker_hits(
        text,
        DISCLAIMER_MARKERS
    )

    if (
        heading_exists
        and disclaimer_hits >= 1
    ):
        return True

    if disclaimer_hits >= 3:
        return True

    return False


def strip_trailing_disclaimer(text):
    """删除位于正文末尾的独立免责声明内容。"""

    if not text:
        return ""

    lines = text.splitlines()

    for index, line in enumerate(lines):

        if not is_disclaimer_heading(line):
            continue

        prefix = "\n".join(
            lines[:index]
        ).strip()

        suffix = "\n".join(
            lines[index:]
        ).strip()

        if not is_disclaimer_section(
            suffix
        ):
            continue

        if contains_research_content(
            suffix
        ):
            continue

        return clean_text(prefix)

    return clean_text(text)


def clean_html_text(
    text: str,
    article_region: bool = False
) -> str:
    """清洗本地 HTML 研报正文。"""

    if not text:
        return ""

    text = clean_text(text)

    date_pattern = (
        r"(?m)^发布时间\s*[:：]\s*"
        r"\d{4}\s*[-./年]\s*"
        r"\d{1,2}\s*[-./月]\s*"
        r"\d{1,2}\s*日?"
        r"(?:[ \t]+\d{1,2}:\d{2}"
        r"(?::\d{2})?)?[ \t]*$"
    )

    date_match = re.search(
        date_pattern,
        text
    )

    # 根据发布时间定位非结构化网页的文章起点
    if date_match and not article_region:

        prefix = text[:date_match.start()]

        previous_lines = [
            line.strip()
            for line in prefix.splitlines()
            if line.strip()
        ]

        if previous_lines:

            title = previous_lines[-1]

            text = (
                title
                + "\n"
                + text[date_match.start():]
            )

    text = clean_wechat_text(text)

    if not article_region:

        text = clean_navigation_text(
            text
        )

    text = remove_footer_reminders(
        text
    )

    text = strip_trailing_disclaimer(
        text
    )

    footer_pattern = (
        r"(?im)^(?:上一篇\s*[:：]|"
        r"下一篇\s*[:：]|"
        r"Copyright\s*©)"
    )

    footer_match = re.search(
        footer_pattern,
        text
    )

    if footer_match:

        text = text[:footer_match.start()]

    text = re.sub(
        r"\[freemarker标签异常[^\]]*\]",
        "",
        text,
        flags=re.IGNORECASE
    )

    return clean_text(text)


def clean_cell(cell) -> str:
    """清洗表格单元格中的空白字符。"""

    if cell is None:
        return ""

    cell = str(cell)

    cell = cell.replace("\u200b", "")
    cell = cell.replace("\ufeff", "")

    # 合并中文字符之间的排版换行
    cell = re.sub(
        r"(?<=[\u3400-\u9fff])"
        r"\s*\n\s*"
        r"(?=[\u3400-\u9fff])",
        "",
        cell
    )

    cell = re.sub(
        r"\s*\n\s*",
        " ",
        cell
    )

    cell = re.sub(
        r"[ \t\u3000\u00a0]+",
        " ",
        cell
    )

    return cell.strip()


def clean_table(table: list) -> list:
    """清洗表格并保留单元格对应关系。"""

    cleaned_rows = []

    for row in table or []:

        if not isinstance(
            row,
            (list, tuple)
        ):
            continue

        cleaned_row = [
            clean_cell(cell)
            for cell in row
        ]

        if any(cleaned_row):

            cleaned_rows.append(
                cleaned_row
            )

    return cleaned_rows


def repair_strategy_table(table: list) -> list:
    """修复具有明确表头特征的期货策略表格。"""

    if not table:
        return table

    expected_headers = [
        "品种",
        "短期",
        "中期",
        "日内",
        "策略参考",
        "核心逻辑概要"
    ]

    first_row = table[0]

    if first_row[:5] != expected_headers[:5]:
        return table

    header_text = "".join(
        cell
        for row in table[:3]
        for cell in row
    )

    if "核心逻辑概要" not in header_text:
        return table

    repaired_rows = [
        expected_headers
    ]

    for row in table[1:]:

        if not row:
            continue

        # 跳过独立拆分的表头行
        if not row[0]:

            row_content = "".join(row)

            if row_content in (
                "",
                "核心逻辑概要"
            ):
                continue

            return table

        if len(row) < 6:
            return table

        if not all(row[:5]):
            return table

        if any(row[6:]):
            return table

        repaired_rows.append(
            row[:6]
        )

    if len(repaired_rows) == 1:
        return table

    return repaired_rows


def is_valid_table(table: list) -> bool:
    """判断表格是否具有有效行列结构。"""

    if not table or len(table) < 2:
        return False

    column_count = max(
        len(row)
        for row in table
    )

    if column_count < 2:
        return False

    valid_row_count = sum(
        sum(
            bool(str(cell).strip())
            for cell in row
        ) >= 2
        for row in table
    )

    return valid_row_count >= 2


def is_html_layout_table(table: list) -> bool:
    """识别用于网页布局而非数据展示的表格。"""

    if not table:
        return True

    cells = [
        cell.strip()
        for row in table
        for cell in row
        if cell.strip()
    ]

    if not cells:
        return True

    interface_markers = {
        "登录",
        "注册",
        "会员登录",
        "会员注册",
        "用户名",
        "密码",
        "验证码",
        "忘记密码",
        "快速注册",
        "分享",
        "收藏",
        "点赞",
        "在看",
        "留言",
        "微信",
        "微博",
        "返回顶部",
        "联系我们",
        "扫一扫",
        "关注公众号"
    }

    interface_count = sum(
        cell in interface_markers
        for cell in cells
    )

    return (
        interface_count >= 2
        and interface_count / len(cells) >= 0.5
    )


def contains_research_table(tables):
    """判断页面表格是否包含期货研究数据。"""

    markers = (
        "品种",
        "合约",
        "短期",
        "中期",
        "日内",
        "策略参考",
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
        "观点",
        "偏多",
        "偏空",
        "震荡"
    )

    for raw_table in tables or []:

        table = clean_table(
            raw_table
        )

        if not is_valid_table(table):
            continue

        table_text = "\n".join(
            cell
            for row in table
            for cell in row
        )

        marker_count = count_marker_hits(
            table_text,
            markers
        )

        if marker_count >= 2:
            return True

    return False


def is_disclaimer_page(
    text: str,
    is_tail_page: bool = False
) -> bool:
    """识别主要包含法律声明的研报页面。"""

    if not text:
        return False

    text = remove_footer_reminders(
        text
    )

    if not text:
        return False

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    if not lines:
        return False

    disclaimer_hits = count_marker_hits(
        text,
        DISCLAIMER_MARKERS
    )

    # 判断页面开头是否存在免责声明标题
    heading_positions = [

        index

        for index, line in enumerate(lines)

        if is_disclaimer_heading(line)

    ]

    heading_near_start = False

    if heading_positions:

        heading_index = heading_positions[0]

        prefix = "\n".join(
            lines[:heading_index]
        )

        heading_near_start = (
            heading_index <= 5
            and count_content_characters(prefix) < 100
        )

        # 保留免责声明之前具有实际观点的页面
        if contains_research_content(prefix):
            return False

    research_exists = (
        contains_research_content(text)
    )

    if research_exists:
        return False

    # 排除具有明确标题及声明内容的页面
    if (
        heading_near_start
        and disclaimer_hits >= 1
    ):
        return True

    # 排除包含多个独立法律声明特征的页面
    if disclaimer_hits >= 4:
        return True

    # 研报尾部采用更有针对性的识别规则
    if is_tail_page:

        if (
            heading_positions
            and disclaimer_hits >= 1
        ):
            return True

        if disclaimer_hits >= 3:
            return True

        if all(
            marker in compact_text(text)
            for marker in (
                "免责条款",
                "作者声明",
                "版权所有"
            )
        ):
            return True

    return False


def is_ending_page(text: str) -> bool:
    """识别仅包含致谢、机构名称和联系方式的页面。"""

    if not text:
        return False

    if contains_research_content(text):
        return False

    compact = compact_text(text).lower()

    compact = re.sub(
        r"[!！。．,，:：;；\-—]",
        "",
        compact
    )

    # 识别仅含致谢文字的页面
    if compact in ENDING_MESSAGES:
        return True

    lines = [

        line.strip()

        for line in text.splitlines()

        if line.strip()

    ]

    if not lines:
        return False

    ending_found = False

    remaining_lines = []

    for line in lines:

        value = compact_text(
            line
        ).lower()

        value = re.sub(
            r"[!！。．,，:：;；]",
            "",
            value
        )

        if value in ENDING_MESSAGES:

            ending_found = True

            continue

        remaining_lines.append(line)

    if not ending_found:
        return False

    # 允许致谢页面附带少量机构及联系方式
    metadata_patterns = (
        r"^[\u3400-\u9fff]{2,30}"
        r"(?:期货|证券|研究院|研究所|有限公司)$",

        r"^(?:联系电话|联系方式|电话|地址|"
        r"网址|邮箱|邮编)\s*[:：]",

        r"^www\.",

        r"^https?://",

        r"^[A-Za-z0-9_.+-]+@"
        r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",

        r"^[A-Za-z ]{2,50}(?:FUTURES|SECURITIES)$",

        r"^\d+$"
    )

    for line in remaining_lines:

        value = line.strip()

        if any(

            re.search(
                pattern,
                value,
                re.IGNORECASE
            )

            for pattern in metadata_patterns

        ):
            continue

        return False

    return True


def calculate_ocr_statistics(text: str) -> dict:
    """统计 OCR 文本的字符分布。"""

    compact = compact_text(text)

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

    total_count = len(compact)

    language_count = (
        chinese_count
        + english_count
    )

    chinese_ratio = (
        chinese_count / language_count
        if language_count
        else 0.0
    )

    english_ratio = (
        english_count / language_count
        if language_count
        else 0.0
    )

    replacement_ratio = (
        replacement_count / total_count
        if total_count
        else 0.0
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

        "chinese_ratio": round(
            chinese_ratio,
            4
        ),

        "english_ratio": round(
            english_ratio,
            4
        ),

        "replacement_ratio": round(
            replacement_ratio,
            4
        )

    }


def get_page_raw_text(page):
    """读取兼容不同解析结果版本的页面原始文本。"""

    text = page.get("text")

    if isinstance(text, str):
        return text

    text = page.get("cleaned_text")

    if isinstance(text, str):
        return text

    text = page.get("native_text")

    if isinstance(text, str):
        return text

    return ""


def prepare_page_text(page):
    """根据页面文字来源选择相应的清洗方式。"""

    raw_text = get_page_raw_text(
        page
    )

    ocr_status = page.get(
        "ocr_status",
        "not_needed"
    )

    if ocr_status == "recognized":

        return clean_ocr_text(
            raw_text
        )

    return clean_text(
        raw_text
    )


def clean_page_tables(
    raw_tables,
    file_type,
    cleaning_issues
):
    """清洗页面表格并排除无效布局表格。"""

    tables = []

    for raw_table in raw_tables or []:

        table = clean_table(
            raw_table
        )

        table = repair_strategy_table(
            table
        )

        if not is_valid_table(table):
            continue

        if (
            file_type in ("html", "htm")
            and is_html_layout_table(table)
        ):

            cleaning_issues.append(
                "html_layout_table_removed"
            )

            continue

        tables.append(table)

    return tables


def clean_report(report: dict) -> dict:
    """清洗研报正文、表格及页面结构。"""

    file_type = str(
        report.get("file_type")
        or ""
    ).lower()

    article_region = bool(
        report.get(
            "html_article_region",
            False
        )
    )

    source_pages = (
        report.get("pages")
        or []
    )

    total_pages = len(
        source_pages
    )

    cleaned_pages = []

    full_text = []

    ocr_texts = []

    native_texts = []

    cleaning_issues = []

    excluded_pages = []

    # 保留正文中的原始导航特征用于质量检查
    raw_report_texts = []

    for index, page in enumerate(
        source_pages,
        start=1
    ):

        page_number = page.get(
            "page_number",
            index
        )

        raw_text = get_page_raw_text(
            page
        )

        raw_tables = (
            page.get("tables")
            or []
        )

        original_text = page.get(
            "raw_text"
        )

        if not isinstance(
            original_text,
            str
        ):

            original_text = raw_text

        if original_text:

            raw_report_texts.append(
                original_text
            )

        ocr_status = page.get(
            "ocr_status",
            "not_needed"
        )

        ocr_error = page.get(
            "ocr_error"
        )

        prepared_text = (
            prepare_page_text(page)
        )

        excluded = False

        excluded_reason = None

        tables = clean_page_tables(

            raw_tables,

            file_type,

            cleaning_issues

        )

        if file_type in (
            "html",
            "htm"
        ):

            text = clean_html_text(

                prepared_text,

                article_region=article_region

            )

        else:

            # 检查报告末尾两个页面的声明及致谢内容
            is_tail_page = (
                index >= max(
                    1,
                    total_pages - 1
                )
            )

            research_table = (
                contains_research_table(
                    tables
                )
            )

            if (

                not research_table

                and is_disclaimer_page(

                    prepared_text,

                    is_tail_page=is_tail_page

                )

            ):

                excluded = True

                excluded_reason = (
                    "disclaimer_page"
                )

                text = ""

                tables = []

            elif (

                is_tail_page

                and not tables

                and is_ending_page(
                    prepared_text
                )

            ):

                excluded = True

                excluded_reason = (
                    "ending_page"
                )

                text = ""

            else:

                text = remove_footer_reminders(
                    prepared_text
                )

                # 保留正文并删除页面尾部的独立声明
                if not research_table:

                    stripped_text = (
                        strip_trailing_disclaimer(
                            text
                        )
                    )

                    if stripped_text != text:

                        cleaning_issues.append(
                            "trailing_disclaimer_removed"
                        )

                    if (
                        text
                        and not stripped_text
                        and not tables
                    ):

                        excluded = True

                        excluded_reason = (
                            "disclaimer_page"
                        )

                    text = stripped_text

                text = clean_text(text)

        page_data = page.copy()

        page_data.update({

            "page_number": page_number,

            "raw_text": original_text,

            "text": text,

            "cleaned_text": text,

            "tables": tables,

            "ocr_status": ocr_status,

            "ocr_error": ocr_error,

            "excluded": excluded,

            "excluded_reason": (
                excluded_reason
            )

        })

        # 保留原生文字与 OCR 文字来源信息
        native_text = page.get(
            "native_text"
        )

        if not isinstance(
            native_text,
            str
        ):

            native_text = (

                raw_text

                if ocr_status != "recognized"

                else ""

            )

        native_text = clean_text(
            native_text
        )

        page_data["native_text"] = (
            native_text
        )

        page_data["native_text_length"] = (
            count_content_characters(
                native_text
            )
        )

        if ocr_status == "recognized":

            ocr_text = page.get(
                "ocr_text"
            )

            # 兼容仅保存合并文字的旧版解析结果
            if not isinstance(
                ocr_text,
                str
            ) or not ocr_text:

                ocr_text = raw_text

            ocr_text = clean_ocr_text(
                ocr_text
            )

            page_data["ocr_text"] = (
                ocr_text
            )

            page_data["ocr_statistics"] = (
                calculate_ocr_statistics(
                    ocr_text
                )
            )

            if ocr_text and not excluded:

                ocr_texts.append(
                    ocr_text
                )

        else:

            page_data["ocr_text"] = ""

        if excluded:

            excluded_pages.append({

                "page_number": page_number,

                "reason": excluded_reason

            })

        else:

            if text:

                full_text.append(
                    text
                )

            if native_text:

                native_texts.append(
                    native_text
                )

        cleaned_pages.append(
            page_data
        )

    cleaned_report = report.copy()

    cleaned_report["pages"] = (
        cleaned_pages
    )

    cleaned_report["cleaned_text"] = (
        "\n\n".join(full_text)
    )

    cleaned_report["native_text"] = (
        "\n\n".join(native_texts)
    )

    cleaned_report["ocr_text"] = (
        "\n\n".join(ocr_texts)
    )

    cleaned_report["raw_report_text"] = (
        "\n\n".join(raw_report_texts)
    )

    cleaned_report["page_count"] = (
        total_pages
    )

    cleaned_report["valid_page_count"] = sum(

        1

        for page in cleaned_pages

        if (

            not page["excluded"]

            and (

                page["text"]

                or page["tables"]

            )

        )

    )

    cleaned_report["table_count"] = sum(

        len(page["tables"])

        for page in cleaned_pages

        if not page["excluded"]

    )

    cleaned_report["excluded_page_count"] = (
        len(excluded_pages)
    )

    cleaned_report["excluded_pages"] = (
        excluded_pages
    )

    cleaned_report["disclaimer_page_count"] = sum(

        page["reason"] == "disclaimer_page"

        for page in excluded_pages

    )

    cleaned_report["ending_page_count"] = sum(

        page["reason"] == "ending_page"

        for page in excluded_pages

    )

    cleaned_report["ocr_page_count"] = sum(

        page.get("ocr_status") == "recognized"

        and not page["excluded"]

        for page in cleaned_pages

    )

    cleaned_report["ocr_failed_page_count"] = sum(

        page.get("ocr_status") == "failed"

        and not page["excluded"]

        for page in cleaned_pages

    )

    cleaned_report["ocr_statistics"] = (
        calculate_ocr_statistics(
            cleaned_report["ocr_text"]
        )
    )

    cleaned_report["native_text_length"] = (
        count_content_characters(
            cleaned_report["native_text"]
        )
    )

    cleaned_report["ocr_text_length"] = (
        count_content_characters(
            cleaned_report["ocr_text"]
        )
    )

    # 清洗独立提取的 HTML 正文
    html_body_text = report.get(
        "html_body_text"
    )

    if isinstance(
        html_body_text,
        str
    ):

        if cleaned_report["ocr_page_count"] > 0:

            html_body_text = clean_ocr_text(
                html_body_text
            )

        cleaned_report["html_body_text"] = (
            clean_html_text(

                html_body_text,

                article_region=True

            )
        )

    # 保留已有清洗问题及本次发现的问题
    previous_issues = (
        report.get("cleaning_issues")
        or []
    )

    if isinstance(
        previous_issues,
        list
    ):

        cleaning_issues = (
            previous_issues
            + cleaning_issues
        )

    cleaned_report["cleaning_issues"] = (
        unique_values(
            cleaning_issues
        )
    )

    return cleaned_report


def save_json(
    data: dict,
    output_path
):
    """将清洗结果保存为 JSON 文件。"""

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


def print_clean_result(
    result: dict,
    saved_path
):
    """输出研报清洗结果及页面统计信息。"""

    print("研报清洗完成")

    print(
        "文件名称：",
        result.get("filename")
    )

    print(
        "文件类型：",
        result.get("file_type")
    )

    print(
        "原始页数：",
        result.get("page_count")
    )

    print(
        "有效页数：",
        result.get("valid_page_count")
    )

    print(
        "排除页数：",
        result.get("excluded_page_count")
    )

    print(
        "免责声明页数：",
        result.get("disclaimer_page_count")
    )

    print(
        "致谢页数：",
        result.get("ending_page_count")
    )

    print(
        "排除页面：",
        result.get("excluded_pages")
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
        "OCR 失败页数：",
        result.get("ocr_failed_page_count")
    )

    print(
        "OCR 字符统计：",
        result.get("ocr_statistics")
    )

    print(
        "清洗后字符数：",
        len(
            result.get(
                "cleaned_text",
                ""
            )
        )
    )

    print(
        "结果保存至：",
        saved_path
    )

    print("-" * 60)


if __name__ == "__main__":

    input_dir = Path(
        "data/parsed"
    )

    output_dir = Path(
        "data/cleaned"
    )

    input_files = sorted(

        input_dir.glob("*.json")

    )

    if not input_files:

        print(
            "未找到待清洗的 JSON 文件。"
        )

    for input_path in input_files:

        try:

            with input_path.open(

                "r",

                encoding="utf-8"

            ) as f:

                report = json.load(f)

            result = clean_report(
                report
            )

            output_path = (

                output_dir

                / input_path.name

            )

            saved_path = save_json(

                result,

                output_path

            )

            print_clean_result(

                result,

                saved_path

            )

        except Exception as error:

            print(
                "研报清洗失败"
            )

            print(
                "文件名称：",
                input_path.name
            )

            print(
                "错误信息：",
                error
            )

            print("-" * 60)
