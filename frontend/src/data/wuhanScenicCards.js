/**
 * 武汉八大地标真实美景卡片 + 预置 3 日行程与离线矢量成图工具
 * 图片源自 Wikimedia Commons 开放共享摄影作品（带像素梯度兜底底图）
 */

export const WUHAN_SCENIC_CARDS = [
  {
    id: 'yellow-crane',
    title: '黄鹤楼公园 · 蛇山飞檐',
    eyebrow: 'WUCHANG · 千年名楼',
    subtitle: '登临天下江山第一楼，看龟蛇锁大江与落日熔金',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/20240621_Yellow_Crane_Tower.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #5B9BEA 0%, #FBC94B 65%, #FF8A3D 100%)',
  },
  {
    id: 'yangtze-bridge',
    title: '武汉长江大桥 · 铁虹飞架',
    eyebrow: 'YANGTZE · 万里长江第一桥',
    subtitle: '公铁两用钢铁脊梁，傍晚吹江风拍日落与亮灯绿皮火车',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/Wuhan_Yangtze_River_Bridge-1.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #10223F 0%, #5B9BEA 65%, #FEC19F 100%)',
  },
  {
    id: 'whu-sakura',
    title: '武汉大学 · 樱花大道',
    eyebrow: 'LUOJIA · 百年学府春色',
    subtitle: '老斋舍琉璃碧瓦掩映绯云樱海，珞珈山风最是动人',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/Cherry_Blossom_in_Wuhan_University.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #FEC19F 0%, #FF8A3D 55%, #5B9BEA 100%)',
  },
  {
    id: 'east-lake',
    title: '东湖生态绿道 · 听涛帆影',
    eyebrow: 'EAST LAKE · 城中绿心',
    subtitle: '百公里环湖绿道骑行，在落雁与磨山之间听浪看晚霞',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/Wuhan_East_Lake_03.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #2EB886 0%, #5B9BEA 65%, #E3EEFB 100%)',
  },
  {
    id: 'gude-temple',
    title: '汉口古德寺 · 九座穹顶',
    eyebrow: 'HANKOU · 东西合璧奇观',
    subtitle: '哥特尖塔与东南亚浮雕同框，上午斜照光影极具电影感',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/Gude_Temple.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #FBC94B 0%, #FEC19F 50%, #10223F 100%)',
  },
  {
    id: 'customs-house',
    title: '江汉关博物馆 · 百年钟声',
    eyebrow: 'HANKOU · 沿江历史风貌',
    subtitle: '漫步黎黄陂路老洋房与江汉路，准点聆听长江口岸钟楼',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/20230208_Hankow_Customs_House.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #5B9BEA 0%, #10223F 60%, #FF8A3D 100%)',
  },
  {
    id: 'hubei-museum',
    title: '湖北省博物馆 · 礼乐荆楚',
    eyebrow: 'WUCHANG · 镇馆双绝',
    subtitle: '越王勾践剑寒光如昔，曾侯乙编钟一响穿越两千四百年',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/Hubei_Provincial_Museum.JPG?width=960',
    fallbackGradient: 'linear-gradient(135deg, #10223F 0%, #FBC94B 60%, #FF8A3D 100%)',
  },
  {
    id: 'wuhan-skyline',
    title: '两江四岸 · 霓虹夜画廊',
    eyebrow: 'SKYLINE · 汉口江滩夜景',
    subtitle: '龟山电视塔与两岸楼宇流光共舞，轮渡破浪穿行江心',
    imageUrl: 'https://commons.wikimedia.org/wiki/Special:FilePath/WuhanSkyline.jpg?width=960',
    fallbackGradient: 'linear-gradient(135deg, #10223F 0%, #274C85 50%, #FF8A3D 100%)',
  },
]

export const DAY_PALETTE = ['#5B9BEA', '#FF8A3D', '#FBC94B', '#2EB886']

const TINGTAO_ENTRANCE = {
  poiId: 'WH_SEED_011',
  name: '东湖听涛景区（梨园大门旁）',
  address: '东湖听涛景区梨园大门旁（观光车站）',
  location: { lng: 114.376195, lat: 30.573833 },
  navUri: 'https://uri.amap.com/marker?position=114.376195,30.573833&name=' +
    encodeURIComponent('听涛风景区观光车梨园大门站'),
}

