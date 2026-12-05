<template>
  <div class="schedule-shell" @wheel="onScheduleWheel">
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
        <span>预算上限 <strong>{{ budget.totalBudget || 2000 }}</strong> 元</span>
        <span :class="{ 'over-text': budget.isOverBudget }">
          预估花费 <strong>{{ budget.estimatedTotalCost || 0 }}</strong> 元
          <span class="breakdown">(门票{{ budget.breakdown?.scenic || 0 }} + 餐饮{{ budget.breakdown?.food || 0 }} + 住{{ budget.breakdown?.hotel || 0 }})</span>
        </span>
      </div>
      <div class="budget-track">
        <div
          class="budget-fill"
          :style="{
            width: `${Math.min(100, Math.round(((budget.estimatedTotalCost || 0) / Math.max(1, budget.totalBudget || 2000)) * 100))}%`,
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
        <button
          type="button"
          class="px-pill-btn px-pill-white recalc-btn"
          :disabled="tripStore.loading"
          @click="onRecalcDay(activeDay.dayIndex)"
        >
          高德重算路线
        </button>
      </div>
    </div>

    <!-- 中央微叠卡片堆舞台 + 右侧竖排 SCROLL 指示器 -->
    <div
      class="deck-stage"
      @touchstart.passive="onTouchStart"
      @touchmove.passive="onTouchMove"
      @touchend="touchStartY = null"
    >
      <div ref="deckScrollRef" class="deck-scroll-wrap px-scroll">
        <div :key="dayAnimKey" class="deck-list">
          <div
            v-for="(node, idx) in activeDay.nodes || []"
            :key="`${activeDay.dayIndex}-${node.name}-${idx}`"
            draggable="true"
            class="spot-card"
            :class="{
              'is-expanded': draggingIdx === null && hoveredIdx === idx,
              'is-selected': tripStore.selectedKey === `${activeDay.dayIndex}-${idx + 1}`,
              'is-dragging': draggingIdx === idx,
              'is-drop-target': dropTargetIdx === idx && draggingIdx !== null && draggingIdx !== idx,
            }"
            :style="{
              zIndex: draggingIdx === null && hoveredIdx === idx ? 40 : idx + 1,
              animationDelay: `${idx * 45}ms`,
            }"
            @mouseenter="onCardEnter(idx)"
            @mouseleave="onCardLeave(idx)"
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
                <strong class="spot-title">{{ node.name }}</strong>
              </div>

              <div class="spot-head-right">
                <span class="mini-chip px-mono">{{ node.startTime }}</span>
                <span class="mini-chip fee">{{ node.ticketPrice ? `¥${node.ticketPrice}` : '免费' }}</span>
                <span
                  v-if="dropTargetIdx === idx && draggingIdx !== null && draggingIdx !== idx"
                  class="swap-hint-pill"
                >
                  松手交换 ⇄
                </span>
                <span v-else class="drag-grip" title="按住左键拖动交换顺序">⋮⋮</span>
              </div>
            </div>

            <!-- 悬停时平滑展开的完整攻略信息 -->
            <div class="spot-details-grid">
              <div class="spot-details-inner">
                <div class="detail-meta-row">
                  <span>预计游览 <strong>{{ node.visitDurationMin || 90 }} 分钟</strong></span>
                  <span>门票 <strong>{{ node.ticketPrice || 0 }} 元</strong></span>
                  <span v-if="node.nextRoute?.durationMin" class="transit-chip">
                    ↓ 赴下一站约 {{ node.nextRoute.durationMin }} 分钟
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
                  <button
                    type="button"
                    class="del-spot-btn"
                    draggable="false"
                    @click.stop="tripStore.removeNode(activeDay.dayIndex, idx)"
                  >
                    移除该站
                  </button>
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
          <span class="pager-scroll-txt">SCROLL</span>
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
      <span>滚轮切换天数 · 悬停卡片扩大看详情 · 左键按住拖动交换景点顺序</span>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'
import { DAY_PALETTE } from '../../data/wuhanScenicCards'

const tripStore = useTripStore()
const mapStore = useMapStore()

const daysList = computed(() => tripStore.currentTrip.days || [])
const budget = computed(() => tripStore.currentTrip.budgetSummary || {})

const currentSlot = ref(0)
const dayAnimKey = ref(0)
const hoveredIdx = ref(-1)
const draggingIdx = ref(null)
const dropTargetIdx = ref(null)

const deckScrollRef = ref(null)
const eyebrowRef = ref(null)
const titleRef = ref(null)

