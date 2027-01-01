<script setup lang="ts">
import { computed } from 'vue'
import FormError from '@/components/FormError.vue'
import StatusText from '@/components/StatusText.vue'
import { useAction } from '@/composables/useAction'
import { POLL, useResource } from '@/composables/useResource'
import { useSession } from '@/composables/useSession'
import { BANK_NAMES } from '@/lib/domain'

const { user, reload, logout } = useSession()
const signOut = useAction(logout)
// Keep asking, so the portal opens by itself as soon as an admin approves.
useResource(reload, { pollMs: POLL.calm })

const bank = computed(() => (user.value?.bank ? BANK_NAMES[user.value.bank] : 'your bank'))
const content = computed(() => {
  if (user.value?.status === 'REJECTED') {
    return { title: 'Your request was rejected', text: 'Ask the Golden Hour admin if you think this is a mistake.', opensItself: false }
  }
  if (user.value?.status === 'PENDING') {
    return { title: 'Waiting for approval', text: `An admin has to approve you for ${bank.value}.`, opensItself: true }
  }
  return { title: `The portal is suspended for ${bank.value}`, text: 'Cases are still handled as usual. Ask the Golden Hour admin to open the portal again.', opensItself: true }
})
</script>

<template>
  <hgroup>
    <h1>{{ content.title }}</h1>
    <p>{{ content.text }}</p>
  </hgroup>
  <p v-if="content.opensItself"><StatusText :value="{ text: 'Keep this page open. The portal opens by itself.', tone: 'info' }" /></p>
  <FormError v-if="signOut.error">You're still signed in. {{ signOut.error.message }}</FormError>
  <p class="who">
    <span class="muted">Signed in as {{ user?.name }}</span>
    <button type="button" :disabled="signOut.busy" @click="signOut.run()">{{ signOut.busy ? 'Signing out…' : 'Sign out' }}</button>
  </p>
</template>

<style scoped>
p > :deep(.status) { white-space: normal; }
.who { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-8) var(--space-16); padding-top: var(--space-24); border-top: 1px solid var(--border); overflow-wrap: anywhere; }
</style>
