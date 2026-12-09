import { inWuhanBounds } from './wuhanScenicCards.js'

const nearbyCache = new Map()
// 后端检索结果单独缓存：后端已带 LRU 缓存，这里只是避免同一地点反复触发网络
const backendCache = new Map()

// 延迟加载 http 封装：本模块在纯函数单测里被直接 import，
// 静态引入会把 axios / element-plus / router 一起拉进 node 测试环境。
async function loadHttp() {
  const mod = await import('../api/http.js')
  return mod.default
}

export const NEARBY_CATEGORIES = {
  hotel: {
    key: 'hotel',
    label: '酒店',
    icon: '🏨',
    amapType: '住宿服务',
    radius: 1000,
    nodeType: 'HOTEL',
    color: '#7C5CFC',
    defaultTypeLabel: '酒店住宿',
    addBtnLabel: '+ 加入当天住宿',
    searchKeyword: '附近酒店',
    unit: '家',
  },
  transit: {
    key: 'transit',
    label: '地铁/公交站',
    icon: '🚇',
    amapType: '交通设施服务',
    radius: 1000,
    nodeType: 'TRANSIT',
    color: '#0EA5E9',
    defaultTypeLabel: '交通站点',
    addBtnLabel: '+ 加入行程',
    searchKeyword: '附近地铁站公交站',
    unit: '个',
  },
  food: {
    key: 'food',
    label: '美食',
    icon: '🍜',
    amapType: '餐饮服务',
    radius: 1000,
    nodeType: 'FOOD',
    color: '#FF8A3D',
    defaultTypeLabel: '特色餐饮',
    addBtnLabel: '+ 加入餐饮',
    searchKeyword: '附近美食',
    unit: '家',
  },
}

export function formatHotelDistance(meters) {
  const value = Number(meters)
  if (!Number.isFinite(value) || value < 0) return ''
  if (value < 1000) return `${Math.round(value)}m`
  return `${(value / 1000).toFixed(1)}km`
}

export function buildAmapNearbySearchUri(lng, lat, category = 'hotel', name = '') {
  const meta = NEARBY_CATEGORIES[category] || NEARBY_CATEGORIES.hotel
  const query = new URLSearchParams({
    keyword: name ? `${name} ${meta.searchKeyword}` : meta.label,
    center: `${lng},${lat}`,
    city: '420100',
    view: 'map',
    src: 'geotrip',
  })
  return `https://uri.amap.com/search?${query}`
}

export function buildAmapHotelSearchUri(lng, lat, name = '') {
  return buildAmapNearbySearchUri(lng, lat, 'hotel', name)
}

export function buildAmapKeywordSearchUri(keyword = '') {
  const query = new URLSearchParams({
    keyword: String(keyword || '武汉').trim() || '武汉',
    city: '420100',
    view: 'map',
    src: 'geotrip',
  })
  return `https://uri.amap.com/search?${query}`
}

function extractLngLat(loc) {
  if (!loc) return null
  if (typeof loc === 'string') {
    const parts = loc.split(',').map((part) => Number(part.trim()))
    return parts.length === 2 && Number.isFinite(parts[0]) && Number.isFinite(parts[1]) ? parts : null
  }
  const lng = typeof loc.getLng === 'function' ? Number(loc.getLng()) : Number(loc.lng)
  const lat = typeof loc.getLat === 'function' ? Number(loc.getLat()) : Number(loc.lat)
  return Number.isFinite(lng) && Number.isFinite(lat) ? [lng, lat] : null
}

function parsePositiveNumber(value) {
  if (Array.isArray(value) || value === '' || value == null) return null
  const num = Number(value)
  return Number.isFinite(num) && num > 0 ? num : null
}

function cleanTel(tel) {
  if (Array.isArray(tel)) {
    return tel.map((item) => String(item || '').trim()).filter(Boolean).join(' / ')
  }
  const text = String(tel ?? '').trim()
  return text === '[]' ? '' : text
}

function inferNodeTypeFromAmapType(typeText = '') {
  const text = String(typeText || '')
  if (/交通设施|地铁站|公交车站|火车站|机场|港口码头|长途汽车/.test(text)) return 'TRANSIT'
  if (/住宿服务|宾馆酒店|旅馆招待所/.test(text)) return 'HOTEL'
  if (/餐饮服务|中餐厅|快餐厅|咖啡厅|茶艺馆|冷饮店|糕饼店/.test(text)) return 'FOOD'
  return 'CUSTOM'
}

