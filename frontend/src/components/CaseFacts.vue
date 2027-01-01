<script setup lang="ts">
import DataState from './DataState.vue'
import StatusText from './StatusText.vue'
import TimeLeft from './TimeLeft.vue'
import { usePanel } from '@/composables/usePanel'
import type { Resource } from '@/composables/useResource'
import {
  ACCOUNT_ROLE, BANK_NAMES, FREEZE_KIND, FREEZE_STATUS, LINK_REASON, OUTCOME, VERDICT, humanise, labelOf,
} from '@/lib/domain'
import { dateTime, taka, timeOnly, usd } from '@/lib/format'
import { plainWords } from '@/lib/plainWords'
import type { CaseDetail, CaseLinks, CaseMessage } from '@/lib/types'

/** The people, freezes and accounts of a case, beside its steps. */
defineProps<{ detail: CaseDetail; links: Resource<CaseLinks>; quiet: boolean }>()
const { isAdmin, casePath, documentPath } = usePanel()

const languageOf = ({ language }: CaseMessage) => ({ BANGLA: 'bn', BANGLISH: 'bn-Latn' })[language] ?? 'en'
</script>

<template>
  <div class="facts">
    <section v-if="detail.summary || detail.messages?.length">
      <h2>What the caller said</h2>
      <p v-if="detail.summary">{{ detail.summary }}</p>
      <figure v-for="message in detail.messages" :key="message.message_id">
        <figcaption class="muted">{{ message.customer_name }}, {{ timeOnly(message.at) }}</figcaption>
        <blockquote class="as-written" :lang="languageOf(message)">{{ message.text }}</blockquote>
      </figure>
    </section>
    <section v-if="detail.message_to_caller">
      <h2>Message to the caller</h2>
      <p class="as-written">{{ detail.message_to_caller }}</p>
    </section>
    <section v-if="detail.report_to_bank">
      <h2>Report to the bank</h2>
      <p class="as-written">{{ plainWords(detail.report_to_bank) }}</p>
    </section>

    <section>
      <h2>Freezes</h2>
      <p v-if="!detail.freezes.length" class="muted">{{ isAdmin ? 'No freeze in this case.' : 'No freeze at your bank in this case.' }}</p>
      <ul v-else class="list">
        <li v-for="freeze in detail.freezes" :key="freeze.freeze_id">
          <p class="pair"><strong>{{ taka(freeze.amount) }}</strong><StatusText :labels="FREEZE_STATUS" :value="freeze.status" /></p>
          <p>{{ freeze.account }}, {{ BANK_NAMES[freeze.bank] }}</p>
          <p class="pair">
            <span>{{ labelOf(FREEZE_KIND, freeze.kind).text }}<template v-if="freeze.expires_at">, ends at {{ timeOnly(freeze.expires_at) }}</template></span>
            <TimeLeft :freeze="freeze" :city-now="detail.city_now" />
          </p>
          <p v-if="freeze.needs?.length">Still needed: {{ freeze.needs.map(humanise).join(', ').toLowerCase() }}</p>
          <p class="muted">{{ freeze.freeze_id }}, under rule <RouterLink :to="documentPath(freeze.basis)">{{ freeze.basis }}</RouterLink></p>
        </li>
      </ul>
    </section>

    <section>
      <h2>Accounts</h2>
      <p v-if="!detail.accounts.length" class="muted">No account looked at yet.</p>
      <ul v-else class="list">
        <li v-for="account in detail.accounts" :key="`${account.bank} ${account.account} ${account.role}`">
          <p class="pair">
            <span><strong>{{ account.account }}</strong>, {{ BANK_NAMES[account.bank] }}</span>
            <StatusText v-if="account.verdict" :labels="VERDICT" :value="account.verdict" />
          </p>
          <p class="muted">
            {{ labelOf(ACCOUNT_ROLE, account.role).text }}<template v-if="account.stolen_received">: {{ taka(account.stolen_received) }} in, {{ taka(account.stolen_left) }} still there</template>
          </p>
        </li>
      </ul>
    </section>

    <section>
      <h2>Linked cases</h2>
      <DataState
        v-slot="{ data }" :resource="links" :quiet="quiet" empty="No linked cases."
        :is-empty="(linked) => !linked.items.length && !linked.hidden_count"
      >
        <ul v-if="data.items.length" class="list">
          <li v-for="link in data.items" :key="link.case_id">
            <p class="pair">
              <RouterLink :to="casePath(link.case_id)">{{ link.city_case_id }}</RouterLink>
              <StatusText v-if="link.outcome" :labels="OUTCOME" :value="link.outcome" />
            </p>
            <p class="muted">{{ labelOf(LINK_REASON, link.reason).text }}, {{ link.account }}</p>
          </li>
        </ul>
        <p v-if="data.hidden_count" class="muted">
          {{ data.hidden_count }} linked {{ data.hidden_count === 1 ? 'case' : 'cases' }} {{ isAdmin ? 'not shown' : "that your bank isn't involved in" }}.
        </p>
      </DataState>
    </section>

    <section>
      <h2>About this case</h2>
      <dl>
        <div><dt>Opened</dt><dd>{{ dateTime(detail.opened_at) }}</dd></div>
        <div v-if="detail.closed_at"><dt>Closed</dt><dd>{{ dateTime(detail.closed_at) }}</dd></div>
        <div><dt>Caller's bank</dt><dd>{{ BANK_NAMES[detail.caller_bank] }}</dd></div>
        <div><dt>Banks involved</dt><dd>{{ detail.banks_involved.map((bank) => BANK_NAMES[bank]).join(', ') }}</dd></div>
        <div v-if="detail.llm_cost_usd"><dt>AI cost</dt><dd>{{ usd(detail.llm_cost_usd) }}</dd></div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.facts { display: grid; align-content: start; gap: var(--space-24); padding: var(--space-24) var(--gutter) var(--space-48); background: var(--inset); overflow-wrap: anywhere; }
section { display: grid; gap: var(--space-8); }
section + section { padding-top: var(--space-24); border-top: 1px solid var(--border); }
.list + p { margin-top: var(--space-16); }
blockquote { font-size: var(--size-reading); line-height: 1.5; }
blockquote:lang(bn) { line-height: 1.7; }
.list { display: grid; gap: var(--space-16); }
.pair { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0 var(--space-16); }
strong { font-variant-numeric: tabular-nums; }
dl { display: grid; gap: var(--space-4); }
dl > div { display: grid; grid-template-columns: 8rem 1fr; gap: var(--space-16); }
dt { color: var(--muted); }
</style>
