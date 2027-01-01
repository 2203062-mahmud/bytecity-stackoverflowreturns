<template>
  <!-- The same shape as the case page, so nothing jumps when the data arrives. -->
  <div class="skeleton" aria-hidden="true">
    <i style="width: 16rem; height: 1.25rem" />
    <i style="width: 22rem" />
    <i style="width: min(34rem, 90%); height: 2.75rem; margin-top: 1.5rem" />
    <i style="height: 20px; margin-top: 1rem" />
    <i style="width: 26rem; height: 2.5rem" />
    <div class="columns">
      <div><i v-for="width in [60, 85, 70, 90, 55, 75]" :key="width" :style="{ width: `${width}%` }" /></div>
      <div><i v-for="width in [45, 95, 80, 50, 90]" :key="width" :style="{ width: `${width}%` }" /></div>
    </div>
  </div>
</template>

<style scoped>
.skeleton, .columns > div { display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; gap: var(--space-12); }
.columns { display: grid; grid-template-columns: 1fr 22rem; gap: var(--space-64); margin-top: var(--space-48); }
.columns > div { gap: var(--space-24); }
i { display: block; max-width: 100%; height: 1rem; background: var(--border); border-radius: 2px; animation: wait 1.2s ease-in-out infinite alternate; }
@keyframes wait { to { opacity: 0.45; } }
@media (max-width: 1023px) { .columns { grid-template-columns: 1fr; } .columns > div + div { display: none; } }
</style>
