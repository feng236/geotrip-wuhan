<template>
  <div class="workspace dot-grid">
    <!-- 顶部 Ren Halloway 风格导航条 -->
    <header class="top-bar">
      <div class="brand-cluster">
        <NavigatePill label="navigate" :items="navItems" compact @select="onNavAction" />

        <div class="brand-title">
          <strong>智迹·武汉</strong>
          <span class="px-mono sub-badge">GEOTRIP</span>
        </div>

        <div class="trip-title-edit">
          <input
            v-if="editingTitle"
            ref="titleInputRef"
            v-model="titleDraft"
            type="text"
            class="trip-title-input"
            maxlength="128"
            aria-label="编辑行程标题"
            @keydown.enter="commitTitleEdit"
            @keydown.esc="editingTitle = false"
            @blur="commitTitleEdit"
          />
          <button
            v-else
            type="button"
            class="trip-title-btn"
            title="点击修改行程标题"
            @click="startEditTitle"
          >
            <span class="trip-title-txt">{{ tripStore.currentTrip.title || '智迹·武汉定制行程' }}</span>
            <span class="edit-icon" aria-hidden="true">✎</span>
          </button>
        </div>

        <span
          v-if="tripStore.currentTrip.optimizationMetrics?.distanceReductionPct > 0"
          class="metric-pill"
        >
          里程优化 -{{ tripStore.currentTrip.optimizationMetrics.distanceReductionPct }}%
        </span>
      </div>

      <div class="actions-cluster">
        <span class="trip-save-state" :class="{ 'state-dirty': tripStore.isDirty }" role="status">{{ saveStateText }}</span>
        <select
          class="preset-select"
          :value="tripStore.currentTrip.id"
          aria-label="切换行程存档"
          @change="handleSwitch($event.target)"
        >
          <option value="" disabled>选择行程存档</option>
          <option v-for="t in tripStore.remoteTrips" :key="t.tripId" :value="`saved-${t.tripId}`">
            {{ t.title }}
          </option>
          <option v-for="t in tripStore.savedTrips" :key="t.id || t.title" :value="t.id">
            {{ t.title }}
          </option>
        </select>

        <button
          v-if="canDeleteRemote"
          type="button"
          class="px-pill-btn px-pill-peach delete-btn"
          :disabled="deleting"
          title="删除当前数据库行程存档"
          @click="handleDeleteCurrent"
        >
          {{ deleting ? '删除中...' : '删除' }}
        </button>

        <button
          type="button"
          class="px-pill-btn save-btn"
          :class="tripStore.isDirty ? 'px-pill-orange' : 'px-pill-yellow'"
          :disabled="saving"
          :title="tripStore.isDirty ? '当前行程有未保存修改，请点击保存' : '保存当前行程'"
          @click="handleSave"
        >
          {{ saving ? '保存中...' : (tripStore.isDirty ? '保存行程 *' : '保存行程') }}
        </button>

        <span class="user-chip px-mono">{{ authStore.username }}</span>
      </div>
    </header>

    <!-- 左控右图工作台主体 -->
    <main class="main-split">
      <aside class="left-panel">
        <!-- 左侧正上方双核心功能卡片切换栏 -->
        <div class="left-mode-switcher" role="tablist" aria-label="核心功能切换">
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'schedule'"
            class="mode-feature-card"
            :class="{ 'is-active is-sky': activeTab === 'schedule' }"
            @click="activeTab = 'schedule'"
          >
            <span class="mode-icon-box" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="4" width="18" height="18" rx="3" />
                <line x1="16" y1="2" x2="16" y2="6" />
                <line x1="8" y1="2" x2="8" y2="6" />
                <line x1="3" y1="10" x2="21" y2="10" />
              </svg>
            </span>
            <span class="mode-card-text">
              <strong>每日日程</strong>
              <small>{{ tripStore.currentTrip.days?.length || 0 }} 天 · {{ totalStopsCount }} 站</small>
            </span>
          </button>

          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'ai'"
            class="mode-feature-card"
            :class="{ 'is-active is-orange': activeTab === 'ai' }"
            @click="activeTab = 'ai'"
          >
            <span class="mode-icon-box" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 3l1.9 5.5L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.5L12 3z" />
                <path d="M5 18l.7 1.8L7.5 20.5l-1.8.7L5 23l-.7-1.8L2.5 20.5l1.8-.7L5 18z" />
              </svg>
            </span>
            <span class="mode-card-text">
              <strong>AI 与小红书</strong>
              <small>智能生成 · 游记成图</small>
            </span>
          </button>
        </div>

        <div class="left-panel-body">
          <TripSchedulePanel v-show="activeTab === 'schedule'" />
          <AiPlannerPanel v-show="activeTab === 'ai'" @generated="onGuideGenerated" />
        </div>
      </aside>

      <section class="right-map">
        <MapStage />
      </section>
    </main>

    <!-- 像素导出预览模态框（无后端时仍可完整导出查看） -->
    <div v-if="exportPreview.open" class="modal-mask" @click.self="exportPreview.open = false">
      <div class="modal-box px-card">
        <div class="modal-head">
          <strong>{{ exportPreview.title }}</strong>
          <div class="modal-btns">
            <button type="button" class="px-pill-btn px-pill-orange m-btn" @click="downloadLocalFile">下载文件</button>
            <button type="button" class="px-pill-btn px-pill-white m-btn" @click="exportPreview.open = false">关闭</button>
          </div>
        </div>
        <pre class="modal-pre px-scroll">{{ exportPreview.content }}</pre>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useTripStore } from '../stores/tripStore'
