import test from 'node:test'
import assert from 'node:assert/strict'
import { buildWuhanMapSvg, isValidWuhanPosition, unprojectVectorPoint } from '../src/map/vectorMap.js'
import { PRESET_TRIPS } from '../src/data/presets.js'
import {
  buildFirstStopSignature,
  chooseAutoExpandedCards,
  combineRoutesViaStation,
  computeBudgetSummary,
  dayTransportMode,
  estimateOriginLeg,
  formatDayDate,
  formatTransitRoute,
  preservePlanningMetrics,
  rebuildEditedDay,
  recalculateDayTimeline,
  rescheduleEditedDay,
  resolveTripStartDate,
  sanitizeBookingLinks,
  swapExpansionMap,
  syncPlanningContextOriginRoute,
  updateSummaryTextForDay,
} from '../src/domain/tripEdits.js'
import { normalizeAmapHotelPoi, normalizeAmapNearbyPoi } from '../src/api/nearbyPlaces.js'
import { WUHAN_TRANSIT_HUBS, findNearestBuiltinTransit, searchLocalPlaces } from '../src/domain/places.js'

const localNodes = [
  { name: '昙华林', location: { lng: 114.3016, lat: 30.5548 }, nextRoute: { source: 'amap', polyline: '114.3016,30.5548;114.301,30.550;114.3026,30.5446' } },
  { name: '黄鹤楼', location: { lng: 114.3026, lat: 30.5446 }, nextRoute: { source: 'amap', polyline: '114.3026,30.5446;114.2935,30.5506' } },
  { name: '中华路码头', location: { lng: 114.2935, lat: 30.5506 } },
]

test('per-night room overrides stay independent across each arrival day and budget size', () => {
  for (let dayCount = 1; dayCount <= 7; dayCount++) {
    for (const people of [1, 3, 6]) {
      for (const explicitRooms of [null, 1, 2, 5, 30]) {
        const days = Array.from({ length: dayCount }, (_, i) => ({
          dayIndex: i + 1,
          nodes: i === dayCount - 1 ? [{ name: '晚餐', nodeType: 'FOOD', estimatedCost: 40,
            poiFacts: { ticket: { status: 'not_applicable' } } }] : [],
          lodgings: [{ name: '同一家酒店', estimatedCost: 120 + i,
            rooms: i === dayCount - 1 ? explicitRooms : null }],
        }))
        const budget = computeBudgetSummary(days, { people })
        const defaultRooms = Math.ceil(people / 2)
        const expected = days.reduce((sum, day) => {
          const room = day.lodgings[0]
          return sum + room.estimatedCost * (room.rooms ?? defaultRooms)
        }, 0)
        assert.equal(budget.breakdown.hotel, expected)
        assert.equal(budget.breakdown.food, 40 * people)
        assert.equal(budget.missingTransportLegs, 0)
        const excluded = computeBudgetSummary(days, { people, budgetIncludesHotel: false })
        assert.equal(excluded.breakdown.hotel, 0)
        assert.equal(excluded.hotelCostOutsideBudget, expected)
        assert.equal(excluded.estimatedTotalCost, 40 * people)
      }
    }
  }
})

test('a chosen station merges confirmed legs, alighting details and fare without adding a visit', () => {
  const station = { name: '小洪山站', location: { lng: 114.35, lat: 30.54 } }
  const first = { mode: 'transit', source: 'amap', durationMin: 10, durationSec: 600,
    distanceMeters: 900, polyline: '114.34,30.54;114.35,30.54',
    estimatedCost: 0, costStatus: 'free', transit: { walkingDistanceMeters: 900 } }
  const ride = { board: '小洪山', alight: '梨园', line: '8号线' }
  const second = { mode: 'transit', source: 'amap', durationMin: 24, durationSec: 1440,
    distanceMeters: 6000, polyline: '114.35,30.54;114.38,30.58',
    estimatedCost: 3, costStatus: 'provider_estimate',
    transit: { rides: [ride], lineNames: ['8号线'], walkingDistanceMeters: 240 } }
  const route = combineRoutesViaStation([first, second], station)
  assert.equal(route.durationMin, 34)
  assert.equal(route.estimatedCost, 3)
  assert.deepEqual(route.viaStation, station)
  assert.deepEqual(route.transit.rides, [ride])
  assert.equal(route.transit.walkingDistanceMeters, 1140)
  assert.match(route.polyline, /114\.35,30\.54/)
  assert.equal(combineRoutesViaStation([first, { ...second, source: 'fallback' }], station), null)
  assert.equal(combineRoutesViaStation([first, { ...second, estimatedCost: null }], station).estimatedCost, null)
})

