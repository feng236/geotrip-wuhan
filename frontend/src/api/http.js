import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '../router'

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

http.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body.code === 'number' && body.code !== 200) {
      if (body.code === 40101) {
        localStorage.removeItem('geotrip_token')
        router.push('/login')
      }
      if (!response.config?.silentError) {
        ElMessage.error(body.message || '请求失败')
      }
      return Promise.reject(new Error(body.message || 'API Error'))
    }
    return body?.data ?? body
  },
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('geotrip_token')
      router.push('/login')
    }
    if (!error.config?.silentError) {
      ElMessage.error(error.message || '网络请求异常')
    }
    return Promise.reject(error)
  }
)

export default http
