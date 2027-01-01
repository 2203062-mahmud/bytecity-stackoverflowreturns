/** Answers the endpoints of docs/api.md from memory, including who may see what. */
import type { BankId } from '../src/lib/domain.ts'
import type { CaseDetail, CaseSummary, Correction, Notice, User } from '../src/lib/types.ts'
import * as sample from './data.ts'

export interface MockAnswer {
  status: number
  body?: unknown
}

class Refusal extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}
const notFound = () => new Refusal(404, 'NOT_FOUND', 'There is nothing here.')
const mask = (account: string) => `${account.split('-')[0]}-••${account.slice(-2)}`

export function createMockServer() {
  const { RUN, CASES, OVERVIEW, FAILURES, COSTS, BANKS, NOTICES, DOCUMENTS, USERS } = structuredClone(sample)
  const suspended = new Set<BankId>()
  const corrections: Correction[] = []
  const startedAt = Date.now()
  let signedInEmail: string | null = null
  let nextId = 100

  /** Moves like the city's clock, but stops before the sample freeze runs out. */
  const cityNow = (): string => {
    const minutes = Math.floor((Date.now() - startedAt) / 1000 / RUN.seconds_per_minute!)
    return new Date(Date.parse(RUN.city_now!) + Math.min(minutes, 7) * 60_000).toISOString()
  }

  const currentUser = (): User => {
    const user = signedInEmail ? USERS[signedInEmail] : undefined
    if (!user) throw new Refusal(401, 'NOT_SIGNED_IN', 'Sign in first.')
    return { ...user, bank_suspended: !!user.bank && suspended.has(user.bank) }
  }
  const member = (): User => {
    const user = currentUser()
    if (user.status !== 'APPROVED') throw new Refusal(403, 'NOT_APPROVED', 'An admin has to approve you first.')
    if (user.bank_suspended) throw new Refusal(403, 'BANK_SUSPENDED', "Your bank's portal is suspended.")
    return user
  }
  const only = (role: User['role']): User => {
    const user = member()
    if (user.role !== role) throw new Refusal(403, 'FORBIDDEN', 'Your account may not do this.')
    return user
  }

  /** The case as this user may see it (docs/api.md, section 8). */
  function viewOf(detail: CaseDetail, user: User): CaseDetail | null {
    const own = ({ bank }: { bank: BankId | null }) => bank === user.bank
    detail = { ...detail, city_now: cityNow(), corrections: corrections.filter((one) => detail.decisions.some((decision) => decision.decision_id === one.decision_id)) }
    if (user.role === 'ADMIN') return detail
    if (!user.bank || !detail.banks_involved.includes(user.bank)) return null
    const scoped: CaseDetail = {
      ...detail,
      view: detail.caller_bank === user.bank ? 'CALLER_BANK' : 'TRAIL_BANK',
      accounts: detail.accounts.map((item) => (own(item) ? item : { ...item, account: mask(item.account), masked: true })),
      freezes: detail.freezes.filter(own),
    }
    if (scoped.view === 'TRAIL_BANK') {
      scoped.decisions = detail.decisions.filter(own)
      scoped.corrections = detail.corrections.filter((one) => scoped.decisions.some((decision) => decision.decision_id === one.decision_id))
      for (const hidden of ['messages', 'summary', 'message_to_caller', 'report_to_bank', 'llm_cost_usd'] as const) delete scoped[hidden]
    }
    return scoped
  }
  const visibleCases = (user: User) =>
    CASES.flatMap((item) => {
      const detail = viewOf(item.detail, user)
      if (!detail) return []
      // A bank on the trail only gets the steps about its own accounts.
      const ownDecisions = detail.decisions.map((decision) => decision.decision_id)
      const steps = detail.view === 'TRAIL_BANK' ? item.steps.filter((step) => step.decision_id && ownDecisions.includes(step.decision_id)) : item.steps
      return [{ ...item, detail, steps }]
    })
  function findCase(caseId: string, user: User) {
    const found = visibleCases(user).find(({ detail }) => detail.case_id === caseId)
    if (!found) throw notFound()
    return found
  }
  const summaryOf = ({ view, city_now, messages, summary, accounts, decisions, corrections, freezes, message_to_caller, report_to_bank, ...rest }: CaseDetail): CaseSummary => rest

  const banks = () =>
    BANKS.map((bank) => ({
      ...bank,
      portal_status: suspended.has(bank.bank) ? 'SUSPENDED' : bank.officers.some((one) => one.status === 'APPROVED') ? 'ACTIVE' : 'NONE',
    }))
  function decideOfficer(officerId: string, status: User['status']) {
    for (const user of Object.values(USERS)) if (user.user_id === officerId) user.status = status
    for (const bank of BANKS) for (const one of bank.officers) if (one.officer_id === officerId) one.status = status
    return banks()
  }

  function route(method: string, url: URL, body: any): MockAnswer {
    const query = (name: string) => url.searchParams.get(name)
    const page = <T>(items: T[]): MockAnswer => {
      const limit = Number(query('limit') ?? 20)
      const offset = Number(query('offset') ?? 0)
      return { status: 200, body: { items: items.slice(offset, offset + limit), total: items.length, limit, offset } }
    }
    const ok = (answer?: unknown): MockAnswer => ({ status: 200, body: answer })
    const [area, id = '', action] = url.pathname.replace('/api/', '').split('/').map(decodeURIComponent)

    switch (`${method} ${area}`) {
      case 'GET auth':
        return ok(currentUser())
      case 'POST auth':
        if (id === 'logout') {
          signedInEmail = null
          return { status: 204 }
        }
        if (id === 'login') {
          if (!USERS[body.email]) throw new Refusal(401, 'WRONG_LOGIN', 'The email or password is wrong.')
          signedInEmail = body.email
          return ok(currentUser())
        }
        if (USERS[body.email]) throw new Refusal(409, 'CONFLICT', 'This email is already used.')
        USERS[body.email] = { user_id: `u-${nextId++}`, name: body.name, role: 'OFFICER', bank: body.bank, status: 'PENDING', bank_suspended: false }
        BANKS.find((bank) => bank.bank === body.bank)?.officers.push({
          officer_id: USERS[body.email]!.user_id, name: body.name, email: body.email, status: 'PENDING', created_at_real: new Date().toISOString(),
        })
        return { status: 201, body: { officer_id: USERS[body.email]!.user_id, status: 'PENDING' } }
      case 'GET admin':
        only('ADMIN')
        if (id === 'banks') return ok({ items: banks() })
        if (id === 'overview') return ok({ ...OVERVIEW, city_now: cityNow() })
        if (id === 'costs') return ok(COSTS)
        if (id === 'failures') return page(FAILURES.filter((one) => !query('type') || one.type === query('type')))
        break
      case 'POST admin': {
        only('ADMIN')
        const target = action ?? ''
        const verb = url.pathname.split('/').at(-1)
        if (id === 'officers') return ok(decideOfficer(target, verb === 'approve' ? 'APPROVED' : 'REJECTED'))
        if (verb === 'suspend') suspended.add(target as BankId)
        else suspended.delete(target as BankId)
        return ok(banks().find((bank) => bank.bank === target))
      }
      case 'GET runs':
        member()
        return page([{ ...RUN, city_now: cityNow() }])
      case 'GET cases': {
        const user = member()
        if (!id) {
          return page(
            visibleCases(user).map(({ detail }) => summaryOf(detail)).filter((one) =>
              (!query('state') || (one.state === 'CLOSED') === (query('state') === 'CLOSED')) &&
              (!query('attention') || one.attention.some((flag) => flag === query('attention'))) &&
              (!query('outcome') || one.outcome === query('outcome')) &&
              (!query('bank') || one.banks_involved.some((bank) => bank === query('bank')))),
          )
        }
        const found = findCase(id, user)
        if (!action) return ok(found.detail)
        if (action === 'timeline') return ok({ items: found.steps.filter((step) => step.seq > Number(query('after') ?? 0)) })
        if (action === 'links') return ok({ items: [], hidden_count: found.detail.linked_cases })
        return ok({
          ...found.map,
          nodes: found.map.nodes.map((node) => (user.role === 'ADMIN' || !node.bank || node.bank === user.bank ? node : { ...node, label: mask(node.label) })),
        })
      }
      case 'POST cases': {
        const decision = findCase(id, only('OFFICER')).detail.decisions.find((one) => one.decision_id === body.decision_id)
        if (!decision) throw new Refusal(400, 'INVALID_VALUE', 'This decision is not part of the case.')
        const saved: Correction = { ...body, correction_id: `correction-${nextId++}`, account: decision.account, created_at_real: new Date().toISOString() }
        corrections.push(saved)
        return { status: 201, body: saved }
      }
      case 'GET freezes':
        return page(visibleCases(member()).flatMap(({ detail }) => detail.freezes).filter((one) => !query('status') || one.status === query('status')))
      case 'GET notices': {
        const { bank } = only('OFFICER')
        return page(NOTICES.filter((notice) => notice.bank === bank))
      }
      case 'POST notices': {
        const user = only('OFFICER')
        const notice: Notice = { ...body, notice_id: `notice-${nextId++}`, bank: user.bank!, updated_by: user.name, updated_at_real: new Date().toISOString() }
        NOTICES.unshift(notice)
        return { status: 201, body: notice }
      }
      case 'PUT notices':
      case 'DELETE notices': {
        const user = only('OFFICER')
        const index = NOTICES.findIndex((notice) => notice.notice_id === id && notice.bank === user.bank)
        if (index < 0) throw notFound()
        if (method === 'DELETE') {
          NOTICES.splice(index, 1)
          return { status: 204 }
        }
        Object.assign(NOTICES[index]!, body, { updated_by: user.name, updated_at_real: new Date().toISOString() })
        return ok(NOTICES[index])
      }
      case 'GET documents': {
        member()
        if (!id) {
          const text = (query('q') ?? '').toLowerCase()
          return page(
            DOCUMENTS.map(({ body: _, ...one }) => one).filter((one) =>
              (!query('issuer') || one.issuer === query('issuer')) &&
              (!query('in_force') || String(one.in_force) === query('in_force')) &&
              `${one.id} ${one.title}`.toLowerCase().includes(text)),
          )
        }
        const found = DOCUMENTS.find((one) => one.id === id)
        if (!found || action) throw notFound()
        return ok(found)
      }
    }
    throw notFound()
  }

  return {
    corrections,
    handle(method: string, url: string, body?: unknown): MockAnswer {
      try {
        return route(method, new URL(url, 'http://mock'), body)
      } catch (cause) {
        if (cause instanceof Refusal) return { status: cause.status, body: { error: cause.code, message: cause.message } }
        throw cause
      }
    },
  }
}
