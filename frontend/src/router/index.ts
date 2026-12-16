import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('@/components/AppShell.vue'),
    children: [
      { path: '', name: 'dashboard', component: () => import('@/views/DashboardView.vue') },
      { path: 'projects', name: 'projects', component: () => import('@/views/ProjectsView.vue') },
      { path: 'entry', name: 'entry', component: () => import('@/views/EntryView.vue') },
      { path: 'data', name: 'data', component: () => import('@/views/DataView.vue') },
      { path: 'recognition', name: 'recognition', component: () => import('@/views/RecognitionView.vue') },
      { path: 'imports', name: 'imports', component: () => import('@/views/ImportsView.vue') },
      { path: 'issues', name: 'issues', component: () => import('@/views/IssuesView.vue') },
      { path: 'rules', name: 'rules', component: () => import('@/views/RulesView.vue') },
      { path: 'formulas', name: 'formulas', component: () => import('@/views/FormulaView.vue') },
      { path: 'basic-calculations', name: 'basic-calculations', component: () => import('@/views/BasicCalculationsView.vue') },
      { path: 'plot-map', name: 'plot-map', component: () => import('@/views/PlotMapView.vue') },
      { path: 'geo', name: 'geo', component: () => import('@/views/GeoView.vue') },
      { path: 'drone-logs', name: 'drone-logs', component: () => import('@/views/DroneLogView.vue') },
    ],
  },
]

export const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.restore()
  if (!to.meta.public && !auth.user) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.name === 'login' && auth.user) return { name: 'dashboard' }
})
