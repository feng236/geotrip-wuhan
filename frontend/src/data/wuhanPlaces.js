import { WUHAN_BOUNDS, inWuhanBounds } from './wuhanScenicCards.js'

export const NON_TICKET_NODE_TYPES = ['FOOD', 'BREAKFAST', 'HOTEL', 'ORIGIN', 'TRANSIT', 'CUSTOM', 'DESTINATION']
export const WAYPOINT_NODE_TYPES = ['ORIGIN', 'TRANSIT', 'CUSTOM', 'DESTINATION']

export const NODE_TYPE_META = {
  DESTINATION: {
    label: '返程终点', shortTag: '终', icon: '🚉', color: '#0EA5E9',
    bg: '#E6F6FE', border: '#0284C7', text: '#0C4A6E',
  },
  ORIGIN: {
    label: '出发点',
    shortTag: '起',
    icon: '📌',
    color: '#2EB886',
    bg: '#E6F9F1',
    border: '#1B8A61',
    text: '#0F5132',
  },
  TRANSIT: {
    label: '交通站',
    shortTag: '站',
    icon: '🚇',
    color: '#0EA5E9',
    bg: '#E6F6FE',
    border: '#0284C7',
    text: '#0C4A6E',
  },
  CUSTOM: {
    label: '自定义',
    shortTag: '点',
    icon: '📍',
    color: '#F59E0B',
    bg: '#FFF7E0',
    border: '#D97706',
    text: '#78350F',
  },
  HOTEL: {
    label: '住宿',
    shortTag: '住',
    icon: '🏨',
    color: '#7C5CFC',
    bg: '#EFE9FF',
    border: '#6D28D9',
    text: '#4C1D95',
  },
  FOOD: {
    label: '餐饮',
    shortTag: '食',
    icon: '🍜',
    color: '#FF8A3D',
    bg: '#FFF2E8',
    border: '#EA580C',
    text: '#9A3412',
  },
  BREAKFAST: {
    label: '餐饮',
    shortTag: '食',
    icon: '🍜',
    color: '#FF8A3D',
    bg: '#FFF2E8',
    border: '#EA580C',
    text: '#9A3412',
  },
  SCENIC: {
    label: '景点',
    shortTag: '景',
    icon: '🏛️',
    color: '#5B9BEA',
    bg: '#EEF6FF',
    border: '#2E7EE6',
    text: '#10223F',
  },
}

export function getNodeTypeMeta(node) {
  const type = String(node?.nodeType || 'SCENIC').toUpperCase()
  return NODE_TYPE_META[type] || NODE_TYPE_META.SCENIC
}

export function buildAmapMarkerUri(lng, lat, name = '') {
  const numLng = Number(lng)
  const numLat = Number(lat)
  if (!Number.isFinite(numLng) || !Number.isFinite(numLat)) return ''
  const query = new URLSearchParams({
    position: `${numLng},${numLat}`,
    name: String(name || '武汉地点'),
    src: 'geotrip',
  })
  return `https://uri.amap.com/marker?${query}`
}