export function normalizeAmapNearbyPoi(poi, { maxRadius = 1000, category = 'hotel' } = {}) {
  const meta = NEARBY_CATEGORIES[category] || NEARBY_CATEGORIES.hotel
  const name = String(poi?.name || '').trim()
  const pos = extractLngLat(poi?.location)
  if (!name || !pos) return null

  const rawDist = poi?.distance
  const hasDist = rawDist !== undefined && rawDist !== null && rawDist !== ''
  const distance = hasDist ? Number(rawDist) : null
  if (maxRadius > 0 && hasDist && (!Number.isFinite(distance) || distance < 0 || distance > maxRadius)) {
    return null
  }

  const [lng, lat] = pos
  if (!inWuhanBounds(lng, lat)) return null

  const rawRating = parsePositiveNumber(poi?.biz_ext?.rating ?? poi?.rating)
  const rating = rawRating != null ? Math.round(rawRating * 10) / 10 : null
  const rawCost = parsePositiveNumber(poi?.biz_ext?.cost ?? poi?.cost)
  const cost = rawCost != null ? Math.round(rawCost * 100) / 100 : null
  const typeParts = String(poi?.type || '').split(';').map((part) => part.trim()).filter(Boolean)
  const typeLabel = typeParts[1] || typeParts[0] || meta.defaultTypeLabel
  const address = String(poi?.address || '').trim() || '武汉市'
  const navUri = `https://uri.amap.com/marker?position=${lng},${lat}&name=${encodeURIComponent(name)}&src=geotrip`

  const item = {
    poiId: String(poi?.id || `${lng.toFixed(5)}_${lat.toFixed(5)}_${name}`),
    name,
    address,
    location: { lng, lat },
    distance,
    distanceText: distance != null ? formatHotelDistance(distance) : `${Math.round(maxRadius / 1000)}km内`,
    rating,
    cost,
    tel: cleanTel(poi?.tel),
    typeLabel,
    nodeType: meta.nodeType,
    navUri,
  }

  if (category === 'transit') {
    item.lines = String(poi?.address || '').trim() || typeLabel
  } else if (category === 'food') {
    item.meituanUrl = `https://www.meituan.com/s/${encodeURIComponent(`武汉 ${name}`)}`
  } else {
    item.ctripUrl = `https://you.ctrip.com/globalsearch/?keyword=${encodeURIComponent(`武汉 ${name}`)}`
    item.meituanUrl = `https://www.meituan.com/s/${encodeURIComponent(`武汉 ${name}`)}`
  }

  return item
}

export function normalizeAmapHotelPoi(poi, maxRadius = 1000) {
  return normalizeAmapNearbyPoi(poi, { maxRadius, category: 'hotel' })
}

/**
 * 后端 /api/spatial/nearby 返回项 → 与高德 JS 结果完全一致的前端结构。
 * 后端已经把 biz_ext 解析成 rating / cost / openHours，这里只做字段搬运与展示兜底。
 */
export function normalizeBackendNearbyItem(raw, category = 'hotel') {
  const meta = NEARBY_CATEGORIES[category] || NEARBY_CATEGORIES.hotel
  const name = String(raw?.name || '').trim()
  const lng = Number(raw?.location?.lng)
  const lat = Number(raw?.location?.lat)
  if (!name || !Number.isFinite(lng) || !Number.isFinite(lat)) return null
  if (!inWuhanBounds(lng, lat)) return null

  const distance = raw?.distance == null ? null : Number(raw.distance)
  const rating = raw?.rating == null ? null : Number(raw.rating)
  const cost = raw?.cost == null ? null : Number(raw.cost)
  const item = {
    poiId: String(raw?.poiId || `${lng.toFixed(5)}_${lat.toFixed(5)}_${name}`),
    name,
    address: String(raw?.address || '').trim() || '武汉市',
    location: { lng, lat },
    distance: Number.isFinite(distance) ? distance : null,
    distanceText: Number.isFinite(distance) ? formatHotelDistance(distance) : `${Math.round(meta.radius / 1000)}km内`,
    rating: Number.isFinite(rating) ? rating : null,
    cost: Number.isFinite(cost) ? cost : null,
    tel: String(raw?.tel || '').trim(),
    typeLabel: String(raw?.typeLabel || '').trim() || meta.defaultTypeLabel,
    nodeType: raw?.nodeType || meta.nodeType,
    openHours: String(raw?.openHours || '').trim(),
    dataSource: raw?.source || 'amap',
    navUri: `https://uri.amap.com/marker?position=${lng},${lat}&name=${encodeURIComponent(name)}&src=geotrip`,
  }

  if (category === 'transit') {
    item.lines = String(raw?.address || '').trim() || item.typeLabel
  } else if (category === 'food') {
    item.meituanUrl = `https://www.meituan.com/s/${encodeURIComponent(`武汉 ${name}`)}`
  } else {
    item.ctripUrl = `https://you.ctrip.com/globalsearch/?keyword=${encodeURIComponent(`武汉 ${name}`)}`
    item.meituanUrl = `https://www.meituan.com/s/${encodeURIComponent(`武汉 ${name}`)}`
  }
  return item
}

