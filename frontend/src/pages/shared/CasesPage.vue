<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import FilterTabs from '@/components/FilterTabs.vue'
import ListPager from '@/components/ListPager.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import MoneyBar from '@/components/MoneyBar.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useCases } from '@/composables/useCases'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { CaseFilters } from '@/lib/api'
import { ATTENTION, BANK_NAMES, CASE_KIND, CASE_STATE, CASE_STATE_FILTER, OUTCOME, labelOf, type Label } from '@/lib/domain'
import { count, dateTime, taka } from '@/lib/format'
import type { MoneyPart } from '@/lib/moneyLine'
import type { CaseSummary } from '@/lib/types'

const { isAdmin, casePath } = usePanel()
const { filters, params, setFilter, setOffset } = useListQuery<CaseFilters>(['state', 'attention', 'outcome', 'bank'])
const cases = useCases(params)
const router = useRouter()

const isFiltered = computed(() => Object.keys(filters.value).length > 0)
const note = computed(() => {
  const total = cases.data?.total
  if (total === undefined) return '\u00a0'
  return `${count(total)} ${total === 1 ? 'case' : 'cases'} ${isFiltered.value ? 'match your filters' : 'in this run'}`
})
const bankOptions: Record<string, Label> = Object.fromEntries(
  Object.entries(BANK_NAMES).map(([id, text]) => [id, { text, tone: 'muted' }]),
)
/** The list knows only how much is frozen, so the rest of the line stays neutral. */
const partsOf = ({ amount_stolen, amount_frozen }: CaseSummary): MoneyPart[] =>
  ([
    { fate: 'frozen', text: '', amount: amount_frozen },
    { fate: 'moved', text: '', amount: amount_stolen - amount_frozen },
  ] satisfies MoneyPart[]).filter((part) => part.amount > 0)
const namesOf = (item: CaseSummary) => item.banks_involved.map((bank) => BANK_NAMES[bank]).join(', ')
</script>

<template>
  <div>
    <PageBand title="Cases" :note="note">
      <template #tools>
        <FilterTabs name="Attention" :options="ATTENTION" :value="filters.attention" @change="setFilter('attention', $event)" />
        <div class="selects">
          <FilterSelect name="State" :options="CASE_STATE_FILTER" :value="filters.state" @change="setFilter('state', $event)" />
          <FilterSelect name="Outcome" :options="OUTCOME" :value="filters.outcome" @change="setFilter('outcome', $event)" />
          <FilterSelect v-if="isAdmin" name="Bank" :options="bankOptions" :value="filters.bank" @change="setFilter('bank', $event)" />
          <button v-if="isFiltered" type="button" class="quiet" @click="router.replace({ query: {} })">Clear filters</button>
        </div>
      </template>
    </PageBand>
    <DataState :resource="cases" edge :is-empty="(page) => page.total === 0">
      <template #loading><ListSkeleton /></template>
      <template #empty>
        <EmptyState v-if="isFiltered" title="No case matches your filters" text="Try fewer filters, or another run.">
          <button type="button" @click="router.replace({ query: {} })">Clear filters</button>
        </EmptyState>
        <EmptyState v-else title="No cases yet" text="A case appears here as soon as a customer writes about stolen or frozen money." />
      </template>
      <template #default="{ data }">
        <table class="sheet" role="table">
          <thead role="rowgroup">
            <tr role="row">
              <th role="columnheader">Case</th><th role="columnheader">Needs attention</th><th role="columnheader">State</th>
              <th role="columnheader">Money</th><th role="columnheader">Banks</th><th role="columnheader" class="number">Opened</th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            <tr v-for="item in data.items" :key="item.case_id" role="row">
              <td role="cell" class="id">
                <RouterLink class="row-link" :to="casePath(item.case_id)">{{ item.city_case_id }}</RouterLink>
                <p class="muted">{{ labelOf(CASE_KIND, item.kind).text }}</p>
              </td>
              <td role="cell" class="why">
                <StatusText v-for="flag in item.attention" :key="flag" class="flag" :labels="ATTENTION" :value="flag" />
                <p v-if="item.attention_reason">{{ item.attention_reason }}</p>
                <span v-else-if="!item.attention.length" class="muted">Nothing</span>
              </td>
              <td role="cell" class="state">
                <StatusText v-if="item.outcome" :labels="OUTCOME" :value="item.outcome" />
                <StatusText v-else :labels="CASE_STATE" :value="item.state" />
                <p class="on-tablet muted">{{ namesOf(item) }}</p>
              </td>
              <td role="cell" class="money">
                <template v-if="item.amount_stolen > 0">
                  <p><strong>{{ count(item.amount_frozen) }}</strong> of {{ taka(item.amount_stolen) }} frozen</p>
                  <MoneyBar :parts="partsOf(item)" />
                </template>
                <span v-else class="muted">No stolen money found</span>
              </td>
              <td role="cell" class="banks">{{ namesOf(item) }}</td>
              <td role="cell" class="number opened muted">{{ dateTime(item.opened_at) }}</td>
            </tr>
          </tbody>
        </table>
        <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.id { white-space: nowrap; }
.id .row-link { font-size: var(--size-reading); }
.why { width: 34%; }
.flag { margin-right: var(--space-12); font-weight: 600; }
.why p { display: -webkit-box; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.money { width: 22%; min-width: 12rem; }
.money p { margin-bottom: var(--space-4); font-variant-numeric: tabular-nums; }
.banks { width: 20%; }
.on-tablet { display: none; }
@media (max-width: 1023px) and (min-width: 720px) {
  .sheet :is(th, td):nth-child(5) { display: none; }
  .on-tablet { display: block; }
  .money { min-width: 10rem; }
  .why p { -webkit-line-clamp: 4; }
  .opened { max-width: 5rem; white-space: normal; }
}
@media (max-width: 719px) {
  tr { grid-template: 'id state' auto 'why why' auto 'money money' auto 'banks opened' auto / 1fr auto; }
  .id { grid-area: id; display: flex; align-items: baseline; gap: var(--space-12); }
  .state { grid-area: state; place-self: center end; }
  .why { grid-area: why; width: auto; }
  .why > .muted { display: none; }
  .money { grid-area: money; width: auto; margin-block: var(--space-4); }
  .banks { grid-area: banks; width: auto; color: var(--muted); font-size: var(--size-small); }
  .opened { grid-area: opened; align-self: end; font-size: var(--size-small); }
}
</style>
