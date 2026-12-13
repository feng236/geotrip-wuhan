import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { formatApiError } from '../../api/http'
import { formatTransitRoute, getTripOrigin } from '../../domain/tripEdits'
import { buildAmapMarkerUri } from '../../domain/places'
import { nodePosition } from '../../map/vectorMap'

export function useLegOptions(tripStore, mapStore, activeDay) {
  const transitBadge = (nextRoute) => formatTransitRoute(nextRoute)
  const tripOrigin = computed(() => getTripOrigin(tripStore.currentTrip))
  const originNavUri = computed(() =>
    tripOrigin.value ? buildAmapMarkerUri(tripOrigin.value.lng, tripOrigin.value.lat, tripOrigin.value.name) : ''
  )
  const originDistanceText = computed(() => {
    const m = Number(activeDay.value?.originRoute?.distanceMeters)
    if (!Number.isFinite(m) || m <= 0) return ''
    return m < 1000 ? `${Math.round(m)}m` : `${(m / 1000).toFixed(1)}km`
  })
  function originSourceLabel(route) {
    if (!route) return ''
    if (route.source === 'amap') return '高德算路'
    if (route.source === 'same_location') return '同地点'
    return '估算'
  }
  function onClearOrigin() {
    tripStore.clearTripOrigin()
    ElMessage.info('已移除首日出发起点')
  }
  const ridesFor = (route) => (route?.transit?.rides || []).filter(ride => ride.board && ride.alight)
  const hasTravelTime = (route) => Boolean(route?.source && route.durationMin != null && Number.isFinite(Number(route.durationMin)))
  const routeModeLabel = (mode) => ({ transit: '公交／地铁', walking: '步行', driving: '驾车', bicycling: '骑行' })[mode] || '交通'
  const legSearch = ref(null)
  const viaQuery = ref(false)
  function saveLegDetails(dayIndex, index, event) {
    const fields = new FormData(event.currentTarget)
    if (!tripStore.updateLegDetails(dayIndex, index, fields.get('line'), fields.get('fare'))) {
      ElMessage.warning('请填写非负费用，最多两位小数')
    } else {
      ElMessage.success('交通设置已更新')
    }
  }
  async function useViaStation(day, index, event) {
    const selection = new FormData(event.currentTarget).get('station')
    if (selection === '' || viaQuery.value) return
    const station = day.transitReferences?.[Number(selection)]
    if (!station) return
    viaQuery.value = true
    try {
      if (await tripStore.routeLegViaStation(day.dayIndex, index, station)) {
        ElMessage.success(`已按「${station.name}」重算这段交通`)
      } else {
        ElMessage.warning('未取得完整的经站路线，已保留原方案')
      }
    } catch (error) {
      ElMessage.warning(formatApiError(error, '指定站路线查询失败'))
    } finally {
      viaQuery.value = false
    }
  }
  async function openLegSearch(day, index) {
    if (legSearch.value?.dayIndex === day.dayIndex && legSearch.value?.index === index) {
      legSearch.value = null
      return
    }
    const request = { dayIndex: day.dayIndex, index, from: day.nodes[index], to: day.nodes[index + 1], loading: true, options: [] }
    legSearch.value = request
    const token = legSearch.value
    const options = await tripStore.findLegOptions(day.dayIndex, index)
    if (legSearch.value !== token) return
    token.options = options
    token.loading = false
  }
  function chooseLeg(route) {
    const search = legSearch.value
    if (!search) return
    if (!tripStore.applyLegOption(search.dayIndex, search.index, search.from, search.to, route)) {
      ElMessage.warning('站点已改变，请重新查询。')
    }
    legSearch.value = null
  }

  function stationPoint(name, location) {
    if (!location) return null
    const [lng, lat] = String(location).split(',').map(Number)
    const station = { name, location: { lng, lat } }
    return nodePosition(station) ? station : null
  }
  function stationNav(name, location) {
    const station = stationPoint(name, location)
    return station ? buildAmapMarkerUri(station.location.lng, station.location.lat, name) : ''
  }
  function showStation(name, location) {
    const station = stationPoint(name, location)
    if (station) mapStore.focusStation(station)
  }

  return {
    transitBadge, tripOrigin, originNavUri, originDistanceText, originSourceLabel,
    onClearOrigin, ridesFor, hasTravelTime, routeModeLabel, legSearch, viaQuery,
    saveLegDetails, useViaStation, openLegSearch, chooseLeg, stationPoint, stationNav,
    showStation,
  }
}
