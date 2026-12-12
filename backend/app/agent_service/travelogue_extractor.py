"""游记实体抽取：原文定位、分日顺序、别名消歧和活动有效期。"""

import re
from functools import lru_cache
from typing import Literal, Optional
from pydantic import BaseModel, Field
from app.agent_service.intent_service import china_today, number
from app.agent_service.llm_client import llm_failure_label

WUHAN_ALIASES = {
    "省博": "湖北省博物馆", "湖北博物馆": "湖北省博物馆",
    "武大樱花": "武汉大学（樱花大道）", "武大": "武汉大学（樱花大道）",
    "武汉大学": "武汉大学（樱花大道）", "江滩": "汉口江滩公园",
    "汉口江滩": "汉口江滩公园", "粮道街": "粮道街",
    "赵师傅": "天天红油赵师傅热干面（粮道街店）",
    "山海关路": "山海关路过早美食街", "东湖": "东湖生态旅游风景区（听涛景区）",
    "东湖听涛景区": "东湖生态旅游风景区（听涛景区）",
    "东湖（听涛景区）": "东湖生态旅游风景区（听涛景区）",
    "东湖绿道": "东湖绿道", "磨山樱花园": "东湖磨山樱花园",
    "江汉路站": "江汉路站", "江汉路": "江汉路步行街",
    "黎黄陂路": "黎黄陂路历史风貌街", "归元寺": "归元禅寺",
    "黄鹤楼": "黄鹤楼公园", "光谷": "光谷步行街", "空轨": "光谷空轨旅游线",
    "昙华林": "昙华林历史文化街区", "胭脂路": "胭脂路", "八一路": "八一路",
    "八一路东湖新村": "东湖新村", "东湖新村": "东湖新村",
    "巴公房子": "巴公房子", "武汉快活里剧场": "快活里剧场",
    "快活里剧场": "快活里剧场", "江汉二路": "江汉二路",
    "鄂省博": "湖北省博物馆", "东湖听涛": "东湖生态旅游风景区（听涛景区）",
    "户部巷小吃街": "户部巷", "江汉路步行街": "江汉路步行街",
    "武汉长江大桥": "武汉长江大桥（武昌桥头堡）", "武昌桥头堡": "武汉长江大桥（武昌桥头堡）",
    "武汉科技馆": "武汉科学技术馆", "木兰草原": "武汉木兰草原",
    "姚家山": "武汉姚家山风景区", "花博汇": "武汉花博汇",
    "盘龙城遗址公园": "盘龙城国家考古遗址公园", "省图": "湖北省图书馆",
    "辛亥革命博物院北区": "辛亥革命博物院（北区）",
}


def compact(text):
    return re.sub(r"[\W_]+", "", text)


def normalize_wuhan_place_name(raw_name: str) -> str:
    cleaned = compact(raw_name)
    for alias, standard in sorted(WUHAN_ALIASES.items(), key=lambda item: -len(item[0])):
        if compact(alias) == cleaned or compact(standard) == cleaned:
            return standard
    return raw_name.strip(" 【】[]!！?？,，。")


class PlaceMention(BaseModel):
    raw_name: str
    name: str
    day_index: Optional[int] = Field(default=None, ge=1, le=7)
    source_order: int = 0
    start: int = 0
    start_time: Optional[str] = None
    category: Literal["SCENIC", "FOOD", "HOTEL"] = "SCENIC"
    role: Literal["visit", "transit", "area"] = "visit"


@lru_cache(maxsize=1)
def _names():
    from db.seed_helper import load_seed_pois
    names = dict(WUHAN_ALIASES)
    for poi in load_seed_pois():
        names[poi["name"]] = poi["name"]
    return names


def day_markers(text):
    markers = []
    for m in re.finditer(r"(?i)(?:(?<![a-z0-9])(?:day|d)\s*([1-7])(?![a-z0-9])|第\s*([一二三四五六七八九十两\d]+)\s*[天日])", text):
        day = number(m[1] or m[2])
        if day and 1 <= day <= 7:
            markers.append((m.start(), day))
    return markers


_CLOCK = re.compile(
    r"(?<![\d.])(?:(凌晨|早上|上午|中午|下午|晚上|晚间)\s*)?"
    r"([0-2]?\d|[一二两三四五六七八九十]{1,3})"
    r"(?:[:：]([0-5]\d)(?!\d)|[点時时](?:\s*(半|[0-5]?\d\s*分))?)"
)

_REQUIRED_VISIT = r"(?:必须|务必|一定要|必去)"


