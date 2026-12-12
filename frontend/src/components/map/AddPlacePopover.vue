<template>
  <div class="add-place-popover px-card px-scroll" role="dialog" aria-label="添加地点或车站">
    <div class="pop-header">
      <div class="pop-title">
        <label>添加到
          <select v-model.number="activeDayIndex" aria-label="添加地点的日期">
            <option v-for="day in tripStore.currentTrip.days" :key="day.dayIndex" :value="day.dayIndex">
              第 {{ day.dayIndex }} 天 {{ day.date || '' }}
            </option>
          </select>
        </label>
      </div>
      <div class="pop-header-actions">
        <div class="pos-toggle" role="group" aria-label="插入位置切换">
          <button
            type="button"
            class="pos-btn"
            :class="{ active: insertPos === 'start' }"
            @click="insertPos = 'start'"
          >加为首站</button>
          <button
            type="button"
            class="pos-btn"
            :class="{ active: insertPos === 'end' }"
            @click="insertPos = 'end'"
          >加到末尾</button>
        </div>
        <button type="button" class="pop-close-btn" @click="$emit('close')">收起</button>
      </div>
    </div>

    <div class="pop-tabs" role="group" aria-label="添加地点的方式">
      <button
        type="button"
        :aria-pressed="activeTab === 'hub'"
        class="pop-tab-btn"
        :class="{ active: activeTab === 'hub' }"
        @click="activeTab = 'hub'"
      >快速选车站</button>
      <button
        type="button"
        :aria-pressed="activeTab === 'pick'"
        class="pop-tab-btn"
        :class="{ active: activeTab === 'pick' }"
        @click="activeTab = 'pick'"
      >定位或地图选点</button>
      <button
        type="button"
        :aria-pressed="activeTab === 'search'"
        class="pop-tab-btn"
        :class="{ active: activeTab === 'search' }"
        @click="activeTab = 'search'"
      >搜索地点</button>
    </div>

    <!-- Tab 1: 武汉交通枢纽 -->
    <div v-if="activeTab === 'hub'" class="pop-body">
      <div class="hub-filter-row">
        <button
          v-for="cat in hubCategories"
          :key="cat.key"
          type="button"
          class="filter-pill"
          :class="{ active: hubCategory === cat.key }"
          @click="hubCategory = cat.key"
        >{{ cat.label }}</button>
      </div>
      <p class="pop-hint">
        选择车站或码头，{{ insertPos === 'start' ? '加为当天第一站' : '加到当天最后一站之后' }}。离线也能使用。
      </p>
      <div class="hub-grid">
        <button
          v-for="hub in filteredHubs"
          :key="hub.poiId"
          type="button"
          class="hub-card"
          @click="handleAddHub(hub)"
        >
          <div class="hub-card-top">
            <strong class="hub-name">{{ hub.name }}</strong>
            <span class="hub-tag">{{ hub.hubTag }}</span>
          </div>
          <div class="hub-lines">{{ hub.lines }}</div>
          <div class="hub-add-cta">{{ insertPos === 'start' ? '+ 加为首站' : '+ 加到末尾' }}</div>
        </button>
      </div>
    </div>

    <!-- Tab 2: 我的位置 / 地图点击选点 -->
    <div v-else-if="activeTab === 'pick'" class="pop-body">
      <div class="pick-actions-bar">
        <button
          type="button"
          class="px-pill-btn px-pill-sky pick-trigger-btn"
          :disabled="locating"
          @click="locateMe"
        >
          {{ locating ? '定位中...' : '📍 定位我的当前位置' }}
        </button>
        <button
          type="button"
          class="px-pill-btn px-pill-orange pick-trigger-btn"
          @click="startMapPick"
        >
          🎯 开启地图点击选点
        </button>
      </div>

      <p class="pop-hint">
        两种地图都可以选点。选好后确认地点名称和类型，再加入当天行程。
      </p>

      <div v-if="locateError" class="pick-alert">
        {{ locateError }}
      </div>

      <!-- 待确认选点表单 -->
      <div v-if="mapStore.pendingPick" class="pending-pick-card">
        <div class="pending-pick-head">
          <strong>当前已选位置</strong>
          <span class="coord-badge">
            {{ mapStore.pendingPick.lng.toFixed(5) }}, {{ mapStore.pendingPick.lat.toFixed(5) }}
          </span>
        </div>

        <div class="pick-form-grid">
          <label>
            <span>点位名称</span>
            <input
              v-model="pickForm.name"
              type="text"
              maxlength="120"
              placeholder="如：酒店出发点 / 汉口江滩入口"
              @input="nameTouched = true"
            />
          </label>
          <label>
            <span>点位类型</span>
            <select v-model="pickForm.nodeType">
              <option value="ORIGIN">📌 出发点（不计门票）</option>
              <option value="TRANSIT">🚇 交通站（不计门票）</option>
              <option value="CUSTOM">📍 自定义点位</option>
            </select>
          </label>
          <label class="span-2">
            <span>地址 / 备注</span>
            <input
              v-model="pickForm.address"
              type="text"
              maxlength="200"
              placeholder="选填：如地铁出口、集合点等"
              @input="addressTouched = true"
            />
          </label>
          <label>
            <span>停留时长（分钟）</span>
            <input v-model.number="pickForm.visitDurationMin" type="number" min="5" max="720" step="5" />
          </label>
        </div>

        <div class="pending-pick-footer">
          <button type="button" class="px-pill-btn px-pill-white small-btn" @click="clearPick">
            清除
          </button>
          <div class="confirm-group">
            <button type="button" class="px-pill-btn px-pill-sky small-btn" @click="confirmPendingPick('start')">
              设为当天起点
            </button>
            <button type="button" class="px-pill-btn px-pill-yellow small-btn" @click="confirmPendingPick('end')">
              加入当天末尾
            </button>
          </div>
        </div>
      </div>

      <details class="manual-coord-box">
        <summary>手动输入武汉经纬度（经度 113.7~115.1，纬度 29.9~31.4）</summary>
        <div class="manual-coord-grid">
          <label>
            <span>经度 lng</span>
            <input v-model="manualLng" type="number" step="0.0001" placeholder="114.3054" />
          </label>
          <label>
            <span>纬度 lat</span>
            <input v-model="manualLat" type="number" step="0.0001" placeholder="30.5931" />
          </label>
          <button type="button" class="px-pill-btn px-pill-white small-btn" @click="applyManualCoord">
            应用坐标
          </button>
        </div>
      </details>
    </div>

    <!-- Tab 3: 搜索地点 -->
    <div v-else class="pop-body">
      <div class="search-bar-row">
        <input
          v-model="searchKeyword"
          type="text"
          class="search-input"
          placeholder="搜索武汉火车站、地铁站、商圈或景点..."
          @keydown.enter.prevent="runSearch"
        />
        <button
          type="button"
          class="px-pill-btn px-pill-sky small-btn"
          :disabled="searching"
          @click="runSearch"
        >
          {{ searching ? '搜索中...' : '搜索' }}
        </button>
      </div>

      <div v-if="searchNotice" class="search-notice-bar">
        <span>{{ searchNotice }}</span>
        <a :href="amapSearchUri" target="_blank" rel="noopener">在高德地图搜索 ↗</a>
      </div>

      <div v-if="searchResults.length" class="search-result-list">
        <div v-for="item in searchResults" :key="`${item.poiId}-${item.name}`" class="search-item">
          <div class="search-item-info">
            <div class="search-item-title">
              <span
                class="type-mini-badge"
                :style="{
                  backgroundColor: getNodeTypeMeta(item).bg,
                  borderColor: getNodeTypeMeta(item).border,
                  color: getNodeTypeMeta(item).text,
                }"
              >{{ getNodeTypeMeta(item).label }}</span>
              <strong>{{ item.name }}</strong>
            </div>
            <div class="search-item-addr">{{ item.lines || item.address }}</div>
          </div>
          <div class="search-item-actions">
            <button type="button" class="mini-add-btn start" @click="addSearchedItem(item, 'start')">+ 起点</button>
            <button type="button" class="mini-add-btn" @click="addSearchedItem(item, 'end')">+ 末尾</button>
          </div>
        </div>
      </div>
      <div v-else class="pop-hint">
        输入关键词如「武汉站」「江汉路」「光谷」，可结合高德 POI 与本地武汉站点库快速加点。
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'
import { PRESET_TRIPS, inWuhanBounds } from '../../data/wuhanScenicCards'
import {
  WUHAN_TRANSIT_HUBS,
  findNearestBuiltinTransit,
  getNodeTypeMeta,
  getUserBrowserPosition,
  searchLocalPlaces,
} from '../../data/wuhanPlaces'
import {
  buildAmapKeywordSearchUri,
  reverseGeocodeByAmap,
  searchKeywordPlacesByAmap,
} from '../../data/nearbyHotels'

