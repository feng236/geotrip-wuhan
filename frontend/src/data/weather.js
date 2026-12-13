const CACHE_TTL_MS = 10 * 60 * 1000
const cache = new Map()

function pad2(value) {
  return String(value).padStart(2, '0')
}

export function toIsoDate(date) {
  const d = date instanceof Date ? date : new Date(date)
  if (Number.isNaN(d.getTime())) return ''
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

export function todayIso() {
  return toIsoDate(new Date())
}

function parseIsoDate(value) {
  const match = String(value || '').trim().match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const date = new Date(year, month - 1, day)
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null
  return date
}

export function resolveDayIso(startDate, dayIndex = 1) {
  const offset = Math.max(0, Math.round(Number(dayIndex) || 1) - 1)
  const base = parseIsoDate(startDate) || new Date()
  const target = new Date(base.getFullYear(), base.getMonth(), base.getDate() + offset)
  return toIsoDate(target)
}

export function isPastIso(iso) {
  const date = parseIsoDate(iso)
  if (!date) return false
  const today = new Date()
  return date.getTime() < new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime()
}

const WEEK_NAMES = {
  '1': '周一',
  '2': '周二',
  '3': '周三',
  '4': '周四',
  '5': '周五',
  '6': '周六',
  '7': '周日',
}

export function formatWeekLabel(week) {
  const raw = String(week || '').trim()
  if (!raw) return ''
  return WEEK_NAMES[raw] || (raw.startsWith('周') || raw.startsWith('星期') ? raw : `周${raw}`)
}

export function weatherIcon(cast) {
  const text = `${cast?.dayWeather || ''}${cast?.nightWeather || ''}`
  if (/雪|冰雹/.test(text)) return '❄'
  if (/雷/.test(text)) return '⛈'
  if (/雨/.test(text)) return '☂'
  if (/雾|霾|沙|尘/.test(text)) return '🌫'
  if (/阴/.test(text)) return '☁'
  if (/多云/.test(text)) return '⛅'
  return '☀'
}

export function isRainyCast(cast) {
  const text = `${cast?.dayWeather || ''}${cast?.nightWeather || ''}`
  return /雨|雪|雷/.test(text)
}

export async function fetchDayWeather(isoDate, { force = false } = {}) {
  const key = isoDate || todayIso()
  if (!force) {
    const hit = cache.get(key)
    if (hit && Date.now() - hit.at < CACHE_TTL_MS) return hit.data
  }
  const { default: http } = await import('../api/http')
  const data = await http.get('/spatial/weather', {
    params: { date: key },
    silentError: true,
    timeout: 12000,
  })
  if (data && data.today && data.source !== 'fallback') {
    cache.set(key, { at: Date.now(), data })
  }
  return data
}

export function clearWeatherCache() {
  cache.clear()
}