const RAW_HUBS = [
  // hub: 机场 · 火车站
  {
    poiId: 'WH_HUB_TIANHE',
    name: '武汉天河国际机场（T3）',
    category: 'hub',
    hubTag: '机场枢纽',
    lines: '地铁2号线直达 · 机场大巴',
    address: '武汉市黄陂区天河机场T3航站楼',
    zoneCode: 'HUANGPI',
    location: { lng: 114.2081, lat: 30.7838 },
  },
  {
    poiId: 'WH_HUB_WUHAN',
    name: '武汉站（高铁站）',
    category: 'hub',
    hubTag: '高铁站',
    lines: '地铁4/5/19号线',
    address: '武汉市洪山区杨春湖路与团结大道交汇处',
    zoneCode: 'HONGSHAN',
    location: { lng: 114.424322, lat: 30.607257 },
  },
  {
    poiId: 'WH_HUB_HANKOU',
    name: '汉口站',
    category: 'hub',
    hubTag: '火车站',
    lines: '地铁2/10号线',
    address: '武汉市江汉区发展大道195号',
    zoneCode: 'HANKOU',
    location: { lng: 114.255479, lat: 30.619471 },
  },
  {
    poiId: 'WH_HUB_WUCHANG',
    name: '武昌站',
    category: 'hub',
    hubTag: '火车站',
    lines: '地铁4/7号线',
    address: '武汉市武昌区中山路555号',
    zoneCode: 'WUCHANG',
    location: { lng: 114.317726, lat: 30.528422 },
  },
  {
    poiId: 'WH_HUB_WUHANDONG',
    name: '武汉东站',
    category: 'hub',
    hubTag: '火车站',
    lines: '地铁2/11号线',
    address: '武汉市洪山区光谷大道与高新大道交汇处',
    zoneCode: 'HONGSHAN',
    location: { lng: 114.444965, lat: 30.483619 },
  },
  // ferry: 轮渡码头
  {
    poiId: 'WH_FERRY_ZHONGHUALU',
    name: '中华路1号码头',
    category: 'ferry',
    hubTag: '轮渡码头',
    lines: '武昌轮渡 · 往返武汉关',
    address: '武汉市武昌区临江大道72号',
    zoneCode: 'WUCHANG',
    location: { lng: 114.294366, lat: 30.551531 },
  },
  {
    poiId: 'WH_FERRY_WUHANGUAN',
    name: '武汉关码头',
    category: 'ferry',
    hubTag: '轮渡码头',
    lines: '汉口轮渡 · 近江汉路',
    address: '武汉市江汉区沿江大道131号旁',
    zoneCode: 'HANKOU',
    location: { lng: 114.293297, lat: 30.576293 },
  },
  // metro: 核心地铁换乘站
  {
    poiId: 'WH_METRO_SIMENKOU',
    name: '司门口黄鹤楼地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁5号线（C口红墙机位）',
    address: '武汉市武昌区解放路与民主路交汇处',
    zoneCode: 'WUCHANG',
    location: { lng: 114.303923, lat: 30.541926 },
  },
  {
    poiId: 'WH_METRO_SHENGBO',
    name: '省博湖北日报地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁8号线（近省博/东湖）',
    address: '武汉市武昌区东湖路与黄鹂路交汇处',
    zoneCode: 'WUCHANG',
    location: { lng: 114.361202, lat: 30.562171 },
  },
  {
    poiId: 'WH_METRO_LIYUAN',
    name: '梨园地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁8号线（东湖绿道入口）',
    address: '武汉市洪山区东湖路与梨园广场北路交汇处',
    zoneCode: 'DONGHU',
    location: { lng: 114.371284, lat: 30.578458 },
  },
  {
    poiId: 'WH_METRO_JIANGHANLU',
    name: '江汉路地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁2/6号线',
    address: '武汉市江汉区江汉路步行街口',
    zoneCode: 'HANKOU',
    location: { lng: 114.291326, lat: 30.580174 },
  },
  {
    poiId: 'WH_METRO_JIEDAOKOU',
    name: '街道口地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁2/8号线（近武大）',
    address: '武汉市洪山区珞喻路与珞狮路交汇处',
    zoneCode: 'WUCHANG',
    location: { lng: 114.351975, lat: 30.528408 },
  },
  {
    poiId: 'WH_METRO_GUANGGU',
    name: '光谷广场地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁2/11号线',
    address: '武汉市洪山区珞喻路光谷广场',
    zoneCode: 'HONGSHAN',
    location: { lng: 114.398229, lat: 30.506081 },
  },
  {
    poiId: 'WH_METRO_HONGSHAN',
    name: '洪山广场地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁2/4号线',
    address: '武汉市武昌区中北路与民主路交汇处',
    zoneCode: 'WUCHANG',
    location: { lng: 114.335834, lat: 30.551889 },
  },
  {
    poiId: 'WH_METRO_ZHONGNAN',
    name: '中南路地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁2/4号线',
    address: '武汉市武昌区中南路与武珞路交汇处',
    zoneCode: 'WUCHANG',
    location: { lng: 114.332459, lat: 30.540376 },
  },
  {
    poiId: 'WH_METRO_HUANGPULU',
    name: '黄浦路地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁1/8号线（近古德寺/江滩）',
    address: '武汉市江岸区解放大道与芦沟桥路交汇处',
    zoneCode: 'HANKOU',
    location: { lng: 114.316879, lat: 30.608378 },
  },
  {
    poiId: 'WH_METRO_PANGXIEJIA',
    name: '螃蟹岬地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁2/7号线（近粮道街/昙华林）',
    address: '武汉市武昌区友谊大道与中山路交汇处',
    zoneCode: 'WUCHANG',
    location: { lng: 114.316885, lat: 30.553511 },
  },
  {
    poiId: 'WH_METRO_ZHONGJIACUN',
    name: '钟家村地铁站',
    category: 'metro',
    hubTag: '地铁站',
    lines: '地铁4/6号线（近归元寺/晴川阁）',
    address: '武汉市汉阳区汉阳大道与鹦鹉大道交汇处',
    zoneCode: 'HANYANG',
    location: { lng: 114.265416, lat: 30.547692 },
  },
]

