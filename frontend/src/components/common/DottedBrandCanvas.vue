<template>
  <div
    ref="boxRef"
    class="dotted-brand-box"
    :aria-label="`${topText} ${bottomText}`"
    @mousemove="onMouseMove"
    @mouseleave="pointerOn = false"
    @touchstart.passive="onTouch"
    @touchmove.passive="onTouch"
    @touchend="pointerOn = false"
  >
    <canvas ref="canvasRef" class="dotted-canvas"></canvas>
  </div>
</template>

<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'

const props = defineProps({
  topText: { type: String, default: 'GEOTRIP' },
  bottomText: { type: String, default: 'WUHAN' },
})

const boxRef = ref(null)
const canvasRef = ref(null)

let dots = []
let cssW = 460
let cssH = 220
let introStart = 0
let introDone = false
let pointerOn = false
let cx = -9999
let cy = -9999
let sx = -9999
let sy = -9999
let rafId = null
let resizeObs = null

const isReduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

function drawWavyWord(octx, text, centerX, baseY, fontSize, waveAmp, waveFreq, phase) {
  octx.font = `900 ${fontSize}px Inter, "Arial Black", sans-serif`
  octx.textBaseline = 'middle'
  octx.textAlign = 'center'
  const chars = [...text]
  const widths = chars.map((ch) => Math.max(fontSize * 0.56, octx.measureText(ch).width * 0.94))
  const totalW = widths.reduce((a, b) => a + b, 0)
  let curX = centerX - totalW / 2

  chars.forEach((ch, idx) => {
    const cw = widths[idx]
    const charX = curX + cw / 2
    const norm = (idx / Math.max(1, chars.length - 1)) * Math.PI * waveFreq + phase
    const charY = baseY + Math.sin(norm) * waveAmp
    const rot = Math.cos(norm) * 0.14
    octx.save()
    octx.translate(charX, charY)
    octx.rotate(rot)
    octx.scale(0.95, 1.15)
    octx.fillText(ch, 0, 0)
    octx.restore()
    curX += cw
  })
}

function sampleDots() {
  const box = boxRef.value
  const canvas = canvasRef.value
  if (!box || !canvas) return
  const rect = box.getBoundingClientRect()
  cssW = Math.max(260, Math.round(rect.width))
  cssH = Math.max(130, Math.round(rect.height))
  const dpr = Math.min(window.devicePixelRatio || 1, 2)

  canvas.width = Math.round(cssW * dpr)
  canvas.height = Math.round(cssH * dpr)

  const off = document.createElement('canvas')
  off.width = cssW
  off.height = cssH
  const octx = off.getContext('2d')
  octx.clearRect(0, 0, cssW, cssH)
  octx.fillStyle = '#5B9BEA'

  const topSize = Math.round(Math.min(cssH * 0.42, cssW * 0.175))
  const botSize = Math.round(Math.min(cssH * 0.44, cssW * 0.19))

  drawWavyWord(octx, props.topText, cssW * 0.47, cssH * 0.30, topSize, cssH * 0.065, 1.45, -0.3)
  drawWavyWord(octx, props.bottomText, cssW * 0.52, cssH * 0.69, botSize, cssH * 0.075, 1.55, 0.4)

  const data = octx.getImageData(0, 0, cssW, cssH).data
  const nextDots = []
  for (let y = 0; y < cssH; y += 4) {
    for (let x = 0; x < cssW; x += 4) {
      if (data[(y * cssW + x) * 4 + 3] > 128) {
        nextDots.push({
          hx: x,
          hy: y,
          x,
          y,
          vx: 0,
          vy: 0,
          jitter: Math.random() * 120,
        })
      }
    }
  }
  dots = nextDots
}

function step(ts) {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, cssW, cssH)
  ctx.fillStyle = '#5B9BEA'

  const elapsed = ts - introStart
  if (isReduced() || elapsed >= 1750) {
    introDone = true
  }

  if (!introDone) {
    for (let i = 0; i < dots.length; i++) {
      const d = dots[i]
      const raw = (elapsed - 120 - (d.hx / cssW) * 900 - d.jitter) / 620
      const p = Math.max(0, Math.min(1, raw))
      if (p <= 0) continue
      const k = 1 - Math.pow(1 - p, 3)
      const r = 1.5 * k
      const py = d.hy + (1 - k) * 20
      ctx.beginPath()
      ctx.arc(d.hx, py, r, 0, Math.PI * 2)
      ctx.fill()
    }
  } else {
    if (pointerOn) {
      if (sx < -500) {
        sx = cx
        sy = cy
      } else {
        sx += (cx - sx) * 0.18
        sy += (cy - sy) * 0.18
      }
    } else {
      sx = -9999
      sy = -9999
    }

    ctx.beginPath()
    const hasCursor = sx > -500
    for (let i = 0; i < dots.length; i++) {
      const d = dots[i]
      if (hasCursor) {
        const dx = d.x - sx
        const dy = d.y - sy
        const dist = Math.hypot(dx, dy)
        if (dist < 120 && dist > 0.001) {
          const force = Math.pow(1 - dist / 120, 3) * 2.2
          const nx = dx / dist
          const ny = dy / dist
          d.vx += nx * force + -ny * (0.35 * force)
          d.vy += ny * force + nx * (0.35 * force)
        }
      }
      d.vx += (d.hx - d.x) * 0.028
      d.vy += (d.hy - d.y) * 0.028
      d.vx *= 0.86
      d.vy *= 0.86
      d.x += d.vx
      d.y += d.vy

      ctx.moveTo(d.x + 1.5, d.y)
      ctx.arc(d.x, d.y, 1.5, 0, Math.PI * 2)
    }
    ctx.fill()
  }

  rafId = requestAnimationFrame(step)
}

function updatePointer(clientX, clientY) {
  const rect = boxRef.value?.getBoundingClientRect()
  if (!rect) return
  pointerOn = true
  cx = clientX - rect.left
  cy = clientY - rect.top
}

function onMouseMove(e) {
  updatePointer(e.clientX, e.clientY)
}

function onTouch(e) {
  if (e.touches?.[0]) {
    updatePointer(e.touches[0].clientX, e.touches[0].clientY)
  }
}

onMounted(() => {
  introStart = performance.now()
  introDone = isReduced()
  sampleDots()
  rafId = requestAnimationFrame(step)
  if (typeof ResizeObserver !== 'undefined' && boxRef.value) {
    resizeObs = new ResizeObserver(() => sampleDots())
    resizeObs.observe(boxRef.value)
  }
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  resizeObs?.disconnect()
})
</script>

<style scoped>
.dotted-brand-box {
  width: 100%;
  height: clamp(140px, 21vw, 220px);
  position: relative;
  touch-action: none;
  user-select: none;
}
.dotted-canvas {
  width: 100%;
  height: 100%;
  display: block;
}
</style>
