import { inWuhanBounds, nodePosition } from './wuhanScenicCards.js'

export const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/
export const HHMM_RE = /^(?:[01]\d|2[0-3]):[0-5]\d$/

export function rebuildEditedDay(previous, next) {
  // A route belongs to an ordered pair, not to its departure node alone.
  const routeByPair = new Map(previous.slice(0, -1).map((from, i) => [from, {
    to: previous[i + 1],
    route: from.nextRoute,
  }]))
  return next.map((node, i) => {
    const remembered = routeByPair.get(node)
    return {
      ...node,
      sortOrder: i + 1,
      nextRoute: i < next.length - 1 && remembered?.to === next[i + 1] ? remembered.route || null : null,
    }
  })
}

export function chooseAutoExpandedCards(heights, freeHeight, manual) {
  let free = freeHeight
  heights.forEach((height, idx) => {
    if (manual[idx] === true) free -= height
  })
  const available = []
  for (const [idx, height] of heights.entries()) {
    if (manual[idx] != null || height === 0) continue
    if (height > free) break
    available.push(idx)
    free -= height
  }
  return available
}

function parseMinutes(hhmm) {
  const match = String(hhmm || '').trim().match(/^([01]?\d|2[0-3]):([0-5]\d)$/)
  if (!match) return 9 * 60
  return Number(match[1]) * 60 + Number(match[2])
}

function formatMinutes(totalMin) {
  const clamped = Math.max(0, Math.min(1439, Math.round(totalMin)))
  const h = String(Math.floor(clamped / 60)).padStart(2, '0')
  const m = String(clamped % 60).padStart(2, '0')
  return `${h}:${m}`
}

export function recalculateDayTimeline(nodes, anchorStart = '09:00') {
  if (!Array.isArray(nodes) || !nodes.length) return []
  let cursor = Math.min(1435, parseMinutes(anchorStart))
  return nodes.map((node, i) => {
    if (i > 0) {
      const prev = nodes[i - 1]
      const stay = Math.max(15, Number(prev?.visitDurationMin) || 90)
      const transit = Math.max(10, Number(prev?.nextRoute?.durationMin) || 15)
      cursor = Math.min(1435, cursor + stay + transit)
    }
    return {
      ...node,
      startTime: formatMinutes(cursor),
    }
  })
}

export function rescheduleEditedDay(day, nodes, anchorStart = '09:00') {
  const previousLunch = (day.mealBreaks || []).find((meal) => meal.mealSlot === 'LUNCH')
  const needsLunch = previousLunch && !nodes.some((node) => node.mealSlot === 'LUNCH')
  let cursor = parseMinutes(anchorStart)
  let lunchAttempted = false
  const meals = []
  const issues = []
  const reserveLunch = () => {
    lunchAttempted = true
    cursor = Math.max(cursor, 11 * 60 + 45)
    const duration = Number(previousLunch.durationMin) || 35
    if (cursor + duration > 1440) {
      issues.push({ node: '午餐自理', reason: '当天没有足够的餐歇时间，请删除站点或缩短停留' })
      return
    }
    meals.push({ ...previousLunch, startTime: formatMinutes(cursor), durationMin: duration })
    cursor += duration
  }
  const scheduled = nodes.map((node, i) => {
    const route = nodes[i - 1]?.nextRoute
    const commute = i ? Math.max(0, Number(route?.durationMin ?? 15) || 0) : 0
    const duration = ['ORIGIN', 'TRANSIT', 'DESTINATION'].includes(node.nodeType)
      ? 0 : Math.max(1, Number(node.visitDurationMin) || 90)
    const requested = node.requestedStartTime
    const desired = requested ? parseMinutes(requested) : 0
    if (needsLunch && !lunchAttempted && i && Math.max(desired, cursor + commute) + duration > 12 * 60 + 30) {
      reserveLunch()
    }
    const earliest = cursor + commute
    const start = Math.max(earliest, desired)
    const scheduledStartTime = start <= 1439 ? formatMinutes(start) : null
    if (start + duration > 1440) {
      issues.push({ node: node.name, reason: '预计跨日，请减少站点或缩短停留' })
    } else if (requested && desired < earliest) {
      issues.push({ node: node.name, reason: '与前序游览、通勤或餐时冲突',
        requestedStartTime: requested, scheduledStartTime })
    }
    cursor = start + duration
    return { ...node, startTime: start + duration > 1440 ? null : scheduledStartTime }
  })
  if (needsLunch && nodes.length && !lunchAttempted) {
    reserveLunch()
  }
  return { nodes: scheduled, mealBreaks: meals, scheduleSummary: { issues } }
}

