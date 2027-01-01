import type { Plugin } from 'vite'
import { createMockServer } from './server.ts'

/** Serves the mock API from the dev server (`npm run dev:mock`). `apply: 'serve'` keeps it out of builds. */
export function mockApi(): Plugin {
  return {
    name: 'mock-api',
    apply: 'serve',
    configureServer(server) {
      const mock = createMockServer()
      server.middlewares.use('/api', async (request, response) => {
        let text = ''
        for await (const chunk of request) text += chunk
        const answer = mock.handle(request.method ?? 'GET', request.originalUrl ?? '', text ? JSON.parse(text) : undefined)
        response.statusCode = answer.status
        response.setHeader('Content-Type', 'application/json')
        response.end(answer.body === undefined ? undefined : JSON.stringify(answer.body))
      })
    },
  }
}
