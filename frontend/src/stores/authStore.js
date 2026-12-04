import { defineStore } from 'pinia'
import http from '../api/http'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('geotrip_token') || '',
    username: localStorage.getItem('geotrip_username') || 'demo',
  }),
  actions: {
    async login(username, password) {
      const data = await http.post('/auth/login', { username, password })
      this.token = data.accessToken
      this.username = data.username
      localStorage.setItem('geotrip_token', data.accessToken)
      localStorage.setItem('geotrip_username', data.username)
    },
    logout() {
      this.token = ''
      localStorage.removeItem('geotrip_token')
      localStorage.removeItem('geotrip_username')
    },
  },
})
