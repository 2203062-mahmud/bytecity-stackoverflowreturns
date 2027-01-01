import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, type Router } from 'vue-router'
import { createMockServer } from '../mock/server'

type MockServer = ReturnType<typeof createMockServer>
let server: MockServer
let app: VueWrapper
let router: Router
let problems: unknown[][]

/** Opens the app the way a browser does: fresh session state, then whatever the server says. */
async function open(path: string, email?: string) {
  if (email) server.handle('POST', '/api/auth/login', { email })
  vi.resetModules()
  const [{ default: App }, { createAppRouter }] = await Promise.all([import('@/App.vue'), import('@/router')])
  router = createAppRouter(createMemoryHistory())
  await router.push(path)
  app = mount(App, { global: { plugins: [router] }, attachTo: document.body })
  await arrive()
}
async function arrive() {
  await vi.dynamicImportSettled()
  await flushPromises()
}
const click = async (text: string) => {
  const button = app.findAll('button').find((one) => one.text() === text)
  if (!button) throw new Error(`No button "${text}"`)
  await button.trigger(button.attributes('type') === 'button' ? 'click' : 'submit')
  await arrive()
}

beforeEach(() => {
  server = createMockServer()
  problems = []
  vi.stubGlobal('scrollTo', () => {})
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: () => {} }))
  vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
    const answer = server.handle(init.method ?? 'GET', url, init.body ? JSON.parse(String(init.body)) : undefined)
    return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status })
  })
  for (const level of ['warn', 'error'] as const) vi.spyOn(console, level).mockImplementation((...args) => void problems.push(args))
})
afterEach(() => {
  app.unmount()
  localStorage.clear()
  delete document.documentElement.dataset.theme
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  expect(problems).toEqual([])
})

describe('every page opens with data', () => {
  it.each([
    ['/admin', 'Overview', '50,000 Tk'],
    ['/admin/banks', 'Banks', 'Sample Applicant'],
    ['/admin/cases', 'Cases', 'K-2'],
    ['/admin/cases/case-1', 'Case K-1', 'chole gese'],
    ['/admin/freezes', 'Freezes', 'FZ-1'],
    ['/admin/failures', 'Failures', 'No answer to a freeze request'],
    ['/admin/costs', 'AI cost', '$0.0395'],
    ['/admin/documents', 'Bank documents', 'Issuer has no authority'],
    ['/admin/documents/NB-C14', 'Circular 14: Temporary freezes', 'Sample text'],
  ])('admin: %s', async (path, heading, content) => {
    await open(path, 'admin@example.com')
    expect(app.get('h1').text()).toBe(heading)
    expect(app.text()).toContain(content)
  })

  it.each([
    ['/bank', 'Cases', 'K-1'],
    ['/bank/cases/case-2', 'Case K-2', 'বেতনের'],
    ['/bank/freezes', 'Freezes', 'NB-4001'],
    ['/bank/notices', 'Notices', 'Early closing'],
    ['/bank/documents', 'Bank documents', 'NB-C14'],
  ])('bank: %s', async (path, heading, content) => {
    await open(path, 'neon@example.com')
    expect(app.get('h1').text()).toBe(heading)
    expect(app.text()).toContain(content)
  })
})

describe('access', () => {
  it('asks a visitor to sign in, then opens the page they wanted', async () => {
    await open('/bank/cases/case-2')
    expect(app.get('h1').text()).toBe('Sign in')
    await app.get('input[type=email]').setValue('neon@example.com')
    await app.get('input[type=password]').setValue('anything')
    await app.get('form').trigger('submit')
    await arrive()
    expect(router.currentRoute.value.path).toBe('/bank/cases/case-2')
  })

  it('shows a wrong login', async () => {
    await open('/login')
    await app.get('input[type=email]').setValue('nobody@example.com')
    await app.get('form').trigger('submit')
    await arrive()
    expect(app.get('[role=alert]').text()).toContain('wrong')
  })

  it('lets a new officer ask for access and then wait', async () => {
    await open('/signup')
    await app.get('select').setValue('SKY')
    const values = ['New Officer', 'new@example.com', 'long-enough-password']
    for (const [index, input] of app.findAll('input').entries()) await input.setValue(values[index])
    await app.get('form').trigger('submit')
    await arrive()
    expect(app.text()).toContain('Waiting for approval')
    expect(app.text()).toContain('Skyline Bank')
  })

  it('closes the portal at once when the bank is suspended', async () => {
    await open('/bank/cases', 'neon@example.com')
    server.handle('POST', '/api/auth/login', { email: 'admin@example.com' })
    server.handle('POST', '/api/admin/banks/NEON/suspend')
    server.handle('POST', '/api/auth/login', { email: 'neon@example.com' })
    await app.get('select').trigger('change')
    await router.push('/bank/freezes')
    await arrive()
    await arrive()
    expect(router.currentRoute.value.path).toBe('/status')
    expect(app.text()).toContain('suspended for Neon Bank')
    expect(app.text()).not.toContain('FZ-1')
  })

  it("hides the caller from a bank on the trail, and another bank's case completely", async () => {
    await open('/bank/cases/case-1', 'neon@example.com')
    expect(app.text()).toContain('BC-••01')
    expect(app.text()).not.toContain('Sample Customer')
    expect(app.text()).not.toContain('AI cost')
    await router.push('/bank/cases/case-3')
    await arrive()
    expect(app.text()).toContain("your bank isn't involved in it")
  })
})

