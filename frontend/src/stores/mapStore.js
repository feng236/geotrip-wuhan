import { defineStore } from 'pinia'

export const DAY_COLORS = ['#1890FF', '#52C41A', '#FA8C16', '#722ED1', '#EB2F96']

/**
 * 地图视图与覆盖物状态管理（支持高德在线地图与内置矢量图双模式，成员 C 负责）
 */
export const useMapStore = defineStore('map', {
  state: () => ({
    mapMode: 'amap', // 'amap' | 'vector'
    mapInstance: null,
    AMapRef: null,
    dayOverlayGroups: {},
  }),
  actions: {
    initMap(AMap, mapInstance) {
      this.AMapRef = AMap
      this.mapInstance = mapInstance
    },
    renderDaysOnAmap(days, onMarkerClick) {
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
          const poly = node.nextRoute?.polyline
          if (poly) {
            poly.split(';').forEach((seg) => {
              const parts = seg.split(',')
              if (parts.length === 2) path.push([Number(parts[0]), Number(parts[1])])
            })
          }

          const marker = new AMap.Marker({
            position: pos,
            content: `<div style="background:${color};color:#fff;padding:2px 7px;border-radius:12px;font-size:12px;font-weight:bold;box-shadow:0 2px 6px rgba(0,0,0,0.3);white-space:nowrap;">D${day.dayIndex}-${idx + 1} ${node.name}</div>`,
            offset: new AMap.Pixel(-20, -14),
          })
          marker.on('click', () => onMarkerClick?.(day.dayIndex, idx + 1))
          group.addOverlay(marker)
        })

        if (path.length >= 2) {
          group.addOverlay(
            new AMap.Polyline({
              path,
              strokeColor: color,
              strokeWeight: 5,
              strokeOpacity: 0.85,
              showDir: true,
            })
          )
        }
      })
      map.setFitView()
    },
    focusNode(node) {
      if (!this.mapInstance || !node?.location) return
      this.mapInstance.setZoomAndCenter(15, [node.location.lng, node.location.lat])
    },
  },
})
