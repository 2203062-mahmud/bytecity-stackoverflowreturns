<script setup lang="ts">
import AppIcon from './AppIcon.vue'
</script>

<template>
  <p class="form-error" role="alert"><AppIcon name="circle-alert" /><span><slot /></span></p>
</template>

<style scoped>
.form-error { display: flex; gap: var(--space-8); color: var(--critical); }
.icon { margin-top: 0.2em; }
</style>
