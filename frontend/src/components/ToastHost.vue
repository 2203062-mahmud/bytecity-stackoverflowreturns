<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import { useToast } from '@/composables/useToast'

const { toasts, dismiss } = useToast()
</script>

<template>
  <div class="toasts" role="status">
    <TransitionGroup name="toast">
      <p v-for="toast in toasts" :key="toast.id">
        <AppIcon name="circle-check" :size="18" /><span>{{ toast.text }}</span>
        <button type="button" class="quiet icon-only" aria-label="Dismiss" @click="dismiss(toast.id)"><AppIcon name="x" /></button>
      </p>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toasts { position: fixed; z-index: 40; right: var(--gutter); bottom: var(--space-24); display: grid; gap: var(--space-8); width: min(26rem, calc(100vw - 2 * var(--gutter))); }
/* Dark in both themes, like the top bar, so it stands out from the page */
p { color-scheme: dark; display: flex; align-items: center; gap: var(--space-12); padding: var(--space-8) var(--space-8) var(--space-8) var(--space-16); background: var(--raised); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-float); }
span { flex: 1; overflow-wrap: anywhere; }
p > .icon { color: var(--success); }
.toast-enter-active, .toast-leave-active { transition: opacity var(--motion), translate var(--motion); }
.toast-enter-from, .toast-leave-to { opacity: 0; translate: 0 8px; }
@media (max-width: 639px) { .toasts { bottom: 4.5rem; } }
</style>