export const PRESET_TRIPS = [
  {
    id: 'preset-classic',
    tripId: null,
    title: '智迹·武汉 3 日过早文化亲子游',
    planMode: 'spatial_algo',
    summaryText:
      '【Day 1 武昌古城线】粮道街过早 → 黄鹤楼 → 湖北省博物馆；【Day 2 汉口风情线】古德寺 → 黎黄陂路 → 汉口江滩；【Day 3 东湖大学线】武汉大学 → 东湖绿道 → 磨山景区。',
    optimizationMetrics: {
      naiveDistanceKm: 74.6,
      optimizedDistanceKm: 31.2,
      distanceReductionPct: 58.2,
      naiveCrossRiverCount: 5,
      optimizedCrossRiverCount: 0,
    },
    budgetSummary: {
      totalBudget: 2000,
      estimatedTotalCost: 225,
      isOverBudget: false,
      breakdown: { scenic: 200, food: 25, hotel: 0, transport: 0 },
    },
    days: [
      {
        dayIndex: 1,
        dayColor: '#5B9BEA',
        zoneSummary: '武昌古城片区',
        dayTitle: '千年名楼与过早烟火',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'FOOD',
            name: '天天红油赵师傅热干面（粮道街店）',
            address: '武汉市武昌区粮道街139号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.310654, lat: 30.54712 },
            startTime: '08:00',
            visitDurationMin: 45,
            ticketPrice: 0,
            estimatedCost: 25,
            guideText: '武汉过早顶流，招牌油饼包烧麦配红油热干面，建议 8 点前到店避开长队。',
            navUri: 'https://uri.amap.com/marker?position=114.310654,30.547120&name=%E8%B5%B5%E5%B8%88%E5%82%85%E7%83%AD%E5%B9%B2%E9%9D%A2',
            bookingLinks: [{ platform: '美团', url: 'https://www.meituan.com/s/%E6%AD%A6%E6%B1%89%20%E8%B5%B5%E5%B8%88%E5%82%85' }],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            name: '黄鹤楼公园',
            address: '武汉市武昌区蛇山西山坡特1号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.302556, lat: 30.544639 },
            startTime: '09:15',
            visitDurationMin: 120,
            ticketPrice: 70,
            estimatedCost: 70,
            guideText: '西门进园最省力，主楼配无障碍电梯适合带长辈登高，俯瞰长江大桥全景。',
            navUri: 'https://uri.amap.com/marker?position=114.302556,30.544639&name=%E9%BB%84%E9%B9%A4%E6%A5%BC%E5%85%AC%E5%9B%AD',
            bookingLinks: [{ platform: '携程', url: 'https://you.ctrip.com/globalsearch/?keyword=%E9%BB%84%E9%B9%A4%E6%A5%BC' }],
            nextRoute: null,
          },
          {
            sortOrder: 3,
            nodeType: 'SCENIC',
            name: '湖北省博物馆',
            address: '武汉市武昌区东湖路160号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.36531, lat: 30.56122 },
            startTime: '14:00',
            visitDurationMin: 150,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '务必提前在官方小程序预约！重点看越王勾践剑与曾侯乙编钟，周一闭馆。',
            navUri: 'https://uri.amap.com/marker?position=114.365310,30.561220&name=%E6%B9%96%E5%8C%97%E7%9C%81%E5%8D%9A%E7%89%A9%E9%A6%86',
            bookingLinks: [],
            nextRoute: null,
          },
        ],
      },
      {
        dayIndex: 2,
        dayColor: '#FF8A3D',
        zoneSummary: '汉口江滩片区',
        dayTitle: '百年租界与两江夜灯',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'SCENIC',
            name: '古德寺',
            address: '武汉市江岸区工农兵路74号',
            zoneCode: 'HANKOU',
            location: { lng: 114.294312, lat: 30.61845 },
            startTime: '09:30',
            visitDurationMin: 75,
            ticketPrice: 0,
            estimatedCost: 15,
            guideText: '融合哥特与东南亚雕塑的圆通宝殿极具辨识度，上午顺光出片。',
            navUri: 'https://uri.amap.com/marker?position=114.294312,30.618450&name=%E5%8F%A4%E5%BE%B7%E5%AF%BA',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            name: '黎黄陂路历史风貌街',
            address: '武汉市江岸区黎黄陂路',
            zoneCode: 'HANKOU',
            location: { lng: 114.2995, lat: 30.592 },
            startTime: '13:30',
            visitDurationMin: 90,
            ticketPrice: 0,
            estimatedCost: 35,
            guideText: '在巴公房子红砖前打卡拍照，沿街老洋房咖啡馆适合午后小憩。',
            navUri: 'https://uri.amap.com/marker?position=114.299500,30.592000&name=%E9%BB%8E%E9%BB%84%E9%99%82%E8%B7%AF',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 3,
            nodeType: 'SCENIC',
            name: '汉口江滩公园',
            address: '武汉市江岸区沿江大道',
            zoneCode: 'HANKOU',
            location: { lng: 114.30711, lat: 30.58821 },
            startTime: '17:30',
            visitDurationMin: 100,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '平缓江堤步道老少咸宜，晚上 19:00 两江四岸灯光秀准时开启。',
            navUri: 'https://uri.amap.com/marker?position=114.307110,30.588210&name=%E6%B1%89%E5%8F%A3%E6%B1%9F%E6%BB%A9',
            bookingLinks: [],
            nextRoute: null,
          },
        ],
      },
      {
        dayIndex: 3,
        dayColor: '#FBC94B',
        zoneSummary: '武昌东湖片区',
        dayTitle: '珞珈校园与东湖骑行',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'SCENIC',
            name: '武汉大学（老斋舍）',
            address: '武汉市武昌区八一路299号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.3645, lat: 30.5363 },
            startTime: '09:00',
            visitDurationMin: 110,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '沿 108 级台阶登上樱顶，古朴民国建筑群俯瞰东湖一角。',
            navUri: 'https://uri.amap.com/marker?position=114.364500,30.536300&name=%E6%AD%A6%E6%B1%89%E5%A4%A7%E5%AD%A6',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            ...TINGTAO_ENTRANCE,
            zoneCode: 'EAST_LAKE',
            startTime: '13:30',
            visitDurationMin: 120,
            ticketPrice: 0,
            estimatedCost: 20,
            guideText: '梨园广场租赁观光单车，沿最美湖中绿道吹风漫游。',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 3,
            nodeType: 'SCENIC',
            name: '东湖磨山景区',
            address: '武汉市洪山区鲁磨路665号',
            zoneCode: 'EAST_LAKE',
            location: { lng: 114.4121, lat: 30.5468 },
            startTime: '16:30',
            visitDurationMin: 120,
            ticketPrice: 60,
            estimatedCost: 60,
            guideText: '乘磨山索道或小滑车上楚天台，可远眺东湖全景与夕阳余晖。',
            navUri: 'https://uri.amap.com/marker?position=114.412100,30.546800&name=%E4%B8%9C%E6%B9%96%E7%A3%A8%E5%B1%B1',
            bookingLinks: [{ platform: '美团', url: 'https://www.meituan.com/s/%E4%B8%9C%E6%B9%96%E7%A3%A8%E5%B1%B1' }],
            nextRoute: null,
          },
        ],
      },
    ],
  },
  {
    id: 'preset-sakura',
    tripId: null,
    title: '春季武大东湖赏樱 2 日漫步线',
    planMode: 'spatial_algo',
    summaryText:
      '【Day 1 赏樱专线】武汉大学樱顶 → 东湖绿道骑行 → 磨山夜樱；【Day 2 咖啡江岸线】黎黄陂路老洋房 → 江汉关钟楼。',
    optimizationMetrics: {
      naiveDistanceKm: 49.5,
      optimizedDistanceKm: 16.9,
      distanceReductionPct: 65.8,
      naiveCrossRiverCount: 4,
      optimizedCrossRiverCount: 0,
    },
    budgetSummary: {
      totalBudget: 1500,
      estimatedTotalCost: 170,
      isOverBudget: false,
      breakdown: { scenic: 170, food: 0, hotel: 0, transport: 0 },
    },
    days: [
      {
        dayIndex: 1,
        dayColor: '#5B9BEA',
        zoneSummary: '珞珈-东湖片区',
        dayTitle: '粉雪樱海与夜樱五重塔',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'SCENIC',
            name: '武汉大学（樱花大道）',
            address: '武汉市武昌区八一路299号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.3645, lat: 30.5363 },
            startTime: '08:30',
            visitDurationMin: 120,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '建议赶早进校拍无人樱顶台阶，阳光从琉璃瓦一侧洒下。',
            navUri: 'https://uri.amap.com/marker?position=114.364500,30.536300&name=%E6%AD%A6%E6%B1%89%E5%A4%A7%E5%AD%A6',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            ...TINGTAO_ENTRANCE,
            zoneCode: 'EAST_LAKE',
            startTime: '13:30',
            visitDurationMin: 120,
            ticketPrice: 0,
            estimatedCost: 20,
            guideText: '沿湖骑行直达磨山北门，避开鲁磨路春季堵车高峰。',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 3,
            nodeType: 'SCENIC',
            name: '东湖磨山樱花园',
            address: '武汉市洪山区鲁磨路665号',
            zoneCode: 'EAST_LAKE',
            location: { lng: 114.4121, lat: 30.5468 },
            startTime: '16:30',
            visitDurationMin: 130,
            ticketPrice: 60,
            estimatedCost: 60,
            guideText: '世界三大赏樱胜地之一，推荐留到亮灯后拍五重塔夜樱。',
            navUri: 'https://uri.amap.com/marker?position=114.412100,30.546800&name=%E7%A3%A8%E5%B1%B1%E6%A8%B1%E8%8A%B1%E5%9B%AD',
            bookingLinks: [{ platform: '美团', url: 'https://www.meituan.com/s/%E7%A3%A8%E5%B1%B1%E6%A8%B1%E8%8A%B1%E5%9B%AD' }],
            nextRoute: null,
          },
        ],
      },
      {
        dayIndex: 2,
        dayColor: '#FF8A3D',
        zoneSummary: '汉口老租界',
        dayTitle: '黎黄陂路咖啡与江汉关',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'SCENIC',
            name: '黎黄陂路历史风貌街',
            address: '武汉市江岸区黎黄陂路',
            zoneCode: 'HANKOU',
            location: { lng: 114.2995, lat: 30.592 },
            startTime: '10:00',
            visitDurationMin: 90,
            ticketPrice: 0,
            estimatedCost: 45,
            guideText: '打卡巴公房子三角形街角，沿街老洋房独立书店与咖啡店林立。',
            navUri: 'https://uri.amap.com/marker?position=114.299500,30.592000&name=%E9%BB%8E%E9%BB%84%E9%99%82%E8%B7%AF',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            name: '江汉关博物馆',
            address: '武汉市江汉区沿江大道129号',
            zoneCode: 'HANKOU',
            location: { lng: 114.2925, lat: 30.5798 },
            startTime: '14:00',
            visitDurationMin: 110,
            ticketPrice: 0,
            estimatedCost: 45,
            guideText: '顺着江汉路步行街直抵江边钟楼，傍晚可乘 1.5 元两江轮渡过江。',
            navUri: 'https://uri.amap.com/marker?position=114.292500,30.579800&name=%E6%B1%9F%E6%B1%89%E5%85%B3',
            bookingLinks: [],
            nextRoute: null,
          },
        ],
      },
    ],
  },
  {
    id: 'preset-soldier',
    tripId: null,
    title: '武汉三镇精华特种兵 2 日线',
    planMode: 'spatial_algo',
    summaryText:
      '【Day 1 汉阳汉口穿江线】晴川阁 → 江汉关 → 汉口江滩；【Day 2 武昌文脉线】粮道街 → 昙华林 → 湖北省博物馆。',
    optimizationMetrics: {
      naiveDistanceKm: 54.2,
      optimizedDistanceKm: 23.6,
      distanceReductionPct: 56.5,
      naiveCrossRiverCount: 5,
      optimizedCrossRiverCount: 1,
    },
    budgetSummary: {
      totalBudget: 1200,
      estimatedTotalCost: 105,
      isOverBudget: false,
      breakdown: { scenic: 80, food: 25, hotel: 0, transport: 0 },
    },
    days: [
      {
        dayIndex: 1,
        dayColor: '#5B9BEA',
        zoneSummary: '汉阳-汉口连线',
        dayTitle: '晴川阁对望黄鹤楼',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'SCENIC',
            name: '晴川阁',
            address: '武汉市汉阳区洗马长街86号',
            zoneCode: 'HANYANG',
            location: { lng: 114.2812, lat: 30.5562 },
            startTime: '09:00',
            visitDurationMin: 80,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '免费刷身份证入园，铁门关下可拍黄鹤楼、长江大桥与江水同框。',
            navUri: 'https://uri.amap.com/marker?position=114.281200,30.556200&name=%E6%99%B4%E5%B7%9D%E9%98%81',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            name: '江汉关博物馆',
            address: '武汉市江汉区沿江大道129号',
            zoneCode: 'HANKOU',
            location: { lng: 114.2925, lat: 30.5798 },
            startTime: '11:30',
            visitDurationMin: 100,
            ticketPrice: 0,
            estimatedCost: 45,
            guideText: '逛水塔美食街与百年老街，顺路打卡江汉关钟楼。',
            navUri: 'https://uri.amap.com/marker?position=114.292500,30.579800&name=%E6%B1%9F%E6%B1%89%E5%85%B3',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 3,
            nodeType: 'SCENIC',
            name: '汉口江滩公园',
            address: '武汉市江岸区沿江大道',
            zoneCode: 'HANKOU',
            location: { lng: 114.30711, lat: 30.58821 },
            startTime: '17:30',
            visitDurationMin: 90,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '吹江风看晚霞倒映江面。',
            navUri: 'https://uri.amap.com/marker?position=114.307110,30.588210&name=%E6%B1%89%E5%8F%A3%E6%B1%9F%E6%BB%A9',
            bookingLinks: [],
            nextRoute: null,
          },
        ],
      },
      {
        dayIndex: 2,
        dayColor: '#FF8A3D',
        zoneSummary: '武昌古城线',
        dayTitle: '昙华林城墙与楚韵宝藏',
        nodes: [
          {
            sortOrder: 1,
            nodeType: 'FOOD',
            name: '天天红油赵师傅热干面（粮道街店）',
            address: '武汉市武昌区粮道街139号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.310654, lat: 30.54712 },
            startTime: '08:00',
            visitDurationMin: 45,
            ticketPrice: 0,
            estimatedCost: 25,
            guideText: '过早后北行 5 分钟即进入昙华林历史老街。',
            navUri: 'https://uri.amap.com/marker?position=114.310654,30.547120&name=%E8%B5%B5%E5%B8%88%E5%82%85',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 2,
            nodeType: 'SCENIC',
            name: '昙华林历史文化街区',
            address: '武汉市武昌区粮道街昙华林',
            zoneCode: 'WUCHANG',
            location: { lng: 114.3128, lat: 30.5522 },
            startTime: '09:30',
            visitDurationMin: 90,
            ticketPrice: 0,
            estimatedCost: 35,
            guideText: '登上山顶城墙观景台可远眺黄鹤楼飞檐。',
            navUri: 'https://uri.amap.com/marker?position=114.312800,30.552200&name=%E6%98%99%E5%8D%8E%E6%9E%97',
            bookingLinks: [],
            nextRoute: null,
          },
          {
            sortOrder: 3,
            nodeType: 'SCENIC',
            name: '湖北省博物馆',
            address: '武汉市武昌区东湖路160号',
            zoneCode: 'WUCHANG',
            location: { lng: 114.36531, lat: 30.56122 },
            startTime: '14:00',
            visitDurationMin: 150,
            ticketPrice: 0,
            estimatedCost: 0,
            guideText: '留足一下午慢赏曾侯乙编钟与竹简文物。',
            navUri: 'https://uri.amap.com/marker?position=114.365310,30.561220&name=%E6%B9%96%E5%8C%97%E7%9C%81%E5%8D%9A%E7%89%A9%E9%A6%86',
            bookingLinks: [],
            nextRoute: null,
          },
        ],
      },
    ],
  },
]

