"""期货品种别名字典（规则抽取与入库校验共用）。

约定：
- code 为标准品种代码（与 t_variety.code 一致）
- aliases 仅用于正文候选识别，命中不代表一定有有效观点
- 英文短代码（如 I/M/P）禁止裸词匹配，必须中文别名或带数字合约
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

# code -> 别名列表（中文优先；英文仅作补充）
VARIETY_ALIASES: Dict[str, Tuple[str, ...]] = {
    # 黑色
    "RB": ("螺纹钢", "螺纹", "螺钢", "建筑钢材", "RB"),
    "HC": ("热卷", "热轧卷板", "热轧", "HC"),
    "I": ("铁矿石", "铁矿", "铁矿石期货"),
    "J": ("焦炭",),
    "JM": ("焦煤", "焦煤矿"),
    "FG": ("玻璃",),
    "SA": ("纯碱",),
    "SM": ("锰硅",),
    "SF": ("硅铁",),
    # 有色
    "CU": ("沪铜", "铜期货", "电解铜", "精炼铜", "CU"),
    "AL": ("沪铝", "铝期货", "电解铝", "AL"),
    "ZN": ("沪锌", "锌期货", "ZN"),
    "PB": ("沪铅", "铅期货", "PB"),
    "NI": ("沪镍", "镍期货", "NI"),
    "SN": ("沪锡", "锡期货", "SN"),
    "SS": ("不锈钢", "SS"),
    "AU": ("沪金", "黄金期货", "AU"),
    "AG": ("沪银", "白银期货", "AG"),
    # 能化
    "SC": ("原油", "SC"),
    "FU": ("燃料油", "FU"),
    "BU": ("沥青", "BU"),
    "RU": ("天然橡胶", "橡胶", "RU"),
    "NR": ("20号胶", "NR"),
    "EG": ("乙二醇", "EG"),
    "PTA": ("PTA", "pta"),
    "MA": ("甲醇", "MA"),
    "TA": ("PTA", "TA"),
    "PP": ("聚丙烯", "PP"),
    "L": ("塑料", "聚乙烯", "L"),
    "V": ("PVC", "聚氯乙烯", "V"),
    "UR": ("尿素", "UR"),
    "PF": ("短纤", "PF"),
    # 农产品
    "M": ("豆粕",),
    "Y": ("豆油",),
    "P": ("棕榈油", "棕榈"),
    "C": ("玉米",),
    "CS": ("玉米淀粉", "淀粉"),
    "JD": ("鸡蛋",),
    "LH": ("生猪",),
    "A": ("豆一", "黄大豆1号"),
    "B": ("豆二", "黄大豆2号"),
    "RM": ("菜粕",),
    "OI": ("菜油", "菜籽油"),
    "SR": ("白糖", "白糖期货"),
    "CF": ("棉花",),
    "AP": ("苹果",),
    "UR": ("尿素",),
    # 金融（研报中可能出现）
    "IF": ("沪深300", "IF"),
    "IH": ("上证50", "IH"),
    "IC": ("中证500", "IC"),
    "IM": ("中证1000", "IM"),
    "T": ("十年期国债", "国债期货"),
    "TF": ("五年期国债",),
}

# 合约代码：2~3 字母 + 3~4 位数字
CONTRACT_PATTERNS: Dict[str, re.Pattern] = {
    code: re.compile(rf"\b{re.escape(code)}\d{{3,4}}\b", re.IGNORECASE)
    for code in VARIETY_ALIASES
}

# 任意已知合约
ANY_CONTRACT_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(c) for c in VARIETY_ALIASES) + r")\d{3,4}\b",
    re.IGNORECASE,
)

# 入库/校验白名单
VALID_VARIETY_CODES: frozenset = frozenset(VARIETY_ALIASES.keys())


def known_codes() -> List[str]:
    return sorted(VARIETY_ALIASES.keys())


def aliases_for(code: str) -> Tuple[str, ...]:
    return VARIETY_ALIASES.get((code or "").strip().upper(), ())


def contains_variety(text: str, variety_code: str) -> bool:
    """判断正文是否提及指定品种。"""

    if not text:
        return False
    code = (variety_code or "").strip().upper()
    aliases = aliases_for(code)
    if not aliases:
        return False

    # 合约代码
    pat = CONTRACT_PATTERNS.get(code)
    if pat and pat.search(text):
        return True

    for alias in aliases:
        if alias.isascii():
            # 短英文代码：仅允许合约形态，避免 I/M/P 裸词误伤
            if len(alias) <= 2:
                continue
            if re.search(rf"\b{re.escape(alias)}\b", text, re.IGNORECASE):
                return True
        else:
            if alias in text:
                return True
    return False


def detect_varieties(text: str) -> List[str]:
    """返回正文中出现的全部品种代码。"""

    if not text:
        return []
    hits = []
    for code in VARIETY_ALIASES:
        if contains_variety(text, code):
            hits.append(code)
    return hits


def extract_contract(text: str, variety_code: Optional[str] = None) -> Optional[str]:
    """提取合约代码；指定品种时优先该品种。"""

    if not text:
        return None
    if variety_code:
        pat = CONTRACT_PATTERNS.get(variety_code.upper())
        if pat:
            m = pat.search(text)
            if m:
                return m.group(0).upper()
    m = ANY_CONTRACT_PATTERN.search(text)
    return m.group(0).upper() if m else None


def nearest_variety(text: str, center: int, default: str = "RB") -> str:
    """取距离 center 最近的品种别名所属 code（双向）。"""

    best_code = default
    best_dist = 10**9
    for code, aliases in VARIETY_ALIASES.items():
        for alias in aliases:
            if alias.isascii() and len(alias) <= 2:
                continue
            start = 0
            while True:
                idx = text.find(alias, start)
                if idx < 0:
                    break
                dist = abs(idx - center)
                if dist < best_dist:
                    best_dist = dist
                    best_code = code
                start = idx + len(alias)
    return best_code


def preceding_variety(text: str, pos: int, default: str = "") -> str:
    """取 pos 之前最近出现的品种（适配研报分节标题结构）。"""

    best_code = default
    best_pos = -1
    for code, aliases in VARIETY_ALIASES.items():
        for alias in aliases:
            if alias.isascii() and len(alias) <= 2:
                continue
            idx = text.rfind(alias, 0, max(0, pos))
            if idx > best_pos:
                best_pos = idx
                best_code = code
    return best_code if best_pos >= 0 else default


def is_valid_variety(code: str) -> bool:
    return (code or "").strip().upper() in VALID_VARIETY_CODES


def load_alias_csv(path) -> Dict[str, str]:
    """读取 data/variety_alias.csv → {alias: code}，失败返回空 dict。"""

    from pathlib import Path

    p = Path(path)
    result: Dict[str, str] = {}
    if not p.is_file():
        return result
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x.strip() for x in line.split(",")]
        if len(parts) >= 2 and parts[0] and parts[1]:
            result[parts[0]] = parts[1].upper()
    return result


def ensure_variety_rows(db) -> int:
    """确保存储层品种字典完整，返回新增行数。"""

    from ..models import Variety

    added = 0
    names = {
        "RB": "螺纹钢", "HC": "热卷", "I": "铁矿石", "J": "焦炭", "JM": "焦煤",
        "FG": "玻璃", "SA": "纯碱", "SM": "锰硅", "SF": "硅铁",
        "CU": "沪铜", "AL": "沪铝", "ZN": "沪锌", "PB": "沪铅", "NI": "沪镍",
        "SN": "沪锡", "SS": "不锈钢", "AU": "沪金", "AG": "沪银",
        "SC": "原油", "FU": "燃料油", "BU": "沥青", "RU": "橡胶", "NR": "20号胶",
        "EG": "乙二醇", "PTA": "PTA", "MA": "甲醇", "TA": "PTA", "PP": "聚丙烯",
        "L": "塑料", "V": "PVC", "UR": "尿素", "PF": "短纤",
        "M": "豆粕", "Y": "豆油", "P": "棕榈油", "C": "玉米", "CS": "玉米淀粉",
        "JD": "鸡蛋", "LH": "生猪", "A": "豆一", "B": "豆二", "RM": "菜粕",
        "OI": "菜油", "SR": "白糖", "CF": "棉花", "AP": "苹果",
        "IF": "沪深300", "IH": "上证50", "IC": "中证500", "IM": "中证1000",
        "T": "十年期国债", "TF": "五年期国债",
    }
    for code in known_codes():
        name = names.get(code, code)
        exists = db.query(Variety).filter(Variety.code == code).first()
        if not exists:
            db.add(Variety(code=code, name=name))
            added += 1
    if added:
        db.commit()
    return added


# 兼容旧引用
__all__ = [
    "VARIETY_ALIASES",
    "VALID_VARIETY_CODES",
    "CONTRACT_PATTERNS",
    "contains_variety",
    "detect_varieties",
    "extract_contract",
    "nearest_variety",
    "is_valid_variety",
    "known_codes",
    "ensure_variety_rows",
    "load_alias_csv",
]
