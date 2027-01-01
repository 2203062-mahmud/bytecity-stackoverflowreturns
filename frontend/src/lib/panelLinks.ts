import type { IconName } from '@/assets/icons'

export interface PanelLink {
  to: string
  text: string
  icon: IconName
  /** On a phone, the bar at the bottom has no room for it, so it's under "More". */
  isExtra?: boolean
}
export interface LinkGroup {
  name: string
  links: PanelLink[]
}

export const ADMIN_LINKS: LinkGroup[] = [
  {
    name: 'This run',
    links: [
      { to: '/admin', text: 'Overview', icon: 'gauge' },
      { to: '/admin/cases', text: 'Cases', icon: 'briefcase' },
      { to: '/admin/freezes', text: 'Freezes', icon: 'snowflake' },
      { to: '/admin/failures', text: 'Failures', icon: 'triangle-alert', isExtra: true },
      { to: '/admin/costs', text: 'AI cost', icon: 'cpu', isExtra: true },
    ],
  },
  {
    name: 'Banks and rules',
    links: [
      { to: '/admin/banks', text: 'Banks', icon: 'landmark' },
      { to: '/admin/documents', text: 'Documents', icon: 'book-open', isExtra: true },
    ],
  },
]
export const BANK_LINKS: LinkGroup[] = [
  {
    name: 'This run',
    links: [
      { to: '/bank/cases', text: 'Cases', icon: 'briefcase' },
      { to: '/bank/freezes', text: 'Freezes', icon: 'snowflake' },
    ],
  },
  {
    name: 'Your bank',
    links: [
      { to: '/bank/notices', text: 'Notices', icon: 'megaphone' },
      { to: '/bank/documents', text: 'Documents', icon: 'book-open' },
    ],
  },
]

/** The overview's address starts every other admin address, so it counts only when it's the whole one. */
export const isCurrentLink = ({ to }: PanelLink, path: string): boolean =>
  path === to || (to !== '/admin' && path.startsWith(`${to}/`))
