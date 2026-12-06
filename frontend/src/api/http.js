import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '../router'
import { useAuthStore } from '../stores/authStore'

const http = axios.create({
  baseURL: '/api',
  timeout: 20000,
})

function formatValidationDetail(detail) {
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0]
    if (typeof first === 'string' && first.trim()) {
      return `参数校验失败：${first.trim()}`
    }
    if (first && typeof first === 'object') {
      const rawLoc = Array.isArray(first.loc) ? first.loc : []
      const cleanLoc = rawLoc.filter((part) => !['body', 'query', 'path'].includes(String(part)))
      const field = (cleanLoc.length ? cleanLoc : rawLoc).join('.') || '参数'
      const msg = first.msg || '格式不合法'
      return `参数校验失败（${field}）：${msg}`
    }
  }
  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim()
  }
  return ''
}

export function formatApiError(error, fallback = '请求失败') {
  if (error?.apiMessage) return error.apiMessage
  const data = error?.response?.data
  const isBlob = typeof Blob !== 'undefined' && data instanceof Blob
  if (data && !isBlob) {
    if (typeof data.message === 'string' && data.message.trim()) {
      return data.message.trim()
    }
    const detailMsg = formatValidationDetail(data.detail)
    if (detailMsg) return detailMsg
  }
  if (error?.code === 'ECONNABORTED' || /timeout/i.test(error?.message || '')) {
    return '请求超时，请缩短内容或稍后重试'
  }
  if (error?.code === 'ERR_NETWORK') {
    return '无法连接后端服务，请确认后端已启动且网络正常'
  }
  if (error?.message && !/^Request failed with status code \d+/i.test(error.message)) {
    return error.message
  }
  if (error?.response?.status) {
    return `${fallback}（HTTP ${error.response.status}）`
  }
  return fallback
}

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('geotrip_token')
  if (token && !token.startsWith('demo_token_')) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

function expireSession(config) {
  const token = localStorage.getItem('geotrip_token')
  const sent = config?.headers?.get?.('Authorization') || config?.headers?.Authorization
  if (!token || token.startsWith('demo_token_') || sent !== `Bearer ${token}` || config?.url?.startsWith('/auth/')) return
  useAuthStore().logout()
  router.replace('/login')
}

http.interceptors.response.use(
  async (response) => {
    if (response.config?.responseType === 'blob') {
      const contentType = String(
        response.headers?.['content-type'] || response.data?.type || ''
      ).toLowerCase()
      if (
        contentType.includes('application/json') &&
        typeof Blob !== 'undefined' &&
        response.data instanceof Blob
      ) {
        let parsed = null
        try {
          const text = await response.data.text()
          parsed = JSON.parse(text)
        } catch {
          parsed = null
        }
        if (parsed?.code === 40101) expireSession(response.config)
        const msg = parsed?.message || formatValidationDetail(parsed?.detail) || '导出失败，服务器返回错误响应'
        if (!response.config?.silentError) {
          ElMessage.error(msg)
        }
        return Promise.reject(
          Object.assign(new Error(msg), { apiCode: parsed?.code, apiMessage: msg })
        )
      }
      return response
    }
    const body = response.data
    if (body && typeof body.code === 'number' && body.code !== 200) {
      if (body.code === 40101) expireSession(response.config)
      const msg = body.message || '请求失败'
      if (!response.config?.silentError) {
        ElMessage.error(msg)
      }
      return Promise.reject(
        Object.assign(new Error(body.message || 'API Error'), { apiCode: body.code, apiMessage: msg })
      )
    }
    return body?.data ?? body
  },
  async (error) => {
    if (typeof Blob !== 'undefined' && error?.response?.data instanceof Blob) {
      try {
        const text = await error.response.data.text()
        const parsed = JSON.parse(text)
        if (parsed && typeof parsed === 'object') {
          if (parsed.code === 40101) expireSession(error.config)
          const msg = parsed.message || formatValidationDetail(parsed.detail)
          if (msg) error.apiMessage = msg
        }
      } catch {
        // 非 JSON Blob 错误体时继续走状态码兜底文案
      }
    }
    if (error.response?.status === 401) expireSession(error.config)
    if (!error.config?.silentError) {
      ElMessage.error(formatApiError(error, '网络请求异常'))
    }
    return Promise.reject(error)
  }
)

export default http
