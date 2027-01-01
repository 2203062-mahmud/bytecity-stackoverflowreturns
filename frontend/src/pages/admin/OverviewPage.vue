<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import MoneyLine from '@/components/MoneyLine.vue'
import PageBand from '@/components/PageBand.vue'
import ShareBar from '@/components/ShareBar.vue'
import StatusText from '@/components/StatusText.vue'
import SunsetCity from '@/components/SunsetCity.vue'
import { useOverview, usePendingOfficers } from '@/composables/useAdmin'
import { useRuns } from '@/composables/useRuns'
import { BANK_NAMES, OUTCOME, RUN_STATUS, type Outcome } from '@/lib/domain'
import { NONE, count, dateTime, taka, timeOnly, usd } from '@/lib/format'
import { moneyStatement, type MoneyPart } from '@/lib/moneyLine'
import type { Overview } from '@/lib/types'

const overview = useOverview()
const runs = useRuns()
const waiting = usePendingOfficers()

/** How much of the run's time is used up. The sun beside the numbers sets with it. */
const clock = computed(() => {
  const { data } = overview
  const run = runs.data?.items.find((one) => one.run_id === data?.run_id)
  if (!data || !run) return null
  const [start, end, now] = [run.starts_at, run.ends_at, data.city_now].map(Date.parse) as [number, number, number]
  const isOver = data.status === 'ENDED'
  return {
    run: run.city_run_id,
    isOver,
    sunk: isOver ? 1 : Math.min(0.95, Math.max(0, (now - start) / (end - start))),
    minutes: Math.max(0, Math.floor((end - now) / 60_000)),
    endsAt: run.ends_at,
  }
})

/** The overview knows what is frozen and what is gone, but not how much of the rest is at honest shops. */
const partsOf = ({ money }: Overview): MoneyPart[] =>
  ([
    { fate: 'frozen', text: 'Frozen', amount: money.frozen },
    { fate: 'loose', text: 'Not frozen, or at honest shops', amount: money.stolen - money.frozen - money.cashed_out },
    { fate: 'cash', text: 'Cashed out', amount: money.cashed_out },
  ] satisfies MoneyPart[]).filter((part) => part.amount > 0)

const plural = (total: number, one: string, many: string) => `${count(total)} ${total === 1 ? one : many}`
const tasksOf = (data: Overview) =>
  [
    { total: data.cases.unsure, text: plural(data.cases.unsure, 'case the AI is unsure about', 'cases the AI is unsure about'), action: 'Review', to: '/admin/cases?attention=UNSURE' },
    { total: waiting.value, text: plural(waiting.value, 'officer waits for approval', 'officers wait for approval'), action: 'Decide', to: '/admin/banks' },
    { total: data.failures, text: plural(data.failures, 'failure in this run', 'failures in this run'), action: 'See what failed', to: '/admin/failures' },
  ].filter((task) => task.total > 0)

const endingsOf = (data: Overview) =>
  (Object.entries(data.outcomes) as [Outcome, number][]).filter(([, total]) => total > 0).sort((a, b) => b[1] - a[1])
const most = (values: number[]) => Math.max(1, ...values)
</script>

