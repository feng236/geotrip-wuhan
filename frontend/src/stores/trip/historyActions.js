import { DAY_PALETTE, buildWuhanMapSvg, nodePosition } from '../../map/vectorMap'
import { useAuthStore } from '../authStore'
import { dayTransportMode, resolveTripStartDate, sanitizeBookingLinks } from '../../domain/tripEdits'
import { tripApi } from '../../api/trips'
import { clone, splitLodgings, makeInitialTrip } from './helpers'

export const historyActions = {
  async loadHistory() {
    if (useAuthStore().isDemoMode) {
      this.remoteTrips = []
      return
    }
    const data = await tripApi.list()
    this.remoteTrips = Array.isArray(data) ? data : []
  },
  async switchPresetTrip(tripId) {
    if (tripId.startsWith('saved-')) {
      const detail = await tripApi.detail(tripId.slice(6))
      const rawMetrics = detail?.optimizationMetrics && typeof detail.optimizationMetrics === 'object'
        ? { ...detail.optimizationMetrics }
        : {}
      const savedStartDate = resolveTripStartDate({ ...detail, optimizationMetrics: rawMetrics })
      const savedHotelNights = rawMetrics._hotelNights
      const nodeExtras = rawMetrics._nodeExtras && typeof rawMetrics._nodeExtras === 'object'
        ? rawMetrics._nodeExtras
        : {}
      delete rawMetrics._hotelNights
      delete rawMetrics._nodeExtras

      const hydratedDays = (detail?.days || []).map((day) => splitLodgings({
        ...day,
        nodes: (day.nodes || []).map((node, idx) => {
          const extra = nodeExtras[`${day.dayIndex}-${node.sortOrder || idx + 1}`]
          if (!extra || typeof extra !== 'object') return node
          return {
            ...node,
            ...(extra.recommended && node.nodeType === 'HOTEL' ? { recommended: true } : {}),
            ...(extra.specialtyDishes ? { specialtyDishes: String(extra.specialtyDishes) } : {}),
            ...(extra.miniProgramName ? { miniProgramName: String(extra.miniProgramName) } : {}),
            ...(extra.officialUrl ? { officialUrl: String(extra.officialUrl) } : {}),
          }
        }),
      }))

      const hydratedTrip = {
        ...detail,
        id: tripId,
        startDate: savedStartDate,
        days: hydratedDays,
        optimizationMetrics: rawMetrics,
        budgetSummary: {
          ...(detail?.budgetSummary || {}),
          ...(savedHotelNights != null ? { hotelNights: savedHotelNights } : {}),
        },
        vectorMapSvg: detail.savedMapSvg || buildWuhanMapSvg({ ...detail, days: hydratedDays }, { mode: 'vector' }),
      }
      this.currentTrip = hydratedTrip
      this.activeDayIndex = hydratedDays[0]?.dayIndex || 1
      this.selectedKey = ''
      this.isDirty = false
      return
    }
    const found = this.savedTrips.find((t) => t.id === tripId)
    if (!found) return
    const next = clone(found)
    next.days = (next.days || []).map(splitLodgings)
    next.vectorMapSvg = next.vectorMapSvg || buildWuhanMapSvg(next, { mode: 'vector' })
    this.currentTrip = next
    this.activeDayIndex = next.days?.[0]?.dayIndex || 1
    this.selectedKey = ''
    this.isDirty = false
  },
  async deleteRemoteTrip(tripId) {
    await tripApi.remove(tripId)
    this.remoteTrips = this.remoteTrips.filter((trip) => trip.tripId !== tripId)
    if (this.currentTrip?.tripId === tripId || this.currentTrip?.id === `saved-${tripId}`) {
      this.currentTrip = makeInitialTrip()
      this.activeDayIndex = 1
      this.selectedKey = ''
      this.isDirty = false
    }
  },
  async saveCurrentTrip() {
    const days = this.currentTrip?.days || []
    if (days.length < 1 || days.length > 7) {
      throw new Error('行程天数必须在 1~7 天之间才能保存')
    }
    const flatNodes = []
    days.forEach((day, dIdx) => {
      const color = day.dayColor || DAY_PALETTE[dIdx % DAY_PALETTE.length]
      day.dayColor = color
      ;[...(day.nodes || []), ...(day.lodgings || []), ...(day.transitReferences || [])].forEach((n, i) => {
        const pos = nodePosition(n)
        if (!pos) {
          throw new Error(`Day ${day.dayIndex} 的景点「${n?.name || '未命名地点'}」缺少有效坐标，请先移除后再保存`)
        }
        const duration = Number(n.visitDurationMin)
        const ticket = Number(n.ticketPrice)
        const estCost = Number(n.estimatedCost)
        const entry = this.catalogEntry(n)
        const ticketStatus = (n.poiFacts || entry?.poiFacts)?.ticket?.status
        flatNodes.push({
          dayIndex: day.dayIndex,
          sortOrder: i + 1,
          nodeType: n.nodeType || 'SCENIC',
          mealSlot: n.mealSlot || 'NONE',
          poiId: String(n.poiId || entry?.amap_poi_id || ''),
          name: String(n.name || '未命名地点'),
          zoneCode: String(n.zoneCode || ''),
          address: String(n.address || ''),
          lng: pos[0],
          lat: pos[1],
          startTime: String(n.startTime ?? ''),
          requestedStartTime: n.requestedStartTime || null,
          visitDurationMin: ['ORIGIN', 'TRANSIT', 'DESTINATION', 'HOTEL'].includes(n.nodeType)
            ? 0 : Number.isFinite(duration) && duration > 0 ? Math.round(duration) : 90,
          ticketPrice: n.ticketPrice == null || ticketStatus === 'unknown' ? null : (Number.isFinite(ticket) && ticket >= 0 ? ticket : 0),
          estimatedCost: n.estimatedCost == null ? null : (Number.isFinite(estCost) && estCost >= 0 ? estCost : 0),
          ...(n.nodeType === 'HOTEL' && n.rooms != null ? { rooms: n.rooms } : {}),
          guideText: String(n.guideText || ''),
          navUri: String(n.navUri || ''),
          bookingLinks: sanitizeBookingLinks(n.bookingLinks),
          nextRoute: n.nextRoute && typeof n.nextRoute === 'object' ? n.nextRoute : {},
        })
      })
    })
    if (useAuthStore().isDemoMode) {
      const copy = clone(this.currentTrip)
      copy.id = copy.id && !copy.id.startsWith('preset-') ? copy.id : `local-${Date.now()}`
      const existIdx = this.savedTrips.findIndex((t) => t.id === copy.id)
      if (existIdx >= 0) this.savedTrips[existIdx] = copy
      else this.savedTrips.unshift(copy)
      this.currentTrip = copy
      this.isDirty = false
      return { offlineDemo: true }
    }
    const safeTitle = (String(this.currentTrip.title || '').trim() || '智迹·武汉定制行程').slice(0, 128)
    const safeTransportMode = ['transit', 'driving', 'walking'].includes(this.currentTrip.transportMode)
      ? this.currentTrip.transportMode
      : 'transit'
    const rawBudget = Number(this.currentTrip.budgetSummary?.totalBudget)
    const safeTotalBudget = Number.isFinite(rawBudget) && rawBudget >= 0 ? rawBudget : 2000
    const rawEstCost = Number(this.currentTrip.budgetSummary?.estimatedTotalCost)
    const safeEstCost = Number.isFinite(rawEstCost) && rawEstCost >= 0 ? rawEstCost : 0
    const budget = this.currentTrip.budgetSummary
    const safeMoney = (value) => Number.isFinite(Number(value)) ? Math.max(0, Number(value)) : 0
    const budgetSnapshot = budget?.breakdown ? {
      breakdown: Object.fromEntries(['scenic', 'food', 'hotel', 'transport'].map(
        (key) => [key, safeMoney(budget.breakdown[key])]
      )),
      people: Math.max(1, Math.round(safeMoney(budget.people))),
      hotelCostOutsideBudget: safeMoney(budget.hotelCostOutsideBudget),
      budgetIncludesHotel: budget.budgetIncludesHotel,
      budgetBasis: budget.budgetBasis,
      perPersonBudget: budget.perPersonBudget,
      budgetProvided: budget.budgetProvided,
    } : undefined
    const hhmmRegex = /^(?:[01]\d|2[0-3]):[0-5]\d$/
    const dayMealBreaks = Object.fromEntries(
      days
        .map((day) => {
          const validMeals = (day.mealBreaks || [])
            .filter(
              (m) =>
                m &&
                typeof m === 'object' &&
                m.mealSlot &&
                hhmmRegex.test(String(m.startTime || '')) &&
                String(m.label || '').trim()
            )
            .map((m) => ({
              mealSlot: String(m.mealSlot),
              startTime: String(m.startTime),
              durationMin: Math.max(1, Math.min(180, Math.round(Number(m.durationMin) || 60))),
              label: String(m.label).trim().slice(0, 80),
            }))
          return [day.dayIndex, validMeals]
        })
        .filter(([, meals]) => meals.length > 0)
    )
    const nodeExtras = {}
    days.forEach((day) => {
      ;[...(day.nodes || []), ...(day.lodgings || [])].forEach((n, idx) => {
        const extra = {}
        if (n.nodeType === 'HOTEL' && n.recommended) extra.recommended = true
        if (n?.specialtyDishes) extra.specialtyDishes = String(n.specialtyDishes)
        if (n?.miniProgramName) extra.miniProgramName = String(n.miniProgramName)
        if (n?.officialUrl) extra.officialUrl = String(n.officialUrl)
        if (Object.keys(extra).length) nodeExtras[`${day.dayIndex}-${idx + 1}`] = extra
      })
    })
    const metricsPayload = { ...(this.currentTrip.optimizationMetrics || {}) }
    if (this.currentTrip.startDate) metricsPayload._startDate = this.currentTrip.startDate
    else delete metricsPayload._startDate
    if (budget?.hotelNights != null) metricsPayload._hotelNights = budget.hotelNights
    else delete metricsPayload._hotelNights
    if (Object.keys(nodeExtras).length) metricsPayload._nodeExtras = nodeExtras
    else delete metricsPayload._nodeExtras

    const saved = await tripApi.save({
      title: safeTitle,
      daysCount: days.length,
      planMode: this.currentTrip.planMode || 'spatial_algo',
      transportMode: safeTransportMode,
      dayConstraints: days.map((day) => ({
        dayIndex: day.dayIndex, transportMode: dayTransportMode(this.currentTrip, day.dayIndex),
        availableFrom: day.availableFrom || null, availableUntil: day.availableUntil || null,
      })),
      totalBudget: safeTotalBudget,
      estimatedCost: safeEstCost,
      budgetSnapshot,
      legacyBudgetOrigin: budget?.legacyBudgetOrigin || undefined,
      summaryText: String(this.currentTrip.summaryText || ''),
      metrics: metricsPayload,
      dayMealBreaks,
      savedMapSvg: buildWuhanMapSvg(this.currentTrip),
      nodes: flatNodes,
    })
    this.currentTrip.title = safeTitle
    this.currentTrip.tripId = saved.tripId
    this.currentTrip.id = `saved-${saved.tripId}`
    this.remoteTrips = [saved, ...this.remoteTrips.filter((trip) => trip.tripId !== saved.tripId)]
    this.isDirty = false
    return { offlineDemo: false, saved }
  },
}
