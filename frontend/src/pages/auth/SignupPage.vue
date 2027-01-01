<script setup lang="ts">
import { reactive } from 'vue'
import FormError from '@/components/FormError.vue'
import { useAction } from '@/composables/useAction'
import { useSession } from '@/composables/useSession'
import { BANK_NAMES, type BankId } from '@/lib/domain'

const { signup } = useSession()
const form = reactive({ name: '', email: '', password: '', bank: '' as BankId | '' })
const ask = useAction(async () => {
  if (form.bank) await signup({ ...form, bank: form.bank })
})
const isWrong = (field: string) => ask.error?.field === field || undefined
</script>

<template>
  <hgroup>
    <h1>Ask for access</h1>
    <p>For fraud officers at a bank. An admin approves each request, and then the portal opens.</p>
  </hgroup>
  <form @submit.prevent="ask.run()">
    <label class="field">
      Your bank
      <select v-model="form.bank" required :aria-invalid="isWrong('bank')">
        <option value="" disabled>Choose your bank</option>
        <option v-for="(name, id) in BANK_NAMES" :key="id" :value="id">{{ name }}</option>
      </select>
    </label>
    <label class="field">Your name <input v-model.trim="form.name" autocomplete="name" required :aria-invalid="isWrong('name')" /></label>
    <label class="field">Email <input v-model.trim="form.email" type="email" autocomplete="username" required :aria-invalid="isWrong('email')" /></label>
    <label class="field">
      Password
      <input v-model="form.password" type="password" autocomplete="new-password" minlength="10" required :aria-invalid="isWrong('password')" />
      <small>At least 10 characters</small>
    </label>
    <FormError v-if="ask.error">{{ ask.error.message }}</FormError>
    <button class="primary" :disabled="ask.busy">{{ ask.busy ? 'Sending…' : 'Send request' }}</button>
  </form>
  <p class="muted">Already have an account? <RouterLink to="/login">Sign in</RouterLink></p>
</template>
