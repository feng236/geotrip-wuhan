"""Exercise natural language inputs through the browser and the live local planning API."""

import asyncio
import json

from websockets.asyncio.client import connect

from browser_v4_support import Tab, base, browser, output, wait_devtools


CASES = [
    ("简单", "武汉玩1天，想去黄鹤楼。", 1, None, None),
    ("组合", "2个人在武汉玩2天，去黄鹤楼和省博，坐地铁，人均800元。", 2, 2, 1600),
    ("复杂", "3个人武汉玩3天，从武汉站出发，第一天下午三点到武汉。第一天打车，第二天地铁，最后返回武汉站。总预算2400元。", 3, 3, 2400),
    ("冲突", "4人在武汉玩1天，总预算50元。上午09:00必须去黄鹤楼，下午14:00必须去江汉路步行街。给午餐留时间。", 1, 4, 50),
]


async def check():
    results = []
    async with connect(wait_devtools(), max_size=24_000_000) as socket:
        tab = Tab(socket)
        await tab.cmd("Page.enable")
        for index, (complexity, prompt, days, people, budget) in enumerate(CASES, 1):
            row = {"id": f"JOIN-{index:02}", "complexity": complexity, "input": prompt}
            try:
                if index > 1:
                    await tab.js("localStorage.clear()")
                await tab.cmd("Page.navigate", url=base + f"/login?case={index}")
                await tab.click(".guest-link")
                await tab.button("规划行程")
                await tab.js("""(() => {
                  const open = XMLHttpRequest.prototype.open;
                  XMLHttpRequest.prototype.open = function(method, url, ...rest) {
                    if (String(url).includes('generate-guide')) {
                      this.addEventListener('load', () => { window.joined = JSON.parse(this.responseText) })
                    }
                    return open.call(this, method, url, ...rest)
                  }
                })()""")
                await tab.js(f'''(() => {{
                  const field = document.querySelector("#guide-prompt");
                  field.value = {json.dumps(prompt, ensure_ascii=False)};
                  field.dispatchEvent(new Event("input", {{bubbles:true}}));
                }})()''')
                await tab.button("生成行程")
                await tab.wait("!!window.joined", "planning API response", timeout=75)
                result = await tab.js("window.joined")
                assert result["code"] == 200, result.get("message")
                data = result["data"]
                await tab.wait('document.querySelector(".schedule-shell")?.checkVisibility()', "schedule visible")
                visible_days = await tab.js('document.querySelectorAll(".day-tab-pill").length')
                actual = {"api_days": len(data["days"]), "visible_days": visible_days,
                          "people": data["budgetSummary"].get("people"),
                          "budget": data["budgetSummary"].get("totalBudget"),
                          "daily_modes": [day.get("transportMode") for day in data["days"]],
                          "names": [node["name"] for day in data["days"] for node in day["nodes"]],
                          "warnings": data.get("warnings", [])}
                row["actual"] = actual
                assert actual["api_days"] == visible_days == days and actual["names"]
                if people is not None:
                    assert actual["people"] == people and actual["budget"] == budget
                if complexity == "复杂":
                    assert data["days"][0]["nodes"][0]["startTime"] >= "15:00"
                    assert data["days"][-1]["nodes"][-1]["nodeType"] == "DESTINATION"
                    assert actual["daily_modes"][:2] == ["driving", "transit"]
                    assert await tab.js('document.querySelector(".route-select").value === "driving"')
                    await tab.click(".day-tab-pill:nth-child(2)")
                    await tab.wait('document.querySelector(".route-select").value === "transit"', "day 2 transit selector")
                if complexity == "冲突":
                    assert any("黄鹤楼" in n for n in actual["names"]) and any("江汉路" in n for n in actual["names"])
                    assert data["budgetSummary"]["isOverBudget"]
                row["status"] = "pass"
            except Exception as exc:
                row.update(status="fail", error=str(exc) or type(exc).__name__)
                await tab.screenshot(f"joined-{index}-failure")
            results.append(row)
            print(row["id"], row["complexity"], row["status"], flush=True)
            (output / "joined-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(output, flush=True)


try:
    asyncio.run(check())
finally:
    browser.terminate()
