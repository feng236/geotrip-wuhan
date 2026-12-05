import { defineStore } from 'pinia'
import http from '../api/http'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('geotrip_token') || '',
    username: localStorage.getItem('geotrip_username') || 'whu_student',
    isDemoMode: (localStorage.getItem('geotrip_token') || '').startsWith('demo_token_'),
  }),
  actions: {
    async login(username, password) {
      const cleanName = (username || '').trim() || 'whu_student'
      try {
        const data = await http.post('/auth/login', { username: cleanName, password }, { silentError: true })
        this.token = data.accessToken
        this.username = data.username || cleanName
        this.isDemoMode = false
        localStorage.setItem('geotrip_token', data.accessToken)
        localStorage.setItem('geotrip_username', this.username)
        return { offlineDemo: false }
      } catch {
        const demoToken = `demo_token_${Date.now()}`
        this.token = demoToken
        this.username = cleanName
        this.isDemoMode = true
        localStorage.setItem('geotrip_token', demoToken)
        localStorage.setItem('geotrip_username', cleanName)
        return { offlineDemo: true }
      }
    },
    async register(username, password, nickname = '') {
      const cleanName = (username || '').trim() || 'whu_student'
      try {
        const data = await http.post(
          '/auth/register',
          { username: cleanName, password, nickname: nickname || cleanName },
          { silentError: true }
        )
        this.token = data.accessToken
        this.username = data.username || cleanName
        this.isDemoMode = false
        localStorage.setItem('geotrip_token', data.accessToken)
        localStorage.setItem('geotrip_username', this.username)
        return { offlineDemo: false }
      } catch {
        const demoToken = `demo_token_${Date.now()}`
        this.token = demoToken
        this.username = cleanName
        this.isDemoMode = true
        localStorage.setItem('geotrip_token', demoToken)
        localStorage.setItem('geotrip_username', cleanName)
        return { offlineDemo: true }
      }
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
      this.isDemoMode = false
      localStorage.removeItem('geotrip_token')
      localStorage.removeItem('geotrip_username')
    },
  },
})
