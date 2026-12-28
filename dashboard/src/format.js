// All times are shown in the SITE's timezone, with the date (not just the time).
const formats = new Map()
function siteFormats(tz) {
  if (!formats.has(tz)) {
    const formatter = (options) => new Intl.DateTimeFormat('en-IN', { timeZone: tz, ...options })
    const clock = { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }
    formats.set(tz, {
      date: formatter({ day: '2-digit', month: 'short', year: 'numeric' }),
      time: formatter({ ...clock, second: '2-digit' }),
      input: formatter({ year: 'numeric', month: '2-digit', day: '2-digit', ...clock }),
    })
  }
  return formats.get(tz)
}

export const fmtDate = (iso, tz) => (iso ? siteFormats(tz).date.format(new Date(iso)) : '—')
export const fmtTime = (iso, tz) => (iso ? siteFormats(tz).time.format(new Date(iso)) : '—')
export const fmtDateTime = (iso, tz) => (iso ? `${fmtDate(iso, tz)} ${fmtTime(iso, tz)}` : '—')

// datetime-local inputs contain a wall time with no offset. Always interpret it at the site.
export function siteInput(instant, tz) {
  const parts = siteFormats(tz).input.formatToParts(instant)
  const { year, month, day, hour, minute } = Object.fromEntries(parts.map(p => [p.type, p.value]))
  return `${year.padStart(4, '0')}-${month}-${day}T${hour}:${minute}`
}

export function siteInstant(input, tz) {
  const wall = Date.parse(input + 'Z')
  if (!Number.isFinite(wall)) throw new Error('Enter a valid date and time.')
  // Check both offsets around a clock change. An ambiguous pass window must never
  // silently grant an extra hour of entry.
  const day = 86400000
  const matches = new Set()
  for (const sample of [wall - day, wall + day]) {
    const offset = Date.parse(siteInput(sample, tz) + 'Z') - sample
    const instant = wall - offset
    if (siteInput(instant, tz) === input) matches.add(instant)
  }
  if (matches.size !== 1) {
    throw new Error(`Choose a different time. This time ${matches.size ? 'occurs twice' : 'does not exist'} in ${tz}.`)
  }
  return new Date([...matches][0]).toISOString()
}

// Find a calendar boundary instead of adding 24 hours. Some days begin with
// a clock change at midnight. The API's upper bound is inclusive to microseconds.
export function siteDayBoundary(date, tz, end = false) {
  const nominal = Date.parse(date + 'T00:00Z') / 60000
  if (!Number.isFinite(nominal)) throw new Error('Enter a valid date.')
  let low = nominal - 1440, high = nominal + 2880
  while (low < high) {
    const minute = Math.floor((low + high) / 2)
    const localDay = siteInput(minute * 60000, tz).slice(0, 10)
    if (localDay < date || (end && localDay === date)) low = minute + 1
    else high = minute
  }
  const boundary = new Date(low * 60000 - (end ? 1 : 0)).toISOString()
  return end ? boundary.replace('.999Z', '.999999Z') : boundary
}

export function fmtDuration(seconds) {
  if (seconds == null) return '—'
  const s = Math.max(0, Math.round(seconds))
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60)
  if (d) return `${d}d ${h}h ${m}m`
  if (h) return `${h}h ${m}m`
  if (m) return `${m}m ${s % 60}s`
  return `${s}s`
}

// "TS09AB1234" -> "TS 09 AB 1234" for readability
export function prettyPlate(p) {
  const m = /^([A-Z]{2})(\d{1,2})([A-Z]{1,3})(\d{1,4})$/.exec(p || '')
  return m ? m.slice(1).join(' ') : p
}

export function downloadCsv(filename, rows) {
  const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = rows.map((r) => r.map(esc).join(',')).join('\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}
