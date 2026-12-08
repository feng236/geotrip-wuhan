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
  updateSummaryTextForDay,
} from '../data/tripEdits'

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
        this.currentTrip = {
          ...detail,
          id: tripId,
          vectorMapSvg: detail.savedMapSvg || buildWuhanMapSvg(detail, { mode: 'vector' }),
        }
        this.activeDayIndex = detail.days?.[0]?.dayIndex || 1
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
        const nextTrip = {
          ...data,
          id: '',
          tripId: null,
          title: data?.title || '智迹·武汉 AI 定制行程',
          planMode: data?.planMode || payload.planMode || 'spatial_algo',
          transportMode: data?.parsedIntent?.transport_mode || payload.transportMode || 'transit',
          days,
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
        if (base.planMode === 'ai_direct' && base.days.length >= 2 && base.days[1].nodes.length >= 1) {
          base.title = `${base.title}（AI直排对比）`
          base.summaryText = '【AI 直接排线】按大模型自然语序依次游览，未启用防跨江同岸聚类，右侧地图可直接对比跨江折返路径。'
          const borrowed = base.days[1].nodes.shift()
          if (borrowed) {
            base.days[0].nodes.splice(1, 0, borrowed)
            base.days[0].nodes = rebuildEditedDay([], base.days[0].nodes)
            base.days[1].nodes = rebuildEditedDay([], base.days[1].nodes)
            base.days[0].zoneSummary = '跨江混排（未优化）'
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
        const nextTrip = {
          ...data,
          id: '',
          tripId: null,
          title: data?.title || `小红书提取 · 武汉 ${payload.daysCount || days.length || 2} 日路线`,
          planMode: data?.planMode || 'spatial_algo',
          transportMode: data?.parsedIntent?.transport_mode || payload.transportMode || 'transit',
          days,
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
          metrics: this.currentTrip.optimizationMetrics || {},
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
