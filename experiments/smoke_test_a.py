"""成员 A 模块一键自测脚本（无需启动服务、无需数据库）.

用法（在仓库根目录执行）：
    backend\\.venv\\Scripts\\python.exe experiments/smoke_test_a.py

它会用 FastAPI 内置测试客户端直接调用 A 的三个核心接口，逐项打印 PASS / FAIL：
  1. GET  /api/health              服务与配置是否正常
  2. GET  /api/spatial/vector-map  内置矢量地图 / 50 条空间节点 / 攻略模板
  3. POST /api/spatial/plan-route  多目标规划（防跨江 + 权重 + 预算 + SVG）
  4. POST /api/spatial/amap-route  高德真实道路折线（步行 / 公交 / 驾车）
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    """记录一条检查结果并即时打印."""
    if ok:
        PASSED.append(name)
        print(f"[PASS] {name}" + (f"  {detail}" if detail else ""))
    else:
        FAILED.append(name)
        print(f"[FAIL] {name}" + (f"  {detail}" if detail else ""))
    return ok


def main() -> int:
    client = TestClient(app)
    settings = get_settings()

    print("=" * 78)
    print("智迹·武汉 · 成员 A（数据集成 / 空间算法 / 高德接口）自测")
    print("=" * 78)

    # ---------- 0. 配置自检 ----------
    check(
        "高德 Web 服务 Key 已配置",
        bool(settings.AMAP_WEB_SERVICE_KEY),
        "（未配置则 amap-route 只能走测地线降级）" if not settings.AMAP_WEB_SERVICE_KEY else "",
    )

    # ---------- 1. 探活 ----------
    health = client.get("/api/health")
    check("GET /api/health 返回 200", health.status_code == 200)
    if health.status_code == 200:
        body = health.json()
        check("统一响应结构含 code/message/data", {"code", "message", "data"} <= body.keys())
        pg = body.get("data", {}).get("postgisVersion", "")
        print(f"        PostGIS：{pg}（离线自测显示 unavailable 属正常）")

    # ---------- 2. 内置矢量地图 ----------
    vm_res = client.get("/api/spatial/vector-map")
    vm_ok = check("GET /api/spatial/vector-map 返回 200", vm_res.status_code == 200)
    if vm_ok:
        vm = vm_res.json().get("data", {})
        pois = vm.get("pois", [])
        templates = vm.get("guideTemplates", [])
        features = vm.get("geojson", {}).get("features", [])
        check("空间节点 ≥ 50 条", len(pois) >= 50, f"实际 {len(pois)} 条")
        check("攻略模板 ≥ 6 条", len(templates) >= 6, f"实际 {len(templates)} 条")
        check("GeoJSON 要素 ≥ 55 个", len(features) >= 55, f"实际 {len(features)} 个")
        cats = {}
        for p in pois:
            cats[p.get("category", "?")] = cats.get(p.get("category", "?"), 0) + 1
        check(
            "四类节点齐全（SCENIC/FOOD/BREAKFAST/HOTEL）",
            {"SCENIC", "FOOD", "BREAKFAST", "HOTEL"} <= set(cats),
            str(cats),
        )
        missing = [
            p["name"]
            for p in pois
            if not p.get("guide_text") or float(p.get("ticket_price", -1)) < 0
        ]
        check("每条节点都有门票与攻略建议文字", not missing, f"缺失 {missing[:3]}" if missing else "")
    else:
        pois = []

    # ---------- 3. 多目标路径规划 ----------
    candidates = [p for p in pois if p.get("category") == "SCENIC"] or pois
    plan_payload = {
        "daysCount": 3,
        "maxBudget": 2000,
        "preferences": ["历史文化", "过早", "父母友好"],
        "avoidCrossRiver": True,
        "transportMode": "transit",
        "weights": {"distance": 0.35, "time": 0.25, "cost": 0.2, "preference": 0.2},
        "pois": [
            {
                "name": p["name"],
                "lng": p["lng"],
                "lat": p["lat"],
                "ticket_price": p.get("ticket_price", 0),
                "visit_duration_min": p.get("visit_duration_min", 90),
                "category": p.get("category"),
                "rating": p.get("rating", 4.6),
                "tags": p.get("tags", []),
            }
            for p in candidates[:12]
        ],
    }
    plan_res = client.post("/api/spatial/plan-route", json=plan_payload)
    plan_ok = check("POST /api/spatial/plan-route 返回 200", plan_res.status_code == 200)
    if plan_ok:
        plan = plan_res.json().get("data", {})
        days = plan.get("days", [])
        metrics = plan.get("optimizationMetrics", {})
        check("按 daysCount 返回分天结果", len(days) == 3, f"实际 {len(days)} 天")
        check(
            "各天有中文片区摘要 + 跨江次数",
            all(d.get("zoneSummary") and "次跨江" in d["zoneSummary"] for d in days),
            str([d.get("zoneSummary") for d in days]),
        )
        check(
            "节点字段完整（门票/时长/攻略/高德链接）",
            all(
                {"ticketPrice", "visitDurationMin", "guideText", "navUri"} <= n.keys()
                for d in days
                for n in d.get("nodes", [])
            ),
        )
        check(
            "优化指标齐全且里程下降",
            {"naiveDistanceKm", "optimizedDistanceKm", "distanceReductionPct"} <= metrics.keys()
            and metrics["optimizedDistanceKm"] <= metrics["naiveDistanceKm"],
            f"{metrics.get('naiveDistanceKm')} → {metrics.get('optimizedDistanceKm')} km"
            f"（降 {metrics.get('distanceReductionPct')}%）",
        )
        check(
            "防跨江生效：优化后跨江次数 ≤ 基线",
            metrics.get("optimizedCrossRiverCount", 99) <= metrics.get("naiveCrossRiverCount", -1),
            f"{metrics.get('naiveCrossRiverCount')} → {metrics.get('optimizedCrossRiverCount')}",
        )
        budget = plan.get("budgetSummary", {})
        check(
            "预算汇总含门票/餐饮/住宿/交通明细",
            {"scenic", "food", "hotel", "transport"} <= set(budget.get("breakdown", {})),
            str(budget.get("breakdown")),
        )

        # 约束求解：单日时长配额 / 预算上限 / 餐饮住宿挂载
        sel = plan.get("selectionSummary", {})
        check("返回约束求解摘要 selectionSummary", bool(sel) and "pointsPerDayCap" in sel)
        cap = sel.get("pointsPerDayCap", 99)
        scenic_per_day = [
            sum(1 for n in d.get("nodes", []) if n.get("nodeType") == "SCENIC") for d in days
        ]
        check(
            "每天景点数不超过单日时长配额",
            all(c <= cap for c in scenic_per_day),
            f"{scenic_per_day} ≤ {cap}",
        )
        check(
            "总花费未突破预算上限",
            not budget.get("isOverBudget", False),
            f"{budget.get('estimatedTotalCost')} / {budget.get('totalBudget')}",
        )
        check(
            "两处成本口径一致（选择层 vs 汇总层）",
            abs(float(sel.get("estimatedTotalCost", -1)) - float(budget.get("estimatedTotalCost", 0))) < 1.0,
            f"{sel.get('estimatedTotalCost')} vs {budget.get('estimatedTotalCost')}",
        )
        check(
            "每天挂载了餐饮节点（过早 + 正餐）",
            all(any(n.get("nodeType") == "FOOD" for n in d.get("nodes", [])) for d in days),
        )
        hotel_nodes = [
            n for d in days for n in d.get("nodes", []) if n.get("nodeType") == "HOTEL"
        ]
        check(
            "住宿按夜挂载（nights = days - 1）",
            len(hotel_nodes) == len(days) - 1,
            f"{len(hotel_nodes)} 个住宿节点 / {len(days)} 天",
        )

        # 与 D 的保存契约同名别名（trips / trip_nodes 可直接落库）
        check(
            "落库别名字段齐全",
            {"estimatedCost", "totalBudget", "metrics", "savedMapSvg", "planMode", "nodes"}
            <= plan.keys(),
        )
        check(
            "estimatedCost 与 budgetSummary 口径一致",
            plan.get("estimatedCost") == budget.get("estimatedTotalCost"),
            f"{plan.get('estimatedCost')} == {budget.get('estimatedTotalCost')}",
        )
        check(
            "扁平节点可直接写 trip_nodes（dayIndex + 顶层经纬度）",
            bool(plan.get("nodes"))
            and all({"dayIndex", "lng", "lat"} <= n.keys() for n in plan["nodes"]),
            f"{len(plan.get('nodes', []))} 个节点",
        )
        svg = plan.get("vectorMapSvg", "")
        check("返回可保存的内置矢量路线 SVG", svg.startswith("<svg") and "</svg>" in svg, f"{len(svg)} 字节")

    # ---------- 4. 高德真实路径 ----------
    amap_nodes = [
        {"name": "黄鹤楼公园", "lng": 114.302556, "lat": 30.544639},
        {"name": "湖北省博物馆", "lng": 114.365310, "lat": 30.561220},
        {"name": "武汉大学（樱花大道）", "lng": 114.364500, "lat": 30.536300},
    ]
    for mode in ("walking", "transit", "driving"):
        res = client.post(
            "/api/spatial/amap-route",
            json={"dayIndex": 1, "transportMode": mode, "nodes": amap_nodes},
        )
        if not check(f"POST /amap-route [{mode}] 返回 200", res.status_code == 200):
            continue
        data = res.json()["data"]
        nodes = data["nodes"]
        legs = [n["nextRoute"] for n in nodes if n.get("nextRoute")]
        summary = data.get("routeSummary", {})
        check(
            f"[{mode}] 每段都带折线与耗时",
            legs and all(l.get("polyline") and l.get("durationMin") for l in legs),
            f"{len(legs)} 段",
        )
        real = [l for l in legs if l.get("source") == "amap"]
        check(
            f"[{mode}] 使用高德真实道路折线",
            len(real) == len(legs),
            f"高德段 {len(real)}/{len(legs)}，降级原因 {summary.get('fallbackReasons')}",
        )
        if real:
            pts = real[0].get("pointCount", 0)
            check(f"[{mode}] 折线为多点真实道路（>10 点）", pts > 10, f"{pts} 点")
            print(
                f"        首段：{real[0]['distanceMeters']} m / {real[0]['durationMin']} min"
                + (
                    f" / {real[0]['transit']['lineSummary']}"
                    if real[0].get("transit")
                    else ""
                )
            )

    # ---------- 汇总 ----------
    print("-" * 78)
    total = len(PASSED) + len(FAILED)
    print(f"合计 {total} 项：PASS {len(PASSED)} / FAIL {len(FAILED)}")
    if FAILED:
        print("失败项：" + "；".join(FAILED))
        return 1
    print("全部通过 ✅  可以把这份输出截图放进个人报告的验证章节。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
