import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './styles/geotrip-pixel.css'

import App from './App.vue'
import router from './router'
import { onSessionExpired } from './api/http'
import { useAuthStore } from './stores/authStore'
import { useTripStore } from './stores/tripStore'

const app = createApp(App)
app.use(createPinia())
// Wire cross-store effects here so the HTTP client never imports the router or stores.
const auth = useAuthStore()
auth.$onAction(({ name, after }) => {
  if (name === 'logout') after(() => useTripStore().resetSession())
})
onSessionExpired(() => {
  auth.logout()
  router.replace('/login')
})

app.use(router)
app.use(ElementPlus)
app.mount('#app')
