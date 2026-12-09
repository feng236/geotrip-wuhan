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
          + 点位/车站
        </button>
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.pickMode ? 'px-pill-orange' : 'px-pill-white'"
          @click="togglePickMode"
        >
          🎯 地图选点
        </button>
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.onlyActiveDay ? 'px-pill-sky' : 'px-pill-white'"
          @click="toggleFocusDay"
        >
          {{ mapStore.onlyActiveDay ? '全程路线' : `Day ${tripStore.activeDayIndex}` }}
        </button>
        <button
          type="button"
          class="px-pill-btn px-pill-yellow tool-pill"
          @click="downloadSvg"
        >
          导出 SVG
        </button>
      </div>
    </div>

    <div v-if="mapStore.pickMode" class="pick-mode-banner">
      <span>{{ mapStore.pickTarget === 'ai_origin' ? '🎯 选点模式：请点击地图选取 AI 规划的首日出发起点' : '🎯 选点模式：请点击地图任意位置落点（自动限定武汉范围）' }}</span>
      <button type="button" class="pick-cancel-btn" @click="mapStore.setPickMode(false)">取消选点</button>
    </div>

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
      <span>离线示意 · 不作街道导航</span>
      <span><i aria-hidden="true"></i>高德算路</span>
      <span><i class="atlas-dashed" aria-hidden="true"></i>估算连线</span>
    </div>

    <!-- 底部选中景点像素详情浮窗（含高德 1km 周边酒店） -->
    <div v-if="selectedNodeInfo" class="node-detail-float px-card-sm px-scroll">
      <div class="detail-head">
        <div class="detail-title-row">
          <span
            class="px-mono detail-day-tag"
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
        <span>坐标：{{ selectedNodeInfo.position ? `${selectedNodeInfo.position[0]}, ${selectedNodeInfo.position[1]}` : '待补充' }}</span>
        <span>{{ ['ORIGIN', 'TRANSIT'].includes(String(selectedNodeInfo.node.nodeType || '').toUpperCase()) ? '类型' : '门票' }}：{{ ticketLabel(selectedNodeInfo.node, selectedFacts) }}</span>
        <span>时长：{{ selectedNodeInfo.node.visitDurationMin || 90 }} 分钟</span>
        <span v-if="selectedTransit" class="detail-transit-badge">
          🚇 {{ selectedTransit.linesText || '公交/地铁' }}<template v-if="selectedTransit.walkText"> · {{ selectedTransit.walkText }}</template><template v-if="selectedTransit.fareText"> · {{ selectedTransit.fareText }}</template>
        </span>
      </div>
      <div v-if="selectedNodeInfo.node.specialtyDishes" class="detail-specialty">
        特色推荐：{{ selectedNodeInfo.node.specialtyDishes }}
      </div>
      <div v-if="selectedFacts" class="detail-meta">
        <span v-if="selectedFacts.access">
          建议入口：{{ selectedFacts.access.label }}（{{ selectedFacts.access.source }}，{{ selectedFacts.access.checkedOn }}核对）
        </span>
        <span v-if="selectedNodeInfo.node.nodeType === 'SCENIC'">{{ reservationLabel(selectedFacts.reservation) }}</span>
        <span v-if="selectedFacts.ticket?.note">{{ selectedFacts.ticket.note }}</span>
        <span v-if="selectedFacts.reservation?.note">{{ selectedFacts.reservation.note }}</span>
        <a v-for="source in selectedSources" :key="source.url" :href="source.url" target="_blank" rel="noopener">
          {{ source.title }}（{{ source.checkedOn }}核对）
        </a>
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
          <div v-if="nearbyLoading" class="nearby-state-msg">
            正在通过高德 API 检索周围 1km {{ activeCategoryMeta.label }}…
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
import { ElMessage } from 'element-plus'
import AMapLoader from '@amap/amap-jsapi-loader'
import { useMapStore } from '../../stores/mapStore'
import { useTripStore } from '../../stores/tripStore'
import { buildWuhanMapSvg, DAY_PALETTE, inWuhanBounds, nodePosition, unprojectVectorPoint } from '../../data/wuhanScenicCards'
import { formatTransitRoute, getTripOrigin } from '../../data/tripEdits'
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
import { mapLoadMessage } from '../../data/serviceFailure'

const amapRef = ref(null)
const mapStore = useMapStore()
const tripStore = useTripStore()

const configValue = (value) => /^(your_|replace_)/i.test(value?.trim() || '') ? '' : value?.trim() || ''
const jsKey = configValue(import.meta.env.VITE_AMAP_JS_KEY)
const securityCode = configValue(import.meta.env.VITE_AMAP_SECURITY_CODE)
const canLoadAmap = Boolean(jsKey && securityCode)
const amapReady = ref(false)
const amapError = ref('')
const amapNotice = computed(() => amapError.value || (!jsKey ? '缺少高德 JS API Key' : '缺少高德 JS API 安全密钥'))
let initPending = false
let disposed = false
let loadTimer
let loadAttempt = 0
let pendingSdkScript = null

