<template>
  <div class="map-stage px-card">
    <!-- 顶部悬浮像素控制栏 -->
    <div class="stage-toolbar">
      <div class="toolbar-group">
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.mapMode === 'amap' ? 'px-pill-ink' : 'px-pill-white'"
          @click="mapStore.mapMode = 'amap'"
        >
          高德在线地图
        </button>
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.mapMode === 'vector' ? 'px-pill-ink' : 'px-pill-white'"
          @click="mapStore.mapMode = 'vector'"
        >
          内置行程图
        </button>
      </div>

      <div class="toolbar-group">
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.addPlacePanelOpen ? 'px-pill-sky' : 'px-pill-white'"
          @click="mapStore.openAddPlacePanel(!mapStore.addPlacePanelOpen)"
        >
          添加地点或车站
        </button>
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.pickMode ? 'px-pill-orange' : 'px-pill-white'"
          @click="togglePickMode"
        >
          在地图上加点
        </button>
        <button type="button" class="px-pill-btn tool-pill"
          :class="mapStore.pickTarget === 'day_route' ? 'px-pill-orange' : 'px-pill-white'"
          @click="toggleDayRoutePick">选景点排一天</button>
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.onlyActiveDay ? 'px-pill-sky' : 'px-pill-white'"
          @click="toggleFocusDay"
        >
          {{ mapStore.onlyActiveDay ? '查看全程' : `只看第 ${tripStore.activeDayIndex} 天` }}
        </button>
        <button
          type="button"
          class="px-pill-btn px-pill-yellow tool-pill"
          @click="downloadSvg"
        >
          下载行程图
        </button>
      </div>
    </div>

    <div v-if="mapStore.pickMode" class="pick-mode-banner" role="status">
      <span>{{ mapStore.pickTarget === 'day_route' ? '点击地图查找附近景点，可换位置继续选。'
        : mapStore.pickTarget === 'ai_origin' ? '在地图上点一下，设为第一天的出发地点。' : '在武汉范围内点一下，添加要去的地点。' }}</span>
      <button type="button" class="pick-cancel-btn" @click="mapStore.setPickMode(false)">取消选点</button>
    </div>
    <section v-if="mapStore.pickMode && mapStore.pickTarget === 'day_route'" class="day-route-picker" aria-label="地图选景点">
      <div aria-live="polite">{{ nearbyScenicMessage }}</div>
      <ul v-if="nearbyScenic.length">
        <li v-for="poi in nearbyScenic" :key="poi.poiId">
          <button type="button" :aria-pressed="pickedScenic.some(item => item.poiId === poi.poiId)"
            :disabled="buildingDayRoute" @click="toggleScenic(poi)">{{ poi.name }} · {{ poi.distance }} 米</button>
        </li>
      </ul>
      <div v-if="pickedScenic.length">
        已选 {{ pickedScenic.length }} 处
        <button v-for="poi in pickedScenic" :key="poi.poiId" type="button" :disabled="buildingDayRoute"
          @click="toggleScenic(poi)">移除 {{ poi.name }}</button>
      </div>
      <button type="button" :disabled="pickedScenic.length < 2 || buildingDayRoute"
        @click="buildPickedDayRoute">生成第 {{ tripStore.activeDayIndex }} 天路线</button>
    </section>

    <div class="map-viewport-body">
      <AddPlacePopover
        v-if="mapStore.addPlacePanelOpen && !mapStore.pickMode"
        :js-key="jsKey"
        :security-code="securityCode"
        @close="mapStore.openAddPlacePanel(false)"
      />

      <!-- 模式 A：高德在线地图（带离线无 Key 互动兜底示意） -->
      <div v-show="mapStore.mapMode === 'amap'" class="map-canvas-wrap">
        <div v-if="canLoadAmap && !amapError" ref="amapRef" class="amap-real-box"></div>
        <div v-else class="svg-preview-box">
          <div class="amap-key-pill">
            <span>{{ amapNotice }} · 当前显示内置路线，非高德底图</span>
            <button v-if="canLoadAmap" type="button" class="retry-amap-btn" @click="retryAmap">重试加载</button>
          </div>
          <VectorViewport
            v-if="mapStore.mapMode === 'amap'"
            :svg="previewSvg"
            :scope-revision="viewRevision"
            :picking="mapStore.pickMode"
            @select-node="tripStore.selectNode"
            @pick-point="onVectorPickPoint"
          />
        </div>
        <span v-if="canLoadAmap && !amapError && !amapReady" class="amap-key-pill">正在加载高德底图…</span>
      </div>

      <!-- 模式 B：内置矢量地图成图 -->
      <div v-show="mapStore.mapMode === 'vector'" class="svg-preview-box">
        <VectorViewport
          v-if="mapStore.mapMode === 'vector'"
          :svg="previewSvg"
          :scope-revision="viewRevision"
          :picking="mapStore.pickMode"
          @select-node="tripStore.selectNode"
          @pick-point="onVectorPickPoint"
        />
      </div>
    </div>
    <div v-if="mapStore.mapMode === 'vector' || !canLoadAmap || amapError" class="atlas-legend">
      <div class="atlas-caption"><strong>武汉行程示意图</strong><span>仅供查看行程，不用于导航</span></div>
      <div class="atlas-route-key">
        <span><i aria-hidden="true"></i>高德路线</span>
        <span><i class="atlas-dashed" aria-hidden="true"></i>估算连线</span>
      </div>
      <label v-if="atlasStops.length" class="atlas-stop-picker">
        <span>在图上找站点</span>
        <select :value="tripStore.selectedKey || ''" @change="selectAtlasStop($event.target.value)">
          <option value="">选择站点</option>
          <option v-for="stop in atlasStops" :key="stop.key" :value="stop.key">{{ stop.label }}</option>
        </select>
      </label>
    </div>

    <!-- 底部选中景点像素详情浮窗（含高德 1km 周边酒店） -->
    <div v-if="selectedNodeInfo" class="node-detail-float px-card-sm px-scroll">
      <div class="detail-head">
        <div class="detail-title-row">
          <span
            class="detail-day-tag"
            :style="{ backgroundColor: selectedNodeInfo.dayColor }"
          >
            D{{ selectedNodeInfo.dayIndex }}-{{ selectedNodeInfo.order }}
          </span>
          <span
            v-if="selectedTypeBadge"
            class="detail-type-pill"
            :style="{
              backgroundColor: selectedTypeBadge.bg,
              borderColor: selectedTypeBadge.border,
              color: selectedTypeBadge.text,
            }"
          >{{ selectedTypeBadge.icon }} {{ selectedTypeBadge.label }}</span>
          <strong>{{ selectedNodeInfo.node.name }}</strong>
        </div>
        <button type="button" class="close-x" @click="tripStore.selectedKey = ''">收起</button>
      </div>
      <div class="detail-meta">
        <span v-if="!NON_TICKET_NODE_TYPES.includes(String(selectedNodeInfo.node.nodeType || '').toUpperCase())">门票：{{ ticketLabel(selectedNodeInfo.node, selectedFacts) }}</span>
        <span v-if="selectedNodeInfo.node.nodeType !== 'DESTINATION' && (selectedNodeInfo.node.visitDurationMin ?? 90) > 0">时长：{{ selectedNodeInfo.node.visitDurationMin ?? 90 }} 分钟</span>
        <span v-if="selectedTransit" class="detail-transit-badge">
          🚇 {{ selectedTransit.linesText || '公交/地铁' }}<template v-if="selectedTransit.walkText"> · {{ selectedTransit.walkText }}</template><template v-if="selectedTransit.fareText"> · {{ selectedTransit.fareText }}</template>
        </span>
      </div>
      <div v-if="selectedNodeInfo.node.specialtyDishes" class="detail-specialty">
        特色推荐：{{ selectedNodeInfo.node.specialtyDishes }}
      </div>
      <div v-if="selectedFacts" class="detail-meta">
        <span v-if="selectedFacts.access">
          建议入口：{{ selectedFacts.access.label }}
        </span>
        <span v-if="selectedNodeInfo.node.nodeType === 'SCENIC'">{{ reservationLabel(selectedFacts.reservation) }}</span>
        <span v-if="selectedFacts.ticket?.note">{{ selectedFacts.ticket.note }}</span>
        <span v-if="selectedFacts.reservation?.note">{{ selectedFacts.reservation.note }}</span>
        <details v-if="selectedSources.length" class="place-sources">
          <summary>查看信息来源</summary>
          <ul>
            <li v-for="source in selectedSources" :key="source.url">
              <a :href="source.url" target="_blank" rel="noopener">{{ source.title }}</a>
              <small v-if="source.checkedOn">{{ source.checkedOn }} 核对</small>
            </li>
          </ul>
        </details>
      </div>
      <p v-if="selectedNodeInfo.node.guideText" class="detail-guide">{{ selectedNodeInfo.node.guideText }}</p>
      <div class="detail-links">
        <a
          v-if="selectedNavigation"
          :href="selectedNavigation"
          target="_blank"
          rel="noopener"
          class="px-pill-btn px-pill-sky mini-link-btn"
        >
          高德地图直连导航 ↗
        </a>
        <a
          v-for="lnk in selectedNodeLinks"
          :key="`${lnk.platform}-${lnk.url}`"
          :href="lnk.url"
          target="_blank"
          rel="noopener"
          class="px-pill-btn px-pill-yellow mini-link-btn"
        >
          {{ lnk.platform }} ↗
        </a>
        <button
          v-if="selectedNodeInfo.node.miniProgramName"
          type="button"
          class="px-pill-btn px-pill-white mini-link-btn"
          @click="copyMiniProgram(selectedNodeInfo.node.miniProgramName)"
        >
          复制小程序：{{ selectedNodeInfo.node.miniProgramName }}
        </button>
      </div>

      <!-- 周围 1km 周边扩展检索区（酒店 / 地铁公交站 / 美食） -->
      <div class="nearby-hotels-box" :style="{ '--nearby-accent': activeCategoryMeta.color }">
        <div class="nearby-head">
          <div class="nearby-tabs-row" role="tablist" aria-label="周边设施检索类别">
            <button
              v-for="cat in nearbyTabList"
              :key="cat.key"
              type="button"
              role="tab"
              :aria-selected="mapStore.nearbyCategory === cat.key"
              class="nearby-tab-btn"
              :class="{ active: mapStore.nearbyCategory === cat.key }"
              :style="mapStore.nearbyCategory === cat.key ? { backgroundColor: cat.color, color: '#FFFFFF' } : {}"
              @click="switchNearbyCategory(cat.key)"
            >
              {{ cat.icon }} {{ cat.label }}
            </button>
            <span v-if="nearbyStatus === 'ok'" class="nearby-count-badge" :style="{ backgroundColor: activeCategoryMeta.color }">
              {{ nearbyItems.length }} {{ activeCategoryMeta.unit }}
            </span>
          </div>
          <div class="nearby-head-actions">
            <a
              v-if="selectedAmapNearbySearchUrl"
              :href="selectedAmapNearbySearchUrl"
              target="_blank"
              rel="noopener"
              class="nearby-action-link"
            >
              在高德查看 ↗
            </a>
            <button
              type="button"
              class="nearby-action-btn"
              :disabled="nearbyLoading"
              @click="refreshNearby(true)"
            >
              {{ nearbyLoading ? '检索中...' : '重新检索' }}
            </button>
            <button
              type="button"
              class="nearby-action-btn"
              @click="nearbyExpanded = !nearbyExpanded"
            >
              {{ nearbyExpanded ? '折叠' : '展开' }}
            </button>
          </div>
        </div>

        <div v-if="nearbyExpanded" class="nearby-body">
          <label v-if="['hotel', 'food'].includes(mapStore.nearbyCategory)" class="nearby-target-day">
            {{ mapStore.nearbyCategory === 'hotel' ? '入住晚次' : '安排日期' }}
            <select v-model.number="nearbyTargetDay" aria-label="附近地点添加日期">
              <option v-for="day in tripStore.currentTrip.days" :key="day.dayIndex" :value="day.dayIndex">
                第 {{ day.dayIndex }} {{ mapStore.nearbyCategory === 'hotel' ? '晚' : '天' }} {{ day.date || '' }}
              </option>
            </select>
          </label>
          <div v-if="nearbyLoading" class="nearby-state-msg">
            正在查找 1 公里内的{{ activeCategoryMeta.label }}…
          </div>
          <div v-else-if="nearbyStatus === 'ok' && nearbyItems.length" class="hotel-grid">
            <div
              v-for="item in nearbyItems"
              :key="item.poiId"
              class="hotel-card"
              :class="{ 'is-highlighted': activeNearbyId === item.poiId }"
              @click="activeNearbyId = item.poiId"
            >
              <div class="hotel-card-top">
                <strong class="hotel-name" :title="item.name">{{ item.name }}</strong>
                <span class="hotel-dist-pill">{{ item.distanceText }}</span>
              </div>
              <div class="hotel-meta-line">
                <span>{{ item.typeLabel }}</span>
                <span v-if="item.rating" class="hotel-rating">★ {{ item.rating }}</span>
                <span v-if="item.cost" class="hotel-cost">
                  {{ mapStore.nearbyCategory === 'hotel' ? `参考 ¥${item.cost}/晚` : `人均 ¥${item.cost}` }}
                </span>
              </div>
              <div class="hotel-addr" :title="item.address">{{ item.address }}</div>
              <div class="hotel-actions">
                <button type="button" class="hotel-add-btn" @click.stop="handleAddNearbyItem(item)">
                  {{ activeCategoryMeta.addBtnLabel }}
                </button>
                <a :href="item.navUri" target="_blank" rel="noopener" @click.stop>导航 ↗</a>
                <a v-if="item.ctripUrl" :href="item.ctripUrl" target="_blank" rel="noopener" @click.stop>携程 ↗</a>
                <a v-if="item.meituanUrl" :href="item.meituanUrl" target="_blank" rel="noopener" @click.stop>美团 ↗</a>
              </div>
            </div>
          </div>
          <div v-else class="nearby-fallback-wrap">
            <div class="nearby-state-msg">
              <span>{{ nearbyMessage || `暂未加载附近${activeCategoryMeta.label}信息` }}</span>
              <div class="nearby-fallback-actions">
                <a
                  v-if="selectedAmapNearbySearchUrl"
                  :href="selectedAmapNearbySearchUrl"
                  target="_blank"
                  rel="noopener"
                  class="nearby-action-link"
                >
                  在高德地图查看周边 1km {{ activeCategoryMeta.label }} ↗
                </a>
                <button type="button" class="nearby-action-btn" @click="refreshNearby(true)">
                  重试
                </button>
              </div>
            </div>

            <div v-if="mapStore.nearbyCategory === 'transit' && builtinTransitRefs.length" class="builtin-transit-block">
              <div class="builtin-ref-title">
                内置武汉地铁 / 枢纽参考（直线距离）
              </div>
              <div class="hotel-grid">
                <div
                  v-for="hub in builtinTransitRefs"
                  :key="hub.poiId"
                  class="hotel-card builtin-transit-card"
                >
                  <div class="hotel-card-top">
                    <strong class="hotel-name" :title="hub.name">{{ hub.name }}</strong>
                    <span class="builtin-tag">内置参考</span>
                    <span class="hotel-dist-pill">{{ hub.distanceText }}</span>
                  </div>
                  <div class="hotel-meta-line">
                    <span>{{ hub.lines }}</span>
                  </div>
                  <div class="hotel-addr" :title="hub.address">{{ hub.address }}</div>
                  <div class="hotel-actions">
                    <button type="button" class="hotel-add-btn" @click.stop="handleAddNearbyItem(hub)">
                      + 加入行程
                    </button>
                    <a :href="hub.navUri" target="_blank" rel="noopener" @click.stop>导航 ↗</a>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AMapLoader from '@amap/amap-jsapi-loader'