<template>
  <div>
    <PageBand v-if="overview.error && !overview.data" title="Overview" />
    <DataState :resource="overview" edge>
      <template #loading>
        <div class="hero" aria-hidden="true"><div class="facts"><h1>Overview</h1></div><div class="scene"><SunsetCity /></div></div>
      </template>
      <template #missing>
        <EmptyState title="No run yet" text="Cases, money and bank activity appear here as soon as the city starts a run." />
      </template>
      <template #default="{ data }">
        <header class="hero">
          <div class="facts">
            <div class="title">
              <h1>Overview</h1>
              <StatusText v-if="data.status === 'RUNNING'" :value="{ text: `Run ${clock?.run ?? ''} is running`, tone: 'info' }" />
              <StatusText v-else :labels="RUN_STATUS" :value="data.status" />
            </div>
            <p class="statement" :class="{ none: !data.money.stolen }">{{ moneyStatement(data.money, data.status === 'ENDED').replace(' Tk', '\u00a0Tk') }}</p>
            <MoneyLine v-if="data.money.stolen" :parts="partsOf(data)" />
          </div>
          <div class="scene">
            <SunsetCity :sunk="clock?.sunk ?? 0" />
            <div v-if="clock" class="clock">
              <p>
                <strong>{{ clock.isOver ? `Run ${clock.run} is over` : `${clock.minutes} min left` }}</strong>
                {{ clock.isOver ? `It ended at ${timeOnly(clock.endsAt)}` : `The run ends at ${timeOnly(clock.endsAt)}` }}
              </p>
            </div>
          </div>
        </header>

        <div class="panes">
          <section>
            <h2>Needs you</h2>
            <ul v-if="tasksOf(data).length" class="tasks">
              <li v-for="task in tasksOf(data)" :key="task.to">
                <RouterLink :to="task.to"><span>{{ task.text }}</span><span class="go">{{ task.action }}<AppIcon name="chevron-right" /></span></RouterLink>
              </li>
            </ul>
            <p v-else class="muted">Nothing needs you right now.</p>
          </section>

          <section>
            <h2>Cases</h2>
            <p class="count"><RouterLink to="/admin/cases?state=OPEN">{{ count(data.cases.open) }} open</RouterLink>, <RouterLink to="/admin/cases?state=CLOSED">{{ count(data.cases.closed) }} closed</RouterLink></p>
            <ul v-if="endingsOf(data).length" class="endings">
              <li v-for="[outcome, total] in endingsOf(data)" :key="outcome">
                <RouterLink :to="`/admin/cases?outcome=${outcome}`"><StatusText :labels="OUTCOME" :value="outcome" /><strong>{{ count(total) }}</strong></RouterLink>
                <ShareBar :value="total" :max="data.cases.closed" />
              </li>
            </ul>
            <p v-else class="muted">No case has ended yet.</p>
            <p class="cost">AI cost so far <RouterLink to="/admin/costs">{{ usd(data.llm_cost_usd) }}</RouterLink></p>
          </section>

          <section class="banks">
            <h2>Banks</h2>
            <table class="sheet" role="table">
              <thead role="rowgroup"><tr role="row"><th role="columnheader">Bank</th><th role="columnheader">Cases</th><th role="columnheader">Frozen</th><th role="columnheader" class="number">Last error</th></tr></thead>
              <tbody role="rowgroup">
                <tr v-for="row in data.banks" :key="row.bank" role="row">
                  <td role="cell" class="name"><RouterLink class="row-link" :to="`/admin/cases?bank=${row.bank}`">{{ BANK_NAMES[row.bank] }}</RouterLink></td>
                  <td role="cell" class="cases"><span class="on-phone muted">Cases </span>{{ count(row.cases) }}<ShareBar :value="row.cases" :max="most(data.banks.map((one) => one.cases))" /></td>
                  <td role="cell" class="frozen">{{ row.frozen ? taka(row.frozen) : NONE }}<ShareBar :value="row.frozen" :max="most(data.banks.map((one) => one.frozen))" /></td>
                  <td role="cell" class="number error"><StatusText v-if="row.last_error_at" :value="{ text: dateTime(row.last_error_at), tone: 'warn' }" /><span v-else class="muted">None</span></td>
                </tr>
              </tbody>
            </table>
          </section>
        </div>
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.hero { display: grid; grid-template-columns: 7fr 3fr; min-height: 21rem; background: var(--band); border-bottom: 1px solid var(--border); }
.facts { display: grid; align-content: space-between; gap: var(--space-32); padding: var(--space-24) var(--gutter) var(--space-32); }
.title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-16); }
h1 { font-size: var(--size-title); letter-spacing: 0; }
.statement { font-size: var(--size-hero); font-weight: 600; letter-spacing: -0.03em; line-height: 1.05; text-wrap: balance; }
.statement.none { color: var(--muted); font-size: var(--size-statement); font-weight: 400; }
.scene { position: relative; overflow: hidden; background: var(--scene-sky); }
.scene > :deep(svg) { position: absolute; top: -13%; height: 145%; }
/* The ground under the city, so it continues the skyline's colour. The shadow covers the seam. */
.clock { position: absolute; inset: auto 0 0; padding: var(--space-12) var(--space-24); background: var(--scene-city); box-shadow: 0 -3px var(--scene-city); }
.clock > p { color-scheme: dark; display: grid; color: var(--muted); font-variant-numeric: tabular-nums; }
.clock strong { color: var(--text); font-size: var(--size-title); }

.panes { display: grid; grid-template-columns: 1fr 1fr 1.7fr; min-height: calc(100dvh - var(--bar-height) - 21rem); }
.panes > section { padding: var(--space-24) var(--gutter) var(--space-48); }
.panes > section + section { border-left: 1px solid var(--border); }
h2 { margin-bottom: var(--space-12); }
.tasks { margin-inline: calc(-1 * var(--gutter)); border-top: 1px solid var(--border); }
.tasks a { display: flex; align-items: center; justify-content: space-between; gap: var(--space-16); min-height: 4rem; padding: var(--space-12) var(--gutter); border-bottom: 1px solid var(--border); color: var(--text); font-size: var(--size-reading); text-decoration: none; transition: background-color var(--motion); }
.tasks a:hover { background: var(--inset); }
.go { display: inline-flex; align-items: center; gap: var(--space-4); color: var(--primary); font-size: var(--size-data); font-weight: 600; white-space: nowrap; }
.count { margin-bottom: var(--space-24); font-size: var(--size-title); font-weight: 600; }
.count a { color: inherit; }
.endings { display: grid; gap: var(--space-16); }
.endings a { display: flex; justify-content: space-between; color: var(--text); text-decoration: none; }
.endings a:hover strong { color: var(--primary); }
.cost { margin-top: var(--space-32); color: var(--muted); }
.panes > .banks { padding-inline: 0; padding-bottom: 0; }
.banks h2 { padding-inline: var(--gutter); }
.cases { width: 22%; }
.frozen { width: 28%; }
.on-phone { display: none; }

@media (max-width: 1179px) {
  .panes { grid-template-columns: 1fr 1fr; }
  .panes > .banks { grid-column: 1 / -1; border-top: 1px solid var(--border); border-left: 0; }
}
@media (max-width: 719px) {
  .hero { grid-template-columns: 1fr; }
  .scene { height: 13rem; order: -1; }
  .scene > :deep(svg) { top: -7%; height: 115%; }
  .clock { padding-inline: var(--gutter); }
  .panes { grid-template-columns: 1fr; }
  .panes > section { padding-bottom: var(--space-32); }
  .panes > section + section { border-top: 1px solid var(--border); border-left: 0; }
  .banks tr { grid-template: 'name error' auto 'cases frozen' auto / 1fr 1fr; }
  .name { grid-area: name; } .error { grid-area: error; } .cases { grid-area: cases; width: auto; } .frozen { grid-area: frozen; width: auto; }
  .on-phone { display: inline; }
}
</style>
