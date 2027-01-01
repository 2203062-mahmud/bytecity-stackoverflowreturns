<script setup lang="ts">
import { onMounted, useId, useTemplateRef, watch } from 'vue'
import AppIcon from './AppIcon.vue'

/**
 * A window above the page. The browser's own dialog element keeps the keyboard inside it, closes it on Escape and
 * gives the focus back afterwards. On a phone it slides up from the bottom edge.
 */
const props = defineProps<{ title: string; busy?: boolean }>()
const open = defineModel<boolean>('open', { required: true })
const dialog = useTemplateRef<HTMLDialogElement>('dialog')
const titleId = useId()

function show() {
  if (open.value) dialog.value?.showModal()
  else dialog.value?.close()
}
watch(open, show, { flush: 'post' })
onMounted(() => open.value && show())
function close() {
  if (!props.busy) open.value = false
}
</script>

<template>
  <dialog ref="dialog" :aria-labelledby="titleId" @cancel.prevent="close" @click.self="close">
    <div v-if="open" class="window">
      <header>
        <h2 :id="titleId">{{ title }}</h2>
        <button type="button" class="quiet icon-only" aria-label="Close" :disabled="busy" @click="close"><AppIcon name="x" :size="20" /></button>
      </header>
      <slot />
    </div>
  </dialog>
</template>

<style scoped>
dialog { width: min(32rem, calc(100vw - 2 * var(--gutter))); max-height: min(44rem, calc(100dvh - 4rem)); padding: 0; overflow: auto; background: var(--raised); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-float); box-shadow: 0 24px 64px var(--shadow); transition: opacity var(--motion), translate var(--motion); }
dialog::backdrop { background: var(--scrim); }
@starting-style { dialog[open] { opacity: 0; translate: 0 12px; } }
.window { display: grid; gap: var(--space-16); padding: var(--space-24); }
header { display: flex; align-items: start; justify-content: space-between; gap: var(--space-16); }
h2 { padding-top: 2px; font-size: var(--size-title); line-height: 1.3; overflow-wrap: anywhere; }
header > button { margin: -4px -8px 0 0; }
@media (max-width: 639px) {
  dialog { width: 100%; max-width: 100%; margin: auto 0 0; border-width: 1px 0 0; border-radius: var(--radius-float) var(--radius-float) 0 0; }
}
</style>