import { useMapStore } from '../../stores/mapStore'
import { useTripStore } from '../../stores/tripStore'
import { buildWuhanMapSvg, DAY_PALETTE, inWuhanBounds, nodePosition, unprojectVectorPoint } from '../../data/wuhanScenicCards'
import { formatTransitRoute, getTripOrigin } from '../../data/tripEdits'

const emit = defineEmits(['show-lodging'])
import {
  NEARBY_CATEGORIES,
  buildAmapNearbySearchUri,
  reverseGeocodeByAmap,
  searchNearbyPlacesByAmap,
} from '../../data/nearbyHotels'
import { findNearestBuiltinTransit, getNodeTypeMeta } from '../../data/wuhanPlaces'
import AddPlacePopover from './AddPlacePopover.vue'
import VectorViewport from './VectorViewport.vue'
import { entranceNavUri, evidenceLink, reservationLabel, ticketLabel } from '../../data/poiFacts'
import { NON_TICKET_NODE_TYPES } from '../../data/wuhanPlaces'
import { mapLoadMessage } from '../../data/serviceFailure'
import http, { formatApiError } from '../../api/http'

const amapRef = ref(null)
const mapStore = useMapStore()
const tripStore = useTripStore()

const configValue = (value) => /^(your_|replace_)/i.test(value?.trim() || '') ? '' : value?.trim() || ''
const jsKey = configValue(import.meta.env.VITE_AMAP_JS_KEY)
const securityCode = configValue(import.meta.env.VITE_AMAP_SECURITY_CODE)
const canLoadAmap = Boolean(jsKey && securityCode)
const amapReady = ref(false)
const amapError = ref('')
const amapNotice = computed(() => amapError.value || '高德地图暂不可用')
let initPending = false
let disposed = false
let loadTimer
let loadAttempt = 0
let pendingSdkScript = null

