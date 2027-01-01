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
  test: { environment: 'jsdom' },
}))
