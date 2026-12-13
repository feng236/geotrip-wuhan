export const VECTOR_WIDTH = 900
export const VECTOR_HEIGHT = 560
export const MIN_VECTOR_ZOOM = 1
export const MAX_VECTOR_ZOOM = 5

export function initialVectorView() {
  return { x: 0, y: 0, zoom: MIN_VECTOR_ZOOM }
}

const clamp = (value, min, max) => Math.max(min, Math.min(max, value))

export function vectorViewBox(view) {
  return [view.x, view.y, VECTOR_WIDTH / view.zoom, VECTOR_HEIGHT / view.zoom]
}

export function panVectorView(view, dx, dy) {
  return {
    x: clamp(view.x + dx, 0, VECTOR_WIDTH - VECTOR_WIDTH / view.zoom),
    y: clamp(view.y + dy, 0, VECTOR_HEIGHT - VECTOR_HEIGHT / view.zoom),
    zoom: view.zoom,
  }
}

export function zoomVectorView(view, targetZoom, fx = 0.5, fy = 0.5) {
  const zoom = clamp(targetZoom, MIN_VECTOR_ZOOM, MAX_VECTOR_ZOOM)
  const xFactor = (VECTOR_WIDTH / view.zoom - VECTOR_WIDTH / zoom) * clamp(fx, 0, 1)
  const yFactor = (VECTOR_HEIGHT / view.zoom - VECTOR_HEIGHT / zoom) * clamp(fy, 0, 1)
  return panVectorView({ ...view, zoom }, xFactor, yFactor)
}
