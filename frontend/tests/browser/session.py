"""Verify guest logout and mocked API expiry in a disposable browser profile."""
from websockets.asyncio.client import connect

from support import Tab, base, run_browser


async def check(url):
    async with connect(url, max_size=24_000_000) as socket:
        tab = Tab(socket)
        await tab.cmd("Runtime.enable")
        await tab.cmd("Page.navigate", url=base + "/login")
        await tab.click(".guest-link")
        await tab.wait("!!document.querySelector('.spot-card')", "guest workspace")
        await tab.js("""(() => {
            const stores = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s
            window.trip = stores.get('trip')
            window.auth = stores.get('auth')
        })()""")
        assert await tab.js("(async () => (await trip.saveCurrentTrip()).offlineDemo)()")
        cleared = """!auth.token && !localStorage.getItem('geotrip_token')
            && !trip.isDirty && !trip.selectedKey && !trip.remoteTrips.length
            && trip.activeDayIndex === 1"""
        await tab.js("trip.selectNode(2, 1); trip.isDirty = true; auth.logout()")
        assert await tab.js(cleared)
        await tab.js("""(async () => {
            const url = performance.getEntriesByType('resource').find(e => e.name.includes('/src/api/http.js')).name
            const { default: http } = await import(url)
            http.defaults.adapter = async config => ({
                status: 200, data: {code: 40101, message: 'expired'}, headers: {}, config
            })
            auth.acceptSession({accessToken: 'local-test'}, 'test')
            trip.isDirty = true
            trip.selectNode(2, 1)
            trip.remoteTrips = [{tripId: 1}]
            await http.get('/trips', {silentError: true}).catch(() => {})
        })()""")
        await tab.wait("location.pathname === '/login'", "redirect on expired token")
        assert await tab.js(cleared)
        assert not tab.errors, tab.errors
        print("Guest save, logout and session expiry passed")


if __name__ == "__main__":
    run_browser(check)