const ZONES = [
  { name: '汉口江滩片区', fill: '#EDF6FF', pts: [[114.242, 30.569], [114.294, 30.567], [114.344, 30.602], [114.344, 30.636], [114.242, 30.636]] },
  { name: '汉阳古城片区', fill: '#FFFBE6', pts: [[114.243, 30.514], [114.281, 30.514], [114.281, 30.56], [114.243, 30.56]] },
  { name: '武昌古城片区', fill: '#FFF5EB', pts: [[114.29, 30.506], [114.374, 30.506], [114.374, 30.584], [114.324, 30.584], [114.29, 30.554]] },
  { name: '东湖生态片区', fill: '#ECFAF3', pts: [[114.378, 30.526], [114.432, 30.526], [114.432, 30.602], [114.378, 30.602]] },
]
const YANGTZE = [[114.168, 30.449], [114.236, 30.498], [114.282, 30.543], [114.293, 30.563], [114.316, 30.586], [114.365, 30.632], [114.407, 30.680]]
const HAN = [[114.184, 30.585], [114.236, 30.571], [114.267, 30.566], [114.293, 30.563]]
// Artwork for an itinerary overview. This is generalized, not a survey shoreline.
const EAST_LAKE = [[114.372, 30.554], [114.382, 30.553], [114.387, 30.559],
  [114.399, 30.555], [114.405, 30.548], [114.414, 30.545], [114.418, 30.550],
  [114.411, 30.555], [114.415, 30.563], [114.425, 30.557], [114.435, 30.560],
  [114.433, 30.568], [114.427, 30.572], [114.438, 30.580], [114.430, 30.585],
  [114.418, 30.580], [114.413, 30.574], [114.405, 30.573], [114.398, 30.579],
  [114.390, 30.579], [114.390, 30.570], [114.380, 30.570], [114.375, 30.565]]

