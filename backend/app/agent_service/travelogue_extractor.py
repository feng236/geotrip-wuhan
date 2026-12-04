"""武汉高频别名消歧词典与游记文本地点实体抽取器（成员 B 负责）."""

import re
from typing import Dict, List

# 武汉高频口语简称 / 别名标准化词典，显著提升游记抽取召回率与高德匹配准确率
WUHAN_ALIASES: Dict[str, str] = {
    "省博": "湖北省博物馆",
    "湖北博物馆": "湖北省博物馆",
    "武大": "武汉大学",
    "武大樱花": "武汉大学（樱花大道）",
    "江滩": "汉口江滩公园",
    "汉口江滩": "汉口江滩公园",
    "粮道街": "天天红油赵师傅热干面（粮道街店）",
    "赵师傅": "天天红油赵师傅热干面（粮道街店）",
    "油饼包烧麦": "天天红油赵师傅热干面（粮道街店）",
    "山海关路": "山海关路过早美食街",
    "东湖": "东湖生态旅游风景区（听涛景区）",
    "东湖绿道": "东湖生态旅游风景区（听涛景区）",
    "樱花园": "东湖磨山樱花园",
    "江汉路": "江汉路步行街",
    "黎黄陂路": "黎黄陂路历史风貌街",
    "归元寺": "归元禅寺",
    "黄鹤楼": "黄鹤楼公园",
    "光谷": "光谷步行街",
    "空轨": "光谷空轨旅游线",
}


def normalize_wuhan_place_name(raw_name: str) -> str:
    """去除游记中的标点/修饰词并映射武汉高频别名."""
    cleaned = re.sub(r"[【】\[\]()（）\s·•!！?？,，。]+", "", raw_name.strip())
    if cleaned in WUHAN_ALIASES:
        return WUHAN_ALIASES[cleaned]
    for alias, standard in WUHAN_ALIASES.items():
        if alias in cleaned and len(cleaned) <= len(alias) + 4:
            return standard
    return raw_name.strip()


def extract_alias_candidates_fallback(raw_text: str) -> List[str]:
    """当大模型未配置或超时时，利用武汉地名词典进行保底实体召回."""
    found: List[str] = []
    seen = set()
    for alias, standard in WUHAN_ALIASES.items():
        if alias in raw_text and standard not in seen:
            seen.add(standard)
            found.append(standard)
    return found