const props = defineProps({
  jsKey: { type: String, default: '' },
  securityCode: { type: String, default: '' },
})
const emit = defineEmits(['close'])

const tripStore = useTripStore()
const mapStore = useMapStore()

const activeDayIndex = computed({
  get: () => tripStore.activeDayIndex || tripStore.currentTrip.days?.[0]?.dayIndex || 1,
  set: (dayIndex) => tripStore.setActiveDay(dayIndex),
})
const insertPos = ref('end')
const activeTab = ref('hub')

const hubCategories = [
  { key: 'all', label: '全部枢纽' },
  { key: 'hub', label: '机场·火车站' },
  { key: 'metro', label: '地铁换乘站' },
  { key: 'ferry', label: '轮渡码头' },
]
const hubCategory = ref('all')
const filteredHubs = computed(() =>
  hubCategory.value === 'all'
    ? WUHAN_TRANSIT_HUBS
    : WUHAN_TRANSIT_HUBS.filter((item) => item.category === hubCategory.value)
)

const locating = ref(false)
const locateError = ref('')
const nameTouched = ref(false)
const addressTouched = ref(false)
const pickForm = reactive({
  name: '自定义选点',
  nodeType: 'ORIGIN',
  address: '',
  visitDurationMin: 15,
})
const manualLng = ref('114.3054')
const manualLat = ref('30.5931')