function softWaterPath(points, close = false) {
  if (points.length < 2) return ''
  const mid = (a, b) => `${(a[0] + b[0]) / 2} ${(a[1] + b[1]) / 2}`
  const start = close ? mid(points.at(-1), points[0]) : points[0].join(' ')
  const curve = (close ? points : points.slice(1, -1)).map((point, i) => {
    const next = points[(i + (close ? 1 : 2)) % points.length]
    return ` Q ${point.join(' ')} ${mid(point, next)}`
  }).join('')
  return `M ${start}${curve}${close ? ' Z' : ` L ${points.at(-1).join(' ')}`}`
}

function proj(lng, lat, bounds, w, h, pad = 54) {
  const midLng = (bounds.minLng + bounds.maxLng) / 2
  const midLat = (bounds.minLat + bounds.maxLat) / 2
  const cosLat = Math.cos(midLat * Math.PI / 180)
  const scale = Math.min((w - pad * 2) / Math.max((bounds.maxLng - bounds.minLng) * cosLat, 0.009),
    (h - pad * 2) / Math.max(bounds.maxLat - bounds.minLat, 0.009))
  const x = w / 2 + (lng - midLng) * cosLat * scale
  const y = h / 2 - (lat - midLat) * scale
  return [Math.round(x * 10) / 10, Math.round(y * 10) / 10]
}

