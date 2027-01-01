<template>
  <!-- The same shape as the case page, so nothing jumps when the data arrives. -->
  <div class="skeleton" aria-hidden="true">
    <div class="band">
      <i style="width: 16rem; height: 1.25rem" />
      <i style="width: 22rem" />
      <i style="width: min(38rem, 90%); height: 3.25rem; margin-top: 1rem" />
      <i style="height: 28px; margin-top: 0.75rem" />
      <i style="width: 26rem; height: 2.5rem" />
    </div>
    <div class="columns">
      <div><i v-for="width in [60, 85, 70, 90, 55, 75]" :key="width" :style="{ width: `${width}%` }" /></div>
      <div><i v-for="width in [45, 95, 80, 50, 90]" :key="width" :style="{ width: `${width}%` }" /></div>
    </div>
  </div>
</template>

<style scoped>
.band, .columns > div { display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; gap: var(--space-12); padding: var(--space-8) var(--gutter) var(--space-32); }
.band { background: var(--band); border-bottom: 1px solid var(--border); }
.columns { display: grid; grid-template-columns: 1fr clamp(22rem, 27cqi, 32rem); }
.columns > div { gap: var(--space-24); padding-block: var(--space-32); }
i { display: block; max-width: 100%; height: 1rem; background: var(--border); border-radius: 2px; animation: wait 1.2s ease-in-out infinite alternate; }
.band > i { background: var(--outline); opacity: 0.35; animation-name: wait-band; }
@keyframes wait { to { opacity: 0.45; } }
@keyframes wait-band { to { opacity: 0.18; } }
@container page (max-width: 959px) { .columns { grid-template-columns: 1fr; } .columns > div + div { display: none; } }
</style>
