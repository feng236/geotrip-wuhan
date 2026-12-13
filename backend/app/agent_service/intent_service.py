import re
from app.agent_service.llm_client import llm_failure_label, llm_failure_reason
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field


class UnsupportedDestinationError(ValueError):
    pass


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
    pass


_CITY_NAMES = ("北京 天津 上海 重庆 南京 苏州 杭州 宁波 合肥 福州 厦门 南昌 济南 青岛 "
               "郑州 长沙 广州 深圳 珠海 南宁 海口 三亚 成都 昆明 贵阳 拉萨 西安 兰州 "
               "西宁 银川 乌鲁木齐 呼和浩特 太原 石家庄 沈阳 大连 长春 哈尔滨 "
               "香港 澳门 台北 桂林 丽江 大理 洛阳 宜昌 襄阳 黄石 鄂州 武汉").split()


def validate_destination(prompt, model_city=None):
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
    needs_hotel: bool = False
    hotel_nights: int | None = Field(default=None, ge=0, le=6)
    budget_includes_hotel: bool = True
    start_date: Optional[date] = None
    origin: Optional[StartLocation] = None
    origin_name: str | None = None
    destination_name: str | None = None
    return_period: Literal["morning", "afternoon", "evening"] | None = None
    destination: TripDestination | None = None
    day_constraints: list[DayConstraint] = Field(default_factory=list)
    needs_breakfast: bool = False
    recommend_food: bool = False
    breakfast_self_service: bool = False
    preferences: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    max_daily_visit_min: Optional[int] = Field(default=None, ge=180, le=720)
    recommend_nearby: bool = False
    nearby_anchor_names: list[str] = Field(default_factory=list)
    nearby_radius_km: float | None = Field(default=None, gt=0, le=100)

    @property
    def total_budget(self) -> float:
        return round(self.budget_amount * (self.people if self.budget_basis == "per_person" else 1), 2)

    def mode_for_day(self, day_index: int) -> str:
        constraint = next((c for c in self.day_constraints if c.dayIndex == day_index), None)
        return constraint.transportMode if constraint and constraint.transportMode else self.transport_mode


def explicit_trip_constraints(prompt: str, days: int) -> dict:
    result = {}
    place = r"[^，,。；;\s]{1,40}?"
    origin = re.search(rf"(?:从|由)({place})(?:出发|启程)", prompt)
    if not origin:
        arrival_place = re.search(rf"(?:到达|抵达|到)({place}(?:站|机场|码头))", prompt)
        if arrival_place:
            from app.agent_service.travelogue_extractor import day_markers
            earlier_days = day_markers(prompt[:arrival_place.start()])
            clause = re.split(r"[，,。；;\n]", prompt[:arrival_place.start()])[-1]
            if not any(day > 1 for _, day in earlier_days) and not re.search(r"地铁|公交|换乘|过江", clause):
                origin = arrival_place
    if not origin:
        origin = re.search(rf"(?:^|[，,。；;\s])({place})(?:出发|启程)", prompt)
    destination = re.search(r"(?:回到|返回|回(?!民街|力))([^，,。；;\s]{1,40}?)(?=[，,。；;\s]|$)", prompt)
    if origin and (origin[1] not in _CITY_NAMES or origin[1] == "武汉"):
        result["origin_name"] = origin[1]
    if destination:
        result["destination_name"] = origin[1] if destination[1] in {"起点", "出发点", "原地"} and origin else destination[1]
    constraints = {}
    mode_pattern = r"步行(?!街|区|道)|徒步|打车|出租车|网约车|自驾|开车|公交|地铁|公共交通"
    day_pattern = r"第([一二两三四五六七\d]+)天|首日|最后一天|后几天|其余几天|之后几天|后面(?:都)?|之后(?:都)?|剩余(?:几天)?|其余"
    matches = list(re.finditer(day_pattern, prompt))
    previous_day = 1
    for index, match in enumerate(matches):
        clause = prompt[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(prompt)]
        mode = re.search(mode_pattern, re.split(r"[，,。；;]", clause)[0])
        if not mode:
            continue
        relative = not match[1] and match[0] not in {"首日", "最后一天"}
        selected = (range(previous_day + 1, days + 1) if relative
                    else [days if match[0] == "最后一天" else number(match[1]) if match[1] else 1])
        if not relative:
            previous_day = selected[0]
        value = "walking" if mode[0] in {"步行", "徒步"} else "driving" if mode[0] in {
            "打车", "出租车", "网约车", "自驾", "开车"} else "transit"
        for day in selected:
            constraints.setdefault(day, {"dayIndex": day})["transportMode"] = value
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
    elif origin and re.search(r"(?:^|[，。；\n])\s*(?:(?:第[一1]天|首日)\s*)?下午\s*$",
                              prompt[:origin.start()]):
        constraints.setdefault(1, {"dayIndex": 1})["availableFrom"] = "12:00"
    if constraints:
        result["day_constraints"] = list(constraints.values())
    return result


