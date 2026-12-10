"""Run the v4.0 guest UI checks against the running local frontend in Edge."""
import asyncio
import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request

from websockets.asyncio.client import connect


async def check(profile):
    port_file = profile / "DevToolsActivePort"
    for _ in range(80):
        if port_file.exists():
            port = port_file.read_text(encoding="ascii").splitlines()[0]
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=3) as response:
                tab = next(p for p in json.load(response) if p["type"] == "page")
            break
        await asyncio.sleep(.15)
    else:
        raise RuntimeError("Edge did not start")

    async with connect(tab["webSocketDebuggerUrl"]) as ws:
        serial = 0

        async def cdp(method, **params):
            nonlocal serial
            serial += 1
            await ws.send(json.dumps(dict(id=serial, method=method, params=params)))
            while True:
                message = json.loads(await asyncio.wait_for(ws.recv(), 10))
                if message.get("id") == serial:
                    if "error" in message:
                        raise RuntimeError(message["error"])
                    return message["result"]

        async def js(expr):
            result = await cdp("Runtime.evaluate", expression=expr, returnByValue=True)
            if "exceptionDetails" in result:
                raise AssertionError(result["exceptionDetails"])
            return result["result"].get("value")

        async def ready(expr):
            for _ in range(100):
                if await js(expr):
                    return
                await asyncio.sleep(.15)
            raise AssertionError(expr)

        await cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=2)
        await cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=False)
        await cdp("Page.navigate", url="http://127.0.0.1:5173/login")
        await ready('!!document.querySelector(".guest-link")')
        await asyncio.sleep(1.7)
        for width in (1860, 1440, 390):
            await cdp("Emulation.setDeviceMetricsOverride", width=width, height=900, deviceScaleFactor=1, mobile=False)
            assert await js('document.querySelector(".auth-box .el-input__wrapper").getBoundingClientRect().height >= 44')
            assert await js('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
            if width > 900:
                assert await js('''(() => {
                  const form = document.querySelector(".auth-box").getBoundingClientRect();
                  const gallery = document.querySelector(".login-right").getBoundingClientRect();
                  const gap = gallery.left - form.right;
                  return form.width >= 420 && gap >= 65 && gap <= 175;
                })()''')
                await ready('''(() => {
                  const title = document.querySelector(".scenic-title-block").getBoundingClientRect();
                  const cards = [...document.querySelectorAll(".scenic-card")];
                  return cards.length > 0 && cards.every(card => card.getBoundingClientRect().top >= title.bottom - 2);
                })()''')
            for mode in (2, 1):
                await js(f'document.querySelector(".auth-mode-tabs button:nth-child({mode})").click()')
                count = 3 if mode == 2 else 2
                await ready(f'document.querySelectorAll(".auth-box input").length === {count}')
                if target := os.environ.get("GEOTRIP_ARTIFACTS"):
                    images = Path(target)
                    images.mkdir(parents=True, exist_ok=True)
                    shot = await cdp("Page.captureScreenshot", format="png")
                    (images / f"{'register' if mode == 2 else 'login'}-{width}.png").write_bytes(base64.b64decode(shot["data"]))
        await cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=False)
        await js('document.querySelector(".guest-link").click()')
        await ready('!!document.querySelector(".vector-surface svg")')
        assert await js('!document.querySelector(".summary-line") && document.querySelector(".budget-overview strong").getClientRects().length && document.querySelector(".budget-chips-row").getClientRects().length')
        await js('document.querySelector(".trip-title-btn").click()')
        await ready('!!document.querySelector(".trip-title-input")')
        await js('''(() => {
          const input = document.querySelector(".trip-title-input");
          input.value = "陪父母走武汉三镇：黄鹤楼、武昌古城、东湖听涛和汉口老租界".repeat(3);
          input.dispatchEvent(new Event("input", {bubbles:true}));
          input.dispatchEvent(new KeyboardEvent("keydown", {key:"Enter", bubbles:true}));
        })()''')
        await ready('document.querySelector(".trip-title-btn")?.title.includes("汉口老租界")')
        for width in (320, 360, 390):
            await cdp("Emulation.setDeviceMetricsOverride", width=width, height=844, deviceScaleFactor=1, mobile=False)
            await asyncio.sleep(.5)
            assert await js("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
            geometry = await js('''(() => {
              const list = document.querySelector(".deck-scroll-wrap");
              const cards = [...list.querySelectorAll(".spot-card")];
              const footer = document.querySelector(".right-map").getBoundingClientRect().top;
              const box = list.getBoundingClientRect();
              return {footer, bounds:[box.top,box.bottom], cards: cards.map(card => {
                const r = card.getBoundingClientRect(); return [r.top,r.bottom,r.height];
              })};
            })()''')
            low, high = geometry["bounds"]
            assert len(geometry["cards"]) > 1 and all(
                height > 30 and top >= low - 1 and bottom <= high + 1 and bottom < geometry["footer"]
                for top, bottom, height in geometry["cards"]
            ), f"schedule clipped at {width}px: {geometry}"
        assert await js('''(() => {
          const row = document.querySelector(".day-pills-row");
          const pills = [...row.querySelectorAll(".day-tab-pill")];
          return row.scrollWidth > row.clientWidth && pills.length >= 3 &&
            pills.every(item => item.offsetTop === pills[0].offsetTop);
        })()''')
        await js('document.querySelector(".day-pills-row").scrollLeft = 600')
        await ready('document.querySelector(".day-pills-row").scrollLeft > 0')
        await js('document.querySelectorAll(".day-tab-pill")[2].click()')
        await ready('document.querySelectorAll(".day-tab-pill")[2].getAttribute("aria-pressed") === "true"')
        await ready('document.querySelector(".leg-options")?.textContent.includes("查交通路线")')
        collapsed_leg = await js('''(() => {
          const leg = document.querySelector(".travel-connector");
          return {closed: !leg.open, before: leg.previousElementSibling.classList.contains("spot-card"),
            after: leg.nextElementSibling.classList.contains("spot-card"),
            visible: leg.querySelector(".leg-options button").checkVisibility()};
        })()''')
        assert collapsed_leg == {"closed": True, "before": True, "after": True, "visible": False}, collapsed_leg
        assert await js('!document.querySelector(".deck-list").textContent.includes("赴下一站约 18 分钟")')
        await js('document.querySelector(".right-map").scrollIntoView({block:"center"})')
        assert await js('document.querySelector(".atlas-caption").textContent.includes("不用于导航")')
        await ready('document.querySelector(".atlas-stop-picker select")?.options.length > 1')
        await js('''(() => {
          const picker = document.querySelector(".atlas-stop-picker select");
          picker.selectedIndex = 1;
          picker.dispatchEvent(new Event("change", {bubbles:true}));
        })()''')
        await ready('!!document.querySelector(".node-detail-float")')
        await js('document.querySelector(".node-detail-float .close-x").click()')
        box = 'document.querySelector(".vector-surface svg").getAttribute("viewBox")'
        initial = await js(box)
        x, y = await js('''(() => {
          const r=document.querySelector(".vector-surface").getBoundingClientRect();
          return [r.x+r.width/2,r.y+r.height/2];
        })()''')
        for event, gap in (("touchStart",25), ("touchMove",62), ("touchEnd",0)):
            points = [dict(x=x-gap,y=y,id=1),dict(x=x+gap,y=y,id=2)] if gap else []
            await cdp("Input.dispatchTouchEvent", type=event, touchPoints=points)
        await ready(box + " !== " + json.dumps(initial))
        await js('document.querySelector(".vector-reset").click()')
        await ready(box + " === " + json.dumps(initial))
        assert await js('document.querySelectorAll(".vector-controls button").length === 1')
        await cdp("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=-120)
        await ready(box + " !== " + json.dumps(initial))
        await js('document.querySelector(".vector-reset").click()')
        await ready(box + " === " + json.dumps(initial))
        if target := os.environ.get("GEOTRIP_ARTIFACTS"):
            images = Path(target)
            images.mkdir(parents=True, exist_ok=True)
            for width, name in ((390, "mobile"), (1440, "desktop")):
                await cdp("Emulation.setDeviceMetricsOverride", width=width, height=900, deviceScaleFactor=1, mobile=False)
                await js("window.scrollTo(0,0)")
                await ready(f"innerWidth === {width}")
                screenshot = await cdp("Page.captureScreenshot", format="png")
                (images / f"v4-{name}.png").write_bytes(base64.b64decode(screenshot["data"]))
                if width == 390:
                    await js('document.querySelector(".deck-scroll-wrap").scrollIntoView({block:"start"})')
                    await asyncio.sleep(.35)
                    screenshot = await cdp("Page.captureScreenshot", format="png")
                    (images / "v4-mobile-schedule.png").write_bytes(base64.b64decode(screenshot["data"]))
        assert await js('''(() => {
          const store = document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("trip");
          const day = store.currentTrip.days[0];
          store.activeDayIndex = 1;
          const visits = day.nodes.map(n => n.name).join("|");
          const hotel = store.addHotelToDay(day.dayIndex, {name:"本地验收酒店", cost:240, location:{lng:114.3,lat:30.55}});
          const transit = store.addPlaceToDay(day.dayIndex, {name:"街道口", nodeType:"TRANSIT", location:{lng:114.35,lat:30.53}});
          day.nodes[0].nextRoute = {mode:"transit",durationMin:28,transit:{rides:[{
            line:"轨道交通2号线",direction:"天河机场",board:"街道口",alight:"江汉路",
            boardLocation:"114.35,30.53",alightLocation:"114.29,30.58"}]}};
          return hotel.added && transit.reference && day.nodes.map(n => n.name).join("|") === visits &&
            day.lodgings.some(n => n.name === "本地验收酒店") && day.transitReferences.some(n => n.name === "街道口");
        })()''')
        await ready('document.querySelector(".day-stations")?.textContent.includes("街道口")')
        await ready('document.querySelector(".budget-alerts")?.textContent.includes("段交通费")')
        assert await js('!document.querySelector(".budget-alerts").textContent.includes("先切到对应日期")')
        assert await js('''(() => {
          const restaurant = [...document.querySelectorAll(".spot-card .spot-head")].find(card => card.textContent.includes("热干面"));
          return !!restaurant && !restaurant.textContent.includes("门票") && !restaurant.querySelector(".fee")?.textContent.includes("待核实");
        })()''')
        await js('document.querySelector(".spot-card .spot-title").click()')
        await ready('document.querySelector(".node-detail-float")?.textContent.includes("热干面")')
        assert await js('!document.querySelector(".node-detail-float .detail-meta").textContent.includes("门票")')
        await js('document.querySelector(".node-detail-float .close-x").click()')
        await js('''[...document.querySelectorAll(".spot-card .spot-title")].find(e=>e.textContent.includes("黄鹤楼")).click()''')
        await ready('!!document.querySelector(".place-sources")')
        assert await js('''(() => {
          const sources = document.querySelector(".place-sources");
          return !sources.open && !sources.querySelector("a").checkVisibility() &&
            !document.querySelector(".node-detail-float .detail-meta").textContent.includes("坐标：");
        })()''')
        await js('document.querySelector(".place-sources summary").click()')
        await ready('document.querySelector(".place-sources a").checkVisibility()')
        await js('document.querySelector(".node-detail-float .close-x").click()')
        await ready('document.querySelector(".ride-plan")?.textContent.includes("往天河机场方向")')
        await js('document.querySelector(".travel-connector summary").click()')
        await ready('document.querySelector(".travel-connector").open')
        await js('document.querySelector(".ride-plan .station-link").click()')
        await ready('document.querySelector(".vector-surface svg")?.textContent.includes("街道口")')
        await js('document.querySelectorAll(".ride-plan .station-link")[1].click()')
        await ready('document.querySelector(".vector-surface svg")?.textContent.includes("江汉路")')
        assert await js('[...document.querySelectorAll(".ride-plan a")].length === 2')
        await js('''(() => {
          const store = document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("trip");
          const day = store.currentTrip.days[0];
          window.nextUnchanged = JSON.stringify(day.nodes[1].nextRoute);
          store.findLegOptions = async () => [
            {mode:"transit",route:{...day.nodes[0].nextRoute,source:"amap",estimatedCost:4}},
            {mode:"walking",route:{mode:"walking",source:"amap",durationMin:38,estimatedCost:0}},
            {mode:"driving",route:null},
          ];
          document.querySelector(".leg-options button").click();
        })()''')
        await ready('document.querySelector(".leg-option-list")?.textContent.includes("38 分钟")')
        await js('document.querySelector(".leg-option-list > div:nth-child(2) button").click()')
        await ready('document.querySelector(".leg-overview")?.textContent.includes("步行约 38 分钟")')
        assert await js('''(() => {
          const trip = document.querySelector("#app").__vue_app__.config.globalProperties.$pinia._s.get("trip").currentTrip;
          return trip.days[0].nodes[0].nextRoute.mode === "walking" && JSON.stringify(trip.days[0].nodes[1].nextRoute) === window.nextUnchanged;
        })()''')
        if target := os.environ.get("GEOTRIP_ARTIFACTS"):
            await cdp("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)
            await js("window.scrollTo(0,0)")
            await asyncio.sleep(.3)
            shot = await cdp("Page.captureScreenshot", format="png")
            (Path(target) / "v4-station-route.png").write_bytes(base64.b64decode(shot["data"]))
        await js('''document.querySelector(".map-stage").__vueParentComponent.emit("show-lodging",1)''')
        await ready('document.querySelector(".lodging-view")?.textContent.includes("本地验收酒店")')
        await ready('document.activeElement.id === "lodging-night-1"')
        await ready('document.querySelector(".trip-sections button:nth-child(2)").getAttribute("aria-pressed") === "true"')
        await js('document.querySelector(".lodging-view .section-back").click()')
        await ready('!document.querySelector(".lodging-view") && document.activeElement.textContent.trim() === "日程"')
        await cdp("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)
        assert await js('''(() => {
          const left = document.querySelector(".left-panel").getBoundingClientRect().width;
          const map = document.querySelector(".right-map").getBoundingClientRect().width;
          return left >= map * .93 && left <= map * 1.15;
        })()''')
        await cdp("Emulation.setDeviceMetricsOverride", width=320, height=844, deviceScaleFactor=1, mobile=False)
        assert await js('''(() => {
          const tabs = [...document.querySelectorAll(".left-mode-switcher button")];
          return tabs.length === 2 && document.querySelectorAll(".trip-sections button").length === 3 &&
            tabs.every(t => t.offsetTop === tabs[0].offsetTop && t.clientHeight >= 42 && t.scrollWidth <= t.clientWidth);
        })()''')
        await js('document.querySelector(".trip-sections button:nth-child(2)").click()')
        await ready('document.querySelector(".lodging-view")?.textContent.includes("本地验收酒店")')
        await js('document.querySelector(".lodging-view .section-back").click()')
        await ready('!document.querySelector(".lodging-view")')
        print("v4.0 PASS: responsive login, cards, dates, map gesture, and isolated lodging/transit")


if __name__ == "__main__":
    edge = Path(os.environ.get("EDGE_BINARY", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))
    with tempfile.TemporaryDirectory(prefix="geotrip-v4-edge-", ignore_cleanup_errors=True) as temporary:
        profile = Path(temporary)
        process = subprocess.Popen([str(edge), "--headless=new", "--remote-debugging-port=0", "--no-first-run",
                                    f"--user-data-dir={profile}", "about:blank"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            asyncio.run(check(profile))
        finally:
            process.terminate()
            process.wait(timeout=10)
