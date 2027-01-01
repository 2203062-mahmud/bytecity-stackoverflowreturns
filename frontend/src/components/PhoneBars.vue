<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AccountMenu from './AccountMenu.vue'
import AppIcon from './AppIcon.vue'
import MenuButton from './MenuButton.vue'
import PendingOfficers from './PendingOfficers.vue'
import RunClock from './RunClock.vue'
import SunMark from './SunMark.vue'
import type { Resource } from '@/composables/useResource'
import { timeOnly } from '@/lib/format'
import { isCurrentLink, type LinkGroup } from '@/lib/panelLinks'
import type { Page, Run } from '@/lib/types'

/** The sidebar's parts on a phone: the clock and the account on top, and the pages within reach of the thumb. */
const props = defineProps<{ title: string; groups: LinkGroup[]; runs: Resource<Page<Run>>; cityNow: string | null }>()
const route = useRoute()
const links = computed(() => props.groups.flatMap((group) => group.links))
const mainLinks = computed(() => links.value.filter((link) => !link.isExtra))
const extraLinks = computed(() => links.value.filter((link) => link.isExtra))
const isCurrent = (link: (typeof links.value)[number]) => isCurrentLink(link, route.path)
</script>

<template>
  <div class="top">
    <div class="inside">
      <RouterLink class="brand" :to="links[0]!.to">
        <SunMark :size="30" /><span class="words"><strong>Golden Hour</strong><span class="muted">{{ title }}</span></span>
      </RouterLink>
      <MenuButton class="clock" label="City time and run">
        <template #button><AppIcon name="clock" :size="18" />{{ cityNow ? timeOnly(cityNow) : 'Run' }}</template>
        <RunClock :runs="runs" />
      </MenuButton>
      <AccountMenu small />
    </div>
  </div>
  <nav aria-label="Main">
    <ul>
      <li v-for="link in mainLinks" :key="link.to">
        <RouterLink :to="link.to" :aria-current="isCurrent(link) ? 'page' : undefined">
          <span class="mark"><AppIcon :name="link.icon" :size="22" /></span>{{ link.text }}
          <PendingOfficers v-if="link.to === '/admin/banks'" />
        </RouterLink>
      </li>
      <li v-if="extraLinks.length">
        <MenuButton class="more" :class="{ current: extraLinks.some(isCurrent) }" label="More pages">
          <template #button><span class="mark"><AppIcon name="ellipsis" :size="22" /></span><span aria-hidden="true">More</span></template>
          <ul class="extra">
            <li v-for="link in extraLinks" :key="link.to">
              <RouterLink :to="link.to" :aria-current="isCurrent(link) ? 'page' : undefined"><AppIcon :name="link.icon" :size="20" />{{ link.text }}</RouterLink>
            </li>
          </ul>
        </MenuButton>
      </li>
    </ul>
  </nav>
</template>

<style scoped>
.top, nav { z-index: 10; background: var(--bar); }
.top { position: relative; border-bottom: 1px solid var(--border); }
.top > .inside { display: flex; align-items: center; gap: var(--space-8); height: 4rem; padding-inline: var(--gutter) var(--space-8); }
.brand { flex: 1; display: flex; align-items: center; gap: var(--space-12); color: var(--text); text-decoration: none; }
.words { display: grid; line-height: 1.3; white-space: nowrap; }
.words .muted { overflow: hidden; font-size: var(--size-caption); text-overflow: ellipsis; }
.clock > :deep(button) { gap: var(--space-4); padding-inline: var(--space-12); background: var(--bar-tile); border-color: var(--border); font-weight: 400; font-variant-numeric: tabular-nums; }
.clock :deep(.float) { right: -3.5rem; }

nav { position: fixed; inset: auto 0 0; border-top: 1px solid var(--border); padding-bottom: env(safe-area-inset-bottom); }
nav > ul { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; height: 4rem; }
nav > ul > li > a, .more > :deep(button) { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; width: 100%; height: 4rem; padding: 0; background: none !important; border: 0; border-radius: 0; color: var(--muted); font-size: var(--size-caption); font-weight: 400; text-decoration: none; }
.mark { display: grid; place-items: center; width: 3.25rem; height: 1.75rem; border-radius: var(--radius-float); transition: background-color var(--motion); }
nav > ul > li > a[aria-current], .more.current > :deep(button) { color: var(--text); font-weight: 600; }
a[aria-current] > .mark, .more.current .mark { background: var(--bar-current); color: var(--primary); }
nav a:focus-visible, .more > :deep(button:focus-visible) { outline-offset: -2px; }
nav :deep(.waiting) { position: absolute; top: 4px; left: calc(50% + 10px); }
.more :deep(.float) { top: auto; right: var(--space-8); bottom: calc(100% + var(--space-8)); min-width: 13rem; }
.extra a { display: flex; align-items: center; gap: var(--space-12); min-height: 3rem; padding-inline: var(--space-16); color: var(--text); text-decoration: none; }
.extra a[aria-current] { color: var(--primary); font-weight: 600; }
.extra li + li { border-top: 1px solid var(--border); }
</style>