def _nearby_clock(before):
    # A clock attaches to the immediately following stop, not to every stop on the same line.
    tail = re.split(r"[，,。；;！？!?\n]|然后|再去|随后|接着|最后", before)[-1]
    for m in reversed(list(_CLOCK.finditer(tail))):
        if not re.fullmatch(r"\s*(?:(?:左右|前后|之前|前|集合)\s*)?(?:[：:]\s*)?(?:" + _REQUIRED_VISIT + r"\s*)?(?:(?:去|到|在|逛|参观|游览|打卡|抵达|前往|进入|吃|看)\s*)?", tail[m.end():]):
            continue
        period, raw_hour, mm, suffix = m.groups()
        hour = number(raw_hour)
        if hour is None or hour > 23:
            continue
        if (period in {"下午", "晚上", "晚间"} and 1 <= hour < 12) or (period == "中午" and 1 <= hour <= 2):
            hour += 12
        if period == "凌晨" and hour == 12:
            hour = 0
        minutes = int(mm) if mm else 30 if suffix == "半" else int(suffix.rstrip("分").strip()) if suffix else 0
        return f"{hour:02d}:{minutes:02d}"
    return None


def expired_activities(text, today=None):
    from datetime import date
    today = today or china_today()
    result = []
    for match in re.finditer(r"[《<]([^》>\n]+)[》>]", text):
        nearby = text[match.end():match.end() + 200]
        period = re.search(r"展期[：:\s]*(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})日?\s*[-—~～至]\s*(?:(20\d{2})[./年-])?(\d{1,2})[./月-](\d{1,2})", nearby)
        if not period:
            continue
        try:
            end = date(int(period[4] or period[1]), int(period[5]), int(period[6]))
        except ValueError:
            continue
        if end < today and not any(item["name"] == match[1] for item in result):
            result.append({"name": match[1], "endDate": end.isoformat(), "reason": "活动已过期"})
    return result


def _mention(text, raw, start, name=None, *, distinguish_areas=False):
    # 游记里「粮道街赵师傅」用街名定位餐馆，不是两个独立停留点。
    if raw == "粮道街" and re.match(r"(?:的)?(?:天天红油)?赵师傅", text[start + len(raw):]):
        return None
    markers = [day for pos, day in day_markers(text) if pos <= start]
    before = text[max(text.rfind("\n", 0, start), start - 65, 0):start]
    if re.search(r"(?:不(?:想|要|打算)?去|取消|跳过|不安排)\s*$", before):
        return None
    if text[start + len(raw):].startswith("生") and "大学" in raw:
        return None
    after = text[start + len(raw):]
    hub = raw.endswith(("站", "机场", "码头", "航站楼"))
    transfer_context = (re.search(r"(?:从|由|到|到达|抵达|返回|回到|回|乘|坐|换乘)\s*$", before)
                        or re.match(r"\s*(?:出发|启程|换乘|坐车|乘车)", after))
    role = "transit" if hub and transfer_context else "visit"
    if distinguish_areas and (re.search(r"(?:住在?|住宿在|酒店在|宾馆在|民宿在)\s*$", before)
            or re.match(r"(?:的)?(?:附近|周边|周围|周遭)(?:的)?\s*(?:住|住宿|酒店|宾馆|民宿)", after)):
        role = "area"
    time = _nearby_clock(before)
    name = normalize_wuhan_place_name(name or raw)
    category = "FOOD" if name in ("粮道街", "江汉二路", "八一路", "东湖新村") else "SCENIC"
    if "酒店" in name or "宾馆" in name:
        category = "HOTEL"
    return PlaceMention(raw_name=raw, name=name, day_index=markers[-1] if markers else None,
                        start=start, start_time=time, category=category, role=role)


def _deduplicate(mentions):
    unique = {}
    for mention in sorted(mentions, key=lambda item: item.start):
        key = (mention.name, mention.day_index, mention.role)
        if key not in unique:
            mention.source_order = len(unique) + 1
            unique[key] = mention
        elif mention.start_time and not unique[key].start_time:
            unique[key].start_time = mention.start_time
    return list(unique.values())


def _body(text):
    end = re.search(r"(?im)^\s*(?:tips?\b|小贴士|注意事项|整理要求)", text)
    return text[:end.start()] if end else text


def _inside_title(text, start, end):
    return any(m.start() < start and end < m.end() for m in re.finditer(r"[《<][^》>\n]+[》>]", text))


