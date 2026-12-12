"""多格式行程成果导出器（Excel 表格 / 纯攻略文本 TXT / 内置矢量路线成图 SVG，成员 D 负责）."""

from io import BytesIO
from typing import Any, Dict

from app.spatial_engine.vector_map import render_route_svg


def _is_dining(node: Dict[str, Any]) -> bool:
    return str(node.get("nodeType", "")).upper() in {"FOOD", "BREAKFAST"}


def _budget_lines(trip_data: Dict[str, Any]) -> list[tuple[str, Any]]:
    budget = trip_data.get("budgetSummary") or {}
    labels = {"scenic": "游览（门票与点位参考消费）", "food": "餐饮", "hotel": "住宿", "transport": "交通"}
    rows = [("预算上限(元)", budget.get("totalBudget", "")),
            ("存档估算总额(元)", budget.get("estimatedTotalCost", ""))]
    legacy = budget.get("legacyBudgetOrigin")
    if budget.get("people") is not None and not (legacy or {}).get("peopleUnknown"):
        rows.append(("出行人数", budget["people"]))
    if budget.get("budgetBasis") == "per_person" and budget.get("perPersonBudget") is not None:
        rows.extend([("预算口径", "按人均预算"), ("人均预算(元)", budget["perPersonBudget"])])
    elif budget.get("budgetBasis") == "total":
        rows.append(("预算口径", "按总预算"))
    rows.extend((f"{label}已知分项(元)", budget.get("breakdown", {}).get(key, ""))
                for key, label in labels.items())
    if legacy:
        rows.extend([
            ("原存档总额(元)", legacy["recordedTotal"]),
            ("原分项可还原合计(元)", legacy["recoveredSubtotal"]),
            ("未对齐金额(原存档总额减原分项，元)", legacy["unmatchedAmount"]),
            ("原出行人数", "未记录" if legacy["peopleUnknown"] else "已记录"),
        ])
    if budget.get("missingTransportLegs"):
        rows.append(("未记录交通费的路段数", budget["missingTransportLegs"]))
    if budget.get("unknownCostPlaces"):
        rows.append(("费用待核实地点", "、".join(budget["unknownCostPlaces"])))
    return rows


