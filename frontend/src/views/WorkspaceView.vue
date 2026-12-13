<template>
  <div class="workspace dot-grid">

    <header class="top-bar">
      <div class="brand-cluster">
        <NavigatePill label="菜单" :items="navItems" compact @select="onNavAction" />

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
            :title="tripStore.currentTrip.title || '点击修改行程标题'"
            @click="startEditTitle"
          >
            <span class="trip-title-txt">{{ tripStore.currentTrip.title || '智迹·武汉定制行程' }}</span>
            <span class="edit-icon" aria-hidden="true">✎</span>
          </button>
        </div>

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

        <span class="user-chip">{{ authStore.username }}</span>
      </div>
    </header>

    <main class="main-split">
      <aside class="left-panel" :class="{ 'is-planning': activeTab === 'ai' }">

        <nav class="left-mode-switcher" aria-label="工作台视图">
          <button
            type="button"
            :aria-pressed="activeTab !== 'ai'"
            class="mode-feature-card"
            :class="{ 'is-active is-sky': activeTab !== 'ai' }"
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
              <strong>查看行程</strong>
              <small>{{ tripStore.currentTrip.days?.length || 0 }} 天 · {{ totalStopsCount }} 站</small>
            </span>
          </button>

          <button
            type="button"
            :aria-pressed="activeTab === 'ai'"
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
              <strong>规划行程</strong>
              <small>描述需求或粘贴游记</small>
            </span>
          </button>
        </nav>

        <nav v-if="activeTab !== 'ai'" class="trip-sections" aria-label="行程内容">
          <button v-for="section in tripSections" :key="section.key" type="button"
            :aria-pressed="activeTab === section.key" @click="activeTab = section.key">{{ section.label }}</button>
        </nav>

        <div class="left-panel-body">
          <TripSchedulePanel v-show="activeTab === 'schedule'" />
          <AiPlannerPanel v-show="activeTab === 'ai'" :confirm-replace="() => confirmDiscardEdits(true)" @generated="showGeneratedSchedule" @pick-origin="showMapForPick" />
          <section v-if="activeTab === 'lodging'" class="lodging-view px-card-sm px-scroll">
            <header class="section-toolbar"><h2>住宿安排</h2><button type="button" class="section-back" @click="returnToSchedule">← 返回日程</button></header>
            <p v-if="!tripStore.currentTrip.days?.some(day => day.lodgings?.length)">还没有住宿。从地图上的景点详情打开周边酒店，再选择「加入住宿」。</p>
            <template v-for="day in tripStore.currentTrip.days" :key="day.dayIndex">
              <section v-if="day.lodgings?.length" :id="`lodging-night-${day.dayIndex}`" tabindex="-1" class="lodging-night">
                <h3>第 {{ day.dayIndex }} 晚 <small>{{ day.date || '' }}</small></h3>
                <article v-for="(hotel, index) in day.lodgings" :key="hotel.poiId || hotel.name">
                  <strong>{{ hotel.name }}</strong>
                  <span v-if="hotel.recommended">（推荐，未预订）</span>
                  <p>{{ hotel.address || '地址待确认' }}</p>
                  <label class="lodging-price">
                    {{ hotel.recommended ? '参考房价（每间每晚）' : '每间每晚' }}
                    <input type="text" inputmode="decimal" :aria-label="`${hotel.name}每间每晚房价`"
                      :value="hotel.estimatedCost ?? ''" placeholder="待确认"
                      @change="onLodgingPriceChange(day.dayIndex, index, hotel, $event)" />
                    元
                  </label>
                  <label class="lodging-price">
                    房间数
                    <input type="text" inputmode="numeric" :aria-label="`${hotel.name}房间数`"
                      :value="hotel.rooms ?? ''" :placeholder="String(Math.ceil((tripStore.currentTrip.budgetSummary?.people || 1) / 2))"
                      @change="onLodgingRoomsChange(day.dayIndex, index, hotel, $event)" />
                    间
                  </label>
                  <a v-if="hotel.navUri" :href="hotel.navUri" target="_blank" rel="noopener">地图导航</a>
                  <a v-for="link in hotel.bookingLinks" :key="link.url" :href="link.url" target="_blank" rel="noopener">{{ link.platform }}</a>
                  <button type="button" @click="tripStore.removeLodging(day.dayIndex, index)">移除住宿</button>
                </article>
              </section>
            </template>
          </section>
          <section v-if="activeTab === 'meals'" class="lodging-view px-card-sm px-scroll">
            <header class="section-toolbar"><h2>餐饮安排</h2><button type="button" class="section-back" @click="returnToSchedule">← 返回日程</button></header>
            <p v-if="!tripStore.currentTrip.days?.some(day => mealsForDay(day).length)">还没有加入餐厅。从景点详情的周边美食选择一家店即可加入。</p>
            <template v-for="day in tripStore.currentTrip.days" :key="day.dayIndex">
              <section v-if="mealsForDay(day).length" class="lodging-night">
                <h3>第 {{ day.dayIndex }} 天 <small>{{ day.date || '' }}</small></h3>
                <article v-for="meal in mealsForDay(day)" :key="meal.sortOrder">
                  <strong>{{ meal.startTime }} · {{ meal.name }}</strong>
                  <p>{{ meal.specialtyDishes || meal.address || '暂无餐厅详情' }}</p>
                  <div class="meal-meta-row">
                    <span>{{ meal.estimatedCost == null ? '餐费待核实' : `参考 ¥${meal.estimatedCost}／人` }}</span>
                    <a v-if="meal.navUri" :href="meal.navUri" target="_blank" rel="noopener">地图导航</a>
                  </div>
                </article>
              </section>
            </template>
          </section>
        </div>
      </aside>

      <section ref="mapRegion" class="right-map" aria-label="行程地图">
        <MapStage @show-lodging="showLodging" />
      </section>
    </main>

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
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useTripStore } from '../stores/tripStore'
import { useAuthStore } from '../stores/authStore'
import { formatApiError } from '../api/http'
import { useTripExport } from './useTripExport'
import NavigatePill from '../components/common/NavigatePill.vue'
import AiPlannerPanel from '../components/ai/AiPlannerPanel.vue'
import TripSchedulePanel from '../components/trip/TripSchedulePanel.vue'
import MapStage from '../components/map/MapStage.vue'

