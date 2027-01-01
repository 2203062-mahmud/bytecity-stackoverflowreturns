<script setup lang="ts">
import { reactive } from 'vue'
import FormError from '@/components/FormError.vue'
import { useAction } from '@/composables/useAction'
import { useSession } from '@/composables/useSession'

const { login } = useSession()
const form = reactive({ email: '', password: '' })
const signIn = useAction(() => login({ ...form }))
</script>

<template>
  <hgroup>
    <h1>Golden Hour</h1>
    <p>Stops stolen money between Byte City's banks before it becomes cash.</p>
  </hgroup>
  <form @submit.prevent="signIn.run()">
    <label class="field">Email <input v-model.trim="form.email" type="email" autocomplete="username" required /></label>
    <label class="field">Password <input v-model="form.password" type="password" autocomplete="current-password" required /></label>
    <FormError v-if="signIn.error">{{ signIn.error.message }}</FormError>
    <button class="primary" :disabled="signIn.busy">{{ signIn.busy ? 'Signing in…' : 'Sign in' }}</button>
  </form>
  <p class="muted">Work at a bank? <RouterLink to="/signup">Ask for access</RouterLink></p>
</template>