export function updateSummaryTextForDay(summaryText, day) {
  const base = String(summaryText || '')
  if (!day || !day.dayIndex) return base
  const routeText = (day.nodes || []).map((node) => node.name).join(' → ') || '暂无已确认地点'
  const pattern = new RegExp(`(【Day ${day.dayIndex}(?:[^】]*)】)[^；;\\n]*(?:；\\d{2}:\\d{2} 午餐自理[^；;\\n]*)?`)
  if (!pattern.test(base)) return base
  const meals = (day.mealBreaks || []).map((meal) => `；${meal.startTime} ${meal.label} ${meal.durationMin} 分钟`).join('')
  return base.replace(pattern, (_, prefix) => `${prefix}${routeText}${meals}`)
}

export function computeBudgetSummary(days, previous = {}) {
  const breakdown = { scenic: 0, food: 0, hotel: 0, transport: 0 }
  const hotels = new Set()
  const unknownCostPlaces = new Set()
  let missingTransportLegs = 0
  const { hasOrigin = false, ...cleanPrev } = previous || {}
  const prev = cleanPrev
  const people = Math.max(1, Number(prev.people ?? 1) || 1)
  const defaultRooms = Math.ceil(people / 2)
  const includesHotel = prev.budgetIncludesHotel ?? !(Number(prev.hotelCostOutsideBudget) > 0)
  let lodgingCost = 0
  let sawLodging = false
  const safeDays = Array.isArray(days) ? days : []
  const hasCustomNights =
    prev.hotelNights !== undefined &&
    prev.hotelNights !== null &&
    prev.hotelNights !== '' &&
    Number.isFinite(Number(prev.hotelNights)) &&
    Number(prev.hotelNights) >= 0
  const nights = hasCustomNights
    ? Math.max(0, Math.round(Number(prev.hotelNights)))
    : Math.max(safeDays.length - 1, 0)

  safeDays.forEach((d) => {
    const nodes = d?.nodes || []
    if (d?.originRoute && nodes.length > 0) {
      if (d.originRoute.estimatedCost == null) missingTransportLegs++
      else breakdown.transport += Number(d.originRoute.estimatedCost) || 0
    } else if (d?.dayIndex === 1 && nodes.length > 0 && hasOrigin) {
      missingTransportLegs++
    }
    nodes.forEach((n, i) => {
      const nodeType = String(n?.nodeType || 'SCENIC').toUpperCase()
      const isWaypoint = ['ORIGIN', 'TRANSIT', 'CUSTOM', 'DESTINATION'].includes(nodeType)
      if (!isWaypoint && (n?.estimatedCost == null || (n?.ticketPrice == null && n?.poiFacts?.ticket?.status !== 'not_applicable'))) {
        unknownCostPlaces.add(n.name)
      }
      if (i < nodes.length - 1 && n?.nextRoute?.estimatedCost == null) missingTransportLegs++
      const cost = Math.max(Number(n?.ticketPrice || 0) || 0, Number(n?.estimatedCost || 0) || 0)
      if (nodeType === 'HOTEL') {
        sawLodging = true
        const key = n.poiId || n.name
        if (!hotels.has(key)) {
          hotels.add(key)
          lodgingCost += cost * (n.rooms ?? defaultRooms) * nights
        }
      } else if (['FOOD', 'BREAKFAST'].includes(nodeType)) {
        breakdown.food += cost * people
      } else if (['ORIGIN', 'TRANSIT'].includes(nodeType)) {
        breakdown.transport += cost * people
      } else if (nodeType === 'CUSTOM') {
        if (cost > 0) breakdown.scenic += cost * people
      } else {
        breakdown.scenic += cost * people
      }
      breakdown.transport += Number(n?.nextRoute?.estimatedCost || 0) || 0
    })
    for (const lodging of d.lodgings || []) {
      sawLodging = true
      if (lodging.estimatedCost == null) unknownCostPlaces.add(lodging.name)
      lodgingCost += (Number(lodging.estimatedCost) || 0) * (lodging.rooms ?? defaultRooms)
    }
  })

  const round2 = (v) => Math.round(v * 100) / 100
  breakdown.scenic = round2(breakdown.scenic)
  breakdown.food = round2(breakdown.food)
  breakdown.hotel = includesHotel ? round2(lodgingCost) : 0
  breakdown.transport = round2(breakdown.transport)

  const rawLimit = Number(prev.totalBudget ?? 2000)
  const limit = Number.isFinite(rawLimit) ? rawLimit : 2000
  const total = round2(breakdown.scenic + breakdown.food + breakdown.hotel + breakdown.transport)
  return {
    ...prev,
    people,
    ...(prev.budgetIncludesHotel != null || sawLodging ? { budgetIncludesHotel: includesHotel } : {}),
    hotelCostOutsideBudget: includesHotel ? 0 : sawLodging || prev.budgetIncludesHotel != null
      ? round2(lodgingCost) : Number(prev.hotelCostOutsideBudget) || 0,
    ...(hasCustomNights ? { hotelNights: nights } : {}),
    budgetSource: 'current_calculation',
    totalBudget: limit,
    estimatedTotalCost: total,
    isOverBudget: total > limit,
    overBudgetAmount: round2(Math.max(0, total - limit)),
    unknownCostPlaces: [...unknownCostPlaces],
    missingTransportLegs,
    isCostComplete: unknownCostPlaces.size === 0 && missingTransportLegs === 0,
    breakdown,
  }
}

