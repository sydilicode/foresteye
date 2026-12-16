import { defineStore } from 'pinia'
import { api, setAccessToken, type ApiEnvelope } from '@/api/client'
import type { User } from '@/types'

export const useAuthStore = defineStore('auth', {
  state: () => ({ user: null as User | null, initialized: false, loading: false }),
  actions: {
    async login(username: string, password: string) {
      this.loading = true
      try {
        const response = await api.post<ApiEnvelope<{ access_token: string; user: User }>>('/auth/login', {
          username,
          password,
        })
        setAccessToken(response.data.data.access_token)
        this.user = response.data.data.user
        this.initialized = true
      } finally {
        this.loading = false
      }
    },
    async restore() {
      if (this.initialized) return
      try {
        const token = await api.post<ApiEnvelope<{ access_token: string }>>('/auth/refresh')
        setAccessToken(token.data.data.access_token)
        const response = await api.get<ApiEnvelope<User>>('/auth/me')
        this.user = response.data.data
      } catch {
        this.user = null
      } finally {
        this.initialized = true
      }
    },
    async logout() {
      await api.post('/auth/logout').catch(() => undefined)
      setAccessToken('')
      this.user = null
    },
  },
})

