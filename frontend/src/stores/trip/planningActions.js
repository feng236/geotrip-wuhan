import { PRESET_TRIPS } from '../../data/presets'
import { DAY_PALETTE, buildWuhanMapSvg, nodePosition } from '../../map/vectorMap'
import { useAuthStore } from '../authStore'
import {
  ISO_DATE_RE,
  buildFirstStopSignature,
  chinaTodayIso,
  computeBudgetSummary,
  estimateOriginLeg,
  formatDayDate,
  getTripOrigin,
  normalizeOrigin,
  rebuildEditedDay,
  rescheduleEditedDay,
  resolveTripStartDate,
} from '../../domain/tripEdits'
import { buildAmapMarkerUri } from '../../domain/places'
import { tripApi } from '../../api/trips'
import { clone, splitLodgings, addMinutesToHhmm, maxHhmm } from './helpers'

function inferOfflineStartDate(text = '', explicitDate = '') {
  const clean = String(explicitDate || '').trim()
  if (ISO_DATE_RE.test(clean) && formatDayDate(clean, 1)) return clean
  const today = chinaTodayIso()
  if (String(text).includes('后天')) return formatDayDate(today, 3)?.iso || today
  if (String(text).includes('明天')) return formatDayDate(today, 2)?.iso || today
  return today
}

