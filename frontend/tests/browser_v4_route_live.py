"""Exercise live Amap point-to-point directions in the guest workspace."""
import asyncio

from websockets.asyncio.client import connect

from browser_v4_support import Tab, base, browser, output, wait_devtools


async def check():
    async with connect(wait_devtools(), max_size=24_000_000) as socket:
        tab = Tab(socket)
        await tab.cmd("Page.enable")
        await tab.viewport(1440, 900)
        await tab.cmd("Page.navigate", url=base + "/login")
        await tab.click(".guest-link")
        await tab.wait('document.querySelectorAll(".day-tab-pill").length >= 3', "three preset days")
        await tab.click(".day-tab-pill:nth-child(3)")
        await tab.wait(
            'document.querySelector(".spot-card .spot-title")?.textContent.includes("武汉大学")',
            "Wuhan University preset")
        await tab.screenshot("live-trip-collapsed")
        await tab.click(".travel-connector summary")
        await tab.click(".leg-options button")
        await tab.wait('!!document.querySelector(".leg-option-list > div button")',
                       "real Amap routes in browser", timeout=60)
        options = await tab.js('[...document.querySelectorAll(".leg-option-list > div")].map(e=>e.textContent.trim())')
        print("Real route options:", options, flush=True)
        await tab.js('document.querySelector(".leg-option-list > div:first-child button").click()')
        await tab.wait('!!document.querySelector(".ride-plan .station-link")', "real boarding and alighting")
        ride = await tab.js('document.querySelector(".ride-plan").textContent.trim()')
        assert await tab.js('document.querySelectorAll(".ride-plan a").length >= 2')
        await tab.click(".ride-plan .station-link")
        await tab.wait('!!document.querySelector(".vector-surface .svg-pending-pick")', "station on map")
        await tab.screenshot("live-wuda-to-tingtao")
        print(options, ride, output, flush=True)


try:
    asyncio.run(check())
finally:
    browser.terminate()
