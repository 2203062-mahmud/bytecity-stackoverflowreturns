<script setup lang="ts">
import CorrectionForm from './CorrectionForm.vue'
import StatusText from './StatusText.vue'
import { usePanel } from '@/composables/usePanel'
import { BANK_NAMES, CONFIDENCE, DECIDED_BY, VERDICT, humanise, labelOf } from '@/lib/domain'
import { dateTime } from '@/lib/format'
import { plainWords } from '@/lib/plainWords'
import type { Correction, Decision } from '@/lib/types'

defineProps<{ caseId: string; decision: Decision; corrections: Correction[] }>()
defineEmits<{ corrected: [] }>()
const { isAdmin, documentPath } = usePanel()
</script>

<template>
  <article>
    <header>
      <h3>{{ humanise(decision.type) }}<template v-if="decision.account">: {{ decision.account }}</template><template v-if="decision.bank">, {{ BANK_NAMES[decision.bank] }}</template></h3>
      <StatusText class="verdict" :labels="VERDICT" :value="decision.verdict" />
      <p class="muted">{{ labelOf(CONFIDENCE, decision.confidence).text }}. {{ labelOf(DECIDED_BY, decision.decided_by).text }}.</p>
    </header>
    <p class="reading">{{ plainWords(decision.reason) }}</p>

    <dl>
      <div v-if="decision.signals.length">
        <dt>Signals</dt>
        <dd>
          <ul>
            <li v-for="(signal, index) in decision.signals" :key="index">
              {{ humanise(signal.name) }}: {{ signal.detail }} <span class="muted">({{ humanise(signal.direction).toLowerCase() }})</span>
            </li>
          </ul>
        </dd>
      </div>
      <div v-if="decision.innocent_explanation"><dt>Innocent explanation</dt><dd>{{ decision.innocent_explanation }}</dd></div>
      <div v-if="decision.unsure_about.length">
        <dt>Unsure about</dt>
        <dd><ul><li v-for="doubt in decision.unsure_about" :key="doubt">{{ doubt }}</li></ul></dd>
      </div>
      <div v-if="decision.documents.length">
        <dt>Bank rules</dt>
        <dd>
          <ul>
            <li v-for="document in decision.documents" :key="document.id">
              <RouterLink :to="documentPath(document.id)">{{ document.id }}<template v-if="document.title !== document.id">, {{ document.title }}</template></RouterLink>
            </li>
          </ul>
        </dd>
      </div>
      <div v-if="decision.evidence.length"><dt>Evidence</dt><dd>{{ decision.evidence.join(', ') }}</dd></div>
      <div v-if="decision.corrections_used.length"><dt>Officer corrections used</dt><dd>{{ decision.corrections_used.join(', ') }}</dd></div>
      <div v-if="corrections.length">
        <dt>Corrected by an officer</dt>
        <dd>
          <ul>
            <li v-for="correction in corrections" :key="correction.correction_id">
              <StatusText :labels="VERDICT" :value="correction.correct_verdict" />
              <p class="as-written">{{ correction.reason }} <span class="muted">{{ dateTime(correction.created_at_real) }}</span></p>
            </li>
          </ul>
        </dd>
      </div>
    </dl>
    <CorrectionForm
      v-if="!isAdmin" :case-id="caseId" :decision-id="decision.decision_id" :verdict="decision.verdict"
      @corrected="$emit('corrected')"
    />
  </article>
</template>

<style scoped>
article { display: grid; gap: var(--space-16); padding: var(--space-16) var(--space-24) var(--space-24); background: var(--inset); border: 1px solid var(--border); }
header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-16); }
h3 { font-size: var(--size-reading); }
.verdict { font-weight: 600; }
dl { display: grid; gap: var(--space-8); }
dl > div { display: grid; grid-template-columns: 11rem 1fr; gap: var(--space-16); }
dt { color: var(--muted); }
dd ul { display: grid; gap: var(--space-4); }
dd { overflow-wrap: anywhere; }
@media (max-width: 639px) {
  article { margin-inline: calc(-1 * var(--gutter)); padding-inline: var(--gutter); border-inline: 0; }
  dl { gap: var(--space-12); }
  dl > div { grid-template-columns: 1fr; gap: 0; }
}
</style>
