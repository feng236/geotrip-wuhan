<template>
  <div class="workspace">
    <header class="top-bar">
      <div class="brand">
        <strong>智迹·武汉 GeoTrip-Wuhan</strong>
        <el-tag type="success" size="small" style="margin-left: 12px">
          防跨江优化已减少 {{ tripStore.currentTrip.optimizationMetrics?.distanceReductionPct || 0 }}% 里程
        </el-tag>
      </div>
      <div class="actions">
        <el-button size="small" type="success" @click="handleSave">保存行程</el-button>
        <el-button size="small" type="primary" @click="handleExport('xlsx')">导出表格(.xlsx)</el-button>
        <el-button size="small" @click="handleExport('txt')">导出攻略(.txt)</el-button>
        <el-button size="small" type="warning" @click="handleExport('svg')">导出矢量图(.svg)</el-button>
      </div>
    </header>

    <main class="main-split">
      <aside class="left-panel">
        <el-tabs v-model="activeTab" stretch>
          <el-tab-pane label="AI 攻略与成图" name="ai">
            <AiPlannerPanel />
          </el-tab-pane>
          <el-tab-pane label="行程与节点详情" name="schedule">
            <TripSchedulePanel />
          </el-tab-pane>
        </el-tabs>
      </aside>

      <section class="right-map">
        <MapStage />
      </section>
    </main>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../stores/tripStore'
import AiPlannerPanel from '../components/ai/AiPlannerPanel.vue'
import TripSchedulePanel from '../components/trip/TripSchedulePanel.vue'
import MapStage from '../components/map/MapStage.vue'

const tripStore = useTripStore()
const activeTab = ref('ai')

async function handleSave() {
  try {
    await tripStore.saveCurrentTrip()
    ElMessage.success('行程与内置矢量成图已保存')
  } catch {
    ElMessage.warning('请先登录并确保后端与 PostGIS 已启动')
  }
}

function handleExport(format) {
  const tripId = tripStore.currentTrip.tripId
  if (!tripId) {
    ElMessage.info(`请先点击“保存行程”，再触发 GET /api/trips/{id}/export?format=${format}`)
    return
  }
  window.open(`/api/trips/${tripId}/export?format=${format}`, '_blank')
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
  width: 440px;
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
