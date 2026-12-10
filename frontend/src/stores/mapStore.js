import { defineStore } from 'pinia'
import { markRaw } from 'vue'
import { DAY_PALETTE, inWuhanBounds, nodePosition, routeLeg } from '../data/wuhanScenicCards'
import { getNodeTypeMeta } from '../data/wuhanPlaces'
import { normalizeOrigin } from '../data/tripEdits'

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
    hotelOverlayGroup: null,
    hotelRadiusCircle: null,
    pickMode: false,
    pickTarget: 'schedule',
    pendingPick: null,
    pendingPickMarker: null,
    focusedStation: null,
    focusedStationMarker: null,
    aiOriginDraft: null,
    addPlacePanelOpen: false,
    nearbyCategory: 'hotel',
  }),
  actions: {
    initMap(AMap, mapInstance) {
      this.AMapRef = markRaw(AMap)
      this.mapInstance = markRaw(mapInstance)
    },
    clearNearbyHotelsOnAmap() {
      const map = this.mapInstance
      if (this.hotelOverlayGroup) {
        try {
          this.hotelOverlayGroup.clearOverlays?.()
          map?.remove(this.hotelOverlayGroup)
        } catch {
          // 忽略地图销毁期异常
        }
        this.hotelOverlayGroup = null
      }
      if (this.hotelRadiusCircle) {
        try {
          map?.remove(this.hotelRadiusCircle)
        } catch {
          // 忽略地图销毁期异常
        }
        this.hotelRadiusCircle = null
      }
    },
    openAddPlacePanel(open = true) {
      this.addPlacePanelOpen = Boolean(open)
      if (this.addPlacePanelOpen) this.pickMode = false
    },
    setPickMode(enabled, target = 'schedule') {
      this.pickMode = Boolean(enabled)
      this.pickTarget = this.pickMode ? target : 'schedule'
      if (this.pickMode) {
        this.addPlacePanelOpen = false
      }
    },
    setAiOriginDraft(draft) {
      const norm = normalizeOrigin(draft)
      if (!norm) {
        this.aiOriginDraft = null
        return
      }
      this.aiOriginDraft = {
        ...norm,
        address: String(draft?.address || ''),
      }
    },
    clearAiOriginDraft() {
      this.aiOriginDraft = null
    },
    syncPendingPickOnAmap() {
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (this.pendingPickMarker) {
        try {
          map?.remove(this.pendingPickMarker)
        } catch {
          // 忽略地图销毁期异常
        }
        this.pendingPickMarker = null
      }
      const pick = this.pendingPick
      if (!AMap || !map || !pick || !inWuhanBounds(pick.lng, pick.lat)) return
      const el = document.createElement('div')
      el.style.cssText = 'background:#10223F;color:#FFFFFF;padding:4px 10px;border:2px solid #FBC94B;border-radius:9999px;font-size:12px;font-weight:800;white-space:nowrap;box-shadow:2px 2px 0 #FF8A3D;'
      el.textContent = `🎯 ${String(pick.name || '待确认选点').slice(0, 10)}`
      const marker = new AMap.Marker({
        position: [pick.lng, pick.lat],
        content: el,
        anchor: 'bottom-center',
        offset: new AMap.Pixel(0, -6),
      })
      this.pendingPickMarker = markRaw(marker)
      map.add(marker)
    },
    setPendingPick(pick) {
      if (!pick || !inWuhanBounds(Number(pick.lng), Number(pick.lat))) {
        this.clearPendingPick()
        return
      }
      this.pendingPick = {
        ...pick,
        lng: Math.round(Number(pick.lng) * 1000000) / 1000000,
        lat: Math.round(Number(pick.lat) * 1000000) / 1000000,
      }
      this.syncPendingPickOnAmap()
    },
    clearPendingPick() {
      this.pendingPick = null
      if (this.pendingPickMarker) {
        try {
          this.mapInstance?.remove(this.pendingPickMarker)
        } catch {
          // 忽略地图销毁期异常
        }
        this.pendingPickMarker = null
      }
    },
    renderNearbyPlacesOnAmap(centerPos, places, categoryMeta = {}, onPlaceClick) {
      this.clearNearbyHotelsOnAmap()
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (!AMap || !map || !Array.isArray(centerPos) || centerPos.length < 2) return
      if (!Number.isFinite(centerPos[0]) || !Number.isFinite(centerPos[1])) return

      const accent = categoryMeta?.color || '#7C5CFC'
      const icon = categoryMeta?.icon || '🏨'
      const fallbackLabel = categoryMeta?.label || '地点'

      if (typeof AMap.Circle === 'function') {
        const circle = new AMap.Circle({
          center: centerPos,
          radius: 1000,
          strokeColor: accent,
          strokeOpacity: 0.75,
          strokeWeight: 2,
          strokeStyle: 'dashed',
          fillColor: accent,
          fillOpacity: 0.08,
        })
        this.hotelRadiusCircle = markRaw(circle)
        map.add(circle)
      }

      if (!Array.isArray(places) || !places.length) return
      const grp = markRaw(new AMap.OverlayGroup())
      places.forEach((place) => {
        const pos = nodePosition(place)
        if (!pos) return
        const el = document.createElement('div')
        el.style.cssText = `background:#FFFDF7;color:#10223F;padding:3px 9px;border:2px solid ${accent};border-radius:9999px;font-size:12px;font-weight:700;white-space:nowrap;box-shadow:2px 2px 0 #10223F;cursor:pointer;`
        const shortName = String(place.name || fallbackLabel).split('（')[0].slice(0, 9)
        el.textContent = `${icon} ${shortName}`
        const marker = new AMap.Marker({
          position: pos,
          content: el,
          anchor: 'bottom-center',
          offset: new AMap.Pixel(0, -4),
        })
        marker.on('click', () => onPlaceClick?.(place))
        grp.addOverlay(marker)
      })
      this.hotelOverlayGroup = grp
      map.add(grp)
    },
    renderNearbyHotelsOnAmap(centerPos, hotels, onHotelClick) {
      this.renderNearbyPlacesOnAmap(
        centerPos,
        hotels,
        { color: '#7C5CFC', icon: '🏨', label: '酒店' },
        onHotelClick
      )
    },
    destroyMap() {
      this.clearNearbyHotelsOnAmap()
      this.clearPendingPick()
      this.mapInstance?.destroy()
      this.mapInstance = null
      this.AMapRef = null
      this.dayOverlayGroups = {}
    },
    renderDaysOnAmap(days, onMarkerClick, activeDayIndex = null, tripOrigin = null) {
      const AMap = this.AMapRef
      const map = this.mapInstance
      if (!AMap || !map) return

      Object.values(this.dayOverlayGroups).forEach((grp) => {
        grp.clearOverlays()
        map.remove(grp)
      })
      this.dayOverlayGroups = {}

      const validOrigin = normalizeOrigin(tripOrigin)

      ;(days || []).forEach((day) => {
        if (this.onlyActiveDay && activeDayIndex != null && day.dayIndex !== activeDayIndex) return
        const color = /^#[0-9a-f]{6}$/i.test(day.dayColor || '') ? day.dayColor : DAY_COLORS[(day.dayIndex - 1) % DAY_COLORS.length]

        if (!this.dayOverlayGroups[day.dayIndex]) {
          this.dayOverlayGroups[day.dayIndex] = markRaw(new AMap.OverlayGroup())
          map.add(this.dayOverlayGroups[day.dayIndex])
        }
        const group = this.dayOverlayGroups[day.dayIndex]

        if (day.dayIndex === 1 && validOrigin) {
          const originPos = [validOrigin.lng, validOrigin.lat]
          const firstPos = day.nodes?.[0] ? nodePosition(day.nodes[0]) : null
          if (firstPos) {
            const rawPoly = day.originRoute?.polyline
            const via = typeof rawPoly === 'string'
              ? rawPoly.split(';').map((pair) => {
                const parts = pair.split(',').map((v) => v.trim())
                return parts.length === 2 && parts.every(Boolean) ? parts.map(Number) : []
              }).filter(([lng, lat]) => inWuhanBounds(lng, lat))
              : []
            const originPath = [originPos, ...via, firstPos]
            group.addOverlay(new AMap.Polyline({
              path: originPath,
              strokeColor: '#2EB886',
              strokeWeight: 4.5,
              strokeStyle: day.originRoute?.source === 'amap' ? 'solid' : 'dashed',
              showDir: true,
            }))
          }
          const shortOrigin = validOrigin.name.split('（')[0].slice(0, 8)
          const originLabel = document.createElement('div')
          originLabel.style.cssText = 'background:#2EB886;color:#FFFFFF;padding:3px 9px;border:2px solid #10223F;border-radius:9999px;font-size:12px;font-weight:700;white-space:nowrap;'
          originLabel.textContent = `📌 起点 ${shortOrigin}`
          group.addOverlay(new AMap.Marker({
            position: originPos,
            content: originLabel,
            anchor: 'center',
            offset: new AMap.Pixel(0, -14),
          }))
        }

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
          const nodeType = String(node.nodeType || 'SCENIC').toUpperCase()
          const isSpecialType = ['ORIGIN', 'TRANSIT', 'DESTINATION', 'CUSTOM', 'HOTEL'].includes(nodeType)
          const meta = getNodeTypeMeta(node)
          const badgeBg = isSpecialType ? meta.color : color
          const badgeFg = isSpecialType && ['ORIGIN', 'TRANSIT', 'DESTINATION', 'HOTEL'].includes(nodeType) ? '#FFFFFF' : '#10223F'
          const label = document.createElement('div')
          label.style.cssText = `background:${badgeBg};color:${badgeFg};padding:3px 9px;border:2px solid #10223F;border-radius:9999px;font-size:12px;font-weight:700;white-space:nowrap;`
          label.textContent = isSpecialType
            ? `${meta.icon} D${day.dayIndex}-${idx + 1} ${shortName}`
            : `D${day.dayIndex}-${idx + 1} ${shortName}`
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
    focusStation(station) {
      const pos = nodePosition(station)
      if (!pos) return
      this.focusedStation = { lng: pos[0], lat: pos[1], name: station.name }
      if (window.matchMedia('(max-width: 960px)').matches) {
        document.querySelector('.right-map')?.scrollIntoView({ block: 'start' })
      }
      const map = this.mapInstance
      const AMap = this.AMapRef
      if (!map || !AMap) return
      if (this.focusedStationMarker) map.remove(this.focusedStationMarker)
      const label = document.createElement('strong')
      label.textContent = String(station.name)
      label.style.cssText = 'padding:6px 10px;background:#fff;color:#173e35;border:1px solid #447166;border-radius:8px;white-space:nowrap'
      this.focusedStationMarker = markRaw(new AMap.Marker({ position: pos, content: label, anchor: 'bottom-center' }))
      map.add(this.focusedStationMarker)
      map.setZoomAndCenter(16, pos)
    },
  },
})