_BREAKFAST = r"(?:过早|早餐|早饭)"


def explicit_breakfast(prompt: str) -> dict:
    negative = rf"(?:别|不要|不用|不需要|不想|不|无需|免去|跳过|省略)\s*(?:再|给我们|给我|帮我)?\s*(?:安排|预留|准备|吃)?\s*{_BREAKFAST}|{_BREAKFAST}\s*(?:不用安排|不安排|不要安排|别安排|跳过|不吃)"
    own = rf"{_BREAKFAST}\s*(?:自己解决|自行解决|自己安排|自带|自理)|(?:自带|自备)\s*{_BREAKFAST}"
    positive = (rf"(?:想|想要|需要|要|安排|预留|推荐|找|吃|去|计划|希望)[^，,。；;！？!?\n]{{0,10}}{_BREAKFAST}"
                rf"|{_BREAKFAST}\s*(?:还是要吃|要吃|得吃|要安排|请安排|(?:之后|后)\s*(?:再|就)?\s*(?:去|参观|游览|逛|出发))")
    choices = set()
    for clause in re.split(r"[，,。；;！？!?\n]|但是|不过|但", prompt):
        if re.search(negative, clause):
            choices.add("skip")
        elif re.search(own, clause):
            choices.add("self")
        elif re.search(positive, clause):
            choices.add("include")
    if len(choices) != 1:
        return {}
    choice = choices.pop()
    return {"needs_breakfast": choice != "skip", "breakfast_self_service": choice == "self"}


def explicit_intent(prompt: str) -> dict:
    result = {}
    nearby_text = re.sub(r"周围|周遭", "附近", prompt)
    only_visits = re.finditer(r"(?<!不)(?<!不是)(?<!并非)(?<!不仅)(?<!不想)(?<!仅)"
        r"(?:只|仅仅?)(?:想|要)?(?:去|逛|参观|游览)([^，,。；;]*)", nearby_text)
    exclusive = any(not re.search(r"(?:附近|周边)(?:的)?(?:玩|游玩|逛|游览|景点)", m[1]) for m in only_visits)
    exclusive |= bool(re.search(
        r"不(?:用|要|需要)?(?:再)?(?:推荐|安排|增加|添加|补充)[^，,。；;]{0,12}(?:其他|其它|景点)|"
        r"(?:^|[，,。；;！？!?]\s*)(?:别要|不要|不用|不需要)(?:再要)?(?:其他|其它)(?:的)?(?:景点|游览点)|"
        r"不(?:在|去)?(?:附近|周边)(?:玩|逛|游玩)", nearby_text))
    if exclusive:
        result["recommend_nearby"] = False
    elif re.search(
        r"(?:附近|周边)(?:的)?\s*(?:玩|游玩|逛|游览|景点|好玩|[一二两三四五六七\d]+天)|"
        r"(?:推荐|安排|规划|看看|逛逛)[^，,。；;]{0,12}(?:附近|周边)(?:的)?(?:景点|游玩|行程)", nearby_text):
        result["recommend_nearby"] = True
    radius = re.search(r"(?:半径|方圆)\s*(\d+(?:\.\d+)?)\s*(公里|千米|km|米)|"
                       r"(\d+(?:\.\d+)?)\s*(公里|千米|km|米)(?:内|以内)", prompt, re.I)
    if radius:
        amount, unit = (radius[1], radius[2]) if radius[1] else (radius[3], radius[4])
        result["nearby_radius_km"] = float(amount) / (1000 if unit == "米" else 1)
    result.update(explicit_breakfast(prompt))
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
    if re.search(r"步行(?!街|区|道)|徒步", prompt) and not re.search(r"不(?:想|要)?步行", prompt):
        result["transport_mode"] = "walking"
    elif re.search(r"自驾|开车|打车|出租车|网约车", prompt):
        result["transport_mode"] = "driving"
    elif re.search(r"公共交通|地铁|公交", prompt):
        result["transport_mode"] = "transit"
    stay = re.search(r"(?:住|住宿|连住)\s*([0-9一二两三四五六七八九十]+)\s*晚", prompt)
    if re.search(r"(?:不需要|不想|不用|不要|无需|别|不)(?:再|帮我|给我)?(?:安排|找|预订|订|推荐|考虑|管)?(?:住宿|酒店|宾馆|民宿)"
                 r"|(?:酒店|住宿|宾馆|民宿)(?:我|我们)?(?:已经|已|自己|自行|自理|不用|不需要|别|先别)"
                 r"|(?:自己|自行|已经|已)(?:安排|订|预订|找)(?:了|好|好了)?(?:住宿|酒店|宾馆|民宿)|回家住|不住酒店", prompt):
        result["needs_hotel"] = False
    elif stay:
        result["hotel_nights"] = min(6, number(stay[1]))
        result["needs_hotel"] = result["hotel_nights"] > 0
    elif re.search(r"(?:需要|想要|安排|推荐|帮我找|想住|住)(?:一[家间个]|附近的?|个)?(?:住宿|酒店|宾馆|民宿)", prompt):
        result["needs_hotel"] = True
    elif not re.search(r"住|酒店|宾馆|民宿|过夜|旅馆", prompt):
        result["needs_hotel"] = False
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
    if re.search(r"不要太赶|别太赶|不想太赶|不赶行程|慢慢逛|节奏放慢", prompt):
        result["preferences"] = list(dict.fromkeys(result.get("preferences", []) + ["轻松"]))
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


