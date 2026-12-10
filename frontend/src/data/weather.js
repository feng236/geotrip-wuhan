/**
 * 日程天气：按“某一天的日期”取高德预报（经后端 /api/spatial/weather 代理）。
 *
 * 约定：
 * - 行程设置了出发日期时，第 N 天的日期 = 出发日期 + (N-1) 天；
 * - 未设置出发日期时，以“今天”为第 1 天（默认当前）；
 * - 高德免费预报只覆盖未来 3~4 天，超出范围时后端会回落最近一天并置 dateMatched=false，
 *   这里据此显示“暂无预报”，避免把别的日期天气错标到当天。
 */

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

/** 解析 YYYY-MM-DD，非法或不存在（如 2026-02-31）时返回 null */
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

/**
 * 行程第 dayIndex 天的真实日期。
 * startDate 为空/非法时以今天为基准，保证“没设置就用当前时间”。
 */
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

/** 高德 weatherInfo 返回的 week 通常为 "1"~"7"，统一格式化为中文星期 */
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

/**
 * 取某一天的天气。同一日期 10 分钟内复用缓存（后端另有 10 分钟缓存，这里省一次往返）。
 * 仅缓存有效预报（避免把未配 Key 或短暂故障的 fallback 结果锁死 10 分钟）。
 */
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
