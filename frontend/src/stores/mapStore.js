import { defineStore } from 'pinia'

export const DAY_COLORS = ['#1890FF', '#52C41A', '#FA8C16', '#722ED1', '#EB2F96']

/**
 * WebGIS 地图实例与分日覆盖物 OverlayGroup 状态管理（成员 D 负责）
 */
export const useMapStore = defineStore('map', {
  state: () => ({
    mapInstance: null,
    AMapRef: null,
    dayOverlayGroups: {},
    bufferLayerGroup: null,
    showZonesLayer: false,
    showSubwayLayer: false,
  }),
  actions: {
    initMap(AMap, mapInstance) {
      this.AMapRef = AMap
      this.mapInstance = mapInstance
      this.bufferLayerGroup = new AMap.OverlayGroup()
      mapInstance.add(this.bufferLayerGroup)
    },
    renderAllDays(days, onMarkerClick) {
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (!AMap || !map) return

      Object.values(this.dayOverlayGroups).forEach((grp) => grp.clearOverlays())

      days.forEach((day, dIdx) => {
        const color = day.dayColor || DAY_COLORS[dIdx % DAY_COLORS.length]
        if (!this.dayOverlayGroups[day.dayIndex]) {
          this.dayOverlayGroups[day.dayIndex] = new AMap.OverlayGroup()
          map.add(this.dayOverlayGroups[day.dayIndex])
        }
        const group = this.dayOverlayGroups[day.dayIndex]
        const path = []

        ;(day.nodes || []).forEach((node, idx) => {
          const pos = [node.location.lng, node.location.lat]
          path.push(pos)
          const marker = new AMap.Marker({
            position: pos,
            content: `<div style="background:${color};color:#fff;padding:2px 7px;border-radius:12px;font-size:12px;font-weight:bold;box-shadow:0 2px 6px rgba(0,0,0,0.3);white-space:nowrap;">D${day.dayIndex}-${idx + 1} ${node.name}</div>`,
            offset: new AMap.Pixel(-20, -14),
          })
          marker.on('click', () => onMarkerClick?.(node.nodeId))
          group.addOverlay(marker)
        })

        if (path.length >= 2) {
          const polyline = new AMap.Polyline({
            path,
            strokeColor: color,
            strokeWeight: 5,
            strokeOpacity: 0.85,
            showDir: true,
          })
          group.addOverlay(polyline)
        }
      })
      map.setFitView()
    },
    focusNode(node) {
      if (!this.mapInstance || !node?.location) return
      this.mapInstance.setZoomAndCenter(15, [node.location.lng, node.location.lat])
    },
    executeMapActions(actions = []) {
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (!AMap || !map) return

      for (const act of actions) {
        if (act.type === 'draw_buffer' && Array.isArray(act.center)) {
          this.bufferLayerGroup?.clearOverlays()
          const circle = new AMap.Circle({
            center: act.center,
            radius: act.radiusMeters || 1000,
            strokeColor: '#1890FF',
            strokeWeight: 2,
            fillColor: '#1890FF',
            fillOpacity: 0.12,
          })
          this.bufferLayerGroup?.addOverlay(circle)
        } else if (act.type === 'fit_bounds') {
          map.setFitView()
        }
      }
    },
  },
})
