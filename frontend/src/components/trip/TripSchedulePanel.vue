<template>
  <div class="schedule-shell">
    <!-- 顶部单行路线摘要 + 紧凑预算条 -->
    <div class="summary-strip px-card-sm">
      <p
        v-if="tripStore.currentTrip.summaryText"
        class="summary-line"
        :title="tripStore.currentTrip.summaryText"
      >
        {{ tripStore.currentTrip.summaryText }}
      </p>
      <div class="budget-row">
        <span>预算上限 <strong>{{ budget.totalBudget ?? 2000 }}</strong> 元</span>
        <span :class="{ 'over-text': budget.isOverBudget }">
          {{ budget.budgetSource === 'legacy_nodes' ? '旧档记录总额' : '当前预估花费' }} <strong>{{ budget.estimatedTotalCost || 0 }}</strong> 元
          <span class="breakdown" title="游览分项包括已知门票和点位参考消费，不代表所有金额是门票">(游览{{ budget.breakdown?.scenic || 0 }} + 餐饮{{ budget.breakdown?.food || 0 }} + 住{{ budget.breakdown?.hotel || 0 }} + 交通{{ budget.breakdown?.transport || 0 }})</span>
        </span>
        <span v-if="budget.isOverBudget" class="over-text">已知费用超预算 {{ budget.overBudgetAmount ?? Math.round((budget.estimatedTotalCost - budget.totalBudget) * 100) / 100 }} 元</span>
        <span v-if="budget.isOverBudget">可减少收费站点、调整交通或提高预算</span>
        <span v-if="budget.missingTransportLegs">{{ budget.missingTransportLegs }} 段交通费待重算</span>
        <span v-if="budget.unknownCostPlaces?.length">{{ budget.unknownCostPlaces.length }} 处地点费用待核实</span>
      </div>
      <details v-if="budget.legacyBudgetOrigin" class="planning-notes legacy-budget-note">
        <summary>查看旧档费用来源</summary>
        <ul>
          <li>原存档总额 {{ budget.legacyBudgetOrigin.recordedTotal }} 元，从原节点和路段还原的分项合计 {{ budget.legacyBudgetOrigin.recoveredSubtotal }} 元。</li>
          <li v-if="budget.legacyBudgetOrigin.unmatchedAmount > 0">还有 {{ budget.legacyBudgetOrigin.unmatchedAmount }} 元无法归入原分项，不把差额补到任意类别。</li>
          <li v-if="budget.legacyBudgetOrigin.unmatchedAmount < 0">原分项合计比原存档总额多 {{ -budget.legacyBudgetOrigin.unmatchedAmount }} 元，两项原值均保留。</li>
          <li v-if="budget.legacyBudgetOrigin.peopleUnknown">
            原出行人数未记录。新交通估算不会更改旧档金额。
            <label>本次交通估算人数 <input v-model.number="legacyRoutePeople" type="number" min="1" max="30" step="1" /></label>
          </li>
          <li>旧记录中未注明的零价不代表免费。可以点击「高德重算路线」取得新版交通费估算。</li>
        </ul>
      </details>
      <details v-if="planningNotes.length" class="planning-notes">
        <summary>查看待确认事项（{{ planningNotes.length }}）</summary>
        <ul><li v-for="note in planningNotes" :key="note">{{ note }}</li></ul>
      </details>
      <div class="budget-track">
        <div
          class="budget-fill"
          :style="{
            width: `${Math.min(100, Math.round(((budget.estimatedTotalCost || 0) / Math.max(1, budget.totalBudget ?? 2000)) * 100))}%`,
            backgroundColor: budget.isOverBudget ? '#FF8A3D' : '#2EB886',
          }"
        ></div>
      </div>
    </div>

    <!-- 顶部多天彩标页签 + 当天主题标题与高德重算 -->
    <div class="day-nav-header">
      <div class="day-pills-row">
        <button
          v-for="(day, idx) in daysList"
          :key="day.dayIndex"
          type="button"
          class="day-tab-pill"
          :class="{ active: idx === currentSlot }"
          :style="
            idx === currentSlot
              ? { backgroundColor: day.dayColor || DAY_PALETTE[idx % DAY_PALETTE.length], color: '#10223F' }
              : {}
          "
          @click="jumpToSlot(idx)"
        >
          <span class="px-mono">D{{ day.dayIndex }}</span>
          <span class="tab-zone">{{ day.zoneSummary?.replace('片区', '') || `第${day.dayIndex}天` }}</span>
        </button>
      </div>

      <div class="day-title-row">
        <div class="day-title-left">
          <div ref="eyebrowRef" class="day-eyebrow px-mono">
            DAY 0{{ activeDay.dayIndex }} / 0{{ daysList.length }} · {{ activeDay.zoneSummary || '武汉城区' }}
          </div>
          <h3 ref="titleRef" class="day-heading">
            {{ activeDay.dayTitle || `第 ${activeDay.dayIndex} 天漫游行程` }}
          </h3>
        </div>
        <div class="route-controls">
          <select v-model="recalcMode" aria-label="高德重算出行方式" class="route-select">
            <option value="transit">公交/地铁</option>
            <option value="driving">驾车/打车</option>
            <option value="walking">步行</option>
          </select>
          <button
            type="button"
            class="px-pill-btn px-pill-white recalc-btn"
            :disabled="tripStore.loading"
            @click="onRecalcDay(activeDay.dayIndex)"
          >高德重算路线</button>
        </div>
      </div>
    </div>

    <div v-if="activeDay.mealBreaks?.length" class="meal-breaks">
      <span v-for="meal in activeDay.mealBreaks" :key="meal.startTime" class="meal-chip">
        {{ meal.startTime }} {{ meal.label }} · {{ meal.durationMin }} 分钟
      </span>
    </div>
    <div v-if="activeDay.nodes?.length" class="day-time-summary">
      <span>停留 {{ dayTime.visit }} 分钟</span>
      <span>通勤 {{ dayTime.travel }} 分钟<span v-if="dayTime.missing">（部分待重算）</span></span>
      <span v-if="dayTime.meals">另预留餐歇 {{ dayTime.meals }} 分钟</span>
      <details v-if="dayIssues.length">
        <summary>查看时间冲突</summary>
        <ul>
          <li v-for="issue in dayIssues" :key="issue.node">
            {{ issue.node }} · {{ issue.reason }}
            <span v-if="issue.scheduledStartTime">（{{ issue.requestedStartTime }} → {{ issue.scheduledStartTime }}）</span>
          </li>
        </ul>
      </details>
    </div>

    <!-- 中央微叠卡片堆舞台 + 右侧竖排 SCROLL 指示器 -->
    <div class="deck-stage">
      <div ref="deckScrollRef" class="deck-scroll-wrap px-scroll">
        <div :key="dayAnimKey" class="deck-list">
          <div
            v-for="(node, idx) in activeDay.nodes || []"
            :key="`${activeDay.dayIndex}-${node.name}-${idx}`"
            draggable="true"
            class="spot-card"
            :class="{
              'is-expanded': isExpanded(idx),
              'is-selected': tripStore.selectedKey === `${activeDay.dayIndex}-${idx + 1}`,
              'is-dragging': draggingIdx === idx,
              'is-drop-target': dropTargetIdx === idx && draggingIdx !== null && draggingIdx !== idx,
            }"
            :style="{
              animationDelay: `${idx * 45}ms`,
            }"
            @click="focusNode(activeDay.dayIndex, idx + 1, node)"
            @dragstart="onDragStart($event, idx)"
            @dragenter.prevent="onDragEnter(idx)"
            @dragover.prevent="onDragOver(idx)"
            @dragleave="onDragLeave($event, idx)"
            @drop.prevent="onDrop(idx)"
            @dragend="onDragEnd"
          >
            <!-- 默认态清晰露出的卡片头部（序号 + 完整景点名 + 时间门票 + 拖拽手柄） -->
            <div class="spot-head">
              <div class="spot-head-left">
                <span
                  class="spot-num px-mono"
                  :style="{ backgroundColor: activeDay.dayColor || DAY_PALETTE[currentSlot % DAY_PALETTE.length] }"
                >
                  {{ idx + 1 }}
                </span>
                <button
                  type="button"
                  class="spot-title"
                  :aria-expanded="isExpanded(idx)"
                  @click.stop="openNodeDetails(idx, node)"
                >{{ node.name }}</button>
              </div>

              <div class="spot-head-right">
                <span class="mini-chip px-mono">{{ node.startTime || '时间待调整' }}</span>
                <span v-if="node.mealSlot === 'BREAKFAST' || node.nodeType === 'BREAKFAST'" class="mini-chip">早餐</span>
                <span v-else-if="node.mealSlot === 'LUNCH'" class="mini-chip">午餐</span>
                <span class="mini-chip fee">{{ ticketLabel(node, node.poiFacts || tripStore.catalogEntry(node)?.poiFacts) }}</span>
                <span class="duration-chip">{{ node.visitDurationMin || 90 }} 分钟</span>
                <button
                  type="button"
                  class="card-control"
                  :aria-expanded="isExpanded(idx)"
                  :aria-label="`切换 ${node.name} 详情`"
                  @click.stop="toggleDetails(idx)"
                >{{ isExpanded(idx) ? '收起' : '详情' }}</button>
                <button
                  type="button"
                  class="card-control remove-control"
                  :aria-label="`移除 ${node.name}`"
                  draggable="false"
                  @click.stop="removeNodeAt(idx)"
                >移除</button>
                <span
                  v-if="dropTargetIdx === idx && draggingIdx !== null && draggingIdx !== idx"
                  class="swap-hint-pill"
                >
                  松手交换 ⇄
                </span>
                <span v-else class="drag-grip" title="按住左键拖动交换顺序">⋮⋮</span>
              </div>
            </div>

            <!-- 可用空间不足时才折叠详情 -->
            <div class="spot-details-grid">
              <div class="spot-details-inner" :inert="!isExpanded(idx)">
                <div v-if="node.nextRoute?.durationMin" class="detail-meta-row">
                  <span class="transit-chip" :title="node.nextRoute.costNote">
                    ↓ 赴下一站约 {{ node.nextRoute.durationMin }} 分钟
                    <template v-if="node.nextRoute.costStatus === 'free'"> · 交通 0 元</template>
                    <template v-else-if="node.nextRoute.estimatedCost != null"> · {{ node.nextRoute.costStatus === 'provider_estimate' ? '方案参考价' : '估算交通费' }} {{ node.nextRoute.estimatedCost }} 元</template>
                    <template v-else> · 交通费待核实</template>
                  </span>
                </div>

                <p v-if="node.guideText" class="spot-guide">{{ node.guideText }}</p>

                <div class="spot-actions-row" @click.stop>
                  <div class="spot-links">
                    <a
                      v-if="node.navUri"
                      :href="node.navUri"
                      target="_blank"
                      rel="noopener"
                      draggable="false"
                    >
                      高德直连导航 ↗
                    </a>
                    <a
                      v-for="lnk in node.bookingLinks || []"
                      :key="lnk.platform"
                      :href="lnk.url"
                      target="_blank"
                      rel="noopener"
                      draggable="false"
                    >
                      {{ lnk.platform }} ↗
                    </a>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-if="!activeDay.nodes?.length" class="empty-day px-card-sm">
            当天行程节点已全部移除，可切换至“AI 与小红书”重新生成规划
          </div>
        </div>
      </div>

      <!-- 右侧竖排 SCROLL 与天序圆点 -->
      <div v-if="daysList.length > 1" class="day-pager">
        <div class="pager-col">
          <span class="arrow-btn" @click="stepDay(-1)">↑</span>
          <span class="pager-scroll-txt">DAY</span>
          <span class="arrow-btn" @click="stepDay(1)">↓</span>
        </div>
        <div class="pager-dots">
          <button
            v-for="(day, idx) in daysList"
            :key="day.dayIndex"
            type="button"
            class="pager-dot"
            :class="{ active: idx === currentSlot }"
            :title="`Day ${day.dayIndex}: ${day.zoneSummary}`"
            @click="jumpToSlot(idx)"
          ></button>
        </div>
      </div>
    </div>

    <!-- 底部交互提示条 -->
    <div class="interaction-tip">
      <span>按住拖动交换顺序 · 用上方标签切换天数</span>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'
