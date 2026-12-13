import argparse
import asyncio
from collections import Counter
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from app.agent_service import planner_service as planner
from app.core.exporter import export_trip_to_text
from app.services.trip_payload import build_trip_payload
from app.schemas.ai import GenerateGuideRequest
from app.schemas.trip import SaveNodeInput
from app.spatial_engine.scheduler import order_fixed_stops
from app.spatial_engine.transport_estimate import estimate_transport_cost
from app.spatial_engine.coord_transform import haversine_km
from app.services.pois import load_seed_pois
from pydantic import ValidationError


PLACES = ["黄鹤楼", "省博", "江汉路", "武汉大学", "巴公房子", "咸安坊", "归元寺", "晴川阁",
          "昙华林", "武汉科技馆", "武汉动物园", "解放公园", "武汉中山公园", "湖北省图书馆",
          "武汉美术馆（汉口馆）", "横渡长江博物馆", "平和打包厂旧址", "月湖风景区", "武汉规划展示馆", "木兰草原"]
PATTERNS = [
    ("武汉{d}天，先去{a}，再去{b}。", "sequence"),
    ("武汉{d}天，先逛{a}，接着去{b}。", "sequence"),
    ("武汉{d}天，{b}和{a}都去，先去{a}，随后去{b}。", "sequence"),
    ("武汉{d}天，去{a}就够了，不要其他景点。", "exclusive"),
    ("只去{a}，武汉玩{d}天。", "exclusive"),
    ("带父母武汉{d}天，想去{a}，行程不要太赶。", "calm"),
    ("武汉{d}天，去{a}，想慢慢逛。", "calm"),
    ("武汉{d}天，想去{a}，节奏放慢。", "calm"),
    ("武汉{d}天，想去{a}，别安排早餐。", "skip_breakfast"),
    ("武汉{d}天，去{a}，不要安排早餐。", "skip_breakfast"),
    ("武汉{d}天，去{a}，全程打车。", "driving"),
    ("去{a}，武汉{d}天，坐地铁。", "transit"),
    ("武汉{d}天，只去{a}，全程步行。", "walking"),
    ("武汉{d}天，{n}个人去{a}，人均800元。", "people_budget"),
    ("武汉{d}天，{n}个人去{a}，总预算1800元。", "total_budget"),
    ("武汉{d}天，去{a}，不要推荐酒店。", "no_hotel"),
    ("武汉{d}天，去{a}，还需要住宿，住宿另算。", "hotel_outside"),
    ("2027年1月2日开始，武汉{d}天，去{a}。", "date"),
    ("武汉{d}天，去{a}，每天最多玩四小时。", "cap"),
    ("武汉{d}天，想去{a}。", "normal"),
]


def generate():
    for j, (template, rule) in enumerate(PATTERNS):
        for i, a in enumerate(PLACES):
            days = 2 + (i+j) % 3
            b = PLACES[(i+j+7) % len(PLACES)]
            people = 1 + i % 6
            yield "planning", template.format(d=days, a=a, b=b, n=people), dict(rule=rule, days=days, a=a, b=b, people=people)
    for night, rooms, price, people in product(range(1, 6), (1, 2, 3, 5), (0, 120, 360.5, 980.75), (1, 2, 3, 5, 8)):
        yield "lodging_reload", f"第{night}晚，{people}人住{rooms}间，每间¥{price}，保存后再打开", dict(night=night, rooms=rooms, price=price, people=people)
    for mode, people, km in product(("walking", "transit", "driving"), range(1, 8), (0, 0.25, 1.8, 4, 4.01, 6, 9, 10, 10.01, 16, 20, 30, 50, 70, 100, 130, 150)):
        yield "transport", f"{people}人按{mode}走{km}公里", dict(mode=mode, people=people, km=km)
    for days, people, rooms, price, outside in product(range(1, 6), (1, 3, 5, 8), (None, 1, 3, 30), (0, 125.5, 600, None), (False, True)):
        yield "budget", f"{days}天{people}人，末晚房价{price}，房间数{rooms}，另计={outside}", dict(days=days, people=people, rooms=rooms, price=price, outside=outside)
    for anchor, length, variant in product(range(10), range(2, 7), range(5)):
        yield "fixed_route", f"起点{anchor}，明确选择{length}站，录入顺序{variant}", dict(anchor=anchor, length=length, variant=variant)
    for field, tag, values, count in (
        ("daysCount", "guide", (), 0), ("people", "guide", (0, -1, 31, 2.5, "两位"), 20),
        ("rooms", "node", (0, -1, 31, 2.5, "两间"), 20),
    ):
        for value, i in product(values, range(count)):
            yield "validation", f"提交无效{field}={value}，环境{i}", dict(field=field, tag=tag, value=value, i=i)


