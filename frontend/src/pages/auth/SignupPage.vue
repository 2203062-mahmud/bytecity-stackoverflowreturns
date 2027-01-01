<script setup lang="ts">
import { reactive } from 'vue'
import { useAction } from '@/composables/useAction'
import { useSession } from '@/composables/useSession'
import { BANK_NAMES, type BankId } from '@/lib/domain'

const { signup } = useSession()
const form = reactive({ name: '', email: '', password: '', bank: '' as BankId | '' })
const ask = useAction(async () => {
  if (form.bank) await signup({ ...form, bank: form.bank })
})
</script>

<template>
  <h1>Ask for access</h1>
  <p class="soft">For fraud officers at a bank. An admin approves each request.</p>
  <form class="form" @submit.prevent="ask.run()">
    <label>
      Your bank
      <select v-model="form.bank" required>
        <option value="" disabled>Choose your bank</option>
        <option v-for="(name, id) in BANK_NAMES" :key="id" :value="id">{{ name }}</option>
      </select>
    </label>
    <label>Your name <input v-model.trim="form.name" autocomplete="name" required /></label>
    <label>Email <input v-model.trim="form.email" type="email" autocomplete="username" required /></label>
    <label>
      Password, at least 10 characters
      <input v-model="form.password" type="password" autocomplete="new-password" minlength="10" required />
    </label>
    <p v-if="ask.error" class="error" role="alert">{{ ask.error.message }}</p>
    <button class="primary" :disabled="ask.busy">Ask for access</button>
  </form>
  <p>Already have an account? <RouterLink to="/login">Sign in</RouterLink></p>
</template>
