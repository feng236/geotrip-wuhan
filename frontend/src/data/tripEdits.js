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
    const duration = Math.max(1, Number(node.visitDurationMin) || 90)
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
  const prev = previous || {}
  const people = Math.max(1, Number(prev.people ?? 1) || 1)
  const safeDays = Array.isArray(days) ? days : []

  safeDays.forEach((d) => {
    const nodes = d?.nodes || []
    nodes.forEach((n, i) => {
      if (n?.estimatedCost == null || (n?.ticketPrice == null && n?.poiFacts?.ticket?.status !== 'not_applicable')) {
        unknownCostPlaces.add(n.name)
      }
      if (i < nodes.length - 1 && n?.nextRoute?.estimatedCost == null) missingTransportLegs++
      const cost = Math.max(Number(n?.ticketPrice || 0) || 0, Number(n?.estimatedCost || 0) || 0)
      if (n?.nodeType === 'HOTEL') {
        const key = n.poiId || n.name
        if (!hotels.has(key) && !prev.hotelCostOutsideBudget) {
          hotels.add(key)
          breakdown.hotel += cost * Math.ceil(people / 2) * Math.max(safeDays.length - 1, 0)
        }
      } else if (['FOOD', 'BREAKFAST'].includes(n?.nodeType)) {
        breakdown.food += cost * people
      } else {
        breakdown.scenic += cost * people
      }
      breakdown.transport += Number(n?.nextRoute?.estimatedCost || 0) || 0
    })
  })

  const round2 = (v) => Math.round(v * 100) / 100
  breakdown.scenic = round2(breakdown.scenic)
  breakdown.food = round2(breakdown.food)
  breakdown.hotel = round2(breakdown.hotel)
  breakdown.transport = round2(breakdown.transport)

  const rawLimit = Number(prev.totalBudget ?? 2000)
  const limit = Number.isFinite(rawLimit) ? rawLimit : 2000
  const total = round2(breakdown.scenic + breakdown.food + breakdown.hotel + breakdown.transport)
  return {
    ...prev,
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
