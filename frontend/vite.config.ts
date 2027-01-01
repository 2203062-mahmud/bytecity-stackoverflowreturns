import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'
import { mockApi } from './mock/plugin.ts'

const backend = process.env.BACKEND_URL ?? 'http://localhost:8000'

export default defineConfig(({ mode }) => ({
  plugins: [vue(), ...(mode === 'mock' ? [mockApi()] : [])],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    port: 5173,
    proxy:
      mode === 'mock'
        ? undefined
        : {
            // The backend refuses changes whose Origin isn't its own, so the proxy sends the backend's.
            '/api': { target: backend, changeOrigin: true, headers: { origin: backend } },
          },
  },
  // Keeps light-dark() in the built CSS. The stand-in for older browsers can't make one area dark on a light page.
  build: { cssTarget: ['chrome123', 'edge123', 'firefox120', 'safari17.5'] },
  test: { environment: 'jsdom' },
}))
