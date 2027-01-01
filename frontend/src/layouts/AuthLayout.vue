<script setup lang="ts">
import ThemeButton from '@/components/ThemeButton.vue'
</script>

<template>
  <main class="auth">
    <div class="row spread">
      <p class="soft">Golden Hour</p>
      <ThemeButton />
    </div>
    <RouterView />
  </main>
</template>