export const WUHAN_BOUNDS = {
  minLng: 113.7,
  maxLng: 115.1,
  minLat: 29.9,
  maxLat: 31.4,
}

export function nodePosition(node) {
  const lng = node?.location?.lng
  const lat = node?.location?.lat
  return inWuhanBounds(lng, lat) ? [lng, lat] : null
}

export function isValidWuhanPosition(node) {
  return nodePosition(node) !== null
}

export function inWuhanBounds(lng, lat) {
  return (
    Number.isFinite(lng) && Number.isFinite(lat) &&
    lng >= WUHAN_BOUNDS.minLng &&
    lng <= WUHAN_BOUNDS.maxLng &&
    lat >= WUHAN_BOUNDS.minLat &&
    lat <= WUHAN_BOUNDS.maxLat
  )
}

export function routeLeg(from, to) {
  const start = nodePosition(from)
  const end = nodePosition(to)
  if (!start || !end) return []
  const raw = from.nextRoute?.polyline
  const via = typeof raw === 'string' ? raw.split(';').map((pair) => {
    const parts = pair.split(',').map((value) => value.trim())
    return parts.length === 2 && parts.every(Boolean) ? parts.map(Number) : []
  }).filter(([lng, lat]) => inWuhanBounds(lng, lat)) : []
  return [start, ...via, end]
}

function fittedBounds(points) {
  if (!points.length) return { minLng: 114.234, maxLng: 114.444, minLat: 30.494, maxLat: 30.642 }
  const lngs = points.map(([lng]) => lng)
  const lats = points.map(([, lat]) => lat)
  return { minLng: Math.min(...lngs), maxLng: Math.max(...lngs), minLat: Math.min(...lats), maxLat: Math.max(...lats) }
}

function arrowAtMidpoint(points) {
  const lengths = points.slice(1).map(([x, y], i) => Math.hypot(x - points[i][0], y - points[i][1]))
  let remaining = lengths.reduce((sum, n) => sum + n, 0) / 2
  if (remaining < 12) return null
  for (const [i, length] of lengths.entries()) {
    if (length > 0 && remaining <= length) {
      const [x, y] = points[i]
      const [nx, ny] = points[i + 1]
      const ratio = remaining / length
      return [x + ratio * (nx - x), y + ratio * (ny - y), Math.atan2(ny - y, nx - x) * 180 / Math.PI]
    }
    remaining -= length
  }
  return null
}

function esc(s) {
  return String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
}

const VECTOR_MAP_WIDTH = 900
const VECTOR_MAP_HEIGHT = 560
const VECTOR_MAP_PAD = 84

function extractOrigin(trip) {
  const raw = trip?.parsedIntent?.origin || trip?.optimizationMetrics?._planningContext?.origin
  if (!raw || typeof raw !== 'object') return null
  const lng = Number(raw.lng ?? raw.location?.lng)
  const lat = Number(raw.lat ?? raw.location?.lat)
  if (!inWuhanBounds(lng, lat)) return null
  return {
    name: String(raw.name || '出发点').trim() || '出发点',
    lng,
    lat,
    departureTime: String(raw.departureTime || '08:00'),
  }
}

function originLegPoints(origin, day1) {
  if (!origin || !day1?.nodes?.length) return []
  const firstPos = nodePosition(day1.nodes[0])
  if (!firstPos) return []
  const raw = day1.originRoute?.polyline
  const via = typeof raw === 'string'
    ? raw.split(';').map((pair) => {
      const parts = pair.split(',').map((value) => value.trim())
      return parts.length === 2 && parts.every(Boolean) ? parts.map(Number) : []
    }).filter(([lng, lat]) => inWuhanBounds(lng, lat))
    : []
  return [[origin.lng, origin.lat], ...via, firstPos]
}

