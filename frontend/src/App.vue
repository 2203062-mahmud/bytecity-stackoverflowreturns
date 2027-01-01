<script setup lang="ts">
import { useSession } from '@/composables/useSession'

const { startupError } = useSession()
const reloadPage = () => window.location.reload()
</script>

<template>
  <main v-if="startupError" class="auth">
    <h1>Golden Hour isn't available</h1>
    <p>{{ startupError.message }} Cases are still handled while this page is down.</p>
    <button type="button" @click="reloadPage">Try again</button>
  </main>
  <RouterView v-else />
</template>
