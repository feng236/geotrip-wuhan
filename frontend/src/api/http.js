import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '../router'
import { useAuthStore } from '../stores/authStore'

const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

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
  (response) => {
    const body = response.data
    if (response.config.responseType === 'blob') return response
    if (body && typeof body.code === 'number' && body.code !== 200) {
      if (body.code === 40101) expireSession(response.config)
      if (!response.config?.silentError) {
        ElMessage.error(body.message || '请求失败')
      }
      return Promise.reject(Object.assign(new Error(body.message || 'API Error'), { apiCode: body.code }))
    }
    return body?.data ?? body
  },
  (error) => {
    if (error.response?.status === 401) expireSession(error.config)
    if (!error.config?.silentError) {
      ElMessage.error(error.message || '网络请求异常')
    }
    return Promise.reject(error)
  }
)

export default http