const searchKeyword = ref('')
const searching = ref(false)
const searchNotice = ref('')
const searchResults = ref(searchLocalPlaces('', PRESET_TRIPS.flatMap((t) => t.days.flatMap((d) => d.nodes || []))).slice(0, 6))
const amapSearchUri = computed(() => buildAmapKeywordSearchUri(searchKeyword.value))

watch(
  () => mapStore.pendingPick,
  (pick, prevPick) => {
    if (!pick) return
    activeTab.value = 'pick'
    locateError.value = ''
    const coordsChanged =
      !prevPick ||
      Math.abs(Number(prevPick.lng) - Number(pick.lng)) > 1e-6 ||
      Math.abs(Number(prevPick.lat) - Number(pick.lat)) > 1e-6

    if (coordsChanged) {
      nameTouched.value = false
      addressTouched.value = false
      pickForm.name = pick.name || '自定义选点'
      pickForm.nodeType = pick.nodeType || 'ORIGIN'
      pickForm.address = pick.address || ''
      pickForm.visitDurationMin = pickForm.nodeType === 'CUSTOM' ? 45 : 15
    } else {
      if (!nameTouched.value && pick.name) pickForm.name = pick.name
      if (!addressTouched.value && pick.address) pickForm.address = pick.address
    }
  },
  { immediate: true }
)