import { formatApiError } from '../../api/http'
import { chooseAutoExpandedCards, swapExpansionMap } from '../../data/tripEdits'
import { ticketLabel } from '../../data/poiFacts'
import { DAY_PALETTE, nodePosition } from '../../data/wuhanScenicCards'

const tripStore = useTripStore()
const mapStore = useMapStore()

const daysList = computed(() => tripStore.currentTrip.days || [])
const budget = computed(() => tripStore.currentTrip.budgetSummary || {})
const legacyRoutePeople = ref(1)
watch(() => tripStore.currentTrip.id, () => { legacyRoutePeople.value = Number(budget.value.people) || 1 })
const planningNotes = computed(() => {
  const trip = tripStore.currentTrip
  return [...new Set([
    ...(trip.unresolvedPlaces || []).map((item) => `${item.rawName || item.name} · ${item.reason}`),
    ...(trip.excludedActivities || []).map((item) => `《${item.name}》 · ${item.reason}（${item.endDate}）`),
    ...(trip.unverifiedActivities || []).map((item) => `《${item.name}》 · ${item.reason}`),
    ...(trip.transitHints || []).map((item) => `${item.name} · 原文交通线索，非游览站点`),
    ...(trip.warnings || []),
  ])]
})
const recalcMode = computed({
  get: () => tripStore.currentTrip.transportMode || 'transit',
  set: (mode) => { tripStore.currentTrip.transportMode = mode },
})

