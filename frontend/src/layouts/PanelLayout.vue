<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { useRoute } from 'vue-router'
import type { IconName } from '@/assets/icons'
import AppIcon from '@/components/AppIcon.vue'
import MenuButton from '@/components/MenuButton.vue'
import PendingOfficers from '@/components/PendingOfficers.vue'
import SunMark from '@/components/SunMark.vue'
import RunPicker from '@/components/RunPicker.vue'
import ThemeChoice from '@/components/ThemeChoice.vue'
import { useAction } from '@/composables/useAction'
import { usePanel } from '@/composables/usePanel'
import { useSession } from '@/composables/useSession'

interface PanelLink {
  to: string
  text: string
  icon: IconName
  /** On a phone, the bar at the bottom has no room for it, so it's under "More". */
  isExtra?: boolean
}
const ADMIN_LINKS: PanelLink[] = [
  { to: '/admin', text: 'Overview', icon: 'gauge' },
  { to: '/admin/cases', text: 'Cases', icon: 'briefcase' },
  { to: '/admin/freezes', text: 'Freezes', icon: 'snowflake' },
  { to: '/admin/failures', text: 'Failures', icon: 'triangle-alert', isExtra: true },
  { to: '/admin/banks', text: 'Banks', icon: 'landmark' },
  { to: '/admin/costs', text: 'AI cost', icon: 'cpu', isExtra: true },
  { to: '/admin/documents', text: 'Documents', icon: 'book-open', isExtra: true },
]
const BANK_LINKS: PanelLink[] = [
  { to: '/bank/cases', text: 'Cases', icon: 'briefcase' },
  { to: '/bank/freezes', text: 'Freezes', icon: 'snowflake' },
  { to: '/bank/notices', text: 'Notices', icon: 'megaphone' },
  { to: '/bank/documents', text: 'Documents', icon: 'book-open' },
]

const route = useRoute()
const { isAdmin, title } = usePanel()
const session = useSession()
const signOut = useAction(session.logout)
const content = useTemplateRef<HTMLElement>('content')

const links = computed(() => (isAdmin.value ? ADMIN_LINKS : BANK_LINKS))
const extraLinks = computed(() => links.value.filter((link) => link.isExtra))
const isCurrent = ({ to }: PanelLink) => route.path === to || (to !== '/admin' && route.path.startsWith(`${to}/`))
</script>

<template>
  <div class="panel">
    <a class="skip" href="#content" @click.prevent="content?.focus()">Skip to content</a>
    <header>
      <div class="bar">
        <RouterLink class="brand" :to="links[0]!.to"><SunMark /><strong>Golden Hour</strong><span>{{ title }}</span></RouterLink>
        <nav aria-label="Main">
          <ul>
            <li v-for="link in links" :key="link.to" :class="{ extra: link.isExtra }">
              <RouterLink :to="link.to" :aria-current="isCurrent(link) ? 'page' : undefined">
                <AppIcon class="on-phone" :name="link.icon" :size="20" />
                <span class="name">{{ link.text }}</span>
                <PendingOfficers v-if="link.to === '/admin/banks'" />
              </RouterLink>
            </li>
            <li v-if="extraLinks.length" class="more">
              <MenuButton label="More pages">
                <template #button>
                  <AppIcon name="ellipsis" :size="20" />
                  <span class="name" :class="{ current: extraLinks.some(isCurrent) }" aria-hidden="true">More</span>
                </template>
                <ul class="more-links">
                  <li v-for="link in extraLinks" :key="link.to">
                    <RouterLink :to="link.to" :aria-current="isCurrent(link) ? 'page' : undefined">
                      <AppIcon :name="link.icon" />{{ link.text }}
                    </RouterLink>
                  </li>
                </ul>
              </MenuButton>
            </li>
          </ul>
        </nav>
        <RunPicker class="run" />
        <MenuButton class="account" label="Your account">
          <template #button><AppIcon name="circle-user" :size="20" /><AppIcon name="chevron-down" /></template>
          <div class="person">
            <strong>{{ session.user.value?.name }}</strong>
            <p class="muted">{{ isAdmin ? 'Admin' : `Officer, ${title}` }}</p>
          </div>
          <div class="person"><ThemeChoice /></div>
          <div class="person">
            <button type="button" :disabled="signOut.busy" @click="signOut.run()">{{ signOut.busy ? 'Signing out…' : 'Sign out' }}</button>
            <p v-if="signOut.error" class="error" role="alert">You're still signed in. {{ signOut.error.message }}</p>
          </div>
        </MenuButton>
      </div>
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
.skip { position: absolute; z-index: 30; top: var(--space-8); left: var(--gutter); padding: var(--space-8) var(--space-12); background: var(--raised); border-radius: var(--radius-control); translate: 0 -200%; }
.skip:focus { translate: 0; }

