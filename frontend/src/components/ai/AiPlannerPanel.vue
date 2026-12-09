<template>
  <div class="ai-panel px-scroll">
    <p v-if="feedback" class="planner-feedback" role="status">{{ feedback }}</p>
    <div class="px-card-sm trip-settings">
      <label for="trip-budget">
        <span>行程总预算（元）</span>
        <input id="trip-budget" v-model.number="totalBudget" type="number" min="0" max="99999999.99" step="0.01" placeholder="留空按文案或默认预算" />
      </label>
      <label for="trip-transport">
        <span>出行方式</span>
        <select id="trip-transport" v-model="transportMode">
          <option value="">按文案（默认公交/地铁）</option>
          <option value="transit">公交/地铁</option>
          <option value="driving">驾车/打车</option>
          <option value="walking">步行</option>
        </select>
      </label>
      <label for="trip-start-date">
        <span>出发日期</span>
        <input id="trip-start-date" v-model="startDate" type="date" />
      </label>
      <label for="trip-people">
        <span>出行人数</span>
        <input id="trip-people" v-model.number="people" type="number" min="1" max="30" step="1" placeholder="留空按文案（默认1人）" />
      </label>

      <div class="origin-setting-block">
        <div class="origin-setting-head">
          <span>首日出发起点（选填）</span>
          <div class="origin-quick-btns">
            <button type="button" class="origin-mini-btn" :disabled="locatingOrigin" @click="locateOrigin">
              {{ locatingOrigin ? '定位中...' : '📍 我的位置' }}
            </button>
            <button type="button" class="origin-mini-btn pick" @click="pickOriginOnMap">
              🎯 地图选点
            </button>
          </div>
        </div>
        <select id="trip-origin-hub" aria-label="选择首日出发起点" :value="originSelectKey" @change="onSelectOriginHub($event.target.value)">
          <option value="">不指定起点</option>
          <option v-if="originSelectKey === '__custom__'" value="__custom__">
            📌 已选点：{{ originForm.name || '自定义起点' }}
          </option>
          <optgroup label="机场 · 火车站">
            <option v-for="hub in originHubsByCat.hub" :key="hub.poiId" :value="hub.poiId">
              {{ hub.name }}（{{ hub.lines }}）
            </option>
          </optgroup>
          <optgroup label="核心地铁换乘站">
            <option v-for="hub in originHubsByCat.metro" :key="hub.poiId" :value="hub.poiId">
              {{ hub.name }}（{{ hub.lines }}）
            </option>
          </optgroup>
          <optgroup label="轮渡码头">
            <option v-for="hub in originHubsByCat.ferry" :key="hub.poiId" :value="hub.poiId">
              {{ hub.name }}（{{ hub.lines }}）
            </option>
          </optgroup>
        </select>

        <div v-if="originForm.lng != null && originForm.lat != null" class="origin-detail-row">
          <input
            v-model="originForm.name"
            type="text"
            class="origin-name-input"
            maxlength="100"
            placeholder="起点名称"
            aria-label="出发起点名称"
          />
          <label class="origin-time-label" title="首日出发时间">
            <span>出发</span>
            <input v-model="originForm.departureTime" type="time" aria-label="首日出发时间" />
          </label>
          <span class="origin-coord px-mono">{{ Number(originForm.lng).toFixed(4) }},{{ Number(originForm.lat).toFixed(4) }}</span>
          <button type="button" class="origin-clear-btn" @click="clearOriginSelection">清除</button>
        </div>
      </div>

      <small>预算、日期、人数与起点均可选填；留空时优先按文案语义解析（日期默认当天）。</small>
    </div>
    <!-- 卡片 1：一句话生成攻略（天空蓝顶标） -->
    <div class="px-card-sm panel-box">
      <div class="box-header sky-bar">
        <strong>1. AI 一句话生成武汉攻略</strong>
        <span class="mini-tag">智能体 · 路径规划</span>
      </div>

      <div class="box-body">
        <div class="preset-row">
          <button
            v-for="p in presets"
            :key="p.label"
            type="button"
            class="px-pill-btn px-pill-white preset-chip"
            @click="prompt = p.text"
          >
            {{ p.label }}
          </button>
        </div>

        <el-input
          v-model="prompt"
          type="textarea"
          :rows="2"
          placeholder="如：武汉3天、带父母、预算2000、想吃地道过早"
        />

        <button
          type="button"
          class="px-pill-btn px-pill-orange action-btn"
          :disabled="tripStore.loading"
          @click="onGenerateGuide"
        >
          {{ tripStore.loading ? '正在排线生成中...' : '生成武汉攻略与每日日程 →' }}
        </button>
      </div>
    </div>

    <!-- 卡片 2：小红书文案成图（蜜桃顶标） -->
    <div class="px-card-sm panel-box">
      <div class="box-header peach-bar">
        <strong>2. 小红书游记文案成图</strong>
        <span class="mini-tag">地名抽取 · 矢量成图</span>
      </div>

      <div class="box-body">
        <el-input
          v-model="xhsText"
          type="textarea"
          :rows="3"
          placeholder="粘贴小红书攻略文案（支持省博、武大、赵师傅等口语简称）"
        />
        <div class="xhs-actions">
          <div class="days-picker">
            <span class="days-label">行程天数</span>
            <el-input-number v-model="xhsDays" :min="1" :max="7" size="small" />
          </div>
          <button
            type="button"
            class="px-pill-btn px-pill-yellow xhs-btn"
            :disabled="tripStore.loading"
            @click="onExtractXhs"
          >
            {{ tripStore.loading ? '正在提取成图中...' : '提取地名并成图' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'
import { formatApiError } from '../../api/http'
import { HHMM_RE, getTripOrigin } from '../../data/tripEdits'
import { WUHAN_TRANSIT_HUBS, getUserBrowserPosition } from '../../data/wuhanPlaces'

const emit = defineEmits(['generated'])

const tripStore = useTripStore()
const mapStore = useMapStore()
const feedback = ref('')

const presets = [
  { label: '3日带父母过早', text: '武汉3天、带父母、预算2000、想吃地道过早' },
  { label: '2日武大东湖赏樱', text: '武汉2天、武大东湖赏樱、喜欢咖啡老洋房' },
  { label: '2日三镇特种兵', text: '武汉2天、特种兵打卡晴川阁、江汉关与湖北省博物馆' },
]

const prompt = ref('武汉3天、带父母、预算2000、想吃地道过早')
const totalBudget = ref('')
const transportMode = ref('')
const startDate = ref(tripStore.currentTrip.startDate || '')
const people = ref(tripStore.currentTrip.parsedIntent?.people ? Number(tripStore.currentTrip.parsedIntent.people) : '')

const locatingOrigin = ref(false)
const originSelectKey = ref('')
const originForm = reactive({
  name: '',
  lng: null,
  lat: null,
  departureTime: '08:00',
})
const originHubsByCat = computed(() => ({
  hub: WUHAN_TRANSIT_HUBS.filter((h) => h.category === 'hub'),
  metro: WUHAN_TRANSIT_HUBS.filter((h) => h.category === 'metro'),
  ferry: WUHAN_TRANSIT_HUBS.filter((h) => h.category === 'ferry'),
}))

function applyOriginToForm(origin, preferredKey = '') {
  if (!origin || origin.lng == null || origin.lat == null) {
    originSelectKey.value = ''
    originForm.name = ''
    originForm.lng = null
    originForm.lat = null
    originForm.departureTime = '08:00'
    return
  }
  const matchedHub = !preferredKey
    ? WUHAN_TRANSIT_HUBS.find(
      (h) =>
        h.name === origin.name &&
        Math.abs(h.location.lng - Number(origin.lng)) < 0.0005 &&
        Math.abs(h.location.lat - Number(origin.lat)) < 0.0005
    )
    : null
  originSelectKey.value = preferredKey || matchedHub?.poiId || '__custom__'
  originForm.name = origin.name || '出发点'
  originForm.lng = Number(origin.lng)
  originForm.lat = Number(origin.lat)
  originForm.departureTime = HHMM_RE.test(String(origin.departureTime || '')) ? origin.departureTime : '08:00'
}

watch(() => tripStore.currentTrip.startDate, (val) => {
  startDate.value = val || ''
})
watch(() => tripStore.currentTrip.parsedIntent?.people, (val) => {
  if (val != null && Number.isFinite(Number(val))) people.value = Number(val)
})
watch(() => getTripOrigin(tripStore.currentTrip), (origin) => {
  if (origin) applyOriginToForm(origin)
}, { immediate: true })
watch(() => mapStore.aiOriginDraft, (draft) => {
  if (!draft) return
  applyOriginToForm(
    {
      name: draft.name,
      lng: draft.lng,
      lat: draft.lat,
      departureTime: originForm.departureTime || draft.departureTime || '08:00',
    },
    '__custom__'
  )
})

function onSelectOriginHub(val) {
  if (!val) {
    clearOriginSelection()
    return
  }
  if (val === '__custom__') return
  const hub = WUHAN_TRANSIT_HUBS.find((h) => h.poiId === val)
  if (!hub) return
  applyOriginToForm(
    {
      name: hub.name,
      lng: hub.location.lng,
      lat: hub.location.lat,
      departureTime: originForm.departureTime || '08:00',
    },
    hub.poiId
  )
}

async function locateOrigin() {
  if (locatingOrigin.value) return
  locatingOrigin.value = true
  const res = await getUserBrowserPosition()
  locatingOrigin.value = false
  if (!res.ok) {
    ElMessage.warning(res.message)
    return
  }
  applyOriginToForm(
    {
      name: '我的当前位置',
      lng: res.location.lng,
      lat: res.location.lat,
      departureTime: originForm.departureTime || '08:00',
    },
    '__custom__'
  )
  ElMessage.success('已填入当前位置作为首日出发起点')
}

function pickOriginOnMap() {
  mapStore.setPickMode(true, 'ai_origin')
  ElMessage.info('请在右侧地图上点击选择首日出发起点（Esc 可取消）')
}

function clearOriginSelection() {
  mapStore.clearAiOriginDraft()
  applyOriginToForm(null)
}

const xhsText = ref('周末武汉游玩！早起冲粮道街赵师傅吃热干面，上午爬黄鹤楼，下午去省博和东湖绿道，第二天逛古德寺和汉口江滩。')
const xhsDays = ref(2)

function tripOptions() {
  const options = {}
  if (totalBudget.value !== '' && totalBudget.value != null) {
    const num = Number(totalBudget.value)
    if (!Number.isFinite(num) || num < 0 || num > 99999999.99) {
      throw new Error('请输入有效的非负总预算（0 ~ 99999999.99）')
    }
    options.totalBudget = num
  }
  if (transportMode.value) options.transportMode = transportMode.value
  if (/^\d{4}-\d{2}-\d{2}$/.test(String(startDate.value || '').trim())) {
    options.startDate = String(startDate.value).trim()
  }
  if (people.value !== '' && people.value != null) {
    const numPeople = Number(people.value)
    if (!Number.isFinite(numPeople) || numPeople < 1 || numPeople > 30) {
      throw new Error('出行人数需在 1 ~ 30 人之间')
    }
    options.people = Math.round(numPeople)
  }
  if (originForm.lng != null && originForm.lat != null) {
    const cleanName = String(originForm.name || '').trim() || '出发点'
    const dep = String(originForm.departureTime || '').trim() || '08:00'
    if (!HHMM_RE.test(dep)) {
      throw new Error('起点出发时间需为 HH:MM 格式（如 08:00）')
    }
    options.origin = {
      name: cleanName.slice(0, 100),
      lng: originForm.lng,
      lat: originForm.lat,
      departureTime: dep,
    }
  }
  return options
}

async function onGenerateGuide() {
  const cleanPrompt = prompt.value.trim()
  if (cleanPrompt.length < 2 || cleanPrompt.length > 1000) {
    ElMessage.warning('请输入 2~1000 字的出行需求')
    return
  }
  try {
    feedback.value = ''
    const res = await tripStore.generateByAi({
      prompt: cleanPrompt,
      planMode: 'spatial_algo',
      ...tripOptions(),
      avoidCrossRiver: false,
      weights: { distance: 0.35, time: 0.25, cost: 0.2, preference: 0.2 },
    })
    if (res?.offlineDemo) ElMessage.info('已按离线示例生成日程')
    else if (!tripStore.currentTrip.days?.some((d) => d.nodes?.length)) ElMessage.warning('没有可确认的行程点，请检查输入')
    else ElMessage.success('攻略与路线已生成')
    emit('generated')
  } catch (error) {
    feedback.value = formatApiError(error, '攻略生成失败')
    ElMessage.error(feedback.value)
  }
}

async function onExtractXhs() {
  const cleanText = xhsText.value.trim()
  if (cleanText.length < 4 || cleanText.length > 8000) {
    ElMessage.warning('请粘贴 4~8000 字的游记文案')
    return
  }
  try {
    feedback.value = ''
    const res = await tripStore.generateFromXiaohongshu({
      rawText: cleanText,
      daysCount: xhsDays.value,
      ...tripOptions(),
    })
    if (res?.offlineDemo) ElMessage.info('当前显示离线演示成图')
    else if (!tripStore.currentTrip.days?.some((d) => d.nodes?.length)) ElMessage.warning('没有可确认的地点，请补充地名')
    else ElMessage.success('已从文案抽取地点并成图')
    emit('generated')
  } catch (error) {
    feedback.value = formatApiError(error, '文案成图失败')
    ElMessage.error(feedback.value)
  }
}
</script>

<style scoped>
.planner-feedback { margin: 0; padding: 10px 12px; border: 1.5px solid #af7130; border-radius: 10px; color: #633904; background: #fff4dc; font-size: 13.5px; }
.ai-panel {
  height: 100%;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding-right: 4px;
}

.trip-settings {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 12px 14px;
}

.trip-settings label {
  display: grid;
  gap: 5px;
  min-width: 0;
  font-size: 14px;
  font-weight: 700;
}

.trip-settings input, .trip-settings select {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  padding: 8px 10px;
  border: 2px solid var(--ink);
  border-radius: 10px;
  background: #fff;
  color: var(--ink);
  font-size: 14px;
}

.trip-settings small { grid-column: 1 / -1; font-size: 12.5px; color: var(--muted); }

.origin-setting-block {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding-top: 6px;
  border-top: 1.5px dashed rgba(16, 34, 63, 0.18);
}

.origin-setting-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
}

.origin-quick-btns {
  display: inline-flex;
  gap: 5px;
}

.origin-mini-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #F4F9FF;
  color: var(--ink);
  font-size: 12px;
  font-weight: 700;
  padding: 2px 9px;
  cursor: pointer;
}

.origin-mini-btn.pick {
  background: #FFF2E8;
}

.origin-mini-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.origin-detail-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  border: 1.5px solid #1B8A61;
  border-radius: 10px;
  background: #E6F9F1;
}

