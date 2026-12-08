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
          :class="mapStore.onlyActiveDay ? 'px-pill-sky' : 'px-pill-white'"
          @click="toggleFocusDay"
        >
          {{ mapStore.onlyActiveDay ? '查看全程路线' : `聚焦 Day ${tripStore.activeDayIndex}` }}
        </button>
        <button
          type="button"
          class="px-pill-btn px-pill-yellow tool-pill"
          @click="downloadSvg"
        >
          保存矢量图 (.svg)
        </button>
      </div>
    </div>

    <!-- 模式 A：高德在线地图（带离线无 Key 互动兜底示意） -->
    <div v-show="mapStore.mapMode === 'amap'" class="map-canvas-wrap">
      <div v-if="canLoadAmap && !amapError" ref="amapRef" class="amap-real-box"></div>
      <div v-else class="svg-preview-box">
        <div class="amap-key-pill">
          <span>{{ amapNotice }} · 当前显示内置路线，非高德底图</span>
          <button v-if="canLoadAmap" type="button" class="retry-amap-btn" @click="retryAmap">重试加载</button>
        </div>
        <VectorViewport v-if="mapStore.mapMode === 'amap'" :svg="previewSvg" :scope-revision="viewRevision" @select-node="tripStore.selectNode" />
      </div>
      <span v-if="canLoadAmap && !amapError && !amapReady" class="amap-key-pill">正在加载高德底图…</span>
    </div>

    <!-- 模式 B：内置矢量地图成图 -->
    <div v-show="mapStore.mapMode === 'vector'" class="svg-preview-box">
      <VectorViewport v-if="mapStore.mapMode === 'vector'" :svg="previewSvg" :scope-revision="viewRevision" @select-node="tripStore.selectNode" />
    </div>
    <div v-if="mapStore.mapMode === 'vector' || !canLoadAmap || amapError" class="atlas-legend">
      <span>离线示意 · 不作街道导航</span>
      <span><i aria-hidden="true"></i>高德算路</span>
      <span><i class="atlas-dashed" aria-hidden="true"></i>估算连线</span>
    </div>

    <!-- 底部选中景点像素详情浮窗 -->
    <div v-if="selectedNodeInfo" class="node-detail-float px-card-sm">
      <div class="detail-head">
        <div class="detail-title-row">
          <span
            class="px-mono detail-day-tag"
            :style="{ backgroundColor: selectedNodeInfo.dayColor }"
          >
            D{{ selectedNodeInfo.dayIndex }}-{{ selectedNodeInfo.order }}
          </span>
          <strong>{{ selectedNodeInfo.node.name }}</strong>
        </div>
        <button type="button" class="close-x" @click="tripStore.selectedKey = ''">收起</button>
      </div>
      <div class="detail-meta">
        <span>坐标：{{ selectedNodeInfo.position ? `${selectedNodeInfo.position[0]}, ${selectedNodeInfo.position[1]}` : '待补充' }}</span>
        <span>门票：{{ ticketLabel(selectedNodeInfo.node, selectedFacts) }}</span>
        <span>时长：{{ selectedNodeInfo.node.visitDurationMin || 90 }} 分钟</span>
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
          v-for="lnk in selectedNodeInfo.node.bookingLinks || []"
          :key="lnk.platform"
          :href="lnk.url"
          target="_blank"
          rel="noopener"
          class="px-pill-btn px-pill-yellow mini-link-btn"
        >
          {{ lnk.platform }} ↗
        </a>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AMapLoader from '@amap/amap-jsapi-loader'
import { useMapStore } from '../../stores/mapStore'
import { useTripStore } from '../../stores/tripStore'
import { buildWuhanMapSvg, DAY_PALETTE, nodePosition } from '../../data/wuhanScenicCards'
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

const selectedFacts = computed(() => {
  const node = selectedNodeInfo.value?.node
  return node?.poiFacts || tripStore.catalogEntry(node)?.poiFacts
})
const selectedNavigation = computed(() => entranceNavUri(selectedFacts.value?.access) || selectedNodeInfo.value?.node.navUri)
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

function toggleFocusDay() {
  mapStore.onlyActiveDay = !mapStore.onlyActiveDay
  mapStore.renderDaysOnAmap(
    tripStore.currentTrip.days,
    (d, s) => tripStore.selectNode(d, s),
    tripStore.activeDayIndex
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
    if (amapReady.value) mapStore.renderDaysOnAmap(tripStore.currentTrip.days, (d, s) => tripStore.selectNode(d, s), tripStore.activeDayIndex)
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
    const loading = AMapLoader.load({ key: jsKey, version: '2.0' })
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
    map.on('error', (error) => failAmap(attempt, mapLoadMessage(error, navigator.onLine)))
    map.on('complete', () => {
      if (!isCurrentAttempt(attempt)) return
      clearTimeout(loadTimer)
      amapReady.value = true
      mapStore.renderDaysOnAmap(tripStore.currentTrip.days, (d, s) => tripStore.selectNode(d, s),
        tripStore.activeDayIndex)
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
  disposed = true
  loadAttempt++
  clearTimeout(loadTimer)
  if (pendingSdkScript || amapError.value) resetFailedSdk()
  mapStore.destroyMap()
})

watch(
  [() => tripStore.currentTrip.days, () => tripStore.activeDayIndex],
  ([days, activeDay]) => {
    if (amapReady.value && mapStore.mapMode === 'amap') {
      mapStore.renderDaysOnAmap(days, (d, s) => tripStore.selectNode(d, s), activeDay)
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
  padding: 10px 14px;
  border-bottom: 2.5px solid var(--ink);
  background: #FFFFFF;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  z-index: 10;
}

.toolbar-group {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tool-pill {
  padding: 5px 12px;
  font-size: 12px;
  border-width: 2px;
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
  font-size: 11px;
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
  max-height: 30%;
  overflow: auto;
  z-index: 20;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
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
  font-size: 14px;
}

.detail-day-tag {
  font-size: 10px;
  padding: 2px 8px;
  border-radius: 9999px;
  border: 2px solid var(--ink);
  color: var(--ink);
}

.close-x {
  background: var(--bg);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  padding: 2px 10px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 12px;
  color: var(--muted);
}

.detail-guide {
  margin: 0;
  padding: 6px 10px;
  background: #FFFBE6;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  font-size: 12px;
  line-height: 1.45;
}

.detail-links {
  display: flex;
  gap: 8px;
}

.mini-link-btn {
  padding: 4px 12px;
  font-size: 12px;
  border-width: 2px;
  text-decoration: none;
}
</style>
