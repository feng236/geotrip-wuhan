import { defineStore } from 'pinia'
import { markRaw } from 'vue'
import { DAY_PALETTE, nodePosition, routeLeg } from '../data/wuhanScenicCards'

export const DAY_COLORS = DAY_PALETTE

/**
 * 地图视图与覆盖物状态管理（支持真实高德在线地图与内置像素矢量图双模式）
 */
export const useMapStore = defineStore('map', {
  state: () => ({
    mapMode: 'vector',
    onlyActiveDay: true,
    mapInstance: null,
    AMapRef: null,
    dayOverlayGroups: {},
  }),
  actions: {
    initMap(AMap, mapInstance) {
      this.AMapRef = markRaw(AMap)
      this.mapInstance = markRaw(mapInstance)
    },
    destroyMap() {
      this.mapInstance?.destroy()
      this.mapInstance = null
      this.AMapRef = null
      this.dayOverlayGroups = {}
    },
    renderDaysOnAmap(days, onMarkerClick, activeDayIndex = null) {
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (!AMap || !map) return

      Object.values(this.dayOverlayGroups).forEach((grp) => {
        grp.clearOverlays()
        map.remove(grp)
      })
      this.dayOverlayGroups = {}

      ;(days || []).forEach((day) => {
        if (this.onlyActiveDay && activeDayIndex != null && day.dayIndex !== activeDayIndex) return
        const color = /^#[0-9a-f]{6}$/i.test(day.dayColor || '') ? day.dayColor : DAY_COLORS[(day.dayIndex - 1) % DAY_COLORS.length]

        if (!this.dayOverlayGroups[day.dayIndex]) {
          this.dayOverlayGroups[day.dayIndex] = markRaw(new AMap.OverlayGroup())
          map.add(this.dayOverlayGroups[day.dayIndex])
        }
        const group = this.dayOverlayGroups[day.dayIndex]

        ;(day.nodes || []).forEach((node, idx) => {
          const pos = nodePosition(node)
          if (!pos) return
          const path = routeLeg(node, day.nodes[idx + 1])
          if (path.length > 1) {
            group.addOverlay(new AMap.Polyline({
              path,
              strokeColor: color,
              strokeWeight: 5,
              strokeStyle: node.nextRoute?.source === 'amap' ? 'solid' : 'dashed',
              showDir: true,
            }))
          }

          const shortName = String(node.name || '未命名').split('（')[0].slice(0, 8)
          const label = document.createElement('div')
          label.style.cssText = `background:${color};color:#10223F;padding:3px 9px;border:2px solid #10223F;border-radius:9999px;font-size:12px;font-weight:700;white-space:nowrap;`
          label.textContent = `D${day.dayIndex}-${idx + 1} ${shortName}`
          const marker = new AMap.Marker({
            position: pos,
            content: label,
            anchor: 'center',
            offset: new AMap.Pixel(0, -14),
          })
          marker.on('click', () => onMarkerClick?.(day.dayIndex, idx + 1))
          group.addOverlay(marker)
        })

      })

      const overlays = Object.values(this.dayOverlayGroups).flatMap((group) => group.getOverlays())
      if (overlays.length) map.setFitView(overlays, false, [45, 96, 45, 96], 16)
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
      const firstValidPos = (targetDay?.nodes || []).map(nodePosition).find(Boolean)
      if (firstValidPos) {
        this.mapInstance.setZoomAndCenter(13, firstValidPos)
      }
    },
    focusNode(node) {
      const pos = nodePosition(node)
      if (!this.mapInstance || !pos) return
      this.mapInstance.setZoomAndCenter(15, pos)
    },
  },
})
