const number = new Intl.NumberFormat('en-US')

// City time is always shown as Byte City's own clock, whatever the viewer's computer is set to.
const CITY_ZONE = 'Asia/Dhaka'
const clock = new Intl.DateTimeFormat('en-US', { timeZone: CITY_ZONE, hour: 'numeric', minute: '2-digit' })
const day = new Intl.DateTimeFormat('en-GB', { timeZone: CITY_ZONE, day: 'numeric', month: 'short' })

export const NONE = '–'

export const count = (value: number): string => number.format(value)
export const taka = (value: number): string => `${number.format(value)} Tk`

/** For arrows on the money map, where a long amount would cover the arrow: 4,300,000 Tk -> "4.3M Tk". */
export const shortTaka = (value: number): string =>
  value < 1_000_000 ? taka(value) : `${number.format(Math.round(value / 10_000) / 100)}M Tk`

/** Costs are fractions of a cent, so two decimals would show most of them as zero. */
export const usd = (value: number): string => `$${value.toFixed(4)}`

export const timeOnly = (iso: string | null): string => (iso ? clock.format(new Date(iso)) : NONE)
export const dateTime = (iso: string | null): string =>
  iso ? `${day.format(new Date(iso))}, ${clock.format(new Date(iso))}` : NONE

export const dayOnly = (iso: string): string => day.format(new Date(iso))

/** A calendar date such as 2027-01-08. */
export const dateOnly = (date: string | null): string =>
  date ? day.format(new Date(`${date}T00:00:00+06:00`)) : NONE
