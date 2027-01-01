<script setup lang="ts">
import ToastHost from '@/components/ToastHost.vue'
import { useSession } from '@/composables/useSession'
import FrontDoor from '@/layouts/FrontDoor.vue'

const { startupError } = useSession()
const reloadPage = () => window.location.reload()
</script>

<template>
  <FrontDoor v-if="startupError">
    <hgroup>
      <h1>Golden Hour isn't available</h1>
      <p>{{ startupError.message }} Cases are still handled while this page is down.</p>
    </hgroup>
    <button type="button" class="primary" @click="reloadPage">Try again</button>
  </FrontDoor>
  <RouterView v-else />
  <ToastHost />
</template>