export const planningActions = {
  async planSelectedScenicStops(dayIndex, selected) {
    const trip = this.currentTrip
    const day = trip.days.find(item => item.dayIndex === dayIndex)
    if (!day || selected.length < 2 || selected.length > 8) return false
    const original = day.nodes
    const terminal = original.find(node => node.nodeType === 'DESTINATION')
    const origin = dayIndex === 1 ? getTripOrigin(trip) : null
    const endpoint = (node) => {
      if (!node) return null
      const point = nodePosition(node) || [node.lng, node.lat]
      return { name: node.name, lng: point[0], lat: point[1] }
    }
    const result = await tripApi.orderStops({
      poiIds: selected.map(poi => poi.poiId), origin: endpoint(origin), destination: endpoint(terminal),
    })
    if (this.currentTrip !== trip || day.nodes !== original) return false
    const nodes = (result?.poiIds || []).map(id => this.poiCatalog.find(poi => poi.amap_poi_id === id))
    if (nodes.length !== selected.length || nodes.some(node => !node)) return false
    const scenic = nodes.map(poi => ({
      poiId: poi.amap_poi_id, nodeType: 'SCENIC', name: poi.name,
      address: poi.address, location: { lng: poi.lng, lat: poi.lat },
      visitDurationMin: poi.visit_duration_min, guideText: poi.guide_text, poiFacts: poi.poiFacts,
      ticketPrice: poi.poiFacts?.ticket?.amount ?? null, estimatedCost: poi.avg_cost ?? null,
      navUri: buildAmapMarkerUri(poi.lng, poi.lat, poi.name), nextRoute: null,
    }))
    this.applyDayEdit(day, terminal ? [...scenic, terminal] : scenic)
    this.selectNode(dayIndex, 1)
    return true
  },
  async generateByAi(payload) {
    this.loading = true
    try {
      const data = await tripApi.generate(payload)
      const days = Array.isArray(data?.days) ? data.days.map(splitLodgings) : []
      if (!days.some((d) => d.nodes?.length)) return { noStops: true, message: data?.warnings?.[0] }
      const startDate = resolveTripStartDate(data, payload?.startDate || '')
      const nextTrip = {
        ...data,
        id: '',
        tripId: null,
        startDate,
        title: data?.title || '智迹·武汉 AI 定制行程',
        planMode: data?.planMode || payload.planMode || 'spatial_algo',
        transportMode: data?.transportMode || data?.parsedIntent?.transport_mode || payload.transportMode || 'transit',
        days,
      }
      if (!nextTrip.budgetSummary?.breakdown) {
        nextTrip.budgetSummary = computeBudgetSummary(days, {
          ...(nextTrip.budgetSummary || {}),
          ...(payload?.people ? { people: Number(payload.people) } : {}),
          ...(payload?.totalBudget != null ? { totalBudget: Number(payload.totalBudget) } : {}),
          hasOrigin: Boolean(getTripOrigin(nextTrip)),
        })
      }
      nextTrip.vectorMapSvg = buildWuhanMapSvg(nextTrip, { mode: 'vector' })
      this.currentTrip = nextTrip
      this.activeDayIndex = days[0]?.dayIndex || 1
      this.selectedKey = ''
      this.isDirty = true
      return { offlineDemo: false }
    } catch (error) {
      if (!useAuthStore().isDemoMode || (error.apiCode >= 40000 && error.apiCode < 50000) ||
          (error.response?.status >= 400 && error.response.status < 500)) throw error
      const prompt = String(payload?.prompt || '')
      let base = clone(PRESET_TRIPS[0])
      if (prompt.includes('樱') || prompt.includes('武大')) base = clone(PRESET_TRIPS[1])
      else if (prompt.includes('特种兵') || prompt.includes('晴川') || prompt.includes('江汉关')) base = clone(PRESET_TRIPS[2])

      const resolvedMode = ['transit', 'driving', 'walking'].includes(payload?.transportMode)
        ? payload.transportMode
        : (base.transportMode || 'transit')
      const resolvedPeople = payload?.people && Number.isFinite(Number(payload.people))
        ? Math.min(30, Math.max(1, Math.round(Number(payload.people))))
        : Math.max(1, Number(base.budgetSummary?.people) || 1)
      const resolvedDate = inferOfflineStartDate(prompt, payload?.startDate)
      const cleanOrigin = normalizeOrigin(payload?.origin)

      base.planMode = payload?.planMode || 'spatial_algo'
      base.transportMode = resolvedMode
      base.startDate = resolvedDate
      ;(base.days || []).forEach((d) => {
        d.date = formatDayDate(resolvedDate, d.dayIndex)?.iso || null
      })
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
      if (cleanOrigin) {
        base.parsedIntent = {
          ...(base.parsedIntent || {}),
          start_date: resolvedDate,
          origin: cleanOrigin,
          people: resolvedPeople,
          transport_mode: resolvedMode,
        }
        const day1 = base.days?.[0]
        if (day1?.nodes?.length) {
          const originLeg = estimateOriginLeg(cleanOrigin, day1.nodes[0], resolvedMode, resolvedPeople)
          day1.originRoute = originLeg
          const earliestArrival = addMinutesToHhmm(cleanOrigin.departureTime, originLeg?.durationMin || 0)
          const curFirstStart = day1.nodes[0].startTime || '08:00'
          const anchorStart = maxHhmm(curFirstStart, earliestArrival)
          if (anchorStart !== curFirstStart) {
            Object.assign(day1, rescheduleEditedDay(day1, day1.nodes, anchorStart))
          }
          base.optimizationMetrics = {
            ...(base.optimizationMetrics || {}),
            _startDate: resolvedDate,
            _planningContext: {
              version: 1,
              startDate: resolvedDate,
              origin: cleanOrigin,
              transportMode: resolvedMode,
              people: resolvedPeople,
              firstStop: buildFirstStopSignature(day1.nodes[0]),
              originRoute: originLeg,
            },
          }
        }
      }
      base.budgetSummary = computeBudgetSummary(base.days, {
        ...(base.budgetSummary || {}),
        ...(payload?.totalBudget != null ? { totalBudget: Number(payload.totalBudget) } : {}),
        people: resolvedPeople,
        hasOrigin: Boolean(cleanOrigin),
      })
      base.vectorMapSvg = buildWuhanMapSvg(base, { mode: 'vector' })
      this.currentTrip = base
      this.activeDayIndex = base.days[0].dayIndex
      this.selectedKey = ''
      this.isDirty = true
      return { offlineDemo: true }
    } finally {
      this.loading = false
    }
  },
  async generateFromXiaohongshu(payload) {
    this.loading = true
    try {
      const data = await tripApi.fromTravelogue(payload)
      const days = Array.isArray(data?.days) ? data.days.map(splitLodgings) : []
      if (!days.some((d) => d.nodes?.length)) return { noStops: true, message: data?.warnings?.[0] }
      const startDate = resolveTripStartDate(data, payload?.startDate || '')
      const nextTrip = {
        ...data,
        id: '',
        tripId: null,
        startDate,
        title: data?.title || `游记整理 · 武汉 ${payload.daysCount || days.length || 2} 日行程`,
        planMode: data?.planMode || 'spatial_algo',
        transportMode: data?.transportMode || data?.parsedIntent?.transport_mode || payload.transportMode || 'transit',
        days,
      }
      if (!nextTrip.budgetSummary?.breakdown) {
        nextTrip.budgetSummary = computeBudgetSummary(days, {
          ...(nextTrip.budgetSummary || {}),
          ...(payload?.people ? { people: Number(payload.people) } : {}),
          ...(payload?.totalBudget != null ? { totalBudget: Number(payload.totalBudget) } : {}),
          hasOrigin: Boolean(getTripOrigin(nextTrip)),
        })
      }
      nextTrip.vectorMapSvg = buildWuhanMapSvg(nextTrip, { mode: 'vector' })
      this.currentTrip = nextTrip
      this.activeDayIndex = days[0]?.dayIndex || 1
      this.selectedKey = ''
      this.isDirty = true
      return { offlineDemo: false }
    } catch (error) {
      if (!useAuthStore().isDemoMode || (error.apiCode >= 40000 && error.apiCode < 50000) ||
          (error.response?.status >= 400 && error.response.status < 500)) throw error
      const daysCount = Math.max(1, Math.min(7, Number(payload?.daysCount || 2)))
      const base = clone(PRESET_TRIPS[0])
      const resolvedMode = ['transit', 'driving', 'walking'].includes(payload?.transportMode)
        ? payload.transportMode
        : (base.transportMode || 'transit')
      const resolvedPeople = payload?.people && Number.isFinite(Number(payload.people))
        ? Math.min(30, Math.max(1, Math.round(Number(payload.people))))
        : Math.max(1, Number(base.budgetSummary?.people) || 1)
      const resolvedDate = inferOfflineStartDate(payload?.rawText || '', payload?.startDate)
      const cleanOrigin = normalizeOrigin(payload?.origin)

      base.title = `游记整理 · 武汉 ${daysCount} 日行程`
      base.transportMode = resolvedMode
      base.startDate = resolvedDate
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
      ;(base.days || []).forEach((d) => {
        d.date = formatDayDate(resolvedDate, d.dayIndex)?.iso || null
      })
      if (cleanOrigin) {
        base.parsedIntent = {
          ...(base.parsedIntent || {}),
          start_date: resolvedDate,
          origin: cleanOrigin,
          people: resolvedPeople,
          transport_mode: resolvedMode,
        }
        const day1 = base.days?.[0]
        if (day1?.nodes?.length) {
          const originLeg = estimateOriginLeg(cleanOrigin, day1.nodes[0], resolvedMode, resolvedPeople)
          day1.originRoute = originLeg
          const earliestArrival = addMinutesToHhmm(cleanOrigin.departureTime, originLeg?.durationMin || 0)
          const curFirstStart = day1.nodes[0].startTime || '08:00'
          const anchorStart = maxHhmm(curFirstStart, earliestArrival)
          if (anchorStart !== curFirstStart) {
            Object.assign(day1, rescheduleEditedDay(day1, day1.nodes, anchorStart))
          }
          base.optimizationMetrics = {
            ...(base.optimizationMetrics || {}),
            _startDate: resolvedDate,
            _planningContext: {
              version: 1,
              startDate: resolvedDate,
              origin: cleanOrigin,
              transportMode: resolvedMode,
              people: resolvedPeople,
              firstStop: buildFirstStopSignature(day1.nodes[0]),
              originRoute: originLeg,
            },
          }
        }
      }
      base.budgetSummary = computeBudgetSummary(base.days, {
        ...(base.budgetSummary || {}),
        ...(payload?.totalBudget != null ? { totalBudget: Number(payload.totalBudget) } : {}),
        people: resolvedPeople,
        hasOrigin: Boolean(cleanOrigin),
      })
      base.vectorMapSvg = buildWuhanMapSvg(base, { mode: 'vector' })
      this.currentTrip = base
      this.activeDayIndex = base.days[0].dayIndex
      this.selectedKey = ''
      this.isDirty = true
      return { offlineDemo: true }
    } finally {
      this.loading = false
    }
  },
}
