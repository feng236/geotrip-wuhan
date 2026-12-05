import { defineStore } from 'pinia'
import http from '../api/http'
import { PRESET_TRIPS, DAY_PALETTE, buildWuhanMapSvg } from '../data/wuhanScenicCards'
import { useAuthStore } from './authStore'
import { rebuildEditedDay } from '../data/tripEdits'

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
  }),
  actions: {
    setActiveDay(dayIndex) {
      this.activeDayIndex = dayIndex
    },
    selectNode(dayIndex, sortOrder) {
      this.activeDayIndex = dayIndex
      this.selectedKey = `${dayIndex}-${sortOrder}`
    },
    async loadHistory() {
      this.remoteTrips = useAuthStore().isDemoMode ? [] : await http.get('/trips', { silentError: true })
    },
    async switchPresetTrip(tripId) {
      if (tripId.startsWith('saved-')) {
        const detail = await http.get(`/trips/${tripId.slice(6)}`, { silentError: true })
        this.currentTrip = { ...detail, id: tripId, vectorMapSvg: detail.savedMapSvg }
        this.activeDayIndex = detail.days?.[0]?.dayIndex || 1
        this.selectedKey = ''
        return
      }
      const found = this.savedTrips.find((t) => t.id === tripId)
      if (!found) return
      const next = clone(found)
      next.vectorMapSvg = next.vectorMapSvg || buildWuhanMapSvg(next, { mode: 'vector' })
      this.currentTrip = next
      this.activeDayIndex = next.days?.[0]?.dayIndex || 1
      this.selectedKey = ''
    },
    recomputeBudget() {
      const breakdown = { scenic: 0, food: 0, hotel: 0, transport: 0 }
      const hotels = new Set()
      const previous = this.currentTrip.budgetSummary || {}
      const people = Number(previous.people ?? 1)
      ;(this.currentTrip.days || []).forEach((d) => {
        ;(d.nodes || []).forEach((n) => {
          const cost = Math.max(Number(n.ticketPrice || 0), Number(n.estimatedCost || 0))
          if (n.nodeType === 'HOTEL') {
            const key = n.poiId || n.name
            if (!hotels.has(key) && !previous.hotelCostOutsideBudget) {
              hotels.add(key)
              breakdown.hotel += cost * Math.ceil(people / 2) * Math.max(this.currentTrip.days.length - 1, 0)
            }
          } else if (['FOOD', 'BREAKFAST'].includes(n.nodeType)) breakdown.food += cost * people
          else breakdown.scenic += cost * people
          breakdown.transport += Number(n.nextRoute?.estimatedCost || 0)
        })
      })
      const limit = Number(previous.totalBudget ?? 2000)
      const total = Math.round(Object.values(breakdown).reduce((a, b) => a + b, 0) * 100) / 100
      this.currentTrip.budgetSummary = {
        ...previous,
        totalBudget: limit,
        estimatedTotalCost: total,
        isOverBudget: total > limit,
        breakdown,
      }
      this.currentTrip.vectorMapSvg = buildWuhanMapSvg(this.currentTrip, {
        mode: 'vector',
        selectedKey: this.selectedKey,
      })
    },
    applyDayEdit(day, nodes) {
      day.nodes = rebuildEditedDay(day.nodes, nodes)
      this.currentTrip.optimizationMetrics = {}
      const dayLine = new RegExp(`^【Day ${day.dayIndex}】.*$`, 'm')
      const routeText = day.nodes.map((node) => node.name).join(' → ') || '暂无已确认地点'
      this.currentTrip.summaryText = (this.currentTrip.summaryText || '').replace(dayLine, `【Day ${day.dayIndex}】${routeText}`)
      this.recomputeBudget()
    },
    async generateByAi(payload) {
      this.loading = true
      try {
        const data = await http.post('/ai/generate-guide', payload, { silentError: true })
        this.currentTrip = {
          ...this.currentTrip,
          ...data,
          id: '',
          transportMode: data.parsedIntent?.transport_mode || payload.transportMode || 'transit',
          tripId: null,
          vectorMapSvg: data.vectorMapSvg || buildWuhanMapSvg(data, { mode: 'vector' }),
        }
        this.activeDayIndex = this.currentTrip.days?.[0]?.dayIndex || 1
        this.selectedKey = ''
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
            base.days[0].nodes.forEach((n, idx) => { n.sortOrder = idx + 1 })
            base.days[0].zoneSummary = '跨江混排（未优化）'
          }
        }
        base.vectorMapSvg = buildWuhanMapSvg(base, { mode: 'vector' })
        this.currentTrip = base
        this.activeDayIndex = base.days[0].dayIndex
        this.selectedKey = ''
        return { offlineDemo: true }
      } finally {
        this.loading = false
      }
    },
    async generateFromXiaohongshu(payload) {
      this.loading = true
      try {
        const data = await http.post('/ai/xiaohongshu-to-map', payload, { silentError: true })
        this.currentTrip = {
          ...this.currentTrip,
          ...data,
          id: '',
          transportMode: data.parsedIntent?.transport_mode || payload.transportMode || 'transit',
          tripId: null,
          vectorMapSvg: data.vectorMapSvg || buildWuhanMapSvg(data, { mode: 'vector' }),
        }
        this.activeDayIndex = this.currentTrip.days?.[0]?.dayIndex || 1
        this.selectedKey = ''
        return { offlineDemo: false }
      } catch (error) {
        if (!useAuthStore().isDemoMode) throw error
        const daysCount = Math.max(1, Math.min(7, Number(payload?.daysCount || 2)))
        const base = clone(PRESET_TRIPS[0])
        base.title = `小红书提取 · 武汉 ${daysCount} 日路线`
        if (daysCount === 1) {
          base.days[0].nodes = [...base.days[0].nodes, ...base.days[1].nodes].slice(0, 5)
          base.days[0].nodes.forEach((n, i) => { n.sortOrder = i + 1 })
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
            slice.forEach((n, i) => { n.sortOrder = i + 1 })
            return {
              dayIndex: idx + 1,
              dayColor: DAY_PALETTE[idx % DAY_PALETTE.length],
              zoneSummary: slice[0]?.zoneCode || '武汉市区',
              dayTitle: `第 ${idx + 1} 天探访路线`,
              nodes: slice,
            }
          })
        }
        base.vectorMapSvg = buildWuhanMapSvg(base, { mode: 'vector' })
        this.currentTrip = base
        this.activeDayIndex = base.days[0].dayIndex
        this.selectedKey = ''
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
    async recalcDayByAmap(dayIndex, transportMode = 'transit') {
      const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
      if (!day || day.nodes.length < 2) return { noRoute: true }
      this.loading = true
      try {
        const payload = {
          dayIndex,
          transportMode,
          nodes: day.nodes.map((n) => ({
            poiId: n.poiId || '',
            name: n.name,
            lng: n.location.lng,
            lat: n.location.lat,
            nodeType: n.nodeType || 'SCENIC',
            ticketPrice: n.ticketPrice || 0,
            visitDurationMin: n.visitDurationMin || 90,
            guideText: n.guideText || '',
            address: n.address || '',
          })),
        }
        const res = await http.post('/spatial/amap-route', payload, { silentError: true })
        if (res?.nodes) {
          day.nodes = day.nodes.map((n, i) => ({ ...n, nextRoute: res.nodes[i]?.nextRoute || null }))
        }
        return { offlineDemo: false, routeSummary: res?.routeSummary }
      } catch (error) {
        if (!useAuthStore().isDemoMode) throw error
        day.nodes.forEach((n, i) => {
          if (i < day.nodes.length - 1) {
            n.nextRoute = { durationMin: 12 + ((i * 7 + dayIndex * 5) % 18) }
          } else {
            n.nextRoute = null
          }
        })
        return { offlineDemo: true }
      } finally {
        this.loading = false
      }
    },
    async saveCurrentTrip() {
      const flatNodes = []
      this.currentTrip.days.forEach((day, dIdx) => {
        const color = day.dayColor || DAY_PALETTE[dIdx % DAY_PALETTE.length]
        day.dayColor = color
        day.nodes.forEach((n, i) => {
          flatNodes.push({
            dayIndex: day.dayIndex,
            sortOrder: i + 1,
            nodeType: n.nodeType || 'SCENIC',
            mealSlot: n.mealSlot || 'NONE',
            poiId: n.poiId || '',
            name: n.name,
            zoneCode: n.zoneCode || '',
            address: n.address || '',
            lng: n.location.lng,
            lat: n.location.lat,
            startTime: n.startTime || '09:00',
            visitDurationMin: n.visitDurationMin || 90,
            ticketPrice: n.ticketPrice || 0,
            estimatedCost: n.estimatedCost || 0,
            guideText: n.guideText || '',
            navUri: n.navUri || '',
            bookingLinks: n.bookingLinks || [],
            nextRoute: n.nextRoute || {},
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
        return { offlineDemo: true }
      }
      const saved = await http.post(
          '/trips',
          {
            title: this.currentTrip.title,
            daysCount: this.currentTrip.days.length,
            planMode: this.currentTrip.planMode || 'spatial_algo',
            transportMode: this.currentTrip.transportMode || 'transit',
            totalBudget: this.currentTrip.budgetSummary?.totalBudget ?? 2000,
            estimatedCost: this.currentTrip.budgetSummary?.estimatedTotalCost || 0,
            summaryText: this.currentTrip.summaryText || '',
            metrics: this.currentTrip.optimizationMetrics || {},
            dayMealBreaks: Object.fromEntries(this.currentTrip.days
              .filter((day) => day.mealBreaks?.length)
              .map((day) => [day.dayIndex, day.mealBreaks])),
            savedMapSvg: buildWuhanMapSvg(this.currentTrip),
            nodes: flatNodes,
          },
          { silentError: true }
      )
      this.currentTrip.tripId = saved.tripId
      this.currentTrip.id = `saved-${saved.tripId}`
      this.remoteTrips = [saved, ...this.remoteTrips.filter((trip) => trip.tripId !== saved.tripId)]
      return { offlineDemo: false, saved }
    },
  },
})