const currentSlot = ref(0)
const dayAnimKey = ref(0)
const autoExpanded = ref([])
const manualExpansion = ref({})
const draggingIdx = ref(null)
const dropTargetIdx = ref(null)

const deckScrollRef = ref(null)
const eyebrowRef = ref(null)
const titleRef = ref(null)

let titleTimer = null
let deckObserver

const activeDay = computed(
  () => daysList.value[currentSlot.value] || daysList.value[0] || { dayIndex: 1, nodes: [] }
)
const dayIssues = computed(() => activeDay.value.scheduleSummary?.issues || (activeDay.value.nodes || [])
  .filter((node) => !node.startTime || (node.requestedStartTime && node.startTime > node.requestedStartTime))
  .map((node) => ({ node: node.name, requestedStartTime: node.requestedStartTime,
    scheduledStartTime: node.startTime, reason: node.startTime ? '晚于原定时间' : '时间待调整' })))
const dayTime = computed(() => {
  const nodes = activeDay.value.nodes || []
  return {
    visit: nodes.reduce((sum, n) => sum + (Number(n.visitDurationMin) || 0), 0),
    travel: nodes.reduce((sum, n) => sum + (Number(n.nextRoute?.durationMin) || 0), 0),
    meals: (activeDay.value.mealBreaks || []).reduce((sum, m) => sum + (Number(m.durationMin) || 0), 0),
    missing: nodes.slice(0, -1).some((n) => n.nextRoute?.durationMin == null),
  }
})

