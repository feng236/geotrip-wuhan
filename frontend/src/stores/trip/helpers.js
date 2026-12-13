import { PRESET_TRIPS } from '../../data/presets'
import { buildWuhanMapSvg } from '../../map/vectorMap'
import { rebuildEditedDay } from '../../domain/tripEdits'

export function addMinutesToHhmm(hhmm, deltaMin = 0) {
  const match = String(hhmm || '').trim().match(/^([01]?\d|2[0-3]):([0-5]\d)$/)
  const base = match ? Number(match[1]) * 60 + Number(match[2]) : 8 * 60
  const total = Math.max(0, Math.min(1439, base + Math.max(0, Math.round(Number(deltaMin) || 0))))
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export function maxHhmm(a, b) {
  const toMin = (v) => {
    const m = String(v || '').trim().match(/^([01]?\d|2[0-3]):([0-5]\d)$/)
    return m ? Number(m[1]) * 60 + Number(m[2]) : -1
  }
  return toMin(b) > toMin(a) ? b : a
}

export const clone = (obj) => JSON.parse(JSON.stringify(obj))

export function splitLodgings(day) {
  const nodes = day.nodes || []
  const isHotel = (node) => String(node.nodeType || '').toUpperCase() === 'HOTEL'
  const isStation = (node) => String(node.nodeType || '').toUpperCase() === 'TRANSIT'
  const visits = nodes.filter((node) => !isHotel(node) && !isStation(node))
  return {
    ...day,
    nodes: visits.length === nodes.length ? nodes : rebuildEditedDay(nodes, visits),
    lodgings: [...(day.lodgings || []), ...nodes.filter(isHotel).map((node) => ({ ...node, nextRoute: null }))],
    transitReferences: [...(day.transitReferences || []), ...nodes.filter(isStation).map((node) => ({ ...node, nextRoute: null }))],
  }
}

export function makeInitialTrip() {
  const trip = clone(PRESET_TRIPS[0])
  trip.vectorMapSvg = buildWuhanMapSvg(trip, { mode: 'vector' })
  return trip
}
