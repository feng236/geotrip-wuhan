import { onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { NEARBY_CATEGORIES, searchNearbyPlacesByAmap } from '../../api/nearbyPlaces'

export function useNearbyPlaces({ mapStore, tripStore, selectedNodeInfo, activeCategoryMeta, amapReady,
  jsKey, securityCode, emit }) {
  let disposed = false
  onBeforeUnmount(() => { disposed = true })

  const nearbyLoading = ref(false)
  const nearbyStatus = ref('idle')
  const nearbyMessage = ref('')
  const nearbyItems = ref([])
  const nearbyExpanded = ref(true)
  const activeNearbyId = ref('')
  let nearbyReqSeq = 0

  function syncNearbyOverlaysOnAmap() {
    if (!amapReady.value || mapStore.mapMode !== 'amap') return
    const pos = selectedNodeInfo.value?.position
    if (pos && nearbyItems.value.length) {
      const meta = activeCategoryMeta.value
      mapStore.renderNearbyPlacesOnAmap(pos, nearbyItems.value, meta, (item) => {
        activeNearbyId.value = item.poiId
        nearbyExpanded.value = true
        ElMessage.info(`${meta.label}：${item.name}（${item.distanceText}）`)
      })
    } else {
      mapStore.clearNearbyHotelsOnAmap()
    }
  }

  async function fetchNearbyPlaces(info, category = mapStore.nearbyCategory, force = false) {
    const seq = ++nearbyReqSeq
    activeNearbyId.value = ''
    const meta = NEARBY_CATEGORIES[category] || NEARBY_CATEGORIES.hotel
    if (!info?.position) {
      nearbyLoading.value = false
      nearbyStatus.value = 'invalid'
      nearbyMessage.value = `暂时找不到这个地点的位置，无法查看周边${meta.label}`
      nearbyItems.value = []
      mapStore.clearNearbyHotelsOnAmap()
      return
    }
    nearbyLoading.value = true
    nearbyStatus.value = 'loading'
    nearbyMessage.value = ''
    const [lng, lat] = info.position
    const res = await searchNearbyPlacesByAmap({
      lng,
      lat,
      category: meta.key,
      radius: meta.radius,
      key: jsKey,
      securityCode,
      AMapInstance: mapStore.AMapRef,
      force,
    })
    if (disposed || seq !== nearbyReqSeq) return
    nearbyLoading.value = false
    nearbyStatus.value = res.status
    nearbyMessage.value = res.message || ''
    nearbyItems.value = res.items || []
    syncNearbyOverlaysOnAmap()
  }

  function switchNearbyCategory(catKey) {
    nearbyExpanded.value = true
    if (mapStore.nearbyCategory !== catKey) {
      mapStore.nearbyCategory = catKey
      return
    }
    if (selectedNodeInfo.value && nearbyStatus.value === 'idle') {
      void fetchNearbyPlaces(selectedNodeInfo.value, catKey, false)
    }
  }

  function refreshNearby(force = true) {
    if (!selectedNodeInfo.value) return
    nearbyExpanded.value = true
    void fetchNearbyPlaces(selectedNodeInfo.value, mapStore.nearbyCategory, force)
  }

  const nearbyTargetDay = ref(tripStore.activeDayIndex)
  watch(() => tripStore.activeDayIndex, index => { nearbyTargetDay.value = index })
  watch(() => tripStore.currentTrip, () => { nearbyTargetDay.value = tripStore.activeDayIndex })

  function handleAddNearbyItem(item) {
    const cat = mapStore.nearbyCategory
    const dayIdx = ['hotel', 'food'].includes(cat) ? nearbyTargetDay.value : tripStore.activeDayIndex
    if (cat === 'hotel') {
      const res = tripStore.addHotelToDay(dayIdx, item)
      if (res?.duplicate) {
        ElMessage.info(`「${item.name}」已在第 ${dayIdx} 晚的住宿安排中`)
        emit('show-lodging', dayIdx)
      } else if (res?.added) {
        emit('show-lodging', dayIdx)
      }
      return
    }
    const nodeType = item.nodeType || activeCategoryMeta.value.nodeType
    const res = tripStore.addPlaceToDay(dayIdx, { ...item, nodeType }, { position: 'end' })
    if (res?.duplicate) {
      ElMessage.info(`「${item.name}」已在 Day ${dayIdx} 行程中`)
    } else if (res?.reference) {
      ElMessage.success(`已将「${item.name}」记为交通参考，不占游览时间`)
    } else if (res?.added) {
      ElMessage.success(`已将「${item.name}」加入 Day ${dayIdx} 行程`)
    }
  }

  watch(
    () => {
      const info = selectedNodeInfo.value
      if (!info) return ''
      return `${info.dayIndex}-${info.order}:${info.node?.poiId || info.node?.name || ''}:${info.position?.join(',') || ''}:${info.node?.nodeType || ''}:${mapStore.nearbyCategory}`
    },
    (sig) => {
      if (!sig) {
        nearbyReqSeq++
        nearbyLoading.value = false
        nearbyStatus.value = 'idle'
        nearbyMessage.value = ''
        nearbyItems.value = []
        activeNearbyId.value = ''
        mapStore.clearNearbyHotelsOnAmap()
        return
      }
      const info = selectedNodeInfo.value
      nearbyExpanded.value = info?.node?.nodeType !== 'HOTEL' || mapStore.nearbyCategory !== 'hotel'
      void fetchNearbyPlaces(info, mapStore.nearbyCategory, false)
    },
    { immediate: true }
  )

  return {
    nearbyLoading, nearbyStatus, nearbyMessage, nearbyItems, nearbyExpanded,
    activeNearbyId, syncNearbyOverlaysOnAmap, switchNearbyCategory, refreshNearby,
    nearbyTargetDay, handleAddNearbyItem,
  }
}
