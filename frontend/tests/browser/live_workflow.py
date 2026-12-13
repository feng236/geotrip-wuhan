import asyncio
import json
from collections import Counter

from support import Tab, base, run_browser, downloads, output, username, password, root
from dotenv import dotenv_values
from sqlalchemy.engine import make_url
import psycopg2
from openpyxl import load_workbook
from websockets.asyncio.client import connect


def quote(value):
    return json.dumps(value, ensure_ascii=False)


async def set_input(tab, selector, value):
    await tab.js(f'''(() => {{
      const el=document.querySelector({quote(selector)}); el.value={quote(value)};
      el.dispatchEvent(new Event('input',{{bubbles:true}}));
      el.dispatchEvent(new Event('change',{{bubbles:true}}));
    }})()''')


async def api(tab, path):
    return await tab.js(f'''(async()=>await (await fetch({quote(path)}, {{
      headers:{{Authorization:'Bearer '+localStorage.geotrip_token}}
    }})).json())()''')


async def capture(tab):
    await tab.js('''(() => {
      window.captured = {};
      const open = XMLHttpRequest.prototype.open;
      XMLHttpRequest.prototype.open = function(method,url,...rest) {
        this.addEventListener('load', () => {
          try { window.captured[method.toUpperCase()+url] = JSON.parse(this.responseText); } catch {}
        });
        return open.call(this,method,url,...rest);
      };
    })()''')


async def result(tab, endpoint):
    key = 'POST/api/' + endpoint
    await tab.wait(f'!!window.captured[{quote(key)}]', endpoint, timeout=75)
    ans = await tab.js(f'window.captured[{quote(key)}]')
    assert ans['code'] == 200, (endpoint, ans['code'], ans.get('message'))
    return ans['data']


def log(name, details):
    print(name, quote(details), flush=True)


