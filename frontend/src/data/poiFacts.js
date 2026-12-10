export function ticketLabel(node, facts = node?.poiFacts) {
  const nodeType = String(node?.nodeType || '').toUpperCase()
  if (nodeType === 'ORIGIN') return '出发点'
  if (nodeType === 'TRANSIT') return '交通站'
  if (nodeType === 'DESTINATION') return '返程终点'
  if (nodeType === 'CUSTOM') return node?.estimatedCost > 0 ? `约 ¥${node.estimatedCost}` : '无门票项'
  const ticket = facts?.ticket
  if (ticket?.status === 'not_applicable' || ['FOOD', 'BREAKFAST', 'HOTEL'].includes(nodeType)) return '无门票项'
  if (node?.ticketCostStatus === 'unknown') return '待核实'
  if (node?.ticketCostStatus === 'recorded' && node?.ticketPrice > 0) return `旧档 ¥${node.ticketPrice}`
  if (ticket?.status === 'free') return '免费'
  if (ticket?.status === 'verified') return `¥${ticket.amount}`
  if (ticket?.status === 'reference') return `约 ¥${ticket.amount}`
  if (ticket?.status === 'unknown' || !node?.ticketPrice) return '待核实'
  return `约 ¥${node.ticketPrice}`
}

export function reservationLabel(reservation) {
  if (reservation?.status === 'required') return '需预约'
  if (reservation?.status === 'not_required') return '通常无需预约'
  return '预约待核实'
}

export function evidenceLink(value) {
  if (typeof value !== 'string') return ''
  try {
    const url = new URL(value)
    return url.protocol === 'https:' ? url.href : ''
  } catch { return '' }
}

export function entranceNavUri(access) {
  if (!access || !Number.isFinite(access.lng) || !Number.isFinite(access.lat)) return ''
  const query = new URLSearchParams({ position: `${access.lng},${access.lat}`, name: access.label || '景区入口', src: 'geotrip' })
  return `https://uri.amap.com/marker?${query}`
}

export function applyCatalogToPreset(trip, findEntry) {
  const days = (trip.days || []).map((day) => {
    const shifted = new Set()
    const nodes = (day.nodes || []).map((node, index) => {
      const entry = findEntry(node)
      if (!entry?.poiFacts) return node
      const access = entry.poiFacts.access
      if (access && (node.location?.lng !== access.lng || node.location?.lat !== access.lat)) shifted.add(index)
      return {
        ...node, poiId: entry.amap_poi_id, poiFacts: entry.poiFacts,
        ...(access ? { location: { lng: access.lng, lat: access.lat }, navUri: entranceNavUri(access) } : {}),
      }
    }).map((node, index) => shifted.has(index) || shifted.has(index + 1) ? { ...node, nextRoute: null } : node)
    return { ...day, nodes }
  })
  return { ...trip, days }
}