test('daily transport changes keep other days and the first origin leg independent', () => {
  const first = { name: '首站', poiId: 'first', startTime: '15:30', location: { lng: 114.3, lat: 30.5 } }
  const route = { mode: 'driving', source: 'amap', durationMin: 30, estimatedCost: 20 }
  const trip = { transportMode: 'transit', startDate: '2026-12-10', budgetSummary: { people: 1 },
    parsedIntent: { origin: { name: '武汉站', lng: 114.4, lat: 30.6, departureTime: '15:00' } },
    days: [{ dayIndex: 1, transportMode: 'driving', nodes: [first], originRoute: route },
           { dayIndex: 2, transportMode: 'transit', nodes: [] }],
    optimizationMetrics: { _planningContext: { startDate: '2026-12-10', transportMode: 'driving', people: 1,
      firstStop: buildFirstStopSignature(first), originRoute: route } } }
  assert.equal(dayTransportMode(trip, 1), 'driving')
  trip.days[1].transportMode = 'walking'
  assert.equal(dayTransportMode(trip, 2), 'walking')
  assert.equal(syncPlanningContextOriginRoute(trip).valid, true)
  trip.days[0].transportMode = 'walking'
  assert.equal(syncPlanningContextOriginRoute(trip).invalidated, true)
})

test('return terminal costs no visit time and is kept as the final timed destination', () => {
  const nodes = [{ name: '景点', nodeType: 'SCENIC', startTime: '15:30', visitDurationMin: 60,
                  ticketPrice: 0, estimatedCost: 0, nextRoute: { mode: 'transit', durationMin: 30, estimatedCost: 3 } },
                 { name: '武汉站', nodeType: 'DESTINATION', visitDurationMin: 0, ticketPrice: null, estimatedCost: 0 }]
  const day = rescheduleEditedDay({ dayIndex: 4 }, nodes, '15:30')
  assert.equal(day.nodes[1].startTime, '17:00')
  assert.equal(day.nodes[1].visitDurationMin, 0)
  const budget = computeBudgetSummary([{ ...day, dayIndex: 4 }])
  assert.equal(budget.breakdown.transport, 3)
  assert.deepEqual(budget.unknownCostPlaces, [])
})

test('separate lodgings add room cost but do not create a missing travel leg', () => {
  const day = { dayIndex: 1, nodes: [{ ...localNodes[2], ticketPrice: 0, estimatedCost: 0 }],
    lodgings: [{ name: '测试酒店', estimatedCost: 240 }] }
  const result = computeBudgetSummary([day], { people: 3 })
  assert.equal(result.breakdown.hotel, 480)
  assert.equal(result.breakdown.transport, 0)
  assert.equal(result.missingTransportLegs ?? 0, 0)
})

test('eight closely spaced stations have separate label boxes and full accessible names', () => {
  const nodes = Array.from({ length: 8 }, (_, i) => ({
    name: `武汉城市步行路线第 ${i + 1} 站完整名称`,
    location: { lng: 114.3002 + (i % 3) * 0.00002, lat: 30.5502 + i * 0.00002 },
  }))
  const svg = buildWuhanMapSvg({ days: [{ dayIndex: 1, nodes }] }, { showMapKey: false })
  const labels = [...svg.matchAll(/<g class="svg-node"[^>]*>[\s\S]*?<rect x="([^"]+)" y="([^"]+)" width="([^"]+)" height="21"/g)]
    .map((match) => match.slice(1).map(Number))
  assert.equal(labels.length, 8)
  for (const [i, [x, y, w]] of labels.entries()) {
    assert.match(svg, new RegExp(`aria-label="第 1 天，第 ${i + 1} 站，${nodes[i].name}"`))
    for (const [otherX, otherY, otherW] of labels.slice(0, i)) {
      assert.ok(Math.abs(y - otherY) >= 21 || x + w <= otherX || otherX + otherW <= x)
    }
  }
})