const focusDayParam = computed(() => (mapStore.onlyActiveDay ? tripStore.activeDayIndex : null))
const viewRevision = ref(0)
watch([focusDayParam, () => tripStore.currentTrip, () => mapStore.focusedStation], () => { viewRevision.value++ })

const previewSvg = computed(() =>
  buildWuhanMapSvg(tripStore.currentTrip, {
    showMapKey: false,
    mode: 'vector',
    focusDayIndex: focusDayParam.value,
    selectedKey: tripStore.selectedKey,
    pendingPick: mapStore.pendingPick || mapStore.focusedStation,
  })
)
const atlasStops = computed(() => (tripStore.currentTrip.days || [])
  .filter((day) => !mapStore.onlyActiveDay || day.dayIndex === tripStore.activeDayIndex)
  .flatMap((day) => (day.nodes || []).flatMap((node, index) => nodePosition(node) ? [{
    key: `${day.dayIndex}-${index + 1}`,
    label: `第 ${day.dayIndex} 天 · 第 ${index + 1} 站 · ${node.name}`,
  }] : [])))

function selectAtlasStop(key) {
  if (!key) { tripStore.selectedKey = ''; return }
  const [day, stop] = key.split('-').map(Number)
  tripStore.selectNode(day, stop)
}

const selectedNodeInfo = computed(() => {
  if (!tripStore.selectedKey) return null
  const [dStr, oStr] = tripStore.selectedKey.split('-')
  const dIdx = Number(dStr)
  const order = Number(oStr)
  const dayPos = (tripStore.currentTrip.days || []).findIndex((d) => d.dayIndex === dIdx)
  if (dayPos < 0) return null
  const day = tripStore.currentTrip.days[dayPos]
  const node = day.nodes?.[order - 1]
  if (!node) return null
  return {
    dayIndex: dIdx,
    order,
    dayColor: day.dayColor || DAY_PALETTE[dayPos % DAY_PALETTE.length],
    position: nodePosition(node),
    node,
  }
})

