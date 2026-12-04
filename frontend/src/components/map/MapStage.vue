<template>
  <div class="map-stage">
    <!-- 右上角地图模式切换（高德地图 vs 内置矢量成图） -->
    <div class="stage-toolbar">
      <el-radio-group v-model="mapStore.mapMode" size="small">
        <el-radio-button value="amap">高德在线地图</el-radio-button>
        <el-radio-button value="vector">内置矢量成图</el-radio-button>
      </el-radio-group>
      <el-button
        v-if="mapStore.mapMode === 'vector' && tripStore.currentTrip.vectorMapSvg"
        size="small"
        type="success"
        @click="downloadSvg"
      >
        保存路线矢量图(.svg)
      </el-button>
    </div>

    <!-- 模式 A：高德地图 -->
    <div v-show="mapStore.mapMode === 'amap'" ref="amapRef" class="amap-box">
      <div v-if="!hasAmapKey" class="key-tip">
        未配置 <code>VITE_AMAP_JS_KEY</code> 时可先切换右上角“内置矢量成图”查看离线三镇路线图
      </div>
    </div>

    <!-- 模式 B：内置矢量地图 SVG 成图展示 -->
    <div v-show="mapStore.mapMode === 'vector'" class="vector-box">
      <div
        v-if="tripStore.currentTrip.vectorMapSvg"
        class="svg-holder"
        v-html="tripStore.currentTrip.vectorMapSvg"
      ></div>
      <div v-else class="key-tip">
        请点击左侧“生成武汉攻略与路线图”或“小红书文案成图”即可在此绘制内置矢量路线图
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import AMapLoader from '@amap/amap-jsapi-loader'
import { useMapStore } from '../../stores/mapStore'
import { useTripStore } from '../../stores/tripStore'

const amapRef = ref(null)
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
  const map = new AMap.Map(amapRef.value, {
    zoom: 12,
    center: [114.305393, 30.593099],
  })
  mapStore.initMap(AMap, map)
  mapStore.renderDaysOnAmap(tripStore.currentTrip.days, (d, s) => tripStore.selectNode(d, s))
})

watch(
  () => tripStore.currentTrip.days,
  (days) => {
    mapStore.renderDaysOnAmap(days, (d, s) => tripStore.selectNode(d, s))
  },
  { deep: true }
)

function downloadSvg() {
  const blob = new Blob([tripStore.currentTrip.vectorMapSvg], { type: 'image/svg+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${tripStore.currentTrip.title || 'wuhan-route'}.svg`
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<style scoped>
.map-stage {
  width: 100%;
  height: 100%;
  position: relative;
  background: #f1f5f9;
}
.stage-toolbar {
  position: absolute;
  top: 14px;
  right: 14px;
  z-index: 10;
  background: rgba(255, 255, 255, 0.94);
  padding: 6px 10px;
  border-radius: 8px;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.12);
  display: flex;
  gap: 8px;
  align-items: center;
}
.amap-box,
.vector-box {
  width: 100%;
  height: 100%;
}
.vector-box {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  box-sizing: border-box;
}
.svg-holder {
  max-width: 100%;
  max-height: 100%;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
  overflow: auto;
}
.key-tip {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background: #fff;
  padding: 16px 24px;
  border-radius: 8px;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.08);
  color: #64748b;
  font-size: 13px;
}
</style>