export const WUHAN_TRANSIT_HUBS = RAW_HUBS.map((hub) => ({
  ...hub,
  nodeType: 'TRANSIT',
  visitDurationMin: 15,
  guideText: `${hub.hubTag} · ${hub.lines} · ${hub.address}`,
  navUri: buildAmapMarkerUri(hub.location.lng, hub.location.lat, hub.name),
}))

export function haversineMeters(lng1, lat1, lng2, lat2) {
  const a1 = Number(lng1)
  const b1 = Number(lat1)
  const a2 = Number(lng2)
  const b2 = Number(lat2)
  if (![a1, b1, a2, b2].every(Number.isFinite)) return Number.POSITIVE_INFINITY
  const toRad = (deg) => (deg * Math.PI) / 180
  const dLat = toRad(b2 - b1)
  const dLng = toRad(a2 - a1)
  const sinLat = Math.sin(dLat / 2)
  const sinLng = Math.sin(dLng / 2)
  const a = sinLat * sinLat + Math.cos(toRad(b1)) * Math.cos(toRad(b2)) * sinLng * sinLng
  return 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)))
}

function formatLinearDistance(meters) {
  const value = Number(meters)
  if (!Number.isFinite(value) || value < 0) return ''
  if (value < 1000) return `${Math.round(value)}m`
  return `${(value / 1000).toFixed(1)}km`
}

export function findNearestBuiltinTransit(lng, lat, { maxRadius = 5000, limit = 4 } = {}) {
  const numLng = Number(lng)
  const numLat = Number(lat)
  if (!Number.isFinite(numLng) || !Number.isFinite(numLat)) return []
  return WUHAN_TRANSIT_HUBS.map((hub) => {
    const distance = haversineMeters(numLng, numLat, hub.location.lng, hub.location.lat)
    return {
      ...hub,
      distance: Math.round(distance),
      distanceText: formatLinearDistance(distance),
      typeLabel: hub.lines,
      isOfflineBuiltin: true,
    }
  })
    .filter((item) => item.distance <= maxRadius)
    .sort((a, b) => a.distance - b.distance)
    .slice(0, Math.max(1, limit))
}

function normalizeCatalogItem(raw) {
  if (!raw || typeof raw !== 'object') return null
  const name = String(raw.name || '').trim()
  if (!name) return null
  const lng = Number(raw.location?.lng ?? raw.lng)
  const lat = Number(raw.location?.lat ?? raw.lat)
  if (!inWuhanBounds(lng, lat)) return null
  const nodeType = String(raw.nodeType || raw.category || 'SCENIC').toUpperCase()
  const poiId = String(raw.poiId || raw.amap_poi_id || raw.poi_id || `${lng.toFixed(5)}_${lat.toFixed(5)}_${name}`)
  const address = String(raw.address || raw.lines || '').trim() || '武汉市'
  return {
    poiId,
    name,
    nodeType: NODE_TYPE_META[nodeType] ? nodeType : 'SCENIC',
    address,
    zoneCode: String(raw.zoneCode || raw.zone_code || ''),
    lines: String(raw.lines || ''),
    hubTag: String(raw.hubTag || ''),
    visitDurationMin: Number(raw.visitDurationMin ?? raw.visit_duration_min) || 60,
    ticketPrice: raw.ticketPrice ?? raw.ticket_price ?? null,
    estimatedCost: raw.estimatedCost ?? raw.avg_cost ?? null,
    guideText: String(raw.guideText || raw.guide_text || raw.lines || address),
    location: { lng, lat },
    navUri: String(raw.navUri || buildAmapMarkerUri(lng, lat, name)),
    poiFacts: raw.poiFacts,
  }
}

export function searchLocalPlaces(keyword, extraCatalog = []) {
  const kw = String(keyword || '').trim().toLowerCase()
  const pool = [...WUHAN_TRANSIT_HUBS, ...(Array.isArray(extraCatalog) ? extraCatalog : [])]
    .map(normalizeCatalogItem)
    .filter(Boolean)

  const seen = new Set()
  const deduped = []
  for (const item of pool) {
    const key = `${item.name}|${item.location.lng.toFixed(4)},${item.location.lat.toFixed(4)}`
    if (seen.has(key)) continue
    seen.add(key)
    deduped.push(item)
  }

  if (!kw) return deduped.slice(0, 12)

  return deduped
    .map((item) => {
      const nameLower = item.name.toLowerCase()
      const hay = `${nameLower} ${item.address.toLowerCase()} ${item.lines.toLowerCase()} ${item.hubTag.toLowerCase()}`
      if (!hay.includes(kw)) return null
      const score = nameLower.startsWith(kw) ? 0 : nameLower.includes(kw) ? 1 : 2
      return { item, score }
    })
    .filter(Boolean)
    .sort((a, b) => a.score - b.score || a.item.name.length - b.item.name.length)
    .map((entry) => entry.item)
    .slice(0, 12)
}