def _strict_object(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _nullable(kind, **constraints):
    return {"type": [kind, "null"], **constraints}


_MODE = _nullable("string", enum=["transit", "driving", "walking", None])
_CLOCK = _nullable("string", pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
INTENT_OUTPUT_SCHEMA = _strict_object({
    "days": _nullable("integer", minimum=1, maximum=7),
    "people": _nullable("integer", minimum=1, maximum=30),
    "budget_amount": _nullable("number", minimum=0),
    "budget_basis": _nullable("string", enum=["total", "per_person", None]),
    "transport_mode": _MODE,
    **{key: _nullable("boolean") for key in (
        "budget_provided", "needs_hotel", "budget_includes_hotel", "needs_breakfast",
        "breakfast_self_service", "recommend_nearby", "recommend_food")},
    **{key: _nullable("string") for key in ("destination_city", "origin_name", "return_location_name")},
    "start_date": _nullable("string", pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    "return_period": _nullable("string", enum=["morning", "afternoon", "evening", None]),
    **{key: _nullable("array", items={"type": "string"})
       for key in ("preferences", "keywords", "nearby_anchor_names")},
    "nearby_radius_km": _nullable("number", exclusiveMinimum=0, maximum=100),
    "day_constraints": _nullable("array", items=_strict_object({
        "dayIndex": {"type": "integer", "minimum": 1, "maximum": 7},
        "transportMode": _MODE, "availableFrom": _CLOCK, "availableUntil": _CLOCK,
    })),
})


def normalize_model_intent(value):
    return {key: item for key, item in value.items() if item is not None}


_INTENT_PROMPT = (Path(__file__).parent / "prompts" / "intent_prompt.txt").read_text(encoding="utf-8")


async def parse_intent(prompt, llm, transport_mode="transit", *,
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
                _INTENT_PROMPT.replace("{today}", china_today().isoformat()),
                prompt, schema=INTENT_OUTPUT_SCHEMA,
                validator=lambda value: TravelIntent.model_validate(normalize_model_intent(value)))
            data = normalize_model_intent(data)
            if "return_location_name" in data:
                data["destination_name"] = data.pop("return_location_name")
        except (RuntimeError, ValueError) as error:
            failure_reason = llm_failure_reason(error)
            warnings.append(f"{llm_failure_label(error)}，需求解析已按原文明确信息和默认配置处理。")
    else:
        failure_reason = "LLM_NOT_CONFIGURED"
        warnings.append("未配置大模型，当前使用规则解析和空间算法。")
    model_constraints = data.get("day_constraints") or []
    data = {"transport_mode": transport_mode, **data, **explicit}
    validate_destination(prompt, data.get("destination_city"))
    data["start_date"] = start_date or data.get("start_date") or china_today()
    data["origin"] = origin
    for field in ("origin_name", "destination_name"):
        name = data.get(field)
        if name and (name not in prompt or name in _CITY_NAMES or name.endswith(("附近", "周边", "周围", "一带"))):
            data[field] = None
    merged = {c["dayIndex"]: dict(c) for c in model_constraints}
    for c in explicit_trip_constraints(prompt, data.get("days", 3)).get("day_constraints", []):
        merged[c["dayIndex"]] = {**merged.get(c["dayIndex"], {}), **c}
    data["day_constraints"] = [merged[i] for i in sorted(merged) if i <= data.get("days", 3)]
    data["destination"] = destination
    if day_constraints is not None:
        data["day_constraints"] = day_constraints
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