import { useAuthStore } from '../stores/authStore'
import http, { formatApiError } from '../api/http'
import { buildWuhanMapSvg } from '../data/wuhanScenicCards'
import { formatDayDate, formatTransitRoute, getTripOrigin } from '../data/tripEdits'
import NavigatePill from '../components/common/NavigatePill.vue'
import AiPlannerPanel from '../components/ai/AiPlannerPanel.vue'
import TripSchedulePanel from '../components/trip/TripSchedulePanel.vue'
import MapStage from '../components/map/MapStage.vue'

const router = useRouter()
const tripStore = useTripStore()
const authStore = useAuthStore()

// 进入主工作台默认直接展示每日日程
const activeTab = ref('schedule')
const saving = ref(false)
const deleting = ref(false)
const editingTitle = ref(false)
const titleDraft = ref('')
const titleInputRef = ref(null)

const totalStopsCount = computed(() =>
  (tripStore.currentTrip.days || []).reduce((sum, day) => sum + (day.nodes?.length || 0), 0)
)

/* 生成行程后回到日程页（天气与雨天替补已随日程卡按天展示） */
function onGuideGenerated() {
  activeTab.value = 'schedule'
}

function startEditTitle() {
  titleDraft.value = tripStore.currentTrip.title || ''
  editingTitle.value = true
  nextTick(() => titleInputRef.value?.focus())
}

function commitTitleEdit() {
  if (!editingTitle.value) return
  editingTitle.value = false
  tripStore.updateTripTitle(titleDraft.value)
}

const canDeleteRemote = computed(
  () =>
    !authStore.isDemoMode &&
    Boolean(tripStore.currentTrip?.tripId) &&
    String(tripStore.currentTrip?.id || '').startsWith('saved-')
)
const saveStateText = computed(() => {
  if (tripStore.isDirty) return '有未保存修改'
  if (tripStore.currentTrip.tripId) return '已保存版本'
  if (tripStore.currentTrip.id?.startsWith('preset-')) return '内置模板'
  return '未保存行程'
})

async function confirmDiscardEdits() {
  if (!tripStore.isDirty) return true
  try {
    await ElMessageBox.confirm('当前修改尚未保存。继续后将保留原存档，放弃这次修改。', '放弃未保存修改？', {
      confirmButtonText: '放弃修改', cancelButtonText: '继续编辑', type: 'warning',
    })
    return true
  } catch {
    return false
  }
}

function onBeforeUnload(event) {
  if (!tripStore.isDirty) return
  event.preventDefault()
  event.returnValue = ''
}

function onKeyDown(e) {
  if (e.key === 'Escape' && exportPreview.open) {
    exportPreview.open = false
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('beforeunload', onBeforeUnload)
  void tripStore.loadPoiCatalog()
  try { await tripStore.loadHistory() }
  catch (error) { ElMessage.warning(formatApiError(error, '读取历史行程失败')) }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('beforeunload', onBeforeUnload)
})

