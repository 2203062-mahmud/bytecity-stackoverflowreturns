<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import FormError from './FormError.vue'
import MenuButton from './MenuButton.vue'
import ThemeChoice from './ThemeChoice.vue'
import { useAction } from '@/composables/useAction'
import { usePanel } from '@/composables/usePanel'
import { useSession } from '@/composables/useSession'

/** Who is signed in, with the theme and the way out. `small` shows only the initials. */
defineProps<{ small?: boolean }>()
const { isAdmin, title } = usePanel()
const session = useSession()
const signOut = useAction(session.logout)

const name = computed(() => session.user.value?.name ?? '')
const role = computed(() => (isAdmin.value ? 'Admin' : `Officer, ${title.value}`))
const initials = computed(() => name.value.split(/\s+/).slice(0, 2).map((word) => word.charAt(0).toUpperCase()).join(''))
</script>

<template>
  <MenuButton class="account" :class="{ small }" label="Your account">
    <template #button>
      <span class="initials" aria-hidden="true">{{ initials }}</span>
      <template v-if="!small">
        <span class="person"><strong>{{ name }}</strong><span class="muted">{{ role }}</span></span>
        <AppIcon class="muted" name="chevrons-up-down" />
      </template>
    </template>
    <div v-if="small" class="part person"><strong>{{ name }}</strong><span class="muted">{{ role }}</span></div>
    <div class="part"><ThemeChoice /></div>
    <div class="part">
      <button type="button" class="out" :disabled="signOut.busy" @click="signOut.run()">{{ signOut.busy ? 'Signing out…' : 'Sign out' }}</button>
      <FormError v-if="signOut.error">You're still signed in. {{ signOut.error.message }}</FormError>
    </div>
  </MenuButton>
</template>

<style scoped>
.account > :deep(button) { width: 100%; height: 3.5rem; padding: var(--space-8); gap: var(--space-12); background: none; border-color: transparent; border-radius: var(--radius-float); font-weight: 400; text-align: left; }
.account > :deep(button:hover), .account > :deep(button[aria-expanded='true']) { background: var(--bar-hover); }
.account.small > :deep(button) { width: 3rem; height: 3rem; padding: 0; }
.initials { flex: none; display: grid; place-items: center; width: 2.25rem; height: 2.25rem; background: var(--bar-current); border-radius: 50%; color: var(--text); font-size: var(--size-small); font-weight: 600; }
.person { flex: 1; display: grid; line-height: 1.35; }
.person > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.person > .muted { font-size: var(--size-small); }
.part { padding: var(--space-12) var(--space-16); }
.part + .part { border-top: 1px solid var(--border); }
.part :deep(.choices) { display: grid; grid-template-columns: repeat(3, 1fr); }
.out { width: 100%; }
.part :deep(.form-error) { margin-top: var(--space-8); }
</style>