function animateTitleSwap(forward) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced || !eyebrowRef.value || !titleRef.value) return
  clearTimeout(titleTimer)
  const outY = forward ? -12 : 12
  const inY = forward ? 12 : -12
  const els = [eyebrowRef.value, titleRef.value]
  const anims = els.map((el) =>
    el.animate(
      [{ opacity: 1, transform: 'translateY(0)' }, { opacity: 0, transform: `translateY(${outY}px)` }],
      { duration: 150, easing: 'ease-out', fill: 'forwards' }
    )
  )
  titleTimer = setTimeout(() => {
    anims.forEach((a) => a.cancel())
    els.forEach((el) => {
      el.animate(
        [{ opacity: 0, transform: `translateY(${inY}px)` }, { opacity: 1, transform: 'translateY(0)' }],
        { duration: 220, easing: 'ease-out', fill: 'backwards' }
      )
    })
  }, 140)
}

function switchToSlot(nextSlot, forward) {
  const n = daysList.value.length
  if (n <= 1 || nextSlot === currentSlot.value) return
  currentSlot.value = nextSlot
  manualExpansion.value = {}
  draggingIdx.value = null
  dropTargetIdx.value = null
  dayAnimKey.value++

  const nextDay = daysList.value[nextSlot]
  if (nextDay) {
    tripStore.setActiveDay(nextDay.dayIndex)
  }
  animateTitleSwap(forward)
}

