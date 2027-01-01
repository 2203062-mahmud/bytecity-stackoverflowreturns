<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import PendingOfficers from '@/components/PendingOfficers.vue'
import RunPicker from '@/components/RunPicker.vue'
import ThemeButton from '@/components/ThemeButton.vue'
import { useAction } from '@/composables/useAction'
import { usePanel } from '@/composables/usePanel'
import { useSession } from '@/composables/useSession'

const ADMIN_LINKS = [
  { to: '/admin', text: 'Overview' },
  { to: '/admin/banks', text: 'Banks' },
  { to: '/admin/cases', text: 'Cases' },
  { to: '/admin/freezes', text: 'Freezes' },
  { to: '/admin/failures', text: 'Failures' },
  { to: '/admin/costs', text: 'AI cost' },
  { to: '/admin/documents', text: 'Bank documents' },
]
const BANK_LINKS = [
  { to: '/bank/cases', text: 'Cases' },
  { to: '/bank/freezes', text: 'Freezes' },
  { to: '/bank/notices', text: 'Notices' },
  { to: '/bank/documents', text: 'Bank documents' },
]

const route = useRoute()
const { isAdmin, title } = usePanel()
const session = useSession()
const signOut = useAction(session.logout)

const links = computed(() => (isAdmin.value ? ADMIN_LINKS : BANK_LINKS))
const isCurrent = (to: string) => route.path === to || (to !== '/admin' && route.path.startsWith(`${to}/`))
</script>

<template>
  <div class="panel">
    <header>
      <p class="soft">Golden Hour</p>
      <strong>{{ title }}</strong>
      <nav aria-label="Main">
        <ul>
          <li v-for="link in links" :key="link.to">
            <RouterLink
              :to="link.to"
              :class="{ current: isCurrent(link.to) }"
              :aria-current="isCurrent(link.to) ? 'page' : undefined"
            >
              {{ link.text }}
              <PendingOfficers v-if="link.to === '/admin/banks'" />
            </RouterLink>
          </li>
        </ul>
      </nav>
      <div class="stack">
        <RunPicker />
        <div>
          <p class="soft">{{ session.user.value?.name }}</p>
          <div class="row">
            <button type="button" :disabled="signOut.busy" @click="signOut.run()">Sign out</button>
            <ThemeButton />
          </div>
          <p v-if="signOut.error" class="error" role="alert">{{ signOut.error.message }}</p>
        </div>
      </div>
    </header>
    <main>
      <!-- Keyed by path, so opening another case starts a fresh page instead of reusing the old one. -->
      <RouterView v-slot="{ Component }">
        <component :is="Component" :key="route.path" />
      </RouterView>
    </main>
  </div>
</template>
