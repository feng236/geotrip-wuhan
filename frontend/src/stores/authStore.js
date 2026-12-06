import { defineStore } from 'pinia'
import http from '../api/http'
import { useTripStore } from './tripStore'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('geotrip_token') || '',
    username: localStorage.getItem('geotrip_username') || '',
    isDemoMode: (localStorage.getItem('geotrip_token') || '').startsWith('demo_token_'),
  }),
  actions: {
    async login(username, password) {
      const cleanName = (username || '').trim() || 'whu_student'
      const data = await http.post('/auth/login', { username: cleanName, password }, { silentError: true })
      this.acceptSession(data, cleanName)
    },
    async register(username, password, nickname = '') {
      const cleanName = (username || '').trim() || 'whu_student'
      const data = await http.post(
        '/auth/register',
        { username: cleanName, password, nickname: nickname || cleanName },
        { silentError: true }
      )
      this.acceptSession(data, cleanName)
    },
    acceptSession(data, name) {
      if (!data?.accessToken) throw new Error('登录响应缺少凭证')
      this.token = data.accessToken
      this.username = data.username || name
      this.isDemoMode = false
      localStorage.setItem('geotrip_token', data.accessToken)
      localStorage.setItem('geotrip_username', this.username)
      localStorage.setItem('geotrip_last_username', this.username)
    },
    loginAsGuest() {
      const demoToken = `demo_token_${Date.now()}`
      this.token = demoToken
      this.username = '游客体验官'
      this.isDemoMode = true
      localStorage.setItem('geotrip_token', demoToken)
      localStorage.setItem('geotrip_username', this.username)
    },
    logout() {
      this.token = ''
      this.username = ''
      this.isDemoMode = false
      localStorage.removeItem('geotrip_token')
      localStorage.removeItem('geotrip_username')
      useTripStore().resetSession()
    },
  },
})
