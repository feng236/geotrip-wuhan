<template>
  <div class="ai-panel px-scroll">
    <div class="plan-intro">
      <h2>你想怎么安排行程？</h2>
      <div class="plan-methods" role="group" aria-label="规划方式">
        <button type="button" class="plan-method" :aria-pressed="method === 'guide'" :disabled="submitting" @click="chooseMethod('guide')">
          <strong>按需求规划</strong>
          <span>从零开始，告诉我们你想怎么玩</span>
        </button>
        <button type="button" class="plan-method" :aria-pressed="method === 'notes'" :disabled="submitting" @click="chooseMethod('notes')">
          <strong>从游记整理</strong>
          <span>已有攻略或笔记，把地点排成日程</span>
        </button>
      </div>
    </div>

    <p v-if="feedback" class="planner-feedback" role="status">{{ feedback }}</p>
    <details ref="settingsRef" class="planner-settings">
      <summary>
        <strong>出行设置</strong>
        <span>日期、人数、预算、交通方式和起点</span>
        <span v-if="settingsSummary" class="settings-summary">{{ settingsSummary }}</span>
      </summary>
      <div class="trip-settings">
      <label for="trip-budget">
        <span>行程总预算（元）</span>
        <input id="trip-budget" v-model.number="totalBudget" type="number" min="0" max="99999999.99" step="0.01" placeholder="可不填" />
      </label>
      <label for="trip-transport">
        <span>出行方式</span>
        <select id="trip-transport" v-model="transportMode">
          <option value="">自动选择</option>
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
        <input id="trip-people" v-model.number="people" type="number" min="1" max="30" step="1" placeholder="可不填" />
      </label>

      <div class="origin-setting-block">
        <div class="origin-setting-head">
          <span>首日出发起点（选填）</span>
          <div class="origin-quick-btns">
            <button type="button" class="origin-mini-btn" :disabled="locatingOrigin" @click="locateOrigin">
              {{ locatingOrigin ? '正在定位…' : '用当前位置' }}
            </button>
            <button type="button" class="origin-mini-btn pick" @click="pickOriginOnMap">
              在地图上选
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
          <span class="origin-coord">经纬度 {{ Number(originForm.lng).toFixed(4) }}, {{ Number(originForm.lat).toFixed(4) }}</span>
          <button type="button" class="origin-clear-btn" @click="clearOriginSelection">清除起点</button>
        </div>
      </div>

      <small>这些选项可以不填。这里选好的条件会用于规划，也可以直接在下方写出你的偏好。</small>
      </div>
    </details>
    <section v-if="method === 'guide'" key="guide" class="px-card-sm panel-box">
      <div class="box-header sky-bar">
        <label for="guide-prompt">你想在武汉怎么玩？</label>
      </div>

      <div class="box-body">
        <p class="field-help">写下想去的地方、游玩天数或同行的人，不必按固定格式填写。</p>
        <el-input
          id="guide-prompt"
          v-model="prompt"
          type="textarea"
          :rows="3"
          maxlength="1000"
          placeholder="例如：和父母在武汉玩三天，想去黄鹤楼，行程别太赶。"
        />
        <div class="preset-row" aria-label="出行需求示例">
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

        <button
          type="button"
          class="px-pill-btn px-pill-orange action-btn"
          :disabled="submitting || tripStore.loading"
          @click="onGenerateGuide"
        >
          {{ tripStore.loading ? '正在安排行程…' : '生成行程' }}
        </button>
      </div>
    </section>

    <section v-else key="notes" class="px-card-sm panel-box">
      <div class="box-header peach-bar">
        <label for="notes-text">粘贴游记或攻略正文</label>
      </div>

      <div class="box-body">
        <p class="field-help">自己的笔记或网上的攻略都可以。请粘贴文字，不要只放链接。</p>
        <el-input
          id="notes-text"
          v-model="xhsText"
          type="textarea"
          :rows="4"
          maxlength="8000"
          placeholder="例如：第一天上午去黄鹤楼，下午去省博。第二天逛东湖。"
        />
        <button type="button" class="example-link" @click="xhsText = notesExample">填入游记示例</button>
        <div class="xhs-actions">
          <div class="days-picker">
            <label for="notes-days" class="days-label">行程天数</label>
            <el-input-number id="notes-days" v-model="xhsDays" :min="1" :max="7" :step-strictly="true" />
          </div>
          <button
            type="button"
            class="px-pill-btn px-pill-yellow xhs-btn"
            :disabled="submitting || tripStore.loading"
            @click="onExtractXhs"
          >
            {{ tripStore.loading ? '正在整理游记…' : '整理成行程' }}
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'
import { formatApiError } from '../../api/http'
import { HHMM_RE, getTripOrigin } from '../../data/tripEdits'
import { WUHAN_TRANSIT_HUBS, getUserBrowserPosition, findNearestBuiltinTransit } from '../../data/wuhanPlaces'
import { reverseGeocodeByAmap } from '../../data/nearbyHotels'

const emit = defineEmits(['generated', 'pick-origin'])
const props = defineProps({ confirmReplace: { type: Function, required: true } })