test('focused local map shows two route legs and three numbered stops', () => {
  const svg = buildWuhanMapSvg({ days: [
    { dayIndex: 1, nodes: localNodes },
    { dayIndex: 2, nodes: [{ name: '东湖', location: { lng: 114.391, lat: 30.56 } }] },
  ] }, { focusDayIndex: 1 })
  assert.equal((svg.match(/class="route-leg"/g) || []).length, 2)
  assert.match(svg, /D1-3 中华路码头/)
  assert.doesNotMatch(svg, /D2-1 东湖/)
  assert.match(svg, /rotate\(/)
})

test('editing stops drops stale route legs and keeps unchanged pairs', () => {
  const [a, b, c] = localNodes
  assert.deepEqual(rebuildEditedDay(localNodes, [a, c]).map(n => n.nextRoute), [null, null])
  const reordered = rebuildEditedDay(localNodes, [b, c, a])
  assert.equal(reordered[0].nextRoute, b.nextRoute)
  assert.equal(reordered[1].nextRoute, null)
  assert.deepEqual(reordered.map(n => n.sortOrder), [1, 2, 3])
})

test('automatic expansion respects stop order even if a later card is shorter', () => {
  assert.deepEqual(chooseAutoExpandedCards([90, 140, 45], 180, {}), [0])
  assert.deepEqual(chooseAutoExpandedCards([90, 140, 45], 245, {}), [0, 1])
  assert.deepEqual(chooseAutoExpandedCards([90, 140, 45], 245, { 1: false }), [0, 2])
})

test('Tingtao preset markers and navigation share the on-land entrance POI', () => {
  const stops = PRESET_TRIPS.flatMap(trip => trip.days.flatMap(day => day.nodes))
    .filter(node => node.name.includes('听涛'))
  assert.equal(stops.length, 2)
  for (const stop of stops) {
    assert.deepEqual(stop.location, { lng: 114.376195, lat: 30.573833 })
    assert.equal(new URL(stop.navUri).searchParams.get('position'), '114.376195,30.573833')
  }
})

test('preset trip budgetSummary matches recomputed node breakdown', () => {
  for (const trip of PRESET_TRIPS) {
    const recomputed = computeBudgetSummary(trip.days, trip.budgetSummary)
    assert.deepEqual(recomputed.breakdown, trip.budgetSummary.breakdown)
    assert.equal(recomputed.estimatedTotalCost, trip.budgetSummary.estimatedTotalCost)
    assert.equal(recomputed.isOverBudget, trip.budgetSummary.isOverBudget)
  }
})

test('isValidWuhanPosition rejects missing, NaN and out-of-bounds coordinates', () => {
  assert.equal(isValidWuhanPosition(null), false)
  assert.equal(isValidWuhanPosition({ location: {} }), false)
  assert.equal(isValidWuhanPosition({ location: { lng: Number.NaN, lat: 30.55 } }), false)
  assert.equal(isValidWuhanPosition({ location: { lng: 116.4, lat: 39.9 } }), false)
  assert.equal(isValidWuhanPosition({ location: { lng: 114.302556, lat: 30.544639 } }), true)
})

test('out-of-bounds nodes do not enter SVG framing, markers or route legs', () => {
  const valid = { days: [{ dayIndex: 1, nodes: localNodes }] }
  const invalid = { name: '越界节点', location: { lng: 0, lat: 0 } }
  const nullPosition = { name: '缺少坐标', location: null }
  const withInvalid = { days: [{ dayIndex: 1, nodes: [...localNodes, invalid, nullPosition] }] }
  assert.equal(buildWuhanMapSvg(withInvalid), buildWuhanMapSvg(valid))
  assert.match(buildWuhanMapSvg({ days: [{ dayIndex: 1, nodes: [invalid] }] }), /当前没有可落图的行程节点/)
})

test('vector zoom retains the chosen anchor and pan clamps within the map', () => {
  const fit = initialVectorView()
  assert.deepEqual(vectorViewBox(fit), [0, 0, 900, 560])
  const zoomed = zoomVectorView(fit, 2, 0.25, 0.75)
  assert.deepEqual(vectorViewBox(zoomed), [112.5, 210, 450, 280])
  assert.deepEqual(vectorViewBox(panVectorView(zoomed, -500, 500)), [0, 280, 450, 280])
  assert.deepEqual(zoomVectorView(zoomed, 0.5), fit)
})

test('unverified zero is not free and preset entrance changes invalidate neighboring segments', () => {
  assert.equal(ticketLabel({ ticketPrice: 0 }), '待核实')
  assert.equal(ticketLabel({ ticketPrice: 0, poiFacts: { ticket: { status: 'free' } } }), '免费')
  const poiFacts = { access: { label: '入口', lng: 114.376195, lat: 30.573833 } }
  const [first, middle, last] = localNodes
  const result = applyCatalogToPreset({ days: [{ nodes: [first, middle, last] }] },
    (node) => node === middle ? { amap_poi_id: 'test-id', poiFacts } : undefined)
  assert.equal(result.days[0].nodes[0].nextRoute, null)
  assert.equal(result.days[0].nodes[1].nextRoute, null)
  assert.equal(new URL(result.days[0].nodes[1].navUri).searchParams.get('position'), '114.376195,30.573833')
})

test('editing uses actual travel time, moves lunch and flags requested times and overflow', () => {
  const a = { name: '第一站', visitDurationMin: 120, nextRoute: { durationMin: 30 } }
  const b = { name: '第二站', visitDurationMin: 120, requestedStartTime: '11:00' }
  const lunch = { mealSlot: 'LUNCH', durationMin: 35, label: '午餐自理（预留时间）' }
  const day = rescheduleEditedDay({ mealBreaks: [lunch] }, [a, b], '09:00')
  assert.equal(day.mealBreaks[0].startTime, '11:45')
  assert.equal(day.nodes[1].startTime, '12:50')
  assert.equal(day.scheduleSummary.issues[0].requestedStartTime, '11:00')
  assert.equal(rescheduleEditedDay({}, [a, b], '23:00').nodes[1].startTime, null)
  assert.match(updateSummaryTextForDay('【Day 1】旧；12:00 午餐自理（预留时间） 35 分钟', { dayIndex: 1, ...day }), /；11:45 午餐自理/)
})

test('recalculateDayTimeline keeps times monotonic and clamped below 23:55', () => {
  const reordered = recalculateDayTimeline([
    { name: '站A', visitDurationMin: 90, nextRoute: { durationMin: 20 } },
    { name: '站B', visitDurationMin: 180, nextRoute: { durationMin: 60 } },
    { name: '站C', visitDurationMin: 120, nextRoute: null },
  ], '21:00')
  assert.deepEqual(reordered.map((n) => n.startTime), ['21:00', '22:50', '23:55'])
})

test('updateSummaryTextForDay handles single-line and multi-line summaries without touching other days', () => {
  const singleLine = '【Day 1 武昌古城线】旧A → 旧B；【Day 2 汉口风情线】古德寺 → 汉口江滩'
  const updatedSingle = updateSummaryTextForDay(singleLine, {
    dayIndex: 1,
    nodes: [{ name: '黄鹤楼' }, { name: '湖北省博物馆' }],
  })
  assert.equal(updatedSingle, '【Day 1 武昌古城线】黄鹤楼 → 湖北省博物馆；【Day 2 汉口风情线】古德寺 → 汉口江滩')

  const multiLine = '【Day 1 武昌线】旧A\n【Day 2 汉口线】古德寺'
  const updatedMulti = updateSummaryTextForDay(multiLine, {
    dayIndex: 2,
    nodes: [{ name: '晴川阁' }],
  })
  assert.equal(updatedMulti, '【Day 1 武昌线】旧A\n【Day 2 汉口线】晴川阁')
})

test('swapExpansionMap exchanges expansion state without leaving undefined keys', () => {
  const swapped = swapExpansionMap({ 0: true, 2: false }, 0, 1)
  assert.deepEqual(swapped, { 1: true, 2: false })
  assert.equal('0' in swapped, false)
})

test('sanitizeBookingLinks removes malformed items and coerces fields to strings', () => {
  const cleaned = sanitizeBookingLinks([
    null,
    { platform: '美团', url: '' },
    { platform: 123, url: 'https://example.com', extra: null },
  ])
  assert.deepEqual(cleaned, [{ platform: '123', url: 'https://example.com' }])
})

test('buildWuhanMapSvg shares identical projection padding across basemap, routes and markers', () => {
  const bridgeTrip = {
    days: [{
      dayIndex: 1,
      nodes: [
        { name: '汉阳桥头', location: { lng: 114.281, lat: 30.551 } },
        { name: '武昌桥头', location: { lng: 114.294, lat: 30.546 } },
      ],
    }],
  }
  const svg = buildWuhanMapSvg(bridgeTrip, { focusDayIndex: 1 })
  const bridgeMatch = svg.match(/<line x1="([^"]+)" y1="([^"]+)" x2="([^"]+)" y2="([^"]+)" stroke="#10223F"/)
  assert.ok(bridgeMatch)
  const [, bx1, by1, bx2, by2] = bridgeMatch
  const legMatch = svg.match(/class="route-leg" points="([^ ]+) ([^"]+)"/)
  assert.ok(legMatch)
  assert.equal(legMatch[1], `${bx1},${by1}`)
  assert.equal(legMatch[2], `${bx2},${by2}`)
  const circles = [...svg.matchAll(/<circle cx="([^"]+)" cy="([^"]+)"/g)]
  assert.equal(circles.length, 2)
  assert.deepEqual([circles[0][1], circles[0][2]], [bx1, by1])
  assert.deepEqual([circles[1][1], circles[1][2]], [bx2, by2])
})
import { initialVectorView, panVectorView, vectorViewBox, zoomVectorView } from '../src/map/vectorViewport.js'
import { applyCatalogToPreset, ticketLabel } from '../src/domain/poiFacts.js'
import { mapLoadMessage, modelFallbackMessage } from '../src/api/serviceFailure.js'
import { formatWeekLabel, isRainyCast, resolveDayIso, weatherIcon } from '../src/api/weather.js'

