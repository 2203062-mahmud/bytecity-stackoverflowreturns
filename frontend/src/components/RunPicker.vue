<script setup lang="ts">
import { useRuns, useSelectedRun } from '@/composables/useRuns'
import { RUN_STATUS, labelOf } from '@/lib/domain'
import { dateTime } from '@/lib/format'

const runs = useRuns()
const { runId, selectRun } = useSelectedRun()
</script>

<template>
  <label class="form">
    <span class="soft">Run</span>
    <select :value="runId ?? ''" @change="selectRun(($event.target as HTMLSelectElement).value || null)">
      <option value="">Latest</option>
      <option v-for="run in runs.data?.items" :key="run.run_id" :value="run.run_id">
        {{ run.city_run_id }}, {{ dateTime(run.starts_at) }} ({{ labelOf(RUN_STATUS, run.status).text }})
      </option>
    </select>
  </label>
</template>