QUOTAS = {"planning": 400, "lodging_reload": 400, "transport": 350, "budget": 400, "fixed_route": 250, "validation": 200}


class OfflineModel:
    def is_configured(self):
        return False


async def plan_checks(text, f):
    result = await planner.generate_guide_by_prompt(text)
    days = result["days"]
    assert len(days) == f["days"], len(days)
    names = [p["name"] for day in days for p in day["nodes"] if p["nodeType"] == "SCENIC"]
    actual = {"scenic": names, "counts": [sum(p["nodeType"] == "SCENIC" for p in d["nodes"]) for d in days]}
    rule = f["rule"]
    a = planner.normalize_wuhan_place_name(f["a"])
    b = planner.normalize_wuhan_place_name(f["b"])
    assert a in names, actual
    if rule == "sequence":
        assert b in names and names.index(a) < names.index(b), actual
    elif rule == "exclusive":
        assert names == [a], actual
    elif rule == "calm":
        assert all(1 <= n <= 2 for n in actual["counts"]), actual
    elif rule == "skip_breakfast":
        assert not result["parsedIntent"]["needs_breakfast"], result["parsedIntent"]
    elif rule in {"driving", "transit", "walking"}:
        assert all(day["transportMode"] == rule for day in days), actual
    elif rule in {"people_budget", "total_budget"}:
        expected = 800 * f["people"] if rule == "people_budget" else 1800
        assert result["budgetSummary"]["people"] == f["people"] and result["budgetSummary"]["totalBudget"] == expected
    elif rule in {"no_hotel", "hotel_outside"}:
        assert not any(p["nodeType"] == "HOTEL" for day in days for p in day["nodes"])
        assert result["budgetSummary"]["budgetIncludesHotel"] == (rule == "no_hotel")
        nights = sum(len(d.get("lodgings", [])) for d in days)
        assert nights == (len(days) - 1 if rule == "hotel_outside" else 0)
        if rule == "hotel_outside":
            assert result["budgetSummary"]["hotelCostOutsideBudget"] > 0
    elif rule == "date":
        assert days[0]["date"] == "2027-01-02"
    elif rule == "cap":
        assert all(day["scheduleSummary"]["visitMin"] <= 240 for day in days), actual
    return actual


