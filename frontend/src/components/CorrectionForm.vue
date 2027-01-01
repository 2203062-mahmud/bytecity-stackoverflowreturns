<script setup lang="ts">
import { ref } from 'vue'
import { useCorrection } from '@/composables/useCases'
import { VERDICT, type Verdict } from '@/lib/domain'

const props = defineProps<{ caseId: string; decisionId: string; verdict: Verdict }>()
const emit = defineEmits<{ corrected: [] }>()

const correction = useCorrection(props.caseId)
const verdict = ref<Verdict | ''>('')
const reason = ref('')
const saved = ref(false)

async function submit() {
  if (!verdict.value) return
  saved.value = await correction.run(props.decisionId, verdict.value, reason.value.trim())
  if (saved.value) emit('corrected')
}
</script>

<template>
  <p v-if="saved" role="status">Correction saved. The AI will use it in later, similar cases.</p>
  <details v-else>
    <summary>This decision is wrong</summary>
    <form class="form" style="margin-top: 0.75rem" @submit.prevent="submit">
      <label>
        What should it have been?
        <select v-model="verdict" required>
          <option value="" disabled>Choose one</option>
          <template v-for="(label, option) in VERDICT" :key="option">
            <option v-if="option !== props.verdict" :value="option">{{ label.text }}</option>
          </template>
        </select>
      </label>
      <label>Why? <textarea v-model="reason" required /></label>
      <p class="soft">This helps in later cases. It doesn't change this one, and it never overrides a bank rule.</p>
      <p v-if="correction.error" class="error" role="alert">{{ correction.error.message }}</p>
      <div><button class="primary" :disabled="correction.busy || !reason.trim()">Save correction</button></div>
    </form>
  </details>
</template>
