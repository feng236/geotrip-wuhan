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
          内置像素矢量图
        </button>
      </div>

      <div class="toolbar-group">
        <button
          type="button"
          class="px-pill-btn tool-pill"
          :class="mapStore.onlyActiveDay ? 'px-pill-sky' : 'px-pill-white'"
          @click="toggleFocusDay"
        >
          {{ mapStore.onlyActiveDay ? `仅聚焦 Day ${tripStore.activeDayIndex}` : '查看全程路线' }}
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
      <div v-if="hasAmapKey" ref="amapRef" class="amap-real-box"></div>
      <div v-else class="svg-preview-box">
        <div class="amap-key-pill px-mono">
          AMAP PREVIEW · 配置 VITE_AMAP_JS_KEY 后加载高德在线地图瓦片
        </div>
        <div class="svg-holder" v-html="amapFallbackSvg" @click="onSvgClick"></div>
      </div>
    </div>

    <!-- 模式 B：内置矢量地图成图 -->
    <div v-show="mapStore.mapMode === 'vector'" class="svg-preview-box">
      <div class="svg-holder" v-html="vectorPreviewSvg" @click="onSvgClick"></div>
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
        <span>坐标：{{ selectedNodeInfo.node.location.lng }}, {{ selectedNodeInfo.node.location.lat }}</span>
        <span>门票：{{ selectedNodeInfo.node.ticketPrice || 0 }} 元</span>
        <span>时长：{{ selectedNodeInfo.node.visitDurationMin || 90 }} 分钟</span>
      </div>
      <p v-if="selectedNodeInfo.node.guideText" class="detail-guide">{{ selectedNodeInfo.node.guideText }}</p>
      <div class="detail-links">
        <a
          v-if="selectedNodeInfo.node.navUri"
          :href="selectedNodeInfo.node.navUri"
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
import { computed, onMounted, ref, watch } from 'vue'
import AMapLoader from '@amap/amap-jsapi-loader'
import { useMapStore } from '../../stores/mapStore'
import { useTripStore } from '../../stores/tripStore'
import { buildWuhanMapSvg, DAY_PALETTE } from '../../data/wuhanScenicCards'

const amapRef = ref(null)
const mapStore = useMapStore()
const tripStore = useTripStore()

const jsKey = import.meta.env.VITE_AMAP_JS_KEY || ''
const securityCode = import.meta.env.VITE_AMAP_SECURITY_CODE || ''
const hasAmapKey = Boolean(jsKey && !jsKey.startsWith('your_'))

const focusDayParam = computed(() => (mapStore.onlyActiveDay ? tripStore.activeDayIndex : null))

const amapFallbackSvg = computed(() =>
  buildWuhanMapSvg(tripStore.currentTrip, {
    mode: 'amap',
    focusDayIndex: focusDayParam.value,
    selectedKey: tripStore.selectedKey,
  })
)

const vectorPreviewSvg = computed(() =>
  tripStore.currentTrip.vectorMapSvg && !mapStore.onlyActiveDay && !tripStore.selectedKey
    ? tripStore.currentTrip.vectorMapSvg
    : buildWuhanMapSvg(tripStore.currentTrip, {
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
    node,
  }
})

function toggleFocusDay() {
  mapStore.onlyActiveDay = !mapStore.onlyActiveDay
  mapStore.renderDaysOnAmap(
    tripStore.currentTrip.days,
    (d, s) => tripStore.selectNode(d, s),
    tripStore.activeDayIndex
  )
}

function onSvgClick(e) {
  const g = e.target.closest('.svg-node')
  if (!g) return
  const day = Number(g.getAttribute('data-day'))
  const order = Number(g.getAttribute('data-order'))
  if (day && order) {
    tripStore.selectNode(day, order)
  }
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
  URL.revokeObjectURL(url)
}

onMounted(async () => {
  if (!hasAmapKey || !amapRef.value) return
  window._AMapSecurityConfig = { securityJsCode: securityCode }
  const AMap = await AMapLoader.load({
    key: jsKey,
    version: '2.0',
    plugins: ['AMap.Scale', 'AMap.ToolBar'],
  })
  const map = new AMap.Map(amapRef.value, {
    zoom: 12,
    center: [114.305393, 30.593099],
    mapStyle: 'amap://styles/fresh',
  })
  mapStore.initMap(AMap, map)
  mapStore.renderDaysOnAmap(
    tripStore.currentTrip.days,
    (d, s) => tripStore.selectNode(d, s),
    tripStore.activeDayIndex
  )
})

watch(
  [() => tripStore.currentTrip.days, () => tripStore.activeDayIndex],
  ([days, activeDay]) => {
    mapStore.renderDaysOnAmap(days, (d, s) => tripStore.selectNode(d, s), activeDay)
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

.amap-real-box {
  width: 100%;
  height: 100%;
}

.amap-key-pill {
  position: absolute;
  top: 10px;
  left: 12px;
  z-index: 5;
  background: rgba(255, 255, 255, 0.92);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  padding: 4px 10px;
  font-size: 9px;
  color: var(--ink);
}

.svg-holder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8px;
}

.node-detail-float {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 14px;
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
