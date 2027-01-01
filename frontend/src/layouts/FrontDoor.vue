<script setup lang="ts">
import SunsetCity from '@/components/SunsetCity.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
</script>

<!-- The frame of every page outside the two panels: signing in, waiting for access, and when something is missing. -->
<template>
  <div class="door">
    <div class="scene"><SunsetCity /></div>
    <main><slot /></main>
    <ThemeToggle class="toggle" />
  </div>
</template>

<style scoped>
/* 70 to 30, unless that would leave the form too narrow to use. */
.door { position: relative; display: grid; grid-template-columns: 7fr minmax(22rem, 3fr); min-height: 100svh; }
.toggle { position: absolute; top: var(--space-12); right: var(--space-12); }
.scene { position: sticky; top: 0; height: 100svh; overflow: hidden; background: var(--scene-sky); }
main { --control-height: 3rem; --radius-control: 8px; display: grid; grid-template-columns: minmax(0, 24rem); place-content: center; gap: var(--space-24); padding: var(--space-64) var(--gutter) var(--space-48); font-size: var(--size-reading); }

main :deep(h1) { font-size: var(--size-display); letter-spacing: -0.02em; line-height: 1.1; text-wrap: balance; }
main :deep(hgroup) { display: grid; gap: var(--space-8); }
main :deep(hgroup p) { color: var(--muted); line-height: 1.5; }
main :deep(form) { display: grid; gap: var(--space-16); }
main :deep(form > button) { margin-top: var(--space-8); }

@media (max-width: 719px) {
  .door { grid-template: clamp(10rem, 30svh, 15rem) 1fr / 1fr; }
  .scene { position: static; height: auto; }
  /* A short, wide band shows the sun and its reflection, without the empty sky above and water below. */
  .scene > :deep(svg) { height: 150%; translate: 0 -11%; }
  main { align-content: start; padding-top: var(--space-32); }
  main :deep(h1) { font-size: 2.25rem; }
}
</style>
