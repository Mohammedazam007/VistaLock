import { useRef, useState } from 'react'
import { ArrowUpRight, BellRing, CarFront, CircleOff, LogIn } from 'lucide-react'
import { api } from '../api.js'
import { fmtDate, fmtDuration, fmtTime, prettyPlate } from '../format.js'
import { usePolling } from '../hooks.js'
import { Badge, Card, Empty, ErrorBox } from './ui.jsx'

export default function Overview({ user, go, revision }) {
  const site = '/sites/' + user.site_id
  const summary = usePolling(() => api(site + '/summary'), 5000, [revision])
  const inside = usePolling(() => api(site + '/inside'), 5000, [revision])
  const over = usePolling(() => api(site + '/overstays'), 15000, [revision])
  const overdue = new Set(over.data?.map(o => o.plate))
  const [query, setQuery] = useState('')
  const search = useRef(null)
  const s = summary.data
  const vehicles = inside.data?.filter(v => v.plate.includes(query.toUpperCase().replace(/[^A-Z0-9]/g, '')))

  return (
    <>
      <ErrorBox msg={summary.error || inside.error || over.error} />
      <div className="stats">
        <Stat label="Inside now" value={s?.inside} icon={CarFront} tone="blue" onClick={() => search.current.focus()} />
        <Stat label="Visits today" value={s?.visits_today} icon={LogIn} tone="green" onClick={() => go('logs')} />
        <Stat label="Denied today" value={s?.denied_today} icon={CircleOff} tone="red" onClick={() => go('decisions')} />
        <Stat label="Open alerts" value={s?.open_alerts} icon={BellRing} tone="amber" onClick={() => go('alerts')} />
      </div>
      <Traffic site={site} revision={revision} />
      <Card title={<><span>Currently inside</span>{inside.data && !inside.error && <span className="live">Live</span>}</>}
        actions={<input ref={search} type="search" placeholder="Search plate" aria-label="Search inside by plate"
          value={query} onChange={e => setQuery(e.target.value)} />}>
        {inside.loading && <Empty>Checking open visits…</Empty>}
        {vehicles?.length === 0 && <Empty>{query ? 'No matching plates.' : 'No vehicles inside right now.'}</Empty>}
        {vehicles?.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Plate</th><th>Type</th><th>Entry date</th><th>Entry time</th><th>Inside for</th><th>Status</th></tr></thead>
              <tbody>
                {vehicles.map(v => (
                  <tr key={v.id}>
                    <td className="plate">{prettyPlate(v.plate)}</td>
                    <td><Badge>{v.access_category}</Badge></td>
                    <td>{fmtDate(v.entry_time, user.timezone)}</td>
                    <td>{fmtTime(v.entry_time, user.timezone)}</td>
                    <td>{fmtDuration(v.inside_seconds)}</td>
                    <td>{overdue.has(v.plate) ? <Badge>overstay</Badge> : <Badge kind="open">Inside</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}

function Stat({ label, value, icon: Icon, tone, onClick }) {
  return (
    <button className="card stat" onClick={onClick}>
      <span className={'tile badge-' + tone}><Icon /></span>
      <span className="stat-label">{label}</span>
      <strong>{value ?? '–'}</strong>
      <ArrowUpRight className="corner" />
    </button>
  )
}

function Traffic({ site, revision }) {
  const [period, setPeriod] = useState('latest')
  const latest = period === 'latest'
  const days = latest ? 7 : Number(period)
  const { data, error } = usePolling(() => api(site + '/traffic?days=' + days + '&latest=' + latest), 30000, [period, revision])
  const dates = data && new Intl.DateTimeFormat('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
  }).formatRange(new Date(data[0].day), new Date(data.at(-1).day))
  const totals = ['allowed', 'flagged', 'denied'].map(key => (data || []).reduce((n, row) => n + row[key], 0))
  const [allowed, flagged, denied] = totals
  const total = allowed + flagged + denied
  const pct = n => (total ? n * 100 / total : 0) + '%'
  const ring = total ? `conic-gradient(var(--teal) ${pct(allowed)}, var(--gold) 0 ${pct(allowed + flagged)}, var(--coral) 0)` : 'var(--line)'
  const max = Math.max(4, ...((data || []).flatMap(d => [d.entries, d.exits])))
  const step = Math.ceil(max / 4)
  return (
    <>
      <ErrorBox msg={error} />
      <div className="charts">
        <Card title="Gate traffic" actions={
          <select aria-label="Overview period" value={period} onChange={e => setPeriod(e.target.value)}>
            <option value="latest">Latest activity</option>
            <option value={7}>Last 7 days</option><option value={14}>Last 14 days</option>
          </select>
        }>
          <div className="legend"><span><i />Entries</span><span><i className="exit" />Exits</span><span>{dates}</span></div>
          <div className="plot">
            {[4,3,2,1,0].map(n => <div className="tick" key={n} style={{ bottom: n*25 + '%' }}><span>{n*step}</span></div>)}
            {data?.map(d => (
              <div key={d.day} className="pair" tabIndex={0}
                aria-label={`${d.day}, ${d.entries} entries, ${d.exits} exits`}>
                <div style={{height: pctOfRange(d.entries, step)}} />
                <div className="exit" style={{height: pctOfRange(d.exits, step)}} />
                <span>{new Date(d.day + 'T12:00:00Z').toLocaleDateString('en-GB', {
                  timeZone: 'UTC', ...(days === 7 ? { weekday: 'short' } : { day: '2-digit' })
                })}</span>
                <section>{d.day}<br />Entries {d.entries} · Exits {d.exits}</section>
              </div>
            ))}
          </div>
        </Card>
        <Card title="Access decisions" actions={<span className="small muted">{dates}</span>}>
          <div className="breakdown">
            <div className="ring" style={{ background: ring }}>
              <div><strong>{data ? total : '–'}</strong>Total</div>
            </div>
            <div className="keys">
              {['Allowed', 'Flagged', 'Denied'].map((label, i) => (
                <div key={label}><i /><span>{label}</span><b>{data ? totals[i] : '–'}</b></div>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </>
  )
}

function pctOfRange(value, step) {
  return value * 100 / (4 * step) + '%'
}