const exportPreview = reactive({
  open: false,
  format: 'txt',
  title: '',
  content: '',
})

const navItems = computed(() => [
  { key: 'save', label: '保存当前行程' },
  { key: 'xlsx', label: '导出表格 (.xlsx)' },
  { key: 'txt', label: '导出攻略 (.txt)' },
  { key: 'svg', label: '导出矢量图 (.svg)' },
  { key: 'logout', label: '返回登录与风景画廊' },
])

async function onNavAction(item) {
  if (item.key === 'save') handleSave()
  else if (item.key === 'xlsx' || item.key === 'txt' || item.key === 'svg') handleExport(item.key)
  else if (item.key === 'logout') {
    if (!await confirmDiscardEdits()) return
    authStore.logout()
    router.push('/login')
  }
}

async function handleSave() {
  if (saving.value) return
  saving.value = true
  try {
    const res = await tripStore.saveCurrentTrip()
    ElMessage.success(res?.offlineDemo ? '已保存至本地演示存档' : '行程与内置矢量成图已保存至数据库')
  } catch (error) {
    ElMessage.error(formatApiError(error, '保存行程失败'))
  } finally {
    saving.value = false
  }
}

async function handleSwitch(select) {
  const nextId = select.value
  const currentId = tripStore.currentTrip.id
  select.value = currentId
  if (nextId === currentId || !await confirmDiscardEdits()) return
  try { await tripStore.switchPresetTrip(nextId) }
  catch (error) { ElMessage.error(formatApiError(error, '读取行程失败')) }
}

