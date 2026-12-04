"""Excel 3-Sheet 结构化行程计划表导出器（成员 C 负责）."""

from io import BytesIO
from typing import Any, Dict


def export_trip_to_excel(trip_data: Dict[str, Any]) -> BytesIO:
    """将完整行程 JSON 导出为包含 3 个工作表的 .xlsx 文件流.

    Sheet 1: 行程总览（含空间算法优化前后里程对比）
    Sheet 2: 每日行程明细表
    Sheet 3: 预算分类汇总表
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    header_fill = PatternFill(start_color="E6F7FF", end_color="E6F7FF", fill_type="solid")
    header_font = Font(bold=True, color="003A8C")

    # --- Sheet 1: 行程总览 ---
    ws_overview = wb.active
    ws_overview.title = "行程总览"
    metrics = trip_data.get("optimizationMetrics", {})
    budget = trip_data.get("budgetSummary", {})
    hotel = trip_data.get("recommendedHotel") or {}

    overview_rows = [
        ("项目名称", trip_data.get("title", "武汉旅游行程")),
        ("目的地城市", trip_data.get("city", "武汉")),
        ("总天数", trip_data.get("daysCount", 0)),
        ("总预算（元）", budget.get("totalBudget", 0)),
        ("预估总花费（元）", budget.get("estimatedTotalCost", 0)),
        ("未优化基线总里程（km）", metrics.get("naiveDistanceKm", 0)),
        ("防跨江优化后总里程（km）", metrics.get("optimizedDistanceKm", 0)),
        ("里程降幅（%）", metrics.get("distanceReductionPct", 0)),
        ("跨江次数对比（基线 → 优化）", f"{metrics.get('naiveCrossRiverCount', 0)} → {metrics.get('optimizedCrossRiverCount', 0)}"),
        ("推荐地理重心酒店", hotel.get("name", "待选定")),
        ("酒店最近地铁站", f"{hotel.get('nearestSubway', '')}（约 {hotel.get('subwayDistMeters', 0)} m）"),
    ]
    ws_overview.append(["指标项", "详情数值"])
    for cell in ws_overview[1]:
        cell.fill = header_fill
        cell.font = header_font
    for row in overview_rows:
        ws_overview.append(list(row))
    ws_overview.column_dimensions["A"].width = 28
    ws_overview.column_dimensions["B"].width = 42

    # --- Sheet 2: 每日行程明细表 ---
    ws_detail = wb.create_sheet(title="每日行程明细表")
    detail_headers = [
        "天数", "序号", "开始时间", "停留(分)", "类型", "用餐时段",
        "地点名称", "所属片区", "详细地址", "经度(GCJ02)", "纬度(GCJ02)",
        "交通方式", "至下一站耗时(分)", "预估费用(元)", "预订状态", "高德导航链接", "备注",
    ]
    ws_detail.append(detail_headers)
    ws_detail.freeze_panes = "A2"
    for cell in ws_detail[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for day in trip_data.get("days", []):
        day_idx = day.get("dayIndex", 1)
        for node in day.get("nodes", []):
            loc = node.get("location", {})
            nxt = node.get("nextRoute") or {}
            ws_detail.append([
                f"Day {day_idx}",
                node.get("sortOrder", 1),
                node.get("startTime", ""),
                node.get("durationMin", 0),
                node.get("nodeType", ""),
                node.get("mealSlot", "NONE"),
                node.get("name", ""),
                node.get("zoneCode", ""),
                node.get("address", ""),
                loc.get("lng", 0),
                loc.get("lat", 0),
                nxt.get("mode", "-"),
                nxt.get("durationMin", 0),
                node.get("estimatedCost", 0),
                "已预订" if node.get("bookingStatus") == 1 else "未预订",
                node.get("navUri", ""),
                node.get("notes", ""),
            ])

    # --- Sheet 3: 预算分类汇总表 ---
    ws_budget = wb.create_sheet(title="预算分类汇总表")
    ws_budget.append(["消费类别", "预算占比(%)", "合计金额(元)"])
    for cell in ws_budget[1]:
        cell.fill = header_fill
        cell.font = header_font
    breakdown = budget.get("breakdown", {})
    total_cost = max(float(budget.get("estimatedTotalCost", 0)), 1.0)
    category_map = {"scenic": "景区门票", "food": "餐饮过早", "hotel": "住宿酒店", "transport": "市内交通"}
    for key, label in category_map.items():
        val = float(breakdown.get(key, 0))
        ws_budget.append([label, round(val / total_cost * 100, 1), val])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output
