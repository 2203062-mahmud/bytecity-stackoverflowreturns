<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import { useCosts } from '@/composables/useAdmin'
import { usePanel } from '@/composables/usePanel'
import { count, usd } from '@/lib/format'

const costs = useCosts()
const { casePath } = usePanel()
</script>

<template>
  <div class="stack">
    <h1>AI cost</h1>
    <p class="soft">Estimates from token counts.</p>
    <DataState v-slot="{ data }" :resource="costs" not-found="No run yet. Costs appear here when one starts.">
      <dl class="figures box">
        <div><dt>Total</dt><dd>{{ usd(data.total_usd) }}</dd></div>
        <div><dt>Cases</dt><dd>{{ usd(data.cases_usd) }}</dd></div>
        <div><dt>Replies without a case</dt><dd>{{ usd(data.no_case_usd) }}</dd></div>
        <div><dt>Preparing documents</dt><dd>{{ usd(data.shared_usd) }}</dd></div>
      </dl>
      <section class="stack">
        <h2>By case</h2>
        <div class="box scroll">
          <table>
            <thead><tr><th>Case</th><th class="number">Calls</th><th class="number">Cost</th></tr></thead>
            <tbody>
              <tr v-for="row in data.by_case" :key="row.case_id">
                <td><RouterLink :to="casePath(row.case_id)">{{ row.city_case_id }}</RouterLink></td>
                <td class="number">{{ count(row.calls) }}</td>
                <td class="number">{{ usd(row.cost_usd) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <section class="stack">
        <h2>By model</h2>
        <div class="box scroll">
          <table>
            <thead>
              <tr><th>Model</th><th class="number">Calls</th><th class="number">Tokens in</th><th class="number">Tokens out</th><th class="number">Cost</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in data.by_model" :key="row.model">
                <td>{{ row.model }}</td>
                <td class="number">{{ count(row.calls) }}</td>
                <td class="number">{{ count(row.input_tokens) }}</td>
                <td class="number">{{ count(row.output_tokens) }}</td>
                <td class="number">{{ usd(row.cost_usd) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </DataState>
  </div>
</template>