watch(
  () => pickForm.nodeType,
  (nextType) => {
    if (nextType === 'ORIGIN') pickForm.visitDurationMin = 10
    else if (nextType === 'TRANSIT') pickForm.visitDurationMin = 15
    else if (nextType === 'CUSTOM') pickForm.visitDurationMin = 45
  }
)

function notifyAddOutcome(res, label, pos) {
  if (res?.duplicate) {
    ElMessage.info(`「${label}」已在 Day ${res.dayIndex || activeDayIndex.value} 行程中`)
  } else if (res?.reason === 'out_of_bounds') {
    ElMessage.warning('该坐标超出武汉市范围，暂不支持加入行程')
  } else if (res?.added) {
    const posText = pos === 'start' ? '起点（第 1 站）' : '末尾'
    ElMessage.success(`已将「${label}」加入 Day ${res.dayIndex} ${posText}`)
  }
}

function handleAddHub(hub) {
  const res = tripStore.addPlaceToDay(activeDayIndex.value, hub, { position: insertPos.value })
  notifyAddOutcome(res, hub.name, insertPos.value)
}

async function locateMe() {
  if (locating.value) return
  locating.value = true
  locateError.value = ''
  const res = await getUserBrowserPosition()
  if (!res.ok) {
    locating.value = false
    locateError.value = res.message
    return
  }

  const { lng, lat } = res.location
  const nearest = findNearestBuiltinTransit(lng, lat, { maxRadius: 5000, limit: 1 })[0]
  const fallbackAddr = nearest
    ? `距「${nearest.name}」约 ${nearest.distanceText}`
    : `坐标 ${lng.toFixed(5)}, ${lat.toFixed(5)}`

  mapStore.setPendingPick({
    lng,
    lat,
    name: nearest?.distance <= 1000 ? `${nearest.name}附近` : '我的当前位置',
    nodeType: 'ORIGIN',
    address: fallbackAddr,
    source: 'geolocation',
  })

  if (props.jsKey && props.securityCode) {
    const locatedPick = mapStore.pendingPick
    const geo = await reverseGeocodeByAmap({
      lng,
      lat,
      key: props.jsKey,
      securityCode: props.securityCode,
      AMapInstance: mapStore.AMapRef,
    })
    const pending = mapStore.pendingPick
    if (geo && pending && pending === locatedPick) {
      mapStore.setPendingPick({
        ...pending,
        name: geo.name || pending.name,
        address: geo.address || fallbackAddr,
      })
    }
  }
  locating.value = false
  ElMessage.success('已获取武汉市内定位，可在下方确认并加入行程')
}

function startMapPick() {
  locateError.value = ''
  mapStore.setPickMode(true)
}

function clearPick() {
  mapStore.clearPendingPick()
}

function applyManualCoord() {
  const lng = Number(manualLng.value)
  const lat = Number(manualLat.value)
  if (!inWuhanBounds(lng, lat)) {
    locateError.value = '输入坐标超出武汉范围（经度 113.7~115.1，纬度 29.9~31.4），请重新核对'
    return
  }
  locateError.value = ''
  const nearest = findNearestBuiltinTransit(lng, lat, { maxRadius: 5000, limit: 1 })[0]
  mapStore.setPendingPick({
    lng,
    lat,
    name: '自定义地点',
    nodeType: 'CUSTOM',
    address: nearest ? `距「${nearest.name}」约 ${nearest.distanceText}` : `${lng.toFixed(5)}, ${lat.toFixed(5)}`,
    source: 'manual',
  })
}

function confirmPendingPick(position) {
  const pick = mapStore.pendingPick
  if (!pick) return
  const cleanName = pickForm.name.trim() || getNodeTypeMeta({ nodeType: pickForm.nodeType }).label
  const res = tripStore.addPlaceToDay(
    activeDayIndex.value,
    {
      name: cleanName,
      nodeType: pickForm.nodeType,
      address: pickForm.address.trim() || `武汉市（${pick.lng.toFixed(5)}, ${pick.lat.toFixed(5)}）`,
      location: { lng: pick.lng, lat: pick.lat },
      visitDurationMin: Number(pickForm.visitDurationMin) || 15,
    },
    { position }
  )
  notifyAddOutcome(res, cleanName, position)
  if (res?.added) {
    mapStore.clearPendingPick()
  }
}