function stepDay(delta) {
  const n = daysList.value.length
  if (n <= 1 || delta === 0) return
  const nextSlot = ((currentSlot.value + delta) % n + n) % n
  switchToSlot(nextSlot, delta > 0)
}

function jumpToSlot(targetIdx) {
  if (targetIdx === currentSlot.value) return
  switchToSlot(targetIdx, targetIdx > currentSlot.value)
}

function measureDeck() {
  const wrap = deckScrollRef.value
  if (!wrap?.clientHeight) return
  const list = wrap.querySelector('.deck-list')
  if (!list) return
  const px = (style, key) => Number.parseFloat(style[key]) || 0
  const wrapStyle = getComputedStyle(wrap)
  const cards = [...list.querySelectorAll('.spot-card')]
  const gap = px(getComputedStyle(list), 'rowGap')
  let free = wrap.clientHeight - px(wrapStyle, 'paddingTop') - px(wrapStyle, 'paddingBottom')
    - Math.max(cards.length - 1, 0) * gap - 4
  const detailHeights = cards.map((card) => {
    const style = getComputedStyle(card)
    const head = card.querySelector('.spot-head')
    const details = card.querySelector('.spot-details-inner')
    free -= (head?.offsetHeight || 0) + px(style, 'paddingTop') + px(style, 'paddingBottom')
      + px(style, 'borderTopWidth') + px(style, 'borderBottomWidth')
    return details?.scrollHeight ? details.scrollHeight + 7 : 0
  })
  const available = chooseAutoExpandedCards(detailHeights, free, manualExpansion.value)
  if (available.join(',') !== autoExpanded.value.join(',')) autoExpanded.value = available
}

function isExpanded(idx) {
  return manualExpansion.value[idx] ?? autoExpanded.value.includes(idx)
}

function toggleDetails(idx) {
  manualExpansion.value = { ...manualExpansion.value, [idx]: !isExpanded(idx) }
  nextTick(measureDeck)
}

function openNodeDetails(idx, node) {
  focusNode(activeDay.value.dayIndex, idx + 1, node)
  if (!isExpanded(idx)) {
    manualExpansion.value = { ...manualExpansion.value, [idx]: true }
    nextTick(measureDeck)
  }
}

function removeNodeAt(index) {
  manualExpansion.value = {}
  tripStore.removeNode(activeDay.value.dayIndex, index)
}

onMounted(() => {
  deckObserver = new ResizeObserver(measureDeck)
  if (deckScrollRef.value) deckObserver.observe(deckScrollRef.value)
  measureDeck()
})
onBeforeUnmount(() => {
  deckObserver?.disconnect()
  clearTimeout(titleTimer)
})
watch(() => activeDay.value.nodes, () => nextTick(measureDeck), { deep: true })
watch(() => tripStore.currentTrip, () => {
  manualExpansion.value = {}
  nextTick(measureDeck)
})

// ======================== 左键按住拖拽直接交换位置 ========================
function onDragStart(e, idx) {
  draggingIdx.value = idx
  dropTargetIdx.value = idx
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(idx))
  }
}

function onDragEnter(idx) {
  if (draggingIdx.value === null) return
  dropTargetIdx.value = idx
}

