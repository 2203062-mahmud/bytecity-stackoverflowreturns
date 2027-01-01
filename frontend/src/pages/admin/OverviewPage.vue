<script setup lang="ts">
import { computed } from 'vue'
import type { IconName } from '@/assets/icons'
import AppCard from '@/components/AppCard.vue'
import AppIcon from '@/components/AppIcon.vue'
import CaseRing from '@/components/CaseRing.vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import MoneyBar from '@/components/MoneyBar.vue'
import MoneyLine from '@/components/MoneyLine.vue'
import PageBand from '@/components/PageBand.vue'
import ShareBar from '@/components/ShareBar.vue'
import StatusText from '@/components/StatusText.vue'
import SunsetCity from '@/components/SunsetCity.vue'
import { useOverview, usePendingOfficers } from '@/composables/useAdmin'
import { useCases } from '@/composables/useCases'
import { usePanel } from '@/composables/usePanel'
import { useRuns } from '@/composables/useRuns'
import { BANK_NAMES, CASE_KIND, OUTCOME, RUN_STATUS, labelOf, type Outcome } from '@/lib/domain'
import { NONE, count, taka, timeOnly, usd } from '@/lib/format'
import { frozenShare, moneyStatement, type MoneyPart } from '@/lib/moneyLine'
import { clockOf } from '@/lib/runClock'
import type { Overview } from '@/lib/types'

const overview = useOverview()
const runs = useRuns()
const waiting = usePendingOfficers()
const urgent = useCases({ attention: 'URGENT', limit: 3 })
// Counted from the list, because the overview's own number isn't filled yet.
const unsureCases = useCases({ attention: 'UNSURE', limit: 1 })
const { casePath } = usePanel()

/** The sun in the banner sets as the run's time is used up. */
const clock = computed(() => {
  const { data } = overview
  const run = runs.data?.items.find((one) => one.run_id === data?.run_id)
  if (!data || !run) return null
  const { state, progress, minutesLeft } = clockOf({ ...run, status: data.status }, data.city_now)
  const isOver = state === 'over'
  return { run: run.city_run_id, isOver, isWaiting: state === 'before', sunk: isOver ? 1 : Math.min(0.95, progress), minutes: minutesLeft, endsAt: run.ends_at }
})

/** The overview knows what is frozen and what is gone, but not how much of the rest is at honest shops. */
const partsOf = ({ money }: Overview): MoneyPart[] =>
  ([
    { fate: 'frozen', text: 'Frozen', amount: money.frozen },
    { fate: 'loose', text: money.cashed_out ? 'Not frozen, or at honest shops' : 'Not frozen, spent or cashed out', amount: money.stolen - money.frozen - money.cashed_out },
    { fate: 'cash', text: 'Cashed out', amount: money.cashed_out },
  ] satisfies MoneyPart[]).filter((part) => part.amount > 0)

const unsureOf = (data: Overview) => Math.max(data.cases.unsure, unsureCases.data?.total ?? 0)

interface Task {
  total: number
  tone: 'warn' | 'bad' | 'calm'
  title: string
  text: string
  to: string
}
const tasksOf = (data: Overview): Task[] =>
  ([
    { total: unsureOf(data), tone: 'warn', title: unsureOf(data) === 1 ? 'Unsure case' : 'Unsure cases', text: 'The AI could not decide alone', to: '/admin/cases?attention=UNSURE' },
    { total: waiting.value, tone: 'calm', title: waiting.value === 1 ? 'Officer waiting' : 'Officers waiting', text: 'The portal opens once you approve', to: '/admin/banks' },
    { total: data.failures, tone: 'bad', title: data.failures === 1 ? 'Failure' : 'Failures', text: 'See what broke and how it was solved', to: '/admin/failures' },
  ] satisfies Task[]).filter((task) => task.total > 0)
const calm: IconName = 'circle-check'

const endingsOf = (data: Overview) =>
  (Object.entries(data.outcomes) as [Outcome, number][]).filter(([, total]) => total > 0).sort((a, b) => b[1] - a[1])
const most = (values: number[]) => Math.max(1, ...values)
</script>

