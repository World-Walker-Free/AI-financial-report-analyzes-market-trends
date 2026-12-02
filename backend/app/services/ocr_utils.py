
import os
import re
import shutil
import subprocess

from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageOps


OCR_DPI = 300

MAX_IMAGE_PIXELS = 30_000_000

MAX_SEGMENT_PIXELS = 10_000_000

MAX_SEGMENT_HEIGHT = 3200

SEGMENT_OVERLAP = 160

OCR_TIMEOUT = 120


@lru_cache(maxsize=1)
def check_ocr():
    """检查本机 OCR 引擎及语言包。"""

    executable = (
        os.environ.get("TESSERACT_CMD")
        or shutil.which("tesseract")
    )

    if not executable:

        raise RuntimeError(
            "未找到 Tesseract，请安装并设置 TESSERACT_CMD"
        )

    languages = os.environ.get(
        "OCR_LANG",
        "chi_sim+eng"
    )

    result = subprocess.run(

        [executable, "--list-langs"],

        capture_output=True,

        text=True,

        encoding="utf-8",

        errors="replace",

        timeout=30,

        check=True

    )

    available = {

        line.strip()

        for line in result.stdout.splitlines()

    }

    required = set(
        languages.split("+")
    )

    if not required.issubset(available):

        missing = required - available

        raise RuntimeError(
            f"缺少 OCR 语言包：{', '.join(sorted(missing))}"
        )

    return executable, languages


def normalize_ocr_line(text):
    """统一用于比较识别结果的文本格式。"""

    text = str(text or "")

    text = re.sub(
        r"[\s\u200b\ufeff]+",
        "",
        text
    )

    return text


