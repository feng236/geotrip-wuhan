import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http, { formatApiError } from '../../api/http'

export function useDayRoutePicker(mapStore, tripStore) {
  const pickedScenic = ref([])
  const nearbyScenic = ref([])
  const nearbyScenicMessage = ref('')
  const buildingDayRoute = ref(false)
  let scenicQuery = 0

  function toggleDayRoutePick() {
    scenicQuery++
    if (mapStore.pickTarget === 'day_route') {
      mapStore.setPickMode(false)
      return
    }
    pickedScenic.value = []
    nearbyScenic.value = []
    nearbyScenicMessage.value = '在地图上点一个区域，查看附近 2 公里内已收录的景点。'
    mapStore.setPickMode(true, 'day_route')
  }

  function toggleScenic(poi) {
    if (pickedScenic.value.some(item => item.poiId === poi.poiId)) {
      pickedScenic.value = pickedScenic.value.filter(item => item.poiId !== poi.poiId)
    } else if (pickedScenic.value.length < 8) {
      pickedScenic.value.push(poi)
    } else {
      ElMessage.info('一天最多选择 8 处景点')
    }
  }

  async function findScenicNearPick(lng, lat) {
    const query = ++scenicQuery
    nearbyScenic.value = []
    nearbyScenicMessage.value = '正在查询附近景点…'
    try {
      const result = await http.get('/spatial/nearby', {
        params: { lng, lat, kind: 'scenic', radius: 2000, limit: 8, source: 'local' }, silentError: true,
      })
      if (query !== scenicQuery || mapStore.pickTarget !== 'day_route') return
      nearbyScenic.value = (result?.items || []).filter(item => item.nodeType === 'SCENIC')
      nearbyScenicMessage.value = nearbyScenic.value.length ? '附近景点' : '这附近没有已收录的景点，换个位置试试。'
    } catch (error) {
      if (query === scenicQuery && mapStore.pickTarget === 'day_route') {
        nearbyScenicMessage.value = formatApiError(error, '附近景点查询失败')
      }
    }
  }

  async function buildPickedDayRoute() {
    if (buildingDayRoute.value || pickedScenic.value.length < 2) return
    const dayIndex = tripStore.activeDayIndex
    const day = tripStore.currentTrip.days.find(item => item.dayIndex === dayIndex)
    if (!day) return
    const selected = [...pickedScenic.value]
    buildingDayRoute.value = true
    try {
      if (day.nodes.some(node => node.nodeType !== 'DESTINATION')) {
        await ElMessageBox.confirm(`第 ${dayIndex} 天的游览和用餐点将替换为这次选中的景点。`,
          '生成当天新路线', { type: 'warning', confirmButtonText: '生成路线', cancelButtonText: '继续选点' })
      }
      if (!await tripStore.planSelectedScenicStops(dayIndex, selected)) {
        ElMessage.warning('行程已有新的修改，请重新生成当天路线')
        return
      }
      mapStore.setPickMode(false)
      const route = await tripStore.recalcDayByAmap(dayIndex, day.transportMode || tripStore.currentTrip.transportMode || 'transit')
      if (route?.routeSummary?.fallbackLegCount || route?.offlineDemo) ElMessage.info('景点顺序已排好，部分路段为估算')
      else ElMessage.success('当天路线已生成')
    } catch (error) {
      if (error !== 'cancel' && error !== 'close') ElMessage.warning(formatApiError(error, '当天路线生成失败'))
    } finally {
      buildingDayRoute.value = false
    }
  }

  return {
    pickedScenic, nearbyScenic, nearbyScenicMessage, buildingDayRoute,
    toggleDayRoutePick, toggleScenic, findScenicNearPick, buildPickedDayRoute,
  }
}
