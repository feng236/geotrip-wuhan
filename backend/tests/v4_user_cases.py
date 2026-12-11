"""Generate repeatable natural-language cases and run their deterministic assertions."""

import argparse
import csv
import json
import sys
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from app.agent_service.intent_service import explicit_intent
from app.agent_service.travelogue_extractor import extract_place_mentions
from app.core.exporter import export_trip_to_text
from app.schemas.ai import GenerateGuideRequest
from app.schemas.trip import SaveTripRequest
from app.spatial_engine.transport_estimate import estimate_transport_cost
from pydantic import ValidationError


PLACES = [
    ("黄鹤楼", "黄鹤楼公园"),
    ("省博", "湖北省博物馆"),
    ("东湖听涛景区", "东湖生态旅游风景区（听涛景区）"),
    ("昙华林", "昙华林历史文化街区"),
    ("江汉路步行街", "江汉路步行街"),
    ("古德寺", "古德寺"),
    ("黎黄陂路", "黎黄陂路历史风貌街"),
    ("晴川阁", "晴川阁"),
    ("汉口江滩", "汉口江滩公园"),
    ("湖北美术馆", "湖北美术馆"),
]


def cases():
    rows = []

    def add(group, level, text, expected, fixture=None):
        rows.append({"id": f"GT-{len(rows) + 1:03}", "group": group, "complexity": level,
                     "input": text, "expected": expected, "fixture": fixture or {}})

    for (spoken, _), days in product(PLACES, (1, 2, 3, 5)):
        add("intent", "简单", f"武汉玩{days}天，想去{spoken}。", {"days": days})

    for (spoken, _), people, (mode, written) in product(PLACES, (2, 4), (
            ("walking", "全程步行"), ("transit", "坐地铁"), ("driving", "打车"))):
        add("intent", "组合", f"{people}个人在武汉玩2天，想去{spoken}，{written}，人均800元。",
            {"days": 2, "people": people, "transport_mode": mode, "budget_basis": "per_person", "budget_amount": 800})

    for (spoken, _), (origin, arrival), (days, budget) in product(
            PLACES, (("武汉站", "15:00"), ("汉口站", "14:30")), ((2, 1200), (4, 2100))):
        add("intent", "复杂",
            f"我们3个人去武汉玩{days}天，从{origin}出发，第一天{arrival}到武汉，首日打车，最后返回{origin}。"
            f"想去{spoken}，总预算{budget}元，别安排早餐。",
            {"days": days, "people": 3, "origin_name": origin, "destination_name": origin,
             "budget_amount": budget, "budget_basis": "total", "needs_breakfast": False})

    for (spoken, _), (restriction, wants) in product(PLACES, (
            ("只去指定的地方，不要推荐其他景点", False),
            ("也想看看附近的景点，半径2公里", True))):
        expected = {"days": 2, "recommend_nearby": wants, "budget_amount": 50}
        if wants:
            expected["nearby_radius_km"] = 2
        add("intent", "冲突", f"两天武汉，{spoken}必去，总预算50元。{restriction}。", expected)

    for index, (spoken, canonical) in enumerate(PLACES):
        other, other_name = PLACES[(index + 3) % len(PLACES)]
        for text, level, expected_time in (
            (f"去{spoken}。", "简单", None),
            (f"准备逛{spoken}，再去{other}。", "简单", None),
            (f"第一天去{spoken}。第二天去{other}。", "组合", None),
            (f"D1：上午09:30去{spoken}。D2：逛{other}。", "组合", "09:30"),
            (f"第一天上午九点半去{spoken}，第二天去{other}。", "组合", "09:30"),
            (f"Day 1：下午2:15参观{spoken}。Day 2：{other}。", "复杂", "14:15"),
            (f"第一天上午10点必须去{spoken}，晚上不去外地。第二天去{other}。", "复杂", "10:00"),
            (f"第一天去{spoken}。第二天去{other}。\n小贴士：去购物。", "复杂", None),
            (f"第一天去{spoken}，晚上去虚构测试公园。第二天去{other}。", "冲突", None),
            (f"第一天去{spoken}。第二天不要去{other}。", "冲突", None),
        ):
            expected = {"contains": canonical}
            if expected_time:
                expected["time"] = expected_time
            if text.startswith(("第一天", "Day", "D1")):
                expected["day"] = 1
            if "第二天不要去" in text:
                expected["excludes"] = other_name
            add("travelogue", level, text, expected)

    mode_cases = (("walking", "步行"), ("transit", "坐地铁"), ("driving", "打车"))
    for index, (spoken, _) in enumerate(PLACES):
        other = PLACES[(index + 1) % len(PLACES)][0]
        for people, (mode, written) in product((1, 4, 5), mode_cases):
            distance = (3, 6)[index % 2]
            cost = {"walking": 0, "transit": 3 * people,
                    "driving": (10 if distance == 3 else 16) * (2 if people == 5 else 1)}[mode]
            status = {"walking": "free", "transit": "provider_estimate", "driving": "estimate"}[mode]
            add("transport", "组合" if people < 5 else "复杂",
                f"{people}个人，从{spoken}去{other}，想{written}，这一段大概花多少钱？",
                {"transport_mode": mode, "people": people, "estimatedCost": cost, "costStatus": status},
                {"distance_meters": distance * 1000, "provider_fare": 3 if mode == "transit" else None})

    for i, (spoken, canonical) in enumerate(PLACES):
        for kind, description in (
            ("HOTEL", "酒店每间夜有参考价"),
            ("HOTEL", "房价不知道"),
            ("TRANSIT", "这是手动添加的参考车站"),
            ("FOOD", "餐厅不收门票，但有预估餐费"),
            ("SCENIC", "景点免费"),
            ("SCENIC", "景点票价没查到"),
            ("SCENIC", "景点要买票"),
        ):
            hotel = kind == "HOTEL"
            node = {"nodeType": kind, "name": f"{canonical}测试地点", "sortOrder": 1, "startTime": "14:00",
                    "ticketPrice": 0 if description == "景点免费" else 65 if description == "景点要买票" else None,
                    "estimatedCost": 240 if hotel and "有参考价" in description else None}
            expected = {"in_timeline": kind not in {"HOTEL", "TRANSIT"},
                        "has_ticket_unknown": description == "景点票价没查到",
                        "lodging_group": hotel, "reference_group": kind == "TRANSIT"}
            if kind == "SCENIC" and node["ticketPrice"] is not None:
                expected["ticket_amount"] = node["ticketPrice"]
            add("expenses", "复杂" if "不知道" in description or "没查到" in description else "组合",
                f"{spoken}附近加一个地点。{description}，导出时帮我分清楚。", expected,
                {"dayIndex": 1 + i % 2, "node": node})

    for i, (spoken, canonical) in enumerate(PLACES):
        for action, mode, time in (
            ("改成步行再保存", "walking", "09:00"),
            ("第一天改成下午出发", "transit", "15:00"),
            ("打车去，行程另存", "driving", "10:30"),
            ("用原计划，地铁出行", "transit", "08:30"),
            ("晚上再出发，保存为新版", "driving", "18:00"),
        ):
            title = f"{canonical}行程 {action}"
            add("persistence", "复杂", f"{spoken}的行程，{action}，{time}出发。",
                {"title": title, "transport_mode": mode, "available_from": time},
                {"title": title, "transportMode": mode, "dayConstraints": [
                    {"dayIndex": 1 + i % 2, "transportMode": mode, "availableFrom": time}]})

    for spoken, _ in PLACES:
        for text, field, invalid in (
            ("人数填 0", "people", 0), ("预算填负数", "totalBudget", -1),
            ("日期填 2 月 30 日", "startDate", "2027-02-30"),
        ):
            add("validation", "冲突", f"规划{spoken}。{text}。",
                {"rejected_field": field}, {"prompt": f"规划{spoken}。", field: invalid})
    return rows


