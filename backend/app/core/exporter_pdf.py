"""PDF 结构化行程单导出器（支持 Linux/Windows 中文字体安全回退，成员 C 负责）."""

from io import BytesIO
from pathlib import Path
from typing import Any, Dict


def _register_chinese_font() -> str:
    """按优先级查找并注册中文字体，避免容器环境下中文渲染成黑方块."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        Path(__file__).resolve().parents[2] / "assets" / "fonts" / "NotoSansSC-Regular.ttf",
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
    ]
    for font_path in candidates:
        if font_path.exists():
            try:
                pdfmetrics.registerFont(TTFont("GeoTripCN", str(font_path)))
                return "GeoTripCN"
            except Exception:
                continue
    return "Helvetica"


def export_trip_to_pdf(trip_data: Dict[str, Any]) -> BytesIO:
    """生成包含封面摘要、酒店卡片与按天时间轴表格的 A4 PDF 文件流."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_name = _register_chinese_font()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=trip_data.get("title", "GeoTrip-Wuhan"))

    title_style = ParagraphStyle("TitleCN", fontName=font_name, fontSize=16, leading=22, spaceAfter=10)
    h2_style = ParagraphStyle("H2CN", fontName=font_name, fontSize=12, leading=18, spaceBefore=10, spaceAfter=6)
    body_style = ParagraphStyle("BodyCN", fontName=font_name, fontSize=9.5, leading=14)

    elements = [
        Paragraph(f"「智迹·武汉」旅行计划表：{trip_data.get('title', '武汉行程')}", title_style),
    ]

    metrics = trip_data.get("optimizationMetrics", {})
    budget = trip_data.get("budgetSummary", {})
    summary_text = (
        f"总预算：{budget.get('totalBudget', 0)} 元 | "
        f"预估花费：{budget.get('estimatedTotalCost', 0)} 元 | "
        f"防跨江路径优化：里程 {metrics.get('naiveDistanceKm', 0)} km → "
        f"{metrics.get('optimizedDistanceKm', 0)} km（减少 {metrics.get('distanceReductionPct', 0)}%）"
    )
    elements.append(Paragraph(summary_text, body_style))
    elements.append(Spacer(1, 10))

    for day in trip_data.get("days", []):
        elements.append(
            Paragraph(
                f"Day {day.get('dayIndex', 1)} — {day.get('zoneSummary', '')}",
                h2_style,
            )
        )
        table_data = [["时间", "地点名称", "类型", "地址", "花费(元)"]]
        for node in day.get("nodes", []):
            table_data.append([
                node.get("startTime", ""),
                node.get("name", ""),
                node.get("nodeType", ""),
                node.get("address", "")[:28],
                str(node.get("estimatedCost", 0)),
            ])
        table = Table(table_data, colWidths=[52, 130, 62, 175, 58])
        table.setStyle(
            TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6F7FF")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ])
        )
        elements.append(table)
        elements.append(Spacer(1, 8))

    doc.build(elements)
    buffer.seek(0)
    return buffer