function computeTripVectorBounds(trip, focusDayIndex = null) {
  const days = (trip?.days || []).filter((day) => focusDayIndex == null || day.dayIndex === focusDayIndex)
  const day1 = days.find((d) => d.dayIndex === 1)
  const origin = day1 ? extractOrigin(trip) : null
  const points = days.flatMap((day) => (day.nodes || []).flatMap((node, index) => [
    ...(nodePosition(node) ? [nodePosition(node)] : []),
    ...routeLeg(node, day.nodes[index + 1]),
  ]))
  if (origin) {
    points.push([origin.lng, origin.lat], ...originLegPoints(origin, day1))
  }
  const bounds = fittedBounds(points)
  return { days, bounds, day1, origin }
}

export function unprojectVectorPoint(svgX, svgY, trip, { focusDayIndex = null } = {}) {
  const x = Number(svgX)
  const y = Number(svgY)
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null
  const { bounds } = computeTripVectorBounds(trip, focusDayIndex)
  const midLng = (bounds.minLng + bounds.maxLng) / 2
  const midLat = (bounds.minLat + bounds.maxLat) / 2
  const cosLat = Math.cos(midLat * Math.PI / 180)
  const scale = Math.min(
    (VECTOR_MAP_WIDTH - VECTOR_MAP_PAD * 2) / Math.max((bounds.maxLng - bounds.minLng) * cosLat, 0.009),
    (VECTOR_MAP_HEIGHT - VECTOR_MAP_PAD * 2) / Math.max(bounds.maxLat - bounds.minLat, 0.009)
  )
  const lng = Math.round((midLng + (x - VECTOR_MAP_WIDTH / 2) / (cosLat * scale)) * 1000000) / 1000000
  const lat = Math.round((midLat - (y - VECTOR_MAP_HEIGHT / 2) / scale) * 1000000) / 1000000
  if (!inWuhanBounds(lng, lat)) return null
  return { lng, lat }
}

const SVG_TYPE_STYLE = {
  ORIGIN: { fill: '#2EB886', prefix: '起·' },
  TRANSIT: { fill: '#0EA5E9', prefix: '站·' },
  DESTINATION: { fill: '#0EA5E9', prefix: '终·' },
  CUSTOM: { fill: '#F59E0B', prefix: '点·' },
  HOTEL: { fill: '#7C5CFC', prefix: '住·' },
}

/**
 * 武汉行程离线示意图。路线来自行程，水系与片区是简化图形，不提供路网导航。
 */
