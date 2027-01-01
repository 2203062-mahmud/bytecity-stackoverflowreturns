import { readonly, shallowRef } from 'vue'
import { api } from '@/lib/api'
import { onAccessLost, toApiError, type ApiError } from '@/lib/http'
import type { Credentials, SignupRequest, User } from '@/lib/types'

// Shared by the whole app: there is one signed-in user. The router watches it and moves the user
// whenever it changes, so signing in, signing out and being suspended all work the same way.
const user = shallowRef<User | null>(null)
const startupError = shallowRef<ApiError | null>(null)
let firstLoad: Promise<void> | null = null

async function reload(): Promise<void> {
  try {
    user.value = await api.auth.me()
    startupError.value = null
  } catch (cause) {
    const error = toApiError(cause)
    if (error.status === 401) user.value = null
    else if (!user.value) startupError.value = error
  }
}

onAccessLost((error) => {
  if (error.code === 'NOT_SIGNED_IN') user.value = null
  else void reload()
})

export function useSession() {
  return {
    user: readonly(user),
    startupError: readonly(startupError),
    reload,
    /** Finds out once, when the app opens, whether somebody is already signed in. */
    ensureLoaded: () => (firstLoad ??= reload()),
    async login(credentials: Credentials) {
      user.value = await api.auth.login(credentials)
    },
    async signup(request: SignupRequest) {
      await api.auth.signup(request)
      user.value = await api.auth.login({ email: request.email, password: request.password })
    },
    async logout() {
      await api.auth.logout()
      user.value = null
    },
  }
}