test('service recovery labels distinguish known causes and do not echo SDK diagnostics', () => {
  assert.match(mapLoadMessage({}, false), /已离线/)
  assert.match(mapLoadMessage({ status: 403, message: 'do not expose diagnostic' }), /鉴权失败/)
  assert.match(mapLoadMessage({ status: 429 }), /限流/)
  assert.match(mapLoadMessage({ message: 'timeout' }), /超时/)
  assert.doesNotMatch(mapLoadMessage({ message: 'do not expose diagnostic' }), /diagnostic/)
  assert.match(modelFallbackMessage('LLM_RATE_LIMIT'), /限流.*空间算法.*重试/)
})

test('formatDayDate computes cross-month weekdays and rejects invalid dates', () => {
  const day3 = formatDayDate('2026-12-30', 3)
  assert.deepEqual(day3, {
    iso: '2027-01-01',
    short: '01/01',
    weekday: '周五',
    label: '01/01 周五',
    full: '2027-01-01 周五',
  })
  assert.equal(formatDayDate('2026-02-30', 1), null)
  assert.equal(formatDayDate('', 1), null)
})

test('formatTransitRoute formats subway lines, walking distance and fare', () => {
  assert.deepEqual(
    formatTransitRoute({ transit: { lineSummary: '地铁2号线 → 402路', walkingDistanceMeters: 520, cost: 4 } }),
    { linesText: '地铁2号线 → 402路', walkText: '步行 520m', fareText: '票价约 ¥4' }
  )
  assert.equal(formatTransitRoute(null), null)
})

