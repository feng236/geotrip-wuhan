<template>
  <div class="ai-panel">
    <!-- 1. 一句话生成游玩攻略（双模式） -->
    <el-card shadow="never" class="block-card">
      <template #header>
        <strong>1. AI 一句话生成武汉游玩攻略</strong>
      </template>

      <el-input
        v-model="prompt"
        type="textarea"
        :rows="2"
        placeholder="如：武汉3天、带父母、预算2000、想吃地道过早"
      />

      <div class="mode-row">
        <span class="label">路线规划模式：</span>
        <el-radio-group v-model="planMode" size="small">
          <el-radio-button value="spatial_algo">多目标算法排线</el-radio-button>
          <el-radio-button value="ai_direct">AI 直接设路线</el-radio-button>
        </el-radio-group>
      </div>

      <div v-if="planMode === 'spatial_algo'" class="weights-box">
        <div class="w-item"><span>距离 {{ weights.distance }}</span><el-slider v-model="weights.distance" :min="0" :max="1" :step="0.05" size="small" /></div>
        <div class="w-item"><span>时间 {{ weights.time }}</span><el-slider v-model="weights.time" :min="0" :max="1" :step="0.05" size="small" /></div>
        <div class="w-item"><span>成本 {{ weights.cost }}</span><el-slider v-model="weights.cost" :min="0" :max="1" :step="0.05" size="small" /></div>
        <div class="w-item"><span>偏好 {{ weights.preference }}</span><el-slider v-model="weights.preference" :min="0" :max="1" :step="0.05" size="small" /></div>
      </div>

      <el-button type="primary" style="width: 100%; margin-top: 8px" :loading="tripStore.loading" @click="onGenerateGuide">
        生成武汉攻略与路线图
      </el-button>
    </el-card>

    <!-- 2. 小红书文案成图 -->
    <el-card shadow="never" class="block-card">
      <template #header>
        <strong>2. 小红书文案成图</strong>
      </template>

      <el-input
        v-model="xhsText"
        type="textarea"
        :rows="3"
        placeholder="粘贴小红书/游记攻略文案（支持省博、武大、赵师傅等口语简称）"
      />
      <div class="xhs-actions">
        <el-input-number v-model="xhsDays" :min="1" :max="5" size="small" />
        <el-button type="success" style="flex: 1" :loading="tripStore.loading" @click="onExtractXhs">
          提取地点并在矢量图成图
        </el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useTripStore } from '../../stores/tripStore'

const tripStore = useTripStore()

const prompt = ref('武汉3天、带父母、预算2000、想吃地道过早')
const planMode = ref('spatial_algo')
const weights = reactive({ distance: 0.35, time: 0.25, cost: 0.2, preference: 0.2 })

const xhsText = ref('周末武汉游玩！早上先去粮道街赵师傅吃热干面，上午登黄鹤楼，下午去省博和东湖绿道，第二天逛古德寺和汉口江滩。')
const xhsDays = ref(2)

async function onGenerateGuide() {
  if (!prompt.value.trim()) return
  await tripStore.generateByAi({
    prompt: prompt.value,
    planMode: planMode.value,
    transportMode: 'transit',
    avoidCrossRiver: true,
    weights,
  })
  ElMessage.success('攻略与路线已生成')
}

async function onExtractXhs() {
  if (!xhsText.value.trim()) return
  await tripStore.generateFromXiaohongshu({
    rawText: xhsText.value,
    daysCount: xhsDays.value,
    transportMode: 'transit',
  })
  ElMessage.success('已从文案抽取地点并完成成图')
}
</script>

<style scoped>
.block-card {
  margin-bottom: 12px;
}
.mode-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
  font-size: 12px;
}
.weights-box {
  margin-top: 8px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px 12px;
  font-size: 12px;
  color: #666;
}
.xhs-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
</style>
