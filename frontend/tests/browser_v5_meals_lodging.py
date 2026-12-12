"""Exercise meal and lodging date selection against real local nearby results."""
import asyncio

from browser_v4_support import Tab, base, browser, connect, wait_devtools


async def check():
    async with connect(wait_devtools(), max_size=24_000_000) as socket:
        tab = Tab(socket)
        await tab.cmd("Runtime.enable")
        await tab.cmd("Page.navigate", url=base + "/login")
        await tab.click(".guest-link")
        await tab.wait("!!document.querySelector('#app')?.__vue_app__?.config.globalProperties.$pinia._s.get('trip')",
                       "trip store")
        await tab.js("""(() => {
            const pinia = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia;
            window.testTrip = pinia._s.get('trip');
            window.testMap = pinia._s.get('map');
            const anchor = testTrip.currentTrip.days[0].nodes.find(node => node.nodeType === 'SCENIC');
            testTrip.currentTrip.days = [1,2,3].map(dayIndex => ({dayIndex, transportMode:'walking',
               nodes: [{...anchor, sortOrder:1, nextRoute:null}], lodgings: []}));
            testTrip.currentTrip.budgetSummary.people = 3;
            testTrip.recomputeBudget();
            testTrip.selectNode(1,1);
        })()""")
        for day in (3, 2, 1):
            for kind in ("food", "hotel"):
                await tab.js(f"testTrip.selectNode(1,1); testMap.nearbyCategory='{kind}'")
                await tab.wait("""!!document.querySelector('.nearby-target-day select')
                                  && !!document.querySelector('.hotel-grid .hotel-add-btn')""",
                               f"nearby {kind}", timeout=25)
                count = await tab.js(f"""testTrip.currentTrip.days[{day-1}].{
                    'lodgings.length' if kind == 'hotel' else "nodes.filter(n=>n.nodeType==='FOOD').length"}""")
                await tab.js(f"""(() => {{
                    const target=document.querySelector('.nearby-target-day select');
                    target.value='{day}';
                    target.dispatchEvent(new Event('change',{{bubbles:true}}));
                }})()""")
                await tab.click(".hotel-grid .hotel-add-btn")
                path = "lodgings" if kind == "hotel" else "nodes.filter(n=>n.nodeType==='FOOD')"
                await tab.wait(f"testTrip.currentTrip.days[{day-1}].{path}.length === {count+1}",
                               f"{kind} added to day {day}")
                if kind == "hotel":
                    await tab.wait(f"!!document.querySelector('#lodging-night-{day} input[inputmode=numeric]')",
                                   f"room input on night {day}")
                    await tab.js(f"""(() => {{
                        const card=document.querySelector('#lodging-night-{day}');
                        for(const [mode,value] of [['decimal','200'],['numeric','{day}']]) {{
                            const f=card.querySelector('input[inputmode='+mode+']');
                            f.value=value;f.dispatchEvent(new Event('change',{{bubbles:true}}));
                        }}
                    }})()""")
        actual = await tab.js("""({
            rooms:testTrip.currentTrip.days.map(day=>day.lodgings[0]?.rooms),
            restaurantDays:testTrip.currentTrip.days.map(day=>day.nodes.filter(n=>n.nodeType==='FOOD').length),
            hotel:testTrip.currentTrip.budgetSummary.breakdown.hotel,
            invalid:testTrip.addHotelToDay(10,{name:'should fail',location:{lng:114.3,lat:30.55}}).added,
        })""")
        assert actual == {"rooms": [1, 2, 3], "restaurantDays": [1, 1, 1], "hotel": 1200, "invalid": False}, actual
        assert not tab.errors, tab.errors
        print(actual)


if __name__ == "__main__":
    try:
        asyncio.run(check())
    finally:
        browser.terminate()
