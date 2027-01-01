<script setup lang="ts">
import { useCityNow, useRuns, useSelectedRun } from '@/composables/useRuns'
import { RUN_STATUS, labelOf } from '@/lib/domain'
import { dateTime, timeOnly } from '@/lib/format'

const runs = useRuns()
const cityNow = useCityNow(runs)
const { runId, selectRun } = useSelectedRun()
</script>

<template>
  <div class="run">
    <p v-if="cityNow" class="clock"><span class="muted">City time</span> <time :datetime="cityNow">{{ timeOnly(cityNow) }}</time></p>
    <select aria-label="Run" :value="runId ?? ''" @change="selectRun(($event.target as HTMLSelectElement).value || null)">
      <option value="">Latest run</option>
      <option v-for="run in runs.data?.items" :key="run.run_id" :value="run.run_id">
        {{ run.city_run_id }}, {{ dateTime(run.starts_at) }} ({{ labelOf(RUN_STATUS, run.status).text }})
      </option>
    </select>
  </div>
</template>

<style scoped>
.run { display: flex; align-items: center; gap: var(--space-16); }
.clock { white-space: nowrap; }
select { width: 8rem; }
@media (max-width: 639px) { .clock { display: none; } select { width: 7.5rem; } }
</style>