describe('a case', () => {
  it('draws the money map and says what is frozen, free and gone', async () => {
    await open('/bank/cases/case-1', 'bcb@example.com')
    const stops = app.findAll('.money-map li').map((one) => one.text())
    expect(stops).toHaveLength(4)
    expect(stops[1]).toMatch(/Neon Bank.*NB-••01.*50,000 Tk frozen/)
    expect(stops[2]).toMatch(/Doel Wallet.*15,000 Tk not frozen/)
    expect(stops[3]).toMatch(/Cash.*20,000 Tk taken out/)
    expect(app.findAll('.money-map .arrow')).toHaveLength(3)
  })

  it('names the account that a decision is about', async () => {
    await open('/admin/cases/case-1', 'admin@example.com')
    expect(app.get('article h3').text()).toBe('Freeze: NB-4001, Neon Bank')
  })

  it.each(['/bank/cases/case-1', '/bank/freezes'])('counts down a temporary freeze on %s', async (path) => {
    await open(path, 'neon@example.com')
    expect(app.text()).toContain('8 min left')
  })
})

describe('dark and light', () => {
  it('keeps the chosen mode', async () => {
    await open('/login')
    await click('Dark mode')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('theme')).toBe('dark')
    await click('Light mode')
    expect(document.documentElement.dataset.theme).toBe('light')
  })
})

describe('honest wording', () => {
  it("doesn't claim there is no freeze when it is only at another bank", async () => {
    await open('/bank/cases/case-1', 'bcb@example.com')
    expect(app.text()).toContain('No freeze at your bank in this case.')
  })
})

describe('changes', () => {
  it('approves an officer', async () => {
    await open('/admin/banks', 'admin@example.com')
    await click('Approve')
    expect(app.text()).not.toContain('Waiting for approval')
  })

  it('counts waiting officers in the menu until they are approved', async () => {
    await open('/admin/banks', 'admin@example.com')
    expect(app.get('nav').text()).toContain('1 waiting')
    await click('Approve')
    expect(app.get('nav').text()).not.toContain('waiting')
  })

  it('adds, replaces and removes a notice', async () => {
    vi.stubGlobal('confirm', () => true)
    await open('/bank/notices', 'bcb@example.com')
    expect(app.text()).toContain('No notices yet')
    const fill = async (title: string) => {
      await app.get('form input').setValue(title)
      await app.get('form textarea').setValue('Body')
      await app.get('form').trigger('submit')
      await arrive()
    }
    await fill('First title')
    expect(app.get('article').text()).toContain('First title')
    await click('Replace')
    await fill('Second title')
    expect(app.findAll('article').map((one) => one.get('h2').text())).toEqual(['Second title'])
    await click('Remove')
    expect(app.text()).toContain('No notices yet')
  })

  it('sends a correction', async () => {
    await open('/bank/cases/case-1', 'bcb@example.com')
    await app.get('article select').setValue('INNOCENT')
    await app.get('article textarea').setValue('This shop pays the same suppliers every week.')
    await app.get('article form').trigger('submit')
    await arrive()
    expect(app.text()).toContain('Correction saved')
    expect(server.corrections).toMatchObject([
      { decision_id: 'decision-1', correct_verdict: 'INNOCENT', reason: 'This shop pays the same suppliers every week.' },
    ])
    app.unmount()
    await open('/bank/cases/case-1')
    expect(app.get('article').text()).toMatch(/Corrected by an officer.*Innocent.*This shop pays the same suppliers/s)
  })

  it('keeps filters in the address', async () => {
    await open('/admin/cases', 'admin@example.com')
    await app.get('main select').setValue('UNSURE')
    await arrive()
    expect(router.currentRoute.value.query).toEqual({ attention: 'UNSURE' })
    expect(app.get('tbody').text()).toContain('K-2')
    expect(app.get('tbody').text()).not.toContain('K-1')
  })
})