const tripStore = useTripStore()
const mapStore = useMapStore()
const feedback = ref('')
const method = ref('guide')
const settingsRef = ref(null)
const submitting = ref(false)

function chooseMethod(value) {
  method.value = value
  feedback.value = ''
}

const presets = [
  { label: '带父母慢游', text: '武汉玩三天，带父母，预算2000元，想去黄鹤楼，吃武汉早餐，行程别太赶。' },
  { label: '两天逛东湖', text: '武汉玩两天，想去东湖绿道和湖北省博物馆，喜欢散步。' },
  { label: '经典景点', text: '武汉玩两天，想去晴川阁、江汉关和湖北省博物馆。' },
]

const prompt = ref('')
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
const settingsSummary = computed(() => [
  startDate.value,
  people.value === '' ? '' : `${people.value} 人`,
  totalBudget.value === '' ? '' : `总预算 ${totalBudget.value} 元`,
  { transit: '公交／地铁', walking: '步行', driving: '驾车／打车' }[transportMode.value],
  originForm.lng == null ? '' : `起点：${originForm.name || '地图选点'}`,
].filter(Boolean).join(' · '))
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
watch(() => mapStore.aiOriginDraft, async (draft) => {
  if (!draft) return
  const pickedNewPosition = originForm.lng !== draft.lng || originForm.lat !== draft.lat
  if (settingsRef.value) settingsRef.value.open = true
  applyOriginToForm(
    {
      name: draft.name,
      lng: draft.lng,
      lat: draft.lat,
      departureTime: originForm.departureTime || draft.departureTime || '08:00',
    },
    '__custom__'
  )
  if (pickedNewPosition && window.matchMedia('(max-width: 960px)').matches) {
    await nextTick()
    const nameInput = settingsRef.value?.querySelector('.origin-name-input')
    nameInput?.scrollIntoView({ block: 'center' })
  }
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
  try {
    const res = await getUserBrowserPosition()
    if (!res.ok) {
      ElMessage.warning(res.message)
      return
    }
    const { lng, lat } = res.location
    const nearby = findNearestBuiltinTransit(lng, lat, { maxRadius: 1000, limit: 1 })[0]
    const fallbackName = nearby ? `${nearby.name}附近` : '我的当前位置'
    const geo = await reverseGeocodeByAmap({
      lng, lat,
      key: import.meta.env.VITE_AMAP_JS_KEY,
      securityCode: import.meta.env.VITE_AMAP_SECURITY_CODE,
      AMapInstance: mapStore.AMapRef,
    })
    applyOriginToForm({ name: geo?.name || fallbackName, lng, lat,
      departureTime: originForm.departureTime || '08:00' }, '__custom__')
    ElMessage.success('已填入当前位置作为首日出发起点')
  } finally {
    locatingOrigin.value = false
  }
}

function pickOriginOnMap() {
  mapStore.setPickMode(true, 'ai_origin')
  emit('pick-origin')
}

function clearOriginSelection() {
  mapStore.clearAiOriginDraft()
  applyOriginToForm(null)
}

const notesExample = '第一天上午去黄鹤楼，下午去省博和东湖绿道。第二天逛古德寺和汉口江滩。'
const xhsText = ref('')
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
  if (submitting.value || tripStore.loading) return
  const cleanPrompt = prompt.value.trim()
  if (cleanPrompt.length < 2 || cleanPrompt.length > 1000) {
    feedback.value = '请输入 2~1000 字的出行需求，例如「三天游武汉，想去黄鹤楼和省博」。'
    ElMessage.warning('请输入 2~1000 字的出行需求')
    document.getElementById('guide-prompt')?.focus()
    return
  }
  submitting.value = true
  try {
    const options = tripOptions()
    if (!(await props.confirmReplace())) return
    feedback.value = ''
    const res = await tripStore.generateByAi({
      prompt: cleanPrompt,
      planMode: 'ai_direct',
      ...options,
      weights: { distance: 0.35, time: 0.25, cost: 0.2, preference: 0.2 },
    })
    if (res?.noStops) {
      feedback.value = res.message || '没找到能安排的地点。试着加一个明确的武汉地名或调整预算。原行程没有改动。'
      return
    }
    if (res?.offlineDemo) ElMessage.info('在线规划暂不可用，正在展示离线示例')
    else ElMessage.success('攻略与路线已生成')
    emit('generated')
  } catch (error) {
    feedback.value = formatApiError(error, '攻略生成失败')
    ElMessage.error(feedback.value)
  } finally {
    submitting.value = false
  }
}