<template>
  <div class="page">
    <PageBand v-if="overview.error && !overview.data" title="Overview" />
    <DataState :resource="overview" edge>
      <template #loading>
        <div class="board" aria-hidden="true">
          <div class="banner"><div class="sky"><SunsetCity class="city" halo /><h1>Overview</h1></div><div class="ground" /></div>
          <i v-for="card in 4" :key="card" class="blank" />
        </div>
      </template>
      <template #missing><EmptyState title="No run yet" text="Cases, money and bank activity appear here as soon as the city starts a run." /></template>
      <template #default="{ data }">
        <div class="board">
          <header class="banner">
            <div class="sky">
              <SunsetCity class="city" :sunk="clock?.sunk ?? 0" halo />
              <div class="title">
                <h1>Overview</h1>
                <StatusText v-if="data.status === 'RUNNING'" :value="{ text: `Run ${clock?.run ?? ''} is running`, tone: 'info' }" />
                <StatusText v-else :labels="RUN_STATUS" :value="data.status" />
              </div>
              <p class="statement">{{ moneyStatement(data.money, data.status === 'ENDED').replace(' Tk', '\u00a0Tk') }}</p>
            </div>
            <div class="ground">
              <div class="dark">
                <MoneyLine v-if="data.money.stolen" :parts="partsOf(data)" />
                <p v-else class="muted">The money line appears here when the AI traces stolen money.</p>
                <p v-if="clock" class="clock">
                  <strong>{{ clock.isOver ? `Run ${clock.run} is over` : clock.isWaiting ? 'Not started' : `${clock.minutes} min left` }}</strong>
                  {{ clock.isOver ? (clock.endsAt ? `It ended at ${timeOnly(clock.endsAt)}` : '') : clock.isWaiting ? 'The clock starts with the run' : `The run ends at ${timeOnly(clock.endsAt)}` }}
                </p>
              </div>
            </div>
          </header>

          <AppCard title="Needs you">
            <ul v-if="tasksOf(data).length" class="rows">
              <li v-for="task in tasksOf(data)" :key="task.to">
                <RouterLink :to="task.to">
                  <span class="tile" :class="task.tone">{{ count(task.total) }}</span>
                  <span class="words"><strong>{{ task.title }}</strong><span class="muted">{{ task.text }}</span></span>
                  <AppIcon name="chevron-right" :size="20" />
                </RouterLink>
              </li>
            </ul>
            <div v-else class="quiet"><AppIcon :name="calm" :size="28" /><strong>Nothing needs you right now</strong><p class="muted">Unsure cases, waiting officers and failures appear here.</p></div>
          </AppCard>

          <AppCard title="Urgent cases" to="/admin/cases?attention=URGENT" action="All urgent cases">
            <DataState :resource="urgent" edge :quiet="!!overview.error" :is-empty="(page) => page.total === 0">
              <template #loading><i v-for="row in 2" :key="row" class="blank row" /></template>
              <template #empty><div class="quiet"><AppIcon :name="calm" :size="28" /><strong>No urgent case</strong><p class="muted">Cases where time is running out appear here.</p></div></template>
              <template #default="{ data: page }">
                <ul class="rows urgent">
                  <li v-for="item in page.items.slice(0, 3)" :key="item.case_id">
                    <RouterLink :to="casePath(item.case_id)">
                      <span class="case">
                        <span class="top"><strong>{{ item.city_case_id }}</strong><span class="muted">{{ labelOf(CASE_KIND, item.kind).text }}</span><span v-if="item.amount_stolen" class="sum"><strong>{{ count(item.amount_frozen) }}</strong> of {{ taka(item.amount_stolen) }} frozen</span></span>
                        <span v-if="item.attention_reason" class="reason">{{ item.attention_reason }}</span>
                        <MoneyBar v-if="item.amount_stolen" :parts="frozenShare(item)" />
                      </span>
                      <AppIcon name="chevron-right" :size="20" />
                    </RouterLink>
                  </li>
                </ul>
              </template>
            </DataState>
          </AppCard>

          <AppCard title="Cases" to="/admin/cases" action="All cases">
            <div class="cases">
              <CaseRing :open="data.cases.open" :closed="data.cases.closed" />
              <ul class="key">
                <li><RouterLink to="/admin/cases?state=OPEN"><i class="open" />Open<strong>{{ count(data.cases.open) }}</strong></RouterLink></li>
                <li><RouterLink to="/admin/cases?state=CLOSED"><i class="closed" />Closed<strong>{{ count(data.cases.closed) }}</strong></RouterLink></li>
              </ul>
            </div>
            <div class="endings">
              <h3>How they ended</h3>
              <ul v-if="endingsOf(data).length">
                <li v-for="[outcome, total] in endingsOf(data)" :key="outcome">
                  <RouterLink :to="`/admin/cases?outcome=${outcome}`"><StatusText :labels="OUTCOME" :value="outcome" /><strong>{{ count(total) }}</strong></RouterLink>
                  <ShareBar :value="total" :max="data.cases.closed" />
                </li>
              </ul>
              <p v-else class="muted">No case has ended yet.</p>
            </div>
            <RouterLink v-if="data.llm_cost_usd" class="cost" to="/admin/costs"><AppIcon name="cpu" :size="20" />AI cost so far<strong>{{ usd(data.llm_cost_usd) }}</strong></RouterLink>
          </AppCard>

          <AppCard title="Banks" to="/admin/banks" action="Manage banks">
            <ul class="banks">
              <li v-for="row in data.banks" :key="row.bank">
                <RouterLink :to="`/admin/cases?bank=${row.bank}`">
                  <span class="name"><strong>{{ BANK_NAMES[row.bank] }}</strong><StatusText v-if="row.last_error_at" :value="{ text: `Error at ${timeOnly(row.last_error_at)}`, tone: 'warn' }" /></span>
                  <span class="measure"><span><strong>{{ count(row.cases) }}</strong> {{ row.cases === 1 ? 'case' : 'cases' }}</span><ShareBar :value="row.cases" :max="most(data.banks.map((one) => one.cases))" /></span>
                  <span class="measure"><span><strong>{{ row.frozen ? taka(row.frozen) : NONE }}</strong><template v-if="row.frozen"> frozen</template></span><ShareBar :value="row.frozen" :max="most(data.banks.map((one) => one.frozen))" /></span>
                </RouterLink>
              </li>
            </ul>
          </AppCard>
        </div>
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.page { background: var(--bg); }
.board { display: grid; grid-template-columns: 5fr 7fr; gap: 1.25rem; padding: 1.25rem; }