const selectedTypeBadge = computed(() => {
  const node = selectedNodeInfo.value?.node
  const t = String(node?.nodeType || 'SCENIC').toUpperCase()
  if (!['ORIGIN', 'TRANSIT', 'DESTINATION', 'CUSTOM', 'HOTEL'].includes(t)) return null
  return getNodeTypeMeta(node)
})
const selectedFacts = computed(() => {
  const node = selectedNodeInfo.value?.node
  return node?.poiFacts || tripStore.catalogEntry(node)?.poiFacts
})
const selectedNavigation = computed(() => entranceNavUri(selectedFacts.value?.access) || selectedNodeInfo.value?.node.navUri)
const selectedTransit = computed(() => formatTransitRoute(selectedNodeInfo.value?.node?.nextRoute))
const selectedNodeLinks = computed(() => {
  const node = selectedNodeInfo.value?.node
  if (!node) return []
  const list = [...(node.bookingLinks || [])]
  if (node.officialUrl && !list.some((item) => item?.url === node.officialUrl || item?.platform === '官网')) {
    list.unshift({ platform: '官网', url: node.officialUrl })
  }
  return list
})
const nearbyTabList = [NEARBY_CATEGORIES.hotel, NEARBY_CATEGORIES.transit, NEARBY_CATEGORIES.food]
const activeCategoryMeta = computed(() => NEARBY_CATEGORIES[mapStore.nearbyCategory] || NEARBY_CATEGORIES.hotel)
const selectedAmapNearbySearchUrl = computed(() => {
  const pos = selectedNodeInfo.value?.position
  if (!pos) return ''
  return buildAmapNearbySearchUri(pos[0], pos[1], mapStore.nearbyCategory, selectedNodeInfo.value?.node?.name || '')
})
const builtinTransitRefs = computed(() => {
  const pos = selectedNodeInfo.value?.position
  if (!pos || mapStore.nearbyCategory !== 'transit') return []
  return findNearestBuiltinTransit(pos[0], pos[1], { maxRadius: 5000, limit: 4 })
})
const selectedSources = computed(() => {
  const sources = [selectedFacts.value?.ticket?.source, selectedFacts.value?.reservation?.source]
  const urls = new Set()
  return sources.flatMap((source) => {
    const url = evidenceLink(source?.url)
    if (!url || urls.has(url)) return []
    urls.add(url)
    return [{ ...source, url }]
  })
})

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

