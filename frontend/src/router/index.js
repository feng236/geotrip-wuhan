import { createRouter, createWebHistory } from 'vue-router'
import WorkspaceView from '../views/WorkspaceView.vue'
import LoginView from '../views/LoginView.vue'

const routes = [
  { path: '/', name: 'workspace', component: WorkspaceView },
  { path: '/login', name: 'login', component: LoginView },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
