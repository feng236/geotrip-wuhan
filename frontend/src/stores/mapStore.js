import { defineStore } from 'pinia'
import { DAY_PALETTE } from '../data/wuhanScenicCards'

export const DAY_COLORS = DAY_PALETTE

/**
 * 地图视图与覆盖物状态管理（支持真实高德在线地图与内置像素矢量图双模式）
 */
export const useMapStore = defineStore('map', {
  state: () => ({
    mapMode: 'amap', // 'amap' | 'vector'
    onlyActiveDay: false,
    mapInstance: null,
    AMapRef: null,
    dayOverlayGroups: {},
  }),
  actions: {
    initMap(AMap, mapInstance) {
      this.AMapRef = AMap
      this.mapInstance = mapInstance
    },
    renderDaysOnAmap(days, onMarkerClick, activeDayIndex = null) {
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (!AMap || !map) return

      Object.values(this.dayOverlayGroups).forEach((grp) => grp.clearOverlays())

      ;(days || []).forEach((day, dIdx) => {
        const color = day.dayColor || DAY_COLORS[dIdx % DAY_COLORS.length]
        const dimmed = this.onlyActiveDay && activeDayIndex !== null && day.dayIndex !== activeDayIndex
        const opacity = dimmed ? 0.25 : 0.92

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

          const shortName = node.name.split('（')[0].slice(0, 8)
          const marker = new AMap.Marker({
            position: pos,
            content: `<div style="background:${color};color:#10223F;padding:3px 9px;border:2px solid #10223F;border-radius:9999px;font-size:12px;font-weight:700;box-shadow:2px 2px 0 #10223F;white-space:nowrap;opacity:${opacity};">D${day.dayIndex}-${idx + 1} ${shortName}</div>`,
            offset: new AMap.Pixel(-24, -14),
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
              strokeOpacity: opacity,
              showDir: true,
            })
          )
        }
      })

      if (this.onlyActiveDay && activeDayIndex && this.dayOverlayGroups[activeDayIndex]) {
        const overlays = this.dayOverlayGroups[activeDayIndex].getOverlays()
        if (overlays?.length) map.setFitView(overlays)
      } else {
        map.setFitView()
      }
    },
    focusDay(dayIndex, days) {
      if (!this.mapInstance) return
      const grp = this.dayOverlayGroups[dayIndex]
      if (grp) {
        const overlays = grp.getOverlays()
        if (overlays?.length) {
          this.mapInstance.setFitView(overlays)
          return
        }
      }
      const targetDay = (days || []).find((d) => d.dayIndex === dayIndex)
      const first = targetDay?.nodes?.[0]
      if (first?.location) {
        this.mapInstance.setZoomAndCenter(13, [first.location.lng, first.location.lat])
      }
    },
    focusNode(node) {
      if (!this.mapInstance || !node?.location) return
      this.mapInstance.setZoomAndCenter(15, [node.location.lng, node.location.lat])
    },
  },
})