function onDragOver(idx) {
  if (draggingIdx.value === null) return
  dropTargetIdx.value = idx
}

function onDragLeave(e, idx) {
  if (dropTargetIdx.value !== idx) return
  const rel = e.relatedTarget
  if (rel && e.currentTarget.contains(rel)) return
  dropTargetIdx.value = null
}

function onDrop(targetIdx) {
  const fromIdx = draggingIdx.value
  if (fromIdx === null || fromIdx === targetIdx) {
    onDragEnd()
    return
  }
  const nodes = activeDay.value.nodes || []
  const nameA = nodes[fromIdx]?.name?.split('（')[0] || `第${fromIdx + 1}站`
  const nameB = nodes[targetIdx]?.name?.split('（')[0] || `第${targetIdx + 1}站`
  tripStore.swapNodes(activeDay.value.dayIndex, fromIdx, targetIdx)
  manualExpansion.value = swapExpansionMap(manualExpansion.value, fromIdx, targetIdx)
  nextTick(measureDeck)
  ElMessage.success(`已交换「${nameA}」与「${nameB}」的游览顺序`)
  onDragEnd()
}

function onDragEnd() {
  draggingIdx.value = null
  dropTargetIdx.value = null
}

function focusNode(dayIndex, order, node) {
  tripStore.selectNode(dayIndex, order)
  if (nodePosition(node)) {
    mapStore.focusNode(node)
  }
}

async function onRecalcDay(dayIndex) {
  try {
    const people = budget.value.legacyBudgetOrigin?.peopleUnknown ? legacyRoutePeople.value : undefined
    const res = await tripStore.recalcDayByAmap(dayIndex, recalcMode.value, people)
    if (res?.noRoute) return ElMessage.info('至少需要两个节点才能重算路线')
    const source = res?.routeSummary?.dataSource
    const causes = {
      AMAP_RATE_LIMIT: '高德请求限流或额度不足',
      AMAP_NETWORK: '后端无法连接高德',
      AMAP_TIMEOUT: '高德路线请求超时',
      AMAP_KEY_NOT_CONFIGURED: '未配置高德 Web 服务密钥',
      AMAP_AUTH: '高德 Web 服务鉴权失败',
      AMAP_SERVICE_UNAVAILABLE: '高德服务暂不可用',
      AMAP_INVALID_RESPONSE: '高德返回了无法读取的数据',
      AMAP_NO_ROUTE: '高德未返回可用路线',
    }
    const reason = (res?.routeSummary?.fallbackReasons || []).map((code) => causes[code]).filter(Boolean).join('、')
    if (res?.offlineDemo || source === 'fallback') ElMessage.warning(`${reason || '高德路线不可用'}，当前显示估算路段`)
    else if (source === 'mixed') ElMessage.warning(`${reason || '部分路段未取得高德路线'}，已用估算代替`)
    else ElMessage.success(`已通过高德 API 重算 Day ${dayIndex} 路线`)
  } catch (error) {
    ElMessage.error(formatApiError(error, '路线重算失败'))
  }
}

watch(
  () => tripStore.activeDayIndex,
  (newDayIdx) => {
    const slot = daysList.value.findIndex((d) => d.dayIndex === newDayIdx)
    if (slot >= 0 && slot !== currentSlot.value) {
      manualExpansion.value = {}
      currentSlot.value = slot
      dayAnimKey.value++
    }
  }
)

watch(
  () => daysList.value.length,
  (len) => {
    if (currentSlot.value >= len) currentSlot.value = 0
  }
)
</script>

<style scoped>
.schedule-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  gap: 8px;
}

/* 顶部紧凑摘要与预算 */
.summary-strip {
  padding: 9px 12px;
  flex-shrink: 0;
}

.summary-line {
  margin: 0 0 6px;
  font-size: 12px;
  line-height: 1.4;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.budget-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  margin-bottom: 5px;
}

.breakdown {
  color: var(--muted);
  font-size: 11px;
}

.over-text {
  color: #D45B47;
}

.budget-track {
  width: 100%;
  height: 6px;
  background: var(--bg);
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  overflow: hidden;
}

