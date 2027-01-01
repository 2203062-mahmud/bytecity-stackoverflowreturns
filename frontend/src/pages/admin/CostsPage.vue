<script setup lang="ts">
import { computed } from 'vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import PageBand from '@/components/PageBand.vue'
import ShareBar from '@/components/ShareBar.vue'
import { useCosts } from '@/composables/useAdmin'
import { usePanel } from '@/composables/usePanel'
import { count, usd } from '@/lib/format'
import { sharesOf } from '@/lib/moneyLine'

const costs = useCosts()
const { casePath } = usePanel()

const parts = computed(() => {
  const { data } = costs
  if (!data) return []
  const all = [
    { key: 'cases', text: 'Cases', amount: data.cases_usd },
    { key: 'shared', text: 'Preparing documents', amount: data.shared_usd },
    { key: 'other', text: 'Replies without a case', amount: data.no_case_usd },
  ]
  const shares = sharesOf(all.map((part) => part.amount))
  return all.map((part, index) => ({ ...part, share: shares[index]! }))
})
const byCase = computed(() => [...(costs.data?.by_case ?? [])].sort((a, b) => b.cost_usd - a.cost_usd))
const most = (values: number[]) => Math.max(0, ...values)
</script>

<template>
  <div>
    <PageBand title="AI cost" note="Estimated from the number of tokens in this run.">
      <div v-if="costs.data" class="total">
        <p class="hero">{{ usd(costs.data.total_usd) }}</p>
        <div class="bar" aria-hidden="true"><span v-for="part in parts.filter((one) => one.amount > 0)" :key="part.key" :class="part.key" :style="{ flexGrow: part.share || 1 }" /></div>
        <dl>
          <div v-for="part in parts" :key="part.key"><dt><i :class="part.key" />{{ part.text }}</dt><dd>{{ usd(part.amount) }} <span class="muted">{{ part.share }}%</span></dd></div>
        </dl>
      </div>
    </PageBand>
    <DataState :resource="costs" edge>
      <template #loading><ListSkeleton /></template>
      <template #missing><EmptyState title="No run yet" text="Costs appear here as soon as the city starts a run." /></template>
      <template #default="{ data }">
        <div class="panes">
          <section>
            <h2>By case</h2>
            <p v-if="!byCase.length" class="muted none">No case has used the AI yet.</p>
            <table v-else class="sheet">
              <thead><tr><th>Case</th><th class="number">Calls</th><th>Cost</th></tr></thead>
              <tbody>
                <tr v-for="row in byCase" :key="row.case_id">
                  <td class="id"><RouterLink class="row-link" :to="casePath(row.case_id)">{{ row.city_case_id }}</RouterLink></td>
                  <td class="number">{{ count(row.calls) }}<span class="on-phone muted"> calls</span></td>
                  <td class="cost">{{ usd(row.cost_usd) }}<ShareBar :value="row.cost_usd" :max="most(byCase.map((one) => one.cost_usd))" /></td>
                </tr>
              </tbody>
            </table>
          </section>
          <section>
            <h2>By model</h2>
            <p v-if="!data.by_model.length" class="muted none">No model has been called yet.</p>
            <ul v-else>
              <li v-for="row in data.by_model" :key="row.model">
                <p class="model"><strong>{{ row.model }}</strong><strong>{{ usd(row.cost_usd) }}</strong></p>
                <ShareBar :value="row.cost_usd" :max="data.total_usd" />
                <p class="muted">{{ count(row.calls) }} calls, {{ count(row.input_tokens) }} tokens in, {{ count(row.output_tokens) }} tokens out</p>
              </li>
            </ul>
          </section>
        </div>
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.total { display: grid; gap: var(--space-16); }
.hero { font-size: var(--size-hero); font-weight: 600; letter-spacing: -0.03em; line-height: 1.05; font-variant-numeric: tabular-nums; }
.bar { display: flex; gap: 2px; height: 28px; }
.bar > span { flex: 0 1 0%; min-width: 6px; }
.cases { background: var(--primary); }
.shared { background: var(--muted); }
.other { background: var(--outline); }
dl { display: flex; flex-wrap: wrap; gap: var(--space-8) var(--space-32); }
dt { display: flex; align-items: center; gap: var(--space-8); color: var(--muted); font-size: var(--size-small); }
dt i { width: 12px; height: 12px; }
dd { font-size: var(--size-reading); font-weight: 600; }
dd .muted { font-size: var(--size-small); font-weight: 400; }
.panes { display: grid; grid-template-columns: 1fr 1fr; }
section { padding-top: var(--space-24); }
section + section { border-left: 1px solid var(--border); }
h2, .none { padding-inline: var(--gutter); }
h2 { margin-bottom: var(--space-8); }
.sheet .cost { width: 50%; font-weight: 600; font-variant-numeric: tabular-nums; }
li { display: grid; gap: var(--space-4); padding: var(--space-16) var(--gutter); border-bottom: 1px solid var(--border); }
.model { display: flex; justify-content: space-between; gap: var(--space-16); overflow-wrap: anywhere; }
.on-phone { display: none; }
@container page (max-width: 899px) {
  .panes { grid-template-columns: 1fr; }
  section + section { border-left: 0; }
}
@container page (max-width: 899px) {
  .panes tr { grid-template-columns: 1fr auto; }
  .sheet .cost { grid-column: 1 / -1; width: auto; }
  .on-phone { display: inline; }
}
</style>
