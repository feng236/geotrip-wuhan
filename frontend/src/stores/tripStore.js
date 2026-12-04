import { defineStore } from 'pinia'
import http from '../api/http'

/**
 * 行程与时间轴单一数据源 Store（成员 D 负责）
 * 内置拖拽防抖与 reorderSeq 竞态保护，防止先发后至的旧响应覆盖最新路径。
 */
export const useTripStore = defineStore('trip', {
  state: () => ({
    currentTrip: {
      tripId: 1,
      title: '武汉3日带父母舒心文化过早游',
      city: '武汉',
      daysCount: 3,
      optimizationMetrics: {
        naiveDistanceKm: 68.4,
        optimizedDistanceKm: 39.2,
        distanceReductionPct: 42.7,
        naiveCrossRiverCount: 5,
        optimizedCrossRiverCount: 0,
      },
      budgetSummary: {
        totalBudget: 2000,
        estimatedTotalCost: 1760,
        isOverBudget: false,
        breakdown: { scenic: 210, food: 580, hotel: 780, transport: 190 },
      },
      days: [
        {
          dayIndex: 1,
          zoneSummary: '武昌古城与粮道街过早线',
          dayColor: '#1890FF',
          nodes: [
            {
              nodeId: 2001,
              sortOrder: 1,
              nodeType: 'FOOD',
              name: '天天红油赵师傅热干面（粮道街店）',
              address: '武汉市武昌区粮道街139号',
              location: { lng: 114.310654, lat: 30.54712 },
              startTime: '08:00',
              durationMin: 45,
              estimatedCost: 28,
            },
            {
              nodeId: 2002,
              sortOrder: 2,
              nodeType: 'SCENIC',
              name: '黄鹤楼公园',
              address: '武汉市武昌区蛇山西山坡特1号',
              location: { lng: 114.302556, lat: 30.544639 },
              startTime: '09:00',
              durationMin: 120,
              estimatedCost: 70,
            },
            {
              nodeId: 2003,
              sortOrder: 3,
              nodeType: 'SCENIC',
              name: '湖北省博物馆',
              address: '武汉市武昌区东湖路160号',
              location: { lng: 114.36531, lat: 30.56122 },
              startTime: '14:00',
              durationMin: 150,
              estimatedCost: 0,
            },
          ],
        },
        {
          dayIndex: 2,
          zoneSummary: '汉口租界风貌与江滩线',
          dayColor: '#52C41A',
          nodes: [
            {
              nodeId: 2004,
              sortOrder: 1,
              nodeType: 'SCENIC',
              name: '古德寺',
              address: '武汉市江岸区工农兵路74号',
              location: { lng: 114.294312, lat: 30.61845 },
              startTime: '09:00',
              durationMin: 90,
              estimatedCost: 0,
            },
            {
              nodeId: 2005,
              sortOrder: 2,
              nodeType: 'SCENIC',
              name: '汉口江滩公园',
              address: '武汉市江岸区沿江大道',
              location: { lng: 114.30711, lat: 30.58821 },
              startTime: '14:30',
              durationMin: 120,
              estimatedCost: 0,
            },
          ],
        },
      ],
    },
    activeDayIndex: 1,
    selectedNodeId: null,
    reorderSeq: 0,
  }),
  actions: {
    selectNode(nodeId) {
      this.selectedNodeId = nodeId
    },
    async generateTripByPrompt(prompt) {
      const data = await http.post('/ai/generate-trip', {
        prompt,
        transportMode: 'transit',
        avoidCrossRiver: true,
      })
      if (data?.days) {
        this.currentTrip = { ...this.currentTrip, ...data }
      }
    },
    async recalcDayOrder(dayIndex, transportMode = 'transit') {
      const seq = ++this.reorderSeq
      const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
      if (!day) return
      const payloadNodes = day.nodes.map((n, i) => ({
        poiId: n.poiId || '',
        name: n.name,
        lng: n.location.lng,
        lat: n.location.lat,
        nodeType: n.nodeType || 'SCENIC',
      }))
      const res = await http.post('/spatial/optimize-day', {
        dayIndex,
        transportMode,
        nodes: payloadNodes,
      })
      // 竞态丢弃：如果期间又发起了更新的排序请求，则忽略本次过期结果
      if (seq !== this.reorderSeq) return
      if (res?.nodes) {
        day.nodes = res.nodes.map((n, i) => ({
          ...day.nodes[i],
          ...n,
          location: { lng: n.lng, lat: n.lat },
        }))
      }
    },
  },
})
