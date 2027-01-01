<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import CaseFacts from '@/components/CaseFacts.vue'
import CaseHeader from '@/components/CaseHeader.vue'
import CaseSkeleton from '@/components/CaseSkeleton.vue'
import CaseTimeline from '@/components/CaseTimeline.vue'
import DataState from '@/components/DataState.vue'
import DecisionDetail from '@/components/DecisionDetail.vue'
import MoneyMapView from '@/components/MoneyMapView.vue'
import { useCase } from '@/composables/useCases'
import { usePanel } from '@/composables/usePanel'

const props = defineProps<{ caseId: string }>()
const { detail, timeline, moneyMap, links } = useCase(props.caseId)
const { casesPath } = usePanel()

// Back to the list as it was, with its filters and page.
const previous = window.history.state?.back
const backPath = typeof previous === 'string' && previous.split('?')[0] === casesPath.value ? previous : casesPath.value

const hasMap = computed(() => !!detail.data?.amount_stolen || !!moneyMap.data?.edges.length)
/** Small screens show one of the two columns at a time. */
const view = ref<'steps' | 'facts'>('steps')
</script>

<template>
  <div class="case">
    <h1 v-if="!detail.data" class="unseen">Case</h1>
    <p class="crumb"><RouterLink class="back" :to="backPath"><AppIcon name="arrow-left" />All cases</RouterLink></p>
    <DataState :resource="detail" edge not-found="This case doesn't exist, or your bank isn't involved in it.">
      <template #loading><CaseSkeleton /></template>
      <template #default="{ data }">
        <CaseHeader :detail="data" :totals="moneyMap.data?.totals ?? null" />

        <section v-if="hasMap" class="map">
          <h2>Where the money went</h2>
          <DataState v-slot="{ data: map }" :resource="moneyMap" :quiet="!!detail.error" :is-empty="(map) => map.edges.length === 0" empty="No transfers traced yet. They appear here as the AI follows the money.">
            <MoneyMapView :map="map" />
          </DataState>
        </section>

        <div class="switch" role="group" aria-label="Show">
          <button type="button" :aria-pressed="view === 'steps'" @click="view = 'steps'">Steps and decisions</button>
          <button type="button" :aria-pressed="view === 'facts'" @click="view = 'facts'">Case details</button>
        </div>
        <div class="columns" :class="`on-${view}`">
          <section class="steps">
            <h2>Steps and decisions</h2>
            <DataState v-slot="{ data: steps }" :resource="timeline" :quiet="!!detail.error" :is-empty="(steps) => !steps.length && !data.decisions.length" empty="No steps yet. They appear here as the AI works.">
              <CaseTimeline :case-id="caseId" :steps="steps" :decisions="data.decisions" :corrections="data.corrections" @corrected="detail.refresh" />
            </DataState>
            <!-- Decisions come with the case, so they stay readable when the steps can't be loaded. -->
            <template v-if="timeline.error && !timeline.data">
              <DecisionDetail
                v-for="decision in data.decisions" :key="decision.decision_id" :case-id="caseId" :decision="decision"
                :corrections="data.corrections.filter((one) => one.decision_id === decision.decision_id)" @corrected="detail.refresh"
              />
            </template>
          </section>
          <CaseFacts class="facts" :detail="data" :links="links" :quiet="!!detail.error" />
        </div>
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.crumb { padding: var(--space-16) var(--gutter) var(--space-8); background: var(--band); }
.back { display: inline-flex; align-items: center; gap: var(--space-4); text-decoration: none; }
.back:hover { text-decoration: underline; }
.map { display: grid; gap: var(--space-16); padding: var(--space-24) var(--gutter); border-bottom: 1px solid var(--border); }
/* Two panes from edge to edge. The steps keep a readable width inside theirs. */
.columns { display: grid; grid-template-columns: 1fr clamp(22rem, 27cqi, 32rem); min-height: calc(100dvh - 24rem); }
.columns > .facts { border-left: 1px solid var(--border); }
.steps { display: grid; align-content: start; gap: var(--space-16); padding: var(--space-24) var(--gutter) var(--space-48); }
.steps > :deep(.data) { max-width: 80rem; }
.switch { display: none; }

@container page (max-width: 959px) {
  .switch { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; padding-inline: var(--gutter); border-bottom: 1px solid var(--border); }
  .switch > button { min-height: 3rem; padding-inline: 0; background: none; border: 0; border-bottom: 2px solid transparent; border-radius: 0; color: var(--muted); font-weight: 400; }
  .switch > button[aria-pressed='true'] { border-bottom-color: var(--primary); color: var(--text); font-weight: 600; }
  .columns { grid-template-columns: 1fr; }
  .columns > .facts { border-left: 0; }
  .on-steps > .facts, .on-facts > .steps { display: none; }
  /* The switch above says it already, but screen readers need the heading. */
  .steps > h2 { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
}
</style>