export function formatDayDate(startDate, dayIndex = 1) {
  const match = String(startDate || '').trim().match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const base = new Date(year, month - 1, day)
  if (base.getFullYear() !== year || base.getMonth() !== month - 1 || base.getDate() !== day) {
    return null
  }
  const offset = Math.max(0, Math.round(Number(dayIndex) || 1) - 1)
  const target = new Date(year, month - 1, day + offset)
  const yyyy = target.getFullYear()
  const mm = String(target.getMonth() + 1).padStart(2, '0')
  const dd = String(target.getDate()).padStart(2, '0')
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  const weekday = weekdays[target.getDay()]
  return {
    iso: `${yyyy}-${mm}-${dd}`,
    short: `${mm}/${dd}`,
    weekday,
    label: `${mm}/${dd} ${weekday}`,
    full: `${yyyy}-${mm}-${dd} ${weekday}`,
  }
}

export function formatTransitRoute(nextRoute) {
  const transit = nextRoute?.transit
  if (!transit || typeof transit !== 'object') return null
  const linesText = String(transit.lineSummary || '').trim() ||
    (Array.isArray(transit.lineNames) ? transit.lineNames.filter(Boolean).join(' → ') : '')
  const walkMeters = Number(transit.walkingDistanceMeters)
  const walkText = Number.isFinite(walkMeters) && walkMeters > 0
    ? (walkMeters < 1000 ? `步行 ${Math.round(walkMeters)}m` : `步行 ${(walkMeters / 1000).toFixed(1)}km`)
    : ''
  const fare = Number(transit.cost)
  const fareText = Number.isFinite(fare) && fare > 0 ? `票价约 ¥${Math.round(fare * 10) / 10}` : ''
  if (!linesText && !walkText && !fareText) return null
  return { linesText, walkText, fareText }
}

export function sanitizeHttpUrl(url) {
  const raw = String(url || '').trim()
  if (!raw) return ''
  try {
    const parsed = new URL(raw)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : ''
  } catch {
    return ''
  }
}

export function sanitizeBookingLinks(links) {
  if (!Array.isArray(links)) return []
  return links
    .filter((item) => item && typeof item === 'object' && typeof item.url === 'string' && item.url.trim())
    .map((item) => {
      const clean = {}
      Object.entries(item).forEach(([k, v]) => {
        if (v != null && String(v).trim() !== '') {
          clean[String(k)] = String(v)
        }
      })
      return clean
    })
}

export function swapExpansionMap(manual, fromIdx, toIdx) {
  const next = { ...(manual || {}) }
  if (fromIdx === toIdx) return next
  const fromVal = next[fromIdx]
  const toVal = next[toIdx]
  if (toVal === undefined) delete next[fromIdx]
  else next[fromIdx] = toVal
  if (fromVal === undefined) delete next[toIdx]
  else next[toIdx] = fromVal
  return next
}

const round2 = (v) => Math.round(v * 100) / 100
const round6 = (v) => Math.round(v * 1000000) / 1000000

function calcHaversineKm(lng1, lat1, lng2, lat2) {
  const toRad = (deg) => (deg * Math.PI) / 180
  const dLat = toRad(lat2 - lat1)
  const dLng = toRad(lng2 - lng1)
  const sinLat = Math.sin(dLat / 2)
  const sinLng = Math.sin(dLng / 2)
  const a = sinLat * sinLat + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * sinLng * sinLng
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)))
}

