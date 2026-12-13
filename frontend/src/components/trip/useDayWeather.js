import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import http, { formatApiError } from '../../api/http'
import { fetchDayWeather, formatWeekLabel, isRainyCast, resolveDayIso, weatherIcon } from '../../api/weather'

export function useDayWeather(tripStore, daysList, activeDay, activeDayDate) {
  const weatherState = ref(null)
  const weatherLoading = ref(false)
  const weatherError = ref('')
  const rainPanelOpen = ref(false)
  const indoorItems = ref([])
  const indoorLoading = ref(false)
  let weatherSeq = 0

  const activeDayIso = computed(() =>
    activeDayDate.value?.iso || resolveDayIso(tripStore.currentTrip.startDate, activeDay.value?.dayIndex || 1)
  )

  const forecastCasts = computed(() =>
    (weatherState.value?.casts || []).map((cast) => {
      const shortDate = String(cast.date || '').length >= 10 ? String(cast.date).slice(5).replace('-', '/') : (cast.date || '')
      const weekLabel = formatWeekLabel(cast.week)
      const tempText = cast.dayTemp && cast.nightTemp ? `${cast.nightTemp}~${cast.dayTemp}℃` : ''
      const windText = cast.dayWind ? `${cast.dayWind}风${cast.dayPower ? ` ${cast.dayPower}级` : ''}` : ''
      return {
        ...cast,
        shortDate,
        weekLabel,
        icon: weatherIcon(cast),
        tempText,
        windText,
      }
    })
  )

  const dayWeatherChip = computed(() => {
    const data = weatherState.value
    if (weatherLoading.value && !data?.today) {
      return {
        icon: '⏳',
        text: '查天气…',
        temp: '',
        rainy: false,
        stale: true,
        unavailable: true,
        tip: '正在通过后端 /api/spatial/weather 查询武汉天气预报',
      }
    }
    if (!data || !data.today) {
      return {
        icon: '☁',
        text: '天气暂不可用',
        temp: '',
        rainy: false,
        stale: true,
        unavailable: true,
        tip: weatherError.value || '暂未获取到武汉实时天气，点击展开可重试或查看同片区室内替补',
      }
    }
    const requested = data.requestedDate || ''
    const matched = !requested || data.dateMatched !== false
    if (!matched) {

      const casts = data.casts || []
      const first = casts[0]
      return {
        icon: '☁',
        text: '暂无预报',
        temp: '',
        rainy: false,
        stale: true,
        unavailable: false,
        tip: first
          ? `高德预报只覆盖 ${first.date} 起 ${casts.length} 天，${requested} 超出范围 · 点击查看近几日趋势与室内替补`
          : '当前无法获取该日天气',
      }
    }
    const cast = data.today
    const temp =
      cast.dayTemp && cast.nightTemp ? `${cast.nightTemp}~${cast.dayTemp}℃` : ''
    const weekText = formatWeekLabel(cast.week)
    const windText = cast.dayWind ? ` · ${cast.dayWind}风${cast.dayPower ? `${cast.dayPower}级` : ''}` : ''
    return {
      icon: weatherIcon(cast),
      text: cast.dayWeather || '—',
      temp,
      rainy: Boolean(data.isRainy ?? isRainyCast(cast)),
      stale: false,
      unavailable: false,
      tip: `${cast.date}${weekText ? ` ${weekText}` : ''} ${cast.dayWeather}/${cast.nightWeather} ${temp}${windText} · 点击查看多日预报与室内替补`,
    }
  })

  function pickAnchorNode(day) {
    for (const node of day?.nodes || []) {
      const lng = Number(node?.location?.lng ?? node?.lng)
      const lat = Number(node?.location?.lat ?? node?.lat)
      if (!Number.isFinite(lng) || !Number.isFinite(lat)) continue
      const nodeType = String(node.nodeType || 'SCENIC').toUpperCase()
      if (!['SCENIC', 'CUSTOM'].includes(nodeType)) continue
      return { lng, lat, name: node.name, dayIndex: day.dayIndex }
    }
    return null
  }

  const activeRainAnchor = computed(() => {
    const current = pickAnchorNode(activeDay.value)
    if (current) return current
    for (const day of daysList.value) {
      const anchor = pickAnchorNode(day)
      if (anchor) return anchor
    }
    return null
  })

  const rainHint = computed(() => {
    const chip = dayWeatherChip.value
    if (!chip) return ''
    const anchor = activeRainAnchor.value
    const where = anchor ? `以「${anchor.name}」为锚点、同片区` : '同片区'
    const dateText = activeDayDate.value ? activeDayDate.value.short : '当日'
    if (chip.unavailable) {
      return `${dateText} 实时天气暂不可用，可点击「刷新天气」重试，或直接参考${where}室内景点：`
    }
    if (chip.stale) {
      return `${chip.tip.split(' · ')[0]}；下方保留近几日武汉趋势及${where}室内备选：`
    }
    if (chip.rainy) {
      return `${dateText} ${chip.text}，建议把户外行程换成室内。以下为${where}最近的室内景点：`
    }
    return `${dateText} ${chip.text} ${chip.temp}，若天气转雨可一键替换为${where}室内景点：`
  })

  async function loadDayWeather({ force = false } = {}) {
    const iso = activeDayIso.value
    const seq = ++weatherSeq
    weatherLoading.value = true
    weatherError.value = ''
    try {
      const data = await fetchDayWeather(iso, { force })
      if (seq !== weatherSeq) return
      weatherState.value = data || null
      if (!data?.today) {
        weatherError.value = data?.message === 'AMAP_WEATHER_UNAVAILABLE'
          ? '后端未配置高德 Web 服务 Key（AMAP_WEB_KEY）或高德天气暂不可用。'
          : '天气服务暂未返回预报数据，请稍后重试。'
      }
    } catch (err) {
      if (seq !== weatherSeq) return
      weatherState.value = null
      weatherError.value = formatApiError(err, '未能连接后端天气接口（/api/spatial/weather），请确认后端服务已启动')
    } finally {
      if (seq === weatherSeq) weatherLoading.value = false
    }
  }

  function refreshDayWeather() {
    void loadDayWeather({ force: true })
  }

  function toggleRainPanel() {
    rainPanelOpen.value = !rainPanelOpen.value
    if (rainPanelOpen.value) {
      if (!weatherState.value?.today && !weatherLoading.value) void loadDayWeather({ force: true })
      void loadIndoorAlternatives()
    }
  }

  async function loadIndoorAlternatives() {
    const anchor = activeRainAnchor.value
    indoorItems.value = []
    if (!anchor) return
    indoorLoading.value = true
    try {
      const exclude = daysList.value
        .flatMap((day) => (day.nodes || []).map((node) => node.poiId))
        .filter(Boolean)
        .join(',')
      const data = await http.get('/spatial/indoor-alternatives', {
        params: { lng: anchor.lng, lat: anchor.lat, exclude, limit: 4 },
        silentError: true,
        timeout: 15000,
      })
      indoorItems.value = data?.items || []
    } catch {
      indoorItems.value = []
    } finally {
      indoorLoading.value = false
    }
  }

  function addIndoorItem(item) {
    const dayIndex = activeDay.value?.dayIndex || activeRainAnchor.value?.dayIndex || 1
    const rawCost = item.cost != null && Number.isFinite(Number(item.cost)) && Number(item.cost) >= 0
      ? Number(item.cost)
      : null
    const indoorFacts = rawCost === 0
      ? { ticket: { status: 'free', amount: 0 } }
      : rawCost != null
        ? { ticket: { status: 'reference', amount: rawCost } }
        : { ticket: { status: 'unknown' } }
    const res = tripStore.addPlaceToDay(dayIndex, {
      name: item.name,
      poiId: item.poiId,
      nodeType: 'SCENIC',
      location: item.location,
      address: item.address,
      rating: item.rating,
      visitDurationMin: 120,
      ticketPrice: rawCost,
      estimatedCost: rawCost,
      poiFacts: indoorFacts,
    })
    if (res?.added) {
      ElMessage.success(`已把「${item.name}」加入 Day ${dayIndex}`)
      rainPanelOpen.value = false
    } else if (res?.duplicate) {
      ElMessage.info(`「${item.name}」已在 Day ${dayIndex} 行程中`)
    } else {
      ElMessage.warning('加入失败，请检查地点坐标是否在武汉范围内')
    }
  }

  watch(
    () => [activeDayIso.value, tripStore.currentTrip.id],
    () => {
      rainPanelOpen.value = false
      void loadDayWeather()
    },
    { immediate: true }
  )

  return {
    weatherLoading, weatherError, rainPanelOpen, indoorItems, indoorLoading,
    activeDayIso, forecastCasts, dayWeatherChip, activeRainAnchor, rainHint,
    refreshDayWeather, toggleRainPanel, addIndoorItem,
  }
}
