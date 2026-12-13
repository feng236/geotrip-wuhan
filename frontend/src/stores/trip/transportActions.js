import { isValidWuhanPosition, nodePosition } from '../../data/wuhanScenicCards'
import { useAuthStore } from '../authStore'
import {
  buildFirstStopSignature,
  chinaTodayIso,
  combineRoutesViaStation,
  dayTransportMode,
  estimateOriginLeg,
  getTripOrigin,
  preservePlanningMetrics,
  rescheduleEditedDay,
  updateSummaryTextForDay,
} from '../../data/tripEdits'
import { tripApi } from '../../api/trips'
import { addMinutesToHhmm, maxHhmm } from './helpers'

export const transportActions = {
  removeTransitReference(dayIndex, index) {
    const day = this.currentTrip.days.find((item) => item.dayIndex === dayIndex)
    if (!day?.transitReferences?.[index]) return
    day.transitReferences = day.transitReferences.filter((_, i) => i !== index)
    this.isDirty = true
  },
  async findLegOptions(dayIndex, index) {
    const day = this.currentTrip.days.find((item) => item.dayIndex === dayIndex)
    const pair = day?.nodes.slice(index, index + 2)
    if (pair?.length !== 2 || pair.some(node => !nodePosition(node))) return []
    const nodes = pair.map(node => {
      const [lng, lat] = nodePosition(node)
      return { name: node.name, lng, lat, nodeType: node.nodeType || 'SCENIC',
        ticketPrice: Number(node.ticketPrice) || 0, visitDurationMin: node.visitDurationMin || 90 }
    })
    const people = Math.min(30, Math.max(1, Number(this.currentTrip.budgetSummary?.people) || 1))
    const modes = ['transit', 'walking', 'driving']
    const responses = await Promise.allSettled(modes.map(transportMode =>
      tripApi.route({ dayIndex, transportMode, people, nodes }, 15000)))
    return responses.map((response, i) => {
      const route = response.status === 'fulfilled' ? response.value?.nodes?.[0]?.nextRoute : null
      return { mode: modes[i], route: route?.source === 'amap' ? route : null }
    })
  },
  async routeLegViaStation(dayIndex, index, station) {
    const day = this.currentTrip.days.find(item => item.dayIndex === dayIndex)
    const pair = day?.nodes.slice(index, index + 2)
    if (pair?.length !== 2 || !day.transitReferences?.includes(station)) return false
    const routeStops = [pair[0], station, pair[1]]
    if (routeStops.some(stop => !isValidWuhanPosition(stop))) return false
    const nodes = routeStops.map(stop => {
      const [lng, lat] = nodePosition(stop)
      return { name: stop.name, lng, lat, nodeType: stop.nodeType || 'SCENIC',
        ticketPrice: 0, visitDurationMin: stop.visitDurationMin || 0 }
    })
    const people = Math.min(30, Math.max(1, Number(this.currentTrip.budgetSummary?.people) || 1))
    const data = await tripApi.route({ dayIndex, transportMode: 'transit', people, nodes }, 20000)
    if (!day.transitReferences.includes(station)) return false
    const viaRoute = combineRoutesViaStation([data?.nodes?.[0]?.nextRoute, data?.nodes?.[1]?.nextRoute], station)
    return this.applyLegOption(dayIndex, index, pair[0], pair[1], viaRoute)
  },
  updateLegDetails(dayIndex, index, line, fare) {
    const day = this.currentTrip.days.find(item => item.dayIndex === dayIndex)
    const route = day?.nodes[index]?.nextRoute
    if (!route?.source || !day.nodes[index + 1]) return false
    const cleanLine = String(line ?? '').trim()
    const cleanFare = String(fare ?? '').trim()
    if (cleanLine.length > 100 || (cleanFare && !/^\d{1,8}(?:\.\d{1,2})?$/.test(cleanFare))) return false
    if (!Object.hasOwn(route, 'providerEstimatedCost')) {
      route.providerEstimatedCost = route.estimatedCost ?? null
      route.providerCostStatus = route.costStatus ?? null
      route.providerCostNote = route.costNote ?? null
    }
    route.userLine = cleanLine
    route.manualFare = cleanFare ? Number(cleanFare) : null
    route.estimatedCost = route.manualFare ?? route.providerEstimatedCost
    route.costStatus = route.manualFare == null ? route.providerCostStatus : 'manual'
    route.costNote = route.manualFare == null ? route.providerCostNote : '手动填写的整段交通费'
    this.isDirty = true
    this.recomputeBudget()
    return true
  },
  applyLegOption(dayIndex, index, from, to, route) {
    const day = this.currentTrip.days.find((item) => item.dayIndex === dayIndex)
    const sameStop = (left, right) => left && right && left.name === right.name &&
      nodePosition(left)?.join(',') === nodePosition(right)?.join(',')
    if (!day || !sameStop(day.nodes[index], from) || !sameStop(day.nodes[index + 1], to) || route?.source !== 'amap') return false
    const nodes = day.nodes.map((node, idx) => idx === index ? { ...node, nextRoute: route } : node)
    Object.assign(day, rescheduleEditedDay(day, nodes, day.nodes[0]?.startTime || '09:00'))
    this.currentTrip.optimizationMetrics = preservePlanningMetrics(this.currentTrip.optimizationMetrics)
    this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
    this.isDirty = true
    this.recomputeBudget()
    return true
  },
  async recalcDayByAmap(dayIndex, transportMode = 'transit', routePeople) {
    const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
    const tripOrigin = dayIndex === 1 ? getTripOrigin(this.currentTrip) : null
    if (!day || (day.nodes.length < 2 && !(tripOrigin && day.nodes.length >= 1))) return { noRoute: true }
    const invalidNode = day.nodes.find((n) => !isValidWuhanPosition(n))
    if (invalidNode) {
      throw new Error(`景点「${invalidNode.name || '未命名地点'}」缺少有效的武汉坐标，请先移除后再重算路线`)
    }
    this.loading = true
    const effectivePeople = Math.min(30, Math.max(1, Math.round(Number(routePeople ?? this.currentTrip.budgetSummary?.people) || 1)))
    const updateOriginContext = () => {
      day.transportMode = transportMode
      const previous = this.currentTrip.optimizationMetrics?._planningContext || {}
      previous.dayConstraints = this.currentTrip.days.map((item) => ({
        dayIndex: item.dayIndex, transportMode: dayTransportMode(this.currentTrip, item.dayIndex),
        availableFrom: item.availableFrom || null, availableUntil: item.availableUntil || null,
      }))
      if (tripOrigin && dayIndex === 1 && day.nodes.length) {
        const ctxDate = this.currentTrip.startDate || day.date || chinaTodayIso()
        this.currentTrip.optimizationMetrics = {
          ...(this.currentTrip.optimizationMetrics || {}),
          ...(ctxDate ? { _startDate: ctxDate } : {}),
          _planningContext: {
            ...previous,
            version: 1,
            startDate: ctxDate,
            origin: tripOrigin,
            transportMode: dayTransportMode(this.currentTrip, 1),
            people: effectivePeople,
            firstStop: buildFirstStopSignature(day.nodes[0]),
            originRoute: day.originRoute || null,
          },
        }
      }
    }

    try {
      let anchorStart = day.nodes?.[0]?.startTime || '09:00'
      const serializedNodes = day.nodes.map((n) => ({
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
      }))
      const includeOrigin = Boolean(tripOrigin && day.nodes.length >= 1)
      const requestNodes = includeOrigin
        ? [
            {
              poiId: '',
              name: tripOrigin.name,
              lng: tripOrigin.lng,
              lat: tripOrigin.lat,
              nodeType: 'ORIGIN',
              ticketPrice: 0,
              visitDurationMin: 0,
              estimatedCost: 0,
              guideText: '',
              address: '',
            },
            ...serializedNodes,
          ]
        : serializedNodes

      const payload = {
        dayIndex,
        transportMode,
        people: effectivePeople,
        nodes: requestNodes,
      }
      const res = await tripApi.route(payload, 45000)
      if (res?.nodes) {
        const nodeOffset = includeOrigin ? 1 : 0
        if (includeOrigin) {
          day.originRoute = res.nodes[0]?.nextRoute || null
          if (day.originRoute?.durationMin != null) {
            const earliest = addMinutesToHhmm(tripOrigin.departureTime, day.originRoute.durationMin)
            anchorStart = maxHhmm(anchorStart, earliest)
          }
        }
        const updated = day.nodes.map((n, i) => {
          const confirmed = res.nodes[i + nodeOffset]
          const previousRoute = n.nextRoute
          const fresh = confirmed?.nextRoute
          const route = previousRoute?.viaStation ? previousRoute : fresh && previousRoute ? {
            ...fresh,
            ...(previousRoute.userLine ? { userLine: previousRoute.userLine } : {}),
            ...(previousRoute.manualFare != null ? {
              providerEstimatedCost: fresh.estimatedCost ?? null, providerCostStatus: fresh.costStatus ?? null,
              providerCostNote: fresh.costNote ?? null, manualFare: previousRoute.manualFare,
              estimatedCost: previousRoute.manualFare, costStatus: 'manual', costNote: previousRoute.costNote,
            } : {}),
          } : fresh
          return {
            ...n,
            location: confirmed?.location || n.location,
            poiFacts: confirmed?.poiFacts || n.poiFacts,
            nextRoute: route || null,
            navUri: confirmed?.navUri || n.navUri,
          }
        })
        Object.assign(day, rescheduleEditedDay(day, updated, anchorStart))
        this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
      }
      updateOriginContext()
      this.recomputeBudget()
      this.isDirty = true
      return { offlineDemo: false, routeSummary: res?.routeSummary }
    } catch (error) {
      if (!useAuthStore().isDemoMode) throw error
      let anchorStart = day.nodes?.[0]?.startTime || '09:00'
      if (tripOrigin && day.nodes.length >= 1) {
        day.originRoute = estimateOriginLeg(tripOrigin, day.nodes[0], transportMode, effectivePeople)
        if (day.originRoute?.durationMin != null) {
          const earliest = addMinutesToHhmm(tripOrigin.departureTime, day.originRoute.durationMin)
          anchorStart = maxHhmm(anchorStart, earliest)
        }
      }
      const updated = day.nodes.map((n, i) => {
        const next = day.nodes[i + 1]
        const from = nodePosition(n)
        const previous = n.nextRoute
        const retainRoute = previous?.viaStation || (previous?.mode === transportMode && previous.source === 'amap')
        const route = !next || !from ? null : retainRoute ? previous : estimateOriginLeg(
          { name: n.name, lng: from[0], lat: from[1], departureTime: n.startTime || '09:00' },
          next, transportMode, effectivePeople,
        )
        return { ...n, nextRoute: route }
      })
      Object.assign(day, rescheduleEditedDay(day, updated, anchorStart))
      this.currentTrip.summaryText = updateSummaryTextForDay(this.currentTrip.summaryText, day)
      updateOriginContext()
      this.recomputeBudget()
      this.isDirty = true
      return { offlineDemo: true }
    } finally {
      this.loading = false
    }
  },
}
