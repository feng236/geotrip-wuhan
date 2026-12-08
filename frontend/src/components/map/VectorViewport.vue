<template>
  <section class="vector-viewport" aria-label="内置矢量地图">
    <div
      ref="surface"
      class="vector-surface svg-holder"
      :class="{ pannable: !picking && view.zoom > 1, dragging, picking }"
      tabindex="0"
      aria-label="矢量地图，可使用加减号缩放，方向键平移，Home 复位"
      v-html="renderedSvg"
      @wheel.prevent="onWheel"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="finishPointer"
      @pointercancel="finishPointer"
      @lostpointercapture="finishPointer"
      @click="onClick"
      @keydown="onKeyDown"
    ></div>
    <div class="vector-controls" role="group" aria-label="内置地图视野设置">
      <button type="button" class="vector-btn" aria-label="放大内置地图" :disabled="view.zoom >= MAX_VECTOR_ZOOM" @click="zoomBy(1.35)">+</button>
      <button type="button" class="vector-btn" aria-label="缩小内置地图" :disabled="view.zoom <= MIN_VECTOR_ZOOM" @click="zoomBy(1 / 1.35)">−</button>
      <button type="button" class="vector-btn vector-reset" @click="resetView">复位</button>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import {
  initialVectorView, MAX_VECTOR_ZOOM, MIN_VECTOR_ZOOM, panVectorView, vectorViewBox, zoomVectorView,
} from '../../data/vectorViewport'

const props = defineProps({
  svg: { type: String, required: true },
  scopeRevision: { type: Number, default: 0 },
  picking: { type: Boolean, default: false },
})
const emit = defineEmits(['select-node', 'pick-point'])
const surface = ref(null)
const view = ref(initialVectorView())
const dragging = ref(false)
let pointer = null
let suppressClick = false

// Keep the original SVG and its event targets intact while panning or zooming.
const renderedSvg = computed(() => props.svg)
function syncViewBox() {
  surface.value?.querySelector('svg')?.setAttribute('viewBox', vectorViewBox(view.value).join(' '))
}
watch([view, renderedSvg, surface], () => nextTick(syncViewBox), { flush: 'post', immediate: true })
watch(() => props.scopeRevision, resetView)

function resetView() {
  if (pointer) finishPointer({ pointerId: pointer.id })
  view.value = initialVectorView()
}

function cursorPoint(event) {
  const svg = surface.value?.querySelector('svg')
  const matrix = svg?.getScreenCTM()
  if (!matrix) return [0.5, 0.5]
  const pt = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
  const [x, y, width, height] = vectorViewBox(view.value)
  return [(pt.x - x) / width, (pt.y - y) / height]
}

function zoomBy(factor, fx, fy) {
  view.value = zoomVectorView(view.value, view.value.zoom * factor, fx, fy)
}

function onWheel(event) {
  if (!event.deltaY) return
  const [x, y] = cursorPoint(event)
  zoomBy(event.deltaY < 0 ? 1.2 : 1 / 1.2, x, y)
}

function onPointerDown(event) {
  suppressClick = false
  if (pointer || event.button !== 0 || view.value.zoom <= MIN_VECTOR_ZOOM) return
  const matrix = surface.value?.querySelector('svg')?.getScreenCTM()
  if (!matrix?.a || !matrix?.d) return
  pointer = { id: event.pointerId, x: event.clientX, y: event.clientY, sx: matrix.a, sy: matrix.d, start: view.value }
}

function onPointerMove(event) {
  if (pointer?.id !== event.pointerId) return
  const dx = event.clientX - pointer.x
  const dy = event.clientY - pointer.y
  if (!dragging.value && Math.hypot(dx, dy) < 5) return
  if (!dragging.value) {
    dragging.value = true
    surface.value?.setPointerCapture(event.pointerId)
  }
  view.value = panVectorView(pointer.start, -dx / pointer.sx, -dy / pointer.sy)
}

function finishPointer(event) {
  if (pointer?.id !== event.pointerId) return
  suppressClick = dragging.value
  pointer = null
  dragging.value = false
  if (surface.value?.hasPointerCapture(event.pointerId)) surface.value.releasePointerCapture(event.pointerId)
}

function selectMarker(target) {
  const node = target.closest?.('.svg-node')
  if (!node) return
  emit('select-node', Number(node.dataset.day), Number(node.dataset.order))
}

function onClick(event) {
  if (suppressClick) return
  if (props.picking) {
    const svg = surface.value?.querySelector('svg')
    const matrix = svg?.getScreenCTM()
    if (!matrix) return
    const pt = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
    emit('pick-point', { x: pt.x, y: pt.y })
    return
  }
  selectMarker(event.target)
}

function onKeyDown(event) {
  const step = 38 / view.value.zoom
  const offsets = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }
  if (event.key === 'Enter' || event.key === ' ') selectMarker(event.target)
  else if (event.key === '+' || event.key === '=') zoomBy(1.35)
  else if (event.key === '-') zoomBy(1 / 1.35)
  else if (event.key === 'Home') resetView()
  else if (offsets[event.key]) view.value = panVectorView(view.value, ...offsets[event.key])
  else return
  event.preventDefault()
}
</script>

<style scoped>
.vector-viewport { position: relative; width: 100%; height: 100%; min-width: 0; overflow: hidden; }
.vector-surface { box-sizing: border-box; width: 100%; height: 100%; padding: 8px; touch-action: none; user-select: none; }
.vector-surface:focus-visible { outline: 2px solid var(--sky); outline-offset: -4px; }
.vector-surface.pannable { cursor: grab; }
.vector-surface.picking, .vector-surface.picking :deep(svg *) { cursor: crosshair !important; }
.vector-surface.dragging, .vector-surface.dragging :deep(svg *) { cursor: grabbing !important; }
.vector-controls { position: absolute; right: 16px; bottom: 16px; display: flex; gap: 6px; }
.vector-btn { min-width: 36px; height: 36px; border: 2px solid var(--ink); border-radius: 9px; background: #fff; color: var(--ink); font-weight: 700; cursor: pointer; }
.vector-btn:disabled { opacity: .5; cursor: default; }
.vector-reset { padding: 0 10px; }
</style>
