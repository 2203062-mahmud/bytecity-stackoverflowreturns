<script setup lang="ts">
import CorrectionForm from './CorrectionForm.vue'
import StatusBadge from './StatusBadge.vue'
import { usePanel } from '@/composables/usePanel'
import { BANK_NAMES, CONFIDENCE, DECIDED_BY, VERDICT, humanise, labelOf } from '@/lib/domain'
import { dateTime } from '@/lib/format'
import type { Correction, Decision } from '@/lib/types'

defineProps<{ caseId: string; decision: Decision; corrections: Correction[] }>()
defineEmits<{ corrected: [] }>()
const { isAdmin, documentPath } = usePanel()
</script>

<template>
  <article class="box stack">
    <div class="row">
      <h3>
        {{ humanise(decision.type) }}<template v-if="decision.account">: {{ decision.account }}</template>
        <template v-if="decision.bank">, {{ BANK_NAMES[decision.bank] }}</template>
      </h3>
      <StatusBadge :labels="VERDICT" :value="decision.verdict" />
      <StatusBadge :labels="CONFIDENCE" :value="decision.confidence" />
      <span class="soft">{{ dateTime(decision.at) }}. {{ labelOf(DECIDED_BY, decision.decided_by).text }}.</span>
    </div>
    <p>{{ decision.reason }}</p>

    <div v-if="decision.unsure_about.length">
      <h3>Unsure about</h3>
      <ul><li v-for="doubt in decision.unsure_about" :key="doubt">{{ doubt }}</li></ul>
    </div>
    <div v-if="decision.signals.length">
      <h3>Signals</h3>
      <ul>
        <li v-for="signal in decision.signals" :key="signal.name">
          {{ humanise(signal.name) }} ({{ humanise(signal.direction).toLowerCase() }}): {{ signal.detail }}
        </li>
      </ul>
    </div>
    <p v-if="decision.innocent_explanation"><strong>Innocent explanation:</strong> {{ decision.innocent_explanation }}</p>
    <p v-if="decision.documents.length">
      <strong>Rules:</strong>
      <template v-for="(document, index) in decision.documents" :key="document.id">
        {{ index ? ', ' : ' ' }}<RouterLink :to="documentPath(document.id)">{{ document.id }}, {{ document.title }}</RouterLink>
      </template>
    </p>
    <p v-if="decision.evidence.length"><strong>Evidence:</strong> {{ decision.evidence.join(', ') }}</p>
    <p v-if="decision.corrections_used.length">
      <strong>Used officer corrections:</strong> {{ decision.corrections_used.join(', ') }}
    </p>
    <div v-if="corrections.length">
      <h3>Corrected by an officer</h3>
      <ul>
        <li v-for="correction in corrections" :key="correction.correction_id" class="text">
          <StatusBadge :labels="VERDICT" :value="correction.correct_verdict" /> {{ correction.reason }}
          <span class="soft">{{ dateTime(correction.created_at_real) }}</span>
        </li>
      </ul>
    </div>
    <CorrectionForm
      v-if="!isAdmin" :case-id="caseId" :decision-id="decision.decision_id" :verdict="decision.verdict"
      @corrected="$emit('corrected')"
    />
  </article>
</template>
