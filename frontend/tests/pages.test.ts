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
/** Opens one of our dropdowns and picks an option. */
const choose = async (label: string, option: string) => {
  const menu = app.get(`[role=combobox][aria-label="${label}"]`)
  await menu.trigger('click')
  await app.findAll(`#${menu.attributes('aria-controls')} [role=option]`).find((one) => one.text().startsWith(option))!.trigger('click')
  await arrive()
}

beforeEach(() => {
  server = createMockServer()
  problems = []
  vi.stubGlobal('scrollTo', () => {})
  // jsdom knows the dialog element, but not how to open it.
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  HTMLDialogElement.prototype.close = function () { this.open = false }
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
    expect(router.currentRoute.value.path).toBe('/login')
    expect(app.get('form button').text()).toBe('Sign in')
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
    await app.get('form').trigger('submit')
    expect(app.get('[role=alert]').text()).toBe('Choose your bank first')
    await choose('Your bank', 'Skyline')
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
    const stops = app.findAll('.money-map .stop').map((one) => one.text())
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

  it('shows a decision at the step where it was made', async () => {
    await open('/admin/cases/case-1', 'admin@example.com')
    expect(app.get('article').element.parentElement!.textContent).toContain('The Neon account is involved')
  })

  it("still shows the decisions when the steps can't be loaded", async () => {
    const answer = globalThis.fetch
    vi.stubGlobal('fetch', async (url: string, init: RequestInit) =>
      url.includes('/timeline') ? new Response('{"error":"INTERNAL","message":"Something broke."}', { status: 500 }) : answer(url, init))
    await open('/admin/cases/case-1', 'admin@example.com')
    expect(app.get('.steps [role=alert]').text()).toContain('Something broke. Wait a moment, then try again.')
    expect(app.get('article h3').text()).toBe('Freeze: NB-4001, Neon Bank')
  })

  it('says once, not in every section, that the service stopped answering', async () => {
    await open('/admin/cases/case-1', 'admin@example.com')
    vi.stubGlobal('fetch', async () => new Response('{"error":"INTERNAL","message":"Something broke."}', { status: 500 }))
    document.dispatchEvent(new Event('visibilitychange'))
    await arrive()
    expect(app.findAll('main [role=alert]').map((one) => one.get('p').text())).toEqual(['Something broke. You still see the last answer we got.'])
    expect(app.get('.statement').text()).toContain('is frozen')
  })

  it.each(['/bank/cases/case-1', '/bank/freezes'])('counts down a temporary freeze on %s', async (path) => {
    await open(path, 'neon@example.com')
    expect(app.text()).toContain('8 min left')
  })
})

describe('the overview', () => {
  it('shows what needs the admin, the urgent cases, and where each leads', async () => {
    await open('/admin', 'admin@example.com')
    const linkTo = (text: string) => app.findAll('.card a').find((one) => one.text().includes(text))?.attributes('href')
    expect(linkTo('Unsure case')).toBe('/admin/cases?attention=UNSURE')
    expect(linkTo('Officer waiting')).toBe('/admin/banks')
    expect(linkTo('A temporary freeze ends soon')).toBe('/admin/cases/case-1')
    expect(linkTo('Neon Bank')).toBe('/admin/cases?bank=NEON')
    expect(app.get('.ring svg').attributes('aria-label')).toBe('2 open and 1 closed')
  })
})

describe('our dropdown', () => {
  it('works with the keyboard alone', async () => {
    await open('/admin/cases', 'admin@example.com')
    const menu = app.get('[role=combobox][aria-label="State"]')
    for (const key of ['ArrowDown', 'ArrowDown', 'ArrowDown', 'Enter']) await menu.trigger('keydown', { key })
    await arrive()
    expect(router.currentRoute.value.query).toEqual({ state: 'CLOSED' })
    expect(menu.text()).toContain('Closed')
    await menu.trigger('keydown', { key: 'Enter' })
    expect(menu.attributes('aria-expanded')).toBe('true')
    await menu.trigger('keydown', { key: 'o' })
    await menu.trigger('keydown', { key: 'Enter' })
    await arrive()
    expect(router.currentRoute.value.query).toEqual({ state: 'OPEN' })
    await menu.trigger('keydown', { key: 'Enter' })
    await menu.trigger('keydown', { key: 'Escape' })
    expect(menu.attributes('aria-expanded')).toBe('false')
  })
})

describe('the sidebar', () => {
  it('marks only the current page', async () => {
    await open('/admin/cases/case-1', 'admin@example.com')
    expect(app.findAll('nav [aria-current=page]').map((one) => one.get('.name').text())).toEqual(['Cases'])
    await router.push('/admin')
    await arrive()
    expect(app.findAll('nav [aria-current=page]').map((one) => one.get('.name').text())).toEqual(['Overview'])
  })

  it('folds to icons, keeps the names for screen readers, and remembers it', async () => {
    await open('/admin', 'admin@example.com')
    expect(app.get('.side').text()).toContain('15 min left in run R-1')
    await app.get('button[aria-label="Show only icons"]').trigger('click')
    expect(app.get('.side').classes()).toContain('small')
    expect(app.get('nav').text()).toContain('Freezes')
    await app.get('.clock button').trigger('click')
    expect(app.find('.clock [role=combobox]').exists()).toBe(true)
    app.unmount()
    await open('/admin')
    expect(app.get('.side').classes()).toContain('small')
  })
})