async function runSearch() {
  const kw = searchKeyword.value.trim()
  const presetNodes = PRESET_TRIPS.flatMap((t) => (t.days || []).flatMap((d) => d.nodes || []))
  const localCatalog = [...(tripStore.poiCatalog || []), ...presetNodes]
  const localHits = searchLocalPlaces(kw, localCatalog)

  if (!kw) {
    searchNotice.value = '已显示常用武汉站点与景点推荐，输入关键词可精准筛选'
    searchResults.value = localHits
    return
  }

  if (!props.jsKey || !props.securityCode) {
    searchNotice.value = '未配置高德 Key，当前为本地内置检索'
    searchResults.value = localHits
    return
  }

  searching.value = true
  searchNotice.value = ''
  const res = await searchKeywordPlacesByAmap({
    keyword: kw,
    key: props.jsKey,
    securityCode: props.securityCode,
    AMapInstance: mapStore.AMapRef,
  })
  searching.value = false

  if (res.status === 'ok' && res.items?.length) {
    const merged = [...res.items]
    localHits.forEach((loc) => {
      const dup = merged.some(
        (m) =>
          m.name === loc.name ||
          (Math.abs(m.location.lng - loc.location.lng) < 0.0004 && Math.abs(m.location.lat - loc.location.lat) < 0.0004)
      )
      if (!dup) merged.push(loc)
    })
    searchResults.value = merged.slice(0, 12)
    searchNotice.value = `高德 + 本地共找到 ${searchResults.value.length} 个武汉地点`
  } else {
    searchResults.value = localHits
    searchNotice.value = res.message || (localHits.length ? '已显示本地内置匹配结果' : `未找到「${kw}」`)
  }
}

function addSearchedItem(item, position) {
  const res = tripStore.addPlaceToDay(activeDayIndex.value, item, { position })
  notifyAddOutcome(res, item.name, position)
}
</script>

<style scoped>
.add-place-popover {
  position: absolute;
  top: 10px;
  right: 12px;
  width: min(470px, calc(100% - 24px));
  max-height: calc(100% - 20px);
  overflow-y: auto;
  z-index: 35;
  padding: 12px 14px;
  background: #FFFFFF;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: 4px 4px 0 var(--ink);
}

.pop-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.pop-title {
  font-size: 15px;
  color: var(--ink);
}

.pop-header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pos-toggle {
  display: inline-flex;
  border: 2px solid var(--ink);
  border-radius: 9999px;
  overflow: hidden;
  background: #F4F9FF;
}

.pos-btn {
  border: 0;
  background: transparent;
  padding: 3px 9px;
  font-size: var(--text-detail);
  font-weight: 700;
  color: var(--muted);
  cursor: pointer;
}

.pos-btn.active {
  background: var(--sky);
  color: #FFFFFF;
}

.pop-close-btn {
  border: 2px solid var(--ink);
  border-radius: 9999px;
  background: var(--bg);
  color: var(--ink);
  padding: 3px 10px;
  font-size: var(--text-detail);
  font-weight: 700;
  cursor: pointer;
}

.pop-tabs {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.pop-tab-btn {
  border: 2px solid var(--ink);
  border-radius: 10px;
  background: #F4F9FF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 6px 6px;
  cursor: pointer;
  white-space: nowrap;
}

.pop-tab-btn.active {
  background: var(--sun);
  box-shadow: 2px 2px 0 var(--ink);
}

.pop-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pop-hint {
  margin: 0;
  font-size: var(--text-detail);
  line-height: 1.45;
  color: var(--muted);
}

.hub-filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.filter-pill {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 2px 10px;
  cursor: pointer;
}

.filter-pill.active {
  background: var(--ink);
  color: #FFFFFF;
}

.hub-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  max-height: 290px;
  overflow-y: auto;
  padding-right: 2px;
}

