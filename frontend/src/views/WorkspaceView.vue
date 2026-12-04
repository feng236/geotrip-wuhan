<template>
  <div class="workspace">
    <!-- 顶部栏 -->
    <header class="top-bar">
      <div class="brand">
        <strong>智迹·武汉 GeoTrip-Wuhan</strong>
        <el-tag type="success" size="small" style="margin-left: 12px">
          防跨江优化已节省 {{ tripStore.currentTrip.optimizationMetrics?.distanceReductionPct || 0 }}% 里程
        </el-tag>
      </div>
      <div class="actions">
        <el-button size="small" @click="budgetVisible = true">预算看板</el-button>
        <el-button size="small" type="primary" @click="handleExport('xlsx')">导出 Excel</el-button>
        <el-button size="small" type="warning" @click="handleExport('pdf')">导出 PDF</el-button>
      </div>
    </header>

    <!-- 左右分屏主体 -->
    <main class="main-split">
      <aside class="left-panel">
        <el-tabs v-model="activeTab" stretch>
          <el-tab-pane label="AI 智能体" name="chat">
            <ChatPanel />
          </el-tab-pane>
          <el-tab-pane label="每日行程表" name="timeline">
            <TimelinePanel />
          </el-tab-pane>
        </el-tabs>
      </aside>

      <section class="right-map">
        <AmapCanvas />
      </section>
    </main>

    <el-dialog v-model="budgetVisible" title="行程预算与算法优化对比看板" width="520px">
      <BudgetPanel />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../stores/tripStore'
import AmapCanvas from '../components/map/AmapCanvas.vue'
import ChatPanel from '../components/chat/ChatPanel.vue'
import TimelinePanel from '../components/timeline/TimelinePanel.vue'
import BudgetPanel from '../components/budget/BudgetPanel.vue'

const tripStore = useTripStore()
const activeTab = ref('chat')
const budgetVisible = ref(false)

function handleExport(format) {
  const tripId = tripStore.currentTrip.tripId || 1
  ElMessage.info(`将触发 GET /api/trips/${tripId}/export?format=${format}（需先登录并挂载数据库行程）`)
}
</script>

<style scoped>
.workspace {
  display: flex;
  flex-direction: column;
  height: 100vh;
}
.top-bar {
  height: 54px;
  padding: 0 20px;
  border-bottom: 1px solid #e8e8e8;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fff;
}
.main-split {
  flex: 1;
  display: flex;
  min-height: 0;
}
.left-panel {
  width: 430px;
  border-right: 1px solid #e8e8e8;
  overflow-y: auto;
  padding: 8px 14px;
  background: #fafafa;
}
.right-map {
  flex: 1;
  position: relative;
}
</style>