/* The banner: the headline in the sky, the sun behind the city, and the money in the ground below. */
.banner { --drawing: 32rem; grid-column: 1 / -1; overflow: hidden; background: var(--scene-sky); border: 1px solid var(--border); border-radius: var(--radius-card); }
/* Three eighths of the drawing are below its horizon. This puts the horizon on the lower edge of the sky. */
.city { position: absolute; bottom: calc(-0.375 * var(--drawing)); left: 78%; width: calc(0.8 * var(--drawing)); height: var(--drawing); translate: -50% 0; }
.sky { position: relative; display: grid; align-content: start; gap: var(--space-16); padding: var(--space-24) var(--space-32) 9.5rem; }
.title, .statement { position: relative; }
.title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-16); }
h1 { font-size: var(--size-title); letter-spacing: 0; }
.statement { max-width: 64%; font-size: var(--size-hero); font-weight: 600; letter-spacing: -0.03em; line-height: 1.05; text-wrap: balance; }
/* The shadow covers the seam between the houses and the ground. */
.ground { position: relative; min-height: 8rem; background: var(--scene-city); box-shadow: 0 -3px var(--scene-city); }
.dark { color-scheme: dark; display: grid; grid-template-columns: 1fr auto; align-items: start; gap: var(--space-48); padding: var(--space-16) var(--space-32) var(--space-24); color: var(--text); }
.clock { display: grid; min-width: 13rem; padding-left: var(--space-24); border-left: 1px solid var(--outline); color: var(--muted); font-variant-numeric: tabular-nums; }
.clock strong { color: var(--text); font-size: var(--size-statement); letter-spacing: -0.02em; line-height: 1.25; }