export function buildWuhanMapSvg(trip, { focusDayIndex = null, selectedKey = '', pendingPick = null, showMapKey = true } = {}) {
  const w = VECTOR_MAP_WIDTH
  const h = VECTOR_MAP_HEIGHT
  const mapPad = VECTOR_MAP_PAD
  const { days, bounds, day1, origin } = computeTripVectorBounds(trip, focusDayIndex)
  const point = ([lng, lat]) => proj(lng, lat, bounds, w, h, mapPad)
  const hasStops = days.some((day) => day.nodes?.some(nodePosition)) || Boolean(origin)
  const parts = [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="100%" height="100%" style="display:block;background:#f5f5eb;font-family:system-ui,'Microsoft YaHei',sans-serif">`,
    '<title>武汉行程示意图</title><desc>片区与水系为简化图形，不能用于街道导航。实线为高德路线，虚线为估算连接。</desc>',
    '<defs><pattern id="atlas-grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#d6dfd5" stroke-width="0.75"/></pattern></defs>',
  ]
  parts.push(`<rect width="${w}" height="${h}" fill="#f5f5eb"/><rect width="${w}" height="${h}" fill="url(#atlas-grid)" opacity=".52"/>`)
  ZONES.forEach((zone) => {
    const coords = zone.pts.map(point).map((pt) => pt.join(',')).join(' ')
    const [x, y] = point(zone.pts[0].map((_, i) => zone.pts.reduce((s, p) => s + p[i], 0) / zone.pts.length))
    parts.push(`<polygon class="atlas-zone" points="${coords}" fill="${zone.fill}" fill-opacity=".75" stroke="#8aa79c" stroke-width="1" stroke-dasharray="2 6" stroke-opacity=".45"/>`)
    parts.push(`<text x="${x}" y="${y}" font-size="15" font-weight="600" fill="#526c64" text-anchor="middle">${zone.name}</text>`)
  })
  ;[[YANGTZE, 28], [HAN, 13]].forEach(([river, width]) => {
    const outline = softWaterPath(river.map(point))
    parts.push(`<path class="atlas-river" d="${outline}" fill="none" stroke="#97bab8" stroke-width="${width + 2}" stroke-linecap="round"/>`)
    parts.push(`<path d="${outline}" fill="none" stroke="#c4dfdf" stroke-width="${width}" stroke-linecap="round"/>`)
  })
  parts.push(`<path class="atlas-lake" d="${softWaterPath(EAST_LAKE.map(point), true)}" fill="#b8d9d7" stroke="#7aa7a8" stroke-width="1.4"/>`)
  ;[['长江', 114.308, 30.577], ['汉江', 114.259, 30.571], ['东湖', 114.401, 30.564]].forEach(([name, lng, lat]) => {
    const [x, y] = point([lng, lat])
    parts.push(`<text x="${x}" y="${y}" font-size="17" font-weight="600" letter-spacing="4" fill="#345f67" text-anchor="middle">${name}</text>`)
  })

  const [br1x, br1y] = proj(114.281, 30.551, bounds, w, h, mapPad)
  const [br2x, br2y] = proj(114.294, 30.546, bounds, w, h, mapPad)
  parts.push(`<line x1="${br1x}" y1="${br1y}" x2="${br2x}" y2="${br2y}" stroke="#10223F" stroke-width="3" opacity=".45"/>`)
  if (showMapKey) parts.push('<g aria-hidden="true"><rect x="18" y="18" width="260" height="56" rx="12" fill="#fffdf7" stroke="#c9dbd0"/><text x="32" y="41" font-size="19" font-weight="750" fill="#173e35">武汉行程示意图</text><text x="32" y="62" font-size="14" fill="#34584e">仅供查看行程，不用于导航</text></g>')
  parts.push('<g aria-hidden="true"><path d="M858 55 870 29 882 55 870 49Z" fill="#426a65"/><text x="870" y="23" text-anchor="middle" font-size="15" fill="#34584e">北</text></g>')

  const markers = []
  const usedLabels = [{ x: 120, y: 53, w: 208 }, { x: 138, y: 529, w: 241 }]
  days.forEach((day) => {
    const color = /^#[0-9a-f]{6}$/i.test(day.dayColor || '') ? day.dayColor : DAY_PALETTE[(day.dayIndex - 1) % DAY_PALETTE.length]
    const nodes = day.nodes || []
    nodes.slice(0, -1).forEach((node, i) => {
      const pts = routeLeg(node, nodes[i + 1]).map(([x, y]) => proj(x, y, bounds, w, h, mapPad))
      if (pts.length < 2) return
      const points = pts.map((pt) => pt.join(',')).join(' ')
      const real = node.nextRoute?.source === 'amap'
      parts.push(`<polyline class="route-leg" points="${points}" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>`)
      parts.push(`<polyline points="${points}" fill="none" stroke="${color}" stroke-width="5" ${real ? '' : 'stroke-dasharray="8 5"'} stroke-linecap="round" stroke-linejoin="round"/>`)
      const arrow = arrowAtMidpoint(pts)
      if (arrow) {
        const [x, y, angle] = arrow
        parts.push(`<path d="M -6 -5 L 7 0 L -6 5 Z" fill="${color}" stroke="#fff" stroke-width="1.4" transform="translate(${x} ${y}) rotate(${angle})"/>`)
      }
    })
    ;(day.nodes || []).forEach((node, nIdx) => {
      const position = nodePosition(node)
      if (!position) return
      const [cx, cy] = proj(...position, bounds, w, h, mapPad)
      const key = `${day.dayIndex}-${nIdx + 1}`
      const active = selectedKey === key
      const typeStyle = SVG_TYPE_STYLE[String(node.nodeType || '').toUpperCase()]
      const markerFill = typeStyle?.fill || color
      const shortName = String(node.name || '未命名地点').split('（')[0].slice(0, 9)
      const tagText = `D${day.dayIndex}-${nIdx + 1} ${typeStyle ? `${typeStyle.prefix}${shortName}` : shortName}`
      const tagW = Math.max(88, [...tagText].reduce((a, c) => a + (c.charCodeAt(0) > 127 ? 12.5 : 7.5), 0) + 14)
      const limitX = (x) => Math.min(w - tagW / 2 - 8, Math.max(tagW / 2 + 8, x))
      const limitY = (y) => Math.min(h - 14, Math.max(14, y))
      const direction = nIdx % 2 ? -1 : 1
      const shifts = [29, -29, 54, -54, 79, -79, 104, -104, 129, -129]
      const choices = shifts.flatMap((dy) => [0, tagW * .55, -tagW * .55, tagW, -tagW]
        .map((dx) => [limitX(cx + dx), limitY(cy + dy * direction)]))
      const [tagX, labelY] = choices.find(([x, y]) =>
        usedLabels.every((l) => Math.abs(y - l.y) >= 24 || Math.abs(x - l.x) >= (tagW + l.w) / 2 + 5)
      ) || choices[0]
      usedLabels.push({ x: tagX, y: labelY, w: tagW })
      const accessibleName = esc(`第 ${day.dayIndex} 天，第 ${nIdx + 1} 站，${node.name || '未命名地点'}`)
      markers.push(`<g class="svg-node" data-day="${day.dayIndex}" data-order="${nIdx + 1}" tabindex="0" role="button" aria-label="${accessibleName}" style="cursor:pointer">`)
      markers.push(`<line x1="${cx}" y1="${cy}" x2="${tagX}" y2="${labelY}" stroke="#64748B" stroke-width="1"/>`)
      if (active) {
        markers.push(`<rect x="${cx - 16}" y="${cy - 16}" width="32" height="32" rx="8" fill="none" stroke="#FF8A3D" stroke-width="3"/>`)
      }
      markers.push(`<circle cx="${cx}" cy="${cy}" r="11" fill="${markerFill}" stroke="#10223F" stroke-width="2"/>`)
      markers.push(`<text x="${cx}" y="${cy + 4}" font-size="12" font-weight="bold" fill="#FFFFFF" text-anchor="middle">${nIdx + 1}</text>`)
      markers.push(`<rect x="${tagX - tagW / 2}" y="${labelY - 11}" width="${tagW}" height="21" rx="5" fill="${active ? '#FBC94B' : '#FFFFFF'}" stroke="#10223F" stroke-width="1.5"/>`)
      markers.push(`<text x="${tagX}" y="${labelY + 4}" font-size="12" font-weight="bold" fill="#10223F" text-anchor="middle">${esc(tagText)}</text></g>`)
    })
  })

  if (pendingPick && inWuhanBounds(pendingPick.lng, pendingPick.lat)) {
    const [px, py] = proj(pendingPick.lng, pendingPick.lat, bounds, w, h, mapPad)
    const pickLabel = String(pendingPick.name || '待确认选点').split('（')[0].slice(0, 10)
    const labelW = Math.max(84, [...pickLabel].reduce((a, c) => a + (c.charCodeAt(0) > 127 ? 12.5 : 7.5), 0) + 16)
    const boxX = Math.min(w - labelW - 8, Math.max(8, px - labelW / 2))
    const boxY = py > 46 ? py - 38 : py + 18
    markers.push('<g class="svg-pending-pick" aria-label="待加入选点">')
    markers.push(`<line x1="${px - 14}" y1="${py}" x2="${px + 14}" y2="${py}" stroke="#FF8A3D" stroke-width="2"/>`)
    markers.push(`<line x1="${px}" y1="${py - 14}" x2="${px}" y2="${py + 14}" stroke="#FF8A3D" stroke-width="2"/>`)
    markers.push(`<path d="M ${px} ${py - 12} L ${px + 10} ${py} L ${px} ${py + 12} L ${px - 10} ${py} Z" fill="#FF8A3D" stroke="#10223F" stroke-width="2"/>`)
    markers.push(`<rect x="${boxX}" y="${boxY}" width="${labelW}" height="22" rx="6" fill="#10223F" stroke="#FBC94B" stroke-width="1.5"/>`)
    markers.push(`<text x="${boxX + labelW / 2}" y="${boxY + 15}" font-size="11.5" font-weight="bold" fill="#FFFFFF" text-anchor="middle">${esc(pickLabel)}</text></g>`)
  }

  if (origin && day1) {
    const legPts = originLegPoints(origin, day1).map(([x, y]) => proj(x, y, bounds, w, h, mapPad))
    if (legPts.length >= 2) {
      const points = legPts.map((pt) => pt.join(',')).join(' ')
      const real = day1.originRoute?.source === 'amap'
      parts.push(`<polyline class="origin-route-leg" points="${points}" fill="none" stroke="#fff" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>`)
      parts.push(`<polyline points="${points}" fill="none" stroke="#2EB886" stroke-width="4.5" ${real ? '' : 'stroke-dasharray="7 5"'} stroke-linecap="round" stroke-linejoin="round"/>`)
      const arrow = arrowAtMidpoint(legPts)
      if (arrow) {
        const [ax, ay, angle] = arrow
        parts.push(`<path d="M -6 -5 L 7 0 L -6 5 Z" fill="#2EB886" stroke="#fff" stroke-width="1.4" transform="translate(${ax} ${ay}) rotate(${angle})"/>`)
      }
    }
    const [ox, oy] = proj(origin.lng, origin.lat, bounds, w, h, mapPad)
    const shortOrigin = origin.name.split('（')[0].slice(0, 9)
    const originTag = `起点·${shortOrigin}`
    const tagW = Math.max(88, [...originTag].reduce((a, c) => a + (c.charCodeAt(0) > 127 ? 12.5 : 7.5), 0) + 14)
    const limitX = (x) => Math.min(w - tagW / 2 - 8, Math.max(tagW / 2 + 8, x))
    const limitY = (y) => Math.min(h - 14, Math.max(14, y))
    const choices = [-30, 30, -56, 56, -82, 82].flatMap((dy) =>
      [0, tagW * 0.55, -tagW * 0.55].map((dx) => [limitX(ox + dx), limitY(oy + dy)])
    )
    const [tagX, labelY] = choices.find(([x, y]) =>
      usedLabels.every((l) => Math.abs(y - l.y) >= 24 || Math.abs(x - l.x) >= (tagW + l.w) / 2 + 5)
    ) || choices[0]
    usedLabels.push({ x: tagX, y: labelY, w: tagW })
    markers.push('<g class="svg-origin-node" aria-label="首日出发起点">')
    markers.push(`<line x1="${ox}" y1="${oy}" x2="${tagX}" y2="${labelY}" stroke="#1B8A61" stroke-width="1.2" stroke-dasharray="3 2"/>`)
    markers.push(`<rect x="${ox - 11}" y="${oy - 11}" width="22" height="22" rx="6" fill="#2EB886" stroke="#10223F" stroke-width="2"/>`)
    markers.push(`<text x="${ox}" y="${oy + 4}" font-size="11.5" font-weight="bold" fill="#FFFFFF" text-anchor="middle">起</text>`)
    markers.push(`<rect x="${tagX - tagW / 2}" y="${labelY - 11}" width="${tagW}" height="21" rx="5" fill="#E6F9F1" stroke="#1B8A61" stroke-width="1.5"/>`)
    markers.push(`<text x="${tagX}" y="${labelY + 4}" font-size="12" font-weight="bold" fill="#0F5132" text-anchor="middle">${esc(originTag)}</text></g>`)
  }

  parts.push(...markers)
  if (showMapKey) parts.push('<g aria-hidden="true"><rect x="18" y="518" width="242" height="33" rx="8" fill="#fffdf7" stroke="#c9dbd0"/><path d="M30 534h21" stroke="#427ca3" stroke-width="3"/><path d="M139 534h21" stroke="#427ca3" stroke-width="3" stroke-dasharray="4 3"/><text x="58" y="539" font-size="14" fill="#23483e">高德路线</text><text x="167" y="539" font-size="14" fill="#23483e">估算连线</text></g>')
  if (!hasStops) {
    parts.push(`<text x="${w / 2}" y="${h / 2}" text-anchor="middle" font-size="20" fill="#253549">当前没有可落图的行程节点</text>`)
  }
  parts.push(`</svg>`)
  return parts.join('\n')
}