def verify(group, f, catalog, node_results, index):
    if group == "budget":
        return node_results[str(index)]
    if group == "lodging_reload":
        night, rooms, price, people = (f[k] for k in ("night", "rooms", "price", "people"))
        hotel = SimpleNamespace(id=1, sort_order=1, day_index=night, node_type="HOTEL", meal_slot="NONE",
            poi_id="", name="审查酒店", zone_code="", address="", lng=114.3, lat=30.55, start_time="20:30",
            visit_duration_min=30, ticket_price=0, estimated_cost=price, guide_text="", nav_uri="",
            booking_links_json=[], next_route_json={})
        trip = SimpleNamespace(id=1, title="审查行程", city="武汉", days_count=night, plan_mode="spatial_algo",
            total_budget=2000, estimated_cost=price*rooms, summary_text="", saved_map_svg="",
            metrics_json={"_lodgingRooms": {f"{night}:1": rooms}, "_budgetSnapshot": {
                "people": people, "breakdown": {"scenic": 0, "food": 0, "hotel": price*rooms, "transport": 0}}})
        result = build_trip_payload(trip, [hotel])
        assert result["days"][night-1]["nodes"][0]["rooms"] == rooms
        assert result["budgetSummary"]["breakdown"]["hotel"] == price*rooms
        assert f"{rooms} 间" in export_trip_to_text(result).getvalue().decode("utf-8")
    elif group == "fixed_route":
        anchor, length, variant = f["anchor"], f["length"], f["variant"]
        stops = [catalog[(anchor + i*(variant+1)) % len(catalog)] for i in range(length)]
        origin = catalog[(anchor+17) % len(catalog)]
        destination = catalog[(anchor+29) % len(catalog)] if variant % 2 else None
        ordered = order_fixed_stops(stops[::-1], origin, destination)
        assert {p["amap_poi_id"] for p in ordered} == {p["amap_poi_id"] for p in stops}
        def distance(sequence):
            path = [origin, *sequence] + ([destination] if destination else [])
            return sum(haversine_km(a["lng"],a["lat"],b["lng"],b["lat"]) for a,b in zip(path,path[1:]))
        assert distance(ordered) <= min(distance(stops), distance(stops[::-1])) + 1e-9
        return [p["name"] for p in ordered]
    elif group == "transport":
        result = estimate_transport_cost(f["mode"], f["km"]*1000, f["people"])
        assert result["estimatedCost"] >= 0
        if f["mode"] == "walking" or f["km"] == 0:
            assert result["estimatedCost"] == 0
        else:
            assert result["estimatedCost"] > 0
        return result
    else:
        try:
            if f["tag"] == "guide":
                GenerateGuideRequest.model_validate({"prompt": f"武汉行程审查{f['i']}", f["field"]: f["value"]})
            else:
                SaveNodeInput.model_validate({"name": f"住宿审查{f['i']}", "lng": 114.3, "lat": 30.55,
                                              "nodeType": "HOTEL", f["field"]: f["value"]})
        except ValidationError as e:
            assert any(err["loc"] == (f["field"],) for err in e.errors())
        else:
            raise AssertionError("invalid request accepted")
    return "OK"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--node", required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    rows = []
    for group, text, fixture in generate():
        if counts[group] == QUOTAS[group]:
            continue
        counts[group] += 1
        rows.append({"id": len(rows)+1, "group": group, "input": text, "fixture": fixture})
    assert counts == QUOTAS and len({row["input"] for row in rows}) == 2000, counts
    budget_payload = {row["id"]: row["fixture"] for row in rows if row["group"] == "budget"}
    node_results = json.loads(subprocess.check_output(
        [args.node, str(ROOT/"frontend/tests/reviewBudget.mjs")],
        input=json.dumps(budget_payload).encode("utf-8")))
    catalog = [p for p in load_seed_pois() if p["category"] == "SCENIC"]
    async def run():
        with patch.object(planner, "LlmClient", OfflineModel), patch("app.agent_service.travel_tools.AmapClient",
                 return_value=SimpleNamespace(api_key="")), (args.output/"cases.jsonl").open("w", encoding="utf-8") as log:
            tally = Counter()
            for row in rows:
                try:
                    if row["group"] == "planning":
                        actual = await plan_checks(row["input"], row["fixture"])
                    else:
                        actual = verify(row["group"], row["fixture"], catalog, node_results, row["id"])
                        if row["group"] == "budget":
                            assert actual["passed"], actual
                    row.update(status="pass", actual=actual)
                except Exception as error:
                    row.update(status="fail", error=f"{type(error).__name__}: {error}")
                tally[row["group"], row["status"]] += 1
                log.write(json.dumps(row, ensure_ascii=False)+"\n")
            summary = {group: {status: tally[group, status] for status in ("pass", "fail")} for group in QUOTAS}
            (args.output/"summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            print(summary)
    asyncio.run(run())


if __name__ == "__main__":
    main()
