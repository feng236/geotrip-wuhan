import { defineStore } from 'pinia'
import http from '../api/http'

/**
 * 行程与空间节点单一数据源 Store（成员 C 负责）
 * 覆盖：AI 双模式生成、小红书文案成图、多目标算法算路、高德行动路线、保存读取与导出
 */
export const useTripStore = defineStore('trip', {
  state: () => ({
    loading: false,
    savedTrips: [],
    currentTrip: {
      tripId: null,
      title: '智迹·武汉 3 日文化过早游（示例）',
      planMode: 'spatial_algo',
      summaryText: '【Day 1 武昌古城线】粮道街赵师傅过早 → 黄鹤楼公园 → 湖北省博物馆；【Day 2 汉口江滩线】古德寺 → 汉口江滩公园。',
      vectorMapSvg: '',
      optimizationMetrics: {
        naiveDistanceKm: 68.4,
        optimizedDistanceKm: 29.8,
        distanceReductionPct: 56.4,
        naiveCrossRiverCount: 4,
        optimizedCrossRiverCount: 0,
      },
      budgetSummary: {
        totalBudget: 2000,
        estimatedTotalCost: 485,
        isOverBudget: false,
        breakdown: { scenic: 70, food: 28, hotel: 390, transport: 27 },
      },
      days: [
        {
          dayIndex: 1,
          dayColor: '#1890FF',
          zoneSummary: 'WUCHANG片区',
          nodes: [
            {
              sortOrder: 1,
              nodeType: 'FOOD',
              name: '天天红油赵师傅热干面（粮道街店）',
              address: '武汉市武昌区粮道街139号',
              location: { lng: 114.310654, lat: 30.54712 },
              startTime: '08:00',
              visitDurationMin: 45,
              ticketPrice: 0,
              estimatedCost: 25,
              guideText: '武汉过早顶流，招牌油饼包烧麦配红油热干面，建议 8 点前到店避开长队。',
              navUri: 'https://uri.amap.com/marker?position=114.310654,30.547120&name=%E8%B5%B5%E5%B8%88%E5%82%85',
              bookingLinks: [{ platform: '美团', url: 'https://www.meituan.com/s/%E6%AD%A6%E6%B1%89%20%E8%B5%B5%E5%B8%88%E5%82%85' }],
            },
            {
              sortOrder: 2,
              nodeType: 'SCENIC',
              name: '黄鹤楼公园',
              address: '武汉市武昌区蛇山西山坡特1号',
              location: { lng: 114.302556, lat: 30.544639 },
              startTime: '09:00',
              visitDurationMin: 120,
              ticketPrice: 70,
              estimatedCost: 70,
              guideText: '建议上午入园避开旅行团，西门进可乘电梯登楼，俯瞰长江大桥与武昌古城全景。',
              navUri: 'https://uri.amap.com/marker?position=114.302556,30.544639&name=%E9%BB%84%E9%B9%A4%E6%A5%BC',
              bookingLinks: [{ platform: '携程景点', url: 'https://you.ctrip.com/globalsearch/?keyword=%E9%BB%84%E9%B9%A4%E6%A5%BC' }],
            },
            {
              sortOrder: 3,
              nodeType: 'SCENIC',
              name: '湖北省博物馆',
              address: '武汉市武昌区东湖路160号',
              location: { lng: 114.36531, lat: 30.56122 },
              startTime: '14:00',
              visitDurationMin: 150,
              ticketPrice: 0,
              estimatedCost: 0,
              guideText: '必提前 3 天预约！重点看越王勾践剑与曾侯乙编钟，周一闭馆。',
              navUri: 'https://uri.amap.com/marker?position=114.365310,30.561220&name=%E6%B9%96%E5%8C%97%E7%9C%81%E5%8D%9A%E7%89%A9%E9%A6%86',
              bookingLinks: [],
            },
          ],
        },
        {
          dayIndex: 2,
          dayColor: '#52C41A',
          zoneSummary: 'HANKOU片区',
          nodes: [
            {
              sortOrder: 1,
              nodeType: 'SCENIC',
              name: '古德寺',
              address: '武汉市江岸区工农兵路74号',
              location: { lng: 114.294312, lat: 30.61845 },
              startTime: '09:00',
              visitDurationMin: 75,
              ticketPrice: 0,
              estimatedCost: 15,
              guideText: '哥特式与东南亚融合建筑，上午阳光斜照最出片。',
              navUri: 'https://uri.amap.com/marker?position=114.294312,30.618450&name=%E5%8F%A4%E5%BE%B7%E5%AF%BA',
              bookingLinks: [],
            },
            {
              sortOrder: 2,
              nodeType: 'SCENIC',
              name: '汉口江滩公园',
              address: '武汉市江岸区沿江大道',
              location: { lng: 114.30711, lat: 30.58821 },
              startTime: '14:30',
              visitDurationMin: 100,
              ticketPrice: 0,
              estimatedCost: 0,
              guideText: '适合傍晚沿江漫步，观赏两江四岸灯光秀。',
              navUri: 'https://uri.amap.com/marker?position=114.307110,30.588210&name=%E6%B1%89%E5%8F%A3%E6%B1%9F%E6%BB%A9',
              bookingLinks: [],
            },
          ],
        },
      ],
    },
    selectedKey: '',
  }),
  actions: {
    selectNode(dayIndex, sortOrder) {
      this.selectedKey = `${dayIndex}-${sortOrder}`
    },
    async generateByAi(payload) {
      this.loading = true
      try {
        const data = await http.post('/ai/generate-guide', payload)
        this.currentTrip = { ...this.currentTrip, ...data, tripId: null }
      } finally {
        this.loading = false
      }
    },
    async generateFromXiaohongshu(payload) {
      this.loading = true
      try {
        const data = await http.post('/ai/xiaohongshu-to-map', payload)
        this.currentTrip = { ...this.currentTrip, ...data, tripId: null }
      } finally {
        this.loading = false
      }
    },
    moveNode(dayIndex, index, delta) {
      const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
      if (!day) return
      const target = index + delta
      if (target < 0 || target >= day.nodes.length) return
      const arr = [...day.nodes]
      const [item] = arr.splice(index, 1)
      arr.splice(target, 0, item)
      arr.forEach((n, i) => { n.sortOrder = i + 1 })
      day.nodes = arr
    },
    removeNode(dayIndex, index) {
      const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
      if (!day) return
      day.nodes.splice(index, 1)
      day.nodes.forEach((n, i) => { n.sortOrder = i + 1 })
    },
    async recalcDayByAmap(dayIndex, transportMode = 'transit') {
      const day = this.currentTrip.days.find((d) => d.dayIndex === dayIndex)
      if (!day || !day.nodes.length) return
      this.loading = true
      try {
        const payload = {
          dayIndex,
          transportMode,
          nodes: day.nodes.map((n) => ({
            poiId: n.poiId || '',
            name: n.name,
            lng: n.location.lng,
            lat: n.location.lat,
            nodeType: n.nodeType || 'SCENIC',
            ticketPrice: n.ticketPrice || 0,
            visitDurationMin: n.visitDurationMin || 90,
            guideText: n.guideText || '',
            address: n.address || '',
          })),
        }
        const res = await http.post('/spatial/amap-route', payload)
        if (res?.nodes) {
          day.nodes = res.nodes.map((n, i) => ({ ...day.nodes[i], ...n }))
        }
      } finally {
        this.loading = false
      }
    },
    async saveCurrentTrip() {
      const flatNodes = []
      this.currentTrip.days.forEach((day) => {
        day.nodes.forEach((n, i) => {
          flatNodes.push({
            dayIndex: day.dayIndex,
            sortOrder: i + 1,
            nodeType: n.nodeType || 'SCENIC',
            poiId: n.poiId || '',
            name: n.name,
            zoneCode: n.zoneCode || '',
            address: n.address || '',
            lng: n.location.lng,
            lat: n.location.lat,
            startTime: n.startTime || '09:00',
            visitDurationMin: n.visitDurationMin || 90,
            ticketPrice: n.ticketPrice || 0,
            estimatedCost: n.estimatedCost || 0,
            guideText: n.guideText || '',
            navUri: n.navUri || '',
            bookingLinks: n.bookingLinks || [],
            nextRoute: n.nextRoute || {},
          })
        })
      })
      const saved = await http.post('/trips', {
        title: this.currentTrip.title,
        daysCount: this.currentTrip.days.length,
        planMode: this.currentTrip.planMode || 'spatial_algo',
        totalBudget: this.currentTrip.budgetSummary?.totalBudget || 2000,
        estimatedCost: this.currentTrip.budgetSummary?.estimatedTotalCost || 0,
        summaryText: this.currentTrip.summaryText || '',
        metrics: this.currentTrip.optimizationMetrics || {},
        savedMapSvg: this.currentTrip.vectorMapSvg || '',
        nodes: flatNodes,
      })
      this.currentTrip.tripId = saved.tripId
      return saved
    },
  },
})
