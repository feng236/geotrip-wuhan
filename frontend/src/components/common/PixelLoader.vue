<template>
  <div v-if="visible" class="loader-overlay" aria-live="polite">
    <div class="loader-inner">
      <div class="loader-title">{{ text }}</div>
      <div class="loader-bar-outer">
        <div class="loader-bar-fill" :style="{ width: `${progress}%` }"></div>
      </div>
      <div class="loader-pct">{{ Math.floor(progress) }}%</div>
      <div class="loader-bot-box">
        <div
          v-if="spriteReady"
          class="spr"
          :style="spriteStyle"
        ></div>
        <svg v-else width="96" height="96" viewBox="0 0 24 24" shape-rendering="crispEdges" aria-hidden="true">
          <rect x="10" y="1" width="4" height="3" fill="#FF8A3D"/>
          <rect x="11" y="4" width="2" height="3" fill="#10223F"/>
          <rect x="6" y="7" width="12" height="9" fill="#10223F"/>
          <rect x="7" y="8" width="10" height="7" fill="#FFFFFF"/>
          <rect x="8" y="9" width="8" height="5" fill="#5B9BEA"/>
          <rect x="10" y="10" width="5" height="3" fill="#10223F"/>
          <rect x="11" y="11" width="1" height="1" fill="#FFFFFF"/>
          <rect x="14" y="11" width="1" height="1" fill="#FFFFFF"/>
          <rect x="4" y="16" width="14" height="5" fill="#10223F"/>
          <rect x="6" y="17" width="3" height="3" fill="#5B9BEA"/>
          <rect x="12" y="17" width="3" height="3" fill="#5B9BEA"/>
        </svg>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  text: { type: String, default: 'LOADING' },
})

const CF = 'https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/'
const ROBOT_URL = `https://images.higgs.ai/?default=1&output=webp&url=${encodeURIComponent(
  CF + 'hf_20261119_114219_da7f3bc1-706d-4ffb-b8e0-c0a2f6b40c76.png'
)}&w=2240&q=85`

const FIRST_FRAME = {
  S:  { box: [79, 59, 220, 266], flip: false },
  SE: { box: [86, 1465, 198, 260], flip: false },
  E:  { box: [86, 769, 213, 275], flip: true },
  NE: { box: [84, 1120, 212, 266], flip: false },
  N:  { box: [83, 416, 213, 275], flip: false },
  NW: { box: [84, 1120, 212, 266], flip: true },
  W:  { box: [86, 769, 213, 275], flip: false },
  SW: { box: [86, 1465, 198, 260], flip: true },
}
const DIRS = ['S', 'SE', 'E', 'NE', 'N', 'NW', 'W', 'SW']

const progress = ref(0)
const dirIdx = ref(0)
const spriteReady = ref(false)
let progTimer = null
let spinTimer = null

const spriteStyle = computed(() => {
  const d = FIRST_FRAME[DIRS[dirIdx.value % DIRS.length]]
  const [x, y, w, h] = d.box
  const fx = x + w / 2 - 120
  const fy = y + h - 290 + 6
  const targetH = Math.min(window.innerHeight * 0.28, 210)
  const k = targetH / 290
  return {
    width: `${240 * k}px`,
    height: `${targetH}px`,
    backgroundImage: `url("${ROBOT_URL}")`,
    backgroundSize: `${2240 * k}px ${1792 * k}px`,
    backgroundPosition: `${-fx * k}px ${-fy * k}px`,
    backgroundRepeat: 'no-repeat',
    imageRendering: 'pixelated',
    transform: d.flip ? 'scaleX(-1)' : '',
  }
})

function startAnim() {
  stopAnim()
  const img = new Image()
  img.onload = () => { spriteReady.value = true }
  img.onerror = () => { spriteReady.value = false }
  img.src = ROBOT_URL

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  progress.value = reduced ? 100 : 8
  dirIdx.value = 0

  if (reduced) return

  progTimer = setInterval(() => {
    progress.value = Math.min(100, progress.value + Math.random() * 6 + 4)
  }, 40)
  spinTimer = setInterval(() => {
    dirIdx.value = (dirIdx.value + 1) % DIRS.length
  }, 120)
}

function stopAnim() {
  clearInterval(progTimer)
  clearInterval(spinTimer)
  progTimer = null
  spinTimer = null
}

watch(
  () => props.visible,
  (val) => {
    if (val) startAnim()
    else stopAnim()
  },
  { immediate: true }
)

onBeforeUnmount(stopAnim)
</script>

<style scoped>
.loader-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: var(--bg);
  user-select: none;
}
.loader-inner {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 16px;
  font-family: var(--px-font);
  color: var(--ink);
}
.loader-title {
  font-size: 20px;
  letter-spacing: 0.05em;
  margin-bottom: 16px;
}
.loader-bar-outer {
  width: min(360px, 82vw);
  height: 28px;
  border: 5px solid var(--ink);
  background: #0b1830;
  padding: 3px;
  margin-bottom: 14px;
}
.loader-bar-fill {
  height: 100%;
  background: var(--accent);
  transition: width 0.04s linear;
}
.loader-pct {
  font-size: 16px;
  margin-bottom: 20px;
}
.loader-bot-box {
  width: min(30vh, 220px);
  height: min(30vh, 220px);
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