export function chinaTodayIso() {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(new Date())
    const y = parts.find((p) => p.type === 'year')?.value
    const m = parts.find((p) => p.type === 'month')?.value
    const d = parts.find((p) => p.type === 'day')?.value
    if (y && m && d) return `${y}-${m}-${d}`
  } catch {
    // 降级本地时钟
  }
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function resolveTripStartDate(data, fallbackDate = '') {
  const candidates = [
    data?.startDate,
    data?.parsedIntent?.start_date,
    data?.optimizationMetrics?._startDate,
    data?.optimizationMetrics?._planningContext?.startDate,
    data?.days?.[0]?.date,
    fallbackDate,
  ]
  for (const cand of candidates) {
    const clean = String(cand || '').trim()
    if (ISO_DATE_RE.test(clean) && formatDayDate(clean, 1)) {
      return clean
    }
  }
  return ''
}

export function normalizeOrigin(raw) {
  if (!raw || typeof raw !== 'object') return null
  const name = String(raw.name || '').trim().slice(0, 100)
  const lng = Number(raw.lng ?? raw.location?.lng)
  const lat = Number(raw.lat ?? raw.location?.lat)
  if (!name || !inWuhanBounds(lng, lat)) return null
  const dep = String(raw.departureTime || '').trim()
  return {
    name,
    lng: round6(lng),
    lat: round6(lat),
    departureTime: HHMM_RE.test(dep) ? dep : '08:00',
  }
}

export function getTripOrigin(trip) {
  return (
    normalizeOrigin(trip?.parsedIntent?.origin) ||
    normalizeOrigin(trip?.optimizationMetrics?._planningContext?.origin)
  )
}

export function dayTransportMode(trip, dayIndex) {
  const day = (trip?.days || []).find((item) => item.dayIndex === dayIndex)
  const setting = trip?.optimizationMetrics?._planningContext?.dayConstraints?.find((item) => item.dayIndex === dayIndex)
  return day?.transportMode || setting?.transportMode || trip?.transportMode || 'transit'
}

export function preservePlanningMetrics(metrics) {
  if (!metrics || typeof metrics !== 'object') return {}
  const preserved = {}
  if (typeof metrics._startDate === 'string' && metrics._startDate) {
    preserved._startDate = metrics._startDate
  }
  if (metrics._planningContext && typeof metrics._planningContext === 'object') {
    preserved._planningContext = JSON.parse(JSON.stringify(metrics._planningContext))
  }
  return preserved
}

export function buildFirstStopSignature(node) {
  const pos = nodePosition(node)
  const startTime = String(node?.startTime || '').trim()
  if (!pos || !HHMM_RE.test(startTime)) return null
  return {
    poiId: String(node?.poiId || ''),
    name: String(node?.name || ''),
    lng: round6(pos[0]),
    lat: round6(pos[1]),
    startTime,
  }
}

export function estimateOriginLeg(origin, destinationNode, transportMode = 'transit', people = 1) {
  const validOrigin = normalizeOrigin(origin)
  const destPos = nodePosition(destinationNode)
  if (!validOrigin || !destPos) return null
  const mode = ['transit', 'driving', 'walking'].includes(transportMode) ? transportMode : 'transit'
  const pax = Math.max(1, Math.min(30, Math.round(Number(people) || 1)))
  const kmRaw = calcHaversineKm(validOrigin.lng, validOrigin.lat, destPos[0], destPos[1])
  const distanceMeters = Math.round(kmRaw * 1350)
  const km = distanceMeters / 1000
  const sameLocation = distanceMeters < 1
  const speed = { walking: 4.5, transit: 24.0, driving: 32.0 }[mode]
  const durationMin = sameLocation ? 0 : Math.max(1, Math.ceil((km / speed) * 60))

  let costFields
  if (mode === 'walking' || km === 0) {
    costFields = { estimatedCost: 0, costStatus: 'free', costNote: '步行无交通票价' }
  } else if (mode === 'transit') {
    const unit = 2 + Math.ceil(Math.max(0, km - 4) / 6)
    costFields = {
      estimatedCost: round2(unit * pax),
      costStatus: 'estimate',
      costNote: '无方案票价，按距离分档估算公交费用，不代表实际票价',
    }
  } else {
    const vehicles = Math.ceil(pax / 4)
    const fare = 10 + Math.max(0, km - 3) * 2
    costFields = {
      estimatedCost: round2(fare * vehicles),
      costStatus: 'estimate',
      costNote: `按 ${vehicles} 辆车的打车参考模型估算，不含停车、过路费或临时溢价`,
    }
  }

  return {
    mode,
    source: sameLocation ? 'same_location' : 'estimate',
    distanceMeters,
    durationMin,
    polyline: `${validOrigin.lng},${validOrigin.lat};${destPos[0]},${destPos[1]}`,
    ...costFields,
  }
}

