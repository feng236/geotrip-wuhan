"""Browser regression for map picks and confirmed scenic day replacement."""
import asyncio
from browser_v4_support import Tab,base,browser,wait_devtools,connect
async def run():
 async with connect(wait_devtools(),max_size=24000000) as ws:
  tab=Tab(ws)
  await tab.cmd('Runtime.enable')
  await tab.cmd('Page.navigate',url=base+'/login')
  await tab.click('.guest-link')
  await tab.wait("!!document.querySelector('#app')?.__vue_app__?.config.globalProperties.$pinia._s.get('trip')",'workspace')
  await tab.js("""(() => {const pinia=document.querySelector('#app').__vue_app__.config.globalProperties.$pinia;
    const s=window.s=pinia._s.get('trip'); window.other=JSON.stringify(s.currentTrip.days.slice(1));
    s.currentTrip.days[0].transportMode='walking';
    s.applyDayEdit(s.currentTrip.days[0],[{name:'Map center fixture',nodeType:'SCENIC',location:{lng:114.295924,lat:30.582745},
     startTime:'09:00',visitDurationMin:30,ticketPrice:0,estimatedCost:0}]);
    window.m=pinia._s.get('map');m.mapMode='vector';
    const old=XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open=function(method,url,...args){if(String(url).includes('/nearby')){
     this.addEventListener('load',()=>{window.near=JSON.parse(this.responseText)})};return old.call(this,method,url,...args)};
  })()""")
  await tab.button('选景点排一天')
  await tab.wait("!!document.querySelector('.vector-surface.picking .svg-node')",'map pick marker')
  await tab.js("""(() => {
    const surface=[...document.querySelectorAll('.vector-surface.picking')].find(e=>e.getBoundingClientRect().width);
    const marker=surface.querySelector('.svg-node circle') || surface.querySelector('.svg-node');
    const rect=marker.getBoundingClientRect();
    surface.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:rect.x+rect.width/2,clientY:rect.y+rect.height/2}));
  })()""")
  await tab.wait("!!window.near",'nearby API',timeout=15)
  assert await tab.js("near.data.items.every(item => item.nodeType==='SCENIC')")
  await tab.wait("!!document.querySelector('.day-route-picker li button')",'nearby scenic',timeout=15)
  await tab.button('咸安坊')
  await tab.button('巴公房子')
  await tab.button('生成第 1 天路线')
  await tab.button('生成路线')
  await tab.wait("s.currentTrip.days[0].nodes.length===2 && s.currentTrip.days[0].nodes[0].nextRoute?.source",'selected route',timeout=55)
  data=await tab.js("""({ids:s.currentTrip.days[0].nodes.map(n=>n.poiId),source:s.currentTrip.days[0].nodes[0].nextRoute.source,stable:JSON.stringify(s.currentTrip.days.slice(1))===window.other})""")
  print(data,'errors',tab.errors)
  assert set(data['ids'])=={'B0FFK4IHIB','B0FFIPHLDP'} and data['stable'] and not tab.errors
try: asyncio.run(run())
finally: browser.terminate()
