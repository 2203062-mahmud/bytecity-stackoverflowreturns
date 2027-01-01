import { afterEach, describe, expect, it, vi } from 'vitest'
import { redirectFor } from '@/lib/access'
import { OUTCOME, labelOf } from '@/lib/domain'
import { dateOnly, dateTime, taka } from '@/lib/format'
import { ApiError, onAccessLost, request, toApiError, toQueryString } from '@/lib/http'
import { mergeSteps, resumeAfter } from '@/lib/timeline'
import type { TimelineStep, User } from '@/lib/types'

const officer: User = { user_id: 'u', name: 'N', role: 'OFFICER', bank: 'NEON', status: 'APPROVED', bank_suspended: false }
const admin: User = { ...officer, role: 'ADMIN', bank: null }

describe('access', () => {
  it.each([
    ['a signed-out visitor to sign in', 'bank', null, '/login'],
    ['a pending officer to the status page', 'bank', { ...officer, status: 'PENDING' }, '/status'],
    ['a suspended officer to the status page', 'bank', { ...officer, bank_suspended: true }, '/status'],
    ['an officer out of the admin panel', 'admin', officer, '/bank'],
    ['an admin out of the bank portal', 'bank', admin, '/admin'],
    ['an approved officer off the status page', 'waiting', officer, '/bank'],
    ['a signed-in user off the sign-in page', 'guest', admin, '/admin'],
  ] as const)('sends %s', (_, access, user, expected) => {
    expect(redirectFor(access, user)).toBe(expected)
  })

  it('stays on pages the user may open', () => {
    expect(redirectFor('bank', officer)).toBeNull()
    expect(redirectFor('guest', null)).toBeNull()
  })

  it('returns to the wanted page after sign-in, but only inside the own panel', () => {
    expect(redirectFor('guest', officer, '/bank/cases/1')).toBe('/bank/cases/1')
    for (const next of ['/admin/banks', '//evil.example', 'https://evil.example', ['/bank/x']]) {
      expect(redirectFor('guest', officer, next)).toBe('/bank')
    }
  })
})

describe('formatting', () => {
  it('shows city time whatever the computer is set to', () => {
    expect(dateTime('2027-01-01T17:10:00Z')).toMatch(/^1 Jan, 11:10\sPM$/)
    expect(dateOnly('2027-01-08')).toBe('8 Jan')
  })
  it('shows money and missing values', () => {
    expect(taka(85000)).toBe('85,000 Tk')
    expect(dateTime(null)).toBe('–')
  })
  it('shows an unknown value as text', () => {
    expect(labelOf(OUTCOME, 'SOMETHING_NEW').text).toBe('Something new')
    expect(labelOf(OUTCOME, 'constructor').text).toBe('Constructor')
  })
})

describe('timeline', () => {
  const step = (seq: number, status: TimelineStep['status']) => ({ seq, status }) as TimelineStep
  it('asks again for unfinished steps, because their result arrives under the same number', () => {
    expect(resumeAfter([])).toBe(0)
    expect(resumeAfter([step(1, 'DONE'), step(2, 'DONE')])).toBe(2)
    expect(resumeAfter([step(1, 'DONE'), step(2, 'PENDING'), step(3, 'DONE')])).toBe(1)
    expect(resumeAfter([step(1, 'UNKNOWN'), step(2, 'DONE')])).toBe(0)
  })
  it('replaces a step that changed', () => {
    const merged = mergeSteps([step(1, 'DONE'), step(2, 'PENDING')], [step(3, 'DONE'), step(2, 'DONE')])
    expect(merged.map(({ seq, status }) => `${seq} ${status}`)).toEqual(['1 DONE', '2 DONE', '3 DONE'])
  })
})

describe('http', () => {
  afterEach(() => vi.unstubAllGlobals())
  const answer = (status: number, body: string) =>
    vi.stubGlobal('fetch', vi.fn(async () => new Response(status === 204 ? null : body, { status })))

  it('leaves out empty filters', () => {
    expect(toQueryString({ a: 'x y', b: '', c: null, d: undefined, e: 0 })).toBe('?a=x+y&e=0')
    expect(toQueryString({})).toBe('')
  })
  it('reads our error shape', async () => {
    answer(400, '{"error":"INVALID_VALUE","message":"Bad bank.","field":"bank"}')
    await expect(request('GET', '/api/x')).rejects.toMatchObject({ status: 400, code: 'INVALID_VALUE', field: 'bank' })
  })
  it('survives pages that are not JSON', async () => {
    answer(502, '<html>Bad gateway</html>')
    await expect(request('GET', '/api/x')).rejects.toMatchObject({ status: 502, code: 'SERVER_ERROR', isFinal: false })
    answer(200, '<!doctype html>')
    await expect(request('GET', '/api/x')).rejects.toMatchObject({ code: 'BAD_RESPONSE' })
  })
  it('accepts an empty answer', async () => {
    answer(204, '')
    await expect(request('DELETE', '/api/x')).resolves.toBeUndefined()
  })
  it('reports lost access, but not a wrong password', async () => {
    const lost = vi.fn()
    onAccessLost(lost)
    answer(401, '{"error":"WRONG_LOGIN","message":"Wrong."}')
    await expect(request('POST', '/api/x')).rejects.toBeInstanceOf(ApiError)
    expect(lost).not.toHaveBeenCalled()
    answer(403, '{"error":"BANK_SUSPENDED","message":"Closed."}')
    await expect(request('GET', '/api/x')).rejects.toBeInstanceOf(ApiError)
    expect(lost).toHaveBeenCalledOnce()
  })
  it('explains network trouble and timeouts', () => {
    expect(toApiError(new TypeError('Failed to fetch')).code).toBe('NETWORK')
    expect(toApiError(new DOMException('', 'TimeoutError')).code).toBe('TIMEOUT')
  })
})