test('computeBudgetSummary recalculates scenic and hotel costs from people and custom hotelNights', () => {
  const result = computeBudgetSummary(
    [{
      dayIndex: 1,
      nodes: [
        { name: '黄鹤楼', nodeType: 'SCENIC', ticketPrice: 50, estimatedCost: 50, nextRoute: { estimatedCost: 10 } },
        { name: '武汉某酒店', nodeType: 'HOTEL', ticketPrice: null, estimatedCost: 300 },
      ],
    }],
    { totalBudget: 2000, people: 3, hotelNights: 3 }
  )
  assert.equal(result.breakdown.scenic, 150)
  assert.equal(result.breakdown.hotel, 1800)
  assert.equal(result.breakdown.transport, 10)
  assert.equal(result.estimatedTotalCost, 1960)
  assert.equal(result.hotelNights, 3)
})

test('normalizeAmapHotelPoi filters >1000m results, parses LngLat/rating/cost and builds links', () => {
  const outOfRange = normalizeAmapHotelPoi({
    id: 'h_far',
    name: '远距离酒店',
    location: '114.32,30.56',
    distance: 1250,
  }, 1000)
  assert.equal(outOfRange, null)

  const valid = normalizeAmapHotelPoi({
    id: 'h_near',
    name: '黄鹤楼旁客栈',
    address: '解放路100号',
    location: { getLng: () => 114.303, getLat: () => 30.545 },
    distance: 320,
    type: '住宿服务;宾馆酒店;经济型连锁酒店',
    tel: [],
    biz_ext: { rating: '4.7', cost: '268' },
  }, 1000)
  assert.ok(valid)
  assert.equal(valid.distanceText, '320m')
  assert.equal(valid.rating, 4.7)
  assert.equal(valid.cost, 268)
  assert.equal(valid.tel, '')
  assert.equal(valid.typeLabel, '宾馆酒店')
  assert.match(valid.navUri, /position=114\.303,30\.545/)
  assert.match(valid.ctripUrl, /ctrip\.com/)
  assert.match(valid.meituanUrl, /meituan\.com/)
})