const router = useRouter()
const tripStore = useTripStore()
const authStore = useAuthStore()

const activeTab = ref('schedule')
const tripSections = [{ key: 'schedule', label: '日程' }, { key: 'lodging', label: '住宿' }, { key: 'meals', label: '餐饮' }]
async function returnToSchedule() {
  activeTab.value = 'schedule'
  await nextTick()
  const button = document.querySelector('.trip-sections button')
  button?.scrollIntoView({ block: 'nearest' })
  button?.focus({ preventScroll: true })
}
function onLodgingPriceChange(dayIndex, index, hotel, event) {
  const field = event.target
  if (!tripStore.updateLodgingPrice(dayIndex, index, field.value)) {
    ElMessage.warning('请输入非负房价，最多两位小数')
  }
  field.value = hotel.estimatedCost ?? ''
}

function onLodgingRoomsChange(dayIndex, index, hotel, event) {
  const field = event.target
  if (!tripStore.updateLodgingRooms(dayIndex, index, field.value)) {
    ElMessage.warning('请输入 1 到 30 的整数，留空按人数计算')
  }
  field.value = hotel.rooms ?? ''
}

async function showLodging(dayIndex) {
  activeTab.value = 'lodging'
  await nextTick()
  const night = document.getElementById(`lodging-night-${dayIndex}`)
  night?.scrollIntoView({ block: 'nearest' })
  night?.focus({ preventScroll: true })
}
const mealsForDay = (day) => (day.nodes || []).filter(node => ['FOOD', 'BREAKFAST'].includes(node.nodeType))
const mapRegion = ref(null)
function showMapForPick() {
  if (window.matchMedia('(max-width: 960px)').matches) {
    mapRegion.value?.scrollIntoView({ block: 'start' })
  }
}
async function showGeneratedSchedule() {
  activeTab.value = 'schedule'
  if (window.matchMedia('(max-width: 960px)').matches) {
    await nextTick()
    window.scrollTo({ top: 0 })
  }
}
const saving = ref(false)
const deleting = ref(false)
const editingTitle = ref(false)
const titleDraft = ref('')
const titleInputRef = ref(null)

const totalStopsCount = computed(() =>
  (tripStore.currentTrip.days || []).reduce((sum, day) => sum + (day.nodes?.length || 0), 0)
)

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

async function confirmDiscardEdits(replaceAfterSuccess = false) {
  if (!tripStore.isDirty) return true
  try {
    const message = replaceAfterSuccess
      ? '新行程生成后会替换当前未保存的内容。如果没有生成，现有行程不会改动。'
      : '当前修改尚未保存。继续后将保留原存档，放弃这次修改。'
    await ElMessageBox.confirm(message, replaceAfterSuccess ? '生成新行程？' : '放弃未保存修改？', {
      confirmButtonText: replaceAfterSuccess ? '继续生成' : '放弃修改', cancelButtonText: '继续编辑', type: 'warning',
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

const {
  exportPreview, handleExport, downloadLocalFile,
} = useTripExport(tripStore, authStore)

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

</script>

<style scoped src="./WorkspaceView.css"></style>
