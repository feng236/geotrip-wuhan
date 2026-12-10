"""B 模块需求解析：人数和预算口径由代码计算。"""

import re
from app.agent_service.llm_client import llm_failure_label, llm_failure_reason
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field


class UnsupportedDestinationError(ValueError):
    """可直接向用户展示的目的地范围错误。"""


class StartLocation(BaseModel):
    name: str = Field(default="出发点", min_length=1, max_length=100)
    lng: float = Field(ge=113.7, le=115.1, allow_inf_nan=False)
    lat: float = Field(ge=29.9, le=31.4, allow_inf_nan=False)
    departureTime: str = Field(default="08:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class TripDestination(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    lng: float = Field(ge=113.7, le=115.1, allow_inf_nan=False)
    lat: float = Field(ge=29.9, le=31.4, allow_inf_nan=False)
    arriveBy: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class DayConstraint(BaseModel):
    dayIndex: int = Field(ge=1, le=7)
    transportMode: Literal["transit", "driving", "walking"] | None = None
    availableFrom: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    availableUntil: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class TravelConstraintError(ValueError):
    """输入中明确的旅行条件无法落地时，返回具体原因。"""


# 常见无“市”后缀的城市名用于离线识别；其余显式“目的地/城市”及“X市”也校验。
_CITY_NAMES = ("北京 天津 上海 重庆 南京 苏州 杭州 宁波 合肥 福州 厦门 南昌 济南 青岛 "
               "郑州 长沙 广州 深圳 珠海 南宁 海口 三亚 成都 昆明 贵阳 拉萨 西安 兰州 "
               "西宁 银川 乌鲁木齐 呼和浩特 太原 石家庄 沈阳 大连 长春 哈尔滨 "
               "香港 澳门 台北 桂林 丽江 大理 洛阳 宜昌 襄阳 黄石 鄂州 武汉").split()


def validate_destination(prompt, model_city=None):
    """区分出发城市与目的地；出现武汉不能掩盖随后明确的外地目的地。"""
    cities = "|".join(sorted(_CITY_NAMES, key=len, reverse=True))
    pattern = rf"(?:{cities})(?:市)?|[\u4e00-\u9fff]{{2,6}}市"
    for match in re.finditer(pattern, prompt):
        city = re.split(r"想去|前往|目的地[为是：:]?|从|去|到|在|由", match[0])[-1]
        start = match.end() - len(city)
        before, after = prompt[max(0, start-12):start], prompt[match.end():match.end()+18]
        if re.match(r"路|街|大道|大排档|饭店|餐厅|大学", after):
            continue
        if re.search(r"(?:不(?:想|要)?去|不考虑|不安排|不是去|取消)\s*$", before):
            continue
        if re.search(r"(?:从|由)\s*$", before) or re.match(r"(?:出发|人[，,]|来武汉)", after):
            continue
        destination = (re.search(r"(?:去|到|前往|目的地[为是：:]?|城市[为是：:]?|在)\s*$", before)
                       or re.match(r"(?:市)?\s*(?:[一二两三四五六七\d]+[天日]|旅游|旅行|游玩|自由行|景点|攻略|玩|游)", after)
                       or re.match(r"[，,：:]?\s*(?:预算|安排|行程|玩|旅游|自由行)", after)
                       or prompt.strip() == city)
        if destination and city.removesuffix("市") != "武汉":
            raise UnsupportedDestinationError(f"目前仅支持武汉市内旅行，暂不支持以{city}为目的地。")
    # 覆盖不在简表里的“去 X 玩/旅游”，仍保留具体库外景点给地点核验器处理。
    for match in re.finditer(r"(?:去|到|前往|目的地[为是：:]?)([\u4e00-\u9fff]{2,8}?)(?=玩|旅游|旅行|游玩|自由行|\d+[天日])", prompt):
        place = match[1]
        if re.search(r"不(?:想|要)?$", prompt[max(0, match.start()-3):match.start()]):
            continue
        if place.startswith("武汉") or place in {"市内", "市区", "附近", "周边", "郊区", "这里", "那里"}:
            continue
        if place.endswith(("公园", "景区", "博物馆", "美术馆", "剧场", "酒店", "寺", "街", "路")):
            continue
        from app.agent_service.travelogue_extractor import extract_place_mentions
        if extract_place_mentions(place):
            continue
        raise UnsupportedDestinationError(f"目前仅支持武汉市内旅行，请确认“{place}”是否为武汉具体地点。")
    if model_city and model_city in prompt and model_city.removesuffix("市") != "武汉":
        # 模型补充只接受原文明示的目的地字段，避免误把出发城市当作目的地。
        if re.search(r"(?:目的地|旅游城市)[为是：:\s]*" + re.escape(model_city), prompt):
            raise UnsupportedDestinationError("目前仅支持武汉市内旅行，请修改目的地。")


def china_today() -> date:
    return datetime.now(timezone(timedelta(hours=8))).date()


def number(text: str) -> int:
    digits = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if text.isdigit():
        return int(text)
    total, current = 0, 0
    for char in text:
        if char in digits:
            current = digits[char]
        elif char in {"十", "百", "千"}:
            total += (current or 1) * {"十": 10, "百": 100, "千": 1000}[char]
            current = 0
    return total + current


class TravelIntent(BaseModel):
    days: int = Field(default=3, ge=1, le=7)
    people: int = Field(default=1, ge=1, le=30)
    budget_amount: float = Field(default=2000, ge=0, allow_inf_nan=False)
    budget_basis: Literal["total", "per_person"] = "total"
    budget_provided: bool = False
    transport_mode: Literal["transit", "driving", "walking"] = "transit"
    avoid_cross_river: bool = False
    needs_hotel: bool = False
    budget_includes_hotel: bool = True
    start_date: Optional[date] = None
    origin: Optional[StartLocation] = None
    origin_name: str | None = None
    destination_name: str | None = None
    destination: TripDestination | None = None
    day_constraints: list[DayConstraint] = Field(default_factory=list)
    needs_breakfast: bool = False
    preferences: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    max_daily_visit_min: Optional[int] = Field(default=None, ge=180, le=720)

    @property
    def total_budget(self) -> float:
        return round(self.budget_amount * (self.people if self.budget_basis == "per_person" else 1), 2)

    def mode_for_day(self, day_index: int) -> str:
        constraint = next((c for c in self.day_constraints if c.dayIndex == day_index), None)
        return constraint.transportMode if constraint and constraint.transportMode else self.transport_mode


def explicit_trip_constraints(prompt: str, days: int) -> dict:
    result = {}
    origin = re.search(r"从([^，,。；;\s]{1,40}?)(?:出发|启程)", prompt)
    destination = re.search(r"(?:回到|返回)([^，,。；;\s]{1,40})", prompt)
    if origin and (origin[1] not in _CITY_NAMES or origin[1] == "武汉"):
        result["origin_name"] = origin[1]
    if destination:
        result["destination_name"] = origin[1] if destination[1] in {"起点", "出发点", "原地"} and origin else destination[1]
    constraints = {}
    mode_pattern = r"步行|徒步|打车|出租车|网约车|自驾|开车|公交|地铁|公共交通"
    day_pattern = r"第([一二两三四五六七\d]+)天|首日|第一天|最后一天|后面|后几天|其余几天|之后几天"
    matches = list(re.finditer(day_pattern, prompt))
    for index, match in enumerate(matches):
        clause = prompt[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(prompt)]
        mode = re.search(mode_pattern, re.split(r"[，,。；;]", clause)[0])
        if not mode:
            continue
        selected = (range(2, days + 1) if match[0] in {"后面", "后几天", "其余几天", "之后几天"}
                    else [days if match[0] == "最后一天" else number(match[1]) if match[1] else 1])
        value = "walking" if mode[0] in {"步行", "徒步"} else "driving" if mode[0] in {
            "打车", "出租车", "网约车", "自驾", "开车"} else "transit"
        for day in selected:
            constraints.setdefault(day, {"dayIndex": day})["transportMode"] = value
    # 抵达时间只来自原文，不将“下午三点到站”当成景点的游览时刻。
    arrival = re.search(r"(?:(上午|下午|晚上|中午|凌晨))?([零一二两三四五六七八九十\d]+)"
        r"(?:[:：]([0-5]\d)|点(?:(半)|([零一二两三四五六七八九十\d]+)分?)?)"
        r"(?:左右)?(?:到达|抵达|到)(?:武汉|汉口|武昌|站|机场)", prompt)
    if arrival and not re.search(r"第[二两三四五六七2-7]天[^，,。；;]*$", prompt[:arrival.start()]):
        hour = number(arrival[2])
        if arrival[1] in {"下午", "晚上"} and hour < 12:
            hour += 12
        elif arrival[1] == "中午" and hour < 11:
            hour += 12
        minute = int(arrival[3]) if arrival[3] else 30 if arrival[4] else number(arrival[5]) if arrival[5] else 0
        constraints.setdefault(1, {"dayIndex": 1})["availableFrom"] = f"{hour:02d}:{minute:02d}"
    if constraints:
        result["day_constraints"] = list(constraints.values())
    return result


def explicit_intent(prompt: str) -> dict:
    result = {}
    result["needs_breakfast"] = bool(re.search(r"过早|早餐|早饭", prompt)) and not bool(
        re.search(r"不(?:用|要|需要|安排|吃)?(?:过早|早餐|早饭)", prompt))
    numeral = r"(\d+|[一二两三四五六七八九十]+)"
    match = next((m for m in re.finditer(numeral + r"\s*(?:天|日游(?!玩|览))", prompt)
                  if m.start() == 0 or prompt[m.start()-1] not in {"月", "第"}), None)
    if match:
        result["days"] = number(match[1])
    match = re.search(numeral + r"\s*(?:个)?人", prompt)
    if match:
        result["people"] = number(match[1])
    amount = r"([\d,]+(?:\.\d+)?|[一二两三四五六七八九十百千]+)\s*(万)?"
    def money(raw, unit):
        value = float(raw.replace(",", "")) if re.fullmatch(r"[\d,.]+", raw) else number(raw)
        return value * (10000 if unit else 1)
    match = re.search(r"人均\s*(?:预算|花费|不超过|约|共)?\s*[¥￥]?\s*" + amount, prompt)
    if match:
        result.update(budget_amount=money(match[1], match[2]),
                      budget_basis="per_person", budget_provided=True)
    else:
        match = re.search(r"(?:总预算|预算|总共|合计)\s*(?:为|是|不超过|约)?\s*[¥￥]?\s*" + amount, prompt)
        if match:
            result.update(budget_amount=money(match[1], match[2]),
                          budget_basis="per_person" if re.match(r"\s*(?:元)?\s*(?:/人|每人)", prompt[match.end():]) else "total",
                          budget_provided=True)
    if re.search(r"步行|徒步", prompt) and not re.search(r"不(?:想|要)?步行", prompt):
        result["transport_mode"] = "walking"
    elif re.search(r"自驾|开车|打车|出租车|网约车", prompt):
        result["transport_mode"] = "driving"
    elif re.search(r"公共交通|地铁|公交", prompt):
        result["transport_mode"] = "transit"
    if re.search(r"不跨江|不过江|避免跨江", prompt):
        result["avoid_cross_river"] = True
    elif re.search(r"跨江|过江|轮渡", prompt):
        result["avoid_cross_river"] = False
    if re.search(r"住宿|酒店|住一晚", prompt):
        result["needs_hotel"] = not bool(re.search(r"不(?:用|需要|安排)?(?:住宿|酒店)|无需住宿", prompt))
    if re.search(r"住宿另算|不含住宿|酒店另算", prompt):
        result["budget_includes_hotel"] = False
    preferences = [tag for tag in ("历史文化", "过早", "赏樱", "父母友好", "拍照", "夜景")
                   if tag in prompt or (tag == "父母友好" and "父母" in prompt)]
    if preferences:
        result["preferences"] = preferences
    if re.search(r"老人|长辈|父母", prompt):
        result["preferences"] = list(dict.fromkeys(result.get("preferences", []) + ["父母友好"]))
    for word in ("轻松", "儿童", "小孩"):
        if word in prompt:
            result["preferences"] = list(dict.fromkeys(result.get("preferences", []) + [word]))
    daily_limit = re.search(
        r"(?:每天|每日|单日)(?:的)?\s*(?:(?:游玩|游览|活动|行程)(?:时间|时长)?\s*)?"
        r"(?:最多|不超过|上限(?:为|是)?|控制在)\s*(?:游玩|游览|玩)?\s*"
        r"(\d+(?:\.\d+)?|[一二两三四五六七八九十]+)\s*(小时|分钟)", prompt)
    if daily_limit:
        raw, unit = daily_limit.groups()
        amount = float(raw) if re.fullmatch(r"\d+(?:\.\d+)?", raw) else number(raw)
        result["max_daily_visit_min"] = round(amount * (60 if unit == "小时" else 1))
    match = re.search(r"(20\d{2})[年/-](\d{1,2})[月/-](\d{1,2})日?", prompt)
    if match:
        result["start_date"] = date(*map(int, match.groups()))
        remaining = prompt[match.end():]
        full_end = re.match(r"\s*(?:至|到|和|—|~|～|-)\s*(20\d{2})[年/-](\d{1,2})[月/-](\d{1,2})日?", remaining)
        end = re.match(r"\s*(?:至|到|和|—|~|～|-)\s*(?:(\d{1,2})月)?(\d{1,2})日", remaining)
        if (full_end or end) and "days" not in result:
            end_date = date(*map(int, full_end.groups())) if full_end else date(
                result["start_date"].year, int(end[1] or result["start_date"].month), int(end[2]))
            result["days"] = (end_date - result["start_date"]).days + 1
    else:
        relative = re.search(r"大后天|后天|明天|今天", prompt)
        if relative:
            result["start_date"] = china_today() + timedelta(days={"今天": 0, "明天": 1, "后天": 2, "大后天": 3}[relative[0]])
    result.update(explicit_trip_constraints(prompt, result.get("days", 3)))
    return result


async def parse_intent(prompt, llm, transport_mode="transit", avoid_cross_river=False, *,
                       total_budget=None, transport_override=None, start_date=None, origin=None, people=None,
                       destination=None, day_constraints=None):
    validate_destination(prompt)
    explicit = explicit_intent(prompt)
    if people is not None:
        explicit["people"] = people
    TravelIntent.model_validate(explicit)
    data, warnings, failure_reason = {}, [], None
    if llm.is_configured():
        try:
            data = await llm.complete_json(
                "解析武汉旅行需求，仅输出JSON。字段：days(1-7), people, budget_amount, "
                "budget_basis(total或per_person), budget_provided, transport_mode(transit/driving/walking), "
                "avoid_cross_river, needs_hotel, budget_includes_hotel, preferences, keywords, destination_city。"
                "区分出发城市和游玩目的地；本系统仅支持武汉。"
                "轻松程度和同行人群保留为偏好，不据此编造人数或每日游玩时长。"
                "不清楚的字段省略。budget_amount保留原始金额，不乘人数。keywords仅列原文明确的具体景点或店铺，"
                "不包含武汉等城市名；未指定具体地点时返回空列表，由系统推荐。",
                prompt, validator=lambda value: TravelIntent.model_validate(value))
        except (RuntimeError, ValueError) as error:
            failure_reason = llm_failure_reason(error)
            warnings.append(f"{llm_failure_label(error)}，需求解析已按原文明确信息和默认配置处理。")
    else:
        failure_reason = "LLM_NOT_CONFIGURED"
        warnings.append("未配置大模型，当前使用规则解析和空间算法。")
    data = {**data, "transport_mode": transport_mode, "avoid_cross_river": avoid_cross_river, **explicit}
    validate_destination(prompt, data.get("destination_city"))
    # 日期、起点和硬约束只来自原文或前端确认字段，不能由模型猜测。
    data["start_date"] = start_date or explicit.get("start_date") or china_today()
    data["origin"] = origin
    for field in ("origin_name", "destination_name", "day_constraints"):
        data[field] = explicit.get(field, [] if field == "day_constraints" else None)
    data["destination"] = destination
    if day_constraints is not None:
        data["day_constraints"] = day_constraints
    # 每日时长只接受原文中的明确上限，模型猜测不能变成算法硬约束。
    data["max_daily_visit_min"] = explicit.get("max_daily_visit_min")
    if total_budget is not None:
        data.update(budget_amount=total_budget, budget_basis="total", budget_provided=True)
    elif "budget_amount" not in explicit:
        data.update(budget_amount=2000, budget_basis="total", budget_provided=False)
        warnings.append("未设置预算，暂按系统默认总预算2000元筛选，可在需求中修改。")
    if transport_override is not None:
        data["transport_mode"] = transport_override
        if day_constraints is None:
            data["day_constraints"] = [{**c, "transportMode": transport_override}
                                       for c in data["day_constraints"]]
    return TravelIntent.model_validate(data), warnings, failure_reason