// ── WGS-84 → GCJ-02 ────────────────────────────────────────────────
// 浏览器 navigator.geolocation 返回 WGS-84 原始坐标，而高德底图与全系统
// 业务数据统一为 GCJ-02（见 db/coord_transform.py）。直接混用会偏移约 590 米，
// 因此定位结果必须先纠偏再落图。
const GCJ_A = 6378245.0
const GCJ_EE = 0.00669342162296594323

function outOfChina(lng, lat) {
  return !(lng >= 72.004 && lng <= 137.8347 && lat >= 0.8293 && lat <= 55.8271)
}

function transformLat(x, y) {
  let ret = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x))
  ret += ((20 * Math.sin(6 * x * Math.PI) + 20 * Math.sin(2 * x * Math.PI)) * 2) / 3
  ret += ((20 * Math.sin(y * Math.PI) + 40 * Math.sin((y / 3) * Math.PI)) * 2) / 3
  ret += ((160 * Math.sin((y / 12) * Math.PI) + 320 * Math.sin((y * Math.PI) / 30)) * 2) / 3
  return ret
}

function transformLng(x, y) {
  let ret = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x))
  ret += ((20 * Math.sin(6 * x * Math.PI) + 20 * Math.sin(2 * x * Math.PI)) * 2) / 3
  ret += ((20 * Math.sin(x * Math.PI) + 40 * Math.sin((x / 3) * Math.PI)) * 2) / 3
  ret += ((150 * Math.sin((x / 12) * Math.PI) + 300 * Math.sin((x / 30) * Math.PI)) * 2) / 3
  return ret
}

export function wgs84ToGcj02(lng, lat) {
  if (!Number.isFinite(lng) || !Number.isFinite(lat)) return [lng, lat]
  if (outOfChina(lng, lat)) return [lng, lat]
  let dLat = transformLat(lng - 105, lat - 35)
  let dLng = transformLng(lng - 105, lat - 35)
  const radLat = (lat / 180) * Math.PI
  let magic = Math.sin(radLat)
  magic = 1 - GCJ_EE * magic * magic
  const sqrtMagic = Math.sqrt(magic)
  dLat = (dLat * 180) / (((GCJ_A * (1 - GCJ_EE)) / (magic * sqrtMagic)) * Math.PI)
  dLng = (dLng * 180) / ((GCJ_A / sqrtMagic) * Math.cos(radLat) * Math.PI)
  return [lng + dLng, lat + dLat]
}

export async function getUserBrowserPosition({ timeout = 10000 } = {}) {
  if (typeof navigator === 'undefined' || !navigator.geolocation) {
    return { ok: false, message: '当前浏览器不支持地理定位，请使用「地图点击选点」或手动输入坐标' }
  }
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const rawLng = Number(pos?.coords?.longitude)
        const rawLat = Number(pos?.coords?.latitude)
        const [gcjLng, gcjLat] = wgs84ToGcj02(rawLng, rawLat)
        const lng = Math.round(Number(gcjLng) * 1000000) / 1000000
        const lat = Math.round(Number(gcjLat) * 1000000) / 1000000
        if (!inWuhanBounds(lng, lat)) {
          resolve({
            ok: false,
            outOfBounds: true,
            location: Number.isFinite(lng) && Number.isFinite(lat) ? { lng, lat } : null,
            message: `检测到当前位置（${lng.toFixed(4)}, ${lat.toFixed(4)}）在武汉市范围（经度 ${WUHAN_BOUNDS.minLng}~${WUHAN_BOUNDS.maxLng}，纬度 ${WUHAN_BOUNDS.minLat}~${WUHAN_BOUNDS.maxLat}）外，暂不支持跨城算路，请改用「地图选点」或武汉交通枢纽`,
          })
          return
        }
        resolve({
          ok: true,
          location: { lng, lat },
          accuracy: Math.round(Number(pos?.coords?.accuracy) || 0),
          message: '',
        })
      },
      (err) => {
        if (err?.code === 1) {
          resolve({ ok: false, message: '未授予浏览器定位权限，请允许定位或改用「地图点击选点」' })
        } else if (err?.code === 3) {
          resolve({ ok: false, message: '浏览器定位超时，请重试或改用「地图点击选点」' })
        } else {
          resolve({ ok: false, message: '未能获取当前位置（可能缺少定位服务），请改用「地图点击选点」' })
        }
      },
      { enableHighAccuracy: true, timeout, maximumAge: 60000 }
    )
  })
}
