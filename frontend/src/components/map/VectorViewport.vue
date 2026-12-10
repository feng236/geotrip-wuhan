<template>
  <section class="vector-viewport" aria-label="内置矢量地图">
    <div
      ref="surface"
      class="vector-surface svg-holder"
      :class="{ pannable: !picking && view.zoom > 1, dragging, picking }"
      tabindex="0"
      aria-label="行程图，滚轮或双指缩放，方向键平移，Home 复位"
      v-html="renderedSvg"
      @wheel.prevent="onWheel"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="finishPointer"
      @pointercancel="finishPointer"
      @lostpointercapture="finishPointer"
      @touchstart.passive="onPinchStart"
      @touchmove.passive="onPinchMove"
      @touchend.passive="onPinchEnd"
      @touchcancel.passive="onPinchEnd"
      @click="onClick"
      @keydown="onKeyDown"
    ></div>
    <div class="vector-controls" role="group" aria-label="内置地图视野设置">
      <button type="button" class="vector-btn vector-reset" @click="resetView">复位</button>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import {
  initialVectorView, MIN_VECTOR_ZOOM, panVectorView, vectorViewBox, zoomVectorView,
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
let pinchDistance = 0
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
  pinchDistance = 0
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

function touchDistance(a, b) {
  return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)
}

function onPinchStart(event) {
  if (props.picking || event.touches.length !== 2) return
  if (pointer) finishPointer({ pointerId: pointer.id })
  pinchDistance = touchDistance(...event.touches)
  suppressClick = true
}

function onPinchMove(event) {
  if (!pinchDistance || props.picking || event.touches.length !== 2) return
  const [a, b] = event.touches
  const distance = touchDistance(a, b)
  if (!distance) return
  const [x, y] = cursorPoint({ clientX: (a.clientX + b.clientX) / 2, clientY: (a.clientY + b.clientY) / 2 })
  zoomBy(distance / pinchDistance, x, y)
  pinchDistance = distance
}

function onPinchEnd(event) {
  if (event.touches.length < 2) pinchDistance = 0
}

function onPointerDown(event) {
  if (!event.isPrimary || pinchDistance) return
  suppressClick = false
  if (props.picking || pointer || event.button !== 0 || view.value.zoom <= MIN_VECTOR_ZOOM) return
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
.vector-btn { min-width: 44px; height: 44px; border: 1px solid #447166; border-radius: 11px; background: #fff; color: #173e35; box-shadow: 0 2px 8px #173e3520; font-size: 1rem; font-weight: 700; cursor: pointer; }
.vector-btn:disabled { opacity: .5; cursor: default; }
.vector-reset { padding: 0 10px; }
</style>
