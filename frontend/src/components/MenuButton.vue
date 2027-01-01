<script setup lang="ts">
import { onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import { useRoute } from 'vue-router'

/** A button that opens a small panel. It closes on Escape, on a click outside, and when the page changes. */
defineProps<{ label: string }>()
const open = ref(false)
const root = useTemplateRef<HTMLElement>('root')
const button = useTemplateRef<HTMLButtonElement>('button')
const route = useRoute()

const isOutside = (target: EventTarget | null) => target instanceof Node && !root.value?.contains(target)
function onPointerDown(event: PointerEvent) {
  if (isOutside(event.target)) open.value = false
}
function onEscape() {
  if (!open.value) return
  open.value = false
  button.value?.focus()
}
watch(open, (isOpen) => {
  if (isOpen) document.addEventListener('pointerdown', onPointerDown)
  else document.removeEventListener('pointerdown', onPointerDown)
})
watch(() => route.fullPath, () => (open.value = false))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onPointerDown))
</script>

<template>
  <div ref="root" class="menu" @keydown.esc="onEscape" @focusout="isOutside($event.relatedTarget) && (open = false)">
    <button ref="button" type="button" :aria-expanded="open" @click="open = !open">
      <slot name="button" /><span class="unseen">{{ label }}</span>
    </button>
    <Transition name="float">
      <div v-if="open" class="float" role="group" :aria-label="label"><slot /></div>
    </Transition>
  </div>
</template>

<style scoped>
.menu { position: relative; }
.float {
  position: absolute; z-index: 20; top: calc(100% + var(--space-8)); right: 0; width: max-content; min-width: 15rem; max-width: calc(100vw - 2 * var(--gutter));
  background: var(--raised); border: 1px solid var(--border); border-radius: var(--radius-float); box-shadow: 0 8px 24px var(--shadow);
}
.float-enter-active, .float-leave-active { transition: opacity var(--motion), translate var(--motion); }
.float-enter-from, .float-leave-to { opacity: 0; translate: 0 -4px; }
</style>