/**
 * 优先走后端 /api/spatial/nearby（高德 Web 服务 + 服务端缓存 + PostGIS 回落）。
 * 后端失败时返回 status='error'，由调用方决定是否降级到浏览器端高德 JS。
 */
export async function searchNearbyPlacesByBackend({
  lng,
  lat,
  category = 'hotel',
  radius,
  force = false,
} = {}) {
  const meta = NEARBY_CATEGORIES[category] || NEARBY_CATEGORIES.hotel
  const searchRadius = Number.isFinite(Number(radius)) && Number(radius) > 0 ? Number(radius) : meta.radius
  const numLng = Number(lng)
  const numLat = Number(lat)
  if (!Number.isFinite(numLng) || !Number.isFinite(numLat)) {
    return { status: 'invalid', items: [], message: `当前地点缺少有效坐标，无法检索周边${meta.label}` }
  }

  const cacheKey = `${meta.key}:${numLng.toFixed(4)},${numLat.toFixed(4)}:${searchRadius}`
  if (!force && backendCache.has(cacheKey)) {
    return backendCache.get(cacheKey)
  }

  try {
    const http = await loadHttp()
    const data = await http.get('/spatial/nearby', {
      params: { lng: numLng, lat: numLat, kind: meta.key, radius: searchRadius, limit: 8 },
      silentError: true,
      timeout: 15000,
    })
    const items = (data?.items || [])
      .map((raw) => normalizeBackendNearbyItem(raw, meta.key))
      .filter(Boolean)
      .slice(0, 8)

    if (!items.length) {
      const emptyRes = {
        status: 'empty',
        items: [],
        message: `周围 ${Math.round(searchRadius)}m 内暂未检索到${meta.label}`,
        dataSource: data?.dataSource || 'empty',
      }
      backendCache.set(cacheKey, emptyRes)
      return emptyRes
    }
    const okRes = { status: 'ok', items, message: '', dataSource: data?.dataSource || 'amap' }
    backendCache.set(cacheKey, okRes)
    return okRes
  } catch {
    return { status: 'error', items: [], message: '后端周边检索不可用，已尝试浏览器端检索', dataSource: 'error' }
  }
}

function mapPlaceSearchError(reason, categoryLabel = '周边信息') {
  const text = String(reason?.info || reason?.message || reason || '').toUpperCase()
  if (/KEY|SCODE|PLAT|SIG|AUTH/.test(text)) {
    return '高德 JS API 鉴权或安全密钥校验失败，请检查配置'
  }
  if (/QPS|LIMIT|OVER_LIMIT|429/.test(text)) {
    return '高德检索请求过于频繁，请稍后重试'
  }
  if (/TIMEOUT/.test(text)) {
    return `高德${categoryLabel}检索超时，请点击重试`
  }
  return `高德${categoryLabel}检索失败，请稍后重试或使用下方高德直查链接`
}

function isPlaceholderCredential(val) {
  const clean = String(val || '').trim()
  return !clean || /^(your_|replace_)/i.test(clean)
}

async function ensureAmapPlugins({ key, securityCode, AMapInstance, plugins = ['AMap.PlaceSearch'] } = {}) {
  const cleanKey = String(key || '').trim()
  const cleanSec = String(securityCode || '').trim()
  if (isPlaceholderCredential(cleanKey) || isPlaceholderCredential(cleanSec)) {
    return { status: 'no_key', AMap: null }
  }
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return { status: 'offline', AMap: null }
  }

  let AMap = AMapInstance || (typeof window !== 'undefined' ? window.AMap : null)
  if (!AMap) {
    if (typeof window !== 'undefined') {
      window._AMapSecurityConfig = { securityJsCode: cleanSec }
    }
    const { default: AMapLoader } = await import('@amap/amap-jsapi-loader')
    AMap = await AMapLoader.load({
      key: cleanKey,
      version: '2.0',
      plugins,
    })
  }
  const missing = plugins.filter((name) => {
    const shortName = name.replace(/^AMap\./, '')
    return !AMap?.[shortName]
  })
  if (AMap && missing.length && typeof AMap.plugin === 'function') {
    await new Promise((resolve, reject) => {
      const pluginTimer = setTimeout(() => reject(new Error('TIMEOUT')), 8000)
      AMap.plugin(missing, () => {
        clearTimeout(pluginTimer)
        resolve()
      })
    })
  }
  return { status: 'ok', AMap }
}