def export_trip_to_xlsx(trip_data: Dict[str, Any]) -> BytesIO:
    """导出结构化单表 Excel (.xlsx) 行程计划表（含门票费、游览时长、攻略建议与高德链接）."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "武汉行程计划表"

    headers = [
        "天数", "序号", "开始时间", "类型", "景点/地点名称", "所属片区",
        "门票费(元)", "预计游览时长(分)", "预估消费(元)", "攻略建议文字",
        "交通方式", "下站耗时(分)", "高德导航链接", "到下站交通费(元)", "交通费用口径", "日期",
    ]
    ws.append(headers)
    ws.freeze_panes = "A2"
    lodgings = []
    references = []
    route_details = []

    header_fill = PatternFill(start_color="E6F7FF", end_color="E6F7FF", fill_type="solid")
    header_font = Font(bold=True, color="003A8C")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for day in trip_data.get("days", []):
        day_idx = day.get("dayIndex", 1)
        origin = (trip_data.get("parsedIntent") or {}).get("origin") if day_idx == 1 else None
        if origin:
            route = day.get("originRoute") or {}
            ws.append([f"Day {day_idx}", 0, origin.get("departureTime", ""), "ORIGIN", origin.get("name", "起点"),
                       "", "", "", "", _route_text(route), route.get("mode", ""), route.get("durationMin"), "",
                       route["estimatedCost"] if route.get("estimatedCost") is not None else "待核实",
                       route.get("costNote", ""), day.get("date") or ""])
        for node in day.get("nodes", []):
            if str(node.get("nodeType", "")).upper() == "TRANSIT":
                references.append([day_idx, node.get("name", ""), node.get("guideText", "")])
                continue
            if str(node.get("nodeType", "")).upper() == "HOTEL":
                lodgings.append([day_idx, day.get("date") or "", node.get("name", ""), node.get("address", ""),
                                 node.get("estimatedCost") if node.get("estimatedCost") is not None else "待核实",
                                 node.get("navUri", ""), node.get("rooms")])
                continue
            nxt = node.get("nextRoute") or {}
            if nxt.get("viaStation") or nxt.get("userLine") or nxt.get("manualFare") is not None:
                route_details.append([day_idx, node.get("name", ""), _route_text(nxt)])
            ws.append([
                f"Day {day_idx}",
                node.get("sortOrder", 1),
                node.get("startTime", ""),
                node.get("nodeType", "SCENIC"),
                node.get("name", ""),
                node.get("zoneCode", ""),
                "" if _is_dining(node) else "无门票项" if node.get("nodeType") == "DESTINATION" else
                node.get("ticketPrice") if node.get("ticketPrice") is not None else "待核实",
                node.get("visitDurationMin", 90),
                node.get("estimatedCost") if node.get("estimatedCost") is not None else "待核实",
                node.get("guideText", ""),
                nxt.get("mode", "-"),
                nxt.get("durationMin", 0),
                node.get("navUri", ""),
                (nxt["estimatedCost"] if nxt.get("estimatedCost") is not None else "待核实") if nxt else "",
                nxt.get("costNote") or ("存档金额" if nxt.get("costStatus") == "recorded" else ""),
                day.get("date") or "",
            ])

    ws.column_dimensions["E"].width = 28
    ws.column_dimensions["J"].width = 46
    ws.column_dimensions["M"].width = 42
    if route_details:
        route_sheet = wb.create_sheet("自定交通")
        route_sheet.append(["天数", "出发地点", "至下一站路线"])
        for row in route_details:
            route_sheet.append(row)
        route_sheet.column_dimensions["B"].width = 28
        route_sheet.column_dimensions["C"].width = 80
    wb.create_sheet("预算与费用来源")
    for label, value in _budget_lines(trip_data):
        wb["预算与费用来源"].append([label, value])
    if lodgings:
        lodging_sheet = wb.create_sheet("住宿安排")
        lodging_sheet.append(["晚次", "日期", "酒店", "地址", "参考房价(元/间夜)", "地图导航", "房间数"])
        for entry in lodgings:
            lodging_sheet.append(entry)
    if references:
        reference_sheet = wb.create_sheet("交通参考站")
        reference_sheet.append(["日次", "站点", "备注"])
        for entry in references:
            reference_sheet.append(entry)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _ticket_text(node: Dict[str, Any]) -> str:
    value = node.get("ticketPrice")
    return "待核实" if value is None else f"{value}元"


def _route_text(route: Dict[str, Any]) -> str:
    if not route:
        return "接驳路线待重算"
    modes = {"transit": "公交/地铁", "driving": "驾车/打车", "walking": "步行"}
    transit = route.get("transit") or {}
    line = transit.get("lineSummary") or "、".join(transit.get("lineNames") or [])
    rides = [f"{ride['board']}上车 → {ride.get('line', '')} → {ride['alight']}下车"
             for ride in transit.get("rides", []) if isinstance(ride, dict) and ride.get("board") and ride.get("alight")]
    if rides:
        line = "；换乘：".join(rides)
    via = (route.get("viaStation") or {}).get("name")
    route_details = "；".join(detail for detail in (
        f"经{via}" if via else "", f"自定线路：{route['userLine']}" if route.get("userLine") else "", line
    ) if detail)
    cost = "待核实" if route.get("estimatedCost") is None else f"{route['estimatedCost']}元"
    duration = f"{route['durationMin']}分钟" if route.get("durationMin") is not None else "耗时待确认"
    source = "估算" if route.get("source") in {"estimate", "fallback"} else "高德算路" if route.get("source") == "amap" else "已记录"
    cost_label = "手填费用" if route.get("costStatus") == "manual" else "费用"
    return f"{modes.get(route.get('mode'), '交通')} {route_details}；{duration}；{cost_label}{cost}（{source}）"


def export_trip_to_text(trip_data: Dict[str, Any]) -> BytesIO:
    """导出可保存分享的结构化中文攻略文本 (.txt)."""
    lines = [
        f"==========================================",
        f"  {trip_data.get('title', '智迹·武汉 旅游攻略')}",
        f"==========================================",
    ]
    metrics = trip_data.get("optimizationMetrics") or {}
    if metrics.get("optimizedDistanceKm"):
        lines.append(
            f"空间路径优化：基线 {metrics.get('naiveDistanceKm')} km → 优化后 "
            f"{metrics.get('optimizedDistanceKm')} km（减少 {metrics.get('distanceReductionPct')}%，"
            f"跨江 {metrics.get('naiveCrossRiverCount')} → {metrics.get('optimizedCrossRiverCount')} 次）"
        )
    if trip_data.get("summaryText"):
        lines.append("\n【AI 攻略总览】")
        lines.append(trip_data["summaryText"])
    if trip_data.get("budgetSummary"):
        lines.append("\n【预算与费用来源】")
        lines.extend(f"{label}：{value}" for label, value in _budget_lines(trip_data))

    for day in trip_data.get("days", []):
        lines.append(f"\n--- Day {day.get('dayIndex')} {day.get('date') or ''} ({day.get('zoneSummary', '')}) ---")
        if day.get("transportMode"):
            lines.append("当天交通：" + {"walking": "步行", "driving": "驾车/打车", "transit": "公交/地铁"}[day["transportMode"]])
        origin = (trip_data.get("parsedIntent") or {}).get("origin") if day.get("dayIndex") == 1 else None
        if origin:
            lines.append(f"起点：{origin.get('name', '出发点')}，{origin.get('departureTime', '')}出发；" +
                         _route_text(day.get("originRoute") or {}))
        for node in day.get("nodes", []):
            if str(node.get("nodeType", "")).upper() in {"HOTEL", "TRANSIT"}:
                continue
            lines.append(
                f"{node.get('sortOrder')}. [{node.get('startTime')}] {node.get('name')} "
                + ("| 返程终点" if node.get("nodeType") == "DESTINATION" else
                   f"| 用餐时长: {node.get('visitDurationMin', 90)}分钟" if _is_dining(node) else
                   f"| 门票: {_ticket_text(node)} | 时长: {node.get('visitDurationMin', 90)}分钟")
            )
            if node.get("guideText"):
                lines.append(f"   攻略建议：{node['guideText']}")
            if node.get("navUri"):
                lines.append(f"   高德直连：{node['navUri']}")
            if node.get("nextRoute"):
                lines.append("   前往下一站：" + _route_text(node["nextRoute"]))

    lodgings = [(day, node) for day in trip_data.get("days", []) for node in day.get("nodes", [])
                if str(node.get("nodeType", "")).upper() == "HOTEL"]
    if lodgings:
        lines.append("\n【住宿安排】")
        for day, node in lodgings:
            cost = node.get("estimatedCost")
            price = f"参考 {cost} 元/间夜" if cost is not None else "房价待核实"
            rooms = f" · {node['rooms']} 间" if node.get("rooms") is not None else ""
            lines.append(f"第 {day.get('dayIndex')} 晚 {day.get('date') or ''} · {node.get('name')} · {price}{rooms}")
    references = [(day, node) for day in trip_data.get("days", []) for node in day.get("nodes", [])
                  if str(node.get("nodeType", "")).upper() == "TRANSIT"]
    if references:
        lines.append("\n【交通参考站】")
        for day, node in references:
            lines.append(f"第 {day.get('dayIndex')} 天 · {node.get('name')} · {node.get('guideText', '')}")

    buf = BytesIO("\n".join(lines).encode("utf-8"))
    buf.seek(0)
    return buf


def export_trip_to_svg(trip_data: Dict[str, Any]) -> BytesIO:
    """导出或保存内置矢量地图路线成图 (.svg)."""
    svg_content = trip_data.get("savedMapSvg") or render_route_svg(
        trip_data.get("days", []),
        title=trip_data.get("title", "智迹·武汉 矢量路线成图"),
    )
    buf = BytesIO(svg_content.encode("utf-8"))
    buf.seek(0)
    return buf