const focusDayParam = computed(() => (mapStore.onlyActiveDay ? tripStore.activeDayIndex : null))
const viewRevision = ref(0)
watch([focusDayParam, () => tripStore.currentTrip], () => { viewRevision.value++ })

const previewSvg = computed(() =>
  buildWuhanMapSvg(tripStore.currentTrip, {
    mode: 'vector',
    focusDayIndex: focusDayParam.value,
    selectedKey: tripStore.selectedKey,
    pendingPick: mapStore.pendingPick,
  })
)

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
  if (!['ORIGIN', 'TRANSIT', 'CUSTOM', 'HOTEL'].includes(t)) return null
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
    nearbyMessage.value = `当前地点缺少有效坐标，无法检索周边${meta.label}`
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
  mapStore.nearbyCategory = catKey
  nearbyExpanded.value = true
  if (selectedNodeInfo.value) {
    void fetchNearbyPlaces(selectedNodeInfo.value, catKey, false)
  }
}

function refreshNearby(force = true) {
  if (!selectedNodeInfo.value) return
  nearbyExpanded.value = true
  void fetchNearbyPlaces(selectedNodeInfo.value, mapStore.nearbyCategory, force)
}

function handleAddNearbyItem(item) {
  const dayIdx = selectedNodeInfo.value?.dayIndex || tripStore.activeDayIndex || 1
  const cat = mapStore.nearbyCategory
  if (cat === 'hotel') {
    const res = tripStore.addHotelToDay(dayIdx, item)
    if (res?.duplicate) {
      ElMessage.info(`「${item.name}」已在 Day ${dayIdx} 住宿清单中`)
    } else if (res?.added) {
      ElMessage.success(`已将「${item.name}」加入 Day ${dayIdx} 住宿并重算费用`)
    }
    return
  }
  const nodeType = item.nodeType || activeCategoryMeta.value.nodeType
  const res = tripStore.addPlaceToDay(dayIdx, { ...item, nodeType }, { position: 'end' })
  if (res?.duplicate) {
    ElMessage.info(`「${item.name}」已在 Day ${dayIdx} 行程中`)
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

async function applyPickedCoordinates(lng, lat) {
  if (!inWuhanBounds(lng, lat)) {
    ElMessage.warning('落点坐标超出武汉市范围，请在武汉城区及近郊内选点')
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
  padding: 8px 12px;
  border-bottom: 2.5px solid var(--ink);
  background: #FFFFFF;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  z-index: 10;
}

.toolbar-group {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.tool-pill {
  padding: 4px 10px;
  font-size: 12.5px;
  border-width: 2px;
}

.map-viewport-body {
  flex: 1;
  min-height: 0;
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
  gap: 4px 14px;
  padding: 6px 12px;
  color: #31534c;
  background: #fbfaf4;
  border-top: 1px solid #ccdad2;
  font-size: 12.5px;
  font-weight: 650;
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
  font-size: 11px;
  font-weight: 600;
  color: var(--ink);
}

.retry-amap-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--sun);
  color: var(--ink);
  font-size: 11px;
  font-weight: 700;
  padding: 2px 9px;
  cursor: pointer;
}

.node-detail-float {
  position: relative;
  margin: 0 14px 14px;
  max-height: 46%;
  overflow: auto;
  z-index: 20;
  padding: 13px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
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
  font-size: 11.5px;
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
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}

.detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 13.5px;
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
  font-size: 13px;
  font-weight: 700;
}

.detail-guide {
  margin: 0;
  padding: 8px 12px;
  background: #FFFBE6;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  font-size: 13.5px;
  line-height: 1.5;
}

.detail-links {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.mini-link-btn {
  padding: 5px 13px;
  font-size: 13px;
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
  font-size: 12px;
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
  font-size: 13px;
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
  font-size: 12.5px;
  font-weight: 700;
  padding: 3px 10px;
  cursor: pointer;
}

.nearby-action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.nearby-state-msg {
  font-size: 13px;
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
  font-size: 12px;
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
  font-size: 12.5px;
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
  font-size: 12.5px;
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
  font-size: 12.5px;
}

.hotel-add-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--sun);
  color: var(--ink);
  font-size: 12px;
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
  font-size: 13px;
  font-weight: 800;
  color: #8F3300;
}

.pick-cancel-btn {
  border: 2px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: 12px;
  font-weight: 800;
  padding: 2px 10px;
  cursor: pointer;
}

.detail-type-pill {
  font-size: 11.5px;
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
  font-size: 12.5px;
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
  font-size: 12.5px;
  font-weight: 800;
  color: #0C4A6E;
}

.builtin-transit-card {
  background: #F4FBFF;
  border-color: #0284C7;
}

.builtin-tag {
  flex-shrink: 0;
  font-size: 10.5px;
  font-weight: 800;
  padding: 1px 6px;
  border-radius: 9999px;
  background: #E6F6FE;
  border: 1px solid #0284C7;
  color: #0C4A6E;
}
</style>
