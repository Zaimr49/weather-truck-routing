const time = new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' })
const zone = new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' })

export const formatTime = (date: string | Date) => time.format(new Date(date))

export const timeZone = () => zone.formatToParts(new Date()).find((p) => p.type === 'timeZoneName')?.value ?? 'local time'

export function formatDuration(seconds: number) {
  const minutes = Math.round(seconds / 60)
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

export const formatMiles = (miles: number) => `${Math.round(miles).toLocaleString()} mi`

/** Value for a datetime-local input, in the browser's time zone. */
export function toLocalInput(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}