/* Rows that open something */
.rows { flex: 1; display: grid; grid-auto-rows: 1fr; }
.rows a, .banks a { display: flex; align-items: center; gap: var(--space-16); height: 100%; padding: var(--space-12) var(--gutter); border-top: 1px solid var(--border); color: var(--text); text-decoration: none; transition: background-color var(--motion); }
.rows a:hover, .banks a:hover { background: var(--hover); }
.rows a:focus-visible, .banks a:focus-visible, .cost:focus-visible { outline-offset: -3px; }
.rows a > .icon { color: var(--muted); transition: translate var(--motion); }
.rows a:hover > .icon { color: var(--primary); translate: 3px 0; }
.rows.urgent { grid-auto-rows: auto; align-content: start; }
.urgent a { padding-block: var(--space-16); }
.tile { flex: none; display: grid; place-items: center; min-width: 3.25rem; height: 3.25rem; padding-inline: var(--space-8); border-radius: 10px; font-size: var(--size-title); font-weight: 600; font-variant-numeric: tabular-nums; }
.tile.warn { background: color-mix(in srgb, var(--warning) 14%, var(--surface)); color: var(--warning); }
.tile.bad { background: color-mix(in srgb, var(--critical) 12%, var(--surface)); color: var(--critical); }
.tile.calm { background: color-mix(in srgb, var(--primary) 13%, var(--surface)); color: var(--primary); }
.words { flex: 1; display: grid; }
.words strong { font-size: var(--size-reading); }
.words .muted { font-size: var(--size-small); }
.quiet { flex: 1; display: grid; justify-items: center; align-content: center; gap: var(--space-4); padding: var(--space-32) var(--gutter); border-top: 1px solid var(--border); text-align: center; }
.quiet > .icon { margin-bottom: var(--space-4); color: var(--success); }

.card > :deep(.data) { flex: 1; }
.case { flex: 1; display: grid; gap: var(--space-4); }
.top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-8); }
.top > strong { font-size: var(--size-reading); }
.sum { margin-left: auto; font-variant-numeric: tabular-nums; }
.reason { display: -webkit-box; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.case > .bar { margin-top: var(--space-4); }

.cases { display: flex; align-items: center; gap: var(--space-32); padding: var(--space-8) var(--gutter) var(--space-24); }
.key { flex: 1; display: grid; gap: var(--space-4); }
.key a { display: flex; align-items: center; gap: var(--space-8); min-height: 2.5rem; border-bottom: 1px solid var(--border); color: var(--text); text-decoration: none; }
.key a:hover { color: var(--primary); }
.key strong { margin-left: auto; font-size: var(--size-title); }
.key i { width: 12px; height: 12px; background: var(--outline); border-radius: 3px; }
.key i.open { background: var(--primary); }
.endings { flex: 1; padding: var(--space-16) var(--gutter) var(--space-24); border-top: 1px solid var(--border); }
.endings h3 { margin-bottom: var(--space-12); color: var(--muted); font-size: var(--size-small); font-weight: 400; }
.endings ul { display: grid; gap: var(--space-12); }
.endings a { display: flex; justify-content: space-between; color: var(--text); text-decoration: none; }
.endings a:hover strong { color: var(--primary); }
.cost { display: flex; align-items: center; gap: var(--space-12); padding: var(--space-16) var(--gutter); background: var(--inset); border-top: 1px solid var(--border); color: var(--text); text-decoration: none; }
.cost > .icon { color: var(--primary); }
.cost strong { margin-left: auto; font-size: var(--size-reading); font-variant-numeric: tabular-nums; }
.cost:hover strong { color: var(--primary); }

.banks { flex: 1; display: grid; grid-auto-rows: 1fr; }
.banks a { display: grid; grid-template-columns: 1.4fr 1fr 1.3fr; gap: var(--space-24); padding-block: var(--space-16); }
.name { display: grid; line-height: 1.4; }
.name > :not(strong) { font-size: var(--size-small); }
.measure { font-variant-numeric: tabular-nums; white-space: nowrap; }

.blank { display: block; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-card); animation: wait 1.2s ease-in-out infinite alternate; }
.blank { height: 18rem; }
.blank.row { height: 4rem; margin: 0 1.5rem var(--space-12); background: var(--border); border: 0; border-radius: var(--radius-control); }
@keyframes wait { to { opacity: 0.5; } }

@container page (max-width: 899px) {
  .board { grid-template-columns: minmax(0, 1fr); }
}
@container page (max-width: 719px) {
  .board { gap: var(--space-12); padding: var(--space-12); }
  .banner { --drawing: 17rem; }
  .sky { padding: var(--space-16) var(--space-16) 6.5rem; }
  .statement { max-width: none; }
  .dark { grid-template-columns: minmax(0, 1fr); gap: var(--space-16); padding: var(--space-16); }
  .clock { min-width: 0; padding: var(--space-12) 0 0; border-top: 1px solid var(--outline); border-left: 0; }
  .sum { width: 100%; margin-left: 0; }
  .cases { gap: var(--space-24); }
  .banks a { grid-template-columns: 1fr 1fr; gap: var(--space-8) var(--space-24); }
  .name { grid-column: 1 / -1; grid-template-columns: 1fr auto; align-items: baseline; }
}
</style>
