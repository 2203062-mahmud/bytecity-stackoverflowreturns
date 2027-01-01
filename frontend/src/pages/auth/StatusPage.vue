<script setup lang="ts">
import { computed } from 'vue'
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
    return { title: 'Your request was rejected', text: 'Ask the Golden Hour admin if you think this is a mistake.' }
  }
  if (user.value?.status === 'PENDING') {
    return { title: 'Waiting for approval', text: `An admin has to approve you for ${bank.value}. This page opens the portal by itself.` }
  }
  return { title: `The portal is suspended for ${bank.value}`, text: 'Cases are still handled as usual. Ask the Golden Hour admin to open the portal again.' }
})
</script>

<template>
  <h1>{{ content.title }}</h1>
  <p>{{ content.text }}</p>
  <p v-if="signOut.error" class="error" role="alert">{{ signOut.error.message }}</p>
  <button type="button" :disabled="signOut.busy" @click="signOut.run()">Sign out</button>
</template>
