<script setup lang="ts">
import { computed } from 'vue'
import AppCard from '@/components/AppCard.vue'
import DataState from '@/components/DataState.vue'
import DataTable, { type Column } from '@/components/DataTable.vue'
import EmptyState from '@/components/EmptyState.vue'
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
const CASE_COLUMNS: Column[] = [{ key: 'case', label: 'Case', narrow: 'title' }, { key: 'calls', label: 'Calls', align: 'end' }, { key: 'cost', label: 'Cost', width: '55%', narrow: 'line' }]
const MODEL_COLUMNS: Column[] = [{ key: 'model', label: 'Model', width: '65%', narrow: 'title' }, { key: 'cost', label: 'Cost', narrow: 'line' }]
const most = (values: number[]) => Math.max(0, ...values)
</script>

<template>
  <div class="on-board">
    <PageBand title="AI cost" note="Estimated from the number of tokens in this run." lap>
      <template v-if="costs.data?.total_usd" #actions>
        <div class="total"><p class="sum">{{ usd(costs.data.total_usd) }}</p><p class="muted">spent so far</p></div>
      </template>
    </PageBand>
    <DataState :resource="costs" edge>
      <template #loading><div class="cards"><AppCard v-for="title in ['By case', 'By model']" :key="title" :title="title"><DataTable :label="title" :columns="CASE_COLUMNS" :rows="[]" :row-key="String" loading /></AppCard></div></template>
      <template #missing><EmptyState title="No run yet" text="Costs appear here as soon as the city starts a run." /></template>
      <template #default="{ data }">
        <AppCard v-if="!data.total_usd" class="nothing" title="Nothing recorded yet"><p class="muted none">Costs appear here when the backend records what each AI call cost.</p></AppCard>
        <div v-else class="cards">
          <AppCard class="split" title="What it was spent on">
            <div class="bar" aria-hidden="true"><span v-for="part in parts.filter((one) => one.amount > 0)" :key="part.key" :class="part.key" :style="{ flexGrow: part.share || 1 }" /></div>
            <dl>
              <div v-for="part in parts" :key="part.key"><dt><i :class="part.key" />{{ part.text }}</dt><dd>{{ usd(part.amount) }} <span class="muted">{{ part.share }}%</span></dd></div>
            </dl>
          </AppCard>
          <AppCard title="By case" to="/admin/cases" action="All cases">
            <p v-if="!byCase.length" class="muted none">No case has used the AI yet.</p>
            <DataTable v-else label="Cost by case" :columns="CASE_COLUMNS" :rows="byCase" :row-key="(row) => row.case_id" :row-link="(row) => ({ to: casePath(row.case_id), text: `Open case ${row.city_case_id}` })">
              <template #cell-case="{ row }"><strong>{{ row.city_case_id }}</strong></template>
              <template #cell-calls="{ row }"><span>{{ count(row.calls) }}</span></template>
              <template #cell-cost="{ row }"><strong>{{ usd(row.cost_usd) }}</strong><ShareBar :value="row.cost_usd" :max="most(byCase.map((one) => one.cost_usd))" /></template>
            </DataTable>
          </AppCard>
          <AppCard title="By model">
            <p v-if="!data.by_model.length" class="muted none">No model has been called yet.</p>
            <DataTable v-else label="Cost by model" :columns="MODEL_COLUMNS" :rows="data.by_model" :row-key="(row) => row.model">
              <template #cell-model="{ row }"><strong class="model">{{ row.model }}</strong><p class="muted">{{ count(row.calls) }} calls, {{ count(row.input_tokens) }} tokens in, {{ count(row.output_tokens) }} out</p></template>
              <template #cell-cost="{ row }"><strong>{{ usd(row.cost_usd) }}</strong><ShareBar :value="row.cost_usd" :max="data.total_usd" /></template>
            </DataTable>
          </AppCard>
        </div>
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.total { text-align: right; }
.sum { font-size: var(--size-statement); font-weight: 600; letter-spacing: -0.01em; line-height: 1.2; font-variant-numeric: tabular-nums; }
.split { grid-column: 1 / -1; }
.bar { display: flex; gap: 2px; height: 16px; margin-inline: 1.5rem; }
.bar > span { flex: 0 1 0%; min-width: 6px; }
.bar > :first-child { border-radius: 4px 0 0 4px; }
.bar > :last-child { border-radius: 0 4px 4px 0; }
.cases { background: var(--primary); }
.shared { background: var(--muted); }
.other { background: var(--outline); }
dl { display: grid; grid-template-columns: repeat(3, 1fr); margin-top: var(--space-16); border-top: 1px solid var(--border); }
dl > div { padding: var(--space-16) 1.5rem; }
dl > div + div { border-left: 1px solid var(--border); }
dt { display: flex; align-items: center; gap: var(--space-8); color: var(--muted); font-size: var(--size-small); }
dt i { width: 12px; height: 12px; border-radius: 3px; }
dd { font-size: var(--size-title); font-weight: 600; }
dd .muted { font-size: var(--size-small); font-weight: 400; }
.cards { position: relative; display: grid; grid-template-columns: 1fr 1fr; align-items: start; gap: 1.25rem; margin-top: -2.5rem; padding: 0 1.25rem 1.25rem; }
.nothing { position: relative; margin: -2.5rem 1.25rem 1.25rem; }
.none { padding: 0 1.5rem var(--space-24); }
.model { overflow-wrap: anywhere; }
@container page (max-width: 899px) { .cards { grid-template-columns: minmax(0, 1fr); } }
@container page (max-width: 719px) { .cards { gap: var(--space-12); padding: 0 var(--space-12) var(--space-12); } .total { text-align: left; } dl { grid-template-columns: 1fr; } dl > div { display: flex; justify-content: space-between; align-items: center; padding-block: var(--space-8); } dl > div + div { border-top: 1px solid var(--border); border-left: 0; } dd { font-size: var(--size-data); } }
</style>
