<template>
  <div>
    <el-descriptions :column="2" border size="small" style="margin-bottom: 14px">
      <el-descriptions-item label="预算上限">{{ summary.totalBudget }} 元</el-descriptions-item>
      <el-descriptions-item label="预估总花费">{{ summary.estimatedTotalCost }} 元</el-descriptions-item>
      <el-descriptions-item label="基线里程">{{ metrics.naiveDistanceKm }} km</el-descriptions-item>
      <el-descriptions-item label="优化后里程">{{ metrics.optimizedDistanceKm }} km</el-descriptions-item>
    </el-descriptions>
    <div ref="chartRef" style="width: 100%; height: 280px"></div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { useTripStore } from '../../stores/tripStore'

const tripStore = useTripStore()
const chartRef = ref(null)

const summary = computed(() => tripStore.currentTrip.budgetSummary || {})
const metrics = computed(() => tripStore.currentTrip.optimizationMetrics || {})

onMounted(() => {
  if (!chartRef.value) return
  const chart = echarts.init(chartRef.value)
  const b = summary.value.breakdown || {}
  chart.setOption({
    tooltip: { trigger: 'item' },
    legend: { bottom: 0 },
    series: [
      {
        name: '预算结构',
        type: 'pie',
        radius: ['42%', '68%'],
        data: [
          { value: b.scenic || 0, name: '景区门票' },
          { value: b.food || 0, name: '餐饮过早' },
          { value: b.hotel || 0, name: '住宿酒店' },
          { value: b.transport || 0, name: '市内交通' },
        ],
      },
    ],
  })
})
</script>