.hub-card {
  text-align: left;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: #F8FCFF;
  padding: 7px 9px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  cursor: pointer;
  transition: transform 0.12s ease, background-color 0.12s ease;
}

.hub-card:hover {
  background: #E6F6FE;
  transform: translate(-1px, -1px);
  box-shadow: 2px 2px 0 var(--ink);
}

.hub-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}

.hub-name {
  font-size: var(--text-detail);
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hub-tag {
  flex-shrink: 0;
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 9999px;
  background: #E6F6FE;
  border: 1px solid #0284C7;
  color: #0C4A6E;
}

.hub-lines {
  font-size: var(--text-detail);
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hub-add-cta {
  font-size: var(--text-detail);
  font-weight: 800;
  color: #0284C7;
}

.pick-actions-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.pick-trigger-btn {
  padding: 6px 13px;
  font-size: var(--text-detail);
  border-width: 2px;
}

.pick-alert {
  padding: 8px 10px;
  border-radius: 10px;
  background: #FFF1EC;
  border: 1.5px solid #D45B47;
  color: #B43222;
  font-size: var(--text-detail);
  line-height: 1.45;
  font-weight: 600;
}

.pending-pick-card {
  border: 2px solid var(--ink);
  border-radius: 12px;
  background: #F4F9FF;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pending-pick-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-detail);
}

.coord-badge {
  font-size: var(--text-detail);
  padding: 2px 7px;
  border-radius: 9999px;
  background: #FFFFFF;
  border: 1px solid var(--ink);
}

.pick-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
}

.pick-form-grid label {
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: var(--text-detail);
  font-weight: 700;
  color: var(--ink);
}

.pick-form-grid label.span-2 {
  grid-column: 1 / -1;
}

.pick-form-grid input,
.pick-form-grid select,
.manual-coord-grid input,
.search-input {
  width: 100%;
  padding: 5px 8px;
  border: 1.5px solid var(--ink);
  border-radius: 8px;
  background: #FFFFFF;
  color: var(--ink);
  font-family: inherit;
  font-size: var(--text-detail);
}

.pending-pick-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.confirm-group {
  display: flex;
  gap: 6px;
}

.small-btn {
  padding: 4px 11px;
  font-size: var(--text-detail);
  border-width: 2px;
}

.manual-coord-box {
  font-size: var(--text-detail);
  color: var(--muted);
}

.manual-coord-box summary {
  cursor: pointer;
  font-weight: 700;
  color: var(--ink);
}

.manual-coord-grid {
  margin-top: 6px;
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  align-items: end;
  gap: 6px;
}

.manual-coord-grid label {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--text-detail);
  font-weight: 700;
}

.search-bar-row {
  display: flex;
  gap: 6px;
}

.search-input {
  flex: 1;
}

.search-notice-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 5px 8px;
  border-radius: 8px;
  background: #FFFBE6;
  border: 1px solid #D99B26;
  font-size: var(--text-detail);
  color: #7A4B00;
}

.search-notice-bar a {
  color: #2E7EE6;
  font-weight: 700;
  text-decoration: none;
}

.search-result-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 270px;
  overflow-y: auto;
}

.search-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: #FFFFFF;
  padding: 7px 9px;
}

.search-item-info {
  min-width: 0;
  flex: 1;
}

.search-item-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-detail);
}

.search-item-title strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.type-mini-badge {
  flex-shrink: 0;
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 9999px;
  border: 1px solid;
}

.search-item-addr {
  font-size: var(--text-detail);
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-top: 2px;
}

.search-item-actions {
  display: flex;
  flex-shrink: 0;
  gap: 4px;
}

.mini-add-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--sun);
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 800;
  padding: 3px 8px;
  cursor: pointer;
}

.mini-add-btn.start {
  background: #EEF6FF;
}
</style>
