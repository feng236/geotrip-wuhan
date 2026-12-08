"""B 模块需求解析：人数和预算口径由代码计算。"""

import re
from app.agent_service.llm_client import llm_failure_label, llm_failure_reason
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field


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
    avoid_cross_river: bool = True
    needs_hotel: bool = False
    budget_includes_hotel: bool = True
    start_date: Optional[date] = None
    preferences: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)

    @property
    def total_budget(self) -> float:
        return round(self.budget_amount * (self.people if self.budget_basis == "per_person" else 1), 2)


def explicit_intent(prompt: str) -> dict:
    result = {}
    numeral = r"(\d+|[一二两三四五六七八九十]+)"
    match = re.search(numeral + r"\s*(?:天|日游(?!玩|览))", prompt)
    if match and (match.start() == 0 or prompt[match.start()-1] != "月"):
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
    elif re.search(r"自驾|开车", prompt):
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
    return result


async def parse_intent(prompt, llm, transport_mode="transit", avoid_cross_river=True, *,
                       total_budget=None, transport_override=None):
    explicit = explicit_intent(prompt)
    TravelIntent.model_validate(explicit)
    data, warnings, failure_reason = {}, [], None
    if llm.is_configured():
        try:
            data = await llm.complete_json(
                "解析武汉旅行需求，仅输出JSON。字段：days(1-7), people, budget_amount, "
                "budget_basis(total或per_person), budget_provided, transport_mode(transit/driving/walking), "
                "avoid_cross_river, needs_hotel, budget_includes_hotel, preferences, keywords。"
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
    if total_budget is not None:
        data.update(budget_amount=total_budget, budget_basis="total", budget_provided=True)
    elif "budget_amount" not in explicit:
        data.update(budget_amount=2000, budget_basis="total", budget_provided=False)
        warnings.append("未设置预算，暂按系统默认总预算2000元筛选，可在需求中修改。")
    if transport_override is not None:
        data["transport_mode"] = transport_override
    return TravelIntent.model_validate(data), warnings, failure_reason
