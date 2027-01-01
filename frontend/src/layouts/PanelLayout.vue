<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { useRoute } from 'vue-router'
import PhoneBars from '@/components/PhoneBars.vue'
import SideBar from '@/components/SideBar.vue'
import { usePanel } from '@/composables/usePanel'
import { useCityNow, useRuns } from '@/composables/useRuns'
import { useScreen } from '@/composables/useScreen'
import { ADMIN_LINKS, BANK_LINKS } from '@/lib/panelLinks'

const route = useRoute()
const { isAdmin, title } = usePanel()
const { isPhone } = useScreen()
const content = useTemplateRef<HTMLElement>('content')
const runs = useRuns()
const cityNow = useCityNow(runs)
const groups = computed(() => (isAdmin.value ? ADMIN_LINKS : BANK_LINKS))
</script>

<template>
  <div class="panel">
    <a class="skip" href="#content" @click.prevent="content?.focus()">Skip to content</a>
    <header>
      <component :is="isPhone ? PhoneBars : SideBar" :title="title" :groups="groups" :runs="runs" :city-now="cityNow" />
    </header>
    <main id="content" ref="content" tabindex="-1">
      <!-- Keyed by path, so opening another case starts a fresh page instead of reusing the old one. -->
      <RouterView v-slot="{ Component }">
        <component :is="Component" :key="route.path" />
      </RouterView>
    </main>
  </div>
</template>

<style scoped>
.skip { position: absolute; z-index: 30; top: var(--space-8); left: var(--space-8); padding: var(--space-8) var(--space-12); background: var(--raised); border-radius: var(--radius-control); translate: 0 -200%; }
.skip:focus { translate: 0; }
.panel { display: flex; min-height: 100dvh; }
/* Pages adapt to the room that the sidebar leaves them, with `@container page`. */
main { flex: 1; display: grid; container: page / inline-size; }
main > :deep(*) { grid-area: 1 / 1; align-content: start; }
@media (max-width: 639px) {
  .panel { flex-direction: column; }
  main { padding-bottom: calc(4rem + env(safe-area-inset-bottom)); }
}
</style>
