<script setup lang="ts">
import { useRoute } from 'vue-router'
import AccountMenu from './AccountMenu.vue'
import AppIcon from './AppIcon.vue'
import MenuButton from './MenuButton.vue'
import PendingOfficers from './PendingOfficers.vue'
import RunClock from './RunClock.vue'
import SunMark from './SunMark.vue'
import type { Resource } from '@/composables/useResource'
import { useSidebar } from '@/composables/useSidebar'
import { timeOnly } from '@/lib/format'
import { isCurrentLink, type LinkGroup } from '@/lib/panelLinks'
import type { Page, Run } from '@/lib/types'

defineProps<{ title: string; groups: LinkGroup[]; runs: Resource<Page<Run>>; cityNow: string | null }>()
const route = useRoute()
const { isSmall, canFold, toggleFold } = useSidebar()
</script>

<template>
  <div class="side" :class="{ small: isSmall }">
    <div class="inside">
      <div class="brand">
        <RouterLink :to="groups[0]!.links[0]!.to" :aria-label="isSmall ? `Golden Hour, ${title}` : undefined">
          <SunMark :size="34" />
          <span v-if="!isSmall" class="words"><strong>Golden Hour</strong><span class="muted">{{ title }}</span></span>
        </RouterLink>
        <button v-if="canFold" type="button" class="quiet icon-only fold" :aria-label="isSmall ? 'Show the full menu' : 'Show only icons'" :title="isSmall ? 'Show the full menu' : 'Show only icons'" @click="toggleFold">
          <AppIcon name="panel-left" :size="20" />
        </button>
      </div>

      <MenuButton v-if="isSmall" class="clock" label="City time and run">
        <template #button><AppIcon name="clock" :size="20" /><span>{{ cityNow ? timeOnly(cityNow).replace(/ .M$/, '') : 'Run' }}</span></template>
        <RunClock :runs="runs" />
      </MenuButton>
      <RunClock v-else class="city" :runs="runs" />

      <nav aria-label="Main">
        <div v-for="group in groups" :key="group.name" class="group">
          <p v-if="!isSmall" class="group-name">{{ group.name }}</p>
          <ul :aria-label="group.name">
            <li v-for="link in group.links" :key="link.to">
              <RouterLink :to="link.to" :aria-current="isCurrentLink(link, route.path) ? 'page' : undefined">
                <AppIcon :name="link.icon" :size="20" />
                <span class="name">{{ link.text }}</span>
                <PendingOfficers v-if="link.to === '/admin/banks'" />
              </RouterLink>
            </li>
          </ul>
        </div>
      </nav>

      <div class="foot"><AccountMenu :small="isSmall" /></div>
    </div>
  </div>
</template>

<style scoped>
.side { position: sticky; z-index: 10; top: 0; width: 16.5rem; height: 100dvh; background: var(--bar); }
.side.small { width: 4.5rem; }
.inside { display: flex; flex-direction: column; height: 100%; border-right: 1px solid var(--border); }

.brand { display: flex; align-items: center; justify-content: space-between; gap: var(--space-8); padding: var(--space-16) var(--space-12) var(--space-16) var(--space-16); }
.brand > a { display: flex; align-items: center; gap: var(--space-12); color: var(--text); text-decoration: none; }
.words { display: grid; line-height: 1.3; }
.words strong { font-size: var(--size-reading); letter-spacing: -0.01em; }
.words .muted { overflow: hidden; font-size: var(--size-small); text-overflow: ellipsis; white-space: nowrap; }
.fold { flex: none; color: var(--muted); }
.fold:hover:enabled { background: var(--bar-hover); color: var(--text); }

.city { margin-inline: var(--space-12); background: var(--bar-tile); border: 1px solid var(--border); border-radius: var(--radius-float); }

nav { flex: 1; min-height: 0; padding: var(--space-8) var(--space-12); overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--outline) transparent; }
.group { padding-top: var(--space-12); }
.group-name { padding: var(--space-4) var(--space-12) var(--space-8); color: var(--muted); font-size: var(--size-caption); }
ul { display: grid; gap: 2px; }
nav a { position: relative; display: flex; align-items: center; gap: var(--space-12); min-height: 2.75rem; padding-inline: var(--space-12); border-radius: var(--radius-float); color: var(--muted); text-decoration: none; transition: background-color var(--motion), color var(--motion); }
nav a:hover { background: var(--bar-hover); color: var(--text); }
nav a[aria-current] { background: var(--bar-current); color: var(--text); font-weight: 600; }
nav a[aria-current] > .icon { color: var(--primary); }
nav a[aria-current]::before { content: ''; position: absolute; inset: 8px auto 8px calc(-1 * var(--space-12)); width: 3px; background: var(--primary); border-radius: 0 2px 2px 0; }
nav a:focus-visible { outline-offset: -2px; }
nav :deep(.waiting) { margin-left: auto; }

.foot { padding: var(--space-8) var(--space-12) var(--space-12); border-top: 1px solid var(--border); }
.foot :deep(.float) { top: auto; right: auto; bottom: calc(100% + var(--space-8)); left: 0; width: 100%; }

/* Only icons. A link's name appears next to it, for the mouse and for the keyboard. */
.small .brand { flex-direction: column; padding-inline: 0; }
.small nav { overflow: visible; }
.small .group + .group { margin-top: var(--space-12); border-top: 1px solid var(--border); }
.small nav a { justify-content: center; width: 3rem; height: 3rem; padding: 0; }
.small .name { position: absolute; z-index: 20; left: calc(100% + 1.25rem); padding: var(--space-4) var(--space-12); pointer-events: none; opacity: 0; background: var(--raised); border: 1px solid var(--border); border-radius: var(--radius-control); color: var(--text); font-weight: 400; white-space: nowrap; transition: opacity var(--motion); }
.small nav a:hover > .name, .small nav a:focus-visible > .name { opacity: 1; }
.small nav :deep(.waiting) { position: absolute; top: 2px; right: 0; }
.clock { margin-inline: var(--space-12); }
.clock > :deep(button) { flex-direction: column; gap: 2px; width: 3rem; height: 3.5rem; padding: 0; background: var(--bar-tile); border-color: var(--border); border-radius: var(--radius-float); font-size: var(--size-caption); font-variant-numeric: tabular-nums; }
.clock > :deep(button:hover) { background: var(--bar-hover); }
.clock :deep(.float) { top: 0; right: auto; left: calc(100% + 1.25rem); }
.small .foot :deep(.float) { bottom: 0; left: calc(100% + 1.25rem); width: 17rem; }
@media (max-height: 640px) { .small nav { overflow-y: auto; } }
</style>