.origin-name-input {
  flex: 1 1 130px;
  padding: 4px 8px !important;
  font-size: 13px !important;
}

.origin-time-label {
  display: inline-flex !important;
  flex-direction: row;
  align-items: center;
  gap: 4px !important;
  font-size: 12.5px !important;
  font-weight: 700;
}

.origin-time-label input {
  width: auto !important;
  padding: 4px 6px !important;
  font-size: 12.5px !important;
}

.origin-coord {
  font-size: 10.5px;
  color: #0F5132;
}

.origin-clear-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: 11.5px;
  font-weight: 700;
  padding: 2px 8px;
  cursor: pointer;
}

.panel-box {
  overflow: hidden;
}

.box-header {
  padding: 11px 14px;
  border-bottom: 2.5px solid var(--ink);
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 15.5px;
}

.sky-bar {
  background: #DCEBFF;
}

.peach-bar {
  background: #FFE5CE;
}

.mini-tag {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--muted);
}

.box-body {
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.box-body :deep(.el-textarea__inner) {
  font-size: 14px;
  line-height: 1.5;
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.preset-chip {
  padding: 5px 12px;
  font-size: 13.5px;
  border-width: 2px;
}

.action-btn {
  width: 100%;
  padding: 11px 16px;
  font-size: 15px;
}

.xhs-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.days-picker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.days-label {
  font-size: 14px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}

.xhs-btn {
  flex: 1;
  padding: 10px 14px;
  font-size: 15px;
}
</style>