async def main(url):
    print(output, flush=True)
    async with connect(url, max_size=24_000_000) as socket:
        tab = Tab(socket)
        for domain in ['Page', 'Runtime', 'Network']:
            await tab.cmd(domain + '.enable')
        await tab.cmd('Browser.setDownloadBehavior', behavior='allow', downloadPath=str(downloads))
        await tab.viewport(1440, 900)
        await tab.cmd('Page.navigate', url=base + '/login')
        await tab.wait('!!document.querySelector(".guest-link")', 'login')
        await tab.screenshot('login-desktop')
        await tab.click('.guest-link')
        await tab.wait('!!document.querySelector(".mode-feature-card")', 'guest workspace')
        await tab.screenshot('schedule-desktop')
        await tab.button('规划行程')
        assert await tab.js('document.querySelector("#guide-prompt").value === ""')
        assert await tab.js('!document.querySelector(".planner-settings").open')
        await tab.screenshot('planner-desktop')
        for width in [390, 360, 320]:
            await tab.viewport(width, 844)
            sizes = await tab.js('[document.documentElement.scrollWidth, document.documentElement.clientWidth, innerWidth]')
            assert sizes[0] <= sizes[1], f'planner overflow {width}: {sizes}'
            assert await tab.js('document.querySelector(".ai-panel").scrollWidth <= document.querySelector(".ai-panel").clientWidth'), f'planner inner overflow {width}'
        await tab.viewport(390, 844)
        await tab.screenshot('planner-mobile')
        await set_input(tab, '#guide-prompt', '未提交的需求')
        await tab.button('从游记整理')
        await set_input(tab, '#notes-text', 'https://example.com/article')
        await tab.button('整理成行程')
        await tab.wait('document.querySelector(".planner-feedback")?.textContent.includes("复制游记正文")', 'link-only help')
        await tab.button('填入游记示例')
        assert await tab.js('document.querySelector("#notes-text").value.includes("黄鹤楼")')
        await tab.screenshot('notes-mobile')
        await tab.button('按需求规划')
        assert await tab.js('document.querySelector("#guide-prompt").value === "未提交的需求"')
        await tab.click('.planner-settings summary')
        await tab.button('内置行程图')
        await tab.button('在地图上选')
        await tab.wait('!!document.querySelector(".pick-mode-banner")', 'pick banner')
        map_top = await tab.js('document.querySelector(".right-map").getBoundingClientRect().top')
        assert map_top < 510, f'mobile map not revealed: top {map_top}'
        xy = await tab.js('''(() => {
          const g = document.querySelector('.right-map .vector-surface svg');
          const r = g.getBoundingClientRect(); return [r.x+r.width*.52,r.y+r.height*.54];
        })()''')
        for name in ['mousePressed', 'mouseReleased']:
            await tab.cmd('Input.dispatchMouseEvent', type=name, x=xy[0], y=xy[1], button='left', clickCount=1)
        await tab.wait('!!document.querySelector(".origin-name-input") && !document.querySelector(".pick-mode-banner")', 'map point filled')
        assert await tab.js('document.querySelector(".origin-name-input").getBoundingClientRect().top < innerHeight')
        await tab.screenshot('origin-pick-mobile')
        log('UI', {'widths': [1440, 390, 360, 320], 'draft_preserved': True, 'map_pick_return': True, 'map_top': map_top})

        await tab.viewport(1440, 960)
        await tab.js('localStorage.removeItem("geotrip_token")')
        await tab.cmd('Page.navigate', url=base + '/login')
        await tab.button('新用户注册')
        for nth, value in enumerate([username, password, '集成验收临时账号'], 1):
            await set_input(tab, f'.auth-box .el-form-item:nth-child({nth}) input', value)
        await tab.button('注册账号并进入工作台')
        await tab.wait('!!document.querySelector(".mode-feature-card") && !localStorage.geotrip_token.startsWith("demo_")', 'real registration')
        await capture(tab)
        await tab.button('高德在线地图')
        await tab.wait('!!document.querySelector(".amap-container") && !document.querySelector(".amap-key-pill")', 'real Amap basemap', timeout=25)
        await tab.screenshot('amap-desktop')
        log('HEALTH', (await api(tab, '/api/health'))['data'])

        await tab.button('规划行程')
        await tab.click('.planner-settings summary')
        await set_input(tab, '#trip-start-date', '2026-12-31')
        await set_input(tab, '#trip-people', '2')
        hub = await tab.js('''[...document.querySelector('#trip-origin-hub').options].find(e=>e.textContent.includes('武昌站')).value''')
        await set_input(tab, '#trip-origin-hub', hub)
        await set_input(tab, '#guide-prompt', '武汉两天，人均预算800元，坐地铁和公交，想去黄鹤楼公园、昙华林、湖北省博物馆、东湖听涛景区。')
        await tab.button('生成行程')
        guide = await result(tab, 'ai/generate-guide')
        assert [day['date'] for day in guide['days']] == ['2026-12-31','2027-01-01']
        assert all(day['nodes'] for day in guide['days'])
        assert guide['parsedIntent']['people'] == 2
        assert guide['parsedIntent']['origin']['name'].startswith('武昌')
        start_leg = guide['days'][0]['originRoute']
        assert start_leg['source'] == 'amap', start_leg['source']
        routes = Counter(node['nextRoute'].get('source') for day in guide['days'] for node in day['nodes'] if node.get('nextRoute'))
        log('GUIDE', {'dates':[day['date'] for day in guide['days']], 'warnings':guide.get('warnings'), 'routes':routes, 'origin':start_leg['source'], 'budget':guide.get('budgetSummary')})
        await tab.wait('document.querySelector(".mode-feature-card").getAttribute("aria-pressed") === "true"', 'guide returns to schedule')
        await tab.screenshot('guide-desktop')

        async def check_new_plan_options():
            values = await tab.js("""['trip-people', 'trip-budget', 'trip-start-date',
                'trip-transport', 'trip-origin-hub'].map(id => document.getElementById(id).value)""")
            assert values == [""] * 5, f"Previous trip overrides leaked into new plan: {values}"

        await check_new_plan_options()

        await tab.button('保存行程')
        saved = await result(tab, 'trips')
        trip_id = saved['tripId']
        reopened = (await api(tab, f'/api/trips/{trip_id}'))['data']
        assert reopened['startDate'] == '2026-12-31'
        assert [day['date'] for day in reopened['days']] == ['2026-12-31', '2027-01-01']
        assert reopened['days'][0]['originRoute']['source'] == 'amap'
        assert reopened['budgetSummary']['totalBudget'] == 1600
        assert reopened['budgetSummary']['budgetBasis'] == 'per_person'
        assert reopened['budgetSummary']['perPersonBudget'] == 800
        log('SAVE', {'trip': trip_id, 'basis': reopened['budgetSummary']['budgetBasis'], 'origin': reopened['days'][0]['originRoute']['source']})
        await tab.js('window.previousDocument = true')
        await tab.cmd('Page.reload')
        await tab.wait(f'!window.previousDocument && !!document.querySelector(".preset-select option[value=saved-{trip_id}]")', 'saved item listed after reload')
        await set_input(tab, '.preset-select', f'saved-{trip_id}')
        await tab.wait(f'document.querySelector(".preset-select").value === "saved-{trip_id}" && document.querySelector(".trip-save-state").textContent.includes("已保存")', 'reopen in browser')
        await check_new_plan_options()
        await tab.click('.nav-pill-btn')
        await tab.button('导出表格')
        for _ in range(60):
            files = list(downloads.glob('*.xlsx'))
            if files: break
            await asyncio.sleep(.2)
        assert files, 'XLSX not downloaded'
        wb = load_workbook(files[0], read_only=True)
        cells = '\n'.join(str(value) for sheet in wb for row in sheet.values for value in row if value is not None)
        assert all(term in cells for term in ['2026-12-31', '2027-01-01', '武昌站', '高德算路'])
        exported_budget = dict(wb['预算与费用来源'].values)
        assert exported_budget['人均预算(元)'] == 800 and exported_budget['出行人数'] == 2
        assert exported_budget['预算上限(元)'] == 1600 and exported_budget['交通已知分项(元)'] == reopened['budgetSummary']['breakdown']['transport']
        for label, extension in [('导出攻略', 'txt'), ('导出矢量图', 'svg')]:
            await tab.click('.nav-pill-btn')
            await tab.button(label)
            for _ in range(55):
                files = list(downloads.glob('*.' + extension))
                if files: break
                await asyncio.sleep(.2)
            assert files, extension
            content = files[0].read_text(encoding='utf-8-sig')
            if extension == 'txt':
                assert all(term in content for term in ['人均预算(元)：800', '出行人数：2', '2027-01-01', '武昌站', '高德算路'])
            else:
                assert '<svg' in content and 'origin' in content
        log('EXPORT', {'formats': ['xlsx', 'txt', 'svg'], 'sheets': wb.sheetnames, 'dates_origin_budget': True})
        wb.close()

        await capture(tab)
        old_first_name = reopened['days'][0]['nodes'][0]['name']
        old_first = await tab.js('document.querySelector(".spot-card").textContent')
        await tab.click('.spot-card .remove-control')
        await tab.wait('!!document.querySelector(".origin-stale-warn")', 'editing invalidates cached origin route')
        assert old_first != await tab.js('document.querySelector(".spot-card").textContent')
        await tab.button('重算接驳')
        reroute = await result(tab, 'spatial/amap-route')
        assert reroute['nodes'][0]['nextRoute']['source'] == 'amap'
        await tab.wait('!!document.querySelector(".origin-leg-line") && !document.querySelector(".origin-stale-warn")', 'origin route recalculated')
        log('EDIT', {'cached_leg_invalidated': True, 'reroute': reroute['nodes'][0]['nextRoute']['source']})
        assert old_first_name not in await tab.js('document.querySelector(".origin-leg-line").textContent')
        await tab.js('delete window.captured["POST/api/trips"]')
        await tab.button('保存行程')
        edited = await result(tab, 'trips')
        assert edited['tripId'] != trip_id
        latest = (await api(tab, f'/api/trips/{edited["tripId"]}'))['data']
        original = (await api(tab, f'/api/trips/{trip_id}'))['data']
        assert original['days'][0]['nodes'][0]['name'] == old_first_name
        new_first_name = latest['days'][0]['nodes'][0]['name']
        assert new_first_name != old_first_name
        for path in downloads.glob('*.xlsx'):
            path.rename(path.with_suffix('.original.xlsx.bak'))
        await tab.click('.nav-pill-btn')
        await tab.button('导出表格')
        for _ in range(60):
            new_files = set(downloads.glob('*.xlsx'))
            if new_files: break
            await asyncio.sleep(.2)
        assert new_files, 'edited XLSX not downloaded'
        wb = load_workbook(next(iter(new_files)), read_only=True)
        rows = list(wb['武汉行程计划表'].values)
        wb.close()
        assert rows[1][3:5] == ('ORIGIN', '武昌站') and rows[2][4] == new_first_name
        assert not any(row[0] == 'Day 1' and row[4] == old_first_name for row in rows)
        log('EDIT_EXPORT', {'old_snapshot_unchanged': True, 'new_export_first_stop': new_first_name})

        await tab.click('.trip-title-btn')
        await set_input(tab, '.trip-title-input', '未保存的临时验收修改')
        await tab.js('document.querySelector(".trip-title-input").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true}))')
        await tab.wait('document.querySelector(".trip-save-state").textContent.includes("未保存")', 'unsaved title')

        await tab.button('规划行程')
        await tab.button('从游记整理')
        await set_input(tab, '#notes-text', '第一天上午九点半去黄鹤楼，下午两点十五去省博。第二天上午去东湖听涛，再去湖北美术馆。')
        await tab.button('整理成行程')
        await tab.button('继续编辑')
        await tab.wait('!document.querySelector(".el-message-box")?.getClientRects().length && !document.querySelector(".xhs-btn").disabled', 'confirmation fully closed')
        assert await tab.js('document.querySelector("#notes-text").value.includes("省博")')
        await tab.button('整理成行程')
        await tab.wait('!!document.querySelector(".el-message-box__btns .el-button--primary")?.getClientRects().length', 'second confirmation opened')
        await asyncio.sleep(.3)
        await tab.click('.el-message-box__btns .el-button--primary')
        notes = await result(tab, 'ai/xiaohongshu-to-map')
        assert notes['title'].startswith('游记整理')
        assert len(notes['days']) == 2 and all(day['nodes'] for day in notes['days'])
        await tab.screenshot('notes-result')
        log('NOTES', {'days': [len(day['nodes']) for day in notes['days']], 'title': notes['title'], 'warnings': notes.get('warnings')})
        await tab.js('''void (async () => {
          const r = await fetch('/api/ai/generate-guide', {
            method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+localStorage.geotrip_token},
            body:JSON.stringify({prompt:'武汉一天，上午游览黄鹤楼公园，再去昙华林，预算600元，步行。',planMode:'ai_direct'})
          });
          const b=await r.json();
          window.directResult = {code:b.code,mode:b.data?.effectivePlanMode,reason:b.data?.planFallbackReason,days:b.data?.days?.map(d=>d.nodes.length)};
        })()''')
        await tab.wait('!!window.directResult', 'direct model response', timeout=70)
        direct = await tab.js('window.directResult')
        log('DIRECT_MODEL_API', direct)
        assert direct['code'] == 200 and direct['mode'] == 'ai_direct' and not direct['reason'] and all(direct['days'])
        assert not tab.errors, tab.errors


def cleanup():
    conn = make_url(dotenv_values(root / '.env')['DATABASE_URL'])
    with psycopg2.connect(host=conn.host, port=conn.port, dbname=conn.database, user=conn.username, password=conn.password) as db:
        with db.cursor() as cur:
            cur.execute('DELETE FROM users WHERE username = %s', (username,))


if __name__ == "__main__":
    try:
        run_browser(main)
    finally:
        try:
            cleanup()
        except Exception as err:
            print('Temporary account cleanup:', type(err).__name__, flush=True)
