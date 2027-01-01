<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useOverview } from '@/composables/useAdmin'
import { BANK_NAMES, OUTCOME, RUN_STATUS } from '@/lib/domain'
import { count, dateTime, taka, usd } from '@/lib/format'

const overview = useOverview()
</script>

<template>
  <div class="stack">
    <h1>Overview</h1>
    <DataState v-slot="{ data }" :resource="overview" not-found="No run yet. Activity appears here when one starts.">
      <p class="row">
        <StatusBadge :labels="RUN_STATUS" :value="data.status" />
        <span>City time {{ dateTime(data.city_now) }}</span>
      </p>
      <dl class="figures box">
        <div><dt>Open cases</dt><dd>{{ count(data.cases.open) }}</dd></div>
        <div><dt>Closed cases</dt><dd>{{ count(data.cases.closed) }}</dd></div>
        <div><dt>Unsure</dt><dd><RouterLink to="/admin/cases?attention=UNSURE">{{ count(data.cases.unsure) }}</RouterLink></dd></div>
        <div><dt>Failures</dt><dd><RouterLink to="/admin/failures">{{ count(data.failures) }}</RouterLink></dd></div>
        <div><dt>AI cost</dt><dd><RouterLink to="/admin/costs">{{ usd(data.llm_cost_usd) }}</RouterLink></dd></div>
      </dl>
      <dl class="figures box">
        <div><dt>Stolen</dt><dd>{{ taka(data.money.stolen) }}</dd></div>
        <div><dt>Frozen</dt><dd>{{ taka(data.money.frozen) }}</dd></div>
        <div><dt>Cashed out</dt><dd>{{ taka(data.money.cashed_out) }}</dd></div>
      </dl>
      <section class="stack">
        <h2>Banks</h2>
        <div class="box scroll">
          <table>
            <thead><tr><th>Bank</th><th class="number">Cases</th><th class="number">Frozen</th><th>Last error</th></tr></thead>
            <tbody>
              <tr v-for="row in data.banks" :key="row.bank">
                <td><RouterLink :to="`/admin/cases?bank=${row.bank}`">{{ BANK_NAMES[row.bank] }}</RouterLink></td>
                <td class="number">{{ count(row.cases) }}</td>
                <td class="number">{{ taka(row.frozen) }}</td>
                <td>{{ dateTime(row.last_error_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <section class="stack">
        <h2>How cases ended</h2>
        <ul class="row">
          <li v-for="(total, outcome) in data.outcomes" :key="outcome" class="row">
            <StatusBadge :labels="OUTCOME" :value="outcome" /> {{ count(total) }}
          </li>
        </ul>
      </section>
    </DataState>
  </div>
</template>