def clean_ocr_text(text):
    """清除 OCR 文本中的异常空白字符。"""

    if not text:
        return ""

    text = text.replace("\r\n", "\n")

    text = text.replace("\r", "\n")

    text = text.replace("\u200b", "")

    text = text.replace("\ufeff", "")

    text = text.replace("\u00ad", "")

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

        r"[ \t]+"
        r"(?=[，。；：！？、）》】])",

        "",

        text

    )

    # 清除中文左括号之后的空格
    text = re.sub(

        r"(?<=[（《【])[ \t]+",

        "",

        text

    )

    text = re.sub(
        r"[ \t]+",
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


def preprocess_image(image):
    """统一图片颜色模式并增强文字对比度。"""

    image = ImageOps.exif_transpose(
        image
    )

    if image.mode in (
        "RGBA",
        "LA"
    ) or (
        image.mode == "P"
        and "transparency" in image.info
    ):

        image = image.convert(
            "RGBA"
        )

        background = Image.new(

            "RGBA",

            image.size,

            "white"

        )

        background.alpha_composite(
            image
        )

        image = background.convert(
            "RGB"
        )

    else:

        image = image.convert(
            "RGB"
        )

    image = ImageOps.grayscale(
        image
    )

    image = ImageOps.autocontrast(
        image,
        cutoff=0.5
    )

    return image


def run_tesseract(
    image,
    psm=3
):
    """调用本地 Tesseract 引擎识别单张图片。"""

    executable, languages = check_ocr()

    buffer = BytesIO()

    image.save(

        buffer,

        format="PNG",

        dpi=(
            OCR_DPI,
            OCR_DPI
        )

    )

    image_bytes = buffer.getvalue()

    result = subprocess.run(

        [

            executable,

            "stdin",

            "stdout",

            "-l",

            languages,

            "--oem",

            "1",

            "--psm",

            str(psm),

            "--dpi",

            str(OCR_DPI)

        ],

        input=image_bytes,

        capture_output=True,

        timeout=OCR_TIMEOUT,

        check=True

    )

    text = result.stdout.decode(

        "utf-8",

        errors="replace"

    )

    return clean_ocr_text(text)


def calculate_segment_height(width):
    """根据图片宽度计算单次识别的最大分段高度。"""

    width = max(
        1,
        width
    )

    pixel_limit_height = (
        MAX_SEGMENT_PIXELS // width
    )

    return max(

        1,

        min(

            MAX_SEGMENT_HEIGHT,

            pixel_limit_height

        )

    )


def get_segment_ranges(
    total_height,
    segment_height,
    overlap
):
    """计算具有重叠区域的图片分段范围。"""

    if total_height <= 0:
        return []

    segment_height = max(

        1,

        segment_height

    )

    overlap = max(

        0,

        min(

            overlap,

            segment_height // 4

        )

    )

    ranges = []

    top = 0

    while top < total_height:

        bottom = min(

            top + segment_height,

            total_height

        )

        ranges.append(
            (top, bottom)
        )

        if bottom >= total_height:
            break

        top = bottom - overlap

    return ranges


def merge_segment_texts(texts):
    """合并分段 OCR 文本并去除连续分段间的重复行。"""

    merged_lines = []

    for text in texts:

        current_lines = [

            line.strip()

            for line in text.splitlines()

            if line.strip()

        ]

        if not current_lines:
            continue

        if not merged_lines:

            merged_lines.extend(
                current_lines
            )

            continue

        overlap_count = 0

        max_overlap = min(

            12,

            len(merged_lines),

            len(current_lines)

        )

        # 比较上一分段末尾与当前分段开头
        for count in range(

            max_overlap,

            0,

            -1

        ):

            previous_lines = [

                normalize_ocr_line(line)

                for line in merged_lines[-count:]

            ]

            next_lines = [

                normalize_ocr_line(line)

                for line in current_lines[:count]

            ]

            if previous_lines != next_lines:
                continue

            overlap_length = sum(

                len(line)

                for line in previous_lines

            )

            if overlap_length < 12:
                continue

            overlap_count = count

            break

        merged_lines.extend(

            current_lines[overlap_count:]

        )

    return clean_ocr_text(

        "\n".join(merged_lines)

    )


def recognize_image_segments(image):
    """根据图片尺寸执行单图或分段文字识别。"""

    width, height = image.size

    if width <= 0 or height <= 0:
        return ""

    # 限制过宽图片的识别尺寸
    if width > 3000:

        ratio = 3000 / width

        image = image.resize(

            (

                3000,

                max(
                    1,
                    round(height * ratio)
                )

            ),

            Image.Resampling.LANCZOS

        )

        width, height = image.size

    segment_height = calculate_segment_height(
        width
    )

    if height <= segment_height:

        prepared_image = preprocess_image(
            image
        )

        return run_tesseract(
            prepared_image
        )

    ranges = get_segment_ranges(

        height,

        segment_height,

        SEGMENT_OVERLAP

    )

    recognized_texts = []

    for top, bottom in ranges:

        segment = image.crop(

            (

                0,

                top,

                width,

                bottom

            )

        )

        prepared_segment = preprocess_image(
            segment
        )

        text = run_tesseract(
            prepared_segment
        )

        if text:

            recognized_texts.append(
                text
            )

    return merge_segment_texts(
        recognized_texts
    )


def recognize_image(

    image_bytes: bytes,

    min_size: int = 0

) -> str:
    """识别本地图片中的文字内容。"""

    if not image_bytes:
        return ""

    with Image.open(

        BytesIO(image_bytes)

    ) as image:

        width, height = image.size

        if min(width, height) < min_size:
            return ""

        if width * height > MAX_IMAGE_PIXELS:

            raise ValueError(
                "图片尺寸超过 OCR 处理上限"
            )

        return recognize_image_segments(
            image
        )


def calculate_pdf_scale(page):
    """根据 PDF 页面宽度计算文字识别渲染比例。"""

    width = page.rect.width

    if width <= 0:

        raise ValueError(
            "PDF 页面宽度异常"
        )

    target_scale = (
        OCR_DPI / 72
    )

    max_width_scale = (
        3000 / width
    )

    return min(

        target_scale,

        max_width_scale

    )


def recognize_pdf_page(

    document,

    index: int

) -> str:
    """渲染 PDF 页面并根据页面高度分段识别文字。"""

    import pymupdf

    if index < 0 or index >= len(document):

        raise IndexError(
            f"PDF 页面索引超出范围：{index}"
        )

    page = document[index]

    page_rect = page.rect

    if (
        page_rect.width <= 0
        or page_rect.height <= 0
    ):

        return ""

    scale = calculate_pdf_scale(
        page
    )

    pixel_width = max(

        1,

        round(
            page_rect.width * scale
        )

    )

    pixel_height = max(

        1,

        round(
            page_rect.height * scale
        )

    )

    segment_height = calculate_segment_height(
        pixel_width
    )

    ranges = get_segment_ranges(

        pixel_height,

        segment_height,

        SEGMENT_OVERLAP

    )

    recognized_texts = []

    # 分段渲染页面以保留长图文字的清晰度
    for top, bottom in ranges:

        clip_top = (

            page_rect.y0

            + top / scale

        )

        clip_bottom = min(

            page_rect.y0 + bottom / scale,

            page_rect.y1

        )

        if clip_bottom <= clip_top:
            continue

        clip = pymupdf.Rect(

            page_rect.x0,

            clip_top,

            page_rect.x1,

            clip_bottom

        )

        pixmap = page.get_pixmap(

            matrix=pymupdf.Matrix(

                scale,

                scale

            ),

            clip=clip,

            colorspace=pymupdf.csGRAY,

            alpha=False

        )

        if (

            pixmap.width <= 0

            or pixmap.height <= 0

        ):

            continue

        image_bytes = pixmap.tobytes(
            "png"
        )

        with Image.open(

            BytesIO(image_bytes)

        ) as image:

            prepared_image = preprocess_image(
                image
            )

            text = run_tesseract(
                prepared_image
            )

        if text:

            recognized_texts.append(
                text
            )

    return merge_segment_texts(
        recognized_texts
    )
