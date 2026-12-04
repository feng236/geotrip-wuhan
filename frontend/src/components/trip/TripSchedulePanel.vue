<template>
  <div class="schedule-panel">
    <!-- 预算与攻略文本摘要 -->
    <el-alert
      v-if="tripStore.currentTrip.summaryText"
      :title="tripStore.currentTrip.summaryText"
      type="info"
      :closable="false"
      style="margin-bottom: 10px"
    />

    <div class="budget-bar">
      <span>预算：{{ budget.totalBudget || 2000 }} 元</span>
      <span :class="{ over: budget.isOverBudget }">预估花费：{{ budget.estimatedTotalCost || 0 }} 元</span>
    </div>

    <div v-for="day in tripStore.currentTrip.days" :key="day.dayIndex" class="day-group">
      <div class="day-header" :style="{ borderLeftColor: day.dayColor }">
        <div>
          <strong>Day {{ day.dayIndex }}</strong>
          <span class="zone">{{ day.zoneSummary }}</span>
        </div>
        <el-button size="small" type="primary" plain @click="tripStore.recalcDayByAmap(day.dayIndex)">
          高德重算路线
        </el-button>
      </div>

      <el-card
        v-for="(node, idx) in day.nodes"
        :key="`${day.dayIndex}-${idx}`"
        shadow="hover"
        :class="['node-card', { active: tripStore.selectedKey === `${day.dayIndex}-${idx + 1}` }]"
        @click="focus(day.dayIndex, idx + 1, node)"
      >
        <div class="node-top">
          <div class="node-title">
            <el-tag size="small" effect="dark" :color="day.dayColor" style="border: none">{{ idx + 1 }}</el-tag>
            <strong>{{ node.name }}</strong>
          </div>
          <div class="node-ops" @click.stop>
            <el-button link size="small" :disabled="idx === 0" @click="tripStore.moveNode(day.dayIndex, idx, -1)">上移</el-button>
            <el-button link size="small" :disabled="idx === day.nodes.length - 1" @click="tripStore.moveNode(day.dayIndex, idx, 1)">下移</el-button>
            <el-button link type="danger" size="small" @click="tripStore.removeNode(day.dayIndex, idx)">删除</el-button>
          </div>
        </div>

        <div class="node-meta">
          {{ node.startTime }} · 时长 {{ node.visitDurationMin || 90 }}分 · 门票 {{ node.ticketPrice || 0 }}元
        </div>
        <div v-if="node.guideText" class="guide-text">{{ node.guideText }}</div>

        <div class="node-links" @click.stop>
          <a v-if="node.navUri" :href="node.navUri" target="_blank" rel="noopener">高德直连导航</a>
          <a
            v-for="lnk in node.bookingLinks || []"
            :key="lnk.platform"
            :href="lnk.url"
            target="_blank"
            rel="noopener"
          >
            {{ lnk.platform }}
          </a>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'

const tripStore = useTripStore()
const mapStore = useMapStore()

const budget = computed(() => tripStore.currentTrip.budgetSummary || {})

function focus(dayIndex, order, node) {
  tripStore.selectNode(dayIndex, order)
  mapStore.focusNode(node)
}
</script>

<style scoped>
.budget-bar {
  display: flex;
  justify-content: space-between;
  padding: 8px 10px;
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  font-size: 13px;
  margin-bottom: 12px;
}
.budget-bar .over {
  color: #f56c6c;
  font-weight: 600;
}
.day-group {
  margin-bottom: 14px;
}
.day-header {
  border-left: 4px solid #1890ff;
  padding-left: 8px;
  margin-bottom: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
}
.zone {
  margin-left: 6px;
  color: #888;
  font-size: 12px;
}
.node-card {
  margin-bottom: 8px;
  cursor: pointer;
}
.node-card.active {
  border-color: #1890ff;
  box-shadow: 0 0 0 2px rgba(24, 144, 255, 0.2);
}
.node-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.node-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.node-meta {
  font-size: 12px;
  color: #666;
  margin-top: 4px;
}
.guide-text {
  font-size: 12px;
  color: #475569;
  background: #f8fafc;
  padding: 5px 8px;
  border-radius: 4px;
  margin-top: 6px;
  line-height: 1.5;
}
.node-links {
  display: flex;
  gap: 10px;
  margin-top: 6px;
  font-size: 12px;
}
.node-links a {
  color: #1890ff;
  text-decoration: none;
}
</style>