test('ticketLabel and computeBudgetSummary support ORIGIN, TRANSIT and CUSTOM nodes without unknown-cost pollution', () => {
  assert.equal(ticketLabel({ nodeType: 'ORIGIN' }), '出发点')
  assert.equal(ticketLabel({ nodeType: 'TRANSIT' }), '交通站')
  assert.equal(ticketLabel({ nodeType: 'CUSTOM', estimatedCost: null }), '无门票项')
  assert.equal(ticketLabel({ nodeType: 'CUSTOM', estimatedCost: 35 }), '约 ¥35')

  const budget = computeBudgetSummary(
    [{
      dayIndex: 1,
      nodes: [
        { name: '我的出发点', nodeType: 'ORIGIN', estimatedCost: null, ticketPrice: null, nextRoute: { estimatedCost: 4 } },
        { name: '武昌站', nodeType: 'TRANSIT', estimatedCost: 5, ticketPrice: null, nextRoute: { estimatedCost: 6 } },
        { name: '轮渡打卡', nodeType: 'CUSTOM', estimatedCost: 20, ticketPrice: null, nextRoute: null },
      ],
    }],
    { totalBudget: 1000, people: 2 }
  )
  assert.deepEqual(budget.unknownCostPlaces, [])
  assert.equal(budget.breakdown.transport, 20)
  assert.equal(budget.breakdown.scenic, 40)
  assert.equal(budget.estimatedTotalCost, 60)
})

test('unprojectVectorPoint round-trips coordinates and rejects out-of-bounds picks', () => {
  const trip = {
    days: [{
      dayIndex: 1,
      nodes: [
        { name: '黄鹤楼', location: { lng: 114.302556, lat: 30.544639 } },
        { name: '湖北省博物馆', location: { lng: 114.36531, lat: 30.56122 } },
      ],
    }],
  }
  const picked = unprojectVectorPoint(450, 280, trip, { focusDayIndex: 1 })
  assert.ok(picked)
  assert.ok(Math.abs(picked.lng - 114.333933) < 0.001)
  assert.ok(Math.abs(picked.lat - 30.55293) < 0.001)
  assert.equal(unprojectVectorPoint(90000, -90000, trip, { focusDayIndex: 1 }), null)
})

test('WUHAN_TRANSIT_HUBS are valid Wuhan positions and nearest/local search finds expected stations', () => {
  assert.ok(WUHAN_TRANSIT_HUBS.length >= 15)
  for (const hub of WUHAN_TRANSIT_HUBS) {
    assert.equal(isValidWuhanPosition(hub), true, `invalid hub coords: ${hub.name}`)
  }
  const nearest = findNearestBuiltinTransit(114.302556, 30.544639, { maxRadius: 3000, limit: 3 })
  assert.ok(nearest.length >= 1)
  assert.equal(nearest[0].name, '司门口黄鹤楼地铁站')
  assert.ok(nearest[0].distance < 500)

  const hits = searchLocalPlaces('武汉站')
  assert.ok(hits.some((item) => item.name.includes('武汉站')))
})

test('normalizeAmapNearbyPoi distinguishes transit, food and hotel links cleanly', () => {
  const transit = normalizeAmapNearbyPoi({
    id: 't1',
    name: '司门口黄鹤楼站',
    address: '地铁5号线',
    location: '114.303923,30.541926',
    distance: 280,
    type: '交通设施服务;地铁站;地铁站',
  }, { maxRadius: 1000, category: 'transit' })
  assert.ok(transit)
  assert.equal(transit.nodeType, 'TRANSIT')
  assert.equal(transit.ctripUrl, undefined)
  assert.equal(transit.meituanUrl, undefined)
  assert.match(transit.navUri, /uri\.amap\.com\/marker/)

  const food = normalizeAmapNearbyPoi({
    id: 'f1',
    name: '蔡林记热干面',
    address: '户部巷',
    location: '114.299,30.547',
    distance: 420,
    type: '餐饮服务;中餐厅;特色面馆',
    biz_ext: { rating: '4.6', cost: '22' },
  }, { maxRadius: 1000, category: 'food' })
  assert.ok(food)
  assert.equal(food.nodeType, 'FOOD')
  assert.equal(food.ctripUrl, undefined)
  assert.match(food.meituanUrl, /meituan\.com/)
})