export async function searchNearbyPlacesByAmap({
  lng,
  lat,
  category = 'hotel',
  radius,
  key,
  securityCode,
  AMapInstance,
  force = false,
} = {}) {
  const meta = NEARBY_CATEGORIES[category] || NEARBY_CATEGORIES.hotel
  const searchRadius = Number.isFinite(Number(radius)) && Number(radius) > 0 ? Number(radius) : meta.radius
  const numLng = Number(lng)
  const numLat = Number(lat)
  if (!Number.isFinite(numLng) || !Number.isFinite(numLat)) {
    return { status: 'invalid', items: [], message: `当前地点缺少有效坐标，无法检索周边${meta.label}` }
  }

  // ① 后端优先：走服务端高德 Web 服务（带评分/人均/营业时间）+ 服务端缓存 + PostGIS 回落。
  //    即使前端未配置 JS Key 也能出结果，且不消耗浏览器端配额。
  const backendRes = await searchNearbyPlacesByBackend({
    lng: numLng,
    lat: numLat,
    category: meta.key,
    radius: searchRadius,
    force,
  })
  if (backendRes.status === 'ok' || backendRes.status === 'empty') {
    return backendRes
  }

  // ② 后端不可用时，降级到浏览器端高德 JS 检索
  if (isPlaceholderCredential(key) || isPlaceholderCredential(securityCode)) {
    return {
      status: 'no_key',
      items: [],
      message: `未配置高德 JS API Key / 安全密钥，请在根目录 .env 配置后自动拉取 1km 内${meta.label}`,
    }
  }

  const cacheKey = `${meta.key}:${numLng.toFixed(4)},${numLat.toFixed(4)}:${searchRadius}`
  if (!force && nearbyCache.has(cacheKey)) {
    return nearbyCache.get(cacheKey)
  }

  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return { status: 'offline', items: [], message: '当前浏览器处于离线状态，联网后可重试检索' }
  }

  try {
    const pluginRes = await ensureAmapPlugins({
      key,
      securityCode,
      AMapInstance,
      plugins: ['AMap.PlaceSearch'],
    })
    if (pluginRes.status !== 'ok') {
      return { status: pluginRes.status, items: [], message: '高德地图组件不可用' }
    }
    const AMap = pluginRes.AMap
    if (!AMap?.PlaceSearch) {
      return { status: 'error', items: [], message: '高德地点检索插件初始化失败，请点击重试' }
    }

    const searchResult = await new Promise((resolve, reject) => {
      const searchTimer = setTimeout(() => reject(new Error('TIMEOUT')), 10000)
      const placeSearch = new AMap.PlaceSearch({
        type: meta.amapType,
        pageSize: 12,
        pageIndex: 1,
        extensions: 'all',
        city: '武汉',
        citylimit: true,
      })
      placeSearch.searchNearBy('', [numLng, numLat], searchRadius, (status, result) => {
        clearTimeout(searchTimer)
        resolve({ status, result })
      })
    })

    if (searchResult.status === 'no_data') {
      const emptyRes = { status: 'empty', items: [], message: `周围 1km 内暂未检索到${meta.label}` }
      nearbyCache.set(cacheKey, emptyRes)
      return emptyRes
    }

    if (searchResult.status !== 'complete') {
      return { status: 'error', items: [], message: mapPlaceSearchError(searchResult.result, meta.label) }
    }

    const rawPois = searchResult.result?.poiList?.pois || []
    const items = rawPois
      .map((poi) => normalizeAmapNearbyPoi(poi, { maxRadius: searchRadius, category: meta.key }))
      .filter(Boolean)
      .sort((a, b) => (a.distance ?? Infinity) - (b.distance ?? Infinity))
      .slice(0, 8)

    if (!items.length) {
      const emptyRes = { status: 'empty', items: [], message: `周围 1km 内暂未检索到合适${meta.label}` }
      nearbyCache.set(cacheKey, emptyRes)
      return emptyRes
    }

    const okRes = { status: 'ok', items, message: '' }
    nearbyCache.set(cacheKey, okRes)
    return okRes
  } catch (error) {
    return { status: 'error', items: [], message: mapPlaceSearchError(error, meta.label) }
  }
}

