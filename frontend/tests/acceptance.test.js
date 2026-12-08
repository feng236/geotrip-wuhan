import test from 'node:test'
import assert from 'node:assert/strict'
import { buildWuhanMapSvg, isValidWuhanPosition, PRESET_TRIPS } from '../src/data/wuhanScenicCards.js'
import {
  chooseAutoExpandedCards,
  computeBudgetSummary,
  rebuildEditedDay,
  recalculateDayTimeline,
  rescheduleEditedDay,
  sanitizeBookingLinks,
  swapExpansionMap,
  updateSummaryTextForDay,
} from '../src/data/tripEdits.js'

const localNodes = [
  { name: '昙华林', location: { lng: 114.3016, lat: 30.5548 }, nextRoute: { source: 'amap', polyline: '114.3016,30.5548;114.301,30.550;114.3026,30.5446' } },
  { name: '黄鹤楼', location: { lng: 114.3026, lat: 30.5446 }, nextRoute: { source: 'amap', polyline: '114.3026,30.5446;114.2935,30.5506' } },
  { name: '中华路码头', location: { lng: 114.2935, lat: 30.5506 } },
]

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
import { initialVectorView, panVectorView, vectorViewBox, zoomVectorView } from '../src/data/vectorViewport.js'
import { applyCatalogToPreset, ticketLabel } from '../src/data/poiFacts.js'
import { mapLoadMessage, modelFallbackMessage } from '../src/data/serviceFailure.js'

test('service recovery labels distinguish known causes and do not echo SDK diagnostics', () => {
  assert.match(mapLoadMessage({}, false), /已离线/)
  assert.match(mapLoadMessage({ status: 403, message: 'do not expose diagnostic' }), /鉴权失败/)
  assert.match(mapLoadMessage({ status: 429 }), /限流/)
  assert.match(mapLoadMessage({ message: 'timeout' }), /超时/)
  assert.doesNotMatch(mapLoadMessage({ message: 'do not expose diagnostic' }), /diagnostic/)
  assert.match(modelFallbackMessage('LLM_RATE_LIMIT'), /限流.*空间算法.*重试/)
})