def unverified_activities(text, excluded):
    expired = {item["name"] for item in excluded}
    return [{"name": name, "reason": "活动场次、有效期和价格未核实，不计入行程或预算"}
            for name in dict.fromkeys(m[1] for m in re.finditer(r"[《<]([^》>\n]+)[》>]", _body(text)))
            if name not in expired]


def extract_place_mentions(text: str, *, distinguish_areas=False):
    """最长匹配优先；tips只作备注，站点只作交通线索。"""
    body = _body(text)
    pattern = "|".join(re.escape(name) for name in sorted(_names(), key=len, reverse=True))
    mentions = []
    for match in re.finditer(pattern, body):
        if _inside_title(body, match.start(), match.end()):
            continue
        mention = _mention(body, match[0], match.start(), _names()[match[0]], distinguish_areas=distinguish_areas)
        if mention:
            mentions.append(mention)
    # 无模型时也保留明显的库外实体，交给核验器处理，而不是换成推荐景点。
    for match in re.finditer(r"(?:去|到|逛|参观|游览|打卡)(?:一下|了)?([\u4e00-\u9fff]{2,18}?(?:公园|博物馆|美术馆|剧场|酒店|宾馆|码头|寺))", body):
        start, end = match.span(1)
        if _inside_title(body, start, end):
            continue
        if not any(item.start < end and item.start + len(item.raw_name) > start for item in mentions):
            mention = _mention(body, match[1], start, distinguish_areas=distinguish_areas)
            if mention:
                mentions.append(mention)
    return _deduplicate(mentions)


def extract_alias_candidates_fallback(raw_text: str) -> list[str]:
    return list(dict.fromkeys(item.name for item in extract_place_mentions(raw_text) if item.role == "visit"))


def excluded_place_names(text):
    return {name for raw, name in _names().items() for match in re.finditer(re.escape(raw), text)
            if re.search(r"(?:不(?:想|要|打算)?去|取消|跳过|不安排)\s*$", text[max(0, match.start()-30):match.start()])}


def mention_from_keyword(text, keyword, *, distinguish_areas=False):
    """模型关键词仍需经过与规则实体相同的原文、否定和交通语境检查。"""
    # 城市是旅行目的地，不是一个待定位的景点；泛化需求应继续推荐候选点。
    if compact(keyword) in {"武汉", "武汉市"}:
        return None
    start = _body(text).find(keyword)
    return _mention(text, keyword, start, distinguish_areas=distinguish_areas) if keyword and start >= 0 and not _inside_title(text, start, start + len(keyword)) else None


async def extract_travelogue(text, llm, today=None):
    mentions = extract_place_mentions(text)
    excluded = expired_activities(text, today)
    warnings = [f"已排除过期活动《{item['name']}》（截止{item['endDate']}），不计其临展费用。" for item in excluded]
    if llm.is_configured():
        try:
            from pathlib import Path
            prompt = (Path(__file__).parent / "prompts" / "extract_pois.txt").read_text("utf-8")

            def validate(data):
                if not isinstance(data.get("entities"), list):
                    raise ValueError("entities必须为数组")
                for item in data["entities"]:
                    if not isinstance(item, dict) or not isinstance(item.get("raw_name"), str):
                        raise ValueError("实体必须包含原文raw_name")

            data = await llm.complete_json(prompt, text, validator=validate)
            body = _body(text)
            for entity in data["entities"]:
                raw = entity["raw_name"].strip()
                if not raw or any(raw in item["name"] or item["name"] in raw for item in excluded):
                    continue
                if re.search(r"[《》<>]|集市|展览|喜剧", raw) or raw in ("热干面", "面窝", "豆腐脑", "小酒馆", "居民楼", "附近小酒馆"):
                    continue
                start = body.find(raw)
                if start < 0 or _inside_title(body, start, start + len(raw)):
                    continue
                if any(item.start <= start and start + len(raw) <= item.start + len(item.raw_name) for item in mentions):
                    continue
                mention = _mention(body, raw, start)
                if mention:
                    mentions.append(mention)
        except (RuntimeError, ValueError) as error:
            warnings.append(f"{llm_failure_label(error)}，已使用本地地名和原文规则；库外地点可能需要补充确认。")
    else:
        warnings.append("当前使用本地规则抽取，库外未识别地点不会用默认景点替代。")
    if unverified_activities(text, excluded):
        warnings.append("文中活动/剧目未核验当前场次，仅作待核实信息，不确认为已安排活动。")
    return _deduplicate(mentions), excluded, warnings
