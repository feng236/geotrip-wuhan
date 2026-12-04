<template>
  <div class="timeline-panel">
    <div v-for="day in tripStore.currentTrip.days" :key="day.dayIndex" class="day-block">
      <div class="day-header" :style="{ borderLeftColor: day.dayColor }">
        <strong>Day {{ day.dayIndex }}</strong>
        <span class="zone-desc">{{ day.zoneSummary }}</span>
      </div>

      <draggable
        v-model="day.nodes"
        item-key="nodeId"
        handle=".drag-handle"
        @end="onDragEnd(day.dayIndex)"
      >
        <template #item="{ element, index }">
          <el-card
            shadow="hover"
            :class="['node-card', { active: tripStore.selectedNodeId === element.nodeId }]"
            @click="focusNode(element)"
          >
            <div class="node-row">
              <span class="drag-handle">⋮⋮</span>
              <div class="node-info">
                <div class="node-title">
                  <el-tag size="small">{{ index + 1 }}</el-tag>
                  <span>{{ element.name }}</span>
                </div>
                <div class="node-meta">{{ element.startTime }} · 约 {{ element.durationMin }} 分钟 · {{ element.estimatedCost }} 元</div>
              </div>
              <el-button link type="primary" size="small" @click.stop="openQr(element)">导航</el-button>
            </div>
          </el-card>
        </template>
      </draggable>
    </div>

    <el-dialog v-model="qrVisible" :title="`扫码拉起高德导航：${qrNode?.name || ''}`" width="320px" center>
      <div style="text-align: center">
        <canvas ref="qrCanvas"></canvas>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { nextTick, ref } from 'vue'
import draggable from 'vuedraggable'
import QRCode from 'qrcode'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'

const tripStore = useTripStore()
const mapStore = useMapStore()

const qrVisible = ref(false)
const qrNode = ref(null)
const qrCanvas = ref(null)
let dragTimer = null

function focusNode(node) {
  tripStore.selectNode(node.nodeId)
  mapStore.focusNode(node)
}

function onDragEnd(dayIndex) {
  clearTimeout(dragTimer)
  dragTimer = setTimeout(() => {
    tripStore.recalcDayOrder(dayIndex, 'transit').catch(() => {})
  }, 300)
}

async function openQr(node) {
  qrNode.value = node
  qrVisible.value = true
  await nextTick()
  const uri = `https://uri.amap.com/marker?position=${node.location.lng},${node.location.lat}&name=${encodeURIComponent(node.name)}`
  if (qrCanvas.value) {
    QRCode.toCanvas(qrCanvas.value, uri, { width: 200 })
  }
}
</script>

<style scoped>
.day-block {
  margin-bottom: 16px;
}
.day-header {
  border-left: 4px solid #1890ff;
  padding-left: 8px;
  margin-bottom: 8px;
  display: flex;
  justify-content: space-between;
  font-size: 13px;
}
.zone-desc {
  color: #666;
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
.node-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.drag-handle {
  cursor: grab;
  color: #999;
}
.node-info {
  flex: 1;
}
.node-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-size: 13px;
}
.node-meta {
  font-size: 12px;
  color: #888;
  margin-top: 4px;
}
</style>
