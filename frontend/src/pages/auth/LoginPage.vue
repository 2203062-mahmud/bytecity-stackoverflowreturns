<script setup lang="ts">
import { reactive } from 'vue'
import { useAction } from '@/composables/useAction'
import { useSession } from '@/composables/useSession'

const { login } = useSession()
const form = reactive({ email: '', password: '' })
const signIn = useAction(() => login({ ...form }))
</script>

<template>
  <h1>Sign in</h1>
  <form class="form" @submit.prevent="signIn.run()">
    <label>Email <input v-model.trim="form.email" type="email" autocomplete="username" required /></label>
    <label>Password <input v-model="form.password" type="password" autocomplete="current-password" required /></label>
    <p v-if="signIn.error" class="error" role="alert">{{ signIn.error.message }}</p>
    <button class="primary" :disabled="signIn.busy">Sign in</button>
  </form>
  <p>Work at a bank? <RouterLink to="/signup">Ask for access</RouterLink></p>
</template>
