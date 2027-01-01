<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import type { IconName } from '@/assets/icons'
import { labelOf, type Label, type Tone } from '@/lib/domain'

/** A status in words. Colour never carries the meaning alone: each coloured tone also has its own icon. */
const props = defineProps<{ labels?: Record<string, Label>; value: string | Label; chip?: boolean }>()
const ICON_OF: Partial<Record<Tone, IconName>> = { good: 'circle-check', warn: 'triangle-alert', bad: 'circle-alert', soon: 'clock' }

const label = computed(() => (typeof props.value === 'string' ? labelOf(props.labels ?? {}, props.value) : props.value))
const icon = computed(() => ICON_OF[label.value.tone])
</script>

<template>
  <span class="status" :class="[label.tone, { chip }]"><AppIcon v-if="icon" :name="icon" :size="16" />{{ label.text }}</span>
</template>

<style scoped>
/* The words sit on the same line as the text around them, and the icon centres on the words. */
.status { display: inline-flex; align-items: baseline; gap: var(--space-4); white-space: nowrap; }
.icon { align-self: center; }
.good { color: var(--success); }
.warn { color: var(--warning); }
.bad { color: var(--critical); }
/* Work in progress: a dot, because blue words would look like a link. */
.info::before { content: ''; align-self: center; width: 6px; height: 6px; margin-right: 2px; border-radius: 50%; background: var(--info); }
.muted { color: var(--muted); }
.soon { color: var(--accent); font-weight: 600; }
/* On a tint of its own colour, for the state of a table row. The words get darker to stay readable on it. */
.chip { --tone: var(--muted); padding: 3px 10px; background: color-mix(in srgb, var(--tone) 12%, transparent); border-radius: var(--radius-float); color: color-mix(in srgb, var(--tone) 72%, var(--text)); font-size: var(--size-small); font-weight: 600; }
.chip.good { --tone: var(--success); }
.chip.warn { --tone: var(--warning); }
.chip.bad { --tone: var(--critical); }
.chip.info { --tone: var(--info); }
.chip.soon { --tone: var(--accent); }
</style>
