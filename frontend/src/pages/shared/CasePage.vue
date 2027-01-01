<script setup lang="ts">
import CaseTimeline from '@/components/CaseTimeline.vue'
import DataState from '@/components/DataState.vue'
import DecisionCard from '@/components/DecisionCard.vue'
import FreezeTable from '@/components/FreezeTable.vue'
import MoneyFlow from '@/components/MoneyFlow.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useCase } from '@/composables/useCases'
import { usePanel } from '@/composables/usePanel'
import { ACCOUNT_ROLE, ATTENTION, BANK_NAMES, CASE_KIND, CASE_STATE, LINK_REASON, OUTCOME, VERDICT, labelOf } from '@/lib/domain'
import { dateTime, taka, timeOnly, usd } from '@/lib/format'

const props = defineProps<{ caseId: string }>()
const { detail, timeline, moneyMap, links } = useCase(props.caseId)
const { isAdmin, casePath } = usePanel()
</script>

<template>
  <DataState v-slot="{ data }" :resource="detail" not-found="This case doesn't exist, or your bank isn't involved in it.">
    <div class="row">
      <h1>Case {{ data.city_case_id }}</h1>
      <StatusBadge :labels="CASE_KIND" :value="data.kind" />
      <StatusBadge :labels="CASE_STATE" :value="data.state" />
      <StatusBadge v-if="data.outcome" :labels="OUTCOME" :value="data.outcome" />
      <StatusBadge v-for="flag in data.attention" :key="flag" :labels="ATTENTION" :value="flag" />
    </div>
    <p v-if="data.attention_reason">{{ data.attention_reason }}</p>
    <p v-if="data.view === 'TRAIL_BANK'" class="soft">
      Your bank holds an account on this money's trail. The caller's details and other banks' full account numbers are
      hidden, because they belong to another bank's customers.
    </p>

    <dl class="figures box">
      <div><dt>Stolen</dt><dd>{{ taka(data.amount_stolen) }}</dd></div>
      <div><dt>Frozen</dt><dd>{{ taka(data.amount_frozen) }}</dd></div>
      <div><dt>Opened</dt><dd>{{ dateTime(data.opened_at) }}</dd></div>
      <div><dt>Closed</dt><dd>{{ dateTime(data.closed_at) }}</dd></div>
      <div v-if="data.llm_cost_usd !== undefined"><dt>AI cost</dt><dd>{{ usd(data.llm_cost_usd) }}</dd></div>
    </dl>

    <section v-if="data.summary || data.messages?.length" class="box stack">
      <h2>What the caller said</h2>
      <p v-if="data.summary">{{ data.summary }}</p>
      <blockquote v-for="message in data.messages" :key="message.message_id" style="margin: 0">
        <p class="soft">{{ message.customer_name }}, {{ dateTime(message.at) }}</p>
        <p class="text">{{ message.text }}</p>
      </blockquote>
    </section>

    <section class="stack">
      <h2>Decisions</h2>
      <p v-if="!data.decisions.length" class="soft">No decision yet.</p>
      <DecisionCard
        v-for="decision in data.decisions" :key="decision.decision_id" :case-id="caseId" :decision="decision"
        :corrections="data.corrections.filter((one) => one.decision_id === decision.decision_id)"
        @corrected="detail.refresh"
      />
    </section>

    <section class="box stack">
      <h2>Every step</h2>
      <DataState v-slot="{ data: steps }" :resource="timeline" :is-empty="(steps) => steps.length === 0" empty="No steps yet.">
        <CaseTimeline :steps="steps" />
      </DataState>
    </section>

    <section class="stack">
      <h2>Freezes</h2>
      <p v-if="!data.freezes.length" class="soft">
        {{ isAdmin ? 'No freeze in this case.' : 'No freeze at your bank in this case.' }}
      </p>
      <template v-else>
        <p class="soft">City time {{ timeOnly(data.city_now) }}</p>
        <FreezeTable :freezes="data.freezes" :city-now="data.city_now" />
      </template>
    </section>

    <section class="box stack">
      <h2>Where the money went</h2>
      <DataState v-slot="{ data: map }" :resource="moneyMap" :is-empty="(map) => map.edges.length === 0" empty="No stolen money traced.">
        <MoneyFlow :map="map" />
      </DataState>
    </section>

    <section class="stack">
      <h2>Accounts</h2>
      <p v-if="!data.accounts.length" class="soft">No account looked at yet.</p>
      <div v-else class="box scroll">
        <table>
          <thead>
            <tr><th>Account</th><th>Bank</th><th>Role</th><th>Verdict</th><th class="number">Stolen money in</th><th class="number">Still there</th></tr>
          </thead>
          <tbody>
            <tr v-for="account in data.accounts" :key="`${account.bank} ${account.account} ${account.role}`">
              <td>{{ account.account }}</td>
              <td>{{ BANK_NAMES[account.bank] }}</td>
              <td><StatusBadge :labels="ACCOUNT_ROLE" :value="account.role" /></td>
              <td><StatusBadge v-if="account.verdict" :labels="VERDICT" :value="account.verdict" /></td>
              <td class="number">{{ taka(account.stolen_received) }}</td>
              <td class="number">{{ taka(account.stolen_left) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="box stack">
      <h2>Linked cases</h2>
      <DataState
        v-slot="{ data: linked }"
        :resource="links"
        :is-empty="(linked) => !linked.items.length && !linked.hidden_count"
        empty="No linked cases."
      >
        <ul v-if="linked.items.length" class="stack">
          <li v-for="link in linked.items" :key="link.case_id" class="row">
            <RouterLink :to="casePath(link.case_id)">{{ link.city_case_id }}</RouterLink>
            <span>{{ labelOf(LINK_REASON, link.reason).text }}, {{ link.account }}</span>
            <StatusBadge v-if="link.outcome" :labels="OUTCOME" :value="link.outcome" />
          </li>
        </ul>
        <p v-if="linked.hidden_count" class="soft">{{ linked.hidden_count }} more that your bank isn't involved in.</p>
      </DataState>
    </section>

    <section v-if="data.message_to_caller" class="box stack">
      <h2>Message to the caller</h2>
      <p class="text">{{ data.message_to_caller }}</p>
    </section>
    <section v-if="data.report_to_bank" class="box stack">
      <h2>Report to the bank</h2>
      <p class="text">{{ data.report_to_bank }}</p>
    </section>
  </DataState>
</template>