.budget-fill {
  height: 100%;
  transition: width 0.3s ease;
}

/* 顶部多天页签与标题 */
.day-nav-header {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex-shrink: 0;
}

.day-pills-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.day-tab-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 11px;
  background: #FFFFFF;
  color: var(--muted);
  border: 2px solid var(--ink);
  border-radius: 9999px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  transition: transform 0.14s ease, box-shadow 0.14s ease, color 0.14s ease;
}

.day-tab-pill .px-mono {
  font-size: 9px;
}

.day-tab-pill.active {
  transform: translate(-2px, -2px);
  box-shadow: 3px 3px 0 var(--ink);
}

.day-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.day-title-left {
  min-width: 0;
}

.day-eyebrow {
  font-size: 9px;
  color: var(--sky);
  margin-bottom: 2px;
}

.day-heading {
  margin: 0;
  font-size: 17px;
  font-weight: 800;
  color: var(--ink);
  line-height: 1.2;
}

.recalc-btn {
  padding: 5px 12px;
  font-size: 12px;
  border-width: 2px;
  flex-shrink: 0;
}

/* 微叠卡舞台与右侧圆点指示 */
.deck-stage {
  flex: 1;
  min-height: 0;
  position: relative;
  display: flex;
  align-items: stretch;
  padding-right: 26px;
}

.deck-scroll-wrap {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: visible;
  padding: 8px 14px 10px 6px;
}

.deck-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* 单张景点叠层卡片 */
.spot-card {
  position: relative;
  background: #FFFFFF;
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  box-shadow: 3px 3px 0 var(--ink);
  padding: 7px 11px;
  cursor: grab;
  user-select: none;
  transform-origin: center center;
  transition:
    transform 0.28s cubic-bezier(0.22, 1.25, 0.36, 1),
    box-shadow 0.25s ease,
    margin-top 0.25s ease,
    background-color 0.2s ease,
    border-color 0.2s ease;
  animation: deckCardIn 0.36s cubic-bezier(0.22, 1.15, 0.36, 1) both;
}

