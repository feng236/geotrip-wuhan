<template>
  <div class="map-wrapper">
    <div id="amap-container" ref="mapRef" class="map-canvas"></div>

    <!-- 右上角专题空间图层控制面板 -->
    <div class="layer-control">
      <div class="layer-title">武汉空间专题图层</div>
      <el-checkbox v-model="mapStore.showZonesLayer">三镇边界片区</el-checkbox>
      <el-checkbox v-model="mapStore.showSubwayLayer">核心地铁站点</el-checkbox>
    </div>

    <div v-if="!hasAmapKey" class="key-tip">
      请在 <code>.env</code> 中配置 <code>VITE_AMAP_JS_KEY</code> 与 <code>VITE_AMAP_SECURITY_CODE</code> 以加载高德底图
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import AMapLoader from '@amap/amap-jsapi-loader'
import { useMapStore } from '../../stores/mapStore'
import { useTripStore } from '../../stores/tripStore'

const mapRef = ref(null)
const mapStore = useMapStore()
const tripStore = useTripStore()

const jsKey = import.meta.env.VITE_AMAP_JS_KEY || ''
const securityCode = import.meta.env.VITE_AMAP_SECURITY_CODE || ''
const hasAmapKey = Boolean(jsKey && !jsKey.startsWith('your_'))

onMounted(async () => {
  if (!hasAmapKey) return
  window._AMapSecurityConfig = { securityJsCode: securityCode }
  const AMap = await AMapLoader.load({
    key: jsKey,
    version: '2.0',
    plugins: ['AMap.Scale', 'AMap.ToolBar'],
  })
  const map = new AMap.Map(mapRef.value, {
    zoom: 12,
    center: [114.305393, 30.593099], // 武汉市中心坐标
  })
  mapStore.initMap(AMap, map)
  mapStore.renderAllDays(tripStore.currentTrip.days, (nodeId) => tripStore.selectNode(nodeId))
})

watch(
  () => tripStore.currentTrip.days,
  (days) => {
    mapStore.renderAllDays(days, (nodeId) => tripStore.selectNode(nodeId))
  },
  { deep: true }
)
</script>

<style scoped>
.map-wrapper {
  width: 100%;
  height: 100%;
  position: relative;
  background: #edf2f7;
}
.map-canvas {
  width: 100%;
  height: 100%;
}
.layer-control {
  position: absolute;
  top: 14px;
  right: 14px;
  background: rgba(255, 255, 255, 0.94);
  padding: 10px 14px;
  border-radius: 8px;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.12);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.layer-title {
  font-size: 12px;
  font-weight: 600;
  color: #333;
}
.key-tip {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background: #fff;
  padding: 16px 24px;
  border-radius: 8px;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.1);
  color: #666;
  font-size: 13px;
}
</style>