async function handleDeleteCurrent() {
  if (!canDeleteRemote.value || deleting.value) return
  const targetId = tripStore.currentTrip.tripId
  const targetTitle = tripStore.currentTrip.title || `#${targetId}`
  try {
    await ElMessageBox.confirm(
      `确定要删除历史行程「${targetTitle}」吗？删除后将无法恢复。`,
      '删除行程存档',
      {
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        type: 'warning',
      }
    )
  } catch (action) {
    if (action === 'cancel' || action === 'close') return
    return
  }
  deleting.value = true
  try {
    await tripStore.deleteRemoteTrip(targetId)
    ElMessage.success('已删除该历史行程')
  } catch (error) {
    ElMessage.error(formatApiError(error, '删除历史行程失败'))
  } finally {
    deleting.value = false
  }
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

async function handleExport(format) {
  if (!authStore.isDemoMode) {
    let tripId = tripStore.currentTrip.tripId
    if (!tripId || tripStore.isDirty) {
      const promptText = !tripId
        ? '当前行程尚未保存至数据库，是否先保存再导出最新文件？'
        : '当前行程有未保存的修改，继续导出前需要先保存最新版本，是否保存并导出？'
      try {
        await ElMessageBox.confirm(promptText, '保存后导出', {
          confirmButtonText: '保存并导出',
          cancelButtonText: '取消',
          type: 'info',
        })
        await tripStore.saveCurrentTrip()
        tripId = tripStore.currentTrip.tripId
      } catch (action) {
        if (action === 'cancel' || action === 'close') return
        ElMessage.error(formatApiError(action, '保存行程失败，无法导出'))
        return
      }
    }
    if (!tripId) {
      ElMessage.error('未获取到行程 ID，无法导出')
      return
    }
    try {
      const response = await http.get(`/trips/${tripId}/export`, {
        params: { format }, responseType: 'blob', silentError: true,
      })
      downloadBlob(response.data, `${tripStore.currentTrip.title || 'geotrip-wuhan'}.${format}`)
    } catch (error) {
      ElMessage.error(formatApiError(error, '导出行程失败'))
    }
    return
  }

  if (format === 'svg') {
    const raw = buildWuhanMapSvg(tripStore.currentTrip, { mode: 'vector' })
    const blob = new Blob([raw], { type: 'image/svg+xml;charset=utf-8' })
    downloadBlob(blob, `${tripStore.currentTrip.title || 'wuhan-route'}.svg`)
    ElMessage.success('已下载像素矢量图 (.svg)')
    return
  }

  const lines = []
  const csvCell = (val) => `"${String(val ?? '').replace(/\r?\n/g, ' ').replaceAll('"', '""')}"`
  if (format === 'xlsx') {
    lines.push('天数,日期,序号,时间,景点名称,门票(元),游览时长(分),攻略建议')
    ;(tripStore.currentTrip.days || []).forEach((d) => {
      const dateStr = formatDayDate(tripStore.currentTrip.startDate, d.dayIndex)?.full || ''
      ;(d.nodes || []).forEach((n, idx) => {
        lines.push([
          `Day ${d.dayIndex}`,
          csvCell(dateStr),
          idx + 1,
          n.startTime || '09:00',
          csvCell(n.name),
          n.ticketPrice || 0,
          n.visitDurationMin || 90,
          csvCell(n.guideText || ''),
        ].join(','))
      })
    })
    exportPreview.format = 'csv'
    exportPreview.title = '行程表导出预览（可直接下载为 CSV / 表格）'
  } else {
    lines.push(`=== ${tripStore.currentTrip.title} ===`)
    if (tripStore.currentTrip.startDate) lines.push(`出发日期：${tripStore.currentTrip.startDate}`)
    lines.push(tripStore.currentTrip.summaryText || '')
    lines.push('')
    ;(tripStore.currentTrip.days || []).forEach((d) => {
      const dInfo = formatDayDate(d.date || tripStore.currentTrip.startDate, d.dayIndex)
      const dateSuffix = dInfo ? ` (${dInfo.full})` : ''
      lines.push(`--- Day ${d.dayIndex}${dateSuffix}: ${d.zoneSummary} (${d.dayTitle || ''}) ---`)
      const origin = d.dayIndex === 1 ? getTripOrigin(tripStore.currentTrip) : null
      if (origin) {
        const leg = d.originRoute
        const transit = formatTransitRoute(leg)
        const legDesc = leg
          ? `前往第 1 站约 ${leg.durationMin} 分钟${leg.estimatedCost != null ? `，交通费 ${leg.estimatedCost} 元` : '，交通费待重算'}${transit?.linesText ? `（${transit.linesText}）` : ''}`
          : '首段接驳待重算'
        lines.push(`0. [起点出发 ${origin.departureTime || '08:00'}] ${origin.name}（${legDesc}）`)
      }
      ;(d.nodes || []).forEach((n, idx) => {
        lines.push(`${idx + 1}. [${n.startTime}] ${n.name} | 门票 ${n.ticketPrice || 0}元 | 时长 ${n.visitDurationMin || 90}分`)
        lines.push(`   攻略：${n.guideText || ''}`)
      })
    })
    exportPreview.format = 'txt'
    exportPreview.title = '武汉攻略文本导出预览 (.txt)'
  }
  exportPreview.content = lines.join('\n')
  exportPreview.open = true
}

function downloadLocalFile() {
  const isCsv = exportPreview.format === 'csv'
  const content = isCsv ? `\uFEFF${exportPreview.content}` : exportPreview.content
  const mime = isCsv ? 'text/csv;charset=utf-8' : 'text/plain;charset=utf-8'
  const blob = new Blob([content], { type: mime })
  downloadBlob(blob, `${tripStore.currentTrip.title || 'geotrip-wuhan'}.${exportPreview.format}`)
  exportPreview.open = false
  ElMessage.success(`已导出 .${exportPreview.format} 文件`)
}
</script>

<style scoped>
.workspace {
  display: flex;
  flex-direction: column;
  height: 100vh;
  overflow: hidden;
}

.top-bar {
  padding: 10px 18px;
  border-bottom: 3px solid var(--ink);
  background: #FFFFFF;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  z-index: 60;
}

.brand-cluster {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.brand-title {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-size: 19px;
}

.sub-badge {
  font-size: 12px;
  color: var(--sky);
}

.trip-title-edit {
  display: inline-flex;
  align-items: center;
  min-width: 0;
}

.trip-title-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 260px;
  padding: 5px 12px;
  border: 2px dashed rgba(16, 34, 63, 0.35);
  border-radius: 9999px;
  background: #F4F9FF;
  color: var(--ink);
  font-family: inherit;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
}

.trip-title-btn:hover {
  border-style: solid;
  border-color: var(--ink);
  background: #FFFBE6;
}

.trip-title-txt {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.edit-icon {
  font-size: 13px;
  color: var(--muted);
  flex-shrink: 0;
}

.trip-title-input {
  width: 240px;
  padding: 5px 10px;
  border: 2px solid var(--ink);
  border-radius: 9999px;
  font-family: inherit;
  font-size: 14px;
  font-weight: 700;
  color: var(--ink);
  background: #FFFBE6;
}

.metric-pill {
  font-size: 13px;
  font-weight: 700;
  padding: 5px 12px;
  border-radius: 9999px;
  border: 2px solid var(--ink);
  background: #ECFAF3;
  color: #166534;
}

/* ---- 天气胶囊与雨天替补已迁到日程卡（TripSchedulePanel）按天展示 ---- */

.actions-cluster {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.trip-save-state {
  padding: 4px 10px;
  border: 1.5px solid currentColor;
  border-radius: 10px;
  color: var(--muted);
  background: #fff;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.trip-save-state.state-dirty { color: #913a16; background: #fff3dd; }

.preset-select {
  border: 2px solid var(--ink);
  border-radius: 9999px;
  padding: 6px 12px;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
  background: #FFFFFF;
  max-width: 210px;
}

.save-btn,
.delete-btn {
  padding: 6px 14px;
  font-size: 13.5px;
  border-width: 2.5px;
}

.user-chip {
  font-size: 12px;
  padding: 5px 11px;
  border: 2px solid var(--ink);
  border-radius: 9999px;
  background: var(--bg);
}

.main-split {
  flex: 1;
  min-height: 0;
  display: flex;
  gap: 16px;
  padding: 14px 18px 18px;
}

.left-panel {
  width: clamp(500px, 39vw, 600px);
  max-width: 49vw;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow: visible;
}

.left-mode-switcher {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  flex-shrink: 0;
}

.mode-feature-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  background: #FFFFFF;
  color: var(--ink);
  text-align: left;
  cursor: pointer;
  box-shadow: 2px 2px 0 rgba(16, 34, 63, 0.2);
  transition: transform 0.16s ease, box-shadow 0.16s ease, background-color 0.16s ease;
}

.mode-feature-card:hover {
  transform: translate(-1px, -1px);
  box-shadow: 3px 3px 0 var(--ink);
}

.mode-feature-card.is-active {
  transform: translate(-2px, -2px);
  box-shadow: 4px 4px 0 var(--ink);
}

.mode-feature-card.is-active.is-sky {
  background: var(--sky);
  color: #FFFFFF;
}

.mode-feature-card.is-active.is-orange {
  background: var(--accent);
  color: #0B1830;
}

.mode-icon-box {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  border: 2px solid var(--ink);
  background: rgba(255, 255, 255, 0.9);
  color: var(--ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.mode-card-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.mode-card-text strong {
  font-size: 16px;
  line-height: 1.2;
}

.mode-card-text small {
  font-size: 12.5px;
  opacity: 0.85;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.left-panel-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.right-map {
  flex: 1;
  min-width: 0;
  min-height: 0;
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: rgba(16, 34, 63, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-box {
  width: 100%;
  max-width: 680px;
  max-height: 82vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.modal-head {
  padding: 12px 16px;
  border-bottom: 2.5px solid var(--ink);
  background: #FFFBE6;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.modal-btns {
  display: flex;
  gap: 8px;
}

.m-btn {
  padding: 5px 12px;
  font-size: 12px;
  border-width: 2px;
}

.modal-pre {
  margin: 0;
  padding: 14px;
  overflow: auto;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
}

@media (max-width: 960px) {
  .workspace {
    height: auto;
    min-height: 100vh;
    overflow-y: auto;
  }
  .main-split {
    flex-direction: column;
  }
  .left-panel {
    width: 100%;
    max-width: 100%;
    height: 620px;
  }
  .right-map {
    height: 520px;
  }
}

@media (max-width: 520px) {
  .top-bar { padding: 8px 10px; gap: 6px; }
  .actions-cluster { width: 100%; }
  .preset-select { flex: 1 1 130px; min-width: 0; max-width: 100%; }
  .right-map { min-height: 340px; height: 55svh; }
}
</style>
