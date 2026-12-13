import { defineStore } from 'pinia'
import { PRESET_TRIPS } from '../data/presets'
import { buildWuhanMapSvg } from '../map/vectorMap'
import { applyCatalogToPreset } from '../domain/poiFacts'
import { tripApi } from '../api/trips'
import { clone, makeInitialTrip } from './trip/helpers'
import { historyActions } from './trip/historyActions'
import { editingActions } from './trip/editingActions'
import { lodgingActions } from './trip/lodgingActions'
import { planningActions } from './trip/planningActions'
import { transportActions } from './trip/transportActions'

export const useTripStore = defineStore('trip', {
  state: () => ({
    loading: false,
    savedTrips: clone(PRESET_TRIPS),
    remoteTrips: [],
    currentTrip: makeInitialTrip(),
    activeDayIndex: 1,
    selectedKey: '',
    isDirty: false,
    poiCatalog: [],
  }),
  actions: {
    ...historyActions,
    ...editingActions,
    ...lodgingActions,
    ...planningActions,
    ...transportActions,
    async loadPoiCatalog() {
      if (this.poiCatalog.length) {
        this.enrichPresets()
        return
      }
      try {
        const data = await tripApi.catalog()
        this.poiCatalog = Array.isArray(data?.pois) ? data.pois : []
        this.enrichPresets()
      } catch {

      }
    },
    catalogEntry(node) {
      if (!node) return undefined
      return this.poiCatalog.find((p) => node.poiId && p.amap_poi_id === node.poiId)
        || this.poiCatalog.find((p) => p.name === node.name)
    },
    enrichPresets() {
      if (!this.poiCatalog.length) return
      const enrich = (trip) => {
        const next = applyCatalogToPreset(trip, (node) => this.catalogEntry(node))
        next.vectorMapSvg = buildWuhanMapSvg(next)
        return next
      }
      this.savedTrips = this.savedTrips.map((trip) => trip.id?.startsWith('preset-') ? enrich(trip) : trip)

      if (!this.isDirty && this.currentTrip.id?.startsWith('preset-')) Object.assign(this.currentTrip, enrich(this.currentTrip))
    },
    resetSession() {
      this.loading = false
      this.savedTrips = clone(PRESET_TRIPS)
      this.remoteTrips = []
      this.currentTrip = makeInitialTrip()
      this.activeDayIndex = 1
      this.selectedKey = ''
      this.isDirty = false
    },
    setActiveDay(dayIndex) {
      this.activeDayIndex = dayIndex
    },
    selectNode(dayIndex, sortOrder) {
      this.activeDayIndex = dayIndex
      this.selectedKey = `${dayIndex}-${sortOrder}`
    },
  },
})
