<script setup lang="ts">
import { computed, ref } from 'vue'
import type { IconName } from '@/assets/icons'
import AppIcon from './AppIcon.vue'
import CaseStep from './CaseStep.vue'
import DecisionDetail from './DecisionDetail.vue'
import { tellStory } from '@/lib/caseStory'
import { STEP_TYPE, labelOf, type StepType } from '@/lib/domain'
import { timeOnly } from '@/lib/format'
import type { Correction, Decision, TimelineStep } from '@/lib/types'

/** A long case first shows only its latest part. */
const SHOWN = 30
const ICON_OF: Record<StepType, IconName> = {
  MESSAGE: 'message-square', LOOKUP: 'search', LLM: 'cpu', DECISION: 'scale', ACTION: 'send',
  EVIDENCE: 'file-text', RULE_CHANGE: 'refresh-cw', ERROR: 'circle-alert', CLOSE: 'flag',
}

const props = defineProps<{ caseId: string; steps: TimelineStep[]; decisions: Decision[]; corrections: Correction[] }>()
defineEmits<{ corrected: [] }>()

const showAll = ref(false)
const story = computed(() => tellStory(props.steps, props.decisions))
const hidden = computed(() => (showAll.value ? [] : story.value.entries.slice(0, -SHOWN)))
const entries = computed(() => story.value.entries.slice(hidden.value.length))
const earlier = computed(() => {
  const steps = hidden.value.reduce((total, entry) => total + entry.steps.length, 0)
  const decisions = hidden.value.filter((entry) => entry.decision).length
  return `Show ${steps} earlier steps${decisions ? `, with ${decisions === 1 ? '1 decision' : `${decisions} decisions`}` : ''}`
})
const correctionsOf = (decision: Decision) => props.corrections.filter((one) => one.decision_id === decision.decision_id)
/** When the step only repeats the decision's reason, which is right below it, it gets a short title. */
const titleOf = (step: TimelineStep, decision: Decision | null) =>
  decision && step.title === decision.reason ? `Decided about ${decision.account ?? 'the case'}` : undefined
const iconOf = (type: StepType): IconName => ICON_OF[type] ?? 'info'
</script>

<template>
  <div class="story">
    <DecisionDetail
      v-for="decision in story.unplaced" :key="decision.decision_id" :case-id="caseId" :decision="decision"
      :corrections="correctionsOf(decision)" @corrected="$emit('corrected')"
    />
    <button v-if="hidden.length" type="button" @click="showAll = true">{{ earlier }}</button>
    <ol>
      <li v-for="{ steps: [first, ...others], decision } in entries" :key="first.seq">
        <time class="muted" :datetime="first.at">{{ timeOnly(first.at) }}</time>
        <span class="mark" :class="{ failed: first.status === 'FAILED' }" :title="labelOf(STEP_TYPE, first.type).text">
          <AppIcon :name="iconOf(first.type)" /><span class="unseen">{{ labelOf(STEP_TYPE, first.type).text }}</span>
        </span>
        <details v-if="others.length">
          <summary>{{ others.length + 1 }} lookups, until {{ timeOnly(others.at(-1)!.at) }}</summary>
          <CaseStep v-for="step in [first, ...others]" :key="step.seq" class="folded" :step="step" />
        </details>
        <CaseStep v-else :step="first" :title="titleOf(first, decision)" />
        <DecisionDetail
          v-if="decision" class="decision" :case-id="caseId" :decision="decision" :corrections="correctionsOf(decision)"
          @corrected="$emit('corrected')"
        />
      </li>
    </ol>
  </div>
</template>

<style scoped>
.story { display: grid; gap: var(--space-16); }
.story > button { justify-self: start; }
li { position: relative; display: grid; grid-template-columns: 4.75rem 1rem 1fr; gap: 0 var(--space-16); padding-bottom: var(--space-16); }
/* The line that joins the steps */
li:not(:last-child)::before { content: ''; position: absolute; top: 1.5rem; bottom: 0; left: calc(4.75rem + var(--space-16) + 0.5rem); width: 1px; background: var(--border); }
time { text-align: right; white-space: nowrap; }
.mark { position: relative; display: grid; place-content: center; height: 1.5rem; color: var(--muted); }
.mark.failed { color: var(--critical); }
.folded { padding-block: var(--space-4); }
.decision { position: relative; grid-column: 3; margin-top: var(--space-12); margin-bottom: var(--space-8); }
@media (max-width: 639px) {
  li { grid-template-columns: 1rem 1fr; gap: 0 var(--space-12); }
  li:not(:last-child)::before { left: 0.5rem; }
  time { grid-column: 2; grid-row: 1; text-align: left; font-size: var(--size-caption); line-height: 1.5rem; }
  .mark { grid-column: 1; grid-row: 1; }
  li > details, li > .step { grid-column: 2; }
  .decision { grid-column: 1 / -1; }
}
</style>
