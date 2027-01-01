<script setup lang="ts">
import { reactive, ref } from 'vue'
import FormError from '@/components/FormError.vue'
import SelectMenu from '@/components/SelectMenu.vue'
import { useAction } from '@/composables/useAction'
import { useSession } from '@/composables/useSession'
import { BANK_NAMES, type BankId } from '@/lib/domain'

const { signup } = useSession()
const form = reactive({ name: '', email: '', password: '', bank: '' as BankId | '' })
const ask = useAction(async () => {
  if (form.bank) await signup({ ...form, bank: form.bank })
})
const banks = Object.entries(BANK_NAMES).map(([value, text]) => ({ value, text }))
const isBankMissing = ref(false)
function chooseBank(bank: string) {
  form.bank = bank as BankId
  isBankMissing.value = false
}
function submit() {
  isBankMissing.value = !form.bank
  if (form.bank) void ask.run()
}
const isWrong = (field: string) => ask.error?.field === field || undefined
</script>

<template>
  <hgroup>
    <h1>Ask for access</h1>
    <p>For fraud officers at a bank. An admin approves each request, and then the portal opens.</p>
  </hgroup>
  <form @submit.prevent="submit">
    <div class="field">
      Your bank
      <SelectMenu label="Your bank" placeholder="Choose your bank" :options="banks" :invalid="isBankMissing || isWrong('bank')" :model-value="form.bank" @update:model-value="chooseBank" />
      <small v-if="isBankMissing" class="problem" role="alert">Choose your bank first</small>
    </div>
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

<style scoped>
.field > .problem { color: var(--critical); }
</style>
