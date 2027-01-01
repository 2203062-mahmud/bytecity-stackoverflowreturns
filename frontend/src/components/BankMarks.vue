<script setup lang="ts">
import { computed } from 'vue'
import { BANK_MARKS, BANK_NAMES, type BankId } from '@/lib/domain'

/** Banks as small round marks. One bank also gets its name; for more, the names are in the tooltip and for screen readers. */
const props = defineProps<{ banks: BankId[] }>()
const names = computed(() => props.banks.map((bank) => BANK_NAMES[bank]).join(', '))
</script>

<template>
  <span class="banks" :title="banks.length > 1 ? names : undefined">
    <span class="marks" aria-hidden="true"><i v-for="bank in banks" :key="bank">{{ BANK_MARKS[bank] }}</i></span>
    <span :class="{ unseen: banks.length > 1 }">{{ names }}</span>
  </span>
</template>

<style scoped>
.banks { display: inline-flex; white-space: nowrap; align-items: center; gap: var(--space-8); }
.marks { display: inline-flex; }
i { flex: none; display: grid; place-items: center; width: 2rem; height: 2rem; background: color-mix(in srgb, var(--primary) 13%, var(--surface)); border: 2px solid var(--surface); border-radius: 50%; color: color-mix(in srgb, var(--primary) 75%, var(--text)); font-size: 0.6875rem; font-style: normal; font-weight: 600; }
i + i { margin-left: -7px; }
</style>