test('buildWuhanMapSvg renders ORIGIN/TRANSIT/CUSTOM prefixes and diamond pendingPick without extra circles', () => {
  const trip = {
    days: [{
      dayIndex: 1,
      nodes: [
        { name: '酒店出发点', nodeType: 'ORIGIN', location: { lng: 114.295, lat: 30.548 } },
        { name: '武昌站', nodeType: 'TRANSIT', location: { lng: 114.317726, lat: 30.528422 } },
        { name: '江滩打卡', nodeType: 'CUSTOM', location: { lng: 114.306, lat: 30.585 } },
      ],
    }],
  }
  const svg = buildWuhanMapSvg(trip, {
    focusDayIndex: 1,
    pendingPick: { lng: 114.33, lat: 30.56, name: '新落点' },
  })
  assert.match(svg, /D1-1 起·酒店出发点/)
  assert.match(svg, /D1-2 站·武昌站/)
  assert.match(svg, /D1-3 点·江滩打卡/)
  assert.match(svg, /svg-pending-pick/)
  assert.equal((svg.match(/<circle /g) || []).length, 3)
})

test('resolveTripStartDate keeps backend resolved date when client payload omits startDate', () => {
  assert.equal(
    resolveTripStartDate({ startDate: '2026-12-10', optimizationMetrics: { _startDate: '2026-12-11' } }, ''),
    '2026-12-10'
  )
  assert.equal(
    resolveTripStartDate({ optimizationMetrics: { _startDate: '2026-12-11' } }, ''),
    '2026-12-11'
  )
  assert.equal(
    resolveTripStartDate({ days: [{ dayIndex: 1, date: '2026-12-12' }] }, ''),
    '2026-12-12'
  )
  assert.equal(resolveTripStartDate({}, '2026-12-15'), '2026-12-15')
})

test('preservePlanningMetrics strips stale route metrics while keeping _planningContext and _startDate', () => {
  const cleaned = preservePlanningMetrics({
    naiveDistanceKm: 42.5,
    distanceReductionPct: 50,
    _startDate: '2026-12-10',
    _planningContext: {
      version: 1,
      startDate: '2026-12-10',
      origin: { name: '武昌站', lng: 114.317726, lat: 30.528422, departureTime: '08:00' },
      transportMode: 'transit',
      people: 2,
    },
  })
  assert.equal(cleaned.naiveDistanceKm, undefined)
  assert.equal(cleaned._startDate, '2026-12-10')
  assert.equal(cleaned._planningContext.origin.name, '武昌站')
  assert.equal(cleaned._planningContext.people, 2)
})

test('syncPlanningContextOriginRoute retains unchanged originRoute and clears invalidated legs on context changes', () => {
  const firstNode = {
    poiId: 'WH_001',
    name: '黄鹤楼公园',
    location: { lng: 114.302556, lat: 30.544639 },
    startTime: '09:00',
  }
  const baseTrip = () => ({
    startDate: '2026-12-10',
    transportMode: 'transit',
    budgetSummary: { people: 2 },
    parsedIntent: { origin: { name: '武昌站', lng: 114.317726, lat: 30.528422, departureTime: '08:00' } },
    optimizationMetrics: {
      _startDate: '2026-12-10',
      _planningContext: {
        version: 1,
        startDate: '2026-12-10',
        origin: { name: '武昌站', lng: 114.317726, lat: 30.528422, departureTime: '08:00' },
        transportMode: 'transit',
        people: 2,
        firstStop: buildFirstStopSignature(firstNode),
        originRoute: { mode: 'transit', source: 'estimate', durationMin: 12, estimatedCost: 4 },
      },
    },
    days: [{
      dayIndex: 1,
      date: '2026-12-10',
      originRoute: { mode: 'transit', source: 'estimate', durationMin: 12, estimatedCost: 4 },
      nodes: [firstNode],
    }],
  })

  const unchanged = baseTrip()
  assert.deepEqual(syncPlanningContextOriginRoute(unchanged), { valid: true, invalidated: false })
  assert.ok(unchanged.days[0].originRoute)

  const changedPeople = baseTrip()
  changedPeople.budgetSummary.people = 3
  assert.deepEqual(syncPlanningContextOriginRoute(changedPeople), { valid: false, invalidated: true })
  assert.equal(changedPeople.days[0].originRoute, null)
  assert.equal(changedPeople.optimizationMetrics._planningContext.origin.name, '武昌站')

  const changedMode = baseTrip()
  changedMode.transportMode = 'driving'
  assert.equal(syncPlanningContextOriginRoute(changedMode).invalidated, true)
  assert.equal(changedMode.days[0].originRoute, null)

  const changedFirstTime = baseTrip()
  changedFirstTime.days[0].nodes[0].startTime = '10:00'
  assert.equal(syncPlanningContextOriginRoute(changedFirstTime).invalidated, true)
  assert.equal(changedFirstTime.days[0].originRoute, null)
})

