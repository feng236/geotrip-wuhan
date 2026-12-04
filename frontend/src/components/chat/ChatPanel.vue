<template>
  <div class="chat-panel">
    <div class="preset-pills">
      <el-tag
        v-for="preset in presets"
        :key="preset"
        size="small"
        effect="plain"
        class="pill"
        @click="sendMessage(preset)"
      >
        {{ preset }}
      </el-tag>
    </div>

    <div class="message-list">
      <div v-for="(msg, idx) in messages" :key="idx" :class="['msg-item', msg.role]">
        <el-collapse v-if="msg.traces?.length" class="trace-box">
          <el-collapse-item title="AI 空间思考链与工具调用记录">
            <div v-for="(t, tIdx) in msg.traces" :key="tIdx" class="trace-line">
              <strong>[{{ t.type }}]</strong> {{ t.text }}
            </div>
          </el-collapse-item>
        </el-collapse>
        <div class="msg-bubble">{{ msg.content }}</div>
      </div>
    </div>

    <div class="input-row">
      <el-input
        v-model="inputText"
        placeholder="如：第二天下午下雨了，把户外换成室内场馆"
        @keyup.enter="sendMessage(inputText)"
      />
      <el-button type="primary" :loading="streaming" @click="sendMessage(inputText)">发送</el-button>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { streamAgentChat } from '../../api/sse'
import { useTripStore } from '../../stores/tripStore'
import { useMapStore } from '../../stores/mapStore'

const tripStore = useTripStore()
const mapStore = useMapStore()

const presets = [
  '武汉3天、带父母、预算2000、想吃地道过早',
  '第二天下午预报下雨，换成室内场馆',
]

const inputText = ref('')
const streaming = ref(false)
const messages = reactive([
  {
    role: 'assistant',
    content: '你好！我是智迹·武汉空间规划智能体。可以让我为你生成不绕路的武汉行程，或通过对话局部修改日程。',
    traces: [],
  },
])

async function sendMessage(text) {
  const msg = (text || '').trim()
  if (!msg || streaming.value) return
  inputText.value = ''

  messages.push({ role: 'user', content: msg, traces: [] })
  const aiMsg = reactive({ role: 'assistant', content: '', traces: [] })
  messages.push(aiMsg)
  streaming.value = true

  try {
    await streamAgentChat(
      { tripId: tripStore.currentTrip.tripId || 1, message: msg, currentDayFocus: tripStore.activeDayIndex },
      {
        thought: (d) => aiMsg.traces.push({ type: '思考', text: d.text }),
        tool_call: (d) => aiMsg.traces.push({ type: '调用工具', text: `${d.tool}(${JSON.stringify(d.args)})` }),
        tool_result: (d) => aiMsg.traces.push({ type: '返回结果', text: d.summary }),
        text_delta: (d) => { aiMsg.content += d.delta },
        map_actions: (d) => mapStore.executeMapActions(d.actions),
      }
    )
  } catch (err) {
    aiMsg.content = aiMsg.content || `智能体调用失败（${err.message}），请在“每日行程表”手动拖拽调整。`
  } finally {
    streaming.value = false
  }
}
</script>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 130px);
}
.preset-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}
.pill {
  cursor: pointer;
}
.message-list {
  flex: 1;
  overflow-y: auto;
  padding-right: 4px;
}
.msg-item {
  margin-bottom: 12px;
}
.msg-item.user {
  text-align: right;
}
.msg-bubble {
  display: inline-block;
  padding: 8px 12px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid #ebeef5;
  font-size: 13px;
  line-height: 1.6;
  text-align: left;
  max-width: 92%;
}
.msg-item.user .msg-bubble {
  background: #e6f7ff;
  border-color: #91d5ff;
}
.trace-box {
  margin-bottom: 6px;
  font-size: 12px;
}
.trace-line {
  font-size: 12px;
  color: #555;
  line-height: 1.5;
}
.input-row {
  display: flex;
  gap: 8px;
  padding-top: 8px;
}
</style>