let wheelAcc = 0
let lastSwitchTs = 0
let touchStartY = null
let titleTimer = null

const activeDay = computed(
  () => daysList.value[currentSlot.value] || daysList.value[0] || { dayIndex: 1, nodes: [] }
)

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
  hoveredIdx.value = -1
  draggingIdx.value = null
  dropTargetIdx.value = null
  dayAnimKey.value++

  const nextDay = daysList.value[nextSlot]
  if (nextDay) {
    tripStore.setActiveDay(nextDay.dayIndex)
    mapStore.focusDay(nextDay.dayIndex, daysList.value)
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

function onScheduleWheel(e) {
  if (daysList.value.length <= 1) return

  const wrap = deckScrollRef.value
  if (wrap && wrap.contains(e.target)) {
    const canScroll = wrap.scrollHeight > wrap.clientHeight + 4
    if (canScroll) {
      const atTop = wrap.scrollTop <= 1 && e.deltaY < 0
      const atBottom = wrap.scrollTop + wrap.clientHeight >= wrap.scrollHeight - 2 && e.deltaY > 0
      if (!atTop && !atBottom) {
        wheelAcc = 0
        return
      }
    }
  }

  e.preventDefault()
  const now = performance.now()
  if (now - lastSwitchTs < 360) {
    wheelAcc = 0
    return
  }

  wheelAcc += e.deltaY
  if (Math.abs(wheelAcc) >= 70) {
    const dir = wheelAcc > 0 ? 1 : -1
    wheelAcc = 0
    lastSwitchTs = now
    stepDay(dir)
  }
}

function onTouchStart(e) {
  if (e.touches?.[0]) touchStartY = e.touches[0].clientY
}

function onTouchMove(e) {
  if (touchStartY === null || draggingIdx.value !== null) return
  const y = e.touches[0].clientY
  const diff = touchStartY - y
  if (Math.abs(diff) >= 56) {
    stepDay(diff > 0 ? 1 : -1)
    touchStartY = y
  }
}

// ======================== 悬停扩大跃出控制 ========================
function onCardEnter(idx) {
  if (draggingIdx.value !== null) return
  hoveredIdx.value = idx
}

function onCardLeave(idx) {
  if (hoveredIdx.value === idx) {
    hoveredIdx.value = -1
  }
}

// ======================== 左键按住拖拽直接交换位置 ========================
function onDragStart(e, idx) {
  draggingIdx.value = idx
  hoveredIdx.value = -1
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
  ElMessage.success(`已交换「${nameA}」与「${nameB}」的游览顺序`)
  onDragEnd()
}

function onDragEnd() {
  draggingIdx.value = null
  dropTargetIdx.value = null
}

function focusNode(dayIndex, order, node) {
  tripStore.selectNode(dayIndex, order)
  mapStore.focusNode(node)
}

async function onRecalcDay(dayIndex) {
  const res = await tripStore.recalcDayByAmap(dayIndex)
  ElMessage.success(
    res?.offlineDemo
      ? `已完成 Day ${dayIndex} 耗时刷新（连入高德 Key 后实时算路）`
      : `已通过高德 API 重算 Day ${dayIndex} 路线`
  )
}

watch(
  () => tripStore.activeDayIndex,
  (newDayIdx) => {
    const slot = daysList.value.findIndex((d) => d.dayIndex === newDayIdx)
    if (slot >= 0 && slot !== currentSlot.value) {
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
  padding: 10px 14px 20px 6px;
}

.deck-list {
  display: flex;
  flex-direction: column;
}

/* 单张景点叠层卡片 */
.spot-card {
  position: relative;
  background: #FFFFFF;
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  box-shadow: 3px 3px 0 var(--ink);
  padding: 11px 14px 16px;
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

.spot-card + .spot-card {
  margin-top: -10px;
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
.spot-card.is-expanded {
  transform: scale(1.035) translateY(-6px);
  box-shadow: 7px 7px 0 var(--ink);
  background: #FFFFFF;
  padding-bottom: 13px;
}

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
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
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
  font-size: 13.5px;
  font-weight: 800;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.spot-card.is-expanded .spot-title {
  white-space: normal;
}

.spot-head-right {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
}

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
  margin-top: 10px;
}

.spot-details-inner {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 8px;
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

.del-spot-btn {
  border: 1.5px solid var(--ink);
  background: var(--peach);
  color: var(--ink);
  border-radius: 9999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.del-spot-btn:hover {
  background: #FF8A3D;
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
