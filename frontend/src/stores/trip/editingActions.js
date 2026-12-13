import { buildWuhanMapSvg, isValidWuhanPosition, nodePosition } from '../../data/wuhanScenicCards'
import {
  ISO_DATE_RE,
  computeBudgetSummary,
  dayTransportMode,
  formatDayDate,
  getTripOrigin,
  preservePlanningMetrics,
  rebuildEditedDay,
  rescheduleEditedDay,
  sanitizeBookingLinks,
  sanitizeHttpUrl,
  syncPlanningContextOriginRoute,
  updateSummaryTextForDay,
} from '../../data/tripEdits'
import { buildAmapMarkerUri, getNodeTypeMeta, NON_TICKET_NODE_TYPES } from '../../data/wuhanPlaces'

export const editingActions = {
  updateTripTitle(title) {
    const clean = (String(title || '').trim() || '智迹·武汉定制行程').slice(0, 128)
    if (clean === this.currentTrip.title) return
    this.currentTrip.title = clean
    this.isDirty = true
  },
  setStartDate(dateStr) {
    const raw = String(dateStr || '').trim()
    const normalized = ISO_DATE_RE.test(raw) ? raw : ''
    if ((this.currentTrip.startDate || '') === normalized) return
    this.currentTrip.startDate = normalized
    ;(this.currentTrip.days || []).forEach((day) => {
      day.date = normalized ? (formatDayDate(normalized, day.dayIndex)?.iso || null) : null
    })
    syncPlanningContextOriginRoute(this.currentTrip)
    this.recomputeBudget()
    this.isDirty = true
  },
  setTransportMode(mode, dayIndex = this.activeDayIndex) {
    if (!['transit', 'driving', 'walking'].includes(mode)) return
    if (dayTransportMode(this.currentTrip, dayIndex) === mode) return
    const day = this.currentTrip.days.find((item) => item.dayIndex === dayIndex)
    day.transportMode = mode
    const ctx = this.currentTrip.optimizationMetrics?._planningContext
    if (ctx) ctx.dayConstraints = this.currentTrip.days.map((item) => ({
      dayIndex: item.dayIndex, transportMode: dayTransportMode(this.currentTrip, item.dayIndex),
      availableFrom: item.availableFrom || null, availableUntil: item.availableUntil || null,
    }))
    syncPlanningContextOriginRoute(this.currentTrip)
    this.recomputeBudget()
    this.isDirty = true
  },
  clearTripOrigin() {
    const day1 = (this.currentTrip.days || []).find((d) => d.dayIndex === 1)
    if (day1) day1.originRoute = null
    if (this.currentTrip.parsedIntent && typeof this.currentTrip.parsedIntent === 'object') {
      this.currentTrip.parsedIntent = { ...this.currentTrip.parsedIntent, origin: null }
    }
    const ctx = this.currentTrip.optimizationMetrics?._planningContext
    if (ctx && typeof ctx === 'object') {
      ctx.origin = null
      ctx.originRoute = null
    }
    this.recomputeBudget()
    this.isDirty = true
  },
  updateBudgetSettings({ totalBudget, people, hotelNights } = {}) {
    const prev = this.currentTrip.budgetSummary || {}
    const nextPrev = { ...prev }
    if (totalBudget !== undefined && totalBudget !== null && totalBudget !== '') {
      const num = Number(totalBudget)
      if (Number.isFinite(num) && num >= 0) {
        nextPrev.totalBudget = Math.min(99999999.99, Math.round(num * 100) / 100)
      }
    }
    if (people !== undefined && people !== null && people !== '') {
      const num = Number(people)
      if (Number.isFinite(num) && num >= 1) {
        nextPrev.people = Math.min(30, Math.max(1, Math.round(num)))
      }
    }
    if (hotelNights !== undefined) {
      if (hotelNights === '' || hotelNights === null) {
        delete nextPrev.hotelNights
      } else {
        const num = Number(hotelNights)
        if (Number.isFinite(num) && num >= 0) {
          nextPrev.hotelNights = Math.min(30, Math.max(0, Math.round(num)))
        }
      }
    }
    this.currentTrip.budgetSummary = nextPrev
    syncPlanningContextOriginRoute(this.currentTrip)
    this.recomputeBudget()
    this.isDirty = true
  },
  updateNode(dayIndex, index, patch = {}) {
    const day = (this.currentTrip.days || []).find((d) => d.dayIndex === dayIndex)
    if (!day || !day.nodes?.[index]) return
    const prevNode = day.nodes[index]
    const updated = { ...prevNode }
    let timelineChanged = false
    let nameChanged = false

    if (patch.name !== undefined) {
      const cleanName = String(patch.name || '').trim()
      if (cleanName && cleanName !== updated.name) {
        updated.name = cleanName.slice(0, 120)
        nameChanged = true
      }
    }
    if (patch.visitDurationMin !== undefined) {
      const dur = Number(patch.visitDurationMin)
      if (Number.isFinite(dur) && dur >= 5 && dur <= 720 && Math.round(dur) !== updated.visitDurationMin) {
        updated.visitDurationMin = Math.round(dur)
        timelineChanged = true
      }
    }
    if (patch.startTime !== undefined) {
      const cleanTime = String(patch.startTime || '').trim()
      if (/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(cleanTime) && cleanTime !== updated.startTime) {
        updated.startTime = cleanTime
        if (index === 0) updated.requestedStartTime = null
        else updated.requestedStartTime = cleanTime
        timelineChanged = true
      }
    }
    if (patch.ticketPrice !== undefined) {
      if (patch.ticketPrice === '' || patch.ticketPrice === null) {
        updated.ticketPrice = null
        updated.estimatedCost = null
        if (!NON_TICKET_NODE_TYPES.includes(updated.nodeType)) {
          updated.ticketCostStatus = 'unknown'
          updated.poiFacts = {
            ...(updated.poiFacts || {}),
            ticket: { ...(updated.poiFacts?.ticket || {}), status: 'unknown', amount: null },
          }
        }
      } else {
        const num = Number(patch.ticketPrice)
        if (Number.isFinite(num) && num >= 0) {
          const price = Math.round(num * 100) / 100
          updated.ticketPrice = price
          updated.estimatedCost = price
          delete updated.ticketCostStatus
          if (!NON_TICKET_NODE_TYPES.includes(updated.nodeType)) {
            updated.poiFacts = {
              ...(updated.poiFacts || {}),
              ticket: {
                ...(updated.poiFacts?.ticket || {}),
                status: price === 0 ? 'free' : 'verified',
                amount: price,
              },
            }
          }
        }
      }
    }
    if (patch.estimatedCost !== undefined) {
      if (patch.estimatedCost === '' || patch.estimatedCost === null) {
        updated.estimatedCost = null
      } else {
        const num = Number(patch.estimatedCost)
        if (Number.isFinite(num) && num >= 0) {
          updated.estimatedCost = Math.round(num * 100) / 100
        }
      }
    }
    if (patch.guideText !== undefined) {
      updated.guideText = String(patch.guideText || '').trim().slice(0, 500)
    }
    if (patch.specialtyDishes !== undefined) {
      updated.specialtyDishes = String(patch.specialtyDishes || '').trim().slice(0, 200)
    }
    if (patch.miniProgramName !== undefined) {
      updated.miniProgramName = String(patch.miniProgramName || '').trim().slice(0, 80)
    }
    if (patch.officialUrl !== undefined) {
      const cleanUrl = sanitizeHttpUrl(patch.officialUrl)
      updated.officialUrl = cleanUrl
      const otherLinks = (updated.bookingLinks || []).filter((lnk) => lnk?.platform !== '官网')
      updated.bookingLinks = cleanUrl ? [{ platform: '官网', url: cleanUrl }, ...otherLinks] : otherLinks
    }

    const nextNodes = day.nodes.map((node, i) => (i === index ? updated : node))
    if (timelineChanged) {
      const anchorStart = index === 0 ? (updated.startTime || '09:00') : (nextNodes[0]?.startTime || '09:00')
      Object.assign(day, rescheduleEditedDay(day, nextNodes, anchorStart))
    } else {
      day.nodes = nextNodes
    }
    if (timelineChanged || nameChanged) {
      this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
    }
    syncPlanningContextOriginRoute(this.currentTrip)
    this.isDirty = true
    this.recomputeBudget()
  },
  addPlaceToDay(dayIndex, place, { position = 'end' } = {}) {
    const targetDay = (this.currentTrip.days || []).find((d) => d.dayIndex === dayIndex)
    if (!targetDay) return { added: false, duplicate: false, reason: 'invalid_day' }
    if (!targetDay || !place || !isValidWuhanPosition(place)) {
      return { added: false, duplicate: false, reason: 'out_of_bounds' }
    }
    const pos = nodePosition(place)
    if (!pos) return { added: false, duplicate: false, reason: 'out_of_bounds' }

    const nodeType = String(place.nodeType || 'CUSTOM').toUpperCase()
    if (nodeType === 'HOTEL') return this.addHotelToDay(dayIndex, place)
    const cleanName = String(place.name || '').trim().slice(0, 120) || getNodeTypeMeta({ nodeType }).label
    const cleanPoiId = String(place.poiId || '')

    const existingNodes = targetDay.nodes || []
    const exists = (nodeType === 'TRANSIT' ? targetDay.transitReferences || [] : existingNodes).some((n) => {
      if (String(n.nodeType || 'SCENIC').toUpperCase() !== nodeType) return false
      if (cleanPoiId && n.poiId && n.poiId === cleanPoiId) return true
      const nPos = nodePosition(n)
      return (
        n.name === cleanName &&
        nPos &&
        Math.abs(nPos[0] - pos[0]) < 0.0002 &&
        Math.abs(nPos[1] - pos[1]) < 0.0002
      )
    })
    if (exists) {
      return { added: false, duplicate: true, dayIndex: targetDay.dayIndex }
    }

    const defaultDurationMap = {
      ORIGIN: 10,
      TRANSIT: 15,
      HOTEL: 30,
      CUSTOM: 45,
      FOOD: 60,
      BREAKFAST: 45,
      SCENIC: 90,
    }
    const rawDur = Number(place.visitDurationMin)
    const visitDurationMin =
      Number.isFinite(rawDur) && rawDur >= 5 && rawDur <= 720
        ? Math.round(rawDur)
        : defaultDurationMap[nodeType] || 45

    const isNonTicket = NON_TICKET_NODE_TYPES.includes(nodeType)
    const rawCost = place.cost ?? place.estimatedCost ?? place.ticketPrice
    const numCost = rawCost !== '' && rawCost != null && Number.isFinite(Number(rawCost)) && Number(rawCost) >= 0
      ? Math.round(Number(rawCost) * 100) / 100
      : null

    const guideParts = [
      place.guideText ? String(place.guideText).trim() : '',
      !place.guideText && place.lines ? `线路：${place.lines}` : '',
      !place.guideText && place.distanceText ? `距离参考点约 ${place.distanceText}` : '',
      !place.guideText && place.rating ? `评分 ★ ${place.rating}` : '',
      !place.guideText && numCost != null && numCost > 0 ? `参考约 ¥${numCost}` : '',
      !place.guideText && place.address ? `地址：${place.address}` : '',
    ].filter(Boolean)

    const defaultLinks = []
    if (place.ctripUrl) defaultLinks.push({ platform: '携程', url: place.ctripUrl })
    if (place.meituanUrl) defaultLinks.push({ platform: '美团', url: place.meituanUrl })
    if (Array.isArray(place.bookingLinks)) defaultLinks.push(...place.bookingLinks)

    const createdNode = {
      sortOrder: existingNodes.length + 1,
      nodeType,
      mealSlot: place.mealSlot || 'NONE',
      poiId: cleanPoiId,
      name: cleanName,
      zoneCode: String(place.zoneCode || existingNodes[0]?.zoneCode || ''),
      address: String(place.address || ''),
      location: { lng: pos[0], lat: pos[1] },
      startTime: position === 'start' ? (existingNodes[0]?.startTime || '08:30') : '09:00',
      requestedStartTime: null,
      visitDurationMin,
      ticketPrice: isNonTicket ? null : numCost,
      estimatedCost: numCost,
      poiFacts: place.poiFacts || (isNonTicket ? { ticket: { status: 'not_applicable' } } : undefined),
      guideText: guideParts.join(' · ').slice(0, 500),
      navUri: String(place.navUri || buildAmapMarkerUri(pos[0], pos[1], cleanName)),
      bookingLinks: sanitizeBookingLinks(defaultLinks),
      nextRoute: null,
    }

    if (nodeType === 'TRANSIT') {
      targetDay.transitReferences = [...(targetDay.transitReferences || []), createdNode]
      this.isDirty = true
      return { added: true, reference: true, dayIndex: targetDay.dayIndex, node: createdNode }
    }

    const nextNodes = [...existingNodes]
    let insertedIdx = nextNodes.length
    if (position === 'start') {
      insertedIdx = 0
      nextNodes.unshift(createdNode)
    } else if (typeof position === 'number' && Number.isFinite(position)) {
      insertedIdx = Math.max(0, Math.min(nextNodes.length, Math.round(position)))
      nextNodes.splice(insertedIdx, 0, createdNode)
    } else {
      nextNodes.push(createdNode)
    }

    this.applyDayEdit(targetDay, nextNodes)
    this.selectNode(targetDay.dayIndex, insertedIdx + 1)
    return { added: true, duplicate: false, node: createdNode, index: insertedIdx, dayIndex: targetDay.dayIndex }
  },
  recomputeBudget() {
    this.currentTrip.budgetSummary = computeBudgetSummary(
      this.currentTrip.days,
      {
        ...(this.currentTrip.budgetSummary || {}),
        hasOrigin: Boolean(getTripOrigin(this.currentTrip)),
      }
    )
    this.currentTrip.vectorMapSvg = buildWuhanMapSvg(this.currentTrip, {
      mode: 'vector',
      selectedKey: this.selectedKey,
    })
  },
  applyDayEdit(day, nodes) {
    const anchorStart = day.nodes?.[0]?.startTime || '09:00'
    const ordered = [...nodes.filter((node) => node.nodeType !== 'DESTINATION'),
                     ...nodes.filter((node) => node.nodeType === 'DESTINATION')]
    const rebuilt = rebuildEditedDay(day.nodes || [], ordered)
    Object.assign(day, rescheduleEditedDay(day, rebuilt, anchorStart))
    this.currentTrip.optimizationMetrics = preservePlanningMetrics(this.currentTrip.optimizationMetrics)
    this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
    syncPlanningContextOriginRoute(this.currentTrip)
    this.isDirty = true
    this.recomputeBudget()
  },
  moveNode(dayIndex, index, delta) {
    const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
    if (!day) return
    const target = index + delta
    if (target < 0 || target >= day.nodes.length) return
    const arr = [...day.nodes]
    const [item] = arr.splice(index, 1)
    arr.splice(target, 0, item)
    this.applyDayEdit(day, arr)
    this.selectedKey = `${dayIndex}-${target + 1}`
  },
  swapNodes(dayIndex, fromIndex, toIndex) {
    const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
    if (!day) return
    if (
      fromIndex < 0 ||
      toIndex < 0 ||
      fromIndex >= day.nodes.length ||
      toIndex >= day.nodes.length ||
      fromIndex === toIndex
    ) {
      return
    }
    const arr = [...day.nodes]
    const temp = arr[fromIndex]
    arr[fromIndex] = arr[toIndex]
    arr[toIndex] = temp
    this.applyDayEdit(day, arr)
    this.selectedKey = `${dayIndex}-${toIndex + 1}`
  },
  removeNode(dayIndex, index) {
    const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
    if (!day || index < 0 || index >= day.nodes.length) return
    this.selectedKey = ''
    this.applyDayEdit(day, day.nodes.filter((_, i) => i !== index))
  },
}