export async function searchNearbyHotelsByAmap(options = {}) {
  const res = await searchNearbyPlacesByAmap({ ...options, category: 'hotel' })
  return {
    status: res.status,
    hotels: res.items || [],
    message: res.message || '',
  }
}

export async function searchKeywordPlacesByAmap({
  keyword,
  key,
  securityCode,
  AMapInstance,
} = {}) {
  const cleanKw = String(keyword || '').trim()
  if (!cleanKw) return { status: 'empty', items: [], message: '请输入要搜索的武汉地点或交通站点' }
  if (isPlaceholderCredential(key) || isPlaceholderCredential(securityCode)) {
    return { status: 'no_key', items: [], message: '未配置高德 JS API Key，当前仅支持本地内置检索' }
  }
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return { status: 'offline', items: [], message: '当前离线，仅展示本地内置地点匹配结果' }
  }

  try {
    const pluginRes = await ensureAmapPlugins({
      key,
      securityCode,
      AMapInstance,
      plugins: ['AMap.PlaceSearch'],
    })
    if (pluginRes.status !== 'ok' || !pluginRes.AMap?.PlaceSearch) {
      return { status: 'error', items: [], message: '高德地点搜索初始化失败，请稍后重试' }
    }
    const AMap = pluginRes.AMap
    const searchResult = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('TIMEOUT')), 10000)
      const placeSearch = new AMap.PlaceSearch({
        city: '武汉',
        citylimit: true,
        pageSize: 10,
        pageIndex: 1,
        extensions: 'all',
      })
      placeSearch.search(cleanKw, (status, result) => {
        clearTimeout(timer)
        resolve({ status, result })
      })
    })

    if (searchResult.status === 'no_data') {
      return { status: 'empty', items: [], message: `高德暂未在武汉检索到「${cleanKw}」` }
    }
    if (searchResult.status !== 'complete') {
      return { status: 'error', items: [], message: mapPlaceSearchError(searchResult.result, '地点搜索') }
    }

    const rawPois = searchResult.result?.poiList?.pois || []
    const items = rawPois
      .map((poi) => {
        const nodeType = inferNodeTypeFromAmapType(poi?.type)
        const category = nodeType === 'HOTEL' ? 'hotel' : nodeType === 'TRANSIT' ? 'transit' : nodeType === 'FOOD' ? 'food' : 'hotel'
        const normalized = normalizeAmapNearbyPoi(poi, { maxRadius: 0, category })
        if (!normalized) return null
        return {
          ...normalized,
          nodeType,
          distanceText: '',
        }
      })
      .filter(Boolean)
      .slice(0, 10)

    return items.length
      ? { status: 'ok', items, message: '' }
      : { status: 'empty', items: [], message: `未找到武汉范围内的「${cleanKw}」` }
  } catch (error) {
    return { status: 'error', items: [], message: mapPlaceSearchError(error, '地点搜索') }
  }
}

export async function reverseGeocodeByAmap({
  lng,
  lat,
  key,
  securityCode,
  AMapInstance,
} = {}) {
  const numLng = Number(lng)
  const numLat = Number(lat)
  if (!inWuhanBounds(numLng, numLat)) return null
  if (isPlaceholderCredential(key) || isPlaceholderCredential(securityCode)) return null

  try {
    const pluginRes = await ensureAmapPlugins({
      key,
      securityCode,
      AMapInstance,
      plugins: ['AMap.Geocoder'],
    })
    if (pluginRes.status !== 'ok' || !pluginRes.AMap?.Geocoder) return null
    const AMap = pluginRes.AMap
    const res = await new Promise((resolve) => {
      const timer = setTimeout(() => resolve(null), 6000)
      const geocoder = new AMap.Geocoder({ city: '武汉', radius: 500, extensions: 'all' })
      geocoder.getAddress([numLng, numLat], (status, result) => {
        clearTimeout(timer)
        if (status !== 'complete' || !result?.regeocode) {
          resolve(null)
          return
        }
        const regeo = result.regeocode
        const comp = regeo.addressComponent || {}
        const nearestPoi = Array.isArray(regeo.pois) && regeo.pois[0]?.name ? String(regeo.pois[0].name).trim() : ''
        const roadName = [comp.streetNumber?.street, comp.streetNumber?.number].filter(Boolean).join('')
        const fallbackName = nearestPoi || roadName || comp.township || comp.district || '自定义选点'
        resolve({
          name: fallbackName,
          address: String(regeo.formattedAddress || '').trim() || '武汉市',
        })
      })
    })
    return res
  } catch {
    return null
  }
}