export function syncPlanningContextOriginRoute(trip) {
  if (!trip || typeof trip !== 'object') return { valid: false, invalidated: false }
  const day1 = (trip.days || []).find((d) => d.dayIndex === 1)
  const metrics = trip.optimizationMetrics
  const ctx = metrics && typeof metrics === 'object' ? metrics._planningContext : null
  const origin = getTripOrigin(trip)
  const mode = dayTransportMode(trip, 1)

  if (!origin) {
    if (day1?.originRoute) day1.originRoute = null
    return { valid: false, invalidated: false }
  }

  if (!day1 || !(day1.nodes?.length)) {
    const hadRoute = Boolean(day1?.originRoute || ctx?.originRoute)
    if (day1) day1.originRoute = null
    if (ctx && typeof ctx === 'object') ctx.originRoute = null
    return { valid: false, invalidated: hadRoute }
  }

  if (ctx && typeof ctx === 'object') {
    const curFirst = buildFirstStopSignature(day1.nodes[0])
    const prevFirst = ctx.firstStop
    const firstMatch = Boolean(
      curFirst &&
      prevFirst &&
      String(curFirst.poiId || '') === String(prevFirst.poiId || '') &&
      String(curFirst.name || '') === String(prevFirst.name || '') &&
      Math.abs(Number(curFirst.lng) - Number(prevFirst.lng)) < 1e-6 &&
      Math.abs(Number(curFirst.lat) - Number(prevFirst.lat)) < 1e-6 &&
      curFirst.startTime === prevFirst.startTime
    )
    const curPeople = Math.max(1, Math.round(Number(trip.budgetSummary?.people ?? ctx.people) || 1))
    const peopleMatch = Number(ctx.people) === curPeople
    const modeMatch = ctx.transportMode === mode
    const curStartDate = String(trip.startDate || day1.date || '')
    const dateMatch = String(ctx.startDate || '') === curStartDate
    const route = day1.originRoute || ctx.originRoute
    const routeMatch = Boolean(route && typeof route === 'object' && route.mode === mode)

    if (firstMatch && peopleMatch && modeMatch && dateMatch && routeMatch) {
      day1.originRoute = route
      ctx.originRoute = route
      return { valid: true, invalidated: false }
    }
    const hadRoute = Boolean(day1.originRoute || ctx.originRoute)
    day1.originRoute = null
    ctx.originRoute = null
    return { valid: false, invalidated: hadRoute }
  }

  if (day1.originRoute && day1.originRoute.mode !== mode) {
    day1.originRoute = null
    return { valid: false, invalidated: true }
  }
  return { valid: Boolean(day1.originRoute), invalidated: false }
}
export function combineRoutesViaStation(legs, station) {
  if (legs.length !== 2 || legs.some(leg => leg?.source !== 'amap' || !leg.polyline)) return null
  const sum = (field) => legs.reduce((total, leg) => total + (Number(leg[field]) || 0), 0)
  const priced = legs.every(leg => leg.estimatedCost != null)
  const transit = legs.map(leg => leg.transit || {})
  return {
    mode: legs[0].mode, source: 'amap',
    durationMin: sum('durationMin'), durationSec: sum('durationSec'),
    distanceMeters: sum('distanceMeters'),
    polyline: legs.map(leg => leg.polyline).join(';'),
    estimatedCost: priced ? Math.round(sum('estimatedCost') * 100) / 100 : null,
    costStatus: priced && legs.every(leg => leg.costStatus === 'provider_estimate') ? 'provider_estimate' : 'estimate',
    costPeople: legs[0].costPeople,
    viaStation: { name: station.name, location: station.location },
    transit: {
      rides: transit.flatMap(leg => leg.rides || []),
      lineNames: [...new Set(transit.flatMap(leg => leg.lineNames || []))],
      walkingDistanceMeters: transit.reduce((total, leg) => total + (Number(leg.walkingDistanceMeters) || 0), 0),
    },
  }
}
