<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId, useTemplateRef, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import StatusText from './StatusText.vue'
import type { Tone } from '@/lib/domain'

export interface Option {
  value: string
  text: string
  tone?: Tone
  /** A second, quieter line */
  hint?: string
}

/** Our own dropdown, used instead of the browser's. The keyboard works as in a native one: arrows, Home, End, letters, Enter and Escape. */
const props = defineProps<{ label: string; options: Option[]; placeholder?: string; isSet?: boolean; showLabel?: boolean; invalid?: boolean }>()
const value = defineModel<string>({ required: true })

const open = ref(false)
const upward = ref(false)
const active = ref(0)
const root = useTemplateRef<HTMLElement>('root')
const list = useTemplateRef<HTMLElement>('list')
const id = useId()
const chosen = computed(() => props.options.find((option) => option.value === value.value))

function show() {
  active.value = Math.max(0, props.options.findIndex((option) => option.value === value.value))
  const box = root.value!.getBoundingClientRect()
  const below = window.innerHeight - box.bottom
  upward.value = below < 340 && box.top > below
  open.value = true
}
function choose(option: Option | undefined) {
  open.value = false
  if (option && option.value !== value.value) value.value = option.value
}
watch([active, open], async () => {
  await nextTick()
  list.value?.children[active.value]?.scrollIntoView?.({ block: 'nearest' })
})

let typed = ''
let typedAt = 0
function findByLetters(key: string) {
  typed = Date.now() - typedAt > 700 ? key : typed + key
  typedAt = Date.now()
  const match = props.options.findIndex((option) => option.text.toLowerCase().startsWith(typed.toLowerCase()))
  if (match >= 0) active.value = match
}
function onKey(event: KeyboardEvent) {
  const { key } = event
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (key === 'Tab') return void (open.value = false)
  if (!open.value) {
    if (!['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(key)) return
    event.preventDefault()
    return show()
  }
  const last = props.options.length - 1
  if (key === 'ArrowDown') active.value = Math.min(last, active.value + 1)
  else if (key === 'ArrowUp') active.value = Math.max(0, active.value - 1)
  else if (key === 'Home') active.value = 0
  else if (key === 'End') active.value = last
  else if (key === 'Enter' || key === ' ') choose(props.options[active.value])
  else if (key === 'Escape') {
    open.value = false
    event.stopPropagation()
  } else if (key.length === 1) findByLetters(key)
  else return
  event.preventDefault()
}

function onPointerDown(event: PointerEvent) {
  if (!root.value?.contains(event.target as Node)) open.value = false
}
watch(open, (isOpen) => {
  if (isOpen) document.addEventListener('pointerdown', onPointerDown)
  else document.removeEventListener('pointerdown', onPointerDown)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', onPointerDown))
</script>

<template>
  <div ref="root" class="select" :class="{ open, set: isSet }">
    <button
      type="button" role="combobox" aria-haspopup="listbox" :aria-expanded="open" :aria-controls="`${id}-list`" :aria-label="label"
      :aria-activedescendant="open ? `${id}-${active}` : undefined" :aria-invalid="invalid || undefined"
      @click="open ? (open = false) : show()" @keydown="onKey" @blur="open = false"
    >
      <span v-if="showLabel" class="label">{{ label }}</span>
      <span class="value" :class="{ empty: !chosen }">{{ chosen?.text ?? placeholder }}</span>
      <AppIcon class="arrow" name="chevron-down" />
    </button>
    <Transition name="drop">
      <!-- mousedown.prevent keeps the focus on the button, so the keyboard goes on working -->
      <ul v-show="open" :id="`${id}-list`" ref="list" role="listbox" :aria-label="label" :class="{ upward }" @mousedown.prevent>
        <li
          v-for="(option, index) in options" :id="`${id}-${index}`" :key="option.value" role="option"
          :aria-selected="option.value === value" :class="{ active: index === active }" @click="choose(option)" @mousemove="active = index"
        >
          <span class="words">
            <StatusText v-if="option.tone && option.tone !== 'muted'" :value="{ text: option.text, tone: option.tone }" />
            <template v-else>{{ option.text }}</template>
            <span v-if="option.hint" class="hint">{{ option.hint }}</span>
          </span>
          <AppIcon v-if="option.value === value" name="check" />
        </li>
      </ul>
    </Transition>
  </div>
</template>

<style scoped>
.select { position: relative; }
button { width: 100%; justify-content: flex-start; padding-inline: var(--space-12) var(--space-8); border-radius: 8px; font-weight: 400; }
.label { color: var(--muted); }
.value { overflow: hidden; font-weight: 600; text-overflow: ellipsis; }
.value.empty { color: var(--muted); font-weight: 400; }
.arrow { margin-left: auto; color: var(--muted); transition: rotate var(--motion); }
.open .arrow { rotate: 180deg; }
.open > button { border-color: var(--primary); }
.set > button { background: var(--selected); border-color: var(--primary); }
.set .value, .set .arrow { color: var(--primary); }

ul { position: absolute; z-index: 30; top: calc(100% + 6px); left: 0; min-width: 100%; width: max-content; max-width: 20rem; max-height: 22rem; padding: 6px; overflow-y: auto; background: var(--raised); border: 1px solid var(--border); border-radius: 10px; box-shadow: 0 12px 32px var(--shadow); font-size: var(--size-data); }
ul.upward { top: auto; bottom: calc(100% + 6px); }
li { display: flex; align-items: center; gap: var(--space-16); min-height: 2.5rem; padding: var(--space-4) var(--space-12); border-radius: 6px; cursor: pointer; }
li.active { background: var(--hover); }
li[aria-selected='true'] { background: var(--selected); font-weight: 600; }
li.active[aria-selected='true'] { box-shadow: inset 0 0 0 1px var(--primary); }
li > .icon { color: var(--primary); }
.words { flex: 1; display: grid; }
.hint { color: var(--muted); font-size: var(--size-small); font-weight: 400; }
.drop-enter-active, .drop-leave-active { transition: opacity var(--motion), translate var(--motion); }
.drop-enter-from, .drop-leave-to { opacity: 0; translate: 0 -6px; }
/* Two filters share a row on a phone. A chosen one needs the room for its value. */
@media (max-width: 639px) { .set .label { display: none; } }
</style>