@keyframes deckCardIn {
  from {
    opacity: 0;
    transform: translateY(22px) scale(0.96);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.spot-card.is-selected {
  background: #F4F9FF;
}

/* 光标放上去：弹性扩大跃出并展开完全信息 */
.spot-card.is-expanded { background: #FFFFFF; }

/* 正在拖拽的原卡 */
.spot-card.is-dragging {
  opacity: 0.45;
  cursor: grabbing;
  transform: scale(0.98);
}

/* 拖拽落点高亮 */
.spot-card.is-drop-target {
  background: #FFFBE6;
  border-color: #FF8A3D;
  box-shadow: 0 0 0 3px rgba(255, 138, 61, 0.35), 4px 4px 0 #10223F;
  transform: translateY(-4px);
}

.spot-head {
  display: grid;
  gap: 4px;
}

.spot-head-left {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.spot-num {
  width: 24px;
  height: 24px;
  border-radius: 9999px;
  border: 2px solid var(--ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  color: var(--ink);
  flex-shrink: 0;
}

.spot-title {
  font-family: inherit;
  font-size: 13.5px;
  font-weight: 800;
  color: var(--ink);
  background: transparent;
  border: 0;
  text-align: left;
  padding: 0;
  cursor: pointer;
  white-space: normal;
  overflow-wrap: anywhere;
}

.spot-title:hover { text-decoration: underline; }
.spot-title:focus-visible { outline-offset: 3px; }

.spot-head-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  padding-left: 33px;
}

.duration-chip { font-size: 11px; color: var(--muted); margin-right: auto; }

.card-control {
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: #FFF;
  color: var(--ink);
  padding: 2px 5px;
  font-size: 10px;
  cursor: pointer;
}

.remove-control { background: #FFF1ED; }

.route-controls { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 5px; }
.route-select { border: 1.5px solid var(--ink); border-radius: 9px; background: #fff; color: var(--ink); padding: 4px 5px; font-size: 11px; }

.meal-breaks { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 4px 4px; }
.day-time-summary { display: flex; flex-wrap: wrap; gap: 4px 12px; padding: 0 6px 3px; font-size: 11px; color: var(--muted); }
.planning-notes { font-size: 11px; margin: 3px 0; }
.planning-notes summary { cursor: pointer; }
.planning-notes ul { margin: 4px 0; padding-left: 17px; max-height: 8em; overflow: auto; }
.legacy-budget-note input { width: 4.5em; padding: 1px 3px; margin: 2px; }
.day-time-summary summary { cursor: pointer; color: var(--ink); }
.day-time-summary ul { margin: 4px 0 0; padding-left: 15px; }
.meal-chip { border: 1.5px solid var(--ink); border-radius: 10px; background: #FFF6DB; padding: 4px 9px; font-size: 12px; }

.mini-chip {
  font-size: 10px;
  padding: 2px 7px;
  border: 1.5px solid var(--ink);
  border-radius: 9999px;
  background: var(--bg);
  color: var(--ink);
  font-weight: 700;
}

.mini-chip.fee {
  background: #FFF5EB;
}

.swap-hint-pill {
  font-size: 11px;
  font-weight: 800;
  padding: 2px 8px;
  border-radius: 9999px;
  border: 1.5px solid var(--ink);
  background: var(--sun);
  color: var(--ink);
}

.drag-grip {
  font-size: 13px;
  font-weight: 900;
  letter-spacing: -1px;
  color: var(--muted);
  padding-left: 2px;
}

/* CSS Grid 平滑展开全部信息 */
.spot-details-grid {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  transition:
    grid-template-rows 0.26s cubic-bezier(0.22, 1.15, 0.36, 1),
    opacity 0.2s ease,
    margin-top 0.22s ease;
  margin-top: 0;
}

.spot-card.is-expanded .spot-details-grid {
  grid-template-rows: 1fr;
  opacity: 1;
  margin-top: 6px;
}

.spot-details-inner {
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.detail-meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 12px;
  color: var(--muted);
  padding-top: 8px;
  border-top: 2px dashed rgba(16, 34, 63, 0.16);
}

.detail-meta-row strong {
  color: var(--ink);
}

.transit-chip {
  color: #2E7EE6;
  font-weight: 700;
}

.spot-guide {
  margin: 0;
  padding: 8px 10px;
  background: #F4F9FF;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ink);
}

.spot-actions-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.spot-links {
  display: flex;
  gap: 12px;
  font-size: 12px;
}

.spot-links a {
  color: #2E7EE6;
  font-weight: 700;
  text-decoration: none;
}

.spot-links a:hover {
  text-decoration: underline;
}

.empty-day {
  padding: 28px 16px;
  text-align: center;
  font-size: 12px;
  color: var(--muted);
}

/* 右侧竖排 SCROLL 指示器 */
.day-pager {
  position: absolute;
  right: 0;
  top: 48%;
  transform: translateY(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  z-index: 45;
  user-select: none;
}

.pager-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  font-family: var(--px-font);
  font-size: 8px;
  color: #7d93b8;
}

.arrow-btn {
  cursor: pointer;
  padding: 2px;
}
.arrow-btn:hover {
  color: var(--ink);
}

.pager-scroll-txt {
  font-size: 6px;
  writing-mode: vertical-rl;
  letter-spacing: 0.1em;
}

.pager-dots {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.pager-dot {
  width: 8px;
  height: 8px;
  padding: 0;
  border: 0;
  border-radius: 9999px;
  background: #b9cbe6;
  cursor: pointer;
  transition: transform 0.25s ease, background-color 0.25s ease;
}

.pager-dot.active {
  background: var(--ink);
  transform: scale(1.45);
}

.interaction-tip {
  flex-shrink: 0;
  text-align: center;
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
  padding: 4px 8px;
  background: rgba(255, 255, 255, 0.7);
  border: 1.5px solid rgba(16, 34, 63, 0.2);
  border-radius: 9999px;
}
</style>
