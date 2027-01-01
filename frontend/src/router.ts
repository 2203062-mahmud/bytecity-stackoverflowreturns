import { watch } from 'vue'
import { createRouter, createWebHistory, type RouteLocationNormalized, type RouteRecordRaw } from 'vue-router'
import { useSession } from '@/composables/useSession'
import { redirectFor, type Access } from '@/lib/access'

declare module 'vue-router' {
  interface RouteMeta {
    access?: Access
    title?: string
  }
}

// The same pages serve both panels. The server decides what each user gets to see in them.
const sharedPages: RouteRecordRaw[] = [
  { path: 'cases', component: () => import('@/pages/shared/CasesPage.vue'), meta: { title: 'Cases' } },
  { path: 'cases/:caseId', component: () => import('@/pages/shared/CasePage.vue'), props: true, meta: { title: 'Case' } },
  { path: 'freezes', component: () => import('@/pages/shared/FreezesPage.vue'), meta: { title: 'Freezes' } },
  { path: 'documents', component: () => import('@/pages/shared/DocumentsPage.vue'), meta: { title: 'Bank documents' } },
  {
    path: 'documents/:documentId',
    component: () => import('@/pages/shared/DocumentPage.vue'),
    props: true,
    meta: { title: 'Bank document' },
  },
]

export const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/login' },
  {
    path: '/',
    component: () => import('@/layouts/AuthLayout.vue'),
    children: [
      { path: 'login', component: () => import('@/pages/auth/LoginPage.vue'), meta: { access: 'guest', title: 'Sign in' } },
      { path: 'signup', component: () => import('@/pages/auth/SignupPage.vue'), meta: { access: 'guest', title: 'Ask for access' } },
      { path: 'status', component: () => import('@/pages/auth/StatusPage.vue'), meta: { access: 'waiting', title: 'Your access' } },
    ],
  },
  {
    path: '/admin',
    component: () => import('@/layouts/PanelLayout.vue'),
    meta: { access: 'admin' },
    children: [
      { path: '', component: () => import('@/pages/admin/OverviewPage.vue'), meta: { title: 'Overview' } },
      { path: 'banks', component: () => import('@/pages/admin/BanksPage.vue'), meta: { title: 'Banks' } },
      { path: 'failures', component: () => import('@/pages/admin/FailuresPage.vue'), meta: { title: 'Failures' } },
      { path: 'costs', component: () => import('@/pages/admin/CostsPage.vue'), meta: { title: 'AI cost' } },
      ...sharedPages,
    ],
  },
  {
    path: '/bank',
    component: () => import('@/layouts/PanelLayout.vue'),
    meta: { access: 'bank' },
    children: [
      { path: '', redirect: '/bank/cases' },
      { path: 'notices', component: () => import('@/pages/bank/NoticesPage.vue'), meta: { title: 'Notices' } },
      ...sharedPages,
    ],
  },
  { path: '/:path(.*)*', component: () => import('@/pages/NotFoundPage.vue'), meta: { title: 'Page not found' } },
]

export function createAppRouter(history = createWebHistory()) {
  const router = createRouter({ history, routes, scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 } })
  const { user, ensureLoaded } = useSession()

  function redirectOf(to: RouteLocationNormalized) {
    const path = redirectFor(to.meta.access, user.value, to.query.next)
    if (!path) return null
    return path === '/login' ? { path, query: { next: to.fullPath } } : path
  }

  router.beforeEach(async (to) => {
    await ensureLoaded()
    return redirectOf(to) ?? true
  })
  router.afterEach((to) => {
    document.title = to.meta.title ? `${to.meta.title} · Golden Hour` : 'Golden Hour'
  })
  // Signing in or out, an approval or a suspension can all mean that this page is no longer the right one.
  watch(user, () => {
    const redirect = redirectOf(router.currentRoute.value)
    if (redirect) void router.replace(redirect)
  })

  return router
}