test('computeBudgetSummary includes day.originRoute cost and estimateOriginLeg matches backend pricing model', () => {
  const origin = { name: '武昌站', lng: 114.317726, lat: 30.528422, departureTime: '08:00' }
  const hhl = { name: '黄鹤楼公园', location: { lng: 114.302556, lat: 30.544639 } }

  const walkLeg = estimateOriginLeg(origin, hhl, 'walking', 3)
  assert.equal(walkLeg.estimatedCost, 0)
  assert.equal(walkLeg.costStatus, 'free')

  const transitLeg = estimateOriginLeg(origin, hhl, 'transit', 3)
  assert.equal(transitLeg.estimatedCost, 6)
  assert.equal(transitLeg.costStatus, 'estimate')

  const taxiLeg = estimateOriginLeg(origin, { name: '天河机场', location: { lng: 114.2081, lat: 30.7838 } }, 'driving', 5)
  assert.equal(Math.ceil(5 / 4), 2)
  assert.ok(taxiLeg.estimatedCost > 20)

  const withOrigin = computeBudgetSummary(
    [{ dayIndex: 1, originRoute: transitLeg, nodes: [{ name: '黄鹤楼公园', nodeType: 'SCENIC', ticketPrice: 70, estimatedCost: 70 }] }],
    { totalBudget: 2000, people: 3, hasOrigin: true }
  )
  assert.equal(withOrigin.breakdown.transport, 6)
  assert.equal(withOrigin.estimatedTotalCost, 216)

  const staleOrigin = computeBudgetSummary(
    [{ dayIndex: 1, originRoute: null, nodes: [{ name: '黄鹤楼公园', nodeType: 'SCENIC', ticketPrice: 70, estimatedCost: 70 }] }],
    { totalBudget: 2000, people: 3, hasOrigin: true }
  )
  assert.equal(staleOrigin.missingTransportLegs, 1)
  assert.equal(staleOrigin.isCostComplete, false)
})

test('buildWuhanMapSvg renders svg-origin-node and origin-route-leg without adding extra circles', () => {
  const trip = {
    parsedIntent: {
      origin: { name: '武昌站', lng: 114.317726, lat: 30.528422, departureTime: '08:00' },
    },
    days: [{
      dayIndex: 1,
      originRoute: { mode: 'transit', source: 'estimate', durationMin: 15 },
      nodes: [
        { name: '黄鹤楼公园', location: { lng: 114.302556, lat: 30.544639 } },
        { name: '湖北省博物馆', location: { lng: 114.36531, lat: 30.56122 } },
      ],
    }],
  }
  const svg = buildWuhanMapSvg(trip, { focusDayIndex: 1 })
  assert.match(svg, /svg-origin-node/)
  assert.match(svg, /起点·武昌站/)
  assert.match(svg, /origin-route-leg/)
  assert.equal((svg.match(/<circle /g) || []).length, 2)
})

test('buildWuhanMapSvg styles DESTINATION node with terminal prefix and sky-blue marker without extra circles', () => {
  const trip = {
    days: [{
      dayIndex: 1,
      nodes: [
        { name: '黄鹤楼公园', nodeType: 'SCENIC', location: { lng: 114.302556, lat: 30.544639 } },
        { name: '汉口站', nodeType: 'DESTINATION', location: { lng: 114.254784, lat: 30.619555 } },
      ],
    }],
  }
  const svg = buildWuhanMapSvg(trip, { focusDayIndex: 1 })
  assert.match(svg, /终·汉口站/)
  assert.match(svg, /fill="#0EA5E9"/)
  assert.equal((svg.match(/<circle /g) || []).length, 2)
})

test('weather helpers format Amap weekday numbers, icons, rain flag and day ISO offsets', () => {
  assert.equal(formatWeekLabel('1'), '周一')
  assert.equal(formatWeekLabel('7'), '周日')
  assert.equal(formatWeekLabel('周四'), '周四')
  assert.equal(resolveDayIso('2026-12-10', 3), '2026-12-12')
  assert.equal(weatherIcon({ dayWeather: '小雨', nightWeather: '多云' }), '☂')
  assert.equal(weatherIcon({ dayWeather: '晴', nightWeather: '晴' }), '☀')
  assert.equal(isRainyCast({ dayWeather: '阴', nightWeather: '中雨' }), true)
  assert.equal(isRainyCast({ dayWeather: '多云', nightWeather: '晴' }), false)
})