async function copyMiniProgram(name) {
  if (!name) return
  try {
    await navigator.clipboard?.writeText(name)
    ElMessage.success(`已复制小程序名称「${name}」，可在微信搜一搜打开`)
  } catch {
    ElMessage.info(`微信小程序：${name}`)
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

function togglePickMode() {
  mapStore.setPickMode(!mapStore.pickMode)
}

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

async function applyPickedCoordinates(lng, lat) {
  if (!inWuhanBounds(lng, lat)) {
    ElMessage.warning('落点坐标超出武汉市范围，请在武汉城区及近郊内选点')
    return
  }
  if (mapStore.pickTarget === 'day_route') {
    if (!buildingDayRoute.value) await findScenicNearPick(lng, lat)
    return
  }
  const nearest = findNearestBuiltinTransit(lng, lat, { maxRadius: 5000, limit: 1 })[0]
  const fallbackAddr = nearest
    ? `距「${nearest.name}」约 ${nearest.distanceText}`
    : `武汉市（${lng.toFixed(5)}, ${lat.toFixed(5)}）`

  if (mapStore.pickTarget === 'ai_origin') {
    mapStore.setPickMode(false)
    mapStore.setAiOriginDraft({
      name: '地图自定义起点',
      lng,
      lat,
      departureTime: '08:00',
      address: fallbackAddr,
    })
    ElMessage.success(`已选取「${lng.toFixed(4)}, ${lat.toFixed(4)}」作为 AI 规划首日出发起点`)
    if (jsKey && securityCode) {
      const geo = await reverseGeocodeByAmap({
        lng,
        lat,
        key: jsKey,
        securityCode,
        AMapInstance: mapStore.AMapRef,
      })
      if (geo && mapStore.aiOriginDraft) {
        const same =
          Math.abs(mapStore.aiOriginDraft.lng - lng) < 1e-5 &&
          Math.abs(mapStore.aiOriginDraft.lat - lat) < 1e-5
        if (same) {
          mapStore.setAiOriginDraft({
            ...mapStore.aiOriginDraft,
            name: geo.name || mapStore.aiOriginDraft.name,
            address: geo.address || mapStore.aiOriginDraft.address,
          })
        }
      }
    }
    return
  }

  mapStore.setPickMode(false)
  mapStore.openAddPlacePanel(true)
  mapStore.setPendingPick({
    lng,
    lat,
    name: '地图自定义选点',
    nodeType: 'ORIGIN',
    address: fallbackAddr,
    source: 'map_click',
  })

  if (jsKey && securityCode) {
    const geo = await reverseGeocodeByAmap({
      lng,
      lat,
      key: jsKey,
      securityCode,
      AMapInstance: mapStore.AMapRef,
    })
    if (geo && mapStore.pendingPick) {
      const stillSameCoord =
        Math.abs(mapStore.pendingPick.lng - lng) < 1e-5 &&
        Math.abs(mapStore.pendingPick.lat - lat) < 1e-5
      if (stillSameCoord) {
        mapStore.setPendingPick({
          ...mapStore.pendingPick,
          name: geo.name || mapStore.pendingPick.name,
          address: geo.address || mapStore.pendingPick.address,
        })
      }
    }
  }
}

function onVectorPickPoint(pt) {
  if (!pt) return
  const pos = unprojectVectorPoint(pt.x, pt.y, tripStore.currentTrip, {
    focusDayIndex: focusDayParam.value,
  })
  if (!pos) {
    ElMessage.warning('该点击位置超出武汉范围，请点击地图有效区域')
    return
  }
  void applyPickedCoordinates(pos.lng, pos.lat)
}

function onStageKeyDown(e) {
  if (e.key === 'Escape' && mapStore.pickMode) {
    mapStore.setPickMode(false)
  }
}

onMounted(() => {
  window.addEventListener('keydown', onStageKeyDown)
})

function toggleFocusDay() {
  mapStore.onlyActiveDay = !mapStore.onlyActiveDay
  mapStore.renderDaysOnAmap(
    tripStore.currentTrip.days,
    (d, s) => tripStore.selectNode(d, s),
    tripStore.activeDayIndex,
    getTripOrigin(tripStore.currentTrip)
  )
}

function downloadSvg() {
  const raw = buildWuhanMapSvg(tripStore.currentTrip, {
    mode: 'vector',
    focusDayIndex: focusDayParam.value,
    selectedKey: tripStore.selectedKey,
  })
  const blob = new Blob([raw], { type: 'image/svg+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${tripStore.currentTrip.title || 'wuhan-route'}.svg`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function isCurrentAttempt(attempt) {
  return !disposed && attempt === loadAttempt
}

function failAmap(attempt, message) {
  if (!isCurrentAttempt(attempt)) return
  // Ignore a late result or error from the attempt we are abandoning.
  loadAttempt++
  clearTimeout(loadTimer)
  initPending = false
  amapReady.value = false
  amapError.value = message
  mapStore.destroyMap()
}

function resetFailedSdk() {
  pendingSdkScript?.remove()
  pendingSdkScript = null
  AMapLoader.reset()
}

async function initAmap() {
  if (mapStore.mapMode !== 'amap' || !canLoadAmap || amapError.value) return
  await nextTick()
  if (!amapRef.value || disposed) return
  if (mapStore.mapInstance) {
    mapStore.mapInstance.resize?.()
    if (amapReady.value) {
      mapStore.renderDaysOnAmap(
        tripStore.currentTrip.days,
        (d, s) => tripStore.selectNode(d, s),
        tripStore.activeDayIndex,
        getTripOrigin(tripStore.currentTrip)
      )
    }
    return
  }
  if (initPending) return
  initPending = true
  const attempt = ++loadAttempt
  clearTimeout(loadTimer)
  if (navigator.onLine === false) {
    failAmap(attempt, '浏览器已离线，联网后可重试高德底图')
    return
  }
  loadTimer = setTimeout(() => failAmap(attempt, '高德底图加载超时，可尝试重新加载'), 15000)
  try {
    window._AMapSecurityConfig = { securityJsCode: securityCode }
    const existingScripts = new Set(document.scripts)
    const loading = AMapLoader.load({ key: jsKey, version: '2.0', plugins: ['AMap.PlaceSearch', 'AMap.Geocoder'] })
    pendingSdkScript = [...document.scripts].find((script) =>
      !existingScripts.has(script) && script.src.startsWith('https://webapi.amap.com/maps?')
    ) || null
    const AMap = await loading
    if (!isCurrentAttempt(attempt) || !amapRef.value) return
    pendingSdkScript = null
    const baseLayer = AMap.createDefaultLayer()
    const map = new AMap.Map(amapRef.value, {
      viewMode: '2D',
      zoom: 12,
      center: [114.305393, 30.593099],
      mapStyle: 'amap://styles/normal',
      layers: [baseLayer],
    })
    mapStore.initMap(AMap, map)
    map.on('click', (evt) => {
      if (!mapStore.pickMode || !evt?.lnglat) return
      const lng = Number(evt.lnglat.getLng())
      const lat = Number(evt.lnglat.getLat())
      void applyPickedCoordinates(lng, lat)
    })
    map.on('error', (error) => failAmap(attempt, mapLoadMessage(error, navigator.onLine)))
    map.on('complete', () => {
      if (!isCurrentAttempt(attempt)) return
      clearTimeout(loadTimer)
      amapReady.value = true
      mapStore.renderDaysOnAmap(tripStore.currentTrip.days, (d, s) => tripStore.selectNode(d, s),
        tripStore.activeDayIndex, getTripOrigin(tripStore.currentTrip))
      mapStore.syncPendingPickOnAmap()
      syncNearbyOverlaysOnAmap()
    })
  } catch (error) {
    failAmap(attempt, mapLoadMessage(error, navigator.onLine))
  } finally {
    if (isCurrentAttempt(attempt)) initPending = false
  }
}

function retryAmap() {
  clearTimeout(loadTimer)
  // The SDK loader caches a failed state. Reset it before requesting the script again.
  resetFailedSdk()
  amapError.value = ''
  amapReady.value = false
  initPending = false
  mapStore.destroyMap()
  initAmap()
}

watch(() => mapStore.mapMode, (mode) => {
  if (mode === 'amap') initAmap()
}, { immediate: true, flush: 'post' })

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onStageKeyDown)
  disposed = true
  loadAttempt++
  clearTimeout(loadTimer)
  if (pendingSdkScript || amapError.value) resetFailedSdk()
  mapStore.destroyMap()
})

watch(() => mapStore.pickMode, (picking) => {
  const map = mapStore.mapInstance
  if (map?.setDefaultCursor) {
    map.setDefaultCursor(picking ? 'crosshair' : 'default')
  }
})

watch(
  [() => tripStore.currentTrip.days, () => tripStore.activeDayIndex, () => getTripOrigin(tripStore.currentTrip)],
  ([days, activeDay, tripOrigin]) => {
    if (amapReady.value && mapStore.mapMode === 'amap') {
      mapStore.renderDaysOnAmap(days, (d, s) => tripStore.selectNode(d, s), activeDay, tripOrigin)
    }
  },
  { deep: true }
)
</script>

<style scoped>
.map-stage {
  width: 100%;
  height: 100%;
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.stage-toolbar {
  padding: 7px 12px;
  border-bottom: 1px solid #c6d7cb;
  background: #f7faf5;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  z-index: 10;
}

.toolbar-group {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.tool-pill {
  padding: 4px 10px;
  min-height: 31px;
  font-size: 13px;
  border: 1px solid #9bb5a8;
  border-radius: 9px;
}

.tool-pill.px-pill-ink { background: #214d43; border-color: #214d43; }
.tool-pill.px-pill-sky { background: #e1eee4; border-color: #91ae9d; }
.tool-pill.px-pill-yellow { background: #f8e6bf; border-color: #d7b67a; }
.tool-pill:hover:not(:disabled) { transform: none; box-shadow: 0 2px 6px #214d432a; }

.map-viewport-body {
  flex: 1 1 240px;
  min-height: 240px;
  position: relative;
  display: flex;
  flex-direction: column;
}

.map-canvas-wrap,
.svg-preview-box {
  flex: 1;
  min-height: 0;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #F4F9FF;
}

.atlas-legend {
  flex: none;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 5px 14px;
  padding: 6px 12px;
  color: #24483e;
  background: #f7faf5;
  border-top: 1px solid #c6d7cb;
  font-size: 13px;
  font-weight: 650;
}
.atlas-caption, .atlas-route-key { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 10px; }
.atlas-caption strong { font-size: 0.95rem; color: #173e35; }
.atlas-caption span { font-weight: 400; }
.atlas-stop-picker { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; min-width: 0; }
.atlas-stop-picker select { min-width: 0; max-width: 100%; min-height: 30px; padding: 3px 8px; border: 1px solid #91ae9d; border-radius: 8px; color: #173e35; background: #fff; font-size: 13px; }
.place-sources { max-width: 100%; min-width: 0; }
.place-sources summary { color: #245780; cursor: pointer; }
.place-sources ul { margin: 6px 0 0; padding-inline-start: 20px; overflow-wrap: anywhere; }
.place-sources small { display: block; color: var(--muted); }
@media (max-width: 620px) {
  .atlas-stop-picker { width: 100%; }
  .atlas-stop-picker select { flex: 1 1 150px; }
}
.atlas-legend span { display: inline-flex; gap: 4px; align-items: center; }
.atlas-legend i { width: 15px; border-top: 2px solid #467fb3; }
.atlas-legend i.atlas-dashed { border-top-style: dashed; }

.amap-real-box {
  width: 100%;
  height: 100%;
}

.amap-key-pill {
  position: absolute;
  top: 10px;
  left: 12px;
  z-index: 5;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: rgba(255, 255, 255, 0.92);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  padding: 4px 10px;
  font-size: var(--text-detail);
  font-weight: 600;
  color: var(--ink);
}

.retry-amap-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--sun);
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 2px 9px;
  cursor: pointer;
}

.node-detail-float {
  position: relative;
  flex: 0 1 auto;
  margin: 6px 12px 10px;
  max-height: 40%;
  overflow: auto;
  z-index: 20;
  padding: 10px 14px 14px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.detail-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 17px;
}

.detail-day-tag {
  font-size: var(--text-detail);
  padding: 3px 9px;
  border-radius: 9999px;
  border: 2px solid var(--ink);
  color: var(--ink);
}

.close-x {
  background: var(--bg);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  padding: 3px 12px;
  font-size: var(--text-detail);
  font-weight: 700;
  cursor: pointer;
}

.detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: var(--text-detail);
  color: var(--muted);
}

.detail-transit-badge {
  padding: 2px 9px;
  border-radius: 9999px;
  border: 1.5px solid #5B9BEA;
  background: #EEF6FF;
  color: #10223F;
  font-weight: 700;
}

.detail-specialty {
  padding: 5px 10px;
  border-radius: 10px;
  background: #FFF2E8;
  border: 1.5px solid #FF8A3D;
  color: #8F3300;
  font-size: var(--text-detail);
  font-weight: 700;
}

.detail-guide {
  margin: 0;
  padding: 8px 12px;
  background: #FFFBE6;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  font-size: var(--text-detail);
  line-height: 1.5;
}

.detail-links {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.mini-link-btn {
  padding: 5px 13px;
  font-size: var(--text-detail);
  border-width: 2px;
  text-decoration: none;
}

/* 周围 1km 酒店面板 */
.nearby-hotels-box {
  margin-top: 2px;
  padding: 10px 12px;
  border: 2px solid var(--ink);
  border-radius: 14px;
  background: #F9F7FF;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.nearby-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.nearby-title-group {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14.5px;
  color: var(--ink);
}

.nearby-count-badge {
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 9999px;
  background: #7C5CFC;
  color: #FFFFFF;
}

.nearby-head-actions,
.nearby-fallback-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.nearby-action-link {
  color: #2E7EE6;
  font-size: var(--text-detail);
  font-weight: 700;
  text-decoration: none;
}

.nearby-action-link:hover {
  text-decoration: underline;
}

.nearby-action-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 3px 10px;
  cursor: pointer;
}

.nearby-action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.nearby-state-msg {
  font-size: var(--text-detail);
  color: var(--muted);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.hotel-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
  gap: 8px;
}

.hotel-card {
  background: #FFFFFF;
  border: 1.5px solid var(--ink);
  border-radius: 12px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  cursor: pointer;
}

.hotel-card.is-highlighted {
  border-color: #7C5CFC;
  box-shadow: 0 0 0 2px rgba(124, 92, 252, 0.25);
}

.hotel-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.hotel-name {
  font-size: 14px;
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hotel-dist-pill {
  flex-shrink: 0;
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 9999px;
  background: #EEF6FF;
  border: 1px solid #5B9BEA;
  color: #10223F;
}

.hotel-meta-line {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: var(--text-detail);
  color: var(--muted);
}

.hotel-rating {
  color: #D97706;
  font-weight: 700;
}

.hotel-cost {
  color: #166534;
  font-weight: 700;
}

.hotel-addr {
  font-size: var(--text-detail);
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hotel-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
  font-size: var(--text-detail);
}

.hotel-add-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--sun);
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 2px 9px;
  cursor: pointer;
}

.hotel-actions a {
  color: #2E7EE6;
  font-weight: 700;
  text-decoration: none;
}

.hotel-actions a:hover {
  text-decoration: underline;
}

.pick-mode-banner {
  flex-shrink: 0;
  padding: 7px 14px;
  background: #FFF2E8;
  border-bottom: 2px solid var(--ink);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-detail);
  font-weight: 800;
  color: #8F3300;
}

.day-route-picker { flex: none; max-height: 10rem; overflow: auto; padding: 8px 14px; background: #fff; }
.day-route-picker ul { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0; padding: 0; list-style: none; }
.day-route-picker button { margin: 2px 4px 2px 0; }
.day-route-picker button[aria-pressed="true"] { background: #cff1e5; }
.nearby-target-day { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }

.pick-cancel-btn {
  border: 2px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 2px 10px;
  cursor: pointer;
}

.detail-type-pill {
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 2px 8px;
  border-radius: 9999px;
  border: 1.5px solid;
}

.nearby-tabs-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.nearby-tab-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 3px 11px;
  cursor: pointer;
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}

.nearby-tab-btn.active {
  box-shadow: 2px 2px 0 var(--ink);
}

.nearby-fallback-wrap {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.builtin-transit-block {
  border-top: 1.5px dashed rgba(16, 34, 63, 0.2);
  padding-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.builtin-ref-title {
  font-size: var(--text-detail);
  font-weight: 800;
  color: #0C4A6E;
}

.builtin-transit-card {
  background: #F4FBFF;
  border-color: #0284C7;
}

.builtin-tag {
  flex-shrink: 0;
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 1px 6px;
  border-radius: 9999px;
  background: #E6F6FE;
  border: 1px solid #0284C7;
  color: #0C4A6E;
}
</style>
