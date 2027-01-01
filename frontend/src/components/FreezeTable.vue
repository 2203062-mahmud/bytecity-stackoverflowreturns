<script setup lang="ts">
import StatusBadge from './StatusBadge.vue'
import TimeLeft from './TimeLeft.vue'
import { usePanel } from '@/composables/usePanel'
import { BANK_NAMES, FREEZE_KIND, FREEZE_STATUS, humanise } from '@/lib/domain'
import { NONE, dateTime, taka } from '@/lib/format'
import type { Freeze } from '@/lib/types'

defineProps<{ freezes: Freeze[]; cityNow: string | null; showCase?: boolean }>()
const { casePath, documentPath } = usePanel()
</script>

<template>
  <div class="box scroll">
    <table>
      <thead>
        <tr>
          <th>Freeze</th><th>Bank</th><th>Account</th><th class="number">Amount</th><th>Status</th>
          <th>Ends</th><th>Still needs</th><th>Rule</th><th v-if="showCase">Case</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="freeze in freezes" :key="`${freeze.case_id} ${freeze.freeze_id}`">
          <td>{{ freeze.freeze_id }}</td>
          <td>{{ BANK_NAMES[freeze.bank] }}</td>
          <td>{{ freeze.account }}</td>
          <td class="number">{{ taka(freeze.amount) }}</td>
          <td>
            <span class="row">
              <StatusBadge :labels="FREEZE_STATUS" :value="freeze.status" />
              <StatusBadge :labels="FREEZE_KIND" :value="freeze.kind" />
            </span>
          </td>
          <td>{{ dateTime(freeze.expires_at) }} <TimeLeft :freeze="freeze" :city-now="cityNow" /></td>
          <td>{{ freeze.needs.map(humanise).join(', ') || NONE }}</td>
          <td><RouterLink :to="documentPath(freeze.basis)">{{ freeze.basis }}</RouterLink></td>
          <td v-if="showCase"><RouterLink :to="casePath(freeze.case_id)">Open case</RouterLink></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
