<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import StatusText from './StatusText.vue'
import { useCorrection } from '@/composables/useCases'
import { VERDICT, type Verdict } from '@/lib/domain'

const props = defineProps<{ caseId: string; decisionId: string; verdict: Verdict }>()
const emit = defineEmits<{ corrected: [] }>()

const correction = useCorrection(props.caseId)
const verdict = ref<Verdict | ''>('')
const reason = ref('')
const saved = ref(false)
const name = useId()
const options = computed(() => Object.entries(VERDICT).filter(([option]) => option !== props.verdict))
const missing = computed(() => (!verdict.value ? 'Choose what it should have been.' : !reason.value.trim() ? 'Say why, so the AI can learn from it.' : ''))

async function submit() {
  if (!verdict.value || missing.value) return
  saved.value = await correction.run(props.decisionId, verdict.value, reason.value.trim())
  if (saved.value) emit('corrected')
}
</script>

<template>
  <p v-if="saved" role="status"><StatusText :value="{ text: 'Correction saved.', tone: 'good' }" /> The AI will use it in later, similar cases.</p>
  <details v-else>
    <summary>Correct this decision</summary>
    <form @submit.prevent="submit">
      <fieldset :disabled="correction.busy">
        <legend>What should it have been?</legend>
        <label v-for="[option, label] in options" :key="option">
          <input v-model="verdict" type="radio" :name="name" :value="option" required /> {{ label.text }}
        </label>
      </fieldset>
      <div>
        <label :for="`${name}-reason`">Why?</label>
        <textarea :id="`${name}-reason`" v-model="reason" required :disabled="correction.busy" :aria-describedby="`${name}-help`" />
        <p :id="`${name}-help`" class="muted">This helps in later cases. It doesn't change this one, and it never overrides a bank rule.</p>
      </div>
      <p v-if="correction.error" class="problem" role="alert">Your correction wasn't saved. {{ correction.error.message }} Your text is still here, so you can try again.</p>
      <div class="send">
        <button class="primary" :disabled="correction.busy || !!missing">{{ correction.busy ? 'Saving…' : 'Save correction' }}</button>
        <span v-if="missing" class="muted">{{ missing }}</span>
      </div>
    </form>
  </details>
</template>

<style scoped>
form { display: grid; gap: var(--space-16); max-width: 42rem; margin-top: var(--space-16); }
legend, form > div > label { display: block; margin-bottom: var(--space-8); font-weight: 600; }
form > div > .muted { margin-top: var(--space-4); }
fieldset label { display: inline-flex; align-items: center; gap: var(--space-8); min-height: var(--control-height); margin-right: var(--space-24); cursor: pointer; }
.problem { color: var(--critical); }
.send { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-8) var(--space-16); }
</style>
