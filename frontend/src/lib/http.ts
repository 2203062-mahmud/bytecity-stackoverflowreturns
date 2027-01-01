/** One place for every request: query strings, timeouts and errors. */

export type Query = Record<string, string | number | boolean | null | undefined>

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly field: string | undefined

  constructor(status: number, code: string, message: string, field?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.field = field
  }

  /** Asking again won't help: the request itself is refused. */
  get isFinal(): boolean {
    return this.status >= 400 && this.status < 500 && this.status !== 429
  }
}

const TIMEOUT_MS = 10_000
const ACCESS_LOST = new Set(['NOT_SIGNED_IN', 'NOT_APPROVED', 'BANK_SUSPENDED'])

let accessLostHandler: (error: ApiError) => void = () => {}

/** Called when any request shows that the user was signed out, suspended or not approved. */
export function onAccessLost(handler: (error: ApiError) => void): void {
  accessLostHandler = handler
}

export function toQueryString(query: Query = {}): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  const text = params.toString()
  return text && `?${text}`
}

export function toApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause
  if (cause instanceof DOMException && cause.name === 'TimeoutError') {
    return new ApiError(0, 'TIMEOUT', 'The service took too long to answer.')
  }
  if (cause instanceof TypeError) return new ApiError(0, 'NETWORK', "Can't reach the service.")
  console.error(cause)
  return new ApiError(0, 'UNEXPECTED', 'Something went wrong on this page.')
}

interface RequestOptions {
  query?: Query
  body?: unknown
  signal?: AbortSignal
}

export async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const { query, body, signal } = options
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  const hasBody = body !== undefined

  const response = await fetch(path + toQueryString(query), {
    method,
    credentials: 'same-origin',
    headers: { Accept: 'application/json', ...(hasBody && { 'Content-Type': 'application/json' }) },
    body: hasBody ? JSON.stringify(body) : undefined,
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  const text = await response.text()

  if (!response.ok) {
    const error = readError(response.status, text)
    if (ACCESS_LOST.has(error.code)) accessLostHandler(error)
    throw error
  }
  if (!text) return undefined as T
  try {
    return JSON.parse(text) as T
  } catch {
    throw new ApiError(response.status, 'BAD_RESPONSE', "The service sent an answer this page can't read.")
  }
}

function readError(status: number, text: string): ApiError {
  try {
    const { error, message, field } = JSON.parse(text)
    if (typeof error === 'string') return new ApiError(status, error, message ?? error, field)
  } catch {
    // Not our error shape: for example, a proxy's HTML page while the backend restarts.
  }
  return new ApiError(status, 'SERVER_ERROR', `The service answered with an error (${status}).`)
}
