import test from 'node:test'
import assert from 'node:assert/strict'
import { buildWuhanMapSvg, PRESET_TRIPS } from '../src/data/wuhanScenicCards.js'
import { chooseAutoExpandedCards, rebuildEditedDay } from '../src/data/tripEdits.js'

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