async function onExtractXhs() {
  if (submitting.value || tripStore.loading) return
  const cleanText = xhsText.value.trim()
  if (cleanText.length < 4 || cleanText.length > 8000) {
    feedback.value = '请粘贴 4~8000 字的游记或攻略正文后再整理。'
    ElMessage.warning('请粘贴 4~8000 字的游记文案')
    document.getElementById('notes-text')?.focus()
    return
  }
  if (/^https?:\/\/\S+$/i.test(cleanText)) {
    feedback.value = '请复制游记正文。这里只能读取粘贴的文字，不会打开链接。'
    ElMessage.warning('请粘贴游记文字正文，不要只放链接')
    document.getElementById('notes-text')?.focus()
    return
  }
  submitting.value = true
  try {
    const options = tripOptions()
    if (!(await props.confirmReplace())) return
    feedback.value = ''
    const res = await tripStore.generateFromXiaohongshu({
      rawText: cleanText,
      daysCount: xhsDays.value,
      ...options,
    })
    if (res?.noStops) {
      feedback.value = res.message || '没找到可以安排的武汉地点。请补充具体地名。原行程没有改动。'
      return
    }
    if (res?.offlineDemo) ElMessage.info('在线整理暂不可用，正在展示离线示例')
    else ElMessage.success('已将游记整理成行程')
    emit('generated')
  } catch (error) {
    feedback.value = formatApiError(error, '游记整理失败')
    ElMessage.error(feedback.value)
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.planner-feedback { margin: 0; padding: 10px 12px; border: 1.5px solid #af7130; border-radius: 10px; color: #633904; background: #fff4dc; font-size: var(--text-body); }
.ai-panel {
  height: 100%;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding-right: 4px;
}

.ai-panel > * { flex-shrink: 0; }
.plan-intro h2 { margin: 0 0 10px; font-size: 1.25rem; line-height: 1.35; }
.plan-methods { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.plan-method {
  display: grid;
  align-content: start;
  gap: 4px;
  min-width: 0;
  padding: 10px 12px;
  color: var(--ink);
  background: #fff;
  border: 2px solid #8299b9;
  border-radius: 12px;
  text-align: left;
  cursor: pointer;
}
.plan-method[aria-pressed="true"] { background: #fff8e5; border-color: var(--ink); box-shadow: inset 0 -3px #f6bf62; }
.plan-method:disabled { cursor: wait; }
.plan-method strong { font-size: 1rem; }
.plan-method span, .field-help { font-size: var(--text-detail); color: var(--muted); line-height: 1.55; }
.field-help { margin: 0; }

.planner-settings { background: #f8fbff; border: 1.5px solid #8299b9; border-radius: 12px; }
.planner-settings summary { padding: 8px 12px; color: var(--ink); cursor: pointer; }
.planner-settings summary strong { font-size: var(--text-body); margin-right: 8px; }
.planner-settings summary span { font-size: var(--text-detail); color: var(--muted); }
.planner-settings .settings-summary { display: block; margin: 4px 0 0 1em; color: var(--ink); overflow-wrap: anywhere; }
.planner-settings[open] summary { border-bottom: 1px solid #cbd8e9; }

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
  font-size: var(--text-body);
  font-weight: 700;
}

.trip-settings input, .trip-settings select {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  height: 42px;
  line-height: 1.2;
  padding: 8px 10px;
  border: 2px solid var(--ink);
  border-radius: 10px;
  background: #fff;
  color: var(--ink);
  font-size: var(--text-input);
}

.trip-settings small { grid-column: 1 / -1; font-size: var(--text-detail); color: var(--muted); }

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
  font-size: var(--text-body);
  font-weight: 700;
  color: var(--ink);
}

.origin-quick-btns {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 5px;
}

.origin-mini-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #F4F9FF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 5px 9px;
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
  height: 34px !important;
  padding: 4px 8px !important;
}

.origin-time-label {
  display: inline-flex !important;
  flex-direction: row;
  align-items: center;
  gap: 4px !important;
  font-size: var(--text-detail);
  font-weight: 700;
}

.origin-time-label input {
  width: auto !important;
  height: 34px !important;
  padding: 4px 6px !important;
  font-size: var(--text-input);
}

.origin-coord {
  font-size: var(--text-detail);
  font-variant-numeric: tabular-nums;
  color: #0F5132;
}

.origin-clear-btn {
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: #FFFFFF;
  color: var(--ink);
  font-size: var(--text-detail);
  font-weight: 700;
  padding: 4px 8px;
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
  font-size: 1.0625rem;
  font-weight: 700;
}

.sky-bar {
  background: #DCEBFF;
}

.peach-bar {
  background: #FFE5CE;
}

.box-body {
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.box-body :deep(.el-textarea__inner) {
  font-size: var(--text-input);
  line-height: 1.5;
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.preset-chip {
  padding: 5px 12px;
  font-size: var(--text-detail);
  border-width: 2px;
}

.action-btn {
  width: 100%;
  padding: 11px 16px;
  font-size: var(--text-input);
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
  font-size: var(--text-body);
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}

.xhs-btn {
  flex: 1;
  padding: 10px 14px;
  font-size: var(--text-input);
}

.example-link {
  align-self: start;
  padding: 2px 0;
  background: none;
  border: 0;
  color: #19538b;
  font-size: var(--text-detail);
  font-weight: 700;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

@media (max-width: 520px) {
  .plan-method { padding: 8px; }
  .box-body, .trip-settings { padding: 12px; }
  .box-header { padding: 9px 12px; }
  .xhs-btn { flex-basis: 100%; }
}
@media (max-width: 960px) {
  .ai-panel { height: auto; overflow: visible; padding-right: 0; }
}
</style>