/* Dark in both themes. Everything inside uses the dark colours, so it needs none of its own. */
header { position: sticky; z-index: 10; top: 0; background: var(--bar); border-bottom: 1px solid var(--bar); }
:root[data-theme='dark'] header { border-bottom-color: var(--border); }
@media (prefers-color-scheme: dark) { :root:not([data-theme='light']) header { border-bottom-color: var(--border); } }
.bar { color-scheme: dark; display: grid; grid-template: 'brand nav run account' 3.5rem / auto 1fr auto auto; align-items: center; gap: 0 var(--space-24); padding-inline: var(--gutter); background: inherit; color: var(--text); }
.brand { grid-area: brand; display: flex; align-items: center; gap: var(--space-8); color: var(--text); text-decoration: none; white-space: nowrap; }
.brand::after { content: ''; width: 1px; height: 1.25rem; margin-left: var(--space-16); background: var(--border); }
.brand span { overflow: hidden; color: var(--muted); text-overflow: ellipsis; }
.run { grid-area: run; }
.account { grid-area: account; }
.account > :deep(button) { gap: var(--space-4); padding-inline: var(--space-4); background: none; border-color: transparent; color: var(--muted); }
.person { padding: var(--space-12) var(--space-16); }
.person + .person { border-top: 1px solid var(--border); }
.person :deep(.choices) { display: grid; }
.person > button { width: 100%; }
.person .error { margin-top: var(--space-8); color: var(--critical); }

nav { grid-area: nav; align-self: stretch; }
nav > ul { display: flex; gap: var(--space-4); height: 100%; margin-left: calc(-1 * var(--space-12)); }
nav > ul > li { display: grid; }
nav > ul > li > a { position: relative; display: flex; align-items: center; gap: var(--space-8); padding-inline: var(--space-12); color: var(--muted); text-decoration: none; white-space: nowrap; transition: color var(--motion); }
nav a:hover { color: var(--text); }
nav > ul > li > a[aria-current] { color: var(--text); font-weight: 600; }
nav > ul > li > a[aria-current]::after { content: ''; position: absolute; inset: auto var(--space-12) -1px; height: 2px; background: var(--primary); }
nav > ul > li > a:focus-visible { outline-offset: -2px; }
.on-phone, .more { display: none; }

.panel { display: flex; flex-direction: column; min-height: 100dvh; }
main { flex: 1; display: grid; }
main > :deep(*) { grid-area: 1 / 1; align-content: start; }

@media (max-width: 1179px) {
  .bar { grid-template: 'brand run account' 3rem 'nav nav nav' 2.5rem / 1fr auto auto; gap: 0 var(--space-16); }
  .brand::after { display: none; }
}
@media (max-width: 639px) {
  header { position: static; }
  .bar { grid-template: 'brand run account' 3.5rem / 1fr auto auto; gap: 0 var(--space-8); }
  .brand { display: grid; grid-template-columns: auto 1fr; gap: 0 var(--space-12); line-height: 1.35; }
  .brand > svg { grid-row: span 2; }
  .brand span { font-size: var(--size-caption); }

  nav { position: fixed; z-index: 10; inset: auto 0 0; background: inherit; border-top: 1px solid var(--border); padding-bottom: env(safe-area-inset-bottom); }
  nav > ul { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 0; height: 3.5rem; margin: 0; }
  nav > ul > li > a, .more :deep(.menu > button) { position: relative; flex-direction: column; justify-content: center; gap: 2px; width: 100%; height: 3.5rem; padding: 0; font-size: var(--size-caption); font-weight: 400; }
  .more :deep(.menu > button) { background: none; border: 0; border-radius: 0; color: var(--muted); }
  nav > ul > li > a[aria-current], .more .current { color: var(--primary); font-weight: 600; }
  nav > ul > li > a[aria-current]::after { inset: -1px 25% auto; }
  nav :deep(.waiting) { position: absolute; top: 2px; left: calc(50% + 8px); }
  nav > ul > li.extra { display: none; }
  .on-phone { display: block; }
  .more { display: grid; }
  .more :deep(.float) { top: auto; right: var(--space-8); bottom: calc(100% + var(--space-8)); min-width: 12rem; }
  .more-links a { display: flex; align-items: center; gap: var(--space-12); min-height: 2.75rem; padding-inline: var(--space-16); color: var(--text); text-decoration: none; }
  .more-links a[aria-current] { color: var(--primary); font-weight: 600; }
  .more-links li + li { border-top: 1px solid var(--border); }

  main { padding-bottom: calc(3.5rem + env(safe-area-inset-bottom)); }
}
</style>