def verify(case):
    expected = case["expected"]
    if case["group"] == "intent":
        actual = explicit_intent(case["input"])
        return {key: actual.get(key) for key in expected}
    if case["group"] == "transport":
        actual = explicit_intent(case["input"])
        mode, people = actual.get("transport_mode"), actual.get("people")
        return {"transport_mode": mode, "people": people, **{
            key: value for key, value in estimate_transport_cost(mode, people=people, **case["fixture"]).items()
            if key in {"estimatedCost", "costStatus"}}}
    if case["group"] == "expenses":
        node = case["fixture"]["node"]
        text = export_trip_to_text({"days": [{"dayIndex": case["fixture"]["dayIndex"], "nodes": [node]}]}).getvalue().decode("utf-8")
        actual = {"in_timeline": f"[14:00] {node['name']}" in text,
                  "has_ticket_unknown": "门票: 待核实" in text,
                  "lodging_group": "【住宿安排】" in text,
                  "reference_group": "【交通参考站】" in text}
        if "ticket_amount" in expected:
            actual["ticket_amount"] = expected["ticket_amount"] if f"门票: {expected['ticket_amount']}元" in text else None
        return actual
    if case["group"] == "persistence":
        request = SaveTripRequest.model_validate(case["fixture"])
        reopened = SaveTripRequest.model_validate_json(request.model_dump_json())
        return {"title": reopened.title, "transport_mode": reopened.transportMode,
                "available_from": reopened.dayConstraints[0].availableFrom}
    if case["group"] == "validation":
        try:
            GenerateGuideRequest.model_validate(case["fixture"])
        except ValidationError as error:
            return {"rejected_field": error.errors()[0]["loc"][0]}
        return {"rejected_field": None}
    mentions = extract_place_mentions(case["input"])
    match = next((item for item in mentions if item.name == expected["contains"]), None)
    actual = {"contains": match.name if match else None}
    if "time" in expected:
        actual["time"] = match.start_time if match else None
    if "day" in expected:
        actual["day"] = match.day_index if match else None
    if "excludes" in expected:
        actual["excludes"] = expected["excludes"] if all(n.name != expected["excludes"] for n in mentions) else None
    return actual


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = cases()
    assert len(rows) == 500 and len({row["input"] for row in rows}) == len(rows)
    for row in rows:
        try:
            actual = verify(row)
            row.update(actual=actual, status="pass" if actual == row["expected"] else "fail")
        except Exception as error:
            row.update(actual={"error": str(error)}, status="error")
    (args.output / "cases.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with (args.output / "cases.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    from collections import Counter
    print(Counter((row["group"], row["status"]) for row in rows))


if __name__ == "__main__":
    main()