describe('menus', () => {
  it('opens the account menu, and Escape closes it and gives the focus back', async () => {
    await open('/bank/cases', 'neon@example.com')
    const button = app.get<HTMLButtonElement>('.account button')
    await button.trigger('click')
    expect(button.attributes('aria-expanded')).toBe('true')
    expect(app.get('.account').text()).toContain('Sample Officer, Neon')
    await app.get('.account input').trigger('keydown', { key: 'Escape' })
    expect(button.attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(button.element)
  })
})

describe('dark and light', () => {
  it('keeps the chosen mode, and can go back to following the device', async () => {
    await open('/bank/cases', 'neon@example.com')
    await app.get('.account button').trigger('click')
    expect(app.get<HTMLInputElement>('input[value=system]').element.checked).toBe(true)
    await app.get('input[value=dark]').setValue()
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('theme')).toBe('dark')
    await app.get('input[value=system]').setValue()
    expect(document.documentElement.dataset.theme).toBeUndefined()
    expect(localStorage.getItem('theme')).toBeNull()
  })
})

describe('the theme icon on the sign-in page', () => {
  it('switches between dark and light, and says what it will do', async () => {
    await open('/login')
    const icon = app.get('button[aria-label="Use dark theme"]')
    await icon.trigger('click')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(icon.attributes('aria-label')).toBe('Use light theme')
    await icon.trigger('click')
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

  it('asks in its own window before it suspends a bank, and does nothing on Cancel', async () => {
    const browserPrompt = vi.fn()
    vi.stubGlobal('confirm', browserPrompt)
    await open('/admin/banks', 'admin@example.com')
    await click('Suspend portal')
    expect(app.get('dialog').text()).toContain("Suspend Byte City Bank's portal?")
    await click('Cancel')
    expect(app.find('dialog .window').exists()).toBe(false)
    expect(app.text()).not.toContain('Suspended')

    await click('Suspend portal')
    await app.get('dialog .destructive').trigger('click')
    await arrive()
    expect(app.find('dialog .window').exists()).toBe(false)
    expect(app.get('.toasts').text()).toContain("Byte City Bank's portal is suspended.")
    expect(app.get('.banks > li').text()).toContain('Suspended')
    await click('Open portal again')
    expect(app.get('.banks > li').text()).not.toContain('Suspended')
    expect(browserPrompt).not.toHaveBeenCalled()
  })

  it('keeps the window open and says why, when suspending fails', async () => {
    await open('/admin/banks', 'admin@example.com')
    const answer = globalThis.fetch
    vi.stubGlobal('fetch', async (url: string, init: RequestInit) =>
      url.includes('/suspend') ? new Response('{"error":"INTERNAL","message":"Something broke."}', { status: 500 }) : answer(url, init))
    await click('Suspend portal')
    await app.get('dialog .destructive').trigger('click')
    await arrive()
    expect(app.get('dialog [role=alert]').text()).toBe("That didn't work. Something broke.")
    await click('Cancel')
    await click('Suspend portal')
    expect(app.find('dialog [role=alert]').exists()).toBe(false)
  })

  it('adds, changes and removes a notice', async () => {
    await open('/bank/notices', 'bcb@example.com')
    expect(app.text()).toContain('No notices yet')
    const fill = async (title: string) => {
      await app.get('dialog input').setValue(title)
      await app.get('dialog textarea').setValue('Body')
      await app.get('dialog form').trigger('submit')
      await arrive()
    }
    await click('Add notice')
    await fill('First title')
    expect(app.get('article').text()).toContain('First title')
    await click('Change')
    expect(app.get<HTMLInputElement>('dialog input').element.value).toBe('First title')
    await fill('Second title')
    expect(app.findAll('article').map((one) => one.get('h2').text())).toEqual(['Second title'])
    await click('Remove')
    expect(app.findAll('article')).toHaveLength(1)
    await app.get('dialog .destructive').trigger('click')
    await arrive()
    expect(app.text()).toContain('No notices yet')
  })

  it('sends a correction', async () => {
    await open('/bank/cases/case-1', 'bcb@example.com')
    await app.get('article input[value=INNOCENT]').setValue()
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
    await choose('Attention', 'Unsure')
    expect(router.currentRoute.value.query).toEqual({ attention: 'UNSURE' })
    expect(app.get('tbody').text()).toContain('K-2')
    expect(app.get('tbody').text()).not.toContain('K-1')
    await click('Clear filters')
    expect(router.currentRoute.value.query).toEqual({})
    expect(app.get('tbody').text()).toContain('K-1')
  })
})
