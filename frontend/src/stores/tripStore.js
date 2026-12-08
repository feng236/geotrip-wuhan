import { defineStore } from 'pinia'
import http from '../api/http'
import {
  PRESET_TRIPS,
  DAY_PALETTE,
  buildWuhanMapSvg,
  isValidWuhanPosition,
  nodePosition,
} from '../data/wuhanScenicCards'
import { useAuthStore } from './authStore'
import { applyCatalogToPreset } from '../data/poiFacts'
import {
  computeBudgetSummary,
  rebuildEditedDay,
  rescheduleEditedDay,
  sanitizeBookingLinks,
  sanitizeHttpUrl,
  updateSummaryTextForDay,
} from '../data/tripEdits'
import { buildAmapMarkerUri, getNodeTypeMeta, NON_TICKET_NODE_TYPES } from '../data/wuhanPlaces'

const clone = (obj) => JSON.parse(JSON.stringify(obj))

function makeInitialTrip() {
  const trip = clone(PRESET_TRIPS[0])
  trip.vectorMapSvg = buildWuhanMapSvg(trip, { mode: 'vector' })
  return trip
}

export const useTripStore = defineStore('trip', {
  state: () => ({
    loading: false,
    savedTrips: clone(PRESET_TRIPS),
    remoteTrips: [],
    currentTrip: makeInitialTrip(),
    activeDayIndex: 1,
    selectedKey: '',
    isDirty: false,
    poiCatalog: [],
  }),
  actions: {
    async loadPoiCatalog() {
      if (this.poiCatalog.length) {
        this.enrichPresets()
        return
      }
      try {
        const data = await http.get('/spatial/vector-map', { silentError: true })
        this.poiCatalog = Array.isArray(data?.pois) ? data.pois : []
        this.enrichPresets()
      } catch {
        // Preset plans remain available even if the backend is offline.
      }
    },
    catalogEntry(node) {
      if (!node) return undefined
      return this.poiCatalog.find((p) => node.poiId && p.amap_poi_id === node.poiId)
        || this.poiCatalog.find((p) => p.name === node.name)
    },
    enrichPresets() {
      if (!this.poiCatalog.length) return
      const enrich = (trip) => {
        const next = applyCatalogToPreset(trip, (node) => this.catalogEntry(node))
        next.vectorMapSvg = buildWuhanMapSvg(next)
        return next
      }
      this.savedTrips = this.savedTrips.map((trip) => trip.id?.startsWith('preset-') ? enrich(trip) : trip)
      // Adding catalog facts to the same template must not reset the user's map viewport.
      if (!this.isDirty && this.currentTrip.id?.startsWith('preset-')) Object.assign(this.currentTrip, enrich(this.currentTrip))
    },
    resetSession() {
      this.loading = false
      this.savedTrips = clone(PRESET_TRIPS)
      this.remoteTrips = []
      this.currentTrip = makeInitialTrip()
      this.activeDayIndex = 1
      this.selectedKey = ''
      this.isDirty = false
    },
    setActiveDay(dayIndex) {
      this.activeDayIndex = dayIndex
    },
    selectNode(dayIndex, sortOrder) {
      this.activeDayIndex = dayIndex
      this.selectedKey = `${dayIndex}-${sortOrder}`
    },
    async loadHistory() {
      if (useAuthStore().isDemoMode) {
        this.remoteTrips = []
        return
      }
      const data = await http.get('/trips', { silentError: true })
      this.remoteTrips = Array.isArray(data) ? data : []
    },
    async switchPresetTrip(tripId) {
      if (tripId.startsWith('saved-')) {
        const detail = await http.get(`/trips/${tripId.slice(6)}`, { silentError: true })
        const rawMetrics = detail?.optimizationMetrics && typeof detail.optimizationMetrics === 'object'
          ? { ...detail.optimizationMetrics }
          : {}
        const savedStartDate = typeof rawMetrics._startDate === 'string' ? rawMetrics._startDate : ''
        const savedHotelNights = rawMetrics._hotelNights
        const nodeExtras = rawMetrics._nodeExtras && typeof rawMetrics._nodeExtras === 'object'
          ? rawMetrics._nodeExtras
          : {}
        delete rawMetrics._startDate
        delete rawMetrics._hotelNights
        delete rawMetrics._nodeExtras

        const hydratedDays = (detail?.days || []).map((day) => ({
          ...day,
          nodes: (day.nodes || []).map((node, idx) => {
            const extra = nodeExtras[`${day.dayIndex}-${node.sortOrder || idx + 1}`]
            if (!extra || typeof extra !== 'object') return node
            return {
              ...node,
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
      next.vectorMapSvg = next.vectorMapSvg || buildWuhanMapSvg(next, { mode: 'vector' })
      this.currentTrip = next
      this.activeDayIndex = next.days?.[0]?.dayIndex || 1
      this.selectedKey = ''
      this.isDirty = false
    },
    updateTripTitle(title) {
      const clean = (String(title || '').trim() || '智迹·武汉定制行程').slice(0, 128)
      if (clean === this.currentTrip.title) return
      this.currentTrip.title = clean
      this.isDirty = true
    },
    setStartDate(dateStr) {
      const raw = String(dateStr || '').trim()
      const normalized = /^\d{4}-\d{2}-\d{2}$/.test(raw) ? raw : ''
      if ((this.currentTrip.startDate || '') === normalized) return
      this.currentTrip.startDate = normalized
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
      this.isDirty = true
      this.recomputeBudget()
    },
    addPlaceToDay(dayIndex, place, { position = 'end' } = {}) {
      const targetDay = (this.currentTrip.days || []).find((d) => d.dayIndex === dayIndex) || this.currentTrip.days?.[0]
      if (!targetDay || !place || !isValidWuhanPosition(place)) {
        return { added: false, duplicate: false, reason: 'out_of_bounds' }
      }
      const pos = nodePosition(place)
      if (!pos) return { added: false, duplicate: false, reason: 'out_of_bounds' }

      const nodeType = String(place.nodeType || 'CUSTOM').toUpperCase()
      const cleanName = String(place.name || '').trim().slice(0, 120) || getNodeTypeMeta({ nodeType }).label
      const cleanPoiId = String(place.poiId || '')

      const existingNodes = targetDay.nodes || []
      const exists = existingNodes.some((n) => {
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
    addHotelToDay(dayIndex, hotel) {
      const targetDay = (this.currentTrip.days || []).find((d) => d.dayIndex === dayIndex) || this.currentTrip.days?.[0]
      if (!targetDay || !hotel || !nodePosition(hotel)) return { added: false, reason: 'invalid' }
      const exists = (targetDay.nodes || []).some(
        (n) => n.nodeType === 'HOTEL' && ((hotel.poiId && n.poiId === hotel.poiId) || n.name === hotel.name)
      )
      if (exists) return { duplicate: true }

      const descParts = [
        hotel.distanceText ? `距附近景点约 ${hotel.distanceText}` : '',
        hotel.rating ? `评分 ★ ${hotel.rating}` : '',
        hotel.cost ? `参考约 ¥${hotel.cost}/晚` : '房价待核实',
        hotel.tel ? `电话：${hotel.tel}` : '',
        hotel.address ? `地址：${hotel.address}` : '',
      ].filter(Boolean)

      const hotelNode = {
        sortOrder: (targetDay.nodes?.length || 0) + 1,
        nodeType: 'HOTEL',
        mealSlot: 'NONE',
        poiId: String(hotel.poiId || ''),
        name: String(hotel.name),
        zoneCode: targetDay.nodes?.[0]?.zoneCode || '',
        address: String(hotel.address || ''),
        location: { lng: hotel.location.lng, lat: hotel.location.lat },
        startTime: '20:30',
        requestedStartTime: null,
        visitDurationMin: 30,
        ticketPrice: null,
        estimatedCost: hotel.cost ?? null,
        poiFacts: { ticket: { status: 'not_applicable' } },
        guideText: descParts.join(' · '),
        navUri: String(hotel.navUri || ''),
        bookingLinks: sanitizeBookingLinks([
          { platform: '携程', url: hotel.ctripUrl },
          { platform: '美团', url: hotel.meituanUrl },
        ]),
        nextRoute: null,
      }
      const nextNodes = [...(targetDay.nodes || []), hotelNode]
      this.applyDayEdit(targetDay, nextNodes)
      this.selectNode(targetDay.dayIndex, nextNodes.length)
      return { duplicate: false, added: true, node: hotelNode }
    },
    async deleteRemoteTrip(tripId) {
      await http.delete(`/trips/${tripId}`, { silentError: true })
      this.remoteTrips = this.remoteTrips.filter((trip) => trip.tripId !== tripId)
      if (this.currentTrip?.tripId === tripId || this.currentTrip?.id === `saved-${tripId}`) {
        this.currentTrip = makeInitialTrip()
        this.activeDayIndex = 1
        this.selectedKey = ''
        this.isDirty = false
      }
    },
    recomputeBudget() {
      this.currentTrip.budgetSummary = computeBudgetSummary(
        this.currentTrip.days,
        this.currentTrip.budgetSummary
      )
      this.currentTrip.vectorMapSvg = buildWuhanMapSvg(this.currentTrip, {
        mode: 'vector',
        selectedKey: this.selectedKey,
      })
    },
    applyDayEdit(day, nodes) {
      const anchorStart = day.nodes?.[0]?.startTime || '09:00'
      const rebuilt = rebuildEditedDay(day.nodes || [], nodes)
      Object.assign(day, rescheduleEditedDay(day, rebuilt, anchorStart))
      this.currentTrip.optimizationMetrics = {}
      this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
      this.isDirty = true
      this.recomputeBudget()
    },
    async generateByAi(payload) {
      this.loading = true
      try {
        const data = await http.post('/ai/generate-guide', payload, { silentError: true, timeout: 65000 })
        const days = Array.isArray(data?.days) ? data.days : []
        const startDate = /^\d{4}-\d{2}-\d{2}$/.test(String(payload?.startDate || '')) ? payload.startDate : ''
        const nextTrip = {
          ...data,
          id: '',
          tripId: null,
          startDate,
          title: data?.title || '智迹·武汉 AI 定制行程',
          planMode: data?.planMode || payload.planMode || 'spatial_algo',
          transportMode: data?.parsedIntent?.transport_mode || payload.transportMode || 'transit',
          days,
        }
        if (payload?.people && Number.isFinite(Number(payload.people))) {
          nextTrip.budgetSummary = computeBudgetSummary(days, {
            ...(nextTrip.budgetSummary || {}),
            people: Number(payload.people),
          })
        }
        nextTrip.vectorMapSvg = data?.vectorMapSvg || buildWuhanMapSvg(nextTrip, { mode: 'vector' })
        this.currentTrip = nextTrip
        this.activeDayIndex = days[0]?.dayIndex || 1
        this.selectedKey = ''
        this.isDirty = false
        return { offlineDemo: false }
      } catch (error) {
        if (!useAuthStore().isDemoMode) throw error
        const prompt = String(payload?.prompt || '')
        let base = clone(PRESET_TRIPS[0])
        if (prompt.includes('樱') || prompt.includes('武大')) base = clone(PRESET_TRIPS[1])
        else if (prompt.includes('特种兵') || prompt.includes('晴川') || prompt.includes('江汉关')) base = clone(PRESET_TRIPS[2])

        base.planMode = payload?.planMode || 'spatial_algo'
        base.startDate = /^\d{4}-\d{2}-\d{2}$/.test(String(payload?.startDate || '')) ? payload.startDate : ''
        if (payload?.people && Number.isFinite(Number(payload.people))) {
          base.budgetSummary = computeBudgetSummary(base.days, {
            ...(base.budgetSummary || {}),
            people: Number(payload.people),
          })
        }
        if (base.planMode === 'ai_direct' && base.days.length >= 2 && base.days[1].nodes.length >= 1) {
          base.title = `${base.title}（AI直排对比）`
          base.summaryText = '【AI 直接排线】按大模型自然语序依次游览的对照路线。'
          const borrowed = base.days[1].nodes.shift()
          if (borrowed) {
            base.days[0].nodes.splice(1, 0, borrowed)
            base.days[0].nodes = rebuildEditedDay([], base.days[0].nodes)
            base.days[1].nodes = rebuildEditedDay([], base.days[1].nodes)
            base.days[0].zoneSummary = '多片区混排（对照）'
          }
        }
        base.vectorMapSvg = buildWuhanMapSvg(base, { mode: 'vector' })
        this.currentTrip = base
        this.activeDayIndex = base.days[0].dayIndex
        this.selectedKey = ''
        this.isDirty = false
        return { offlineDemo: true }
      } finally {
        this.loading = false
      }
    },
    async generateFromXiaohongshu(payload) {
      this.loading = true
      try {
        const data = await http.post('/ai/xiaohongshu-to-map', payload, { silentError: true, timeout: 65000 })
        const days = Array.isArray(data?.days) ? data.days : []
        const startDate = /^\d{4}-\d{2}-\d{2}$/.test(String(payload?.startDate || '')) ? payload.startDate : ''
        const nextTrip = {
          ...data,
          id: '',
          tripId: null,
          startDate,
          title: data?.title || `小红书提取 · 武汉 ${payload.daysCount || days.length || 2} 日路线`,
          planMode: data?.planMode || 'spatial_algo',
          transportMode: data?.parsedIntent?.transport_mode || payload.transportMode || 'transit',
          days,
        }
        if (payload?.people && Number.isFinite(Number(payload.people))) {
          nextTrip.budgetSummary = computeBudgetSummary(days, {
            ...(nextTrip.budgetSummary || {}),
            people: Number(payload.people),
          })
        }
        nextTrip.vectorMapSvg = data?.vectorMapSvg || buildWuhanMapSvg(nextTrip, { mode: 'vector' })
        this.currentTrip = nextTrip
        this.activeDayIndex = days[0]?.dayIndex || 1
        this.selectedKey = ''
        this.isDirty = false
        return { offlineDemo: false }
      } catch (error) {
        if (!useAuthStore().isDemoMode) throw error
        const daysCount = Math.max(1, Math.min(7, Number(payload?.daysCount || 2)))
        const base = clone(PRESET_TRIPS[0])
        base.title = `小红书提取 · 武汉 ${daysCount} 日路线`
        base.startDate = /^\d{4}-\d{2}-\d{2}$/.test(String(payload?.startDate || '')) ? payload.startDate : ''
        if (payload?.people && Number.isFinite(Number(payload.people))) {
          base.budgetSummary = { ...(base.budgetSummary || {}), people: Number(payload.people) }
        }
        if (daysCount === 1) {
          base.days[0].nodes = rebuildEditedDay([], [...base.days[0].nodes, ...base.days[1].nodes].slice(0, 5))
          base.days = [base.days[0]]
        } else if (daysCount === 2) {
          base.days = base.days.slice(0, 2)
        } else if (daysCount > 3) {
          const pool = []
          const seen = new Set()
          PRESET_TRIPS.forEach((t) => {
            t.days.forEach((d) => {
              d.nodes.forEach((n) => {
                if (!seen.has(n.name)) {
                  seen.add(n.name)
                  pool.push(clone(n))
                }
              })
            })
          })
          base.days = Array.from({ length: daysCount }, (_, idx) => {
            const slice = []
            for (let j = idx; j < pool.length; j += daysCount) {
              slice.push(clone(pool[j]))
            }
            if (!slice.length && pool.length) {
              slice.push(clone(pool[idx % pool.length]))
            }
            return {
              dayIndex: idx + 1,
              dayColor: DAY_PALETTE[idx % DAY_PALETTE.length],
              zoneSummary: slice[0]?.zoneCode || '武汉市区',
              dayTitle: `第 ${idx + 1} 天探访路线`,
              nodes: rebuildEditedDay([], slice),
            }
          })
        }
        base.vectorMapSvg = buildWuhanMapSvg(base, { mode: 'vector' })
        this.currentTrip = base
        this.activeDayIndex = base.days[0].dayIndex
        this.selectedKey = ''
        this.isDirty = false
        this.recomputeBudget()
        return { offlineDemo: true }
      } finally {
        this.loading = false
      }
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
    async recalcDayByAmap(dayIndex, transportMode = 'transit', routePeople) {
      const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
      if (!day || day.nodes.length < 2) return { noRoute: true }
      const invalidNode = day.nodes.find((n) => !isValidWuhanPosition(n))
      if (invalidNode) {
        throw new Error(`景点「${invalidNode.name || '未命名地点'}」缺少有效的武汉坐标，请先移除后再重算路线`)
      }
      this.loading = true
      try {
        const anchorStart = day.nodes?.[0]?.startTime || '09:00'
        const payload = {
          dayIndex,
          transportMode,
          people: Math.min(30, Math.max(1, Math.round(Number(routePeople ?? this.currentTrip.budgetSummary?.people) || 1))),
          nodes: day.nodes.map((n) => ({
            poiId: String(n.poiId || this.catalogEntry(n)?.amap_poi_id || ''),
            name: String(n.name || '未命名地点'),
            lng: n.location.lng,
            lat: n.location.lat,
            nodeType: n.nodeType || 'SCENIC',
            ticketPrice: Number(n.ticketPrice) || 0,
            visitDurationMin: Number(n.visitDurationMin) || 90,
            estimatedCost: Number(n.estimatedCost) || 0,
            guideText: String(n.guideText || ''),
            address: String(n.address || ''),
          })),
        }
        const res = await http.post('/spatial/amap-route', payload, { silentError: true, timeout: 45000 })
        if (res?.nodes) {
          const updated = day.nodes.map((n, i) => {
            const confirmed = res.nodes[i]
            return {
              ...n,
              location: confirmed?.location || n.location,
              poiFacts: confirmed?.poiFacts || n.poiFacts,
              nextRoute: confirmed?.nextRoute || null,
              navUri: confirmed?.navUri || n.navUri,
            }
          })
          Object.assign(day, rescheduleEditedDay(day, updated, anchorStart))
          this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
        }
        this.recomputeBudget()
        this.isDirty = true
        return { offlineDemo: false, routeSummary: res?.routeSummary }
      } catch (error) {
        if (!useAuthStore().isDemoMode) throw error
        const anchorStart = day.nodes?.[0]?.startTime || '09:00'
        const updated = day.nodes.map((n, i) => ({
          ...n,
          nextRoute: i < day.nodes.length - 1 ? { durationMin: 12 + ((i * 7 + dayIndex * 5) % 18) } : null,
        }))
        Object.assign(day, rescheduleEditedDay(day, updated, anchorStart))
        this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
        this.recomputeBudget()
        this.isDirty = true
        return { offlineDemo: true }
      } finally {
        this.loading = false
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
        ;(day.nodes || []).forEach((n, i) => {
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
            visitDurationMin: Number.isFinite(duration) && duration > 0 ? Math.round(duration) : 90,
            ticketPrice: n.ticketPrice == null || ticketStatus === 'unknown' ? null : (Number.isFinite(ticket) && ticket >= 0 ? ticket : 0),
            estimatedCost: n.estimatedCost == null ? null : (Number.isFinite(estCost) && estCost >= 0 ? estCost : 0),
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
        ;(day.nodes || []).forEach((n, idx) => {
          const extra = {}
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

      const saved = await http.post(
        '/trips',
        {
          title: safeTitle,
          daysCount: days.length,
          planMode: this.currentTrip.planMode || 'spatial_algo',
          transportMode: safeTransportMode,
          totalBudget: safeTotalBudget,
          estimatedCost: safeEstCost,
          budgetSnapshot,
          legacyBudgetOrigin: budget?.legacyBudgetOrigin || undefined,
          summaryText: String(this.currentTrip.summaryText || ''),
          metrics: metricsPayload,
          dayMealBreaks,
          savedMapSvg: buildWuhanMapSvg(this.currentTrip),
          nodes: flatNodes,
        },
        { silentError: true }
      )
      this.currentTrip.title = safeTitle
      this.currentTrip.tripId = saved.tripId
      this.currentTrip.id = `saved-${saved.tripId}`
      this.remoteTrips = [saved, ...this.remoteTrips.filter((trip) => trip.tripId !== saved.tripId)]
      this.isDirty = false
      return { offlineDemo: false, saved }
    },
  },
})
